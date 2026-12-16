import contextlib
import json
import math
import os
from pathlib import Path
import socket
import tempfile
import time
import uuid


DEFAULT_WAIT_TIMEOUT_S = 300.0
DEFAULT_QUEUE_LIMIT = 16


def resolve_wait_timeout(wait_timeout_s=None):
    if wait_timeout_s is not None:
        if type(wait_timeout_s) is bool or not isinstance(wait_timeout_s, (int, float)) or not math.isfinite(wait_timeout_s) or not 0 <= wait_timeout_s <= 86400:
            raise ValueError("wait_timeout_s must be a finite number in 0..86400")
        return float(wait_timeout_s)
    raw = os.environ.get("OPENJLINK_WAIT_TIMEOUT")
    if raw is not None and raw.strip():
        try:
            value = float(raw)
            if math.isfinite(value) and 0 <= value <= 86400:
                return value
        except ValueError:
            pass
    return DEFAULT_WAIT_TIMEOUT_S


def resolve_queue_limit(queue_limit=None):
    if queue_limit is not None:
        if type(queue_limit) is not int or not 0 <= queue_limit <= 4096:
            raise ValueError("queue_limit must be an integer in 0..4096")
        return queue_limit
    raw = os.environ.get("OPENJLINK_QUEUE_LIMIT")
    if raw is not None and raw.strip():
        try:
            value = int(raw, 0)
            if 0 <= value <= 4096:
                return value
        except ValueError:
            pass
    return DEFAULT_QUEUE_LIMIT


def lock_root():
    override = os.environ.get("OPENJLINK_LOCK_DIR")
    if override and override.strip():
        base = Path(override).expanduser().resolve()
    else:
        base = Path(tempfile.gettempdir()).resolve() / "openjlink-locks"
    _ensure_dir(base, shared=True)
    return base


def _ensure_dir(path, shared=False):
    path.mkdir(parents=True, exist_ok=True)
    if shared and os.name != "nt":
        with contextlib.suppress(OSError):
            os.chmod(path, 0o1777)


def _open_stream(path, create=True, shared=False):
    path = Path(path)
    _ensure_dir(path.parent, shared=shared)
    mode = 0o666 if shared else 0o600
    flags = (os.O_CREAT | os.O_RDWR) if create else os.O_RDWR
    writable = True
    try:
        fd = os.open(str(path), flags, mode)
    except PermissionError:
        if create or os.name == "nt":
            raise
        fd = os.open(str(path), os.O_RDONLY)
        writable = False
    if shared and writable and os.name != "nt":
        with contextlib.suppress(OSError):
            os.fchmod(fd, 0o666)
    stream = os.fdopen(fd, "r+b" if writable else "rb")
    if writable:
        stream.seek(0, os.SEEK_END)
        if stream.tell() == 0:
            stream.write(b"\n")
            stream.flush()
    stream.seek(0)
    return stream


