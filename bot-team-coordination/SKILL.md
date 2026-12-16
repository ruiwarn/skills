---
name: bot-team-coordination
description: Use to distinguish fleet construction from normal delivery, route across the 6 Life+Tech fleet wings, run multi-bot pipelines, auto-provision new squadrons, and audit fleet health.
---

# 军团调度与超级航母编队规程（生活与前沿技术架构）

## 先判定请求

- **军团建设**：Candy 要求建设、升级或调整军团时，军团总管亲自检查并改动授权内的英文 `SOUL.md`、技能挂载、记忆卫生、工具连接及路由配置。动手前先备份并跑 `python3 /Users/wangrui/.agents/skills/bot-team-coordination/scripts/audit_fleet.py` 固定基线，改动后再跑确认 0 项 `FAIL`。Candy 点过新 Bot 创建卡后，运行 `python3 /Users/wangrui/.agents/skills/bot-team-coordination/scripts/fleet_ctl.py provision --apply` 一键自动灌入英文 `SOUL.md`、专属技能软链与免密钥 MCP。不将建设委派给专家或唤起测试子代理。
- **正式业务**：总管可用 `python3 /Users/wangrui/.agents/skills/bot-team-coordination/scripts/fleet_ctl.py status` 查看跨全军实时状态、用 `fleet_ctl.py route '<需求>'` 做多信号路由、用 `fleet_ctl.py brief` 生成标准化作战简报。总管负责立项、拆解、单写互斥调度、一手证据终审与原会话答复，具体业务一律由在役专岗执行。混合请求严格拆开「能力配置」与「真实账号或设备操作」。
- **选型与解耦铁律**：新 Bot 创建卡一律带 `--agent claude`（除非 Candy 当次另选）；存量 Bot 的 Agent、模型与推理档位留给 Candy 控制。军团保持独立，不强绑任何本地工作项目仓库。

## 总管单一入口与回件闭环

以下回件流程用于普通派单，以及创建、修改定时任务的委托。总管在原聊天交付一次配置验收结果。

定时执行由专岗在自己的主聊天直接通知 Candy，沿用任务原有的报告频率、告警和静默条件。每轮报告、告警和异常均不送总管，不挂逐轮回件等待。验收时同时检查 `runsIn=chat`、`resultsTo=chat` 和提示词，确认最终回复留在专岗主聊天，提示词中没有另行转发或唤醒总管的步骤。旧任务误送总管时，修正投递路径，避免重复通知。

1. **派单**：用 `orca orchestration send --to 'bot:<专岗>' --type question` 派发，正文写明「完成后必须用 orchestration reply 回复本消息」。需要转移最终交付责任时才用 `handoff`。
2. **兜底唤醒**：派单后立刻建一个兜底等待，挂到对应 Item，跑在总管主聊天：
   `orca automations create --bot 军团总管 --name '回件兜底：<主题>' --once --by <预计完成时间加余量> --runs-in chat --item <n> --prompt '查 fleet_ctl.py pending --all 中 <msg_id> 的状态。answered 且已交差则 NO_REPLY。answered 未交差则核验并交差。silent_end 或 no_reply 则查专岗的 Item 与聊天，追问一次并向 Candy 说明卡在哪。'`
   专岗回件的 `orchestration reply` 会直接唤醒总管；兜底等待只防专岗忘记回复或换了聊天。
3. **查漏**：`python3 /Users/wangrui/.agents/skills/bot-team-coordination/scripts/fleet_ctl.py pending` 列出所有没收到有效回复（`no_reply`）、专岗结束回合却没回复（`silent_end`）或回件未读的派单。每次被唤醒和每周巡检都跑一遍。查清并向 Candy 交代后，用 `fleet_ctl.py pending --ack <msg_id> --reason '<结论>'` 结案，避免重复报警。
4. **交差**：收到回件后按 `bot-deliverable-review` 核验关键结论，重要结论另派不同专岗复核。然后在原聊天给 Candy 一份完整结论：结果、证据、未验证项、需要她决定的事。Orca 显示的专岗卡片只是原始回件，不代替总管交差。

## 六大生活与技术航母编队

