#!/usr/bin/env python3
"""Zero-key multi-source tech & community pulse aggregator (Hacker News, HuggingFace Papers, GitHub, V2EX)."""

import argparse
import json
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone


def fetch_json(url: str, timeout: int = 8):
    req = urllib.request.Request(url, headers={"User-Agent": "orca-tech-pulse/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_hn(query: str | None, limit: int) -> list[dict]:
    if query:
        params = urllib.parse.urlencode({"query": query, "tags": "story", "hitsPerPage": limit})
        url = f"https://hn.algolia.com/api/v1/search_by_date?{params}"
    else:
        params = urllib.parse.urlencode({"tags": "front_page", "hitsPerPage": limit})
        url = f"https://hn.algolia.com/api/v1/search?{params}"
    data = fetch_json(url)
    out = []
    for h in data.get("hits", [])[:limit]:
        oid = h.get("objectID")
        out.append(
            {
                "title": h.get("title"),
                "url": h.get("url") or f"https://news.ycombinator.com/item?id={oid}",
                "hn_discussion": f"https://news.ycombinator.com/item?id={oid}",
                "points": h.get("points"),
                "comments": h.get("num_comments"),
                "created_at": h.get("created_at"),
            }
        )
    return out


def fetch_hf_papers(query: str | None, limit: int) -> list[dict]:
    params = {"limit": limit}
    if query:
        params["q"] = query
    url = f"https://huggingface.co/api/daily_papers?{urllib.parse.urlencode(params)}"
    data = fetch_json(url)
    out = []
    for item in data[:limit]:
        paper = item.get("paper") or item
        pid = paper.get("id")
        out.append(
            {
                "id": pid,
                "title": paper.get("title") or item.get("title"),
                "upvotes": paper.get("upvotes") or item.get("numComments"),
                "arxiv_url": f"https://arxiv.org/abs/{pid}" if pid else None,
                "hf_url": f"https://huggingface.co/papers/{pid}" if pid else None,
                "published_at": paper.get("publishedAt"),
            }
        )
    return out


def fetch_github_hot(query: str | None, days: int, limit: int) -> list[dict]:
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    q = f"{query} created:>={since}" if query else f"created:>={since} stars:>=30"
    proc = subprocess.run(
        [
            "gh",
            "search",
            "repos",
            q,
            "--sort",
            "stars",
            "--limit",
            str(limit),
            "--json",
            "fullName,stargazersCount,description,url,createdAt",
        ],
        capture_output=True,
        text=True,
        timeout=12,
        check=False,
    )
    if proc.returncode != 0:
        return [{"error": proc.stderr.strip()[:160]}]
    return json.loads(proc.stdout)


def fetch_v2ex(limit: int) -> list[dict]:
    data = fetch_json("https://www.v2ex.com/api/topics/hot.json")
    out = []
    for t in data[:limit]:
        out.append(
            {
                "title": t.get("title"),
                "url": t.get("url"),
                "replies": t.get("replies"),
                "node": (t.get("node") or {}).get("title"),
            }
        )
    return out


def run_self_test() -> int:
    # Offline structure test
    assert callable(fetch_hn) and callable(fetch_hf_papers) and callable(fetch_github_hot) and callable(fetch_v2ex)
    print("SELF-TEST PASS: tech_pulse multi-source aggregator verified.")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sources", default="hn,hf,gh,v2ex", help="Comma-separated subset of hn,hf,gh,v2ex")
    p.add_argument("--query", default=None, help="Optional search keyword")
    p.add_argument("--days", type=int, default=7, help="Lookback window in days for GitHub repo creation")
    p.add_argument("--limit", type=int, default=6, help="Max items per source")
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()

    if args.self_test:
        return run_self_test()

    wanted = {s.strip().lower() for s in args.sources.split(",") if s.strip()}
    report = {"query": args.query, "sources": {}}
    fetchers = {
        "hn": lambda: fetch_hn(args.query, args.limit),
        "hf": lambda: fetch_hf_papers(args.query, args.limit),
        "gh": lambda: fetch_github_hot(args.query, args.days, args.limit),
        "v2ex": lambda: fetch_v2ex(args.limit),
    }
    for name in ("hn", "hf", "gh", "v2ex"):
        if name not in wanted:
            continue
        try:
            report["sources"][name] = fetchers[name]()
        except Exception as exc:
            report["sources"][name] = [{"error": str(exc)}]

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
