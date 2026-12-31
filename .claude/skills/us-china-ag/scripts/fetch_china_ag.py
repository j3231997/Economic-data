#!/usr/bin/env python3
"""Fetch the USDA data behind the China farm-purchase tracker.

Sources (USDA FAS Open Data API, https://api.fas.usda.gov):
  ESR   weekly export sales by commodity / country / marketing year (tonnes; cotton in running bales)
  GATS  monthly Census exports to China by HS10 (US$), limited to USDA's "agricultural products" (WTO definition)
  FGIS  grain inspected for export (https://fgisonline.ams.usda.gov/ExportGrainReport/), soybeans to China per week,
        used for calendar-year shipments; usually a week ahead of ESR

Writes china_ag/data/china_ag.json plus two CSVs.

Usage (from the repo root):
    python3 .claude/skills/us-china-ag/scripts/fetch_china_ag.py [--full]

The API key comes from FAS_API_KEY; without it the public DEMO_KEY is used (low rate limit).
Months already stored are reused except the latest 6 (Census revises); --full refetches everything.
"""
from __future__ import annotations

import argparse
import csv
import io
import datetime as dt
import json
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "china_ag/data/china_ag.json"
BASE = "https://api.fas.usda.gov/api"
KEY = os.environ.get("FAS_API_KEY", "DEMO_KEY")
CHINA, UNKNOWN = 5700, 9990
FIRST_YEAR = 2024
# code -> (name, first month of the marketing year)
ESR = {801: ("黃豆", 9), 701: ("高粱", 9), 401: ("玉米", 9), 107: ("小麥", 6),
       1404: ("陸地棉", 8), 1701: ("牛肉", 1), 1702: ("豬肉", 1)}
# First matching prefix wins; everything else is "其他".
GROUPS = [("黃豆", ("1201",)), ("高粱", ("1007",)), ("玉米", ("1005",)), ("小麥", ("1001",)),
          ("棉花", ("52",)), ("牛肉", ("0201", "0202", "020610", "020621", "020622", "020629")),
          ("豬肉", ("0203", "020630", "020641", "020649")), ("禽肉", ("0207",)),
          ("乳製品", ("0401", "0402", "0403", "0404", "0405", "0406", "3501", "3502", "170211", "170219")),
          ("堅果與水果", ("08",)), ("飼料與牧草", ("1213", "1214", "23")), ("生皮", ("41",))]

# USDA "agricultural products" = WTO definition: HS 1-24 without fish, plus the codes below. Checked against
# /gats/commodities on every code traded in 2025-12 and 2026-10. That endpoint's isAgCommodity flag is INVERTED
# (soybeans false, ornamental fish true), so it is not used here.
NOT_AG = ("03", "0508", "051191", "121221", "121229", "1504", "1603", "1604", "1605", "230120", "240412")
ALSO_AG = ("290543", "290544", "290545", "3301", "330210", "3501", "3502", "3503", "3504", "3505", "380910", "3823",
           "382460", "4101", "4102", "4103", "4301", "5001", "5002", "5003", "5101", "5102", "5103",
           "5201", "5202", "5203", "5301", "5302")


def is_ag(h: str) -> bool:
    return h.startswith(ALSO_AG) or (h < "25" and not h.startswith(NOT_AG))