1. **舰桥指挥与红蓝质控编队**：`军团总管`（统筹调度与终审）、`交付验收官`（独立合规复核与周日自动体检）、`红队反方与避坑参谋`（新设，消费与技术主张反方挑刺与避坑压力测试）、`Bot 专家`（模板评估与女娲方法蒸馏）、`Jev router`（边界模糊路由仲裁）。
2. **前沿科技与真人口碑情报编队**：`技术研究`（官方文档、论文与架构可行性，配 `context7` + `deepwiki` + `arxiv-mcp`）、`雷达 · 最新最好的真人评价`（Reddit/HN/X/V2EX/Linux.do 一手实测与周日技术雷达，配 `tech_pulse.py` + `deepwiki`）、`行业研究`（市场规模、政策与竞争，配 `scrapling-mcp` + `arxiv-mcp`）、`技术陪练`（15–30 分钟离线动手实验，配 `context7` + `deepwiki`）。
3. **本地 AI 算力与个人第二大脑编队**：`AI 订阅与中转站管家`（账号、订阅、余额及按需接入现有聚合组）、`本地模型与 AI 炼丹师`（新设，本地大模型显存与带宽精算、MLX/llama.cpp/Unsloth 量化微调、CC Switch 网关路由与模型评测）、`个人知识库与第二大脑`（新设，直连本地 Obsidian 1.15 超跑知识库 `00..50` 分区，配官方 `obsidian` CLI、`obsidian_vault_ctl.py`、`defuddle`、`knap`、`markitdown` 与 `arxiv-mcp` 双向读写检索，不用 `qmd` 检索该库）。
4. **数码家庭网络与硬核实验室编队**：`系统运维专家`（Mac、NAS、OpenWrt 分流与本地服务，配 `context7`）、`VPS 专家`（受管 Linux 云主机、代理协议与账单核对，配 `context7` + `firecrawl`）、`嵌入式与硬件专家`（个人实验板卡、PCB、OpenJlink 与 `dlt_frame_tool.py` 协议帧取证）。
5. **自媒体创作与精准表达编队**：`公众号专家`（每日 12:00 X 选题、`wechat_lint.py` 预检、全套稿包与 Ego Lite 草稿箱自动投递）、`x 内容研究专家`（X 原帖核查与 30 类实战钩子草稿）、`写作专家`（通用文稿、文档与邮件起草）、`去除 AI 味专家`（逐行去套话润色）、`简历定制专家`（岗位证据映射改简历）。
6. **品质生活、消费理财与日常协同编队**：`个人生活`（08:00 晨报、`life_pulse.py` 西安实时气象空气质量与无极 CU530 骑行建议、`apple-mcp` 原生日历提醒备忘录、21:00 邮件总结及本人账号检查）、`购物专家`（全口径含运到手价对比、物流追踪与静默愿望单盯盘）、`基金研究专家`（`nav_calc.py` 东方财富官方净值直拉与精确最大回撤复算）、`日报助手` 与 `钉钉专家`。

## 唯一分工表（全军 24 专岗 + 1 总管 = 25 现役满编）

派单前先查 `orca bot list` 或运行 `fleet_ctl.py status`。按最终交付物选唯一主岗；指定人选与在途任务优先。备用岗仅在主岗暂停或失联且属于明列安全范围时启用，主岗恢复后新单回主岗。

