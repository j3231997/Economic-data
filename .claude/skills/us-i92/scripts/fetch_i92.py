#!/usr/bin/env python3
"""Fetch monthly US international air passengers (APIS/I-92) by foreign-port region from NTTO's
public "I-92/APIS International Air Passenger Monitor" (Power BI), 2019 onward.

Usage (from the repo root):
    python3 .claude/skills/us-i92/scripts/fetch_i92.py [--out i92/data/i92.json]

Standard library only. Two flows are kept: us_dep (U.S. citizens departing) and foreign_arr
(non-U.S. citizens arriving). Same default filter as the monitor: scheduled and charter flights of
U.S. and foreign flag carriers, unidentified general aviation left out.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PAGE = "https://www.trade.gov/us-international-air-travel-statistics-i-92-data"
TOKEN = "https://powerbi.trade.gov/api/pbi-admin/generate-token?workspaceName=IA-NTTO-PUBLIC&reportName=i92_wireframe"
API = "https://wabi-us-gov-virginia-redirect.analysis.usgovcloudapi.net"
UA = {"User-Agent": "Mozilla/5.0 (economic-data fetch script)", "Content-Type": "application/json"}
REGION = {"EUROPE": "EU", "MEXICO": "MX", "CARIBBEAN": "CB", "CENTRAL AMERICA": "CA", "SOUTH AMERICA": "SA",
          "ASIA": "AS", "CANADA": "CN", "MIDEAST": "ME", "OCEANIA": "OC", "AFRICA": "AF"}  # rest -> XX
FLAGS = ("U.S. Flag", "Foreign Flag")


def call(url: str, body=None, headers=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def col(src: str, prop: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Source": src}}, "Property": prop}}


def total(prop: str) -> dict:
    return {"Aggregation": {"Expression": col("a", prop), "Function": 0}}


class Monitor:
    def __init__(self) -> None:
        t = call(TOKEN)
        self.auth = {"Authorization": "EmbedToken " + t["powerBiToken"]["token"]}
        m = call(f"{API}/explore/reports/{t['powerBiReport']['id']}/modelsAndExploration?preferReadOnlySession=true",
                 headers=self.auth)
        self.model = m["models"][0]["id"]
        # The date table's generated name can change when NTTO republishes the report.
        schema = json.dumps(call(f"{API}/explore/conceptualschema",
                                 {"modelIds": [self.model], "userPreferredLocale": "en-US"}, self.auth))
        used = json.dumps(m["exploration"])
        names = {w.split('"')[0].rstrip("\\") for w in used.split("LocalDateTable_")[1:]}
        self.date = next((f"LocalDateTable_{n}" for n in sorted(names, key=lambda n: -used.count(n))
                          if f"LocalDateTable_{n}" in schema), None)
        if not self.date:
            raise SystemExit("The monitor's date table was not found; its data model changed")

    def query(self, select: list[dict]) -> list[list]:
        q = {"Version": 2, "From": [{"Name": "a", "Entity": "All I-92", "Type": 0},
                                    {"Name": "l", "Entity": self.date, "Type": 0},
                                    {"Name": "r", "Entity": "Last Refresh Date", "Type": 0}],
             "Select": [{**x, "Name": f"c{i}"} for i, x in enumerate(select)]}
        used = json.dumps(select)
        q["From"] = [f for f in q["From"] if f'"Source": "{f["Name"]}"' in used]
        cmd = {"Query": q, "Binding": {
            "Primary": {"Groupings": [{"Projections": list(range(len(select)))}]},
            "DataReduction": {"DataVolume": 4, "Primary": {"Window": {"Count": 30000}}}, "Version": 1}}
        r = call(f"{API}/explore/querydata?synchronous=true", {
            "version": "1.0.0", "cancelQueries": [], "modelId": self.model,
            "queries": [{"Query": {"Commands": [{"SemanticQueryDataShapeCommand": cmd}]}, "QueryId": ""}]}, self.auth)
        ds = r["results"][0]["result"]["data"]["dsr"]["DS"][0]
        if ds.get("RT"):
            raise SystemExit("The monitor returned a truncated result; split the query")
        return decode(ds)


def decode(ds: dict) -> list[list]:
    """Power BI rows are delta-coded: R marks columns repeated from the previous row, Ø marks nulls."""
    dicts, schema, prev, out = ds.get("ValueDicts", {}), [], [], []
    for x in ds["PH"][0]["DM0"]:
        schema = x.get("S", schema)
        vals, row = iter(x.get("C", [])), []
        for i, s in enumerate(schema):
            if x.get("R", 0) >> i & 1:
                v = prev[i]
            elif x.get("Ø", 0) >> i & 1:
                v = None
            elif "C" not in x:  # single-column results carry the value under its own name
                v = x.get(s["N"])
            else:
                v = next(vals)
                if "DN" in s and isinstance(v, int):
                    v = dicts[s["DN"]][v]
            row.append(v)
        prev = row
        out.append(row)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="i92/data/i92.json")
    a = ap.parse_args()
    out = ROOT / a.out
    old = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}

    mon = Monitor()
    rows = mon.query([col("l", "Year"), col("l", "MonthNo"), col("a", "Arrival and Departure"),
                      col("a", "Foreign Airport Region"), col("a", "Flag"), total("Total_PAX"), total("Passengers_US_DOC")])
    refreshed = max(str(r[0]) for r in mon.query([col("r", "Refresh Date")]))
    if refreshed.isdigit():
        refreshed = dt.datetime.fromtimestamp(int(refreshed) / 1000, dt.timezone.utc).date().isoformat()

    this_month = dt.date.today().strftime("%Y-%m")
    data: dict[str, dict[str, dict[str, int]]] = {"us_dep": {}, "foreign_arr": {}}
    seen = {"us": 0, "pax": 0}
    for y, m, way, region, flag, pax, us in rows:
        pax, us = int(pax or 0), int(us or 0)
        seen["pax"] += pax
        seen["us"] += us
        ym = f"{y}-{m:02d}"
        if flag not in FLAGS or ym >= this_month:
            continue
        flow, v = ("us_dep", us) if way == "Departures" else ("foreign_arr", pax - us)
        cell = data[flow].setdefault(ym, {})
        k = REGION.get(region, "XX")
        cell[k] = cell.get(k, 0) + v
    by_way = mon.query([col("a", "Arrival and Departure"), total("Total_PAX"), total("Passengers_US_DOC")])
    if (sum(int(r[1]) for r in by_way), sum(int(r[2]) for r in by_way)) != (seen["pax"], seen["us"]):
        raise SystemExit("CHECK FAILED: monthly rows do not add up to the monitor's grand total")

    for f in data:
        data[f] = {k: data[f][k] for k in sorted(data[f])}
    months = list(data["us_dep"])
    latest = months[-1]
    y0, m0 = map(int, months[0].split("-"))
    y1, m1 = map(int, latest.split("-"))
    if len(months) != (y1 - y0) * 12 + m1 - m0 + 1 or months != list(data["foreign_arr"]):
        raise SystemExit("CHECK FAILED: some months are missing")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "source": PAGE, "unit": "passengers", "latest": latest, "source_updated": refreshed,
        "fetched_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), **data},
        indent=1) + "\n", encoding="utf-8")

    print(f"Wrote {out}: {months[0]} to {latest}, monitor refreshed {refreshed} (was {old.get('latest', 'none')})")
    prev = f"{y1 - 1}{latest[4:]}"
    for f, name in (("us_dep", "US citizens departing"), ("foreign_arr", "Foreigners arriving")):
        t = {k: sum(v.values()) for k, v in data[f].items()}
        print(f"  {name}: {latest} {t[latest]:,}  YoY {(t[latest] / t[prev] - 1) * 100:+.1f}%")
        if t[latest] < 0.7 * t[prev]:
            print("  WARNING: far below a year earlier; the latest month may be incomplete")
        rev = [(k, sum(v.values()), t[k]) for k, v in old.get(f, {}).items() if k in t and sum(v.values()) != t[k]]
        if rev:
            print(f"  revised months: {[(k, n - o) for k, o, n in rev][-12:]}")


if __name__ == "__main__":
    main()