def _try_lock(stream, exclusive=True):
    try:
        stream.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            flag = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
            fcntl.flock(stream.fileno(), flag | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(stream):
    with contextlib.suppress(OSError):
        stream.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _write_payload(stream, payload):
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    stream.seek(1)
    stream.write(raw)
    stream.truncate(1 + len(raw))
    stream.flush()


def _read_payload(path):
    try:
        with Path(path).open("rb") as stream:
            stream.seek(1)
            raw = stream.read(16384)
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8", errors="replace"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _probe_locked(path):
    p = Path(path)
    if not p.is_file():
        return False
    try:
        stream = _open_stream(p, create=False, shared=True)
    except OSError:
        return False
    try:
        if _try_lock(stream, exclusive=(os.name == "nt")):
            _unlock(stream)
            return False
        return True
    finally:
        stream.close()


def _reap_or_check_ticket(ticket_path):
    if not ticket_path.is_file():
        return False
    try:
        stream = _open_stream(ticket_path, create=False, shared=True)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    dead = False
    try:
        if _try_lock(stream, exclusive=(os.name == "nt")):
            dead = True
            _unlock(stream)
    finally:
        stream.close()
    if dead:
        with contextlib.suppress(OSError):
            ticket_path.unlink(missing_ok=True)
        return False
    return True


def _format_holder(info):
    if not info:
        return "unknown holder"
    parts = [f"pid={info.get('pid')}"]
    if info.get("device"):
        parts.append(f"device={info['device']}")
    if info.get("state_dir"):
        parts.append(f"state_dir={info['state_dir']}")
    started = info.get("acquired_epoch") or info.get("queued_epoch")
    if isinstance(started, (int, float)):
        parts.append(f"held_for={round(max(0.0, time.time() - started), 2)}s")
    return ", ".join(parts)


class FileLock:
    def __init__(self, path, metadata=None, shared=False):
        self.path = Path(path)
        self.metadata = dict(metadata or {})
        self.shared = shared
        self.file = None
        self.waited_ms = 0.0

    def acquire(self, timeout_s=0.0, poll_interval=0.05):
        if self.file is not None:
            return self
        start = time.monotonic()
        deadline = start + max(0.0, float(timeout_s))
        stream = _open_stream(self.path, create=True, shared=self.shared)
        try:
            while True:
                if _try_lock(stream, exclusive=True):
                    info = {"pid": os.getpid(), "host": socket.gethostname(),
                            "acquired_epoch": round(time.time(), 3), **self.metadata}
                    with contextlib.suppress(OSError):
                        _write_payload(stream, info)
                    self.file = stream
                    self.waited_ms = round((time.monotonic() - start) * 1000.0, 1)
                    return self
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    holder = _read_payload(self.path)
                    detail = f" ({_format_holder(holder)})" if holder else ""
                    raise RuntimeError(f"Resource busy: {self.path.name}{detail}")
                time.sleep(min(max(0.01, poll_interval), remaining))
        except BaseException:
            stream.close()
            raise

    def close(self):
        if self.file:
            _unlock(self.file)
            self.file.close()
            self.file = None

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *args):
        self.close()


