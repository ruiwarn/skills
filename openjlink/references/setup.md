# CLI installation and project use

Requires Python 3.10+ and a separately installed SEGGER J-Link Software Pack. Project firmware does not need a build dependency on OpenJlink.

## Install once, use across projects

Install a persistent user-wide command with uv. Its tool environment keeps dependencies separate from project and system Python packages:

```text
uv tool install --upgrade "openjlink[modbus] @ git+https://github.com/ruiwarn/OpenJlink.git@v0.2.0"
openjlink --version
openjlink --help
```

If uv reports that its executable directory is missing from PATH, run `uv tool update-shell` and open a new shell. Verify command discovery and execution from a directory unrelated to the source or Skill, without environment activation. Do not report global installation complete when only an absolute Skill path or a private `.venv` works. Do not replace an unrelated command with the same name without checking its owner.

For a source-development fallback, `python scripts/setup_runtime.py` creates the Skill's private `.venv`, and `python <absolute-OpenJlink-directory>/scripts/run.py ...` uses it. This fallback does not install a global command. Skill locations can differ across Windows, Linux, and macOS; resolve this fallback from the actual installation directory rather than hardcoding one machine's path. Stop on installation failure instead of modifying system Python packages.

OpenJlink automatically discovers installed SEGGER J-Link shared libraries (`JLink_x64.dll` / `JLink_arm64.dll` / `JLinkARM.dll` on Windows, `libjlinkarm.dylib` on macOS, `libjlinkarm.so` on Linux) and `JLinkDevices.xml` across `PATH`, Windows Registry, `/Applications/SEGGER`, `~/Applications/SEGGER`, `/opt/SEGGER`, and `OPENJLINK_DLL_PATH` / `OPENJLINK_DEVICES_XML`.

## Command forms and one-shot execution

```text
openjlink --version
openjlink schema --compact
openjlink inspect-environment --compact
openjlink discover-probes
openjlink queue-status
openjlink inspect-image --path build/app.bin --base-address 0x08000000
openjlink type-info --symbols build/app.elf --name AppConfig_t --compact
openjlink probe-info --device Cortex-M4 --compact
openjlink read-memory --device Cortex-M4 --address 0x08000000 --size 64 --compact
openjlink program --device Cortex-M4 --path build/app.bin --base-address 0x08000000 --allowed-ranges '[{"address":134217728,"size":131072}]' --reset-after --confirm
openjlink --state-dir .openjlink-state --compact session --batch requests.jsonl --stop-on-error
```

CLI subcommands, `schema`, and `call` accept both hyphens and underscores (`read-memory` or `read_memory`). Integers on CLI flags accept the `0x` prefix; JSON payloads use standard decimal numbers. `inspect-environment`, `discover-probes`, `queue-status`, `ping`, offline image/recording analysis, and one-shot commands supplying `--device` or `--symbols` do not require `--state-dir`.

## Cross-process concurrency and FIFO probe queue

When multiple processes or agents target the same J-Link probe concurrently, OpenJlink serializes hardware access through a crash-safe OS file-lock FIFO ticket queue under `OPENJLINK_LOCK_DIR` (default `<tempdir>/openjlink-locks/probe-<serial>/`):

- If another OpenJlink process is actively using the probe, new contenders automatically wait in strict FIFO order without generating competing USB traffic, then acquire the probe as soon as the previous owner disconnects or exits.
- If a holding or waiting process crashes or receives `SIGKILL`, the OS kernel releases its file descriptor lock immediately and dead queue tickets are reaped automatically without deadlocks.
- Default wait timeout is `300s` (`--wait-timeout` / `wait_timeout_s` / `OPENJLINK_WAIT_TIMEOUT`; `0` fails fast immediately if busy). Default queue capacity is `16` waiting contenders (`--queue-limit` / `queue_limit` / `OPENJLINK_QUEUE_LIMIT`).
- `connect` reports `waited_ms` and `queue_position`. Timeout or queue-full errors report the active holder's `pid`, `device`, `state_dir`, and `held_for` duration. Use `openjlink queue-status` to inspect active holders and queued waiters at any time.
- When exactly one J-Link probe is connected, `serial` may be omitted; when multiple probes are connected, `serial` is required so operations never target the wrong board.

## Persistent hardware sessions

One `session` process accepts one JSON request per line and immediately emits one JSON response per line (`{"id": 1, "operation": "ping", "arguments": {}}`). Pass `--idle-timeout <seconds>` (or `OPENJLINK_IDLE_TIMEOUT`) on interactive sessions if an unattended open stdin pipe should automatically release the probe after inactivity when no job, RTT stream, or breakpoint is active.

Protocol and hardware errors return `ok=false`. A failed single call exits nonzero (`--stop-on-error` exits nonzero on the first failed batch step); an interactive session continues accepting requests, so callers must inspect `ok` on every response.

Closing input ends the session, waits for submitted jobs, disconnects the probe, and releases the probe queue lock. Long-job status persists in `state_dir/jobs.sqlite3`. If saving a job result fails, `job_status` reports `state=unknown`, `persisted=false`, and `persistence_error`; restore storage before restarting and never replay an `unknown` job under a new ID.
