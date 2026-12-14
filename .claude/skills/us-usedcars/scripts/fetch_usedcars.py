#!/usr/bin/env python3
"""Fetch CPI used cars and trucks (BLS CUSR0000SETA02, SA, via FRED) and the Manheim Used Vehicle
Value Index (Cox Automotive, SA, Jan 1997 = 100) into one JSON file.

Usage (from the repo root):
    python3 .claude/skills/us-usedcars/scripts/fetch_usedcars.py [--start 2015] [--out usedcars/data/usedcars.json]
            [--manheim-xlsx URL_OR_PATH]

Standard library only. The Manheim workbook link is found on the latest monthly
"Manheim Used Vehicle Value Index: <Month> <Year> Trends" article on coxautoinc.com.
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
UA = {"User-Agent": "Mozilla/5.0 (economic-data fetch script)"}
BLS = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
SERIES = "CUSR0000SETA02"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + SERIES + "&cosd={start}-01-01"
COX = "https://www.coxautoinc.com"
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]


def get(url: str, data: bytes | None = None, headers: dict | None = None) -> bytes:
    req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def fetch_cpi(start: int) -> dict[str, float]:
    """FRED (no key, no daily quota); falls back to the BLS v1 API."""
    try:
        csv = get(FRED.format(start=start)).decode()
        out = {}
        for line in csv.splitlines()[1:]:
            d, v = line.split(",")
            if v not in (".", ""):
                out[d[:7]] = float(v)
        if len(out) > 12:
            return out
    except Exception as e:  # noqa: BLE001
        print(f"WARNING: FRED failed ({e}); trying the BLS API")
    out: dict[str, float] = {}
    end = dt.date.today().year
    y = start
    while y <= end:  # v1 API: at most 10 years per request
        y2 = min(y + 9, end)
        body = json.dumps({"seriesid": [SERIES], "startyear": str(y), "endyear": str(y2)}).encode()
        d = json.loads(get(BLS, body, {"Content-Type": "application/json"}))
        if d.get("status") != "REQUEST_SUCCEEDED":
            raise SystemExit(f"BLS API error: {d.get('status')} {d.get('message')}")
        for o in d["Results"]["series"][0]["data"]:
            if o["period"].startswith("M") and o["period"] != "M13":
                try:
                    out[f"{o['year']}-{o['period'][1:]}"] = float(o["value"])
                except ValueError:
                    pass  # "-" = not published (e.g. 2025-10 during the shutdown)
        y = y2 + 1
    return dict(sorted(out.items()))


def find_manheim_xlsx() -> tuple[str, str]:
    """Return (xlsx url, article url) of the newest full-month Manheim release."""
    t = dt.date.today()
    cands = []
    for back in range(0, 4):
        m = (t.year * 12 + t.month - 1) - back
        cands.append(f"{COX}/insights/manheim-used-vehicle-value-index-{MONTHS[m % 12]}-{m // 12}-trends/")
    try:  # also look at the insights listing in case slugs change
        listing = get(f"{COX}/insights/").decode("utf-8", "replace")
        for s in re.findall(r'/insights/manheim-used-vehicle-value-index-(?!mid-)([a-z]+)-(\d{4})-trends', listing):
            u = f"{COX}/insights/manheim-used-vehicle-value-index-{s[0]}-{s[1]}-trends/"
            if u not in cands:
                cands.append(u)
    except Exception as e:  # noqa: BLE001
        print(f"WARNING: insights listing not read: {e}")
    found = []
    for u in cands:
        try:
            h = get(u).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            continue
        for x in re.findall(r'https?://[^"\' ]*Manheim-Used-Vehicle-Value-Index[^"\' ]*\.xlsx', h):
            found.append((x, u))
    if not found:
        raise SystemExit("No Manheim xlsx link found; pass --manheim-xlsx with the workbook URL "
                         "(see the latest 'Manheim Used Vehicle Value Index: <Month> Trends' article).")
    return found[0]


def read_xlsx_data(blob: bytes) -> tuple[dict[str, float], dict[str, float]]:
    """First worksheet (DATA): col A month (Excel serial), B index SA, E $ amount NSA."""
    z = zipfile.ZipFile(io.BytesIO(blob))
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    idx: dict[str, float] = {}
    nsa: dict[str, float] = {}
    base = dt.date(1899, 12, 30)
    for row in sheet.iterfind(".//m:sheetData/m:row", ns):
        cells = {}
        for c in row.iterfind("m:c", ns):
            col = re.match(r"[A-Z]+", c.get("r")).group()
            v = c.find("m:v", ns)
            if v is not None and c.get("t") not in ("s", "str", "inlineStr"):
                cells[col] = float(v.text)
        if "A" in cells and "B" in cells and cells["A"] > 30000:
            d = base + dt.timedelta(days=int(cells["A"]))
            k = f"{d.year}-{d.month:02d}"
            idx[k] = round(cells["B"], 4)
            if "E" in cells:
                nsa[k] = cells["E"]
    if len(idx) < 100:
        raise SystemExit("Manheim workbook layout changed: DATA sheet not found as sheet1")
    return idx, nsa


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", type=int, default=2015)
    ap.add_argument("--out", default="usedcars/data/usedcars.json")
    ap.add_argument("--manheim-xlsx", help="workbook URL or local path (skips the link search)")
    a = ap.parse_args()

    cpi = fetch_cpi(a.start)
    if a.manheim_xlsx:
        src, art = a.manheim_xlsx, None
        blob = Path(src).read_bytes() if Path(src).exists() else get(src)
    else:
        src, art = find_manheim_xlsx()
        blob = get(src)
    mh, mh_nsa = read_xlsx_data(blob)
    first = f"{a.start - 1}-01"
    mh = {k: v for k, v in mh.items() if k >= first}
    mh_nsa = {k: v for k, v in mh_nsa.items() if k >= first}
    out = {
        "source": {"cpi": f"BLS CPI-U {SERIES} Used cars and trucks, U.S. city average, SA",
                   "manheim": "Cox Automotive Manheim Used Vehicle Value Index, SA, Jan 1997 = 100",
                   "manheim_xlsx": src, "manheim_article": art},
        "fetched_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "latest_cpi": max(cpi), "latest_manheim": max(mh),
        "cpi": cpi, "manheim": mh, "manheim_nsa_usd": mh_nsa,
    }
    p = ROOT / a.out if not Path(a.out).is_absolute() else Path(a.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    pc = lambda s, k, n: (s[k] / s[[*s][[*s].index(k) - n]] - 1) * 100
    for name, s in (("CPI used cars", cpi), ("Manheim", mh)):
        L = max(s)
        print(f"{name:<14} {L}  {s[L]:.3f}  MoM {pc(s, L, 1):+.2f}%  YoY {pc(s, L, 12):+.2f}%")
    print(f"Manheim workbook: {src}\nWrote {p}")


if __name__ == "__main__":
    main()
