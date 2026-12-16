---
name: browser-authentication
description: Ego 访问私有页面、登录跳转、会话异常、配置核对、1Password 识别或自动填充、注册与人机验证排障时使用。适用于各 Bot 和定时任务。按本次授权复用账号或恢复登录。
---

# 浏览器认证（Ego Lite + CUA 全自动排障手册）

## 一、最高优先级原则（所有 Bot 必须遵守）

1. **只用 Ego Lite，禁止回退 Chrome**：网页注册、登录、收验证码和核验一律在 Ego Lite（`ego-browser`）内完成。禁止改用 Google Chrome、内置浏览器或 `orca computer` 的网页路径。
2. **先自动解决，跟到底，不甩锅**：
   - 遇到 Cloudflare Turnstile、自定义复选框、1Password 内联生成/保存/填充、原生 JS 对话框或读取已授权邮箱验证码时，先用 **Ego + CUA**（`cua-driver`，全程 `include_screenshot: false`）自行解决。
   - **不要在遇到人机验证或填充摩擦时直接 `task.handOff()` 把用户叫来兜底**；用户交代过的注册/核验事项要一口气跟到控制台核验完成，不要停在半路等用户来催。
   - 只有 Ego 和 CUA 都确实无法推进（如 1Password 扩展锁定需主密码/生物识别、需要本人指纹/双重验证，或 CUA 前台操作也失败）时，才向用户说明具体卡在哪一步。
3. **密码先存后交**：需要设置密码时，必须由 1Password 生成独立随机密码，先保存站点登录条目并确认保存成功，再点击注册提交。
4. **零秘密外泄**：密码、验证码、令牌、API Key 只留在 1Password、目标站点和已授权的邮箱页面内。禁止截图、导出 Cookie、调用 `op` 取密、复制凭据或打印明文；日志、聊天、笔记里只记录长度、布尔判断或脱敏结果。

## 二、先核对任务空间，再核对网站账号

1. 先运行 `ego-browser skill`。只读、遇登录即停等任务限制优先。其他 Bot 曾有的授权不延伸到本次任务。
2. 仅当用户在本次任务或其定时规则中明确指定配置时，按 `help("profiles")` 用 `profiles()` 对名称做全等匹配，要求唯一。新建时用 `taskSpace(本次唯一名称, {profileId: 匹配项.id})`。不要省略参数、模糊匹配、硬编码编号或假设默认配置不变。未指定配置时不枚举、切换或试探配置，按默认路径核对网站账号。若身份不明，先向用户确认。
3. 指定配置时，每次新建或接回，先在 `await listTaskSpaces()` 返回值中仅按 `id === task.spaceId` 找本任务，确认由自己控制且 `profileId` 和 `profileName` 均与目标一致，再导航。字段缺失、冲突或不唯一即停止，不访问账号、不登录、不写业务状态。配置参数仅在创建时生效。禁止取列表最后一项、抢占他人空间或跨配置重试。
4. 只在官方 HTTPS 域名等页面稳定，核验账号菜单等明确身份标识。身份不符时停止，除非另有明确的切换授权。多 Bot 同时工作时按站点、账号和配置协调，已有登录或本人验证在进行就不重复提交。保留自己的空间 ID。

## 三、实战踩坑与解法（症状 → 根因 → 修复）

每次 `ego-browser nodejs` 都是新的 Node 进程，JS 全局变量不保留；用 `const task = await taskSpace(<id>); const page = task.page("<label>");` 重新获取。

### 1. 后台空间无焦点，Turnstile / 点击无反应
- **症状**：`document.hasFocus()` 为 `false`，Turnstile 点了没反应（`tokenLen: 0`），真实鼠标事件被忽略。
- **修复**：交互前先执行 `await page.cdp("Page.bringToFront")`，把任务空间标签切到可见窗口并获取真实 OS 焦点，再操作。

### 2. CUA 屏幕坐标与 Ego 视口坐标错位（点击偏了 100+ px）
- **症状**：按窗口外框坐标换算后点击，落点比目标低了约 100 多像素。
- **根因**：`Browser.getWindowForTarget` 返回的是外层窗口原点（含标签栏/地址栏，如 `(439, 108)`），而网页视口原点是 CUA 树里的 `AXWebArea` frame（如 `(445, 224)`）。
- **修复**：视口 CSS 坐标 = CUA 屏幕坐标 − `AXWebArea` 的 `(x, y)`。全程禁止截图，CUA 只读树时固定 `include_screenshot: false`、`tree_format: "elements"` 并加 `query` 缩小范围。

