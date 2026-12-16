import json
import os
import shutil
import subprocess
import sys
import textwrap
import time
import pytest
from openjlink.common import InputError, ProbeQueueLock, inspect_probe_queues, resolve_queue_limit, resolve_wait_timeout
from openjlink.hardware import probe as probe_mod
from openjlink.session import Workbench, dispatch
from tests.test_workbench import Probe


def test_multiprocess_fifo_probe_queue_and_status(tmp_path):
    lock_dir = tmp_path / "locks"
    events_file = tmp_path / "events.jsonl"
    worker = textwrap.dedent("""
        import json, sys, time
        from pathlib import Path
        from openjlink.locking import ProbeQueueLock

        name = sys.argv[1]
        hold_s = float(sys.argv[2])
        lock_root = Path(sys.argv[3])
        events = Path(sys.argv[4])
        ready = Path(sys.argv[5])

        ready.write_text("1", encoding="utf-8")
        lock = ProbeQueueLock(900001, metadata={"device": name, "state_dir": name}, root=lock_root)
        lock.acquire(timeout_s=10.0, queue_limit=8, poll_interval=0.02)
        try:
            with events.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"worker": name, "event": "acquired", "t": time.monotonic(),
                                    "waited_ms": lock.waited_ms, "pos": lock.queue_position}) + "\\n")
            time.sleep(hold_s)
            with events.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"worker": name, "event": "releasing", "t": time.monotonic()}) + "\\n")
        finally:
            lock.close()
    """)
    procs = []
    try:
        for index, (name, hold) in enumerate((("w1", 0.35), ("w2", 0.18), ("w3", 0.10))):
            ready = tmp_path / f"ready_{name}"
            p = subprocess.Popen(
                [sys.executable, "-c", worker, name, str(hold), str(lock_dir), str(events_file), str(ready)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            procs.append(p)
            deadline = time.monotonic() + 5
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            if index == 0:
                deadline = time.monotonic() + 5
                while not events_file.exists() and time.monotonic() < deadline:
                    time.sleep(0.01)
            else:
                time.sleep(0.08)

        snap = inspect_probe_queues(900001, root=lock_dir)
        assert len(snap["probes"]) == 1 and snap["probes"][0]["busy"] is True

        for p in procs:
            out, err = p.communicate(timeout=10)
            assert p.returncode == 0, err
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
                p.wait()

    rows = [json.loads(line) for line in events_file.read_text(encoding="utf-8").splitlines()]
    acquired_order = [r["worker"] for r in rows if r["event"] == "acquired"]
    assert acquired_order == ["w1", "w2", "w3"]
    w1_rel = next(r["t"] for r in rows if r["worker"] == "w1" and r["event"] == "releasing")
    w2_acq = next(r for r in rows if r["worker"] == "w2" and r["event"] == "acquired")
    w3_acq = next(r for r in rows if r["worker"] == "w3" and r["event"] == "acquired")
    assert w2_acq["t"] >= w1_rel - 0.01 and w2_acq["waited_ms"] > 50 and w2_acq["pos"] >= 1
    assert w3_acq["waited_ms"] > w2_acq["waited_ms"] and w3_acq["pos"] >= 1

    final_snap = inspect_probe_queues(900001, root=lock_dir)
    assert final_snap["probes"][0]["busy"] is False and final_snap["probes"][0]["queue_length"] == 0


def test_sigkill_crash_releases_probe_and_dead_tickets_without_deadlock(tmp_path):
    lock_dir = tmp_path / "crash-locks"
    holder_script = textwrap.dedent("""
        import sys, time
        from pathlib import Path
        from openjlink.locking import ProbeQueueLock
        flag = Path(sys.argv[2])
        lock = ProbeQueueLock(900002, metadata={"device": "CrashHolder"}, root=Path(sys.argv[1])).acquire(timeout_s=5.0)
        flag.write_text("locked", encoding="utf-8")
        time.sleep(60)
    """)
    waiter_script = textwrap.dedent("""
        import sys
        from pathlib import Path
        from openjlink.locking import ProbeQueueLock
        flag = Path(sys.argv[2])
        def on_wait(pos, holder):
            flag.write_text(str(pos), encoding="utf-8")
        ProbeQueueLock(900002, metadata={"device": "CrashWaiter"}, root=Path(sys.argv[1])).acquire(
            timeout_s=60.0, poll_interval=0.02, on_wait=on_wait
        )
    """)
    holder_flag = tmp_path / "holder.ready"
    waiter_flag = tmp_path / "waiter.ready"
    holder = subprocess.Popen([sys.executable, "-c", holder_script, str(lock_dir), str(holder_flag)])
    waiter = None
    try:
        deadline = time.monotonic() + 5
        while not holder_flag.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert holder_flag.exists()
        waiter = subprocess.Popen([sys.executable, "-c", waiter_script, str(lock_dir), str(waiter_flag)])
        deadline = time.monotonic() + 5
        while not waiter_flag.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert waiter_flag.exists()
        waiter.kill()
        waiter.wait(timeout=5)
        holder.kill()
        holder.wait(timeout=5)
    finally:
        for proc in (waiter, holder):
            if proc and proc.poll() is None:
                proc.kill()
                proc.wait()

    t0 = time.monotonic()
    with ProbeQueueLock(900002, metadata={"device": "Survivor"}, root=lock_dir).acquire(timeout_s=2.0) as survivor:
        assert time.monotonic() - t0 < 1.0
        assert survivor.waited_ms < 500


def test_queue_limit_and_fail_fast_timeout_diagnostics(tmp_path):
    lock_dir = tmp_path / "limit-locks"
    with pytest.raises(ValueError):
        resolve_wait_timeout(-1)
    with pytest.raises(ValueError):
        resolve_wait_timeout(float("nan"))
    with pytest.raises(ValueError):
        resolve_wait_timeout(True)
    with pytest.raises(ValueError):
        resolve_queue_limit(-1)
    with pytest.raises(ValueError):
        resolve_queue_limit(True)

    holder_script = textwrap.dedent("""
        import sys, time
        from pathlib import Path
        from openjlink.locking import ProbeQueueLock
        lock = ProbeQueueLock(900003, metadata={"device": "STM32F407VG", "state_dir": "/tmp/owner-a"}, root=Path(sys.argv[1])).acquire(timeout_s=5.0)
        Path(sys.argv[2]).write_text("1", encoding="utf-8")
        time.sleep(30)
    """)
    waiter_script = textwrap.dedent("""
        import sys
        from pathlib import Path
        from openjlink.locking import ProbeQueueLock
        def on_wait(pos, holder):
            Path(sys.argv[2]).write_text(str(pos), encoding="utf-8")
        ProbeQueueLock(900003, metadata={"device": "Waiter1"}, root=Path(sys.argv[1])).acquire(
            timeout_s=30.0, queue_limit=2, poll_interval=0.02, on_wait=on_wait
        )
    """)
    h_ready = tmp_path / "h.ready"
    w_ready = tmp_path / "w.ready"
    holder = subprocess.Popen([sys.executable, "-c", holder_script, str(lock_dir), str(h_ready)])
    waiter = None
    try:
        deadline = time.monotonic() + 5
        while not h_ready.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        with pytest.raises(RuntimeError, match="STM32F407VG"):
            ProbeQueueLock(900003, root=lock_dir).acquire(timeout_s=0.0, queue_limit=4)
        with pytest.raises(RuntimeError, match="wait queue full"):
            ProbeQueueLock(900003, root=lock_dir).acquire(timeout_s=1.0, queue_limit=0)

        waiter = subprocess.Popen([sys.executable, "-c", waiter_script, str(lock_dir), str(w_ready)])
        deadline = time.monotonic() + 5
        while not w_ready.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        with pytest.raises(RuntimeError, match="wait queue full"):
            ProbeQueueLock(900003, root=lock_dir).acquire(timeout_s=1.0, queue_limit=1)
    finally:
        for proc in (waiter, holder):
            if proc and proc.poll() is not None:
                continue
            if proc:
                proc.kill()
                proc.wait()


def test_sdk_discovery_version_ordering_and_missing_sdk_error(tmp_path, monkeypatch):
    segger_root = tmp_path / "SEGGER"
    v756 = segger_root / "JLink_V756d"
    v812 = segger_root / "JLink_V812a"
    v756.mkdir(parents=True)
    v812.mkdir(parents=True)
    exact_names, _ = probe_mod._library_filenames()
    lib_name = exact_names[0]
    (v756 / lib_name).write_bytes(b"old")
    (v812 / lib_name).write_bytes(b"new")
    assert probe_mod._segger_version_key(v812) > probe_mod._segger_version_key(v756)

    monkeypatch.setenv("OPENJLINK_DLL_PATH", str(v812))
    assert probe_mod.resolve_dll_path(None) == str((v812 / lib_name).resolve())

    import pylink
    probe_mod._LIBRARIES.clear()
    monkeypatch.delenv("OPENJLINK_DLL_PATH", raising=False)
    monkeypatch.delenv("JLINK_DLL_PATH", raising=False)

    class NullFirstLibrary:
        def __init__(self, dllpath=None, use_tmpcpy=False):
            self.dllpath = dllpath

        def dll(self):
            return None if self.dllpath is None else object()

    monkeypatch.setattr(pylink.library, "Library", NullFirstLibrary)
    monkeypatch.setattr(pylink, "JLink", lambda lib=None, **kw: lib)
    monkeypatch.setattr(probe_mod, "resolve_dll_path", lambda dll_path=None, tools=None: str((v812 / lib_name).resolve()))
    loaded = probe_mod.new_probe(None)
    assert loaded.dllpath == str((v812 / lib_name).resolve())

    probe_mod._LIBRARIES.clear()
    monkeypatch.setattr(probe_mod, "resolve_dll_path", lambda dll_path=None, tools=None: None)
    with pytest.raises(RuntimeError, match="SEGGER J-Link SDK shared library not found"):
        probe_mod.new_probe(None)
    probe_mod._LIBRARIES.clear()


def test_auto_serial_selection_and_ambiguous_multi_probe_rejection(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENJLINK_LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.delenv("OPENJLINK_SERIAL", raising=False)
    p = Probe()
    w = Workbench(tmp_path / "state", factory=lambda dll: p)
    try:
        monkeypatch.setattr(w, "discover_probes", lambda dll_path=None: [{"serial": 112233, "product": "J-Link", "connection": 1}])
        res = w.connect(device="AutoDevice")
        assert res["connected"] is True and res["selection"]["serial"] == 112233 and p.serial == 112233
        w.disconnect()

        monkeypatch.setattr(
            w,
            "discover_probes",
            lambda dll_path=None: [
                {"serial": 111, "product": "J-Link", "connection": 1},
                {"serial": 222, "product": "J-Link", "connection": 1},
            ],
        )
        with pytest.raises(InputError, match="Multiple J-Link probes detected"):
            w.connect(device="AutoDevice")
    finally:
        w.close()


def test_program_watchdog_reset_preflight_validation_sdk_diag_and_sync_ops(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENJLINK_LOCK_DIR", str(tmp_path / "locks"))
    events = []

    class TrackingProbe(Probe):
        def reset(self, halt=True):
            events.append(("reset", halt))
            super().reset(halt=halt)

        def flash_file(self, path, address):
            events.append(("flash", self.running))
            super().flash_file(path, address)

    p = TrackingProbe()
    w = Workbench(tmp_path / "state", factory=lambda dll: p)
    try:
        w.connect(555666, "GenericMCU")
        img = tmp_path / "app.bin"
        img.write_bytes(b"\x01\x02\x03\x04")

        w.start_job(
            "program",
            {"path": str(img), "base_address": 0x08000000, "allowed_ranges": [{"start": 0x08000000, "end": 0x08010000}]},
            "bad-range-keys",
            confirm=True,
        )
        bad = w.wait_job("bad-range-keys", timeout_s=3.0, poll_interval=0.01)
        assert bad["state"] == "failed" and "not start/end" in bad["result"]["error"]
        assert w.quarantine is False and p.flashes == 0
        assert not list((tmp_path / "state").glob("*.bin"))

        res = dispatch(
            w,
            "program",
            {
                "path": str(img),
                "base_address": 0x08000000,
                "allowed_ranges": [{"address": 0x08000000, "size": 0x1000}],
                "reset_after": True,
                "request_id": "sync-prog-1",
                "confirm": True,
            },
        )
        assert res["verified"] is True and res["reset_before"] is True and res["reset_requested"] is True
        assert events == [("reset", True), ("flash", False), ("reset", False)]

        reused = dispatch(
            w,
            "program",
            {
                "path": str(img),
                "base_address": 0x08000000,
                "allowed_ranges": [{"address": 0x08000000, "size": 0x1000}],
                "reset_after": True,
                "request_id": "sync-prog-1",
                "confirm": True,
            },
        )
        assert reused["reused"] is True and p.flashes == 1

        rst = dispatch(w, "reset", {"halt": False, "confirm": True})
        assert rst["reset"] is True and rst["halted"] is False

        from collections import deque
        p._openjlink_diagnostics = deque(maxlen=8)

        def fail_flash(path, address):
            p._openjlink_diagnostics.append("Failed to initialize RAMCode")
            p._openjlink_diagnostics.append("Core does not stop")
            raise RuntimeError("Unspecified error.")

        p.flash_file = fail_flash
        with pytest.raises(RuntimeError, match="Failed to initialize RAMCode"):
            w.program(
                str(img),
                allowed_ranges=[{"address": 0x08000000, "size": 0x1000}],
                base_address=0x08000000,
                confirm=True,
            )
    finally:
        w.close()


def test_order_independent_verify_typedef_lookup_anon_union_and_large_struct(tmp_path, monkeypatch):
    compiler = shutil.which("arm-none-eabi-gcc")
    objcopy = shutil.which("arm-none-eabi-objcopy")
    if not compiler or not objcopy:
        pytest.skip("Optional Arm GCC fixture required")
    monkeypatch.setenv("OPENJLINK_LOCK_DIR", str(tmp_path / "locks"))
    hdr = tmp_path / "common.h"
    src1 = tmp_path / "mod1.c"
    src2 = tmp_path / "mod2.c"
    ld = tmp_path / "link.ld"
    elf = tmp_path / "fw.elf"
    bin_file = tmp_path / "fw.bin"

    hdr.write_text(
        "typedef struct {\n"
        "  unsigned int magic;\n"
        "  unsigned short count;\n"
        "  union { unsigned int raw; unsigned short half[2]; };\n"
        "} SharedHeader_t;\n",
        encoding="utf-8",
    )
    src1.write_text(
        '#include "common.h"\n'
        "struct BigContext {\n"
        "  unsigned int state;\n"
        "  unsigned int tx_count;\n"
        "  unsigned char buffer[512];\n"
        "  unsigned short crc_err;\n"
        "};\n"
        "volatile SharedHeader_t g_hdr = {0x12345678u, 7u, {0xAABBCCDDu}};\n"
        "volatile struct BigContext g_big = {3u, 42u, {0x11, 0x22, 0x33}, 9u};\n"
        "int helper_mod2(void);\n"
        "void _start(void) { while (1) { helper_mod2(); } }\n",
        encoding="utf-8",
    )
    src2.write_text(
        '#include "common.h"\n'
        "static volatile SharedHeader_t s_other = {1u, 2u, {3u}};\n"
        "int helper_mod2(void) { return (int)s_other.count; }\n",
        encoding="utf-8",
    )
    ld.write_text(
        "MEMORY { FLASH (rx) : ORIGIN = 0x08000000, LENGTH = 0x20000 RAM (rwx) : ORIGIN = 0x20000000, LENGTH = 0x4000 }\n"
        "SECTIONS {\n"
        "  .text : ALIGN(4) { *(.text .text.* .rodata*) } > FLASH\n"
        "  .data : ALIGN(4) { *(.data .data.*) } > RAM AT > FLASH\n"
        "  .bss : ALIGN(4) { *(.bss .bss.* COMMON) } > RAM\n"
        "}\n",
        encoding="utf-8",
    )
    subprocess.run(
        [compiler, "-g", "-O0", "-nostdlib", "-mcpu=cortex-m4", "-mthumb", "-T", str(ld), str(src1), str(src2), "-o", str(elf)],
        check=True,
        capture_output=True,
    )
    subprocess.run([objcopy, "-O", "binary", str(elf), str(bin_file)], check=True, capture_output=True)

    p = Probe()
    raw = bin_file.read_bytes()
    for idx, byte in enumerate(raw):
        p.mem[0x08000000 + idx] = byte

    w = Workbench(tmp_path / "state", factory=lambda dll: p)
    try:
        w.connect(888999, "Cortex-M4")
        ver_before = w.verify_image(str(bin_file), base_address=0x08000000)
        assert ver_before["verified"] is True and ver_before["symbols_verified"] is False

        loaded = w.load_symbols(str(elf))
        assert loaded["firmware_match"] == "verified" and loaded["symbols_verified"] is True

        ver_after = w.verify_image(str(bin_file), base_address=0x08000000)
        assert ver_after["generation"] == loaded["generation"]

        td_info = w.type_info("SharedHeader_t")
        assert td_info["kind"] == "type" and td_info["address"] is None and td_info["size"] >= 8
        assert [f["name"] for f in td_info["fields"]] == ["magic", "count"]

        st_info = w.type_info("struct BigContext")
        assert st_info["kind"] == "type" and st_info["size"] >= 520

        raw_info = w.type_info("g_hdr.raw")
        p.memory_write8(raw_info["address"], list((0xCAFEBABE).to_bytes(4, "little")))
        assert w.read_variable("g_hdr.raw")["value"] == 0xCAFEBABE

        big_addr = w.type_info("g_big")["address"]
        state_off = next(f["offset"] for f in st_info["fields"] if f["name"] == "state")
        tx_off = next(f["offset"] for f in st_info["fields"] if f["name"] == "tx_count")
        buf_off = next(f["offset"] for f in st_info["fields"] if f["name"] == "buffer")
        crc_off = next(f["offset"] for f in st_info["fields"] if f["name"] == "crc_err")
        p.memory_write8(big_addr + state_off, list((3).to_bytes(4, "little")))
        p.memory_write8(big_addr + tx_off, list((42).to_bytes(4, "little")))
        p.memory_write8(big_addr + buf_off, [0xAA, 0xBB] + [0] * 510)
        p.memory_write8(big_addr + crc_off, list((9).to_bytes(2, "little")))

        big_val = w.read_variable("g_big")["value"]
        assert big_val["fields"]["state"] == 3
        assert big_val["fields"]["tx_count"] == 42
        assert big_val["fields"]["crc_err"] == 9
        assert big_val["fields"]["buffer"]["size"] == 512
        assert big_val["fields"]["buffer"]["hex_prefix"].startswith("aabb")

        assert w.write_variable("g_hdr.count", 99, loaded["generation"][:12], confirm=True)["verified"] is True
    finally:
        w.close()


def test_stateless_cli_underscore_aliases_oneshot_and_idle_yield(tmp_path):
    env = {**os.environ, "OPENJLINK_LOCK_DIR": str(tmp_path / "cli-locks")}
    cmd = [sys.executable, "-m", "openjlink"]

    r_env = subprocess.run(cmd + ["inspect_environment", "--compact"], capture_output=True, text=True, env=env, check=True)
    assert json.loads(r_env.stdout)["hardware_accessed"] is False

    r_ping = subprocess.run(cmd + ["ping", "--compact"], capture_output=True, text=True, env=env, check=True)
    assert json.loads(r_ping.stdout)["state_dir"] is None

    r_q = subprocess.run(cmd + ["queue-status"], capture_output=True, text=True, env=env, check=True)
    assert json.loads(r_q.stdout)["probes"] == []

    r_schema = subprocess.run(cmd + ["schema", "start-job", "--compact"], capture_output=True, text=True, env=env, check=True)
    assert "job_operations" in json.loads(r_schema.stdout)

    bin_path = tmp_path / "tiny.bin"
    bin_path.write_bytes(b"1234")
    r_call = subprocess.run(
        cmd + ["call", "inspect-image", json.dumps({"path": str(bin_path), "base_address": 0x1000})],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    assert json.loads(r_call.stdout)["programmed_bytes"] == 4

    compiler = shutil.which("arm-none-eabi-gcc")
    if compiler:
        c_file = tmp_path / "one.c"
        elf_file = tmp_path / "one.elf"
        c_file.write_text("typedef struct { int a; short b; } Pair_t;\nvolatile Pair_t g_pair = {1, 2};\nvoid _start(void){}\n", encoding="utf-8")
        subprocess.run([compiler, "-g", "-O0", "-nostdlib", "-mcpu=cortex-m3", "-mthumb", str(c_file), "-o", str(elf_file)], check=True, capture_output=True)
        r_ti = subprocess.run(cmd + ["type_info", "--symbols", str(elf_file), "--name", "Pair_t", "--compact"], capture_output=True, text=True, env=env, check=True)
        assert json.loads(r_ti.stdout)["kind"] == "type"

    idle_driver = textwrap.dedent("""
        import json, sys
        from unittest.mock import patch
        import pylink
        from openjlink.cli import main
        from tests.test_workbench import Probe

        p = Probe()
        with patch("openjlink.session.new_probe", lambda dll_path=None, log_path=None: p):
            raise SystemExit(main())
    """)
    proc = subprocess.Popen(
        [sys.executable, "-c", idle_driver, "--state-dir", str(tmp_path / "idle-state"), "session", "--idle-timeout", "0.2"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        proc.stdin.write(json.dumps({"id": 1, "operation": "connect", "arguments": {"serial": 777111, "device": "IdleMCU"}}) + "\n")
        proc.stdin.flush()
        first = json.loads(proc.stdout.readline())
        assert first["ok"] is True and first["result"]["connected"] is True

        deadline = time.monotonic() + 3.0
        released = False
        while time.monotonic() < deadline:
            q = inspect_probe_queues(777111, root=tmp_path / "cli-locks")
            if q["probes"] and q["probes"][0]["busy"] is False:
                released = True
                break
            time.sleep(0.05)
        assert released is True

        proc.stdin.write(json.dumps({"id": 2, "operation": "device_status"}) + "\n")
        proc.stdin.flush()
        second = json.loads(proc.stdout.readline())
        assert second["ok"] is True and second["result"]["connected"] is False
    finally:
        proc.stdin.close()
        proc.wait(timeout=5)
        proc.stdout.close()
        proc.stderr.close()

    oneshot_driver = textwrap.dedent("""
        import sys
        from unittest.mock import patch
        from openjlink.cli import main
        from tests.test_workbench import Probe

        class InfoProbe(Probe):
            product_name = "J-Link"
            hardware_version = "V9"
            firmware_version = "FW"
            capabilities = 1
            class hardware_status:
                VTarget = 3300
            def core_name(self):
                return "Cortex-M4"

        p = InfoProbe()
        with patch("openjlink.session.new_probe", lambda dll_path=None, log_path=None: p), \\
             patch("openjlink.session.inventory", lambda dll_path=None: [{"serial": 334455, "product": "J-Link", "connection": 1}]):
            raise SystemExit(main())
    """)
    r_one = subprocess.run(
        [sys.executable, "-c", oneshot_driver, "probe-info", "--device", "GenericM4", "--compact"],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    info_payload = json.loads(r_one.stdout)
    assert info_payload["serial"] == 334455 and info_payload["device"] == "GenericM4" and info_payload["voltage_mv"] == 3300
    assert inspect_probe_queues(334455, root=tmp_path / "cli-locks")["probes"][0]["busy"] is False


def test_shared_state_dir_concurrent_waiting(tmp_path):
    shared_state = tmp_path / "shared-state"
    holder_code = textwrap.dedent("""
        import sys, time
        from pathlib import Path
        from openjlink.session import Workbench
        wb = Workbench(sys.argv[1], wait_timeout_s=5.0)
        try:
            Path(sys.argv[2]).write_text("1", encoding="utf-8")
            time.sleep(0.3)
        finally:
            wb.close()
    """)
    ready = tmp_path / "state_holder.ready"
    holder = subprocess.Popen([sys.executable, "-c", holder_code, str(shared_state), str(ready)])
    try:
        deadline = time.monotonic() + 5
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        wb2 = Workbench(shared_state, wait_timeout_s=5.0)
        try:
            assert wb2.owner.waited_ms > 50
            assert wb2.ping()["version"] == "0.2.0"
        finally:
            wb2.close()
    finally:
        holder.wait(timeout=5)

