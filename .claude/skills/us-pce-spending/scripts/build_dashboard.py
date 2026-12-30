#!/usr/bin/env python3
"""Render the PCE spending data JSON (from fetch_pce_spending.py) into a single self-contained HTML page.

Usage:
    python3 build_dashboard.py [--data pce_spending/data/pce_spending.json] [--out pce_spending/output/pce_spending_dashboard.html]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
PLACEHOLDER = "/*__PCE_SPENDING_DATA__*/null"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="pce_spending/data/pce_spending.json")
    ap.add_argument("--out", default="pce_spending/output/pce_spending_dashboard.html")
    args = ap.parse_args()

    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    # Layout (order, level, parent, names) comes from the current series.json, so it can be edited
    # without re-fetching; levels come from the data file.
    by_id = {r["id"]: r for r in data["rows"]}
    rows = []
    for meta in json.loads((SKILL_DIR / "series.json").read_text(encoding="utf-8"))["rows"]:
        if meta["id"] not in by_id:
            print(f"WARNING: {meta['id']} is in series.json but not in the data file; re-run fetch_pce_spending.py")
            continue
        rows.append({**meta, "levels": by_id[meta["id"]]["levels"]})
    data["rows"] = rows

    html = (SKILL_DIR / "template.html").read_text(encoding="utf-8")
    if PLACEHOLDER not in html:
        raise SystemExit("template.html is missing the data placeholder")
    html = html.replace(PLACEHOLDER, json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