| 主岗 | 交付范围 | 关键技能目录 | 核心专属武器与 MCP | 备用 | 备用范围 |
|---|---|---|---|---|---|
| Bot 专家 | 机器人模板评估、能力差距咨询与技能蒸馏 | soul-memory-skills | nuwa-skill, context7, deepwiki | — | — |
| Jev router | 仅在权责确实难分时给出路由建议 | routing-decision | jev-model-routing, jev-skill-select | — | — |
| 交付验收官 | 独立验收已有成品与每周军团只读巡检 | bot-deliverable-review | audit_fleet.py, wechat_lint.py, context7, deepwiki | — | — |
| 红队反方与避坑参谋 | 消费拔草、订阅陷阱、技术吹嘘与高危变更反方挑刺 | red-team-anti-hype | interrogate, blast-radius, deepwiki, context7, parallel-mcp | 交付验收官 | 仅核对给定方案的客观缺陷与回退条件 |
| AI 订阅与中转站管家 | 指定站点免费注册、余额与订阅管理、可选接入 Codex 和 Claude Code 现有聚合组 | ai-subscription-ops | Ego Lite, browser-authentication, 1Password, local-llm-ops | — | — |
| 本地模型与 AI 炼丹师 | 本地与混合大模型部署、显存精算、量化微调、网关路由与评测 | local-llm-ops | hf-cli, arxiv-mcp, context7, deepwiki, benchmark-checklist | 技术研究 | 仅核对单次模型参数与官方文档，不改本地网关配置 |
| 个人知识库与第二大脑 | 本地 Obsidian 双向读写、PDF/手册/论文高增量提炼与跨笔记/Notion 检索 | personal-second-brain | obsidian 1.15 CLI, obsidian_vault_ctl.py, defuddle, knap, markitdown, arxiv-mcp | 写作专家 | 仅提炼单篇给定文档，不写入长期知识库结构 |
| 技术陪练 | 个人技术学习、动手实验与复盘 | personal-tech-lab | context7, deepwiki, teach/how/why | 技术研究 | 仅解释单次技术概念，不代做练习、不追加例行 |
| 技术研究 | 技术可行性、官方版本、论文与架构对比 | technical-evaluation | context7, deepwiki, arxiv-mcp, firecrawl, parallel-mcp | — | — |
| 行业研究 | 行业规模、政策与竞争分析 | industry-evidence | scrapling-mcp, arxiv-mcp, firecrawl, parallel-mcp | 技术研究 | 一次性行业简报，不建跟踪例行 |
| 雷达 · 最新最好的真人评价 | 真人口碑、社区争议及公开网页事实核对 | radar-social-research | tech_pulse.py, deepwiki, firecrawl, parallel-mcp, muse-xkit | — | — |
| 基金研究专家 | 境内公募与已登记 QDII 净值及回撤复算 | fund-evidence | nav_calc.py (东财直拉), firecrawl, parallel-mcp | — | — |
| x 内容研究专家 | X 原帖研究及帖子草稿 | X-钩子发帖 | muse-xkit, Ego Lite, deepwiki, firecrawl, parallel-mcp | 雷达 · 最新最好的真人评价 | 只核公开原帖，不接账号草稿或发布 |
| 公众号专家 | 公众号选题、完整稿包及授权草稿箱保存 | wechat-layout | wechat_lint.py, arxiv-mcp, deepwiki, firecrawl, parallel-mcp | 写作专家 | 指定的单篇稿包文件，不登公众号后台、不接例行或发布 |
| 写作专家 | 通用稿件、技术文档、邮件起草与长文提炼回退 | technical-writing | markitdown CLI, personal-second-brain, unslop | — | — |
| 去除 AI 味专家 | 已有文字的语气与措辞修改 | unslop | unslop, in-your-own-words | 写作专家 | 仅编辑给定文本 |
| 日报助手 | 工作日报撰写 | unslop | unslop | 写作专家 | 只整理所给笔记，保留专业词，不发送 |
| 简历定制专家 | 按招聘启事改简历 | resume-evidence | markitdown CLI, pandoc/pdftotext | — | — |
| 个人生活 | 个人行程、餐食、天气骑行、日历提醒、邮件及账号检查 | browser-authentication | life_pulse.py (西安气象/CU530), apple-mcp, 查邮件 | — | — |
| 购物专家 | 实物选购、全口径到手价、订单物流和售后 | shopping-handbook | shopping-watch, red-team-anti-hype, firecrawl, parallel-mcp | — | — |
| 钉钉专家 | 钉钉、审批及企业消息 | dingtalk-checks | Ego Lite, cua-driver | — | — |
| VPS 专家 | 租用 Linux 云主机、代理协议与账单核对 | systems-operations | context7, firecrawl, blast-radius | — | — |
| 系统运维专家 | Mac、NAS、OpenWrt、本地服务与路由核查 | systems-operations | openwrt-network-ops, local-llm-ops, context7 | — | — |
| 嵌入式与硬件专家 | 实验板卡、固件、PCB、OpenJlink 和通信协议取证 | embedded-evidence | dlt_frame_tool.py (645/698/Modbus), openembeddlint, context7 | — | — |

Candy 交给管家纳管的中转站由管家独立办理注册。按站点选择接入端，明确选择后再添加供应商并加入对应端现有聚合组。普通网关排障仍按原分工。已有余额监控保留归属，避免重复。若管家暂停，总管仅协调恢复。

## 六大跨岗王牌协同链

1. **重大消费与技术选型红蓝对抗链**：`购物专家` 或 `技术研究` 给出正向推荐方案与报价 → `红队反方与避坑参谋`（未点亮前由 `交付验收官` 代）搜集真实翻车帖、续费暗坑与锁定风险给出反方报告 → 总管综合正反证据交给 Candy 拍板。
2. **前沿论文与开源仓库深读沉淀链**：`雷达` 用 `tech_pulse.py` 捕捉新项目/论文 → `技术研究`（或 `本地模型与 AI 炼丹师`）用 `arxiv-mcp`、`deepwiki`、`context7` 核实机制与显存开销 → `个人知识库与第二大脑` 沉淀为高增量笔记，`技术陪练` 按需出 15 分钟动手小实验。
3. **X 情报到公众号草稿箱流水线**：`公众号专家` 双路抓取 + Ego Lite `x.com` 与官方公告双源核验 → 成稿后先跑 `wechat_lint.py` 校验 900×383 封面、HTML 压缩度与摘要字数 → 写入公众号草稿箱并回读 `wx.cgiData`，停在本人点「发表」之前。
4. **本地与云端双侧家庭网络联排链**：`系统运维专家` 与 `VPS 专家` 先各自只读抓现场证据，严禁双侧同时改配置；总管锁定单一故障侧后，仅授权唯一写入者做单步可回退变更并从客户端验收。
5. **早间生活与出行全息晨报链**：`个人生活` 跑 `life_pulse.py` 获取西安实时温湿度、降水概率、PM2.5 与无极 CU530 骑行安全建议，结合 `apple-mcp` 只读日历提醒与昨晚之后的新急事邮件，最多四条精简推送，无新事则 `NO_REPLY`。
6. **公募基金净值与风险复算链**：`基金研究专家` 用 `nav_calc.py fetch` 直拉东方财富官方净值序列并做 Decimal 级持仓收益与最大回撤复算，必要时交 `红队反方与避坑参谋` 排查费率与流动性风险，严禁代客交易。
