# OpenJlink

[English](README.md) | [简体中文](README.zh-CN.md)

A general-purpose J-Link CLI for embedded developers and AI assistants across Windows, macOS, and Linux. OpenJlink provides crash-safe cross-process probe queueing, zero-config SEGGER SDK discovery, memory and symbolic variable access, watchdog-safe Flash programming verification, RTT, fault snapshots, RTOS event analysis, peripheral register inspection, and evidence capture. Each development task supplies the project's existing build system, RTOS, test entry points, and application rules.

Use direct one-shot commands, JSON calls, or a persistent CLI session.

## Install or upgrade with your AI assistant

You can share this repository for new installations or in-place upgrades. A local coding agent with terminal, filesystem, and network access can follow the request below. A repository link alone does not execute an installation, and a chat-only assistant cannot install software on your computer.

Copy this request to your coding agent:

> Install or upgrade OpenJlink v0.2.0 from https://github.com/ruiwarn/OpenJlink for my user account, including its reusable AI Skill and globally available CLI. Read this README and respect the host's installation policies.
>
> 1. Detect the operating system, CPU architecture, actual home directory, and installed AI hosts. Update every existing openjlink Skill directory already present on this machine, and ensure the current host's documented user-level Skill directory is installed (honoring symlinks and configured locations without creating duplicate conflicting copies). If the host does not support Skills, install or upgrade the CLI and report that limitation. Keep project files and unrelated skills unchanged.
> 2. Reuse compatible installed tools. If uv is missing, download and inspect the official uv 0.12.16 installer linked below, then install it for this user. Reuse a suitable Python 3.10+ interpreter; otherwise install uv-managed Python 3.13.5. Keep these dependencies outside project and system Python packages, and refresh command discovery after installation.
> 3. Download the v0.2.0 wheel and source ZIP into a user download/cache directory from the release links below and verify their SHA-256 values. Stage the ZIP, then install the contents of its OpenJlink directory as the openjlink Skill directory, with SKILL.md directly inside it. Include agents, references, scripts, and license files. Preserve intentional local edits before updating.
> 4. Install or upgrade the verified local wheel with the modbus extra using uv tool install, as shown below. This route does not require Git. Make the tool's executable directory available through persistent user PATH; use uv tool update-shell when needed and refresh the current process or open a fresh shell. A private virtual environment alone does not complete global installation.
> 5. Detect the separately installed official SEGGER J-Link Software Pack via `openjlink inspect-environment` and record its resolved SDK library, device databases, version, and architecture. If hardware support needs it and it is missing, use the official SEGGER download page; stop at required license consent, administrator interaction, or policy restrictions and report that step. Do not substitute a guessed universal SDK version, change USB drivers, or access a target to demonstrate installation. CLI/Skill installation can finish with hardware setup reported pending.
> 6. From an unrelated directory and fresh shell, without environment activation, verify `openjlink --version`, `--help`, `schema`, `inspect-environment`, and `queue-status`. Version must be 0.2.0 and the catalog must contain 58 operations. Test `ping` and `device_status` in one session without connecting. Verify host Skill discovery; refresh or restart the host if needed, otherwise report discovery pending. Report installed paths, actual versions, checks, and any blocked step. Stop on download or installation failure instead of reporting success.

Common user-level destinations; `~` means the actual user's home directory on Windows, Linux, or macOS:

| AI host | Skill destination |
|---|---|
| Codex | `~/.agents/skills/openjlink/` |
| Claude Code | `~/.claude/skills/openjlink/` |
| Gemini CLI / Antigravity | `~/.agents/skills/openjlink/` or `~/.gemini/skills/openjlink/` |
| Other hosts | Resolve their documented user-level Skill directory before installing |

Pinned release assets:

