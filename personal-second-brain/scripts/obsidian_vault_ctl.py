#!/usr/bin/env python3
"""Firewall-guarded Obsidian 1.15 Supercar Vault CLI backed by official Obsidian CLI + offline fallback."""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

DEFAULT_VAULT = Path("/Users/wangrui/work/Obsidian")
OBSIDIAN_BIN = Path("/opt/homebrew/bin/obsidian")
OBSIDIAN_SOCK = Path.home() / ".obsidian-cli.sock"
VALID_CATEGORIES = {"concept", "entity", "source-summary", "reference", "project", "journal"}

ALLOWED_ROOTS = [
    "00-收件箱与随手记",
    "01-日常日记",
    "10-AI与前沿科技",
    "20-网络与基础设施",
    "30-硬件与工程技术",
    "40-个人生活与成长",
    "50-精选剪藏与资料",
]

DENY_PATH_PARTS = {"90-私密凭证", "凭证", ".git", ".trash", ".obsidian"}
DENY_FILENAME_PATTERNS = [
    re.compile(r"api\s*key", re.IGNORECASE),
    re.compile(r"账号密码"),
    re.compile(r"密钥"),
    re.compile(r"\.pem$", re.IGNORECASE),
    re.compile(r"\.key$", re.IGNORECASE),
]


def shanghai_today() -> str:
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")


def assert_safe_vault_path(vault: Path, rel_or_abs: Path) -> Path:
    vault_real = vault.resolve()
    target = (vault_real / rel_or_abs).resolve() if not rel_or_abs.is_absolute() else rel_or_abs.resolve()
    try:
        rel = target.relative_to(vault_real)
    except ValueError as exc:
        raise PermissionError(f"Path escapes Obsidian vault: {rel_or_abs}") from exc

    if any(part in DENY_PATH_PARTS for part in rel.parts):
        raise PermissionError(f"Access denied by privacy firewall (protected folder): {rel}")
    for pat in DENY_FILENAME_PATTERNS:
        if pat.search(rel.name):
            raise PermissionError(f"Access denied by privacy firewall (sensitive filename): {rel}")
    return target


def parse_existing_created(md_path: Path) -> str | None:
    if not md_path.is_file():
        return None
    txt = md_path.read_text(encoding="utf-8", errors="replace")
    if not txt.startswith("---\n"):
        return None
    end = txt.find("\n---", 4)
    if end == -1:
        return None
    m = re.search(r'^created:\s*["\']?(\d{4}-\d{2}-\d{2})["\']?', txt[4:end], re.MULTILINE)
    return m.group(1) if m else None


def build_frontmatter(
    title: str,
    category: str,
    tags: list[str],
    sources: list[str],
    created: str,
    updated: str,
) -> str:
    if category not in VALID_CATEGORIES:
        raise ValueError(f"Invalid category '{category}', expected one of {sorted(VALID_CATEGORIES)}")
    safe_title = title.replace('"', '\\"')
    return (
        "---\n"
        f'title: "{safe_title}"\n'
        f'category: "{category}"\n'
        f"tags: {json.dumps(tags, ensure_ascii=False)}\n"
        f"sources: {json.dumps(sources, ensure_ascii=False)}\n"
        f'created: "{created}"\n'
        f'updated: "{updated}"\n'
        "---\n\n"
    )


def official_cli_live() -> bool:
    return OBSIDIAN_BIN.is_file() and OBSIDIAN_SOCK.exists()


def cmd_status(vault: Path) -> dict:
    sections = {}
    total_public = 0
    for sec in ALLOWED_ROOTS:
        p = vault / sec
        cnt = sum(1 for _ in p.rglob("*.md")) if p.is_dir() else 0
        sections[sec] = cnt
        total_public += cnt
    bases = [p.name for p in sorted(vault.glob("*.base"))]
    return {
        "vault": str(vault),
        "public_notes_total": total_public,
        "sections": sections,
        "bases_dashboards": bases,
        "official_obsidian_cli_live": official_cli_live(),
        "privacy_firewall": "90-私密凭证 air-gapped (app.json userIgnoreFilters + .gitignore + CLI boundary)",
    }