### 3. Cloudflare Turnstile（closed shadow root + OOPIF + 异步渲染）
- **症状**：`document.querySelectorAll("iframe")` 为空；点击容器后 `tokenLen` 一直为 `0`。
- **根因**：Turnstile 渲染在 closed shadow root + OOPIF 中；外层容器（如 `354×71`）比内部 iframe（如 `300×65`）大且垂直居中；在 "Checking your Browser…" 初始化阶段内部复选框尚未挂载，点击无效。
- **修复**：
  1. `Page.bringToFront` 后，将 `[name=cf-turnstile-response]` 的父容器 `scrollIntoView({block:"center"})` 并读取 `getBoundingClientRect()`。
  2. 先在 CUA 树里确认出现 `AXCheckBox "请验证您是真人"`（或 `包含 Cloudflare 安全质询的小组件` 下已有子节点），再用 `page.mouse.click` 点击复选框/文字中心。
  3. 轮询隐藏 input 的 `value.length > 0`（通常约 794 字符）。
  4. **令牌约 5 分钟过期，且「发送验证码」会消耗令牌**：若发送后令牌被清空，提交注册/登录前必须重新点击获取新令牌。

### 4. 受控输入框用 CUA `set_value` 丢尾字符
- **症状**：`set_value` 填入用户名后末尾少一个字符（如少最后一位字母）。
- **修复**：网页表单优先用 Ego 的 `await page.fill("input[name=...]", value)`，并回读 `value` 或 `value.length` 精确核对。

### 5. Base UI 等自定义复选框点不动
- **症状**：点击 `#legal-consent` 等隐藏 input（`clip-path: inset(50%)`，1×1 固定在 `0,0`）后 `checked` 仍为 `false`。
- **修复**：点击可见的 `[role=checkbox]` / `[data-slot=checkbox]` 元素，回读 `aria-checked="true"` 和隐藏 input 的 `checked === true`。

### 6. 1Password 内联生成与保存（禁截图、后台 AXPress 无效）
- **症状**：后台 `AXPress` 点内联卡片按钮无反应；CUA 窗口像素点击因无截图帧被拒绝；从密码框按 `Tab` 一直在主表单里转，到不了保存卡片。
- **修复**：
  1. 聚焦 `input[type=password]`，按 `Down` + `Return` 选中「使用建议的密码」，自动填满密码与确认密码框。
  2. 内联保存卡片宿主是 `<body>` 末尾的 `<com-1password-notification>`。聚焦最后一个表单控件，按一次 `Tab` 进入该宿主，再在卡片内按 `Tab` 移动。
  3. 每按一次用 `get_window_state({since:"latest", include_screenshot:false})` 查看 `focused_element`（如保险库选择器、`AXButton "保存"`），到位后按 `Return`。
  4. 确认卡片变为「登录 已保存」，必要时在 1Password 桌面端核对条目更新时间，**然后才允许提交注册**。
  5. 若 `<com-1password-uso>` 通行密钥横幅抢占焦点，按 `Escape` 关闭。

### 7. 1Password 重复条目与过期草稿
- **症状**：自动保存或快捷保存产生了两个相似条目（一新一旧、密码长度不同），旧条目还停在编辑草稿状态。
- **修复**：以本次内联卡片更新、时间戳最新且用户名字段正确的条目为准；旧草稿不要保存覆盖，用 `Escape` 放弃。未经用户同意不删除保险库条目，汇报时提醒用户以哪个条目为准。

### 8. 1Password 填充触发原生 JS `confirm()` 死锁（本次最硬的坑）
- **症状**：登录页选中已保存条目后，1Password 调用 `window.confirm("点击 OK 以在 <域名> 填写您 1Password 的项目")`。此后 `page.evaluate` / `page.info()` 全部报 `PageDialogOpenedError` 或 `Timeout in Main Frame`；`page.acceptDialog()` 和 `Page.enable` 也超时；CUA 里对话框窗口（标题 `<域名> 显示`）显示 `ax_window_unresolved`、`is_on_screen: false`，对主窗口发 `Return` 也无效。
- **根因**：
  1. Ego（Electron）的 JS 模态框未正确暴露 AXWindow，也未必响应发往主窗口的按键。
  2. 若对话框是在上一个 `ego-browser nodejs` 进程里弹出的，新 CDP 会话收不到 `Page.javascriptDialogOpening` 事件句柄。
  3. `ego-browser` 的 `page.cdp()` 源码对**除 `Page.handleJavaScriptDialog` 以外**的所有方法都会先执行内部 `#activate`（内部含 `Runtime.evaluate`），而渲染进程被模态框阻塞，导致命令还没发出就超时。
