import argparse
import inspect
import json
import os
from pathlib import Path
import queue
import sys
import threading
import types
import typing
from openjlink import __version__
from openjlink.api import ACCEPTS_SYMBOLS, EXTRAS, NEEDS_PROBE, OFFLINE, STATELESS, call, catalog, signature
from openjlink.compact import compact_result, compact_schema
from openjlink.session import Workbench


def emit(value, compact=False):
    kwargs = {"separators": (",", ":")} if compact else {}
    print(json.dumps(value, ensure_ascii=False, allow_nan=False, **kwargs), flush=True)


def _resolve_idle_timeout(value):
    if value is not None:
        return max(0.0, float(value))
    raw = os.environ.get("OPENJLINK_IDLE_TIMEOUT")
    if raw and raw.strip():
        try:
            return max(0.0, float(raw))
        except ValueError:
            pass
    return 0.0


def _iter_requests(batch_arg, workbench=None, idle_timeout_s=0.0):
    if batch_arg is None:
        if idle_timeout_s <= 0 or workbench is None:
            for line in sys.stdin:
                yield None, line
            return
        inbox = queue.Queue()

        def reader():
            try:
                for line in sys.stdin:
                    inbox.put(line)
            finally:
                inbox.put(None)

        threading.Thread(target=reader, daemon=True).start()
        while True:
            try:
                item = inbox.get(timeout=idle_timeout_s)
            except queue.Empty:
                if (
                    workbench.probe is not None
                    and workbench.job_active is None
                    and not workbench.rtt
                    and not workbench.breakpoints
                ):
                    with workbench.gate:
                        if (
                            workbench.probe is not None
                            and workbench.job_active is None
                            and not workbench.rtt
                            and not workbench.breakpoints
                        ):
                            workbench.disconnect()
                continue
            if item is None:
                return
            yield None, item
    raw = sys.stdin.read() if batch_arg == "-" else Path(batch_arg).read_text(encoding="utf-8-sig")
    if raw.lstrip().startswith("["):
        items = json.loads(raw)
        if not isinstance(items, list):
            raise ValueError("Batch input requires a JSON array or JSONL")
        for index, item in enumerate(items, 1):
            yield index, item
        return
    for index, line in enumerate((ln for ln in raw.splitlines() if ln.strip()), 1):
        yield index, line


def argument_type(annotation):
    if typing.get_origin(annotation) in (typing.Union, types.UnionType):
        choices = [a for a in typing.get_args(annotation) if a is not type(None)]
        return argument_type(choices[0]) if len(choices) == 1 else json.loads
    if annotation is int:
        return lambda value: int(value, 0)
    return annotation if annotation in (str, float) else json.loads


def _normalize_argv(argv, valid_subcommands, valid_operations):
    out = list(argv)
    skip_next = False
    opts_with_value = {"--state-dir", "--wait-timeout", "--queue-limit"}
    sub_idx = None
    for idx, token in enumerate(out):
        if skip_next:
            skip_next = False
            continue
        if token in opts_with_value:
            skip_next = True
            continue
        if token.startswith("-"):
            continue
        hyphenated = token.replace("_", "-")
        if token != hyphenated and hyphenated in valid_subcommands:
            out[idx] = hyphenated
        sub_idx = idx
        break
    if sub_idx is not None and out[sub_idx] in ("schema", "call"):
        call_opts = opts_with_value | {"--args", "--device", "--serial", "--interface", "--speed-khz", "--dll-path", "--devices-xml-path", "--symbols"}
        skip_next = False
        for j in range(sub_idx + 1, len(out)):
            tok = out[j]
            if skip_next:
                skip_next = False
                continue
            if tok in call_opts:
                skip_next = True
                continue
            if tok.startswith("-"):
                continue
            underscored = tok.replace("-", "_")
            if tok != underscored and underscored in valid_operations:
                out[j] = underscored
            break
    return out


def _add_common_flags(subparser, state_help, compact_help, wait_help, queue_help, existing=()):
    if "state_dir" not in existing:
        subparser.add_argument("--state-dir", default=argparse.SUPPRESS, help=state_help)
    if "compact" not in existing:
        subparser.add_argument("--compact", action="store_true", default=argparse.SUPPRESS, help=compact_help)
    if "wait_timeout" not in existing:
        subparser.add_argument("--wait-timeout", type=float, default=argparse.SUPPRESS, help=wait_help)
    if "queue_limit" not in existing:
        subparser.add_argument("--queue-limit", type=lambda v: int(v, 0), default=argparse.SUPPRESS, help=queue_help)


