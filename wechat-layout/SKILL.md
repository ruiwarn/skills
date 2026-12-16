---
name: wechat-layout
description: Use when writing, editing, or laying out a WeChat official-account article and outputting HTML for the official editor.
---

# WeChat official-account HTML

Standalone `.html` for pasting into the WeChat editor. Treat the account as an unverified personal subscription account unless it is confirmed as a verified service account with WeChat Pay; only then may the body keep clickable external `<a href>`.

## 1. Delivery

Check the actual separate cover file, compressed HTML body, and summary deterministically before delivery or draft-box upload by running `python3 /Users/wangrui/.agents/skills/wechat-layout/scripts/wechat_lint.py --html <body.html> --cover <cover> --summary '<summary>'` until it exits 0 (`ok: true`). The cover must be exact 900 × 383 pixels, the HTML `<body>` must contain only the compressed inline-styled article, all image placeholders must have matching files, and the selected title and summary must stay separate. When working as backup, return the files to the requesting owner without logging into the publishing account.

- `<!DOCTYPE html>`, `<meta charset="UTF-8">`, and a mobile `viewport` belong in `<head>`, never `<body>`.
- `<body>` = article only (no title, copy button, or notes). For the primary WeChat owner, save directly into the authorized WeChat draft box in Ego Lite per Section 8 unless Candy asks for files only; for a backup writer, deliver the files without touching any WeChat session.
- Do not put the cover in the HTML.
- Send image files in chat for upload in the editor. Never put image URLs in the body or HTML (`<img src="https://...">`); they usually fail, and even China-accessible hosts are often filtered. No overseas or non-WeChat CDNs. At each image spot: a light dashed rounded box `【建议配图：filename / note】`, and attach that file in chat. Never send only a link.
- Titles, summaries, and the 阅读原文 URL stay in chat, not HTML: ~7 titles, each with a summary ≤54 Chinese characters, each in its own code block; plus one 阅读原文 link (never an X URL) and short caveats. User fills 阅读原文 in the editor before publish; one per article.

## 2. Compatibility

1. Inline CSS on every tag. No `<style>`, classes, external CSS, `var(--...)`, or `<script>`.
2. No `position:absolute/fixed`, CSS Grid, complex flex, hover animation, or `<iframe>`. Use a simple `<table>` for columns/comparisons.
3. `text-align:left` everywhere. Never `justify`.
4. One brand color (default `#07c160`; or `#2563eb` / `#4f46e5` if the topic fits) + warning `#f59e0b` + neutrals.
5. Compress `<body>`: no newlines, spaces, or blank lines between tags (`></`). Same for `table`/`tr`/`th`/`td`. `<head>` may be formatted; the body must not. Source indentation becomes empty paragraphs or long gaps after paste, especially before tables and images.

## 3. Type and spacing

- Font: `-apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", sans-serif`
- Body: `16px` (15–16 ok), line-height `1.85`, letter-spacing `0.5px`, color `#2b2b2b`.
- Do not space with source blank lines or `<p>` `margin-bottom` (WeChat stacks default paragraph margin; looks like 1.5 blank lines). Use:

`<section style="margin:0;padding:0 0 12px;font-size:16px;line-height:1.85;letter-spacing:0.5px;color:#2b2b2b;text-align:left;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Helvetica Neue',sans-serif;">...</section>`

- `margin` must be `0`. Spacing is only `padding-bottom:12px`. No empty `<p>`, `<p><br></p>`, or extra `<br>`. Aim for 3–4 phone lines per paragraph.
- Wrap images in `<section style="margin:0;padding:12px 0 6px;">` and tables in `<section style="margin:0;padding:24px 0;">`. Do not let a table sit flush against nearby text, and do not use inter-tag spaces for gaps.

## 4. Tables

- Table: `width:100%;border-collapse:collapse;font-size:14px;` (optional `cellspacing="0" cellpadding="0"`). Every `th`/`td` needs its own border, padding, and alignment: `padding:10px 12px`, header fill e.g. `#e6f7ee` + bold, zebra `#f9fafb`, border `#e5e7eb`, left, `vertical-align:top`. Compress the table to contiguous tags.
- Short label columns (口径, 节点, 年份): `white-space:nowrap;word-break:keep-all`. Size to the longest label; do not lock a large width %. Example: 6 Chinese characters → `width:8em` (includes padding). Labels must nowrap, or two-character headers like 口径 stack vertically.
- Long explanation cells: `table-layout:fixed` and `word-break:break-all;overflow-wrap:break-word;word-wrap:break-word;white-space:normal;line-height:1.75`. `keep-all` there prevents Chinese wrapping and overflows the screen.
- If all cells are short: `table-layout:auto`, label columns `width:1%` + nowrap; leftover width goes to the other columns.

## 5. Components (all inline)

