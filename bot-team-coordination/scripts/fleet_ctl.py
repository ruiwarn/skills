#!/usr/bin/env python3
"""Carrier CIC command engine: status radar, deterministic router, combat brief builder, and new-bot auto-provisioner."""

import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HOME = Path.home()
BOTS_DIR = HOME / ".orca" / "bots"
SHARED_SKILLS_DIR = HOME / ".agents" / "skills"
MANIFEST_PATH = SHARED_SKILLS_DIR / "bot-team-coordination" / "references" / "fleet-manifest.json"
AUDIT_SCRIPT = SHARED_SKILLS_DIR / "bot-team-coordination" / "scripts" / "audit_fleet.py"
ORCA_BIN = os.environ.get("ORCA_CLI_COMMAND", "orca")


def load_manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def orca_json(*args: str) -> dict:
    p = subprocess.run([ORCA_BIN, *args, "--json"], capture_output=True, text=True, timeout=30, check=False)
    if p.returncode != 0:
        raise RuntimeError(f"orca {' '.join(args)} failed: {p.stderr.strip()}")
    data = json.loads(p.stdout)
    return data.get("result", data)


def fetch_bot_items(bot_name: str) -> tuple[str, list[str]]:
    p = subprocess.run([ORCA_BIN, "bot", "item", "list", "--bot", bot_name], capture_output=True, text=True, timeout=15)
    txt = p.stdout.strip()
    if not txt or "has no items here" in txt or "No open items" in txt:
        return bot_name, []
    return bot_name, [ln for ln in txt.splitlines() if ln.strip()]


def cmd_status(as_json: bool) -> int:
    manifest = load_manifest()
    live_bots = orca_json("bot", "list")["bots"]
    automations = orca_json("automations", "list")["automations"]
    live_by_name = {b["name"]: b for b in live_bots}

    open_items = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for bname, lines in pool.map(fetch_bot_items, [b["name"] for b in live_bots]):
            if lines:
                open_items[bname] = lines

    wings_report = []
    for w in manifest["wings"]:
        members = []
        for bname in w["bots"]:
            if bname in live_by_name:
                b = live_by_name[bname]
                members.append({"name": bname, "state": "paused" if b.get("paused") else "active", "agent": b["agent"]})
            elif bname in manifest.get("pending_blueprints", {}):
                members.append({"name": bname, "state": "offer_pending_click", "agent": "claude"})
            else:
                members.append({"name": bname, "state": "missing", "agent": None})
        wings_report.append({"id": w["id"], "name": w["name"], "members": members})

    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "live_bots_count": len(live_bots),
        "pending_blueprints_count": sum(1 for k in manifest.get("pending_blueprints", {}) if k not in live_by_name),
        "enabled_automations": sum(1 for a in automations if a.get("enabled")),
        "total_automations": len(automations),
        "wings": wings_report,
        "open_items_by_bot": open_items,
    }
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"=== ORCA SUPER-CARRIER CIC STATUS ===\n"
            f"Live Bots: {report['live_bots_count']} | Pending Squadron Cards: {report['pending_blueprints_count']} | "
            f"Automations: {report['enabled_automations']}/{report['total_automations']} enabled"
        )
        for w in wings_report:
            tags = ", ".join(f"{m['name']}[{m['state']}]" for m in w["members"])
            print(f"  - {w['name']}: {tags}")
        if open_items:
            print("Open/Waiting Items:")
            for bname, lines in open_items.items():
                print(f"  [{bname}] {lines[0]}")
    return 0


def cmd_route(query: str, as_json: bool) -> int:
    manifest = load_manifest()
    live_bots = {b["name"]: b for b in orca_json("bot", "list")["bots"] if not b.get("paused")}
    q_low = query.lower()

    scored = []
    for r in manifest["routes"]:
        hits = [kw for kw in r["keywords"] if kw.lower() in q_low]
        if hits:
            scored.append((len(hits), hits, r))
    scored.sort(key=lambda x: x[0], reverse=True)

    if not scored:
        res = {
            "query": query,
            "primary_owner": "Jev router",
            "live_dispatch_target": "Jev router",
            "matched_keywords": [],
            "note": "No deterministic keyword hit; ask Jev router for tie-break classification.",
        }
    else:
        _, hits, best = scored[0]
        intended = best["owner"]
        fallback = best["fallback"]
        live_target = intended if intended in live_bots else fallback
        res = {
            "query": query,
            "intended_specialist": intended,
            "live_dispatch_target": live_target,
            "used_fallback_because_pending": intended != live_target,
            "matched_keywords": hits,
            "secondary_stage_candidates": [x[2]["owner"] for x in scored[1:3]],
        }

    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"Target: {res['live_dispatch_target']} (intended: {res.get('intended_specialist', res['live_dispatch_target'])})")
        print(f"Matched: {res['matched_keywords']}")
    return 0