def get(path: str):
    err = None
    for i in range(5):
        try:
            req = urllib.request.Request(BASE + path, headers={"X-Api-Key": KEY, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            err = e
            if e.code == 429:
                raise SystemExit("USDA API rate limit reached (429). Wait an hour, or set FAS_API_KEY "
                                 "(free key: https://api.data.gov/signup/). Nothing was written.")
            if e.code < 500:
                raise SystemExit(f"{path}: HTTP {e.code}. Nothing was written.")
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
            err = e
        time.sleep(2 ** i)
    raise SystemExit(f"{path}: {err}. Nothing was written.")


def inspections(year: int) -> dict[str, int]:
    """Soybean tonnes inspected for China per week ending Thursday; files are split by calendar year."""
    url = f"https://fgisonline.ams.usda.gov/ExportGrainReport/CY{year}.csv"
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=180) as r:
                text = r.read().decode("latin-1")
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {}
            err = e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            err = e
        time.sleep(2 ** i)
    else:
        raise SystemExit(f"{url}: {err}. Nothing was written.")
    out: dict[str, float] = {}
    for r in csv.DictReader(io.StringIO(text)):
        if r["Grain"].strip() == "SOYBEANS" and r["Destination"].strip() == "CHINA":
            t = r["Thursday"].strip()
            k = f"{t[:4]}-{t[4:6]}-{t[6:]}"
            out[k] = out.get(k, 0) + float(r["Metric Ton"] or 0)
    return {k: round(v) for k, v in sorted(out.items())}


def my_of(day: dt.date, start: int) -> int:
    """USDA names a marketing year by its ending year; calendar-year ones by the year itself."""
    return day.year if start == 1 else day.year + (day.month >= start)


def esr(code: int, country: int, my: int) -> list[list]:
    rows = [[r["weekEndingDate"][:10], r["currentMYNetSales"], r["nextMYNetSales"], r["weeklyExports"],
             r["accumulatedExports"], r["outstandingSales"], r["nextMYOutstandingSales"]]
            for r in get(f"/esr/exports/commodityCode/{code}/countryCode/{country}/marketYear/{my}")]
    return sorted(rows)


def split_all(raw: list[dict]) -> tuple[list[list], list[list]]:
    """All-destination soybean rows -> (unknown rows in esr() layout, weekly [week, switched to China, switched to all named]).

    grossNewSales leaves out sales moved in from another destination, so net minus gross is what was switched in
    (less that week's cancellations). Checked against the switch tonnages in USDA's weekly highlights.
    """
    unknown, sw = [], {}
    for r in raw:
        w = r["weekEndingDate"][:10]
        if r["countryCode"] == UNKNOWN:
            unknown.append([w, r["currentMYNetSales"], r["nextMYNetSales"], r["weeklyExports"], r["accumulatedExports"],
                            r["outstandingSales"], r["nextMYOutstandingSales"]])
            continue
        x = max(0, r["currentMYNetSales"] - r["grossNewSales"])
        v = sw.setdefault(w, [w, 0, 0])
        v[2] += x
        if r["countryCode"] == CHINA:
            v[1] += x
    return sorted(unknown), [sw[w] for w in sorted(sw)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    today = dt.datetime.now(dt.timezone.utc).date()
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}

    pool = ThreadPoolExecutor(4)
    # Weekly export sales. Rows: [week, net sales this MY, net sales next MY, exports, accumulated, outstanding, next-MY outstanding]
    sales: dict[str, dict] = {}
    for code, (name, start) in ESR.items():
        cur = my_of(today, start)
        first = 2017 if code == 801 else 2026  # soybeans go back further to measure how much of what is bought gets shipped
        had = old.get("sales", {}).get(str(code), {}).get("china", {})
        keep = {str(y): had[str(y)] for y in range(first, cur - 1) if had.get(str(y)) and not a.full}  # finished years
        sales[str(code)] = {"name": name, "start": start, "china": {
            str(y): keep.get(str(y)) or pool.submit(esr, code, CHINA, y) for y in range(first, cur + 1)}}
    cur = my_of(today, 9)
    had = old.get("sales", {}).get("801", {})
    unknown, switch = dict(had.get("unknown", {})), dict(had.get("switch", {}))
    for y in range(2018, cur + 1):
        if a.full or y >= cur or str(y) not in switch or (y == cur - 1 and today.month in (9, 10)):
            u, switch[str(y)] = split_all(get(f"/esr/exports/commodityCode/801/allCountries/marketYear/{y}"))
            if y >= 2026:
                unknown[str(y)] = u
    sales["801"]["unknown"], sales["801"]["switch"] = dict(sorted(unknown.items())), dict(sorted(switch.items()))
    for x in sales.values():
        x["china"] = {k: f if isinstance(f, list) else f.result() for k, f in x["china"].items()}

    # Monthly Census exports
    months: dict[str, dict] = dict(old.get("months", {}))
    refetch = set(sorted(months)[-6:])
    want = [f"{y}-{m:02d}" for y in range(FIRST_YEAR, today.year + 1) for m in range(1, 13) if (y, m) < (today.year, today.month)]
    jobs = {k: pool.submit(get, f"/gats/censusExports/partnerCode/CH/year/{k[:4]}/month/{int(k[5:])}")
            for k in want if a.full or k not in months or k in refetch}
    y, m = FIRST_YEAR, 1
    while (y, m) < (today.year, today.month):
        k = f"{y}-{m:02d}"
        if k in jobs:
            rows = jobs[k].result()
            if not rows:
                if k in months:
                    print(f"WARNING: {k} came back empty; kept the stored month")
                elif months and k > max(months):
                    break  # not released yet
                else:
                    raise SystemExit(f"{k}: no rows. Nothing was written.")
            else:
                v: dict[str, float] = {}
                soyt = 0.0
                for r in rows:
                    h = r["hS10Code"].strip()
                    if not is_ag(h):
                        continue
                    g = next((n for n, p in GROUPS if h.startswith(p)), "其他")
                    v[g] = v.get(g, 0) + r["value"]
                    if g == "黃豆":
                        soyt += r["quantity1"]
                months[k] = {"v": {g: round(x) for g, x in v.items()}, "soy_t": round(soyt)}
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)

    insp = dict(old.get("inspections", {}))
    for y in range(2025, today.year + 1):
        if a.full or str(y) not in insp or y >= today.year - 1:
            got = inspections(y)
            if got:
                insp[str(y)] = got
            elif y < today.year or str(y) in insp:
                print(f"WARNING: no FGIS soybean rows to China for {y}; kept what was stored")

    d = {"fetched_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
         "latest_week": sales["801"]["china"][str(cur)][-1][0] if sales["801"]["china"][str(cur)] else sales["801"]["china"][str(cur - 1)][-1][0],
         "latest_month": max(months), "groups": [g for g, _ in GROUPS] + ["其他"],
         "sales": sales, "inspections": insp, "months": dict(sorted(months.items()))}
    if old.get("latest_week", "") > d["latest_week"]:
        raise SystemExit(f"API returned week {d['latest_week']}, older than stored {old['latest_week']}. Nothing was written.")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace('],[', '],\n[').replace('},"', '},\n"'), encoding="utf-8")
    with open(OUT.parent / "esr_weekly.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["commodity", "destination", "marketing_year", "week_ending", "net_sales_current_my", "net_sales_next_my",
                    "weekly_exports", "accumulated_exports", "outstanding_sales", "next_my_outstanding"])
        for s in sales.values():
            for dest in ("china", "unknown"):
                for my, rows in s.get(dest, {}).items():
                    w.writerows([s["name"], dest, my, *r] for r in rows)
    with open(OUT.parent / "census_monthly.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["month", *d["groups"], "ag_total_usd", "soybean_tonnes"])
        for k, x in d["months"].items():
            w.writerow([k, *[x["v"].get(g, 0) for g in d["groups"]], sum(x["v"].values()), x["soy_t"]])

    # Console summary for checking
    print(f"week {old.get('latest_week')} -> {d['latest_week']}; month {old.get('latest_month')} -> {d['latest_month']}")
    for my, rows in list(sales["801"]["china"].items())[-3:]:
        if rows:
            print(f"soybeans MY{int(my)-1}/{my[2:]}: {rows[-1][0]} shipped {rows[-1][4]:,} + outstanding {rows[-1][5]:,} = {rows[-1][4]+rows[-1][5]:,}")
    for y, w in insp.items():
        print(f"FGIS inspections CY{y}: {sum(w.values()):,} t through {max(w)}")
    for yy in range(FIRST_YEAR, today.year + 1):
        ms = [x for k, x in d["months"].items() if k.startswith(str(yy))]
        if ms:
            t, s = sum(sum(x["v"].values()) for x in ms), sum(x["v"].get("黃豆", 0) for x in ms)
            print(f"{yy} ({len(ms)} months): ag ${t/1e9:.2f}B, soybeans ${s/1e9:.2f}B ({sum(x['soy_t'] for x in ms)/1e6:.2f} Mt), other ${(t-s)/1e9:.2f}B")


if __name__ == "__main__":
    main()