1. H2: numbered capsule (`01`, brand fill, white type, rounded) or 4px brand left bar + 18px bold brand text. `margin:30px 0 14px`.
2. H3: small swatch or dot + 16px bold `#111827`.
3. Lead/quote: card `#f4f9f6`, 4px brand left bar, `padding:12px 14px`, rounded. Key words may be brand-bold or `<span style="background:#e6f7ee;color:#057a44;padding:1px 5px;border-radius:3px;font-weight:700;">...</span>`. Do not use a highlight block as a second title, and do not repeat the article title in the lead.
4. Tip/prompt card: `#f6f8fa`, small header, left bar.
5. Lists: avoid native `<ul>`/`<ol>` indent bugs. Use a `<section>` card or `▸` / `✅` / `❌` / `①②③`, as **bold takeaway**: detail.
6. Inline code: `<code>`, bg `#f0f2f5`, `#c7254e`, mono, `padding:1px 5px;border-radius:3px`.
7. Code block: `#1e293b` card, text `#e2e8f0`, `white-space:pre-wrap;word-break:break-all`. Header dots are inline `<span>`s, never `position:absolute/fixed`.
8. Caveat box: `#fffbeb`, 4px left bar `#f59e0b`.
9. Section break: short centered bar or `border-top:1px dashed #d1d5db`.

## 6. Links (personal subscription account)

The body cannot have clickable external links. The editor strips non-whitelisted `<a href>`, leaving dead text. Changing href, target, or color does not fix this.

- Allowed: already-published official-account URLs at `https://mp.weixin.qq.com/`, as `<a href="https://mp.weixin.qq.com/s/..." style="color:#576b95;">anchor</a>`. Insert mini programs with the editor, not custom HTML jumps.
- No external `<a href>` in the body (GitHub, docs, X, blogs, ordinary sites). No `javascript:`, short-link redirects, links hidden on images, or third-party shorteners (bit.ly, t.cn, dwz).
- Citations: title + gray superscript, e.g. `官方说明<span style="color:#9ca3af;font-size:12px;vertical-align:super;">[1]</span>`. The number must not be an external `<a>`.
- Full URLs in their own block, not mid-paragraph: `#576b95`, `word-break:break-all`, `text-align:left`, in `<span>`, `<p>`, or `<section>`, never `<a>`. You may add “长按链接即可复制，到浏览器打开”.
- End with a rounded 相关资源 card: `[1] title + full URL`. Prefer official canonical URLs; if there is no short form, keep the full URL and let it wrap.
- Plain-text URLs in a published article usually are not tappable; readers long-press to copy. 阅读原文 is the official footer outbound slot; do not put it in the HTML.

## 7. Writing

Choose structure to fit the topic; do not force a before/after table plus end caveats every time.

1. Make the point and why it is worth reading clear in plain language first. Do not lead with jargon or caveats.
2. Use comparison tables or steps only when they help the reader understand faster.
3. Light tone, short paragraphs. Spacing is still `padding-bottom:12px`; do not add a blank line between paragraphs.
4. Keep caveats, but put them late and short so they do not take over.
5. Cover and title must match the click promise; the body must deliver.

When fixing an existing draft, change only the formatting that was flagged. Do not rewrite wording unless the user asked for content changes.

## 8. Ego Lite draft-box delivery (primary WeChat specialist only)

Backup roles (`写作专家`) skip this section and never log into `mp.weixin.qq.com`. When `公众号专家` delivers a finished package under Candy's draft-box authorization:

1. Run `ego-browser skill` and open a task space in the Ego Lite profile holding Candy's WeChat session (`火鸡程序员 1 号`). Verify login via `fetch("https://mp.weixin.qq.com/cgi-bin/homepage?t=homepage/new&lang=zh_CN", {credentials: "include"})`; if `请重新登录` appears, hand off to Candy once with exact instructions instead of retrying. If local-network permission delegates the space, call `takeOverTaskSpace(<id>)` before resuming.
2. Target the body `.ProseMirror` editor (the longer `innerText` instance, not the preview shell) and dispatch a `ClipboardEvent("paste")` with `DataTransfer.setData("text/html", compressedBody)` so inline styles land intact. Set `#title` and `#js_description` through the native `HTMLTextAreaElement.prototype` value setter and dispatch `input`, `change`, and `blur`.
3. Upload the verified 900 × 383 cover through the body toolbar `input[type=file]` so it enters the media library, then open `.js_imagedialog` (`从图片库选择`), select the uploaded image, confirm the 2.35:1 / 1:1 crop modal, and verify `.js_cover_preview_new` displays an `mmbiz` background URL. Delete any duplicate `<img>` nodes that the toolbar upload inserted into `.ProseMirror` before saving.
4. Click `保存为草稿`, confirm the URL drops `isNew=1`, fetch a fresh homepage `token`, and verify `title`, `digest`, and `cover` in `cgi-bin/appmsg?...&type=77&action=list_card&token=<token>` (`wx.cgiData`). Never click `发表`, post to X, or fill an X link into `阅读原文` without Candy's separate explicit approval.
