---
name: openjlink
description: Use the OpenJlink CLI for project-independent J-Link embedded development, including connection failures, firmware that does not start, variable and peripheral inspection, RTT logs, unexpected resets, HardFaults, RTOS stalls, and protocol testing. Adapt to the current project's rules without replacing physical acceptance tests.
---

# OpenJlink

Reusable J-Link CLI for embedded targets. Supply chip, RTOS, build/test commands, image layout, ELF/SVD paths, and acceptance criteria from the current project.

## Project use

Prefer global `openjlink` (fallback: Skill `.venv` / `scripts/run.py`; see [setup](references/setup.md)). Read project rules first, establish a baseline before stimuli, and read back modified state to verify writes and cleanup.

Token-efficient usage:
- SEGGER J-Link SDK libraries (`JLink_x64.dll`, `libjlinkarm.dylib`, `libjlinkarm.so`) and `JLinkDevices.xml` are auto-discovered across standard Windows/macOS/Linux installations, `PATH`, and `OPENJLINK_DLL_PATH`; `discover-probes`, `inspect-environment`, `queue-status`, and `ping` need no `--state-dir`.
- Concurrent processes targeting the same J-Link probe automatically queue in crash-safe FIFO order (default wait up to `300s`, queue limit `16`; override via `--wait-timeout`, `--queue-limit`, `OPENJLINK_WAIT_TIMEOUT`, or `OPENJLINK_QUEUE_LIMIT`). When only one probe is attached, `serial` may be omitted.
- Use one-shot flags (`--device <MCU> [--serial <S/N>] [--symbols <elf>]`) on direct commands like `probe-info`, `read-memory`, `read-variables`, `program`, or `reset`, or run `type-info --symbols <elf> --name <var_or_typedef>` offline without `--state-dir`.
- For multi-step flows, prefer one `openjlink session --state-dir <dir> --compact --batch <file|-> --stop-on-error` process. Both hyphens and underscores work across CLI subcommands, `schema`, and `call`.
- Use synchronous `program` / `reset` / `erase` (or async `start_job` + `wait_job` for background `capture`). `program` defaults to `reset_before=true` (reset-halt before flashing to stop running watchdogs) and caches verified segments so `load_symbols` unlocks `symbols_verified` in either order.
- Use `read_variables` / `write_variables` for batched symbolic access (`>=12`-char `generation` prefix accepted), `check_heartbeat(name=...)`, `type_info` (supports globals, members, anonymous unions, and `struct`/`typedef` names), and `file.c::symbol` when statics collide across CUs.

## Route from problem

| Problem | Capabilities |
|---|---|
| Connect failure / busy probe / VREF | inspect_environment, discover_probes, queue_status, connect, probe_info |
| Program / image mismatch / startup | run_build, inspect_image, program, reset, verify_image, check_heartbeat |
| Variables, structs, typedefs, buffers | load_symbols, search_symbols, type_info, read_variables, write_variables |
| Peripheral registers / bit fields | load_peripherals, list_peripherals, read_peripherals |
| Unexpected reset / HardFault | debug_control(halt) -> core_registers, fault_snapshot, symbolize (before reset) |
| Timed traces / before-after diff | start_job(capture), summarize_recording, compare_recordings, render_recording |
| RTT logs / RTOS / Serial / Modbus | rtt_*, gdb_inspect, decode_systemview, analyze_events, serial_exchange, modbus |

Read [scenarios](references/scenarios.md), [debugging](references/debugging.md), [capture](references/capture.md), [rtos](references/rtos.md), [protocol](references/protocol.md), or [coverage](references/coverage.md) as needed.

## Boundaries

- Pass explicit `serial` whenever multiple probes are connected. Disconnect (or let one-shot/batch commands exit) so queued processes or IDE/GDB can acquire the probe; pass `--idle-timeout` on interactive `session` if unattended pipes might linger.
- `confirm=true` (`--confirm`) is required for writes, halts, resets, and programming (only within existing authorization).
- Store `state_dir`, captures, and logs (`<state_dir>/jlink.log`) in task scratch directories, never in the Skill directory.
- `start_job` acceptance is not completion: wait with `wait_job`; never replay an `unknown` job with a new `request_id`. Stop captures before exiting.
- Verify SVD read safety against vendor manuals; addresses are 32-bit and breakpoints are Thumb.

## Reporting

State target/tool versions, artifact hashes, checked scope, raw paths, and time sources. Distinguish builds, completed writes, matching readback, execution, and physical acceptance.
