# OpenJlink

[English](README.md) | [简体中文](README.zh-CN.md)

跨 Windows、macOS 与 Linux 的通用嵌入式 J-Link CLI，同时面向开发者与 AI 编程助手。提供崩溃零死锁的多进程探针并发排队、SEGGER SDK 与器件库零配置自动发现、内存与符号化变量读写、防看门狗干扰的烧录校验、RTT、故障快照、RTOS 事件分析、外设寄存器查看和证据采集能力。工程已有的构建系统、RTOS、测试入口和业务规则由具体开发任务提供。

支持单条命令即连即用、JSON 调用和持久会话，不需要额外的工具协议常驻服务。

## 交给 AI 安装或升级

可以把本仓库直接分享给同事用于首次安装或原地升级。拥有终端、文件和网络权限的本地编程 AI 可以按下面的指令自动完成。单独发链接不会触发执行；纯网页聊天界面的 AI 无法在你的电脑上安装软件。

把下面这段话复制给你的编程 AI：

> 请从 https://github.com/ruiwarn/OpenJlink 为当前用户安装或升级到 OpenJlink v0.2.0，包括可复用的 AI Skill 和全局 CLI。先阅读本 README，并遵守当前环境的安装规则。
>
> 1. 检测操作系统、CPU 架构、真实用户主目录以及本机已安装的 AI 宿主。同步更新本机已存在的所有 openjlink Skill 目录，并确保当前宿主文档规定的用户级 Skill 目录已就位（尊重已有软链接与配置位置，避免制造重复冲突副本）。宿主不支持 Skill 时，仍安装或升级 CLI 并明确说明限制。保持工程文件和其他 Skill 不变。
> 2. 复用已经安装且兼容的工具。如果缺少 uv，下载并检查下方官方 uv 0.12.16 安装器，再安装到当前用户环境。复用合适的 Python 3.10+；没有时安装由 uv 管理的 Python 3.13.5。依赖与工程、系统 Python 包隔离，安装后刷新命令查找路径。
> 3. 从下方发布链接将 v0.2.0 wheel 和源码 ZIP 下载到用户下载/缓存目录，核对 SHA-256。先解压到临时位置，再将 ZIP 中 OpenJlink 目录的内容安装到 openjlink Skill 目录，确保 SKILL.md 就在该目录下，包含 agents、references、scripts 和许可文件。更新前保留用户有意修改的本地配置。
> 4. 按下方命令使用 uv tool install 安装或升级已校验的本地 wheel 和 modbus 扩展；这条路径不需要 Git。让命令目录进入持久用户 PATH；需要时运行 uv tool update-shell，并刷新当前进程或打开新终端。只建立私有虚拟环境不算完成全局安装。
> 5. 通过 `openjlink inspect-environment` 检查用户安装的官方 SEGGER J-Link Software Pack，记录自动解析出的 SDK 动态库、器件库、版本和架构。如果硬件使用需要它且尚未安装，引导使用 SEGGER 官方下载页；遇到必须由用户确认的许可、管理员交互或环境限制时，停在该步骤并说明情况。不要猜通用 SDK 版本，不要更换 USB 驱动，也不要操作目标板来证明安装成功。可以完成 CLI/Skill 安装并单列硬件环境待处理。
> 6. 在无关目录、新终端、不激活虚拟环境的情况下，验证 `openjlink --version`、`--help`、`schema`、`inspect-environment` 和 `queue-status`。版本应为 0.2.0，清单应包含 58 项操作。在同一 session 中测试 `ping` 与 `device_status`，全程不连接目标。确认宿主能够发现 Skill；需要时刷新或重启宿主，否则报告发现状态待确认。报告安装路径、实际版本、验证结果和未完成步骤。下载或安装失败时停止，不要报告成功。

常见用户级目录如下；`~` 表示 Windows、Linux 或 macOS 中当前用户的真实主目录：

| AI 宿主 | Skill 安装位置 |
|---|---|
| Codex | `~/.agents/skills/openjlink/` |
| Claude Code | `~/.claude/skills/openjlink/` |
| Gemini CLI / Antigravity | `~/.agents/skills/openjlink/` 或 `~/.gemini/skills/openjlink/` |
| 其他宿主 | 安装前查询其文档规定的用户级 Skill 目录 |

固定版本发布文件：

