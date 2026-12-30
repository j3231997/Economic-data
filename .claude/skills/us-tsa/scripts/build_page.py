#!/usr/bin/env python3
"""Build the TSA checkpoint volume page from tsa/data/tsa.json.

Usage (from the repo root):
    python3 .claude/skills/us-tsa/scripts/build_page.py [--data tsa/data/tsa.json] [--out tsa/output/tsa.html]

The output is a complete HTML document; publish it as index.html of the artifact.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
ROOT = SKILL.parent.parent.parent


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="tsa/data/tsa.json")
    ap.add_argument("--out", default="tsa/output/tsa.html")
    a = ap.parse_args()
    d = json.loads((ROOT / a.data).read_text(encoding="utf-8"))
    years: dict[str, dict[str, int]] = {}
    for k, v in d["daily"].items():
        years.setdefault(k[:4], {})[k[5:]] = v
    js = json.dumps({"years": years, "latest": d["latest"], "fetched": d["fetched_at"]}, separators=(",", ":"))
    html = (SKILL / "template.html").read_text(encoding="utf-8").replace("/*__DATA__*/null", js.replace("</", "<\\/"))
    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"Wrote {out}  ({min(years)}-{max(years)}, latest {d['latest']})")


if __name__ == "__main__":
    main()