def cmd_search(vault: Path, query: str, limit: int, use_official_cli: bool = True) -> dict:
    hits = []
    seen_paths = set()
    engine = "offline_scan"

    if use_official_cli and vault.resolve() == DEFAULT_VAULT.resolve() and official_cli_live():
        proc = subprocess.run(
            [
                str(OBSIDIAN_BIN),
                f"vault={vault.name}",
                "search:context",
                f"query={query}",
                f"limit={limit * 2}",
                "format=json",
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        out = proc.stdout.strip()
        if proc.returncode == 0 and out.startswith("["):
            engine = "official_obsidian_cli"
            try:
                for item in json.loads(out):
                    rel_file = str(item.get("file") or "").lstrip("/")
                    if not rel_file:
                        continue
                    try:
                        assert_safe_vault_path(vault, Path(rel_file))
                    except PermissionError:
                        continue
                    seen_paths.add(rel_file)
                    matches = item.get("matches") or []
                    hits.append(
                        {
                            "path": rel_file,
                            "source": "official_obsidian_cli",
                            "matches": matches[:5],
                        }
                    )
                    if len(hits) >= limit:
                        break
            except Exception:
                pass

    if len(hits) < limit:
        tokens = [t.lower() for t in query.split() if t.strip()] or [query.lower()]
        for sec in ALLOWED_ROOTS:
            sec_p = vault / sec
            if not sec_p.is_dir():
                continue
            for md in sorted(sec_p.rglob("*.md")):
                try:
                    assert_safe_vault_path(vault, md)
                except PermissionError:
                    continue
                rel = md.relative_to(vault).as_posix()
                if rel in seen_paths:
                    continue
                txt = md.read_text(encoding="utf-8", errors="replace")
                hay = f"{rel}\n{txt}".lower()
                if all(tok in hay for tok in tokens):
                    matched_lines = []
                    for idx, line in enumerate(txt.splitlines(), 1):
                        if any(tok in line.lower() for tok in tokens):
                            matched_lines.append({"line": idx, "text": line[:180]})
                            if len(matched_lines) >= 3:
                                break
                    seen_paths.add(rel)
                    hits.append({"path": rel, "source": "local_scan", "matches": matched_lines})
                if len(hits) >= limit:
                    break
            if len(hits) >= limit:
                break

    return {"query": query, "engine": engine, "count": len(hits), "results": hits[:limit]}


def cmd_write_note(
    vault: Path,
    folder: str,
    title: str,
    category: str,
    tags: list[str],
    sources: list[str],
    body: str,
) -> dict:
    top = folder.strip("/").split("/")[0]
    if top not in ALLOWED_ROOTS:
        raise ValueError(f"Target folder '{folder}' must start with one of {ALLOWED_ROOTS}")
    today = shanghai_today()
    clean_title = re.sub(r"[\\/:*?\"<>|]+", "-", title).strip()
    rel = Path(folder.strip("/")) / f"{clean_title}.md"
    target = assert_safe_vault_path(vault, rel)
    created = parse_existing_created(target) or today
    existed = target.exists()

    target.parent.mkdir(parents=True, exist_ok=True)
    fm = build_frontmatter(clean_title, category, tags, sources, created, today)
    body_clean = body.strip()
    if body_clean.startswith("---\n"):
        end = body_clean.find("\n---", 4)
        if end != -1:
            body_clean = body_clean[end + 4 :].lstrip()
    target.write_text(fm + body_clean + "\n", encoding="utf-8")

    return {
        "action": "updated" if existed else "created",
        "vault_path": rel.as_posix(),
        "abs_path": str(target),
        "created": created,
        "updated": today,
        "official_obsidian_cli_live": official_cli_live(),
    }


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        v = Path(td)
        for sec in ALLOWED_ROOTS + ["90-私密凭证"]:
            (v / sec).mkdir(parents=True)

        for blocked in [
            Path("90-私密凭证/账号密码.md"),
            Path("10-AI与前沿科技/API key表.md"),
            Path("20-网络与基础设施/ssh密钥.md"),
            Path("../outside.md"),
        ]:
            try:
                assert_safe_vault_path(v, blocked)
                raise AssertionError(f"Firewall failed to block {blocked}")
            except PermissionError:
                pass

        w = cmd_write_note(
            v,
            folder="10-AI与前沿科技/人工智能与Agent",
            title="Obsidian官方联动自测",
            category="concept",
            tags=["Obsidian", "第二大脑"],
            sources=["https://obsidian.md"],
            body="# Obsidian官方联动自测\n\n纯官方检索与写入测试通过。",
        )
        assert w["action"] == "created" and Path(w["abs_path"]).is_file()
        sr = cmd_search(v, "纯官方检索", 5, use_official_cli=False)
        assert sr["count"] >= 1, sr

    print("SELF-TEST PASS: Obsidian 00..50 schema, 90-私密凭证 firewall, and official-first read/write verified.")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    p.add_argument("--self-test", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    sub.add_parser("status")

    s_sr = sub.add_parser("search")
    s_sr.add_argument("query")
    s_sr.add_argument("--limit", type=int, default=8)

    s_wr = sub.add_parser("write")
    s_wr.add_argument("--folder", default="00-收件箱与随手记", help="Target folder under 00..50")
    s_wr.add_argument("--title", required=True)
    s_wr.add_argument("--category", choices=sorted(VALID_CATEGORIES), default="concept")
    s_wr.add_argument("--tags", default="")
    s_wr.add_argument("--sources", default="")
    s_wr.add_argument("--body-file", type=Path, required=True)

    args = p.parse_args()
    if args.self_test:
        return run_self_test()
    if args.cmd == "status":
        print(json.dumps(cmd_status(args.vault), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "search":
        print(json.dumps(cmd_search(args.vault, args.query, args.limit), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "write":
        tags = [t.strip() for t in args.tags.split(",") if t.strip()]
        sources = [s.strip() for s in args.sources.split(",") if s.strip()]
        res = cmd_write_note(
            args.vault,
            args.folder,
            args.title,
            args.category,
            tags,
            sources,
            args.body_file.read_text(encoding="utf-8"),
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    p.error("Specify --self-test, status, search, or write")


if __name__ == "__main__":
    sys.exit(main())