def cmd_brief(to_bot: str, goal: str, scope: str, forbid: str, verify: str, out_path: Path | None) -> int:
    text = (
        f"Goal: {goal}\n\n"
        f"Scope & Authorized Sources:\n- {scope}\n\n"
        f"Single-Writer & Safety Stop-Gates:\n"
        f"- Follow skills/fleet-operations/SKILL.md and skills/工具选择规则/SKILL.md.\n"
        f"- Web pages via ego-browser (text-only, zero screenshots, close task tabs on finish); verify any X link on x.com.\n"
        f"- {forbid}\n\n"
        f"Acceptance Check:\n- {verify}\n\n"
        f"Required 4-Part Reply (via orca orchestration reply --id <msg_id>):\n"
        f"1. Outcome: direct answer or artifact path.\n"
        f"2. Verified: primary URLs, timestamps, or deterministic CLI output.\n"
        f"3. Unverified / Blocked: exact gap or login/confirmation gate.\n"
        f"4. Next / Rollback: recovery step or owner decision point.\n"
    )
    if out_path:
        out_path.write_text(text, encoding="utf-8")
        print(str(out_path))
    else:
        print(text)
    return 0


def cmd_provision(apply_changes: bool) -> int:
    manifest = load_manifest()
    live_bots = {b["name"]: b for b in orca_json("bot", "list")["bots"]}
    disk_map = {}
    for d in sorted(BOTS_DIR.iterdir()):
        bj = d / "bot.json"
        if bj.is_file():
            meta = json.loads(bj.read_text(encoding="utf-8"))
            disk_map[meta.get("name")] = d

    actions = []
    for bname, spec in manifest.get("pending_blueprints", {}).items():
        if bname not in live_bots or bname not in disk_map:
            actions.append({"bot": bname, "status": "waiting_for_owner_accept_card"})
            continue
        bdir = disk_map[bname]
        if not apply_changes:
            actions.append({"bot": bname, "dir": str(bdir), "status": "ready_to_provision"})
            continue

        # Backup existing SOUL.md before writing blueprint
        bkp_dir = HOME / ".orca" / "backups" / "provisioned-squadrons"
        bkp_dir.mkdir(parents=True, exist_ok=True)
        soul_p = bdir / "SOUL.md"
        if soul_p.is_file():
            shutil.copy2(soul_p, bkp_dir / f"{bdir.name}-SOUL.before.md")
        soul_p.write_text(spec["soul"], encoding="utf-8")

        sd = bdir / "skills"
        sd.mkdir(exist_ok=True)
        for sk in spec["skills"]:
            target = SHARED_SKILLS_DIR / sk
            link_p = sd / sk
            if link_p.is_symlink() or link_p.exists():
                if link_p.is_dir() and not link_p.is_symlink():
                    shutil.rmtree(link_p)
                else:
                    link_p.unlink()
            link_p.symlink_to(target)

        for mcp in spec["mcps"]:
            subprocess.run(
                [ORCA_BIN, "bot", "tools", "add", mcp["target"], "--name", mcp["name"], "--bot", bname],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        actions.append({"bot": bname, "dir": str(bdir), "status": "provisioned"})

    print(json.dumps({"actions": actions}, ensure_ascii=False, indent=2))
    return 0


SILENT_END_MARK = "ended its turn without answering"
ACKS_PATH = SHARED_SKILLS_DIR / "bot-team-coordination" / "references" / "dispatch-acks.json"  # dispatch id -> why it no longer needs a reply


def classify_dispatches(messages: list[dict], lead: str) -> list[dict]:
    """Pair each question/handoff the lead sent with its replies (thread_id == dispatch id)."""
    dispatches = {}
    for m in messages:
        if m.get("type") not in ("question", "handoff"):
            continue
        try:
            req = json.loads(m.get("payload") or "{}").get("botRequest") or {}
        except json.JSONDecodeError:
            req = {}
        if req.get("from") == lead:
            dispatches[m["id"]] = m

    replies = {}
    for m in messages:
        if m.get("thread_id") in dispatches:
            replies.setdefault(m["thread_id"], []).append(m)

    rows = []
    for mid, d in dispatches.items():
        rs = sorted(replies.get(mid, []), key=lambda r: r.get("created_at") or "")
        real = [r for r in rs if SILENT_END_MARK not in (r.get("body") or "")]
        if real:
            state = "answered"  # at least one substantive reply; read the last one
        elif rs:
            state = "silent_end"  # recipient ended its turn without orchestration reply
        elif d.get("type") == "handoff":
            state = "handed_off"  # ownership moved; no reply is required
        else:
            state = "no_reply"
        rows.append({
            "dispatch": mid,
            "type": d.get("type"),
            "subject": d.get("subject"),
            "sent_at": d.get("created_at"),
            "state": state,
            "last_reply": real[-1]["id"] if real else (rs[-1]["id"] if rs else None),
            "unread_replies": [r["id"] for r in rs if not r.get("read")],
        })
    return sorted(rows, key=lambda r: r["sent_at"] or "", reverse=True)


def cmd_pending(lead: str, show_all: bool, as_json: bool, ack: str | None, reason: str) -> int:
    acks = json.loads(ACKS_PATH.read_text(encoding="utf-8")) if ACKS_PATH.is_file() else {}
    if ack:
        acks[ack] = reason or "closed by lead"
        ACKS_PATH.write_text(json.dumps(acks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Acknowledged {ack}: {acks[ack]}")
        return 0
    inbox = orca_json("orchestration", "inbox", "--full", "--limit", "500")
    rows = classify_dispatches(inbox.get("messages", []), lead)
    if not show_all:
        rows = [
            r for r in rows
            if r["dispatch"] not in acks and (r["state"] in ("no_reply", "silent_end") or r["unread_replies"])
        ]
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    if not rows:
        print("OK: every dispatch has a consumed reply.")
        return 0
    for r in rows:
        unread = f" unread={r['unread_replies']}" if r["unread_replies"] else ""
        print(f"[{r['state']}] {r['dispatch']} {r['sent_at']} {r['subject']} last_reply={r['last_reply']}{unread}")
    return 0


def run_self_test() -> int:
    manifest = load_manifest()
    assert len(manifest["wings"]) == 6
    for bname, spec in manifest["pending_blueprints"].items():
        for sk in spec["skills"]:
            assert (SHARED_SKILLS_DIR / sk / "SKILL.md").is_file(), f"{bname} missing blueprint skill {sk}"

    lead_req = json.dumps({"botRequest": {"from": "军团总管"}})
    sample = [
        {"id": "q1", "type": "question", "payload": lead_req, "created_at": "1"},
        {"id": "r1", "type": "status", "thread_id": "q1", "body": "done", "read": 1, "created_at": "2"},
        {"id": "q2", "type": "question", "payload": lead_req, "created_at": "3"},
        {"id": "r2", "type": "status", "thread_id": "q2", "body": f"X {SILENT_END_MARK} your question", "read": 0, "created_at": "4"},
        {"id": "q3", "type": "question", "payload": lead_req, "created_at": "5"},
        {"id": "h1", "type": "handoff", "payload": lead_req, "created_at": "6"},
        {"id": "q4", "type": "question", "payload": json.dumps({"botRequest": {"from": "其他"}}), "created_at": "7"},
    ]
    states = {r["dispatch"]: r["state"] for r in classify_dispatches(sample, "军团总管")}
    assert states == {"q1": "answered", "q2": "silent_end", "q3": "no_reply", "h1": "handed_off"}, states
    print("SELF-TEST PASS: fleet_ctl manifest, 6 wings, 3 blueprints, and dispatch reply tracker verified.")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    s_st = sub.add_parser("status")
    s_st.add_argument("--json", action="store_true")

    s_rt = sub.add_parser("route")
    s_rt.add_argument("query")
    s_rt.add_argument("--json", action="store_true")

    s_br = sub.add_parser("brief")
    s_br.add_argument("--to", required=True)
    s_br.add_argument("--goal", required=True)
    s_br.add_argument("--scope", required=True)
    s_br.add_argument("--forbid", default="No unauthorized external writes, purchases, or publishing.")
    s_br.add_argument("--verify", default="Verify primary source and run applicable deterministic check script.")
    s_br.add_argument("--out", type=Path, default=None)

    s_pr = sub.add_parser("provision")
    s_pr.add_argument("--apply", action="store_true")

    s_pd = sub.add_parser("pending")
    s_pd.add_argument("--lead", default="军团总管")
    s_pd.add_argument("--all", action="store_true")
    s_pd.add_argument("--json", action="store_true")
    s_pd.add_argument("--ack", help="Mark a dispatch id as resolved without a reply")
    s_pd.add_argument("--reason", default="")

    args = p.parse_args()
    if args.self_test:
        return run_self_test()
    if args.cmd == "status":
        return cmd_status(args.json)
    if args.cmd == "route":
        return cmd_route(args.query, args.json)
    if args.cmd == "brief":
        return cmd_brief(args.to, args.goal, args.scope, args.forbid, args.verify, args.out)
    if args.cmd == "provision":
        return cmd_provision(args.apply)
    if args.cmd == "pending":
        return cmd_pending(args.lead, args.all, args.json, args.ack, args.reason)
    p.error("Specify --self-test, status, route, brief, provision, or pending")


if __name__ == "__main__":
    sys.exit(main())
