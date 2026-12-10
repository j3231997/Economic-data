#!/usr/bin/env python3
"""Fetch US weekly initial jobless claims (seasonally adjusted) and the 4-week moving average
from FRED (ICSA, IC4WSA; source: U.S. Department of Labor, ETA) into claims/data/claims.json.

Usage (from the repo root):
    python3 .claude/skills/us-claims/scripts/fetch_claims.py [--start 2023-01-01] [--out claims/data/claims.json]

The whole range is re-fetched every time, so seasonal-factor revisions (each spring) are picked up.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=ICSA,IC4WSA&cosd={start}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", default="2023-01-01")
    ap.add_argument("--out", default="claims/data/claims.json")
    args = ap.parse_args()

    req = urllib.request.Request(URL.format(start=args.start), headers={"User-Agent": "economic-data-fetcher"})
    with urllib.request.urlopen(req, timeout=60) as r:
        text = r.read().decode("utf-8")
    weeks, ic, avg4 = [], [], []
    for row in csv.DictReader(io.StringIO(text)):
        d = row.get("observation_date") or row.get("DATE")
        if not d or d < args.start or not row.get("ICSA"):
            continue
        weeks.append(d)
        ic.append(int(float(row["ICSA"])))
        avg4.append(int(float(row["IC4WSA"])) if row.get("IC4WSA") else None)
    if not weeks:
        raise SystemExit("no data returned from FRED")

    out = {
        "source": "U.S. Department of Labor, Employment and Training Administration, via FRED (ICSA, IC4WSA); seasonally adjusted, persons",
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "start": args.start,
        "latest": weeks[-1],
        "note": "week = week ending Saturday; the latest week is the advance figure and is revised the following week",
        "weeks": weeks,
        "initial": ic,
        "avg4": avg4,
    }
    path = ROOT / args.out
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Wrote {path}: {len(weeks)} weeks, {weeks[0]} .. {weeks[-1]}")
    for w, a, b in list(zip(weeks, ic, avg4))[-4:]:
        print(f"  {w}  initial {a:>9,}  4-wk avg {b:>9,}")


if __name__ == "__main__":
    main()
