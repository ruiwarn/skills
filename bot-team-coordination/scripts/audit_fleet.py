#!/usr/bin/env python3
"""Deterministic read-only health and architecture audit for Candy's Orca Bot Fleet."""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
BOTS_DIR = HOME / ".orca" / "bots"
SHARED_SKILLS_DIR = HOME / ".agents" / "skills"
COORD_SKILL_MD = SHARED_SKILLS_DIR / "bot-team-coordination" / "SKILL.md"
ORCA_BIN = os.environ.get("ORCA_CLI_COMMAND", "orca")

BACKUP_SKILL_REQUIREMENTS = {
    "红队反方与避坑参谋": ("交付验收官", "red-team-anti-hype"),
    "本地模型与 AI 炼丹师": ("技术研究", "local-llm-ops"),
    "个人知识库与第二大脑": ("写作专家", "personal-second-brain"),
    "技术陪练": ("技术研究", "technical-evaluation"),
    "行业研究": ("技术研究", "industry-evidence"),
    "x 内容研究专家": ("雷达 · 最新最好的真人评价", "radar-social-research"),
    "公众号专家": ("写作专家", "wechat-layout"),
    "去除 AI 味专家": ("写作专家", "unslop"),
    "日报助手": ("写作专家", "unslop"),
}

LEAD_FORBIDDEN_SPECIALIST_SKILLS = {
    "openjlink",
    "openwrt-network-ops",
    "systems-operations",
    "查邮件",
    "blast-radius",
}

RESEARCH_MCP_BOTS = {
    "技术研究": {"firecrawl", "parallel-mcp", "context7", "deepwiki", "arxiv-mcp"},
    "行业研究": {"firecrawl", "parallel-mcp", "scrapling-mcp", "arxiv-mcp"},
    "雷达 · 最新最好的真人评价": {"firecrawl", "parallel-mcp", "deepwiki"},
    "基金研究专家": {"firecrawl", "parallel-mcp"},
    "个人生活": {"apple-mcp"},
    "本地模型与 AI 炼丹师": {"context7", "deepwiki", "firecrawl", "parallel-mcp", "arxiv-mcp"},
    "个人知识库与第二大脑": {"arxiv-mcp", "deepwiki", "firecrawl", "parallel-mcp"},
    "红队反方与避坑参谋": {"firecrawl", "parallel-mcp", "deepwiki", "context7"},
}

CLI_SELF_TESTS = [
    HOME / ".orca/bots/bot-16/skills/embedded-evidence/scripts/dlt_frame_tool.py",
    HOME / ".orca/bots/bot-5/skills/fund-evidence/scripts/nav_calc.py",
    SHARED_SKILLS_DIR / "wechat-layout/scripts/wechat_lint.py",
    HOME / ".orca/bots/bot-3/skills/personal-brief/scripts/life_pulse.py",
    SHARED_SKILLS_DIR / "source-evidence/scripts/tech_pulse.py",
    SHARED_SKILLS_DIR / "bot-team-coordination/scripts/fleet_ctl.py",
    SHARED_SKILLS_DIR / "personal-second-brain/scripts/obsidian_vault_ctl.py",
]

POISONED_MEMORY_PATTERNS = [
    (re.compile(r"操作浏览器一律用\s*CUA"), "instructs CUA for web browser instead of ego-browser"),
    (re.compile(r"用\s*CUA\s*驱动它开标签页"), "instructs CUA to drive EGO browser tabs"),
    (re.compile(r"get_window_state\s*读\s*AX\s*树"), "instructs AX tree workaround instead of ego-browser CLI"),
    (re.compile(r"SOUL\.md\s*已用中文重写"), "stale claim that SOUL.md is written in Chinese"),
]

LEGACY_GROK_TOOL_PATTERNS = [
    (re.compile(r"`x-drafts`"), "references non-existent legacy Grok tool x-drafts"),
    (re.compile(r"`create_posts`"), "references non-existent legacy Grok tool create_posts"),
]