| Asset | SHA-256 |
|---|---|
| [CLI wheel](https://github.com/ruiwarn/OpenJlink/releases/download/v0.2.0/openjlink-0.2.0-py3-none-any.whl) | `ae6e124038be2ee071171a8d3c9db7131d8aac76eb6b358e27e13ef0a524d7ec` |
| [Skill/source ZIP](https://github.com/ruiwarn/OpenJlink/releases/download/v0.2.0/OpenJlink_0.2.0.zip) | `901a8f17c8892cd4ae1e0f29ae0cda815aa79f50c627eb6c371d9af5d1ceec46` |

Run this baseline from the download/cache directory containing the verified wheel. Install Python only when needed; if reusing an existing interpreter, supply its actual path to `--python` instead:

```text
uv python install 3.13.5
uv tool install --upgrade --python 3.13.5 "./openjlink-0.2.0-py3-none-any.whl[modbus]"
uv tool update-shell
openjlink --version
openjlink --help
openjlink schema
```

Official references: [uv installation](https://docs.astral.sh/uv/getting-started/installation/), pinned uv 0.12.16 installers for [Windows](https://astral.sh/uv/0.12.16/install.ps1) and [Linux/macOS](https://astral.sh/uv/0.12.16/install.sh), [managed Python](https://docs.astral.sh/uv/guides/install-python/), [SEGGER downloads](https://www.segger.com/downloads/jlink/), and Skill discovery for [Codex](https://developers.openai.com/codex/skills/), [Claude Code](https://code.claude.com/docs/en/skills), and [Gemini CLI](https://geminicli.com/docs/cli/skills/). These paths describe local hosts; remote agents install into their own execution environment unless explicitly connected to your machine.

## Installation

Requires Python 3.10+ and a separately installed SEGGER J-Link Software Pack. This repository does not distribute official DLLs, probe firmware, chip Flash algorithms, or vendor SVD files. OpenJlink automatically discovers installed SEGGER SDK shared libraries and `JLinkDevices.xml` across standard Windows, macOS, and Linux locations, `PATH`, Windows Registry, and `OPENJLINK_DLL_PATH`.

With uv installed, install or upgrade a user-wide command in an isolated tool environment:

```text
uv tool install --upgrade "openjlink[modbus] @ git+https://github.com/ruiwarn/OpenJlink.git@v0.2.0"
openjlink --version
openjlink --help
openjlink schema
```

If uv reports that its executable directory is missing from PATH, run `uv tool update-shell` and open a new shell. Verify `openjlink --version` from an unrelated directory without activating an environment.

For local source development, download the source and run these commands from its root directory:

```text
python scripts/setup_runtime.py
python scripts/run.py --help
```

This fallback creates an isolated `.venv` in that directory; it does not install a global command. To use OpenJlink as an AI Skill, install the repository in your skills directory and prefer the global CLI installation above. The skill entry point is [SKILL.md](SKILL.md).

## Using OpenJlink in a project

Install OpenJlink once and call the CLI from your project directory, or use the absolute path to the Skill's `scripts/run.py`. Build commands, image/ELF/SVD paths, target devices, and address ranges are supplied explicitly. Project firmware does not need to depend on OpenJlink or include a copy of its code.

```text
openjlink inspect-environment --compact
openjlink discover-probes
openjlink queue-status
openjlink inspect-image --path build/app.bin --base-address 0x08000000
openjlink type-info --symbols build/app.elf --name AppConfig_t --compact
openjlink read-memory --device Cortex-M4 --address 0x08000000 --size 64 --compact
openjlink schema start_job --compact
```

Replace the example device, image path, and address with the values for your project. Stateless checks (`inspect-environment`, `discover-probes`, `queue-status`, `ping`) and one-shot commands supplying `--device` or `--symbols` run directly without `--state-dir`. When only one J-Link probe is connected, `--serial` is selected automatically; pass `--serial` explicitly whenever multiple probes are attached.

### Multi-process concurrency and automatic FIFO waiting

When multiple processes, test scripts, or AI agents access the same J-Link probe concurrently, OpenJlink automatically queues contenders in strict FIFO order using crash-safe OS kernel file locks (`<tempdir>/openjlink-locks/probe-<serial>/`). Waiting processes generate zero competing USB traffic and acquire the probe immediately once the current owner disconnects or exits (including abnormal termination or `SIGKILL`).

Default wait timeout is `300s` (`--wait-timeout` / `OPENJLINK_WAIT_TIMEOUT`; set `0` for non-blocking fail-fast) and default queue capacity is `16` waiters (`--queue-limit` / `OPENJLINK_QUEUE_LIMIT`). Timeout or queue-full responses report the active holder's PID, target device, `state_dir`, and elapsed hold duration.

### Persistent sessions and batch execution

For multi-step debugging, RTT, or repeated symbolic access, use one persistent session or batch run:

```text
openjlink --state-dir .openjlink-state session
```

Send one JSON request per line and receive one immediate JSON response per line:

```json
{"id":1,"operation":"ping","arguments":{}}
{"id":2,"operation":"device_status","arguments":{}}
```

To connect, call `connect` with `device` (and `serial` when multiple probes exist), then continue sending operations to the same process's standard input. Pass `--compact` to omit boilerplate/hashes, `--batch <file|-> --stop-on-error` to execute a JSON array or JSONL batch and exit cleanly, or `--idle-timeout <seconds>` on interactive sessions to auto-release an idle probe when no job, RTT stream, or breakpoint is active. Both hyphens and underscores are accepted for CLI subcommands, `schema`, and `call`.

## Capabilities

| Development task | Operations |
|---|---|
| Diagnose connection failures, inspect probe queue, check host SDK | inspect-environment, discover-probes, queue-status, connect, probe-info |
| Build, program (watchdog-safe), reset, erase, and verify firmware | run-build, inspect-image, program, reset, erase, start-job, job-status, wait-job, verify-image, check-heartbeat |
| Inspect RAM, Flash, buffers, and configuration | read-memory, read-regions, dump-memory, write-memory, write-regions |
| Locate globals, struct/union members, typedefs, and array elements | load-symbols, search-symbols, type-info, read-variable, read-variables, write-variable, write-variables, symbolize |
| Inspect peripheral registers and bit fields | load-peripherals, list-peripherals, read-peripherals |
| Halt, step, manage breakpoints, and capture faults | debug-control, breakpoint, core-registers, fault-snapshot |
| Capture logs, exchange binary data, and record streams | rtt-start, rtt-channels, rtt-read, rtt-write, start-job, export-rtt |
| Plot, replay, detect telemetry gaps, and compare recordings | decode-packets, summarize-recording, compare-recordings, render-recording |
| Inspect RTOS threads and execution events | gdb-server-arguments, gdb-inspect, decode-systemview, analyze-events |
| Run serial, RS485, and protocol regressions | serial-ports, serial-exchange, modbus, run-build |

Run `openjlink schema` for the complete 58-operation list and current signatures. Additional guides cover [project setup](references/setup.md), [development scenarios](references/scenarios.md), [debugging](references/debugging.md), [capture](references/capture.md), [RTOS](references/rtos.md), and [protocols](references/protocol.md).

## Results and limitations

Writes, halts, resets, programming, and command transmission require existing caller authorization and explicit confirmation (`confirm=true` / `--confirm`). Synchronous `program` defaults to `reset_before=true` (reset-halt before flashing so active target watchdogs cannot abort RAMCode setup) and records every job in `jobs.sqlite3`. An `accepted` asynchronous job is not yet `completed`; if a result is `unknown`, query the original job instead of replaying it automatically. Check the Flash loader's actual erase geometry for the target before programming.

Memory addresses are currently 32-bit, instruction breakpoints use Thumb, and fault snapshots support the listed Cortex-M architectures. DWARF support covers fixed-address globals (including `file.c::symbol` static disambiguation), structure and anonymous-union/struct members, C `struct`/`union`/`enum`/`typedef` layout queries via `type-info`, one-dimensional arrays, scalar values, and shallow struct decoding up to 4096 bytes. SVD support covers non-cluster registers and bit fields; SVD writes are not provided.

Capture uses one owner and bounded jobs. RTT reads consume the target buffer. Cross-process history subscriptions, a shared live backend, pre/post-trigger ring capture, a complete graphical RTOS timeline, and SWO/ETM capture are not implemented. See [coverage and remaining work](references/coverage.md) for details and priorities.

## Development checks

```text
python -m pip install -e ".[test,modbus]"
python -m pytest -q
ruff check scripts tests --select F,E9
```

Some ELF regressions use `arm-none-eabi-gcc` and are explicitly skipped when it is unavailable. Installation and unit tests do not automatically run hardware tests. Software regression results and real probe/target acceptance are recorded separately.

## License

OpenJlink's original code is released under MIT. See [NOTICE](NOTICE) for third-party sources, dependencies, and modification details, and [LICENSES](LICENSES) for retained third-party licenses. OpenJlink is not affiliated with or endorsed by SEGGER.
