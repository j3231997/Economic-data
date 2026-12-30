#!/usr/bin/env python3
"""Fetch daily TSA checkpoint passenger volumes since 2019 from tsa.gov.

Usage (from the repo root):
    python3 .claude/skills/us-tsa/scripts/fetch_tsa.py [--start 2019] [--out tsa/data/tsa.json]

Standard library only. Writes the JSON and a tsa_daily.csv (date,passengers) beside it.
The main page holds the current year; each finished year has its own /YYYY page (404 until TSA
creates it). Days already in the JSON are kept when a page is missing, so a late /YYYY page in
January loses nothing.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
URL = "https://www.tsa.gov/travel/passenger-volumes"
UA = {"User-Agent": "Mozilla/5.0 (economic-data fetch script)"}
ROW = re.compile(r"<td[^>]*>\s*(\d{1,2}/\d{1,2}/\d{4})\s*</td>\s*<td[^>]*>\s*([\d,]+)\s*</td>")


def fetch(url: str) -> dict[str, int]:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        html = r.read().decode("utf-8", "replace")
    rows = {dt.datetime.strptime(d, "%m/%d/%Y").date().isoformat(): int(v.replace(",", ""))
            for d, v in ROW.findall(html)}
    if not rows:
        raise SystemExit(f"{url}: no date/number rows found; the page layout may have changed")
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", type=int, default=2019)
    ap.add_argument("--out", default="tsa/data/tsa.json")
    a = ap.parse_args()
    out = ROOT / a.out
    old = json.loads(out.read_text(encoding="utf-8"))["daily"] if out.exists() else {}

    current = fetch(URL)
    last_year = int(max(current)[:4])
    new: dict[str, int] = {}
    for y in range(a.start, last_year + 1):
        try:
            new.update(fetch(f"{URL}/{y}"))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            if y < last_year:
                print(f"WARNING: no {y} page yet; using the days already saved for {y}")
    new.update(current)
    daily = {k: v for k, v in sorted({**old, **new}.items()) if k >= f"{a.start}-01-01"}

    first, last = dt.date.fromisoformat(min(daily)), dt.date.fromisoformat(max(daily))
    missing = [d for i in range((last - first).days + 1)
               if (d := (first + dt.timedelta(i)).isoformat()) not in daily]
    revised = [k for k in new if k in old and old[k] != new[k]]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "source": URL, "unit": "passengers per day",
        "fetched_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "latest": last.isoformat(), "missing": missing, "daily": daily}, indent=0) + "\n", encoding="utf-8")
    out.with_name("tsa_daily.csv").write_text(
        "date,passengers\n" + "".join(f"{k},{v}\n" for k, v in daily.items()), encoding="utf-8")

    print(f"Wrote {out}: {len(daily)} days, {first} to {last}; "
          f"{len(set(new) - set(old))} new, {len(revised)} revised {revised[:10]}")
    if missing:
        print(f"WARNING: {len(missing)} missing days: {missing[:20]}")
    for k in list(daily)[-7:]:
        print(f"  {k}  {daily[k]:>10,}")


if __name__ == "__main__":
    main()