| 文件 | SHA-256 |
|---|---|
| [CLI wheel](https://github.com/ruiwarn/OpenJlink/releases/download/v0.2.0/openjlink-0.2.0-py3-none-any.whl) | `ae6e124038be2ee071171a8d3c9db7131d8aac76eb6b358e27e13ef0a524d7ec` |
| [Skill/源码 ZIP](https://github.com/ruiwarn/OpenJlink/releases/download/v0.2.0/OpenJlink_0.2.0.zip) | `901a8f17c8892cd4ae1e0f29ae0cda815aa79f50c627eb6c371d9af5d1ceec46` |

在存放已校验 wheel 的下载/缓存目录中运行以下基准命令。仅在需要时补装 Python；复用已有解释器时，将 `--python` 参数换成它的实际路径：

```text
uv python install 3.13.5
uv tool install --upgrade --python 3.13.5 "./openjlink-0.2.0-py3-none-any.whl[modbus]"
uv tool update-shell
openjlink --version
openjlink --help
openjlink schema
```

官方依据：[uv 安装说明](https://docs.astral.sh/uv/getting-started/installation/)、固定 uv 0.12.16 的 [Windows 安装器](https://astral.sh/uv/0.12.16/install.ps1)与 [Linux/macOS 安装器](https://astral.sh/uv/0.12.16/install.sh)、[Python 管理](https://docs.astral.sh/uv/guides/install-python/)、[SEGGER 下载](https://www.segger.com/downloads/jlink/)，以及 [Codex](https://developers.openai.com/codex/skills/)、[Claude Code](https://code.claude.com/docs/en/skills)、[Gemini CLI](https://geminicli.com/docs/cli/skills/) 的 Skill 发现说明。上述目录面向本地宿主；远程 AI 默认安装到它自己的执行环境，除非已经明确连接到你的电脑。

## 安装

要求 Python 3.10+，以及用户自行安装的 SEGGER J-Link Software Pack。本仓库不包含官方 DLL、探针固件、芯片 Flash 算法或厂商 SVD 文件。OpenJlink 会在 Windows、macOS、Linux 标准安装目录、`PATH`、Windows 注册表及 `OPENJLINK_DLL_PATH` 中自动定位 SEGGER 动态库与 `JLinkDevices.xml`。

已安装 uv 时，通过独立工具环境安装或升级用户级全局命令：

```text
uv tool install --upgrade "openjlink[modbus] @ git+https://github.com/ruiwarn/OpenJlink.git@v0.2.0"
openjlink --version
openjlink --help
openjlink schema
```

如果 uv 提示命令目录不在 PATH 中，运行 `uv tool update-shell` 后重新打开终端。在无关目录、不激活虚拟环境的情况下验证 `openjlink --version`。

本地源码开发时，也可在下载的源码根目录执行：

```text
python scripts/setup_runtime.py
python scripts/run.py --help
```

这种备用方式使用本目录自己的 `.venv`，不会安装全局命令。作为 AI Skill 使用时，将本仓库安装到技能目录，优先使用上述全局 CLI 安装方式；入口是 [SKILL.md](SKILL.md)。

## 工程中使用

不需要把工具代码复制进每个工程。在工程目录直接调用全局 CLI，或使用 Skill 中 `scripts/run.py` 的绝对路径。构建命令、镜像/ELF/SVD、目标芯片型号和地址范围均显式传入。

```text
openjlink inspect-environment --compact
openjlink discover-probes
openjlink queue-status
openjlink inspect-image --path build/app.bin --base-address 0x08000000
openjlink type-info --symbols build/app.elf --name AppConfig_t --compact
openjlink read-memory --device Cortex-M4 --address 0x08000000 --size 64 --compact
openjlink schema start_job --compact
```

示例目标芯片、镜像路径和地址请换成当前工程实际值。无状态探测（`inspect-environment`、`discover-probes`、`queue-status`、`ping`）以及附带 `--device` 或 `--symbols` 的单次直连命令均可直接执行，无需手动传 `--state-dir`。主机只插了 1 个 J-Link 时会自动选用该探针；插有多个探针时必须显式传 `--serial` 以防误连。

### 多进程并发竞态与自动 FIFO 排队

当多个进程、测试脚本或 AI 助手同时访问同一个 J-Link 探针时，OpenJlink 会基于跨平台内核文件锁（默认 `<tempdir>/openjlink-locks/probe-<serial>/`）自动进入严格先来后到（FIFO）排队队列：等待期间不产生任何争抢 USB 的通信，前一个进程一旦 `disconnect` 或退出（含崩溃或被 `SIGKILL` 强杀），内核瞬时释锁、自动清理死票据并由队首进程无缝接管。

默认最长等待 `300s`（可通过 `--wait-timeout` 或 `OPENJLINK_WAIT_TIMEOUT` 调整，设 `0` 则忙时立即失败），默认单探针最多排队 `16` 个等待进程（`--queue-limit` / `OPENJLINK_QUEUE_LIMIT`）。等待超时或队满时会直接报出当前占用者的 PID、目标芯片、`state_dir` 和占用时长，随时可用 `openjlink queue-status` 查看实时队列。

### 持久会话与批量执行

需要连续多步调试、RTT 或高频符号读写时，使用持久进程或批处理模式：

```text
openjlink --state-dir .openjlink-state session
```

输入每行一个 JSON 请求，输出每行一个即时响应：

```json
{"id":1,"operation":"ping","arguments":{}}
{"id":2,"operation":"device_status","arguments":{}}
```

连接目标使用 `connect`（提供 `device`，多探针时提供 `serial`），后续操作继续写入该进程标准输入。传入 `--compact` 可省略重复模板字段与长哈希，传入 `--batch <file|-> --stop-on-error` 可一次性执行 JSON 数组或 JSONL 批处理后退出并释放探针，交互式会话也可传 `--idle-timeout <秒>` 在无任务/无断点/无 RTT 且长时间空闲时自动让出探针。CLI 子命令、`schema` 与 `call` 均同时兼容连字符与下划线写法。

## 能做什么

| 开发场景 | 操作 |
|---|---|
| 连不上、查看探针并发排队、核对主机 SDK | inspect-environment、discover-probes、queue-status、connect、probe-info |
| 编译、防看门狗烧录、复位、擦除与程序核对 | run-build、inspect-image、program、reset、erase、start-job、job-status、wait-job、verify-image、check-heartbeat |
| 查看 RAM、Flash、缓冲和配置 | read-memory、read-regions、dump-memory、write-memory、write-regions |
| 全局变量、结构体/匿名联合体、typedef 布局与数组定位 | load-symbols、search-symbols、type-info、read-variable、read-variables、write-variable、write-variables、symbolize |
| 查看外设寄存器和位域 | load-peripherals、list-peripherals、read-peripherals |
| 暂停、单步、断点、故障取证 | debug-control、breakpoint、core-registers、fault-snapshot |
| 日志、二进制交互和连续记录 | rtt-start、rtt-channels、rtt-read、rtt-write、start-job、export-rtt |
| 曲线、回放、遥测缺口、前后对比 | decode-packets、summarize-recording、compare-recordings、render-recording |
| RTOS 线程与运行事件 | gdb-server-arguments、gdb-inspect、decode-systemview、analyze-events |
| 串口、RS485 与协议回归 | serial-ports、serial-exchange、modbus、run-build |

全部 58 项操作及真实签名以 `openjlink schema` 为准。更多流程见 [工程使用](references/setup.md)、[应用场景](references/scenarios.md)、[调试](references/debugging.md)、[采集](references/capture.md)、[RTOS](references/rtos.md) 和 [协议](references/protocol.md)。

## 结果与限制

写入、暂停、复位、下载和发送命令要求调用者已有授权并显式确认（`confirm=true` / `--confirm`）。同步 `program` 默认启用 `reset_before=true`（烧录前先复位暂停内核，避免运行态看门狗打断 RAMCode 初始化），所有作业同样持久化记入 `jobs.sqlite3`。异步任务 `accepted` 不等于 `completed`；结果 `unknown` 时查询原任务，不自动重放。Flash loader 的真实擦除范围还需按目标芯片核对。

当前内存地址为 32 位；指令断点按 Thumb 使用；故障快照面向列出的 Cortex-M 架构。DWARF 支持固定地址全局符号（含跨编译单元静态同名消歧 `file.c::symbol`）、结构体与匿名联合体成员、通过 `type-info` 直接查询 C `struct`/`union`/`enum`/`typedef` 内存布局、单维数组、标量以及最大 4096 字节结构体的浅层字段解码。SVD 当前支持非 cluster 寄存器/位域读取，不提供 SVD 写入。

采集为单拥有者、有界任务；RTT 读取会消耗目标缓冲。没有跨进程历史订阅、实时共享后台、触发前后环形采集、完整 RTOS 图形时间线或 SWO/ETM 采集。细项和优先级见 [能力差距](references/coverage.md)。

## 开发检查

```text
python -m pip install -e ".[test,modbus]"
python -m pytest -q
ruff check scripts tests --select F,E9
```

部分 ELF 回归使用 `arm-none-eabi-gcc`；缺少时会明确跳过。硬件测试不随安装或单元测试自动执行。软件回归与真实探针/目标板验收分开记录。

## 许可

OpenJlink 自有代码按 MIT 发布。第三方来源、依赖和修改说明见 [NOTICE](NOTICE)；保留的第三方许可在 [LICENSES](LICENSES)。本项目与 SEGGER 无隶属或背书关系。
