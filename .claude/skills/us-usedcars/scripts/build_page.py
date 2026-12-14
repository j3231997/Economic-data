#!/usr/bin/env python3
"""Build the CPI used cars vs Manheim page from usedcars/data/usedcars.json.

Usage (from the repo root):
    python3 .claude/skills/us-usedcars/scripts/build_page.py [--data usedcars/data/usedcars.json] [--out usedcars/output/usedcars.html]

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
    ap.add_argument("--data", default="usedcars/data/usedcars.json")
    ap.add_argument("--out", default="usedcars/output/usedcars.html")
    a = ap.parse_args()
    d = json.loads((ROOT / a.data).read_text(encoding="utf-8"))
    payload = {"cpi": d["cpi"], "mh": d["manheim"], "fetched": d["fetched_at"],
               "article": d["source"].get("manheim_article")}
    js = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    html = (SKILL / "template.html").read_text(encoding="utf-8").replace("/*__DATA__*/null", js)
    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"Wrote {out}  (CPI {d['latest_cpi']}, Manheim {d['latest_manheim']})")


if __name__ == "__main__":
    main()
