#!/usr/bin/env python3
"""Fetch PCE price indexes and nominal expenditures by type of product from BEA.

Source: BEA NIPA monthly flat file https://apps.bea.gov/national/Release/TXT/NipaDataM.txt (~37 MB,
every published monthly NIPA series, no API key). For each row of ../series.json it keeps
  * code  price index (Table 2.4.4U, 2017 = 100, 3 decimals) -> MoM % (2 decimals), 3m annualized, YoY
  * nom   nominal expenditure (Table 2.4.5U, $ millions SAAR)  -> weights (share of total PCE)
The file's Last-Modified header is recorded as the BEA release date.

Usage:
    python3 fetch_pce.py [--start 2025-01] [--out pce/data/pce.json]

Only the Python standard library is used.
"""
from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import io
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
BEA_URL = "https://apps.bea.gov/national/Release/TXT/NipaDataM.txt"


def get(url: str, retries: int = 3) -> tuple[bytes, dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (economic-data fetcher)"})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.read(), dict(r.headers)
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == retries - 1:
                raise
            print(f"  network error ({e}); retry in {2 ** (attempt + 1)}s", file=sys.stderr)
            time.sleep(2 ** (attempt + 1))
    raise RuntimeError("unreachable")


def ym_back(ym: str, n: int) -> str:
    y, m = map(int, ym.split("-"))
    m -= n
    while m <= 0:
        m += 12
        y -= 1
    return f"{y}-{m:02d}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", default="2025-01", help="first month to show (YYYY-MM)")
    ap.add_argument("--out", default="pce/data/pce.json")
    args = ap.parse_args()
    base = ym_back(args.start, 13)  # YoY and 3m changes exist from `start`

    rows = [r for r in json.loads((SKILL_DIR / "series.json").read_text(encoding="utf-8"))["rows"] if "derived" not in r]
    official = {"DPCERG": "DPCERGM", "DPCCRG": "DPCCRGM"}  # BEA Table 2.8.7: published 1-decimal MoM %
    want = {r["code"] for r in rows} | {r["nom"] for r in rows} | set(official.values())
    print(f"Downloading {BEA_URL} ...", file=sys.stderr)
    raw, headers = get(BEA_URL)
    lm = headers.get("Last-Modified") or headers.get("last-modified")
    released = email.utils.parsedate_to_datetime(lm).strftime("%Y-%m-%d") if lm else None
    series: dict[str, dict[str, float]] = {c: {} for c in want}
    for line in io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8"):
        code, _, rest = line.partition(",")
        if code not in want:
            continue
        period, _, val = rest.strip().partition(",")
        if len(period) != 7 or period[4] != "M":
            continue
        ym = f"{period[:4]}-{period[5:]}"
        if ym < base:
            continue
        try:
            series[code][ym] = float(val.strip('"').replace(",", ""))
        except ValueError:
            pass
    missing = []
    for r in rows:
        r["idx"] = dict(sorted(series[r["code"]].items()))
        r["nomv"] = dict(sorted(series[r["nom"]].items()))
        if not r["idx"] or not r["nomv"]:
            missing.append(r["code"])
    if missing:
        print(f"WARNING: no data for {', '.join(missing)} (BEA may have renamed the series; see SKILL.md)", file=sys.stderr)
    latest = max(rows[0]["idx"])
    out = {
        "source": "U.S. Bureau of Economic Analysis, NIPA Tables 2.4.4U (price indexes, 2017=100) and 2.4.5U (nominal PCE), seasonally adjusted",
        "fetched_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "bea_file_date": released,
        "start": args.start,
        "latest": latest,
        "rows": rows,
        "missing": missing,
        "official_mom": {c: dict(sorted(series[o].items())) for c, o in official.items()},
    }
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Wrote {path} (latest month {latest}, BEA file {released})", file=sys.stderr)
    prev = ym_back(latest, 1)
    byc = {r["code"]: r for r in rows}
    for c, o in official.items():
        i, pub = byc[c]["idx"], series[o].get(latest)
        print(f"CHECK {c}: computed {(i[latest] / i[prev] - 1) * 100:.2f}% vs BEA Table 2.8.7 {pub}%", file=sys.stderr)
    for r in rows:
        i = r["idx"]
        if latest in i and prev in i and not r.get("hidden"):
            print(f"  {'  ' * r['level']}{r['en'][:52]:<52} {(i[latest] / i[prev] - 1) * 100:+.2f}%", file=sys.stderr)


if __name__ == "__main__":
    main()