class ProbeQueueLock:
    def __init__(self, serial, metadata=None, root=None):
        self.serial = int(serial)
        self.base = (Path(root) if root is not None else lock_root()) / f"probe-{self.serial}"
        self.metadata = dict(metadata or {})
        self.active_stream = None
        self.waited_ms = 0.0
        self.queue_position = 0

    def _live_tickets(self):
        if not self.base.is_dir():
            return []
        entries = sorted(self.base.glob("*.ticket"), key=lambda item: item.name)
        return [entry for entry in entries if entry.is_file() and _reap_or_check_ticket(entry)]

    def acquire(self, timeout_s=None, queue_limit=None, poll_interval=0.05, on_wait=None):
        if self.active_stream is not None:
            return self
        wait_timeout = resolve_wait_timeout(timeout_s)
        max_queue = resolve_queue_limit(queue_limit)
        _ensure_dir(self.base, shared=True)
        active_path = self.base / "active.lock"
        ticket_name = f"{time.monotonic_ns():020d}-{os.getpid():010d}-{uuid.uuid4().hex[:8]}.ticket"
        ticket_path = self.base / ticket_name
        start = time.monotonic()
        deadline = start + max(0.0, wait_timeout)
        ticket_stream = _open_stream(ticket_path, create=True, shared=True)
        active_stream = None
        notified = False
        try:
            if not _try_lock(ticket_stream, exclusive=True):
                raise RuntimeError(f"Unable to lock queue ticket for probe {self.serial}")
            queued_info = {"pid": os.getpid(), "host": socket.gethostname(), "serial": self.serial,
                           "queued_epoch": round(time.time(), 3), **self.metadata}
            _write_payload(ticket_stream, queued_info)
            checked_overflow_retry = False
            while True:
                live = self._live_tickets()
                names = [p.name for p in live]
                ahead = names.index(ticket_name) if ticket_name in names else len(names)
                if ahead == 0:
                    if active_stream is None:
                        active_stream = _open_stream(active_path, create=True, shared=True)
                    if _try_lock(active_stream, exclusive=True):
                        active_info = {"pid": os.getpid(), "host": socket.gethostname(), "serial": self.serial,
                                       "acquired_epoch": round(time.time(), 3), **self.metadata}
                        with contextlib.suppress(OSError):
                            _write_payload(active_stream, active_info)
                        self.active_stream = active_stream
                        active_stream = None
                        self.waited_ms = round((time.monotonic() - start) * 1000.0, 1)
                        return self
                busy = _probe_locked(active_path)
                busy_ahead = ahead + (1 if busy else 0)
                if self.queue_position == 0 and busy_ahead > 0:
                    self.queue_position = busy_ahead
                if busy_ahead > max_queue:
                    if not checked_overflow_retry and os.name == "nt":
                        checked_overflow_retry = True
                        time.sleep(0.01)
                        continue
                    holder = _read_payload(active_path)
                    raise RuntimeError(
                        f"Probe {self.serial} wait queue full (queue_limit={max_queue}, queued={busy_ahead}, {_format_holder(holder)})"
                    )
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    holder = _read_payload(active_path)
                    raise RuntimeError(
                        f"Probe {self.serial} busy after waiting {round(time.monotonic() - start, 2)}s "
                        f"(queue_position={busy_ahead}, {_format_holder(holder)})"
                    )
                if not notified and on_wait is not None:
                    notified = True
                    holder = _read_payload(active_path)
                    on_wait(busy_ahead, holder)
                sleep_s = min(max(0.02, poll_interval), remaining, 0.25)
                time.sleep(sleep_s)
        finally:
            if active_stream is not None:
                _unlock(active_stream)
                active_stream.close()
            _unlock(ticket_stream)
            ticket_stream.close()
            with contextlib.suppress(OSError):
                ticket_path.unlink(missing_ok=True)

    def close(self):
        if self.active_stream is not None:
            _unlock(self.active_stream)
            self.active_stream.close()
            self.active_stream = None

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *args):
        self.close()


def inspect_probe_queues(serial=None, root=None):
    base = Path(root) if root is not None else lock_root()
    now = time.time()
    dirs = []
    if serial is not None:
        candidate = base / f"probe-{int(serial)}"
        if candidate.is_dir():
            dirs.append((int(serial), candidate))
    elif base.is_dir():
        for entry in sorted(base.glob("probe-*"), key=lambda item: item.name):
            if entry.is_dir():
                suffix = entry.name[len("probe-"):]
                if suffix.isdigit():
                    dirs.append((int(suffix), entry))
    probes = []
    for probe_serial, folder in dirs:
        active_path = folder / "active.lock"
        busy = _probe_locked(active_path)
        holder = None
        if busy:
            raw_holder = _read_payload(active_path)
            started = raw_holder.get("acquired_epoch")
            holder = {**raw_holder, "held_for_s": round(max(0.0, now - started), 2) if isinstance(started, (int, float)) else None}
        waiters = []
        for ticket in sorted(folder.glob("*.ticket"), key=lambda item: item.name):
            if _reap_or_check_ticket(ticket):
                info = _read_payload(ticket)
                queued = info.get("queued_epoch")
                waiters.append({**info, "waiting_for_s": round(max(0.0, now - queued), 2) if isinstance(queued, (int, float)) else None})
        if busy or waiters or serial is not None:
            probes.append({"serial": probe_serial, "busy": busy, "holder": holder,
                           "queue_length": len(waiters), "waiters": waiters})
    return {"lock_dir": str(base), "probes": probes}


def active_locked_serials(root=None):
    status = inspect_probe_queues(root=root)
    return [item["serial"] for item in status["probes"] if item["busy"] or item["queue_length"] > 0]
