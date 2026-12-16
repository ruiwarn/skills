import contextlib
import hashlib
import inspect
import json
import math
import os
import sqlite3
import struct
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from openjlink import __version__
from openjlink.common import (
    FileLock,
    InputError,
    ProbeQueueLock,
    active_locked_serials,
    approval,
    file_info,
    hex_bytes,
    inspect_probe_queues,
    integer,
    memory_range,
    number,
    resolve_queue_limit,
    resolve_wait_timeout,
    timed_read,
    write_json,
)
from openjlink.hardware.probe import (
    clear_diagnostics,
    discover_device_databases,
    discover_host_tools,
    enrich_probe_error,
    identity,
    inventory,
    new_probe,
    resolve_dll_path,
)
from openjlink.symbols.elf import Symbols, clip_segments, images, validate_ranges


def inspect_environment_host():
    import importlib.metadata
    names = ("pylink-square", "pyelftools", "pyserial", "cmsis-svd", "pymodbus")
    versions = {}
    for name in names:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    tools = discover_host_tools()
    return {
        "python": os.sys.executable,
        "packages": versions,
        "tools": tools,
        "sdk_library": resolve_dll_path(None, tools),
        "device_databases": discover_device_databases(tools),
        "hardware_accessed": False,
    }


def ping_payload(state_dir=None):
    return {
        "version": __version__,
        "state_dir": str(state_dir) if state_dir is not None else None,
        "operations": sorted(OPERATIONS),
        "limits": {"direct_read_bytes": 4096, "regions": 16, "rtt_write_bytes": 256},
        "hardware_validation": "not_run",
        "engineering_policy": "explicit inputs; no project configuration discovery",
    }