def _add_oneshot_flags(subparser, existing_params, allow_probe, allow_symbols):
    if allow_probe:
        group = subparser.add_argument_group("one-shot target connection (optional)")
        if "device" not in existing_params:
            group.add_argument("--device", dest="_conn_device", default=None, help="Connect to target device for this single command")
        if "serial" not in existing_params:
            group.add_argument("--serial", dest="_conn_serial", type=lambda v: int(v, 0), default=None, help="Probe serial (optional when single probe connected)")
        if "interface" not in existing_params:
            group.add_argument("--interface", dest="_conn_interface", choices=("SWD", "JTAG"), default="SWD", help="Debug interface (SWD or JTAG)")
        if "speed_khz" not in existing_params:
            group.add_argument("--speed-khz", dest="_conn_speed_khz", type=lambda v: int(v, 0), default=1000, help="Debug clock speed in kHz")
        if "dll_path" not in existing_params:
            group.add_argument("--dll-path", dest="_conn_dll_path", default=None, help="Explicit SEGGER SDK shared library path")
        if "devices_xml_path" not in existing_params:
            group.add_argument("--devices-xml-path", dest="_conn_devices_xml_path", default=None, help="Explicit JLinkDevices.xml path")
    if allow_symbols and "symbols" not in existing_params:
        subparser.add_argument("--symbols", dest="_conn_symbols", default=None, help="Load ELF/AXF symbols before running this command")


