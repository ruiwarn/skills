from collections import deque
import contextlib
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import sys

_LIBRARIES = {}
_DIAG_KEYWORDS = ("fail", "error", "timeout", "cannot", "could not", "not halted", "refused", "unsecure", "locked")


def _segger_version_key(path):
    p = Path(path)
    names = [p.name]
    with contextlib.suppress(OSError):
        resolved_name = p.resolve().name
        if resolved_name != p.name:
            names.insert(0, resolved_name)
    for name in names:
        m_dot = re.search(r"[Vv](\d+)\.(\d+)([A-Za-z]*)", name)
        if m_dot:
            return (1, int(m_dot.group(1)), int(m_dot.group(2)), m_dot.group(3).lower(), p.name)
        m_compact = re.search(r"[Vv](\d+)(\d{2})([A-Za-z]*)", name)
        if m_compact:
            return (1, int(m_compact.group(1)), int(m_compact.group(2)), m_compact.group(3).lower(), p.name)
        m_num = re.search(r"[Vv](\d+)([A-Za-z]*)", name)
        if m_num:
            return (1, int(m_num.group(1)), 0, m_num.group(2).lower(), p.name)
    if p.name.lower() in ("jlink", "jlink_x64", "jlink_arm64"):
        return (0, 1, 0, "", p.name)
    return (0, 0, 0, "", p.name)


def _library_filenames():
    bits = struct.calcsize("P") * 8
    arch = platform.machine().lower()
    if os.name == "nt":
        if bits == 64 and arch in ("arm64", "aarch64"):
            return ("JLink_arm64.dll", "JLink_x64.dll", "JLinkARM.dll"), ()
        if bits == 64:
            return ("JLink_x64.dll", "JLinkARM.dll"), ()
        return ("JLinkARM.dll",), ()
    if sys.platform == "darwin":
        return ("libjlinkarm.dylib",), ("libjlinkarm.*.dylib",)
    if bits == 64 and arch in ("aarch64", "arm64"):
        return ("libjlinkarm.so", "libjlinkarm_arm64.so"), ("libjlinkarm.so.*",)
    if bits == 64:
        return ("libjlinkarm.so", "libjlinkarm_x86_64.so"), ("libjlinkarm.so.*",)
    if "arm" in arch:
        return ("libjlinkarm.so", "libjlinkarm_arm.so"), ("libjlinkarm.so.*",)
    return ("libjlinkarm.so", "libjlinkarm_x86.so"), ("libjlinkarm.so.*",)


def _find_library_in_dir(directory):
    folder = Path(directory)
    if not folder.is_dir():
        return None
    exact_names, patterns = _library_filenames()
    for name in exact_names:
        candidate = folder / name
        if candidate.is_file():
            return str(candidate.resolve())
    for pattern in patterns:
        matches = sorted((p for p in folder.glob(pattern) if p.is_file()), key=_segger_version_key, reverse=True)
        if matches:
            return str(matches[0].resolve())
    return None


def _windows_registry_dirs():
    if os.name != "nt":
        return []
    found = []
    with contextlib.suppress(Exception):
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for subkey in (r"SOFTWARE\SEGGER\J-Link", r"SOFTWARE\WOW6432Node\SEGGER\J-Link"):
                with contextlib.suppress(OSError):
                    with winreg.OpenKey(hive, subkey) as key:
                        val, _ = winreg.QueryValueEx(key, "InstallPath")
                        if isinstance(val, str) and val.strip():
                            found.append(Path(val.strip()))
    return found