class Workbench:
    def __init__(self, state_dir=None, factory=None, wait_timeout_s=None, queue_limit=None):
        if state_dir is None:
            self._temp_dir = tempfile.TemporaryDirectory(prefix="openjlink-state-")
            self.directory = Path(self._temp_dir.name).resolve()
        else:
            self._temp_dir = None
            self.directory = Path(state_dir).expanduser().resolve()
            self.directory.mkdir(parents=True, exist_ok=True)
        try:
            self.wait_timeout_s = resolve_wait_timeout(wait_timeout_s)
            self.queue_limit = resolve_queue_limit(queue_limit)
            self.owner = FileLock(
                self.directory / "owner.lock",
                metadata={"state_dir": str(self.directory)},
            ).acquire(timeout_s=self.wait_timeout_s)
        except BaseException:
            if self._temp_dir is not None:
                with contextlib.suppress(OSError):
                    self._temp_dir.cleanup()
                self._temp_dir = None
            raise
        try:
            self.gate = threading.RLock()
            self.db_lock = threading.Lock()
            self.db = sqlite3.connect(self.directory / "jobs.sqlite3", check_same_thread=False)
            self.db.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, digest TEXT, state TEXT, result TEXT)")
            self.db.execute("UPDATE jobs SET state='unknown' WHERE state IN ('accepted','running')")
            self.db.commit()
            self.executor = ThreadPoolExecutor(max_workers=1)
        except BaseException:
            self.owner.close()
            if self._temp_dir is not None:
                with contextlib.suppress(OSError):
                    self._temp_dir.cleanup()
                self._temp_dir = None
            raise
        self.factory = factory if factory is not None else (lambda dll_path=None: new_probe(dll_path, log_path=self.directory / "jlink.log"))
        self.probe = None
        self.selection = None
        self.probe_lock = None
        self.last_wait_ms = 0.0
        self.symbols = None
        self.peripherals = None
        self.verified = None
        self._verified_segments = None
        self.rtt = False
        self.quarantine = False
        self.breakpoints = set()
        self.job_active = None
        self.unpersisted_job = None
        self.cancel = threading.Event()

    def close(self):
        self.executor.shutdown(wait=True)
        try:
            self.disconnect()
        finally:
            try:
                self.db.close()
            finally:
                try:
                    self.owner.close()
                finally:
                    if self._temp_dir is not None:
                        with contextlib.suppress(OSError):
                            self._temp_dir.cleanup()
                        self._temp_dir = None

    def ping(self):
        return ping_payload(self.directory)

    def inspect_environment(self):
        return inspect_environment_host()

    def discover_probes(self, dll_path: str | None = None):
        return inventory(dll_path)

    def queue_status(self, serial: int | None = None):
        if serial is not None:
            integer(serial, 1)
        return inspect_probe_queues(serial=serial)

    def _resolve_serial(self, serial, dll_path):
        if serial is not None:
            return integer(serial, 1)
        env_serial = os.environ.get("OPENJLINK_SERIAL")
        if env_serial and env_serial.strip():
            try:
                parsed = int(env_serial.strip(), 0)
            except ValueError as exc:
                raise InputError("Invalid OPENJLINK_SERIAL integer") from exc
            return integer(parsed, 1)
        probes = self.discover_probes(dll_path=dll_path)
        if len(probes) == 1:
            return integer(int(probes[0]["serial"]), 1)
        if len(probes) > 1:
            serials = [p["serial"] for p in probes]
            raise InputError(f"Multiple J-Link probes detected ({serials}); specify serial explicitly")
        locked = active_locked_serials()
        if len(locked) == 1:
            return integer(int(locked[0]), 1)
        if len(locked) > 1:
            raise InputError(f"Multiple busy J-Link probes ({locked}); specify serial explicitly")
        raise RuntimeError("No connected J-Link USB probe detected")

    def connect(
        self,
        serial: int | None = None,
        device: str = "",
        interface: str = "SWD",
        speed_khz: int = 1000,
        dll_path: str | None = None,
        devices_xml_path: str | None = None,
        wait_timeout_s: float | None = None,
        queue_limit: int | None = None,
    ):
        if not device:
            device = os.environ.get("OPENJLINK_DEVICE", "")
        integer(speed_khz, 5, 50000)
        if not isinstance(device, str) or not device.strip() or any(c in device for c in "\r\n\0"):
            raise InputError("Explicit target device name required")
        if interface not in ("SWD", "JTAG"):
            raise InputError("interface must be SWD or JTAG")
        if wait_timeout_s is not None:
            number(wait_timeout_s, 0, 86400)
        if queue_limit is not None:
            integer(queue_limit, 0, 4096)
        resolved_xml = None
        xml_input = devices_xml_path if devices_xml_path is not None else (os.environ.get("OPENJLINK_DEVICES_XML") or None)
        if xml_input is not None:
            if not isinstance(xml_input, str) or not xml_input.strip() or any(c in xml_input for c in "\r\n\0"):
                raise InputError("Explicit valid devices_xml_path required")
            try:
                resolved_xml = str(Path(xml_input).expanduser().resolve(strict=True))
            except OSError as exc:
                raise InputError("devices_xml_path does not exist") from exc
        resolved_serial = self._resolve_serial(serial, dll_path)
        requested = {"serial": resolved_serial, "device": device, "interface": interface, "speed_khz": speed_khz}
        if resolved_xml is not None:
            requested["devices_xml_path"] = resolved_xml
        if self.probe:
            if requested != self.selection or self.quarantine:
                raise InputError("Disconnect the current/uncertain session explicitly first")
            return {**self.device_status(), "waited_ms": 0.0, "queue_position": 0}
        import pylink
        effective_timeout = self.wait_timeout_s if wait_timeout_s is None else float(wait_timeout_s)
        effective_limit = self.queue_limit if queue_limit is None else int(queue_limit)

        def log_wait(position, holder):
            with contextlib.suppress(OSError):
                with (self.directory / "jlink.log").open("a", encoding="utf-8") as stream:
                    stream.write(f"[QUEUE] Waiting for probe {resolved_serial} (position={position}, holder={holder})\n")

        self.probe_lock = ProbeQueueLock(
            resolved_serial,
            metadata={"device": device, "interface": interface, "state_dir": str(self.directory)},
        ).acquire(timeout_s=effective_timeout, queue_limit=effective_limit, on_wait=log_wait)
        probe = None
        try:
            probe = self.factory(dll_path)
            clear_diagnostics(probe)
            probe.open(serial_no=resolved_serial)
            if resolved_xml is not None:
                probe.exec_command(f"JLinkDevicesXMLPath={resolved_xml}")
            probe.set_tif(getattr(pylink.enums.JLinkInterfaces, interface))
            probe.connect(device, speed=speed_khz)
            self.probe = probe
            self.selection = requested
            self.last_wait_ms = self.probe_lock.waited_ms
            self.verified = None
            self._verified_segments = None
            self.quarantine = False
            return {
                **self.device_status(),
                "waited_ms": self.probe_lock.waited_ms,
                "queue_position": self.probe_lock.queue_position,
            }
        except BaseException as exc:
            detail = enrich_probe_error(probe, exc) if probe is not None else None
            if probe:
                with contextlib.suppress(Exception):
                    probe.close()
            self.probe = None
            self.probe_lock.close()
            self.probe_lock = None
            if detail and detail != str(exc) and not isinstance(exc, (InputError, TypeError)):
                raise RuntimeError(detail) from exc
            raise

    def device_status(self):
        return {
            "connected": self.probe is not None,
            "selection": self.selection,
            "rtt": self.rtt,
            "quarantined": self.quarantine,
            "job": self.job_active,
            "symbols": self.symbols.info if self.symbols else None,
            "symbols_verified": bool(self.symbols and self.verified == self.symbols.info["sha256"]),
        }

    def probe_info(self):
        return {**self.selection, **identity(self.require_probe())}

    def require_probe(self):
        if not self.probe or self.quarantine:
            raise InputError("Connect first, or explicitly disconnect an uncertain session before reconnecting")
        return self.probe

    def disconnect(self):
        try:
            if self.probe:
                if self.rtt:
                    self.probe.rtt_stop()
                for handle in self.breakpoints:
                    self.probe.breakpoint_clear(handle)
        finally:
            try:
                if self.probe:
                    self.probe.close()
            finally:
                self.probe = None
                self.selection = None
                self.rtt = False
                self.verified = None
                self._verified_segments = None
                self.breakpoints.clear()
                if self.probe_lock:
                    self.probe_lock.close()
                    self.probe_lock = None
        return {"disconnected": True, "reset_requested": False, "resume_requested": False}

    def load_symbols(self, path: str):
        self.symbols = Symbols(path)
        if self._verified_segments and self.symbols.matches_verified_segments(self._verified_segments):
            self.verified = self.symbols.info["sha256"]
            match = "verified"
        else:
            self.verified = None
            match = "unverified"
        return {
            "source": self.symbols.info,
            "generation": self.symbols.info["sha256"],
            "variables": len(self.symbols.variables),
            "firmware_match": match,
            "symbols_verified": self.verified is not None,
        }

    def search_symbols(self, query: str = "", limit: int = 30):
        integer(limit, 1, 1000)
        return self.require_symbols().search(query, limit)

    def require_symbols(self):
        if not self.symbols:
            raise InputError("Load an explicit ELF/AXF/OUT first")
        self.symbols.current()
        return self.symbols

    def _require_verified_generation(self, generation: str):
        symbols = self.require_symbols()
        if (
            not isinstance(generation, str)
            or not 12 <= len(generation) <= 64
            or any(c not in "0123456789abcdef" for c in generation)
            or self.verified != symbols.info["sha256"]
            or not self.verified.startswith(generation)
        ):
            raise InputError("Verify the current ELF image against target Flash before symbolic writes")
        return symbols

    def memory_map(self):
        return self.require_symbols().memory_map()

    def type_info(self, name: str):
        symbols = self.require_symbols()
        address = None
        kind = "variable"
        try:
            address, size, encoding, typ = symbols.resolve(name)
        except InputError as exc:
            msg = str(exc)
            can_try_type = (
                "[" not in name
                and "." not in (name.split("::", 1)[1] if "::" in name else name)
                and msg.startswith(("Variable missing", "Use a global variable", "Use optional file.c::variable"))
            )
            if not can_try_type:
                raise
            try:
                size, encoding, typ = symbols.resolve_type(name)
                kind = "type"
            except InputError as type_exc:
                if str(type_exc).startswith("Ambiguous type"):
                    raise type_exc from exc
                raise exc
        result = {
            "name": name,
            "address": address,
            "size": size,
            "encoding": encoding,
            "tag": typ.tag,
            "generation": symbols.info["sha256"],
        }
        if kind == "type":
            result["kind"] = "type"
        fields, truncated = symbols.struct_fields(typ)
        if fields is not None:
            result["fields"] = fields
            if truncated:
                result["fields_truncated"] = True
        return result

    def symbolize(self, addresses: list[int]):
        if not isinstance(addresses, list) or not 1 <= len(addresses) <= 128:
            raise InputError("Supply 1..128 addresses")
        return [self.require_symbols().location(integer(a) & ~1) for a in addresses]

    @contextlib.contextmanager
    def _with_optional_halt(self, atomic_halt):
        if type(atomic_halt) is not bool:
            raise InputError("atomic_halt must be boolean")
        if not atomic_halt:
            yield
            return
        if self.rtt:
            raise InputError("Stop RTT explicitly before halting CPU")
        probe = self.require_probe()
        was_halted = bool(probe.halted())
        if not was_halted:
            probe.halt()
        try:
            yield
        finally:
            if not was_halted:
                probe.restart()

    def _raise_read_error(self, probe, address, size, exc):
        detail = enrich_probe_error(probe, exc)
        speed = self.selection.get("speed_khz") if self.selection else None
        try:
            halted = bool(probe.halted())
        except Exception:
            halted = "unknown"
        raise RuntimeError(
            f"{detail} reading 0x{address:08X} (+{size} B, speed_khz={speed}, halted={halted}); "
            "consider lowering speed_khz or halting before large Flash reads"
        ) from exc

    def read_memory(self, address: int, size: int):
        memory_range(address, size)
        probe = self.require_probe()
        clear_diagnostics(probe)
        try:
            return timed_read(probe, address, size)
        except InputError:
            raise
        except Exception as exc:
            if isinstance(exc, RuntimeError) and str(exc).startswith("Short read:"):
                raise
            self._raise_read_error(probe, address, size, exc)

    def load_peripherals(self, path: str, byte_order: str):
        from openjlink.peripherals.svd import Peripherals
        self.peripherals = Peripherals(path, byte_order)
        return self.peripherals.catalog("", 30)

    def list_peripherals(self, query: str = "", limit: int = 30):
        if self.peripherals is None:
            raise InputError("Load an explicit SVD first")
        return self.peripherals.catalog(query, limit)

    def read_peripherals(self, names: list[str]):
        if self.peripherals is None:
            raise InputError("Load an explicit SVD first")
        registers = self.peripherals.select(names)
        probe = self.require_probe()
        readings = [timed_read(probe, r["address"], r["bits"] // 8, r["bits"], self.peripherals.byte_order) for r in registers]
        return {
            "source": self.peripherals.source,
            "device": self.peripherals.device,
            "registers": [{**self.peripherals.decode(r, v["hex"]), **v} for r, v in zip(registers, readings)],
            "atomic": False,
            "safety_basis": "SVD declarations only; caller must verify vendor manual and revision",
        }

    def read_regions(self, regions: list[dict]):
        if not isinstance(regions, list) or not 1 <= len(regions) <= 16:
            raise InputError("Supply 1..16 regions")
        validate_ranges(regions, 4096, "regions")
        if sum(r["size"] for r in regions) > 4096:
            raise InputError("Snapshot total exceeds 4096 bytes")
        spans = []
        for r in sorted(regions, key=lambda x: x["address"]):
            a, end = r["address"], r["address"] + r["size"]
            if spans and a <= spans[-1][1]:
                spans[-1][1] = max(spans[-1][1], end)
            else:
                spans.append([a, end])
        reads = [self.read_memory(a, b - a) for a, b in spans]
        result = []
        for r in regions:
            read = next(x for x in reads if x["address"] <= r["address"] and r["address"] + r["size"] <= x["address"] + x["size"])
            start = r["address"] - read["address"]
            result.append({
                **r,
                "hex": bytes.fromhex(read["hex"])[start:start + r["size"]].hex(),
                "start_ns": read["start_ns"],
                "end_ns": read["end_ns"],
            })
        return {"regions": result, "transactions": len(reads), "atomic": False, "clock": "host_monotonic"}

    def dump_memory(self, address: int, size: int, path: str):
        memory_range(address, size, 16 * 1024 * 1024)
        p = Path(path).expanduser().resolve()
        if p.exists() or Path(str(p) + ".meta.json").exists() or not p.parent.is_dir():
            raise InputError("Use a new file in an existing output directory")
        result = {
            "address": address,
            "size": size,
            "bytes_read": 0,
            "complete": False,
            "clock": "host_monotonic_ns",
            "start_ns": time.monotonic_ns(),
        }
        try:
            with p.open("xb") as stream:
                for offset in range(0, size, 4096):
                    raw = bytes.fromhex(self.read_memory(address + offset, min(4096, size - offset))["hex"])
                    stream.write(raw)
                    result["bytes_read"] += len(raw)
            result["complete"] = True
        finally:
            result.update(end_ns=time.monotonic_ns(), output=file_info(p) if p.is_file() else None)
            write_json(str(p) + ".meta.json", result)
        return result

    def write_regions(
        self,
        writes: list[dict],
        confirm: bool = False,
        atomic_halt: bool = False,
        verify_readback: bool = True,
    ):
        approval(confirm)
        if type(atomic_halt) is not bool or type(verify_readback) is not bool:
            raise InputError("atomic_halt and verify_readback must be boolean")
        if not isinstance(writes, list) or not 1 <= len(writes) <= 8:
            raise InputError("Supply 1..8 write regions")
        total = 0
        for item in writes:
            if not isinstance(item, dict) or set(item) != {"address", "data_hex"}:
                raise InputError("Write regions require exactly address and data_hex")
            data = hex_bytes(item["data_hex"])
            memory_range(item["address"], len(data))
            total += len(data)
        if total > 12 * 1024:
            raise InputError("Total writes exceed 12 KiB")
        with self._with_optional_halt(atomic_halt):
            result = [self.write_memory(item["address"], item["data_hex"], True, atomic_halt=False, verify_readback=verify_readback) for item in writes]
        return {
            "ok": all(r.get("ok", True) for r in result),
            "results": result,
            "verified": all(r.get("verified") for r in result),
            "atomic": bool(atomic_halt),
        }

    def set_speed(self, speed_khz: int, confirm: bool = False):
        approval(confirm)
        integer(speed_khz, 5, 50000)
        if self.rtt:
            raise InputError("Stop RTT explicitly before changing speed")
        self.require_probe().set_speed(speed_khz)
        self.selection["speed_khz"] = speed_khz
        return {"speed_khz_requested": speed_khz, "target_stability_verified": False}

    def write_memory(
        self,
        address: int,
        data_hex: str,
        confirm: bool = False,
        expected_hex: str | None = None,
        atomic_halt: bool = False,
        verify_readback: bool = True,
    ):
        approval(confirm)
        if type(atomic_halt) is not bool or type(verify_readback) is not bool:
            raise InputError("atomic_halt and verify_readback must be boolean")
        data = hex_bytes(data_hex)
        memory_range(address, len(data))
        with self._with_optional_halt(atomic_halt):
            if expected_hex is not None and self.read_memory(address, len(data))["hex"] != hex_bytes(expected_hex).hex():
                raise InputError("Expected old value mismatch; no write performed")
            probe = self.require_probe()
            clear_diagnostics(probe)
            if self._verified_segments and any(
                address < seg_addr + len(seg_data) and seg_addr < address + len(data)
                for seg_addr, seg_data in self._verified_segments
            ):
                self._verified_segments = None
                self.verified = None
            try:
                written = probe.memory_write8(address, list(data))
                if written != len(data):
                    raise RuntimeError("Partial memory write")
            except Exception as exc:
                self.quarantine = True
                detail = enrich_probe_error(probe, exc)
                if detail != str(exc):
                    raise RuntimeError(detail) from exc
                raise
            if not verify_readback:
                return {"address": address, "bytes_written": written, "verified": False, "readback_skipped": True}
            try:
                actual = self.read_memory(address, len(data))["hex"]
            except Exception:
                self.quarantine = True
                raise
            if actual != data.hex():
                return {
                    "ok": False,
                    "address": address,
                    "bytes_written": written,
                    "verified": False,
                    "readback_mismatch": True,
                    "expected_hex": data.hex(),
                    "actual_hex": actual,
                }
            return {"address": address, "bytes_written": written, "verified": True}

    def read_variable(self, name: str):
        symbols = self.require_symbols()
        address, size, encoding, typ = symbols.resolve(name)
        result = self.read_memory(address, size)
        value = symbols.decode_type(typ, bytes.fromhex(result["hex"]))
        if isinstance(value, float) and not math.isfinite(value):
            value = str(value)
        return {
            **result,
            "name": name,
            "value": value,
            "generation": symbols.info["sha256"],
            "firmware_verified": self.verified == symbols.info["sha256"],
        }

    def read_variables(self, names: list[str], atomic_halt: bool = False):
        if type(atomic_halt) is not bool:
            raise InputError("atomic_halt must be boolean")
        if not isinstance(names, list) or not 1 <= len(names) <= 64 or len(set(names)) != len(names):
            raise InputError("Supply 1..64 unique symbol names")
        symbols = self.require_symbols()
        resolved = []
        total = 0
        for name in names:
            if not isinstance(name, str):
                raise InputError("Each symbol name must be a string")
            address, size, _, typ = symbols.resolve(name)
            total += size
            resolved.append((name, address, size, typ))
        if total > 16 * 1024:
            raise InputError("Total variable batch size exceeds 16 KiB")
        spans = []
        for _, address, size, _ in sorted(resolved, key=lambda item: item[1]):
            end = address + size
            if spans and address <= spans[-1][1] and max(spans[-1][1], end) - spans[-1][0] <= 4096:
                spans[-1][1] = max(spans[-1][1], end)
            else:
                spans.append([address, end])
        with self._with_optional_halt(atomic_halt):
            reads = [self.read_memory(a, b - a) for a, b in spans]
        values = {}
        for name, address, size, typ in resolved:
            read = next(x for x in reads if x["address"] <= address and address + size <= x["address"] + x["size"])
            offset = address - read["address"]
            raw = bytes.fromhex(read["hex"])[offset:offset + size]
            value = symbols.decode_type(typ, raw)
            if isinstance(value, float) and not math.isfinite(value):
                value = str(value)
            values[name] = value
        return {
            "values": values,
            "transactions": len(reads),
            "atomic": bool(atomic_halt),
            "generation": symbols.info["sha256"],
            "firmware_verified": self.verified == symbols.info["sha256"],
        }

    def write_variable(
        self,
        name: str,
        value: int | float,
        generation: str,
        confirm: bool = False,
        expected_hex: str | None = None,
        atomic_halt: bool = False,
        verify_readback: bool = True,
    ):
        symbols = self._require_verified_generation(generation)
        data = symbols.encode(name, value)
        address, size, encoding, typ = symbols.resolve(name)
        return self.write_memory(
            address,
            data.hex(),
            confirm,
            expected_hex,
            atomic_halt=atomic_halt,
            verify_readback=verify_readback,
        )

    def write_variables(
        self,
        writes: list[dict],
        generation: str,
        confirm: bool = False,
        atomic_halt: bool = False,
        verify_readback: bool = True,
    ):
        approval(confirm)
        if type(atomic_halt) is not bool or type(verify_readback) is not bool:
            raise InputError("atomic_halt and verify_readback must be boolean")
        if not isinstance(writes, list) or not 1 <= len(writes) <= 16:
            raise InputError("Supply 1..16 variable writes")
        symbols = self._require_verified_generation(generation)
        encoded = []
        for item in writes:
            if not isinstance(item, dict) or not {"name", "value"} <= set(item) or not set(item) <= {"name", "value", "expected_hex"}:
                raise InputError("Each write requires name, value, and optional expected_hex")
            name = item["name"]
            if not isinstance(name, str):
                raise InputError("Each variable name must be a string")
            data = symbols.encode(name, item["value"])
            address, _, _, _ = symbols.resolve(name)
            expected_hex = item.get("expected_hex")
            if expected_hex is not None and len(hex_bytes(expected_hex)) != len(data):
                raise InputError("expected_hex length must match variable size")
            encoded.append((name, address, data.hex(), expected_hex))
        with self._with_optional_halt(atomic_halt):
            results = [
                {**self.write_memory(address, data_hex, True, expected_hex, atomic_halt=False, verify_readback=verify_readback), "name": name}
                for name, address, data_hex, expected_hex in encoded
            ]
        return {
            "ok": all(r.get("ok", True) for r in results),
            "results": results,
            "verified": all(r.get("verified") for r in results),
            "atomic": bool(atomic_halt),
        }

    def verify_image(
        self,
        path: str,
        base_address: int | None = None,
        ranges: list[dict] | None = None,
        halt_during_verify: bool = False,
    ):
        if type(halt_during_verify) is not bool:
            raise InputError("halt_during_verify must be boolean")
        info, segments = images(path, base_address)
        if ranges is not None:
            segments = clip_segments(segments, ranges)
        with self._with_optional_halt(halt_during_verify):
            for address, data in segments:
                for offset in range(0, len(data), 4096):
                    expected = data[offset:offset + 4096]
                    if self.read_memory(address + offset, len(expected))["hex"] != expected.hex():
                        self.verified = None
                        self._verified_segments = None
                        raise InputError(f"Image verification mismatch at 0x{address + offset:08X}")
        self._verified_segments = list(segments)
        if self.symbols and ((ranges is None and info["sha256"] == self.symbols.info["sha256"]) or self.symbols.matches_verified_segments(segments)):
            self.verified = self.symbols.info["sha256"]
        result = {
            "verified": True,
            "source": info,
            "ranges": [{"address": a, "size": len(d)} for a, d in segments],
            "symbols_verified": bool(self.symbols and self.verified == self.symbols.info["sha256"]),
        }
        if self.symbols:
            result["generation"] = self.symbols.info["sha256"]
        return result

    def check_heartbeat(self, address: int | None = None, size: int = 4, interval: float = 0.1, samples: int = 3, name: str | None = None):
        if (address is None) == (name is None):
            raise InputError("Supply either address or name")
        if name is not None:
            address, size, _, _ = self.require_symbols().resolve(name)
        integer(size, 1, 8)
        integer(samples, 2, 32)
        number(interval, 0.01, 10)
        readings = []
        for index in range(samples):
            if index:
                time.sleep(interval)
            readings.append(self.read_memory(address, size))
        return {
            "readings": readings,
            "value_changed": len({r["hex"] for r in readings}) > 1,
            "application_health": "caller must identify a meaningful counter; value changes alone do not prove full health",
        }

    def core_registers(self):
        probe = self.require_probe()
        if not probe.halted():
            raise InputError("Halt explicitly before a core-register snapshot")
        return {probe.register_name(i).lower(): int(probe.register_read(i)) for i in probe.register_list()}

    def debug_control(self, action: str, confirm: bool = False):
        approval(confirm)
        probe = self.require_probe()
        if self.rtt:
            raise InputError("Stop RTT explicitly before changing CPU execution")
        if action not in ("halt", "resume", "step"):
            raise InputError("Use halt, resume or step")
        if action == "step" and not probe.halted():
            raise InputError("Halt before stepping")
        clear_diagnostics(probe)
        try:
            getattr(probe, {"halt": "halt", "resume": "restart", "step": "step"}[action])()
        except Exception as exc:
            detail = enrich_probe_error(probe, exc)
            if detail != str(exc):
                raise RuntimeError(detail) from exc
            raise
        return {"action": action, "halted": bool(probe.halted())}

    def breakpoint(self, action: str, address: int | None = None, handle: int | None = None, confirm: bool = False):
        if action == "list":
            return {"owned_handles": sorted(self.breakpoints)}
        approval(confirm)
        probe = self.require_probe()
        if not probe.halted():
            raise InputError("Halt explicitly before changing breakpoints")
        if action == "set":
            integer(address)
            if address % 2:
                raise InputError("Use an even instruction address")
            used = int(probe.breakpoint_set(address, thumb=True))
            self.breakpoints.add(used)
            return {"handle": used, "address": address}
        if action not in ("clear", "clear_owned"):
            raise InputError("Use list/set/clear/clear_owned")
        handles = list(self.breakpoints) if action == "clear_owned" else [handle]
        for item in handles:
            if item not in self.breakpoints:
                raise InputError("Only breakpoints created by this session may be cleared")
            probe.breakpoint_clear(item)
            self.breakpoints.remove(item)
        return {"cleared": handles}

    def rtt_start(self, address: int | None = None):
        probe = self.require_probe()
        if address is not None:
            integer(address)
            if address % 4:
                raise InputError("RTT control block must be four-byte aligned")
        if not self.rtt:
            probe.rtt_start(address)
            self.rtt = True
        return {"started": True, "target_drop_count": None, "target_drop_count_known": False}

    def rtt_channels(self):
        probe = self.require_probe()
        if not self.rtt:
            raise InputError("Start RTT first; control-block discovery may still be pending")
        result = {}
        for up, key, count in ((True, "up", probe.rtt_get_num_up_buffers()), (False, "down", probe.rtt_get_num_down_buffers())):
            result[key] = []
            for index in range(count):
                descriptor = probe.rtt_get_buf_descriptor(index, up)
                result[key].append({"index": index, "size": int(descriptor.SizeOfBuffer), "flags": int(descriptor.Flags)})
        return result

    def rtt_read(self, channel: int = 0, maximum: int = 4096):
        integer(channel, 0, 255)
        integer(maximum, 1, 65536)
        if not self.rtt:
            raise InputError("Start RTT first")
        data = bytes(self.require_probe().rtt_read(channel, maximum))
        return {
            "channel": channel,
            "hex": data.hex(),
            "bytes": len(data),
            "host_ns": time.monotonic_ns(),
            "target_loss": "unknown",
            "destructive_read": True,
        }

    def rtt_write(self, data_hex: str, channel: int = 0, confirm: bool = False):
        approval(confirm)
        integer(channel, 0, 255)
        data = hex_bytes(data_hex, 256)
        if not self.rtt:
            raise InputError("Start RTT first")
        try:
            sent = self.require_probe().rtt_write(channel, list(data))
        except Exception:
            self.quarantine = True
            raise
        return {
            "submitted": sent,
            "requested": len(data),
            "complete": sent == len(data),
            "application_acknowledged": False,
            "retry_safe": False,
        }

    def rtt_stop(self):
        if self.rtt:
            self.require_probe().rtt_stop()
            self.rtt = False
        return {"stopped": True}

    def fault_snapshot(self, architecture: str, stack_address: int | None = None):
        if architecture not in ("cortex-m0", "cortex-m0+", "cortex-m3", "cortex-m4", "cortex-m7", "cortex-m23", "cortex-m33"):
            raise InputError("Explicit supported Cortex-M architecture required")
        regs = self.core_registers()
        result = {
            "architecture": architecture,
            "core_registers": regs,
            "halt_requested": False,
            "stack_frame": None,
            "fault_status": {},
            "full_backtrace": "not_inferred",
        }
        if architecture in ("cortex-m3", "cortex-m4", "cortex-m7", "cortex-m33"):
            result["fault_status"] = {
                name: int.from_bytes(bytes.fromhex(self.read_memory(address, 4)["hex"]), "little")
                for name, address in (("cfsr", 0xE000ED28), ("hfsr", 0xE000ED2C), ("mmfar", 0xE000ED34), ("bfar", 0xE000ED38))
            }
        if stack_address is not None:
            memory_range(stack_address, 32)
            if stack_address % 4:
                raise InputError("Stack frame must be aligned")
            frame = struct.unpack("<8I", bytes.fromhex(self.read_memory(stack_address, 32)["hex"]))
            result["stack_frame"] = dict(zip(("r0", "r1", "r2", "r3", "r12", "lr", "pc", "xpsr"), frame))
            result["frame_assumption"] = "caller supplied address of basic exception frame; extended/security frames must be adjusted by caller"
            if self.symbols:
                result["locations"] = self.symbolize([frame[5], frame[6]])
        return result

    def _prepare_job(self, operation: str, arguments: dict, request_id: str, confirm: bool = False):
        approval(confirm)
        if self.unpersisted_job:
            raise InputError("Job persistence failed; inspect the original job and restore storage before restarting; do not replay")
        if operation not in ("program", "erase", "reset", "capture"):
            raise InputError("Job operation must be program/erase/reset/capture")
        if not isinstance(request_id, str) or not 1 <= len(request_id) <= 128:
            raise InputError("request_id must contain 1..128 characters")
        if not isinstance(arguments, dict):
            raise InputError("arguments must be an object")
        if not self.selection:
            raise InputError("Connect to an explicit probe and device first")
        arguments = json.loads(json.dumps(arguments, allow_nan=False))
        if operation == "program":
            if "path" not in arguments or not isinstance(arguments["path"], str):
                raise InputError("Program requires an explicit image path")
            actual = file_info(arguments["path"])["sha256"]
            if arguments.get("expected_sha256", actual) != actual:
                raise InputError("Requested image hash does not match the file")
            arguments["expected_sha256"] = actual
        payload = {"operation": operation, "arguments": arguments, "target": self.selection}
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
        with self.db_lock:
            existing = self.db.execute("SELECT digest,state,result FROM jobs WHERE id=?", (request_id,)).fetchone()
            if existing:
                if existing[0] != digest:
                    raise InputError("request_id already used for different arguments/target")
                return arguments, existing
            if self.job_active:
                raise InputError("A job is already active")
            self.db.execute("INSERT INTO jobs VALUES (?,?,'accepted',NULL)", (request_id, digest))
            self.db.commit()
            self.job_active = request_id
            self.cancel.clear()
        return arguments, None

    def start_job(self, operation: str, arguments: dict, request_id: str, confirm: bool = False):
        prepared, existing = self._prepare_job(operation, arguments, request_id, confirm)
        if existing:
            return {"job_id": request_id, "state": existing[1], "reused": True}
        self.executor.submit(self._run_job, request_id, operation, prepared)
        return {"job_id": request_id, "state": "accepted", "retry_safe": False}

    def _execute_sync_job(self, operation: str, arguments: dict, request_id: str | None = None, confirm: bool = False):
        job_id = request_id if request_id is not None else f"{operation}-{uuid.uuid4().hex[:12]}"
        prepared, existing = self._prepare_job(operation, arguments, job_id, confirm)
        if not existing:
            self._run_job(job_id, operation, prepared)
        status = self.job_status(job_id)
        state = status["state"]
        payload = status.get("result") if isinstance(status.get("result"), dict) else {}
        if state == "completed":
            out = {**payload, "job_id": job_id}
            if existing:
                out["reused"] = True
            return out
        if state == "failed":
            raise InputError(payload.get("error", f"{operation} failed"))
        raise RuntimeError(payload.get("error", f"{operation} state unknown; inspect target before retrying"))

    def program(
        self,
        path: str,
        allowed_ranges: list[dict],
        base_address: int | None = None,
        preserve_ranges: list[dict] | None = None,
        reset_before: bool = True,
        reset_after: bool = False,
        expected_sha256: str | None = None,
        request_id: str | None = None,
        confirm: bool = False,
    ):
        arguments = {
            "path": path,
            "base_address": base_address,
            "allowed_ranges": allowed_ranges,
            "preserve_ranges": preserve_ranges,
            "reset_before": reset_before,
            "reset_after": reset_after,
        }
        if expected_sha256 is not None:
            arguments["expected_sha256"] = expected_sha256
        return self._execute_sync_job("program", arguments, request_id=request_id, confirm=confirm)

    def reset(self, halt: bool = False, request_id: str | None = None, confirm: bool = False):
        return self._execute_sync_job("reset", {"halt": halt}, request_id=request_id, confirm=confirm)

    def erase(self, device: str, request_id: str | None = None, confirm: bool = False):
        return self._execute_sync_job("erase", {"device": device}, request_id=request_id, confirm=confirm)

    def _run_job(self, job_id, operation, arguments):
        with self.gate:
            try:
                self._save_job(job_id, "running", None)
                result = getattr(self, "_" + operation)(**arguments)
                state = "completed"
            except (InputError, TypeError) as exc:
                result, state = {"error": str(exc)}, "failed"
            except Exception as exc:
                self.quarantine = operation != "capture"
                result, state = {"error": str(exc), "retry_safe": False}, "unknown"
            try:
                self._save_job(job_id, state, result)
            except Exception as exc:
                self.quarantine = True
                self.unpersisted_job = {
                    "job_id": job_id,
                    "state": "unknown",
                    "persisted": False,
                    "retry_safe": False,
                    "result": {"operation_result": result, "persistence_error": str(exc), "retry_safe": False},
                }
            finally:
                self.job_active = None

    def _save_job(self, job_id, state, result):
        with self.db_lock:
            self.db.execute("UPDATE jobs SET state=?, result=? WHERE id=?", (state, json.dumps(result, allow_nan=False), job_id))
            self.db.commit()

    def job_status(self, job_id: str):
        if self.unpersisted_job and self.unpersisted_job["job_id"] == job_id:
            return self.unpersisted_job
        with self.db_lock:
            row = self.db.execute("SELECT state,result FROM jobs WHERE id=?", (job_id,)).fetchone()
        return {
            "job_id": job_id,
            "state": row[0] if row else "unknown",
            "result": json.loads(row[1]) if row and row[1] else None,
            "retry_safe": False,
        }

    def wait_job(self, job_id: str, timeout_s: float = 60.0, poll_interval: float = 0.2):
        if not isinstance(job_id, str) or not 1 <= len(job_id) <= 128:
            raise InputError("job_id must contain 1..128 characters")
        number(timeout_s, 0.05, 3600)
        number(poll_interval, 0.01, 5.0)
        deadline = time.monotonic() + timeout_s
        while True:
            status = self.job_status(job_id)
            if status["state"] in ("completed", "failed", "unknown"):
                return {**status, "timed_out": False}
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return {**self.job_status(job_id), "timed_out": True}
            time.sleep(min(poll_interval, remaining))

    def cancel_capture(self):
        self.cancel.set()
        return {"stop_requested": True, "hardware_writes_cancelled": False}

    def _program(
        self,
        path: str,
        base_address: int | None = None,
        allowed_ranges: list[dict] | None = None,
        reset_after: bool = False,
        expected_sha256: str | None = None,
        preserve_ranges: list[dict] | None = None,
        reset_before: bool = True,
    ):
        probe = self.require_probe()
        if self.rtt:
            raise InputError("Stop RTT explicitly before programming")
        if type(reset_after) is not bool or type(reset_before) is not bool:
            raise InputError("reset_before and reset_after must be boolean")
        if not isinstance(allowed_ranges, list) or not allowed_ranges:
            raise InputError("Explicit allowed_ranges required for programming")
        validate_ranges(allowed_ranges, 64 * 1024 * 1024, "allowed_ranges")
        if preserve_ranges is not None:
            validate_ranges(preserve_ranges, 4096, "preserve_ranges", allow_empty=True)
            if len(preserve_ranges) > 16 or sum(r["size"] for r in preserve_ranges) > 4096:
                raise InputError("preserve_ranges allows up to 16 regions and 4096 bytes total")
        snapshot = self.directory / (uuid.uuid4().hex + Path(path).suffix)
        raw = Path(path).read_bytes()
        if len(raw) > 64 * 1024 * 1024 or hashlib.sha256(raw).hexdigest() != expected_sha256:
            raise InputError("Image changed since job submission or exceeds size limit")
        with snapshot.open("xb") as stream:
            stream.write(raw)
        try:
            info, segments = images(snapshot, base_address)
            for address, data in segments:
                if not any(r["address"] <= address and address + len(data) <= r["address"] + r["size"] for r in allowed_ranges):
                    raise InputError("Image exceeds authorized ranges")
            if preserve_ranges:
                for region in preserve_ranges:
                    if any(region["address"] < a + len(d) and a < region["address"] + region["size"] for a, d in segments):
                        raise InputError("Program bytes overlap a preserved range")
        except BaseException:
            with contextlib.suppress(OSError):
                snapshot.unlink(missing_ok=True)
            raise
        clear_diagnostics(probe)
        if reset_before:
            try:
                probe.reset(halt=True)
            except Exception as exc:
                raise RuntimeError(f"Pre-program reset-halt failed before flashing: {enrich_probe_error(probe, exc)}") from exc
        preserved = self.read_regions(preserve_ranges)["regions"] if preserve_ranges else []
        self.verified = None
        self._verified_segments = None
        clear_diagnostics(probe)
        try:
            probe.flash_file(info["path"], base_address or 0)
            result = self.verify_image(info["path"], base_address)
            for region in preserved:
                if self.read_memory(region["address"], region["size"])["hex"] != region["hex"]:
                    raise RuntimeError("Preserved range changed; inspect the Flash loader/erase geometry")
            if reset_after:
                probe.reset(halt=False)
        except Exception as exc:
            raise RuntimeError(f"Programming effect may be partial: {enrich_probe_error(probe, exc)}") from exc
        return {
            **result,
            "preserved_ranges_verified": len(preserved),
            "reset_before": bool(reset_before),
            "reset_requested": bool(reset_after),
            "runtime_health": "not_checked",
            "target": self.selection,
        }

    def _erase(self, device: str):
        if device != self.selection["device"] or self.rtt:
            raise InputError("Exact connected device required; stop RTT first")
        self.verified = None
        self._verified_segments = None
        probe = self.require_probe()
        clear_diagnostics(probe)
        try:
            probe.erase()
        except Exception as exc:
            detail = enrich_probe_error(probe, exc)
            if detail != str(exc):
                raise RuntimeError(detail) from exc
            raise
        return {"erase_command_completed": True, "blank_check": "not_performed", "device": device}

    def _reset(self, halt: bool = True):
        if type(halt) is not bool or self.rtt:
            raise InputError("halt must be boolean; stop RTT first")
        probe = self.require_probe()
        clear_diagnostics(probe)
        try:
            probe.reset(halt=halt)
        except Exception as exc:
            detail = enrich_probe_error(probe, exc)
            if detail != str(exc):
                raise RuntimeError(detail) from exc
            raise
        return {"reset": True, "halted": bool(self.probe.halted()), "runtime_health": "not_checked"}

    def _capture(
        self,
        kind: str,
        duration: float,
        path: str,
        period: float = 0.01,
        names: list[str] | None = None,
        regions: list[dict] | None = None,
        channel: int = 0,
    ):
        from openjlink.capture.recording import capture
        return capture(self, kind, duration, path, period, names, regions, channel)


OPERATIONS = {
    "ping": "Health and available operation names; no target I/O",
    "inspect_environment": "Find host tools, SDK library, and device databases without connecting",
    "discover_probes": "Enumerate USB probes without target connection",
    "queue_status": "Inspect cross-process probe ownership and FIFO wait queue without USB access",
    "connect": "Acquire FIFO probe lock and connect target (auto-selects serial when single probe attached)",
    "device_status": "Cached ownership, job and symbol status",
    "probe_info": "Read connected probe/target identity and VREF",
    "disconnect": "Stop this session RTT, clear only owned breakpoints, close probe and release queue lock",
    "load_symbols": "Load explicit ELF/AXF/OUT; auto-matches previously verified Flash segments",
    "search_symbols": "Find fixed-address globals in DWARF",
    "memory_map": "Allocated ELF sections",
    "type_info": "Resolve a global, member, array element, or struct/union/enum/typedef layout",
    "symbolize": "Resolve instruction addresses to source lines",
    "read_memory": "Read up to 4096 bytes without claiming atomicity",
    "load_peripherals": "Load an explicit SVD and byte order without target I/O",
    "list_peripherals": "List named registers, bit fields and declared read safety",
    "read_peripherals": "Read named SVD registers after rejecting declared side effects; all selections validated before I/O",
    "read_regions": "Read up to 16 regions, 4096 bytes total, merging only overlapping/adjacent ranges",
    "dump_memory": "Save a bounded large RAM/Flash range to a new file with a completion manifest",
    "write_regions": "Authorized ordered non-atomic batch writes with mandatory readback",
    "set_speed": "Set an explicit SDK debug clock after stopping RTT; no performance guarantee",
    "write_memory": "Authorized RAM/MMIO write with old-value guard and mandatory readback; side effects remain caller responsibility",
    "read_variable": "Typed symbol read, reporting image verification status",
    "read_variables": "Batch typed symbol reads sharing merged memory spans",
    "write_variable": "Authorized scalar write requiring current verified symbol generation",
    "write_variables": "Authorized batch scalar writes sharing optional halt window",
    "verify_image": "Compare programmed ELF/HEX/BIN bytes to target without programming",
    "check_heartbeat": "Compare a caller-identified counter over time without resetting the target",
    "core_registers": "Read registers of explicitly halted core",
    "debug_control": "Authorized halt/resume/step; affects target timing",
    "breakpoint": "List/create/clear only session-owned instruction breakpoints",
    "rtt_start": "Start RTT using explicit CB address or SDK discovery",
    "rtt_channels": "Discover RTT buffer descriptors; may report not-yet-found",
    "rtt_read": "Destructive bounded channel read; target drops unknown",
    "rtt_write": "Authorized bounded binary RTT input; partial writes are not retried",
    "rtt_stop": "Stop this session RTT",
    "fault_snapshot": "Architecture-aware halted Cortex-M snapshot; basic frame address must be supplied",
    "program": "Synchronous journaled Flash program with watchdog-safe pre-reset, readback, and preserved-range checks",
    "reset": "Synchronous journaled target reset (halt=false runs target, halt=true stops at reset vector)",
    "erase": "Synchronous journaled chip erase matching explicit device name",
    "start_job": "Journaled asynchronous program/erase/reset/capture; acceptance is not completion",
    "job_status": "Read persisted task result; unknown never permits replay",
    "wait_job": "Wait for a submitted job to reach a terminal state",
    "cancel_capture": "Request cooperative capture stop; does not cancel programming",
}


def dispatch(workbench, operation, arguments=None):
    if operation not in OPERATIONS:
        raise InputError("Unknown operation")
    method = getattr(workbench, operation)
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise InputError("arguments must be an object")
    inspect.signature(method).bind(**arguments)
    if operation in ("job_status", "wait_job", "device_status", "cancel_capture", "ping", "queue_status"):
        return method(**arguments)
    if workbench.job_active and operation != "start_job":
        raise InputError("Hardware job active; query job_status or cancel_capture")
    if not workbench.gate.acquire(blocking=False):
        raise InputError("Another operation is active")
    try:
        return method(**arguments)
    finally:
        workbench.gate.release()