- **修复**：**单独直发**（不要和 `Page.enable` 等调用混在一起）：
  ```js
  await page.cdp("Page.handleJavaScriptDialog", { accept: true });
  ```
  该方法在 `ego-browser` 内会跳过 `#activate`，直接发到现有会话，成功返回 `{}`。随后重新 `page.evaluate` 回读用户名字段和 `password.value.length` 确认自动填充已完成。若直发仍失败，再用 CUA 对对话框窗口尝试前台 `Return` 或 `AXPress`。

### 9. 已授权邮箱收验证码
- **症状**：`orca gmail` 等 API 可能不可用。
- **修复**：在 Candy 明确授权读邮件时，于同一 Ego 任务空间用 `task.newPage()` 打开 Gmail 网页版（`https://mail.google.com/mail/u/0/#search/<关键词>`），提取验证码填入目标站。验证码一次性有效、约 10 分钟过期，用完即弃，完成后关闭邮箱标签页，不读取无关邮件。

### 10. 清理临时空间的误伤风险
- **症状**：调用 `ego.deleteSpaces({ids: [...]})` 想删几个临时空间，却弹出「关闭所有任务空间？活跃任务将停止，固定空间不受影响。」
- **修复**：若 `listTaskSpaces()` 里还有其他 Bot 或用户的空间，**必须点「取消」**，不要为清理临时空间误关他人任务；保留已核验的登录空间即可。

## 四、区分跳转、加载失败和扩展响应

- 等待已登录身份或稳定登录表单。短暂跳转、超时、风控和权限不足分别记录。必要时在同页重试一次只读导航。配置和账号未核实时，不能将登录页归因为原会话失效。即使配置正确，也只报告已观察到的登录要求，除非有明确的过期提示。
- 获准使用 1Password 后，先点真实可见的邮箱或用户名输入框，等待建议面板。若未出现，可聚焦密码框或点击可识别的扩展图标一次。用 `page.snapshot()` 在本地筛选 1Password 面板、解锁提示和匹配条目，只输出判断结果。面板可能收起，单次没看到只能说明未观察到。不要以 `chrome.runtime`、`window.__onepassword`、用扩展 ID 查 DOM、静态页面或 CLI 超时判断扩展是否加载。禁止为诊断列出保险库、通过 CLI 提取密码或导出 Cookie。
- 任务记录仅保留必要时间、配置是否匹配、页面类别、扩展响应类别、是否已提交及是否核验通过。不要记录账号、表单、快照、含参数 URL 或凭据。空白表单只能验证控件响应，不能证明目标站有条目或能完成登录。

## 五、需要重新登录时

1. 仅在允许登录、官方域名正确、扩展已解锁且唯一条目匹配授权账号时，使用扩展控件直接填入官方表单。等待自动提交，确认未提交才手动提交一次。结果不明时先核验，禁止重复提交。凭证留在 1Password 和目标页面之间。工具输出、聊天、剪贴板和日志里都不传递密码、验证码、恢复码或密钥。
2. 遇到人机验证、1Password 内联交互或 JS 对话框时，按上文「实战踩坑与解法」自动处理并回读验证结果；仅在扩展要求解锁、需要指纹/通行密钥/双重验证且自动手段均不可用时，才在 Ego 调用 `task.handOff()` 并明确告知用户卡在哪一步。用户完成后再接回同一任务空间，重新核对活动账号和页面是否到达目标。
3. 登录失败后先读页面提示。遇到密码错误、账号锁定警告或反复验证时暂停，请用户检查。登录成功后只继续这次已授权的工作。

## 六、配置与验收

- 若扩展一直要求独立解锁，先确认它已启用，以及桌面版 1Password 的「设置 → 浏览器」已开启浏览器连接。用户明确授权信任 Ego 时，可用「连接到其他浏览器 → 添加浏览器」选择应用程序里的 `Ego Lite.app`，再从同一设置页核对列表。加入信任后，桌面端解锁期间浏览器能够访问保险库，请按用户授权范围使用。 [1Password 连接其他浏览器](https://support.1password.com/additional-browsers/?mac)
- 1Password 的闲置锁定、锁屏或睡眠时锁定、重新要求账户密码各自独立。取消闲置锁定只会关掉闲置计时。默认沿用用户设置。 [1Password 解锁和自动锁定](https://support.1password.com/unlock-auto-lock/?mac)
- 汇报时说清实际验证到了哪一步，例如当前会话已登录、扩展有响应、或已从登录页验证自动填充并登录成功。通用说明只写方法，不记录真实账号、凭证或任务空间编号。
