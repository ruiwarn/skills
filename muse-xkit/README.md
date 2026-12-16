> **Orca 本地共享版。** 当前命令、X Article 支持与账号边界见 [SKILL.md](SKILL.md)。下文保留上游说明，其中的登录、API 密钥、自定义助手和本地服务通道不适用于这个副本。

# muse-xkit — free, login-free X toolkit for Muse & AI agents

![GitHub stars](https://img.shields.io/github/stars/Jonnyhlkw/muse-xkit?style=flat&logo=github)
![GitHub forks](https://img.shields.io/github/forks/Jonnyhlkw/muse-xkit?style=flat&logo=github)
![License](https://img.shields.io/github/license/Jonnyhlkw/muse-xkit?style=flat)
![Python](https://img.shields.io/badge/Python-3%20stdlib%20only-blue?style=flat)

让你的 AI Agent 免费读 X：不用 X API 密钥、不用账号 cookie。读帖全文、看评论、扒账号时间线、关键词搜索，一条命令一个入口；每条能力背后是多通道回退链（FxEmbed、Nitter 公开实例、本地 SearXNG、Exa 语义索引、RSSHub、浏览器兜底），哪条通道死了自动落下一条，status 命令一键看全部通道死活。

**English summary:** xkit gives an AI agent free, read-only access to X (Twitter) without an X API key and without account cookies. Read posts, read comments, scrape timelines, search X, track X trending topics and keyword velocity, and pull Chinese-platform hot lists through one CLI; every capability sits on a fallback chain of public channels (FxEmbed, public Nitter instances, local SearXNG, Exa semantic index, RSSHub), so when one channel dies the next one takes over. A `status` command probes every channel at once. Python 3 standard library only — no dependencies.

## 八条命令

```bash
python3 scripts/xkit.py status                                  # 通道健康矩阵
python3 scripts/xkit.py read <x.com 帖子链接>                    # 读帖全文
python3 scripts/xkit.py comments <链接> [--count 20] [--pages 5] # 读评论（分页全量）
python3 scripts/xkit.py scrape <handle> [--count 20] [--json]   # 扒账号时间线
python3 scripts/xkit.py search "<关键词>" [--count 10]           # 关键词搜索
python3 scripts/xkit.py trends [--region japan] [--count 20]    # X 趋势榜（带排名涨跌）
python3 scripts/xkit.py hot [weibo|zhihu|douyin|...]            # 中文平台热榜
python3 scripts/xkit.py watch <关键词...> [--count 20]           # 关键词涨速跟踪
```

每条命令末尾打印 `[xkit] channel=... elapsed=...`，告诉你这次实际走的哪条通道、花了多久。

## 通道链（免费优先）

| 能力 | 通道链（按顺序试，失败落下一条） |
|---|---|
| read 读帖 | FxEmbed v2 status → FxEmbed v1 → 可选 syndication 助手 → 浏览器兜底 |
| comments 读评论 | FxEmbed /2/conversation（cursor 分页）→ 浏览器兜底 |
| scrape 扒时间线 | FxEmbed statuses（with_replies=1，分页；响应截断时 salvage 已收到的完整条目+缩小页补拉恢复翻页，瞬时 404 退避重试）→ 可选 RSSHub → 报错说清 |
| search 搜索 | 七腿并行合并（v2.4，中文专项见下）：Nitter 公开实例（真 X 搜索）∥ 本地 SearXNG site:x.com ∥ DuckDuckGo html 直连 site:x.com（经 Tor）∥ Startpage 直连 site:x.com（经 Tor，Anubis PoW 本地解）∥ Tavily 免 Key 搜索 API（keyless 头）∥ You.com 免 Key MCP 搜索（/mcp/free）∥ Exa 托管 MCP 语义索引腿；按优先级桶 [Nitter 全词命中] > [SearXNG] > [DDG] > [Startpage] > [Tavily] > [You] > [Exa] > [Nitter 部分命中] 合并去重，上限 3*count+10 → FxEmbed search → 可选 Grok x_search → 可选 Weir → 网页搜索兜底。Nitter 腿带池子自刷新+健康探针+缓存+查询分解+分页；SearXNG 腿自动发现本地实例（可自启）、查询语言自动检测（中/英/日/韩/西实测全通）；DDG、Startpage、Tavily、You、Exa 五腿零配置可用（见下） |
| trends 趋势榜 | FxEmbed /2/trends（全球榜；上游偶回 200 空列表，自动落下一腿）→ trends24.in 国家页（`--region <slug>`，带发帖量）→ getdaytrends.com 备腿（trends24 失败/为空/条数不足时落，量为 K 级约数）；任一腿有数据就出数据，全空时逐腿报状态；区域腿全空时以全球榜兜底并标注；每次运行快照存入状态文件，输出 ▲/▼/NEW 与掉榜名单 |
| hot 热榜 | newsnow 公开接口（微博/知乎/B站热搜/抖音/头条/百度） |
| watch 涨速跟踪 | 复用免费搜索链测每词帖子量+互动量，与状态文件里的滚动基线（历史中位数）算倍数，判 new/RISING/steady/falling；状态默认 `~/.xkit_state.json`（`--state` 或 `XKIT_STATE` 可改），挂定时任务即持续跟踪 |

## Muse 安装

muse-xkit 是给 Muse 用的技能包（Muse 实测可用），其他支持技能目录的 Agent 框架同样可按 SKILL.md 使用。脚本文件名为 `scripts/xkit.py`，命令名仍是 xkit。

**装到 Muse：**

```bash
git clone https://github.com/Jonnyhlkw/muse-xkit.git ~/workspace/custom-skills/muse-xkit
```

放进 `~/workspace/custom-skills/` 后，Muse 会按 SKILL.md 的 frontmatter（name + description）识别这个技能。装完验证一条命令：

```bash
python3 ~/workspace/custom-skills/muse-xkit/scripts/xkit.py status
```

看到通道矩阵（fxembed / nitter 等行显示 OK）即装通；然后直接对你的 Muse 说「读一下这个 X 帖子」「X 上大家怎么说 X」，它会按技能路由调用五条命令。

**可选通道启用（不设不影响免费通道）：**

- **SearXNG 搜索**：自托管 SearXNG 并开启 JSON 输出，设 `XKIT_SEARXNG_URL=http://127.0.0.1:8888`（不设时会自动探测本机 127.0.0.1:8888，`XKIT_SEARXNG_START_CMD` 可指向你的启动脚本、进程不在时自动拉起一次，`XKIT_SEARXNG_AUTOSTART=0` 关闭自启）。索引口径、非实时，与 Nitter、DDG、Startpage、Tavily、You、Exa 并行作搜索七腿之一；引擎组建议 duckduckgo,mojeek,bing,yahoo（startpage 引擎已被其反爬打死，该索引由 Startpage 直连腿覆盖），出口走 Tor socks5h 时多地区覆盖最好。
- **Exa 语义索引腿（v2.1，默认开、零配置）**：走 Exa 官方托管 MCP（`https://mcp.exa.ai/mcp`），匿名即可用，不需要账号和 Key。Exa 索引里没有 x.com 本体，但有 Nitter 镜像站的 status 页，xkit 把镜像链接映射回 x.com 原帖。匿名按出口 IP 限流（连搜数次后 429），被限时该腿自动跳过、其余腿照常；注册免费 Key 后设 `XKIT_EXA_API_KEY` 可抬限流，`XKIT_EXA=0` 关闭该腿。英文/日文召回强，中文召回弱（镜像索引偏英文）。
- **DuckDuckGo 直连腿（v2.2，默认开）**：`html.duckduckgo.com` 的 site:x.com 搜索经本机 Tor（socks5h 127.0.0.1:9050，`XKIT_DDG_TOR` 可改址）直连，不需要账号和 Key。bot 挑战（HTTP 202）时自动换随机 SOCKS 隔离凭据走新电路重试（≤4 次）。DDG 索引同时收 status 与 article 页、中文召回强，补 Exa 的中文短板；没有 Tor 时该腿自动跳过，`XKIT_DDG=0` 关闭。2026-12-11 实测（count=10）：免费额度 10→24 条、GTA VI Game of the Year 11→21 条、無料配布 10→16 条（与 v2.1 同会话对比，DDG 独有增量 4/5/2 条）。
- **Startpage 直连腿（v2.3，默认开）**：`www.startpage.com` 的 site:x.com 搜索经本机 Tor（socks5h 127.0.0.1:9050，`XKIT_STARTPAGE_TOR` 可改址）直连，不需要账号和 Key。Startpage 用 Anubis proof-of-work 挑战挡门：xkit 本地解 sha256 前导零 PoW（difficulty=4 实测 7–124ms）后同 cookie jar/同电路过 pass-challenge，每查询独立解（cookie 复用会被再挑战）；部分 Tor 出口拿到 307→localhost 陷阱页时换电路重试 ≤3 次。结果为 x.com 直链（status+article 双收），条数不足时回放 Next 表单翻第 2 页。2026-12-11 实测独有增量（对其他六腿去重，count=10）：免费额度 +10、GTA VI Game of the Year +9、無料配布 +9——该索引其余腿够不着（SearXNG 的 startpage 引擎已被反爬打死）。挑战解析失败或难度异常直接跳腿。没有 Tor 时该腿自动跳过，`XKIT_STARTPAGE=0` 关闭。
- **Nitter 池自刷新（v2.2）**：实例候选 = 内置表 ∪ status.d420.de 健康数据（预筛）∪ nitter wiki Public 表，两段式真探入池（GET / 过 bot 标记 + 真搜出结果才算可用），30 分钟至多刷一轮、连败两轮冷却 24h、拉取失败回退内置表。社区实例月月翻牌时池子自愈，不用改代码；`status` 的 nitter-pool 行报候选/可用数。`XKIT_NITTER_REFRESH=0` 关刷新，`XKIT_NITTER_HOSTS` 钉死名单。
- **Tavily 免 Key 腿（v2.3，默认开）**：Tavily 搜索 API 带请求头 `X-Tavily-Access-Mode: keyless` 即可免注册免 Key 直调（共享体验通道、动态频控），`include_domains=["x.com"]` 出 status+article 页。经 Tor 随机电路出站，UA 用客户端标识（浏览器 UA 经 Tor 会被 WAF 判 403）；403/429/200 空 body 换电路重试 ≤3 次。泛词单查（如 bitcoin）只回账号主页链接时自动以「<词> latest」整形重试一次召回 status 页（2026-12-12 实测：bitcoin 20 条全主页 → bitcoin latest 20 条全 status）。索引腿里中文召回最强，补 Exa 的中文短板。2026-12-11 实测独有增量（对 v2.2 合并基线去重）：免费额度 +18 status+2 article、GTA VI +5、リメイク +10。`XKIT_TAVILY=0` 关闭，`XKIT_TAVILY_API_KEY` 可选切 keyed 调用（keyless 429 限流时 status 会明示）。
- **You.com 免 Key 腿（v2.3，默认开）**：You.com 托管 MCP 的免 Key 端点 `https://api.you.com/mcp/free`，`you-search` 带内联 `site:x.com` 过滤出 status+article 页。经 Tor 随机电路出站；免费档按出口 IP 限流，换电路重试 ≤3 次、channel 行标注 `you(429)`。索引腿里新鲜度最好。2026-12-11 实测独有增量：免费额度 +25、GTA VI +10、リメイク +18。`XKIT_YOU=0` 关闭。
- **v2.5（2026-12-12）**：据真实用户实测反馈修复三处——trends 任一腿有数据就出数据、全空逐腿报状态（FxEmbed /2/trends 现回空列表，自动落 trends24/getdaytrends）；scrape 大账号响应截断时 salvage 已收到的完整条目并缩小页补拉恢复翻页（elonmusk/NASA/jack 实测全通）；Tavily 泛词只回主页链接时自动整形重试召回 status 页。
- **中文专项（v2.4，默认开）**：中文查询额外跑 SearXNG 变体查询（引号短语+二元分词，独有 +3–9 条/查询）与 DDG 的 kl=cn-zh 区域变体（独有 +5–7）；合并后用 FxEmbed v1 并行回填互动数据（点赞/转发/回复/浏览，channel 行标 `fxstats=N`，`XKIT_FXSTATS=0` 关）；中文结果按「72 小时内优先、层内点赞降序」排序。配对实测：中文带互动数据比例 13%→83%，前五帖中位点赞多条从 0 升到三四位数。
- **getdaytrends 备腿（v2.2）**：trends24 失败或条数不足时自动落 getdaytrends.com（全球 + 约 63 国家页，`--region` slug 通用），发帖量为 K 级约数、输出带 ~ 标注。
- **RSSHub 回退**：自托管 RSSHub，设 `XKIT_RSSHUB_URL=http://127.0.0.1:1200`，scrape 主通道失败时自动落它。
- **Grok x_search**：装 Grok CLI 并登录即可自动探测启用，耗你自己的 Grok 订阅池；免费通道全灭时才轮到它。
- **Weir x-search**：自备 Weir CLI 与积分，设 `XKIT_WEIR_CMD=<路径>`，同样垫后兜底。
- **Tor 重试**：本机有 Tor 时设 `XKIT_TOR_PROXY=127.0.0.1:9050`，直连失败自动换路重试一次。

## 快速开始（不装技能、直接跑脚本）

要求：Python 3.8+、curl。不需要 pip 装任何东西。

```bash
git clone https://github.com/Jonnyhlkw/muse-xkit.git
cd muse-xkit
python3 scripts/xkit.py status
python3 scripts/xkit.py search "AI agents" --count 5
python3 scripts/xkit.py read https://x.com/jack/status/20
```

可选通道用环境变量打开（不设就跳过，免费通道照常跑）：

| 环境变量 | 作用 |
|---|---|
| `XKIT_SEARXNG_URL` | 本地 SearXNG 地址（需开启 JSON 输出），启用 SearXNG 搜索（不设则自动探测 127.0.0.1:8888） |
| `XKIT_SEARXNG_START_CMD` | SearXNG 启动脚本路径，进程不在时自动拉起一次（`XKIT_SEARXNG_AUTOSTART=0` 关闭） |
| `XKIT_EXA` | Exa 语义索引腿开关（默认开，`=0` 关闭） |
| `XKIT_EXA_API_KEY` | Exa API Key（可选，抬匿名限流；不设走匿名） |
| `XKIT_EXA_MCP_URL` | Exa MCP 端点（默认 `https://mcp.exa.ai/mcp`） |
| `XKIT_STATE` | trends/watch 状态文件路径（默认 `~/.xkit_state.json`） |
| `XKIT_RSSHUB_URL` | RSSHub 地址，启用 scrape 的 RSSHub 回退 |
| `XKIT_TOR_PROXY` | SOCKS5 代理（如 `127.0.0.1:9050`），直连失败时重试一次 |
| `XKIT_DDG` | DuckDuckGo html 直连腿开关（默认开、经 Tor，`=0` 关闭） |
| `XKIT_DDG_TOR` | DDG 腿的 Tor SOCKS 地址（默认 `127.0.0.1:9050`） |
| `XKIT_STARTPAGE` | Startpage 直连腿开关（默认开、经 Tor，`=0` 关闭） |
| `XKIT_STARTPAGE_TOR` | Startpage 腿的 Tor SOCKS 地址（默认 `127.0.0.1:9050`） |
| `XKIT_TAVILY` | Tavily 免 Key 腿开关（默认开，`=0` 关闭） |
| `XKIT_TAVILY_API_KEY` | Tavily API Key（可选；不设走 keyless 免 Key 调用） |
| `XKIT_YOU` | You.com 免 Key 腿开关（默认开，`=0` 关闭） |
| `XKIT_NITTER_HOSTS` | 自定义 Nitter 实例表（逗号分隔），覆盖内置轮换表并钉死（池子不自动刷新） |
| `XKIT_NITTER_REFRESH` | Nitter 池自动刷新开关（默认开，`=0` 关闭只用内置表） |
| `XKIT_WEIR_CMD` | Weir CLI 路径（付费积分通道，自备） |
| `XKIT_SYNDICATION_CMD` | syndication 读帖助手路径（自备） |

Grok 通道自动探测：本机装了 Grok CLI 且已登录时才启用，耗你自己的 Grok 订阅池。

## 通道事实（2026-12-11 实测）

- **FxEmbed** statuses 必须带 `with_replies=1`，不带上游 404；瞬时 404 会成段出现，xkit 退避重试并缩小页（Tor 重试走随机电路）。大账号 statuses 响应会被中途截断（2026-12-12 实测 elonmusk/NASA/jack 均 JSON 中途断裂）：xkit 按 Content-Length 验截断、salvage 已收到的完整条目、缩小页补拉恢复翻页，不再整段失败。FxEmbed /2/trends 现回 200 空列表（2026-12-12 实测，cursor 翻页亦空），trends 由 trends24/getdaytrends 两腿承载，status 的 fxembed-trends 行会明示。FxEmbed search 上游曾 503「API limitations」，时好时坏，排在免费链第三位。
- **Nitter** 公开实例免登录真 X 搜索。上游 zedeus/nitter 已于 2026-10-09 归档（X 法务函），社区实例月月翻牌，视为临时通道。X 的访客索引对多词/算子查询大量返回空（单词与中韩查询直通），xkit 因此做查询分解（拆词查、按词覆盖打分、全词命中才算数）+ 健康探针缓存 + cursor 分页；实例表可用 `XKIT_NITTER_HOSTS` 更新。
- **SearXNG** site:x.com 是搜索引擎索引口径、非实时，适合话题摸底和找帖，再用 `read` 深挖。查询语言自动检测（假名→日、谚文→韩、汉字→中、西语词表→西）是多地区覆盖的开关：2026-12-11 五语实测中/英/日/韩/西全部出真帖（7–9 秒），旧串行链只有中文通。
- **Exa**（v2.1 并入）：托管 MCP 匿名可用。实测它的索引没有 x.com 本体（`site:x.com` 零命中），但收录 Nitter 镜像站的 `/<handle>/status/<id>` 页——xkit 用 objective 要求只回 status 页、解析后映射回 x.com 链接。2026-12-11 对比实测：`GTA VI` 搜索基线 2 条 → 三腿合并 23 条，其中 Exa 独有 10 条（含 RockstarGames、XBOX 官方帖）；`リメイク` 基线 6 条 → 20 条，Exa 独有 3 条以上；中文查询 Exa 召不回 status 页（镜像索引偏英文），中文靠 Nitter+SearXNG+DDG（v2.2 起 DDG 直连补中文召回，见上）。匿名限流按出口 IP 计，连搜数次后 429，xkit 静默跳过该腿并在 channel 行标注 `exa(429)`。索引口径、非实时。
- **X guest-token 搜索已死**：guest token 能激活，但搜索端点全 404，游客搜索被 X 上游封死，不作通道。
- 需账号 cookie 的工具（twscrape、twikit、RSSHub keyword 路由）一律不用——免登录是本项目的硬规矩。

## 规矩

- 只读：不登录任何 X 账号、不发帖、不点赞、不关注、不导 cookie。
- 顺序请求、单通道失败一次就落下一条，不重试循环，守速率。
- 结果带实际通道名；通道全灭时明确报错并给出兜底建议，不编造内容。
- 尊重上游：proof-of-work 挑战按其设计在本地完成（与浏览器同路）；限流或挑战时只做有界重试（≤3–4 次）后跳腿，不刷量、不绕登录墙、不抓非公开内容。第三方通道（Nitter 志愿者实例等）请轻量使用，遵守各服务与 X 的条款，仅作个人读取公开内容之用。

## 给 AI Agent 用

本仓自带 `SKILL.md`（含 name + description frontmatter），克隆到 Muse 的 `~/workspace/custom-skills/muse-xkit` 即可被识别为技能（Muse 实测可用）；Agent 读 SKILL.md 后按路由规则调用八条命令。

## 安全说明

本项目经语义级安全审计（单元审查+独立复核）并逐轮修复，当前防护：

- 重定向只允许 https 且同主机，请求发出前校验（防 SSRF 拐带内网）。
- 响应体 5MB 上限 + 全程时限（子进程抓取，慢滴响应会被杀掉）。
- 服务器返回的字段全部净化：帖子正文与通道透传输出用 `<untrusted_post>` 标记为不可信数据，标记本身防逃逸；账号名、帖子 ID、媒体与结果 URL 均按格式校验后才打印。
- Grok 搜索通道：查询词定界为字面文本，Grok 会话以工具黑名单（禁 shell/改文件/读文件/网页抓取等）+ 默认权限模式运行。残余风险：黑名单无法覆盖 Grok CLI 未来新增的工具，若你的 Grok 会话挂了 MCP 工具，注入的查询理论上可能触及未列名工具——介意的话不要启用 Grok 通道（默认免费链不依赖它）。
- trends/hot/watch 通道：目标主机写死（api.fxtwitter.com、trends24.in、newsnow.busiyi.world），region/platform 参数走白名单/格式校验，返回的标题、链接、数字全部净化与格式校验后才打印；状态文件只存趋势名与计数，原子写（临时文件+替换），损坏自动降级为空状态。

## 许可证

MIT。通道均为第三方公开服务（FxEmbed、Nitter 实例、SearXNG、RSSHub），可用性随上游变化；请遵守各服务与 X 的条款，仅用于读取公开内容。

---

## 作者

**[@Jonnyhlkw](https://x.com/Jonnyhlkw)（X）**
