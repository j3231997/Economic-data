#!/usr/bin/env python3
"""Fetch monthly PCE spending by type of product, nominal and real, from BEA.

Source: BEA NIPA monthly flat file https://apps.bea.gov/national/Release/TXT/NipaDataM.txt (~37 MB,
every published monthly NIPA series, no API key). For each row of ../series.json it keeps
  * nom       current dollars (Table 2.4.5U), $ millions, seasonally adjusted annual rate
  * real      chained (2017) dollars (Table 2.4.6U), $ millions, seasonally adjusted annual rate
  * real_mom  BEA's published 1-decimal real MoM % (Table 2.8.1), only to check our own figures
The file's Last-Modified header is recorded as the BEA release date. If --out already holds an older
release, its levels are kept under "prior" so the page can show revisions.

Usage:
    python3 fetch_pce_spending.py [--start 2025-01] [--out pce_spending/data/pce_spending.json]

Only the Python standard library is used.
"""
from __future__ import annotations

import argparse
import datetime as dt
import email.utils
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
    ap.add_argument("--out", default="pce_spending/data/pce_spending.json")
    args = ap.parse_args()
    base = ym_back(args.start, 13)  # YoY exists from `start`

    rows = json.loads((SKILL_DIR / "series.json").read_text(encoding="utf-8"))["rows"]
    want = {r[k] for r in rows for k in ("nom", "real", "real_mom") if r.get(k)}
    print(f"Downloading {BEA_URL} ...", file=sys.stderr)
    raw, headers = get(BEA_URL)
    lm = headers.get("Last-Modified") or headers.get("last-modified")
    released = email.utils.parsedate_to_datetime(lm).strftime("%Y-%m-%d") if lm else None
    series: dict[str, dict[str, float]] = {c: {} for c in want}
    for line in raw.decode("utf-8").splitlines():
        code, _, rest = line.partition(",")
        if code not in want:
            continue
        period, _, val = rest.strip().partition(",")
        if len(period) != 7 or period[4] != "M":
            continue
        ym = f"{period[:4]}-{period[5:]}"
        if ym >= base:
            try:
                series[code][ym] = float(val.strip('"').replace(",", ""))
            except ValueError:
                pass
    missing = []
    for r in rows:
        r["levels"] = {k: dict(sorted(series[r[k]].items())) for k in ("nom", "real")}
        if r.get("real_mom"):
            r["official"] = {m: v for m, v in sorted(series[r["real_mom"]].items()) if m >= args.start}
        missing += [r[k] for k in ("nom", "real") if not r["levels"][k]]
    if missing:
        print(f"WARNING: no data for {', '.join(missing)} (BEA may have renamed the series; see SKILL.md)", file=sys.stderr)
    total = rows[0]["levels"]
    latest = max(total["nom"])

    path = Path(args.out)
    prior = None
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if old.get("released") != released:
            prior = {"released": old.get("released"), "latest": old["latest"],
                     "levels": {r["id"]: r["levels"] for r in old["rows"]}}
        else:
            prior = old.get("prior")  # same release fetched again: keep the earlier vintage
    out = {
        "source": "U.S. Bureau of Economic Analysis, NIPA Tables 2.4.5U (current dollars) and 2.4.6U (chained 2017 dollars), seasonally adjusted at annual rates",
        "fetched_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "released": released,
        "start": args.start,
        "latest": latest,
        "missing": missing,
        "rows": rows,
    }
    if prior:
        out["prior"] = prior
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")).replace('{"id"', '\n{"id"'), encoding="utf-8")
    print(f"Wrote {path} (latest month {latest}, BEA file {released})", file=sys.stderr)

    # Check 1: real MoM rounds to BEA's published 1-decimal figure (Table 2.8.1).
    n = bad = 0
    for r in rows:
        L = r["levels"]["real"]
        for m, pub in r.get("official", {}).items():
            p = ym_back(m, 1)
            if m in L and p in L:
                n += 1
                v = (L[m] / L[p] - 1) * 100
                if abs(v - pub) > 0.0501:
                    bad += 1
                    print(f"  MISMATCH {r['id']} {m}: computed {v:.3f} vs BEA {pub}", file=sys.stderr)
    print(f"CHECK real MoM vs BEA Table 2.8.1: {n - bad}/{n} match", file=sys.stderr)
    # Check 2: nominal children add up to their parent ($ millions, rounding only).
    for r in rows:
        kids = [c for c in rows if c["parent"] == r["id"] and not c.get("special")]
        if kids:
            gap = r["levels"]["nom"][latest] - sum(c.get("sign", 1) * c["levels"]["nom"][latest] for c in kids)
            if abs(gap) > 5:
                print(f"  CHECK nominal {r['id']}: children fall short of the parent by {gap:,.0f}", file=sys.stderr)
    prev = ym_back(latest, 1)
    print(f"{latest} MoM %   nominal    real", file=sys.stderr)
    for r in rows:
        g = [(r["levels"][k][latest] / r["levels"][k][prev] - 1) * 100 for k in ("nom", "real")]
        print(f"  {'  ' * r['level']}{r['en'][:48]:<52} {g[0]:+.2f}  {g[1]:+.2f}", file=sys.stderr)


if __name__ == "__main__":
    main()
