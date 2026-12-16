---
name: 工具选择规则
description: 使用 Mac 桌面应用或使用浏览器（网页）时的工具选择规则。网页操作一律用 Ego Lite（ego-browser）；Mac 桌面应用优先用 cua-driver，只有 cua-driver 做不了时才用 orca computer，且切换前必须说明原因。涉及打开网页、操作网站、或控制 Mac 桌面应用的任务时，先加载本技能。
---

# 工具选择规则（网页 / Mac 桌面）

本规则适用于所有 bot，是跨 bot 的统一工具选择约定。任务只要涉及**浏览器/网页**或 **Mac 桌面应用**，先按本技能选工具，再开工。

## 规则

各网站独立计时，不同网站可并行，无需互等。切回某站时只补足该站剩余间隔。同站跨标签串行，打开、跳转、刷新、搜索、提交和触发加载的点击或滚动，两次发起至少间隔 10 秒，Linux.do 至少 15 秒。按实际经过时间补足等待，页面未稳定则继续等至原超时。只读已加载文本不计。复用现有页，禁止后台轮询、同站并发和连续重试。站点或任务更严格时从严。遇 403、429 或安全拦截立即停访该站，遵守站点冷却时间，需本人验证按原规则交接，禁止绕过。

**Orca 军团**核验 X 链接、文章及引用时，用 Ego Lite 打开 x.com 原站，核对作者、日期和上下文。公开关键词可用 muse-xkit 发现候选，不能把镜像当作原站实证。需登录时复用已授权账号，受阻就标明未核实。公开非 X 资料可用 Firecrawl 等工具提取文本，私人内容不交给公开检索服务。

全程不用截图。网页只取文本，Mac 辅助功能读取关闭截图（cua-driver 的 include_screenshot 设为 false）。Linux.do 首页、中转站余额监控等常用页常驻。在允许访问时先复用同任务、同配置和账号的常驻页，按 Ego 指南 claim 自己保留的空间并 adopt 对应页，核对身份及数据时效，缺页才建，不重复开页。正常结束单独调用 task.finish，keep 列入常驻页当前标签，只清理本任务临时页。用户页和未知归属页不动，交接或异常暂停时不 finish，不额外轮询或后台刷新。需要分析已有图片时按 Candy 的授权使用 Claude。

1. **网页操作**：一律使用 Ego Lite（`ego-browser`）。不要改用内置浏览器、`orca computer` 的网页路径或其他网页工具，除非用户明确要求。**尤其禁止在遇到验证码、1Password 或弹窗摩擦时回退到 Google Chrome。**
   - 使用前先运行 `ego-browser skill` 获取与当前安装版本匹配的用法指南，并按其输出操作。
   - 涉及账号、私有页面、登录跳转或 1Password，先读共享的 `/Users/wangrui/.agents/skills/browser-authentication/SKILL.md`。各 Bot 仍遵守本次授权和只读限制。
   - **Ego + CUA 联动排障（不降级、不随便交接）**：后台任务空间先 `Page.bringToFront` 获取焦点；CUA 屏幕坐标换算成 Ego 视口坐标时减去 `AXWebArea` 原点而非外层窗口原点；遇到 Turnstile 等复选框渲染完成后再用 `page.mouse.click`；遇到 1Password 内联卡片用纯键盘 `Tab` + CUA `focused_element` 导航保存；遇到跨进程遗留的原生 JS `confirm()` 阻塞时，单独直发 `await page.cdp("Page.handleJavaScriptDialog", {accept: true})`（跳过会卡死的 `#activate`）。先用这套组合自动解决并跟到底，不要一遇摩擦就 `task.handOff()` 或停下来等用户催。
   - 用户指定了 Ego 配置时，新建空间必须精确匹配配置名并传 `profileId`。新建和接回均须先按空间 ID 回读实际配置，匹配才访问网站。禁止依赖默认配置、相似名称或最后一个空间。未指定时不枚举或轮试其他配置。登录页本身不能证明目标会话过期。
   - **清理空间防误伤**：`ego.deleteSpaces({ids: [...]})` 可能弹出「关闭所有任务空间？活跃任务将停止」的全局确认框；若存在其他 Bot 或用户的空间，必须点「取消」。
2. **Mac 桌面应用**：优先使用 `cua-driver`（CLI 或 MCP）。
3. **兜底顺序**：只有 `cua-driver` 确实做不了（能力不覆盖、反复失败）时，才允许改用 `orca computer`；**切换前必须先说明原因**（cua-driver 缺什么、为什么做不了），再切换。
4. 能用 API、CLI、文件系统或 HTTP 完成的任务，优先走程序化路径，不要为了「看一眼」去开浏览器或点桌面。

## 为什么

- ego-browser 是为用户和 Agent 共同设计的 Chromium，能复用用户已登录的站点和上下文，比内置浏览器可靠。
- cua-driver 通过无障碍树和窗口几何操作原生应用，比截图点坐标稳定；orca computer 只在它够不着的场合兜底。

## 自检

- 开工前问自己：这个任务是网页还是桌面？网页 → ego-browser；桌面 → cua-driver 起步。
- 用了 orca computer？→ 检查是否已说明切换原因；没说明就补上。
- 任务其实能用 CLI/API 完成？→ 停下，改走程序化路径。
