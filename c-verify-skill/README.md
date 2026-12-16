# c-verify-skill

C/C++ 静态检查、复杂度检查、宿主测试、覆盖率和模糊测试。入口说明见 [SKILL.md](SKILL.md)，工程配置见 [references/configuration.md](references/configuration.md)。

## 源码与工具

Git 管理脚本、测试、默认配置、文档、工具清单、第三方许可说明和小体积的 Lizard Python 依赖。`tools/platforms/`、`tools/bootstrap/`、`tools/sources/` 和 Python 缓存不入库。

运行需要 Python 3.10+；增量检查还需要 Git。分析器从技能自己的工具目录读取。首次安装时，除克隆源码外，还需从已有的已验证安装复制本机对应的 `tools/platforms/<platform>/`，连同对应许可材料保留。已有完整工具时复用原目录，无需重复传输；工具损坏或缺失应先修复。

平台目录为 `windows-x86_64`、`linux-x86_64`、`linux-arm64`、`macos-x86_64` 或 `macos-arm64`。macOS 宿主编译还需要系统 SDK；不要从 Windows 的文件读取结果推断其他平台可运行。

macOS 通过 SSH 执行时可能命中较旧的系统 Python。验证前确认解释器至少为 3.10；Homebrew 安装可使用 `/opt/homebrew/bin/python3` 执行以下命令，不必更改系统 Python。

## 安装与更新

新目录安装源码：

```sh
git clone <repository-url> c-verify-skill
cd c-verify-skill
```

已迁移为 Git 工作目录的安装，直接在实际技能目录更新：

```sh
git pull --ff-only
```

忽略的工具目录会保留。存在本地源码修改时先审查处理；不要为更新源码清理工具目录或强制覆盖本地修改。Claude 等客户端的技能入口应链接到同一份实际目录，更新实际目录一次即可。

更新后验证：

```sh
python3 scripts/c_verify.py --doctor
python3 scripts/c_verify.py --self-test --timeout 600
```

`--doctor` 检查登记的核心工具，`--self-test` 验证技能回归用例；报告仅证明实际运行的平台和场景。工具版本更新单独维护，不能将一次源码拉取当作工具链升级。

MISRA-C:2012 为显式开启的部分自动检查，使用方式和限制见工程配置参考。受许可约束的规则文本自行提供，不随本仓库分发。
