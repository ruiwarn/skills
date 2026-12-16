import hashlib
import json
import math
import time
from pathlib import Path
from openjlink.locking import (
    FileLock,
    ProbeQueueLock,
    active_locked_serials,
    inspect_probe_queues,
    resolve_queue_limit,
    resolve_wait_timeout,
)

__all__ = [
    "FileLock",
    "InputError",
    "ProbeQueueLock",
    "active_locked_serials",
    "approval",
    "file_info",
    "hex_bytes",
    "inspect_probe_queues",
    "integer",
    "memory_range",
    "number",
    "resolve_queue_limit",
    "resolve_wait_timeout",
    "timed_read",
    "write_json",
]


class InputError(ValueError):
    pass


def integer(value, minimum=0, maximum=0xFFFFFFFF):
    if type(value) is not int or not minimum <= value <= maximum:
        raise InputError(f"Expected integer in {minimum}..{maximum}")
    return value


def number(value, minimum, maximum):
    if type(value) not in (int, float) or not math.isfinite(value) or not minimum <= value <= maximum:
        raise InputError(f"Expected finite number in {minimum}..{maximum}")
    return value


def memory_range(address, size, maximum=4096):
    integer(address)
    integer(size, 1, maximum)
    if address + size > 0x100000000:
        raise InputError("Memory range exceeds 32-bit address space")


def hex_bytes(text, maximum=4096):
    if not isinstance(text, str) or len(text) > maximum * 3:
        raise InputError("Expected bounded hexadecimal text")
    try:
        data = bytes.fromhex(text)
    except ValueError as exc:
        raise InputError("Invalid hexadecimal bytes") from exc
    integer(len(data), 1, maximum)
    return data


def approval(confirm):
    if confirm is not True:
        raise InputError("Explicit authorization required: confirm=true")


def file_info(path):
    p = Path(path).expanduser().resolve(strict=True)
    if not p.is_file():
        raise InputError("Expected a regular file")
    h = hashlib.sha256()
    with p.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return {"path": str(p), "size": p.stat().st_size, "sha256": h.hexdigest()}


def write_json(path, value):
    p = Path(path)
    with p.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
    return file_info(p)


def timed_read(probe, address, size, bits=8, byte_order="little"):
    memory_range(address, size, 16 * 1024 * 1024)
    if bits not in (8, 16, 32) or byte_order not in ("little", "big"):
        raise InputError("Use 8/16/32-bit access and little/big byte order")
    width = bits // 8
    if address % width or size % width:
        raise InputError("Memory range must align with bus access width")
    start = time.monotonic_ns()
    values = getattr(probe, f"memory_read{bits}")(address, size // width)
    if len(values) * width != size:
        raise RuntimeError(f"Short read: requested {size}, received {len(values) * width}")
    data = bytes(values) if width == 1 else b"".join(value.to_bytes(width, byte_order) for value in values)
    return {"address": address, "size": size, "hex": data.hex(), "start_ns": start,
            "end_ns": time.monotonic_ns(), "clock": "host_monotonic"}