def run_orca_json(*args: str) -> dict:
    proc = subprocess.run(
        [ORCA_BIN, *args, "--json"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"orca {' '.join(args)} failed: {proc.stderr.strip()}")
    payload = json.loads(proc.stdout)
    return payload.get("result", payload)


def run_orca_text(*args: str) -> str:
    proc = subprocess.run(
        [ORCA_BIN, *args],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"orca {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def has_valid_frontmatter(skill_md: Path) -> bool:
    if not skill_md.is_file():
        return False
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    if not text.startswith("---\n"):
        return False
    end = text.find("\n---", 4)
    if end == -1:
        return False
    header = text[4:end]
    return ("name:" in header) and ("description:" in header)


def parse_routing_table(md_path: Path) -> dict:
    rows = {}
    if not md_path.is_file():
        return rows
    for line in md_path.read_text(encoding="utf-8").splitlines():
        striped = line.strip()
        if not striped.startswith("|"):
            continue
        cells = [c.strip() for c in striped.strip("|").split("|")]
        if len(cells) < 6 or cells[0] in ("主岗", "---") or set(cells[0]) <= {"-"}:
            continue
        rows[cells[0]] = {
            "scope": cells[1],
            "key_skill": cells[2],
            "evidence": cells[3],
            "backup": cells[4],
            "backup_scope": cells[5],
        }
    return rows


def audit() -> dict:
    failures = []
    warnings = []
    stats = {}

    live_bots = run_orca_json("bot", "list")["bots"]
    automations = run_orca_json("automations", "list")["automations"]
    open_items_text = run_orca_text("bot", "item", "list")

    live_by_id = {b["id"]: b for b in live_bots}
    live_by_name = {b["name"]: b for b in live_bots}
    stats["live_bots"] = len(live_bots)
    stats["automations_total"] = len(automations)
    stats["automations_enabled"] = sum(1 for a in automations if a.get("enabled"))

    # 1. Roster-to-disk bijection
    disk_dirs = sorted(p for p in BOTS_DIR.iterdir() if p.is_dir())
    stats["disk_bot_dirs"] = len(disk_dirs)
    disk_by_id = {}
    names_on_disk = {}

    for d in disk_dirs:
        bj = d / "bot.json"
        if not bj.is_file():
            failures.append(f"roster_disk_bijection: {d.name} missing bot.json")
            continue
        meta = json.loads(bj.read_text(encoding="utf-8"))
        bid = meta.get("id")
        bname = meta.get("name")
        names_on_disk.setdefault(bname, []).append(d.name)
        if bid not in live_by_id:
            failures.append(
                f"roster_disk_bijection: zombie directory {d.name} ({bname}, {bid}) not in live orca bot list"
            )
        else:
            disk_by_id[bid] = (d, meta)

    for bname, dirs in sorted(names_on_disk.items()):
        if len(dirs) > 1:
            failures.append(
                f"roster_disk_bijection: duplicate bot name '{bname}' across directories {dirs}"
            )

    for bid, b in live_by_id.items():
        if bid not in disk_by_id:
            failures.append(f"roster_disk_bijection: live bot '{b['name']}' ({bid}) has no disk folder")
        if b.get("paused"):
            warnings.append(f"roster_availability: live bot '{b['name']}' is paused")

    # 2. SOUL, Skill topology, Memory hygiene, MCP tools across live bots
    cross_home_links = 0
    version_pinned_links = 0
    total_skill_bindings = 0

    for bid, b in live_by_id.items():
        if bid not in disk_by_id:
            continue
        d, _ = disk_by_id[bid]
        bname = b["name"]

        # SOUL checks
        soul_p = d / "SOUL.md"
        if not soul_p.is_file() or soul_p.stat().st_size < 300:
            failures.append(f"soul_integrity: {bname} ({d.name}) missing or stub SOUL.md")
            soul_text = ""
        else:
            soul_text = soul_p.read_text(encoding="utf-8")
            first_line = soul_text.lstrip().splitlines()[0] if soul_text.strip() else ""
            if not first_line.startswith("# "):
                failures.append(f"soul_integrity: {bname} SOUL.md missing top-level H1 heading")
            if "fleet-operations" not in soul_text:
                failures.append(f"soul_integrity: {bname} SOUL.md does not reference fleet-operations")
            if "Ego Lite" not in soul_text:
                failures.append(f"soul_integrity: {bname} SOUL.md missing Ego Lite rule")

        skills_dir = d / "skills"
        mounted_skills = set()
        if not skills_dir.is_dir():
            failures.append(f"skill_topology: {bname} ({d.name}) missing skills/ directory")
        else:
            for sp in sorted(skills_dir.iterdir()):
                if sp.name.startswith("."):
                    continue
                total_skill_bindings += 1
                mounted_skills.add(sp.name)
                if sp.is_symlink():
                    raw_target = os.readlink(sp)
                    if "/Versions/" in raw_target:
                        version_pinned_links += 1
                        failures.append(
                            f"skill_topology: {bname}/skills/{sp.name} pins app bundle version '{raw_target}'"
                        )
                    if "/.orca/bots/" in raw_target:
                        cross_home_links += 1
                        failures.append(
                            f"skill_topology: {bname}/skills/{sp.name} couples to private bot home '{raw_target}'"
                        )
                real_md = sp.resolve() / "SKILL.md"
                if not has_valid_frontmatter(real_md):
                    failures.append(
                        f"skill_topology: {bname}/skills/{sp.name} missing valid SKILL.md frontmatter"
                    )
                else:
                    sk_text = real_md.read_text(encoding="utf-8", errors="replace")
                    for pat, reason in LEGACY_GROK_TOOL_PATTERNS:
                        if pat.search(sk_text):
                            failures.append(
                                f"skill_hygiene: {bname}/skills/{sp.name} {reason}"
                            )

        # Verify SOUL skill references exist in mounted_skills
        for ref_sk in sorted(set(re.findall(r"skills/([A-Za-z0-9_\-\u4e00-\u9fff]+)", soul_text))):
            if ref_sk not in mounted_skills:
                failures.append(
                    f"soul_integrity: {bname} SOUL.md references skills/{ref_sk} but it is not mounted"
                )

        # Lead boundary check
        if bname == "军团总管":
            leaked = mounted_skills & LEAD_FORBIDDEN_SPECIALIST_SKILLS
            if leaked:
                failures.append(
                    f"boundary_discipline: 军团总管 mounts specialist-only skills {sorted(leaked)}"
                )

        # Memory checks
        mem_p = d / "MEMORY.md"
        if mem_p.is_file():
            mem_text = mem_p.read_text(encoding="utf-8")
            for ref_m in sorted(set(re.findall(r"memory/([A-Za-z0-9_\-\./\u4e00-\u9fff]+\.md)", mem_text))):
                if not (d / "memory" / ref_m).is_file():
                    failures.append(
                        f"memory_hygiene: {bname} MEMORY.md references missing memory/{ref_m}"
                    )
            for line in mem_text.splitlines():
                if not line.strip().startswith("-"):
                    continue
                for pat, reason in POISONED_MEMORY_PATTERNS:
                    if pat.search(line):
                        failures.append(f"memory_hygiene: {bname} MEMORY.md {reason}: {line.strip()}")

        # MCP bot-tools checks
        tools_p = d / ".orca" / "bot-tools.json"
        configured_tools = set()
        if tools_p.is_file():
            try:
                tdata = json.loads(tools_p.read_text(encoding="utf-8"))
                for srv in tdata.get("servers", []):
                    sname = srv.get("name", "")
                    configured_tools.add(sname)
                    if "grok" in sname.lower():
                        failures.append(f"mcp_tools_integrity: {bname} still configures paid tool '{sname}'")
                    for arg in srv.get("args", []):
                        if isinstance(arg, str) and arg.startswith("/Users/") and not Path(arg).exists():
                            failures.append(
                                f"mcp_tools_integrity: {bname} tool '{sname}' missing path '{arg}'"
                            )
            except Exception as exc:
                failures.append(f"mcp_tools_integrity: {bname} invalid bot-tools.json: {exc}")

        if bname in RESEARCH_MCP_BOTS:
            missing_mcp = RESEARCH_MCP_BOTS[bname] - configured_tools
            if missing_mcp:
                failures.append(
                    f"mcp_tools_integrity: research bot '{bname}' missing free MCPs {sorted(missing_mcp)}"
                )

    stats["total_skill_bindings"] = total_skill_bindings
    stats["cross_home_links"] = cross_home_links
    stats["version_pinned_links"] = version_pinned_links

    # 3. Routing table coverage
    routing_rows = parse_routing_table(COORD_SKILL_MD)
    stats["routing_rows"] = len(routing_rows)
    specialists = {name for name in live_by_name if name != "军团总管"}

    for sp_name in sorted(specialists - set(routing_rows)):
        failures.append(f"routing_table_coverage: live specialist '{sp_name}' missing from bot-team-coordination table")
    for dead_name in sorted(set(routing_rows) - specialists):
        failures.append(f"routing_table_coverage: table lists non-existent specialist '{dead_name}'")

    for sp_name, row in sorted(routing_rows.items()):
        if sp_name not in live_by_name:
            continue
        bid = live_by_name[sp_name]["id"]
        if bid not in disk_by_id:
            continue
        d, _ = disk_by_id[bid]
        key_sk = row["key_skill"]
        if not (d / "skills" / key_sk / "SKILL.md").is_file():
            failures.append(
                f"routing_table_coverage: '{sp_name}' missing key skill '{key_sk}'"
            )
        bkp = row["backup"]
        if bkp != "—":
            if bkp not in live_by_name:
                failures.append(f"routing_table_coverage: '{sp_name}' backup '{bkp}' not in live roster")
            elif sp_name in BACKUP_SKILL_REQUIREMENTS:
                expected_bkp, req_sk = BACKUP_SKILL_REQUIREMENTS[sp_name]
                bkp_dir, _ = disk_by_id[live_by_name[bkp]["id"]]
                if bkp != expected_bkp or not (bkp_dir / "skills" / req_sk / "SKILL.md").is_file():
                    failures.append(
                        f"routing_table_coverage: backup '{bkp}' for '{sp_name}' missing required skill '{req_sk}'"
                    )

    # 4. Automation health & Waiting item cross-check
    auto_by_id = {a["id"]: a for a in automations}
    for a in automations:
        aname = a.get("name", a["id"])
        bot_cfg = a.get("bot") or {}
        bid = bot_cfg.get("botId")
        if bid not in live_by_id:
            failures.append(f"automation_health: '{aname}' targets missing botId {bid}")
            continue
        owner_bot = live_by_id[bid]
        owner_dir = disk_by_id[bid][0]
        if a.get("enabled") and owner_bot.get("paused"):
            failures.append(f"automation_health: enabled automation '{aname}' owned by paused bot '{owner_bot['name']}'")

        prompt = a.get("prompt", "")
        for sk_ref in sorted(set(re.findall(r"skills/([A-Za-z0-9_\-\u4e00-\u9fff]+)/SKILL\.md", prompt))):
            if not (owner_dir / "skills" / sk_ref / "SKILL.md").is_file():
                failures.append(
                    f"automation_health: '{aname}' references missing {owner_bot['name']}/skills/{sk_ref}/SKILL.md"
                )

        rrule = a.get("rrule") or ""
        if a.get("enabled") and rrule and bot_cfg.get("runsIn") != "chat":
            failures.append(
                f"automation_health: scheduled automation '{aname}' uses runsIn='{bot_cfg.get('runsIn')}' instead of 'chat' (owner prefers Home Chat without tab switching)"
            )
        is_hourly_or_faster = (rrule == "0 * * * *") or ("FREQ=HOURLY" in rrule) or ("FREQ=MINUTELY" in rrule)
        if a.get("enabled") and is_hourly_or_faster:
            if "NO_REPLY" not in prompt:
                failures.append(
                    f"automation_health: high-frequency automation '{aname}' lacks NO_REPLY silent exit on unchanged state"
                )

    for full_id, a in auto_by_id.items():
        short_id = full_id.split("-")[0]
        if not a.get("enabled") and (short_id in open_items_text or full_id in open_items_text):
            warnings.append(
                f"item_automation_mismatch: open Waiting item references disabled automation {short_id} ('{a.get('name')}')"
            )

    # 5. Deterministic CLI weapons self-test & official Obsidian / markitdown binaries check
    for req_bin in [
        HOME / ".local/bin/markitdown",
        HOME / ".local/bin/defuddle",
        HOME / ".local/bin/knap",
        Path("/opt/homebrew/bin/obsidian"),
    ]:
        if not req_bin.exists():
            failures.append(f"cli_weapons: missing required binary {req_bin}")
    for script_p in CLI_SELF_TESTS:
        if not script_p.is_file():
            failures.append(f"cli_weapons: missing {script_p}")
            continue
        proc = subprocess.run([sys.executable, str(script_p), "--self-test"], capture_output=True, text=True, timeout=15)
        if proc.returncode != 0:
            failures.append(f"cli_weapons: self-test failed for {script_p.name}: {proc.stderr.strip()}")
    stats["cli_weapons_verified"] = len(CLI_SELF_TESTS)

    # 6. Lead dispatch reply loop: surface dispatches the lead never got a real reply for
    proc = subprocess.run(
        [sys.executable, str(SHARED_SKILLS_DIR / "bot-team-coordination/scripts/fleet_ctl.py"), "pending", "--json"],
        capture_output=True, text=True, timeout=40,
    )
    if proc.returncode != 0:
        warnings.append(f"dispatch_reply_loop: fleet_ctl.py pending failed: {proc.stderr.strip()[:200]}")
    else:
        for row in json.loads(proc.stdout or "[]"):
            warnings.append(
                f"dispatch_reply_loop: [{row['state']}] {row['dispatch']} '{row['subject']}' unread={row['unread_replies']}"
            )

    return {
        "ok": len(failures) == 0,
        "stats": stats,
        "failure_count": len(failures),
        "warning_count": len(warnings),
        "failures": failures,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    args = parser.parse_args()

    report = audit()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        status = "PASS" if report["ok"] else "FAIL"
        print(
            f"[{status}] live_bots={report['stats']['live_bots']} "
            f"disk_dirs={report['stats']['disk_bot_dirs']} "
            f"skill_bindings={report['stats']['total_skill_bindings']} "
            f"automations={report['stats']['automations_enabled']}/{report['stats']['automations_total']} "
            f"failures={report['failure_count']} warnings={report['warning_count']}"
        )
        for f in report["failures"]:
            print(f"  FAIL: {f}")
        for w in report["warnings"]:
            print(f"  WARN: {w}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
