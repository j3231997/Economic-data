#!/usr/bin/env python3
"""Build the I-92 air travel page from i92/data/i92.json.

Usage (from the repo root):
    python3 .claude/skills/us-i92/scripts/build_page.py [--data i92/data/i92.json] [--out i92/output/i92.html]

The output is a complete HTML document; publish it as index.html of the artifact.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
ROOT = SKILL.parent.parent.parent
KEYS = ["EU", "MX", "CB", "CA", "SA", "AS", "CN", "ME", "OC", "AF", "XX"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="i92/data/i92.json")
    ap.add_argument("--out", default="i92/output/i92.html")
    a = ap.parse_args()
    d = json.loads((ROOT / a.data).read_text(encoding="utf-8"))
    series = lambda f: {k: [c.get(k, 0) for c in d[f].values()] for k in KEYS}
    js = json.dumps({"months": list(d["us_dep"]), "out": series("us_dep"), "in": series("foreign_arr"),
                     "updated": d["source_updated"], "fetched": d["fetched_at"]}, separators=(",", ":"))
    html = (SKILL / "template.html").read_text(encoding="utf-8").replace("/*__DATA__*/null", js.replace("</", "<\\/"))
    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"Wrote {out}  (latest {d['latest']})")


if __name__ == "__main__":
    main()
