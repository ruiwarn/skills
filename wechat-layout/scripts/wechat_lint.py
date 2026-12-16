#!/usr/bin/env python3
"""Deterministic WeChat Official Account HTML, 900x383 cover, and summary package linter."""

import argparse
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def read_image_dimensions(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    # PNG IHDR
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h)
    # JPEG SOF0/SOF2
    if data[:2] == b"\xff\xd8":
        idx = 2
        while idx + 9 < len(data):
            if data[idx] != 0xFF:
                idx += 1
                continue
            marker = data[idx + 1]
            if marker == 0xFF:
                idx += 1
                continue
            if marker in (0xD8, 0xD9):
                idx += 2
                continue
            seg_len = struct.unpack(">H", data[idx + 2 : idx + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3):
                h, w = struct.unpack(">HH", data[idx + 5 : idx + 9])
                return int(w), int(h)
            idx += 2 + seg_len
    # Fallback to macOS sips
    proc = subprocess.run(
        ["/usr/bin/sips", "-g", "pixelWidth", "-g", "pixelHeight", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    wm = re.search(r"pixelWidth:\s*(\d+)", proc.stdout)
    hm = re.search(r"pixelHeight:\s*(\d+)", proc.stdout)
    if wm and hm:
        return int(wm.group(1)), int(hm.group(1))
    raise ValueError(f"Cannot parse dimensions of {path}")


def lint_html(html_text: str, service_account: bool = False) -> list[str]:
    issues = []
    if not re.search(r"<!DOCTYPE\s+html>", html_text, re.IGNORECASE):
        issues.append("Missing <!DOCTYPE html>")

    head_m = re.search(r"<head[^>]*>(.*?)</head>", html_text, re.IGNORECASE | re.DOTALL)
    body_m = re.search(r"<body[^>]*>(.*?)</body>", html_text, re.IGNORECASE | re.DOTALL)
    if not head_m:
        issues.append("Missing <head>...</head>")
    else:
        head = head_m.group(1)
        if not re.search(r"charset=[\"']?utf-8", head, re.IGNORECASE):
            issues.append("Missing UTF-8 meta charset in <head>")
        if "viewport" not in head.lower():
            issues.append("Missing mobile viewport meta in <head>")

    if not body_m:
        issues.append("Missing <body>...</body>")
        return issues

    body = body_m.group(1).strip()
    if re.search(r"<!DOCTYPE|<meta\b", body, re.IGNORECASE):
        issues.append("<body> contains <!DOCTYPE> or <meta> tags")
    if re.search(r"<style\b|<script\b|<iframe\b", body, re.IGNORECASE):
        issues.append("<body> contains forbidden <style>, <script>, or <iframe>")
    if re.search(r"\bclass\s*=", body, re.IGNORECASE):
        issues.append("<body> uses class= attribute (WeChat requires pure inline style=)")
    if "var(--" in body:
        issues.append("<body> uses CSS custom property var(--...)")
    if re.search(r"position\s*:\s*(absolute|fixed)", body, re.IGNORECASE):
        issues.append("<body> uses forbidden position:absolute or position:fixed")
    if re.search(r"text-align\s*:\s*justify", body, re.IGNORECASE):
        issues.append("<body> uses forbidden text-align:justify")
    if re.search(r">\s*\n\s*<", body):
        issues.append("<body> is not compressed (newlines between tags create blank paragraphs in WeChat)")
    if re.search(r"<img\b[^>]*\bsrc\s*=\s*[\"']https?://", body, re.IGNORECASE):
        issues.append("<body> contains remote <img src='http...'> URL")

    if not service_account:
        for href in re.findall(r"<a\b[^>]*\bhref\s*=\s*[\"']([^\"']+)[\"']", body, re.IGNORECASE):
            if not href.startswith("https://mp.weixin.qq.com/"):
                issues.append(f"Personal subscription <body> contains external <a href='{href}'>")

    return issues


def lint_package(
    html_path: Path | None,
    cover_path: Path | None,
    summary: str | None,
    service_account: bool = False,
) -> dict:
    issues = []
    details = {}

    if html_path is not None:
        if not html_path.is_file():
            issues.append(f"HTML file not found: {html_path}")
        else:
            issues.extend(lint_html(html_path.read_text(encoding="utf-8"), service_account=service_account))

    if cover_path is not None:
        if not cover_path.is_file():
            issues.append(f"Cover file not found: {cover_path}")
        else:
            w, h = read_image_dimensions(cover_path)
            details["cover_dimensions"] = f"{w}x{h}"
            if (w, h) != (900, 383):
                issues.append(f"Cover dimensions {w}x{h} != required 900x383")

    if summary is not None:
        slen = len(summary.strip())
        details["summary_length"] = slen
        if slen == 0 or slen > 54:
            issues.append(f"Summary length {slen} outside valid range 1..54")

    return {"ok": len(issues) == 0, "issue_count": len(issues), "issues": issues, "details": details}


def make_png_header(width: int, height: int) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr + b"\x00\x00\x00\x00"


def run_self_test() -> int:
    good_html = (
        '<!DOCTYPE html><html><head><meta charset="UTF-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"></head>'
        '<body><section style="margin:0;padding:0 0 12px;text-align:left;">正文</section>'
        '<section style="margin:0;padding:0 0 12px;text-align:left;">第二段</section></body></html>'
    )
    assert lint_html(good_html) == []

    bad_html = (
        '<!DOCTYPE html><html><head><meta charset="UTF-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"></head>'
        '<body><section class="x" style="text-align:justify;">\n<a href="https://x.com/foo">x</a></section></body></html>'
    )
    errs = lint_html(bad_html)
    assert len(errs) >= 3, errs

    with tempfile.TemporaryDirectory() as td:
        cp_ok = Path(td) / "ok.png"
        cp_ok.write_bytes(make_png_header(900, 383))
        cp_bad = Path(td) / "bad.png"
        cp_bad.write_bytes(make_png_header(800, 400))
        hp = Path(td) / "body.html"
        hp.write_text(good_html, encoding="utf-8")

        r_ok = lint_package(hp, cp_ok, "这是一段不超过五十四字的合格公众号摘要。")
        assert r_ok["ok"], r_ok
        r_bad = lint_package(hp, cp_bad, "超" * 60)
        assert not r_bad["ok"] and r_bad["issue_count"] == 2, r_bad

    print("SELF-TEST PASS: WeChat HTML compression, link hygiene, 900x383 cover, and 54-char summary verified.")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--html", type=Path, default=None)
    p.add_argument("--cover", type=Path, default=None)
    p.add_argument("--summary", type=str, default=None)
    p.add_argument("--service-account", action="store_true")
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()

    if args.self_test:
        return run_self_test()
    if args.html is None and args.cover is None and args.summary is None:
        p.error("Provide at least one of --html, --cover, --summary, or --self-test")

    report = lint_package(args.html, args.cover, args.summary, service_account=args.service_account)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