def main(argv=None):
    sys.stdin.reconfigure(encoding="utf-8-sig")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    state_help = "Writable task state directory for sessions/jobs"
    compact_help = "Omit repeated hashes, timestamps, and boilerplate prose"
    wait_help = "Max seconds to wait in FIFO queue when probe/state is busy (0 for fail-fast)"
    queue_help = "Max queued processes allowed per probe"
    ops = catalog()
    parser = argparse.ArgumentParser(prog="openjlink")
    parser.add_argument("--version", action="version", version="OpenJlink " + __version__)
    parser.add_argument("--state-dir", help=state_help)
    parser.add_argument("--compact", action="store_true", default=False, help=compact_help)
    parser.add_argument("--wait-timeout", type=float, default=None, help=wait_help)
    parser.add_argument("--queue-limit", type=lambda v: int(v, 0), default=None, help=queue_help)
    sub = parser.add_subparsers(dest="mode", required=True)
    schema = sub.add_parser("schema")
    schema.add_argument("--compact", action="store_true", default=argparse.SUPPRESS, help=compact_help)
    schema.add_argument("operation", nargs="?", choices=list(ops))
    single = sub.add_parser("call")
    _add_common_flags(single, state_help, compact_help, wait_help, queue_help)
    single.add_argument("operation", choices=list(ops))
    single.add_argument("inline_args", nargs="?", default=None, help="Optional positional JSON object or @UTF-8-file.json")
    single.add_argument("--args", default=None, help="JSON object or @UTF-8-file.json")
    _add_oneshot_flags(single, set(), allow_probe=True, allow_symbols=True)
    session_parser = sub.add_parser(
        "session",
        help="Persistent newline JSON requests and immediate responses",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Persistent newline-delimited JSON-RPC over stdin/stdout (keeps connect/load_symbols state).",
        epilog='Request:  {"id": 1, "operation": "connect", "arguments": {"device": "Cortex-M4"}}\nResponse: {"id": 1, "ok": true, "result": {...}}',
    )
    _add_common_flags(session_parser, state_help, compact_help, wait_help, queue_help)
    session_parser.add_argument("--batch", default=None, help="JSON array or JSONL file path (or - for stdin)")
    session_parser.add_argument("--stop-on-error", action="store_true", default=False, help="Stop batch on first error and exit 1")
    session_parser.add_argument("--idle-timeout", type=float, default=None, help="Auto-disconnect idle interactive probe after N seconds")
    valid_subcommands = {"schema", "call", "session"}
    for name, info in ops.items():
        cmd_name = name.replace("_", "-")
        valid_subcommands.add(cmd_name)
        direct = sub.add_parser(cmd_name, help=info["description"])
        direct.set_defaults(operation=name)
        sig_params = signature(name).parameters
        _add_common_flags(direct, state_help, compact_help, wait_help, queue_help, existing=set(sig_params))
        for parameter in sig_params.values():
            options = {"dest": parameter.name}
            if parameter.annotation is bool:
                options["action"] = argparse.BooleanOptionalAction
            else:
                options["type"] = argument_type(parameter.annotation)
            if parameter.default is inspect.Parameter.empty:
                options["required"] = True
            else:
                options["default"] = parameter.default
            direct.add_argument("--" + parameter.name.replace("_", "-"), **options)
        _add_oneshot_flags(
            direct,
            set(sig_params),
            allow_probe=name in NEEDS_PROBE,
            allow_symbols=name in ACCEPTS_SYMBOLS,
        )
    raw_argv = sys.argv[1:] if argv is None else list(argv)
    args = parser.parse_args(_normalize_argv(raw_argv, valid_subcommands, set(ops)))
    if args.mode == "schema":
        data = ops[args.operation] if args.operation else ops
        if args.compact:
            data = compact_schema(data, args.operation)
        emit(data, compact=args.compact)
        return 0
    try:
        conn_device = getattr(args, "_conn_device", None)
        conn_symbols = getattr(args, "_conn_symbols", None)
        if args.mode != "session":
            if args.mode == "call":
                if args.args is not None and args.inline_args is not None:
                    raise ValueError("Supply either --args or positional JSON, not both")
                chosen_args = args.args if args.args is not None else (args.inline_args if args.inline_args is not None else "{}")
                raw = Path(chosen_args[1:]).read_text(encoding="utf-8-sig") if chosen_args.startswith("@") else chosen_args
                values = json.loads(raw)
            else:
                values = {p: getattr(args, p) for p in signature(args.operation).parameters}
            if not isinstance(values, dict):
                raise ValueError("Arguments require a JSON object")
            if args.operation in OFFLINE:
                function = EXTRAS[args.operation][0]
                inspect.signature(function).bind(**values)
                result = function(**values)
                if args.compact:
                    result = compact_result(args.operation, result)
                emit(result, compact=args.compact)
                return 0
            if args.operation in STATELESS and not args.state_dir:
                function = STATELESS[args.operation]
                inspect.signature(function).bind(**values)
                result = function(**values)
                if args.compact:
                    result = compact_result(args.operation, result)
                emit(result, compact=args.compact)
                return 0
            if args.operation == "erase" and conn_device is None and isinstance(values.get("device"), str):
                conn_device = values["device"]
            if conn_device is None and getattr(args, "_conn_serial", None) is not None:
                env_dev = os.environ.get("OPENJLINK_DEVICE", "").strip()
                if env_dev:
                    conn_device = env_dev
                else:
                    raise ValueError("--device is required when connecting with --serial")
        oneshot_ready = args.mode != "session" and (conn_device is not None or conn_symbols is not None)
        if not args.state_dir and not oneshot_ready:
            raise ValueError("--state-dir is required for this operation")
        workbench = Workbench(
            args.state_dir,
            wait_timeout_s=args.wait_timeout,
            queue_limit=args.queue_limit,
        )
        try:
            if args.mode != "session":
                if conn_symbols is not None:
                    workbench.load_symbols(conn_symbols)
                if conn_device is not None:
                    workbench.connect(
                        serial=getattr(args, "_conn_serial", None),
                        device=conn_device,
                        interface=getattr(args, "_conn_interface", "SWD"),
                        speed_khz=getattr(args, "_conn_speed_khz", 1000),
                        dll_path=getattr(args, "_conn_dll_path", None),
                        devices_xml_path=getattr(args, "_conn_devices_xml_path", None),
                        wait_timeout_s=args.wait_timeout,
                        queue_limit=args.queue_limit,
                    )
                result = call(workbench, args.operation, values)
                failed = isinstance(result, dict) and result.get("ok") is False
                if args.compact:
                    result = compact_result(args.operation, result)
                emit(result, compact=args.compact)
                return int(failed)
            had_error = False
            idle_timeout = _resolve_idle_timeout(args.idle_timeout)
            for default_id, item in _iter_requests(args.batch, workbench=workbench, idle_timeout_s=idle_timeout):
                request_id = default_id
                try:
                    request = json.loads(item) if isinstance(item, str) else item
                    if not isinstance(request, dict):
                        raise ValueError("Request must be a JSON object")
                    request_id = request.get("id", default_id)
                    operation = request["operation"]
                    result = call(workbench, operation, request.get("arguments", {}))
                    ok = not (isinstance(result, dict) and result.get("ok") is False)
                    if args.compact:
                        result = compact_result(operation, result)
                    emit({"id": request_id, "ok": ok, "result": result}, compact=args.compact)
                except Exception as exc:
                    ok = False
                    emit({"id": request_id, "ok": False, "error": type(exc).__name__, "message": str(exc), "retry_safe": False}, compact=args.compact)
                if not ok:
                    had_error = True
                    if args.stop_on_error:
                        break
            if args.stop_on_error and had_error:
                return 1
        finally:
            workbench.close()
    except Exception as exc:
        emit({"ok": False, "error": type(exc).__name__, "message": str(exc), "retry_safe": False}, compact=args.compact)
        return 1
    return 0