def discover_sdk_directories(tools=None):
    ordered = []
    seen = set()

    def add(candidate):
        if not candidate:
            return
        with contextlib.suppress(OSError):
            p = Path(candidate).expanduser()
            if p.is_file():
                p = p.parent
            if p.is_dir():
                for item in (p, p.resolve()):
                    key = str(item)
                    if key not in seen:
                        seen.add(key)
                        ordered.append(item)

    for env_name in ("OPENJLINK_DLL_PATH", "JLINK_DLL_PATH", "OPENJLINK_SDK_DIR", "JLINK_PATH"):
        raw = os.environ.get(env_name)
        if raw and raw.strip():
            add(raw.strip())

    tool_map = dict(tools or {})
    for exe_name in ("JLink.exe", "JLinkGDBServerCL.exe", "JLinkExe", "JLinkGDBServerCLExe", "JLinkGDBServer"):
        exe = tool_map.get(exe_name) or shutil.which(exe_name)
        if exe:
            add(exe)

    for reg_dir in _windows_registry_dirs():
        add(reg_dir)

    roots = []
    home = Path.home()
    if os.name == "nt":
        for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "USERPROFILE"):
            val = os.environ.get(var)
            if val:
                base = Path(val)
                roots.extend((base / "SEGGER", base / "Programs" / "SEGGER", base / "Applications" / "SEGGER"))
    elif sys.platform == "darwin":
        roots.extend((
            Path("/Applications/SEGGER"),
            home / "Applications" / "SEGGER",
            Path("/usr/local/SEGGER"),
            Path("/opt/SEGGER"),
        ))
        for cask_root in (Path("/opt/homebrew/Caskroom/segger-jlink"), Path("/usr/local/Caskroom/segger-jlink")):
            if cask_root.is_dir():
                for sub in sorted(cask_root.glob("*/*"), key=_segger_version_key, reverse=True):
                    add(sub)
    else:
        roots.extend((
            Path("/opt/SEGGER"),
            Path("/usr/local/SEGGER"),
            home / "SEGGER",
            home / ".local" / "share" / "SEGGER",
            home / "Applications" / "SEGGER",
        ))

    for root in roots:
        if root.is_dir():
            subdirs = [d for d in root.iterdir() if d.is_dir() and d.name.lower().startswith("jlink")]
            for sub in sorted(subdirs, key=_segger_version_key, reverse=True):
                add(sub)

    if os.name != "nt" and sys.platform != "darwin":
        for sys_lib in ("/usr/local/lib", "/usr/lib", "/usr/lib/x86_64-linux-gnu", "/usr/lib/aarch64-linux-gnu"):
            if _find_library_in_dir(sys_lib):
                add(sys_lib)

    return ordered


def resolve_dll_path(dll_path=None, tools=None):
    if dll_path is not None:
        p = Path(dll_path).expanduser()
        if p.is_dir():
            found = _find_library_in_dir(p)
            if found:
                return found
        return str(p.resolve())
    for env_name in ("OPENJLINK_DLL_PATH", "JLINK_DLL_PATH"):
        raw = os.environ.get(env_name)
        if raw and raw.strip():
            p = Path(raw.strip()).expanduser()
            if p.is_dir():
                found = _find_library_in_dir(p)
                if found:
                    return found
            elif p.is_file():
                return str(p.resolve())
    for folder in discover_sdk_directories(tools):
        found = _find_library_in_dir(folder)
        if found:
            return found
    return None


def discover_host_tools():
    names = ("JLink.exe", "JLinkGDBServerCL.exe", "JLinkExe", "JLinkGDBServer", "arm-none-eabi-gdb", "arm-none-eabi-gdb.exe")
    tools = {name: shutil.which(name) for name in names}
    if not any(tools.get(k) for k in ("JLink.exe", "JLinkExe", "JLinkGDBServerCL.exe", "JLinkGDBServer")):
        sdk_dirs = discover_sdk_directories()
        for key in ("JLink.exe", "JLinkGDBServerCL.exe", "JLinkExe", "JLinkGDBServer"):
            if tools.get(key) is None:
                for folder in sdk_dirs:
                    candidate = Path(folder) / key
                    if candidate.is_file() and os.access(candidate, os.X_OK if os.name != "nt" else os.R_OK):
                        tools[key] = str(candidate)
                        break
    return tools


def discover_device_databases(tools=None):
    candidates = []
    env_xml = os.environ.get("OPENJLINK_DEVICES_XML")
    if env_xml and env_xml.strip():
        candidates.append(Path(env_xml.strip()).expanduser())
    for key in ("JLink.exe", "JLinkExe"):
        tool = (tools or {}).get(key)
        if tool:
            root = Path(tool).expanduser().resolve().parent
            candidates.extend((root / "JLinkDevices.xml", root / "Devices" / "JLinkDevices.xml"))
    for folder in discover_sdk_directories(tools):
        candidates.extend((Path(folder) / "JLinkDevices.xml", Path(folder) / "Devices" / "JLinkDevices.xml"))
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            segger = Path(appdata) / "SEGGER"
            candidates.extend((segger / "JLinkDevices" / "JLinkDevices.xml", segger / "JLinkDevices.xml"))
    else:
        home = Path.home()
        for segger in (home / ".config" / "SEGGER", home / "Library" / "Application Support" / "SEGGER"):
            candidates.extend((segger / "JLinkDevices" / "JLinkDevices.xml", segger / "JLinkDevices.xml"))
    found = set()
    for candidate in candidates:
        with contextlib.suppress(OSError):
            if candidate.is_file():
                found.add(str(candidate.resolve()))
    return sorted(found)


