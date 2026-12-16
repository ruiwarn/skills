---
name: personal-second-brain
description: Use to save notes directly into Candy's local Obsidian vault (/Users/wangrui/work/Obsidian), search notes via official Obsidian 1.15 CLI, ingest PDFs/manuals/papers/webpages into high-signal notes, and retrieve source-backed answers across Obsidian and Notion.
---

# Personal Knowledge Base & Obsidian 1.15 Supercar Vault

Candy's primary local Second Brain is the Obsidian `1.15.1` vault at `/Users/wangrui/work/Obsidian`, driven directly by the **official Obsidian CLI** (`/opt/homebrew/bin/obsidian`) and the firewall-guarded controller `/Users/wangrui/.agents/skills/personal-second-brain/scripts/obsidian_vault_ctl.py`. Do **not** use `qmd` to index or search this Obsidian vault (`qmd` is reserved for other non-Obsidian collections).

## 1. Vault folder architecture (Human + AI Co-Pilot)

Never recreate the old `raw/` vs `wiki/` split or any review queue. File notes directly into the matching numbered cabinet:

- `00-收件箱与随手记` — quick thoughts, scratch notes, or items whose domain is not yet settled
- `01-日常日记` — dated `YYYY-MM-DD.md` daily logs (`obsidian daily:append` / `daily:read`)
- `10-AI与前沿科技` — `人工智能与Agent`, `开发与效率工具`, `效率与工作流`
- `20-网络与基础设施` — `网络与代理分流`, `服务器与自托管`, `系统与软路由`
- `30-硬件与工程技术` — `嵌入式系统`, `通信协议`, `电能计量`, `软件设计与架构`, `算法与数据结构`, `专利`, `项目管理`
- `40-个人生活与成长` — `生活手册与避坑`, `影视与书影音`, `深度思维`, `英语学习`
- `50-精选剪藏与资料` — distilled web articles (`defuddle` + `knap`), PDFs/manuals (`markitdown`), and paper reading notes (`arxiv-mcp`)
- `90-私密凭证` — **STRICTLY OFF-LIMITS**. Never read, search, list, or write anything inside `90-私密凭证/` or any credential/key file.

## 2. Searching and querying with Official Obsidian 1.15 CLI

1. **Search before writing**: run `python3 /Users/wangrui/.agents/skills/personal-second-brain/scripts/obsidian_vault_ctl.py search '<keywords>'` (which calls official `/opt/homebrew/bin/obsidian vault="Obsidian" search:context` when Obsidian is open and falls back to offline `00..50` scan when closed, while filtering `90-私密凭证/`). Expand synonyms into 2–3 targeted keyword/tag queries when needed.
2. **Official structured queries (`skills/obsidian-cli/SKILL.md`)**:
   - Tags & properties: `/opt/homebrew/bin/obsidian vault="Obsidian" tags counts sort=count` or `properties format=json`
   - Backlinks & links: `/opt/homebrew/bin/obsidian vault="Obsidian" backlinks path="<folder/note.md>" format=json`
   - Bases database views: `/opt/homebrew/bin/obsidian vault="Obsidian" base:query path="知识全景台账.base" format=json`
   - Link-safe move/rename: `/opt/homebrew/bin/obsidian vault="Obsidian" move path="<old>" to="<new>"` (updates wikilinks across the vault automatically)
3. Format notes, properties, callouts, `.base` views (`知识全景台账.base`), and `.canvas` maps strictly per the official skills (`obsidian-markdown`, `obsidian-bases`, `json-canvas`).

## 3. Writing and distilling high-signal notes

1. **Ingest from primary sources**: use `/Users/wangrui/.local/bin/defuddle parse <url> --md` (optionally piped into `/Users/wangrui/.local/bin/knap`) for clean web articles, `/Users/wangrui/.local/bin/markitdown <file>` or `pdftotext` for PDFs/DOCX/PPTX/EPUBs, and `arxiv-mcp` for original LaTeX paper sections.
2. **Distill only real delta**: cut generic textbook filler. Keep the core mechanism, exact parameters/tables with page or URL citations, author-admitted caveats, and reusable checklists.
3. **Write via the firewall-guarded CLI**: save body Markdown to a temp file and run `python3 /Users/wangrui/.agents/skills/personal-second-brain/scripts/obsidian_vault_ctl.py write --folder '<cabinet/sub>' --title '<Title>' --category <concept|entity|source-summary|reference|project|journal> --tags '<t1,t2>' --sources '<url_or_file>' --body-file <tmp.md>`. Confirm by reading the file back and returning its exact vault path.