def _clean_sdk_line(text):
    return " ".join(str(text).replace("\r", "\n").split())


def _record_diag(bucket, level, text):
    cleaned = _clean_sdk_line(text)
    if not cleaned:
        return
    low = cleaned.lower()
    if level in ("ERR", "WARN") or any(word in low for word in _DIAG_KEYWORDS):
        if not bucket or bucket[-1] != cleaned:
            bucket.append(cleaned)


def _log_writer(log_path, level, bucket):
    target = Path(log_path)

    def write(text):
        _record_diag(bucket, level, text)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as stream:
                stream.write(f"[{level}] {text}\n")
        except OSError:
            pass

    return write


def _stderr_writer(level, quiet, bucket):
    def write(text):
        _record_diag(bucket, level, text)
        if not quiet:
            print(text, file=sys.stderr)

    return write


def clear_diagnostics(probe):
    bucket = getattr(probe, "_openjlink_diagnostics", None)
    if bucket is not None:
        bucket.clear()


def drain_diagnostics(probe):
    bucket = getattr(probe, "_openjlink_diagnostics", None)
    if not bucket:
        return []
    items = list(bucket)
    bucket.clear()
    return items


def enrich_probe_error(probe, exc):
    details = drain_diagnostics(probe)
    if not details:
        return str(exc)
    base = str(exc).strip()
    joined = "; ".join(details[-3:])
    if joined.lower() in base.lower():
        return base
    return f"{base} (J-Link SDK: {joined})"


def _load_library(dll_path=None):
    import pylink
    explicit = None
    if dll_path is not None:
        explicit = resolve_dll_path(dll_path)
    else:
        for env_name in ("OPENJLINK_DLL_PATH", "JLINK_DLL_PATH"):
            if os.environ.get(env_name, "").strip():
                explicit = resolve_dll_path(None)
                break
    key = explicit or ""
    library = _LIBRARIES.get(key)
    if library is None:
        library = pylink.library.Library(dllpath=explicit, use_tmpcpy=False)
        dll_getter = getattr(library, "dll", None)
        if explicit is None and callable(dll_getter) and dll_getter() is None:
            discovered = resolve_dll_path(None)
            if discovered:
                library = _LIBRARIES.get(discovered)
                if library is None:
                    library = pylink.library.Library(dllpath=discovered, use_tmpcpy=False)
                    _LIBRARIES[discovered] = library
                dll_getter = getattr(library, "dll", None)
        if callable(dll_getter) and dll_getter() is None:
            raise RuntimeError(
                "SEGGER J-Link SDK shared library not found; install SEGGER J-Link Software Pack, "
                "add it to PATH, set OPENJLINK_DLL_PATH, or pass dll_path"
            )
        _LIBRARIES[key] = library
    return library


def new_probe(dll_path=None, log_path=None, quiet_log=False):
    import pylink
    library = _load_library(dll_path)
    diagnostics = deque(maxlen=8)
    if log_path is not None:
        log_cb = _log_writer(log_path, "LOG", diagnostics)
        warn_cb = _log_writer(log_path, "WARN", diagnostics)
        err_cb = _log_writer(log_path, "ERR", diagnostics)
    else:
        log_cb = _stderr_writer("LOG", quiet_log, diagnostics)
        warn_cb = _stderr_writer("WARN", quiet_log, diagnostics)
        err_cb = _stderr_writer("ERR", quiet_log, diagnostics)
    probe = pylink.JLink(
        lib=library,
        log=log_cb,
        error=err_cb,
        warn=warn_cb,
        unsecure_hook=lambda title, message, flags: pylink.enums.JLinkFlags.DLG_BUTTON_NO,
    )
    try:
        probe._openjlink_diagnostics = diagnostics
    except AttributeError:
        pass
    return probe


def inventory(dll_path=None):
    probe = new_probe(dll_path, quiet_log=True)
    try:
        return [{"serial": int(p.SerialNumber), "product": p.acProduct.decode(errors="replace"),
                 "connection": int(p.Connection)} for p in probe.connected_emulators()]
    finally:
        probe.close()


def identity(probe):
    return {"product": probe.product_name, "hardware": probe.hardware_version,
            "firmware": probe.firmware_version, "core": probe.core_name(),
            "voltage_mv": int(probe.hardware_status.VTarget), "halted": bool(probe.halted()),
            "capabilities": int(probe.capabilities)}
