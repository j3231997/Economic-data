#!/usr/bin/env python3
"""Fetch US household balance-sheet data for the net-worth dashboard.

- All households: Federal Reserve Z.1 table B.101.h (households only, no nonprofits),
  read from the Data Download Program bulk file FRB_Z1_csv.zip (~65 MB zipped, streamed).
- Wealth groups (bottom 50%, next 40% = 50th-90th percentile): Distributional Financial
  Accounts (DFA) dfa-networth-levels-detail.csv.

Usage (from the repo root):
    python3 .claude/skills/us-networth/scripts/fetch_networth.py [--out networth/data/networth.json]

Values are stored in millions of dollars; household counts in households.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import tempfile
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

Z1_ZIP = "https://www.federalreserve.gov/releases/z1/data/FRB_Z1_csv.zip"
Z1_PAGE = "https://www.federalreserve.gov/releases/z1/"
DFA_CSV = "https://www.federalreserve.gov/releases/z1/dataviz/download/dfa-networth-levels-detail.csv"
START_YEAR = 2012
UA = {"User-Agent": "Mozilla/5.0 (economic-data fetcher)"}

# Display items (shared by all three groups).
ASSETS = [
    ("RE", "不動產", "Real estate"),
    ("DEP", "存款", "Deposits"),
    ("MMF", "貨幣市場基金", "Money market fund shares"),
    ("DEBT", "債券", "Debt securities"),
    ("EQ", "股票", "Corporate equities, mutual funds & noncorporate business equity"),
    ("PEN", "退休金", "Pension entitlements (DB, DC, annuities)"),
    ("DUR", "耐久消費財", "Consumer durable goods"),
    ("OTA", "其他資產", "Life insurance reserves, loans (assets), miscellaneous assets"),
]
LIABS = [
    ("MORT", "房貸", "Home mortgages"),
    ("CC", "消費信貸", "Consumer credit"),
    ("OTL", "其他負債", "Depository loans n.e.c., other loans, deferred life insurance premiums"),
]
# Directly held debt securities of households (all households only; DFA has just the total).
BONDS = [
    ("BOND_TSY", "美國公債", "Treasury securities (incl. savings bonds)"),
    ("BOND_AGY", "機構與 GSE 債（含 MBS）", "Agency- and GSE-backed securities"),
    ("BOND_MUNI", "市政債", "Municipal securities"),
    ("BOND_CORP", "公司與外國債", "Corporate and foreign bonds"),
]
DEPOSITS = [
    ("DEP_CHK", "支票存款與現金（活存）", "Checkable deposits and currency"),
    ("DEP_TSD", "定期與儲蓄存款", "Time and savings deposits"),
]

# Z.1 B.101.h series (quarterly levels, millions of dollars).
Z1 = {
    "TA": "FL192000005", "TL": "FL194190005", "NW": "FL192090005",
    "RE": "FL155035015",   # households; owner-occupied real estate incl. vacant land & mobile homes
    "DUR": "FL155111005",
    "DEP_CHK": "FL193020005", "DEP_TSD": "FL193030205",
    "MMF": "FL193034005", "DEBT": "FL194022005",
    "EQ1": "FL193064005",  # corporate equities and non-MMF investment fund shares
    "EQ2": "FL152090205",  # proprietors' equity in noncorporate business
    "PEN": "FL153050005",
    "MORT": "FL153165105", "CC": "FL153166000",
    # bonds: B.101.h only has U.S. government + municipal (households) and corporate & foreign bonds;
    # the Treasury / agency / municipal split exists for households + nonprofits (sector 15) only.
    "GM": "FL193061005", "BOND_CORP": "FL193063005",
    "TSY15": "FL153061105", "AGY15": "FL153061705", "MUNI15": "FL153062005",
    # net purchases (transactions, quarterly, not seasonally adjusted, millions of dollars)
    "F_GM": "FU193061005", "F_CORP": "FU193063005", "F_MMF": "FU193034005",
    "F_TSY15": "FU153061105", "F_AGY15": "FU153061705", "F_MUNI15": "FU153062005",
}

# DFA columns -> display items.
DFA = {
    "TA": ["Assets"], "TL": ["Liabilities"], "NW": ["Net worth"],
    "RE": ["Real estate"], "DUR": ["Consumer durables"], "DEP": ["Deposits"],
    "MMF": ["Money market fund shares"], "DEBT": ["Debt securities"],
    "EQ": ["Corporate equities and mutual fund shares", "Miscellaneous other equity"],
    "PEN": ["DC pension entitlements", "DB pension entitlements", "Annuities"],
    "MORT": ["Home mortgages"], "CC": ["Consumer credit"],
    "HH": ["Household count"],
}
DFA_GROUPS = {"bottom50": "Bottom50", "next40": "Next40"}


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def qkey(date: str) -> str | None:
    """'2026-09-30' -> '2026Q3'."""
    y, m, _ = date.split("-")
    return f"{y}Q{(int(m) - 1) // 3 + 1}" if int(y) >= START_YEAR else None


def fetch_z1() -> dict:
    want = {f"Z1/Z1/{c}.Q": k for k, c in Z1.items()}
    with tempfile.TemporaryFile() as tmp:
        req = urllib.request.Request(Z1_ZIP, headers=UA)
        with urllib.request.urlopen(req, timeout=600) as r:
            while chunk := r.read(1 << 20):
                tmp.write(chunk)
        tmp.seek(0)
        out: dict[str, dict[str, float]] = {}
        with zipfile.ZipFile(tmp) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
            with z.open(name) as f:
                for raw in io.TextIOWrapper(f, encoding="utf-8", errors="replace"):
                    if not raw.startswith("Z1/Z1/F"):
                        continue
                    sid = raw[: raw.index(",")]
                    k = want.get(sid)
                    if not k:
                        continue
                    row = next(csv.reader([raw]))
                    q = qkey(row[-2])
                    if q and row[-1] not in ("", "ND", "NA"):
                        out.setdefault(q, {})[k] = float(row[-1])
    missing = [k for k in Z1 if not any(k in v for v in out.values())]
    if missing:
        sys.exit(f"ERROR: Z.1 series not found: {missing} (codes changed? check B.101.h)")
    res = {}
    for q, v in sorted(out.items()):
        if not all(k in v for k in Z1):
            continue
        d = {k: v[k] for k in ("TA", "TL", "NW", "RE", "DUR", "DEP_CHK", "DEP_TSD", "MMF", "DEBT", "PEN", "MORT", "CC")}
        d["DEP"] = v["DEP_CHK"] + v["DEP_TSD"]
        d["EQ"] = v["EQ1"] + v["EQ2"]
        d["OTA"] = d["TA"] - sum(d[k] for k, *_ in ASSETS if k != "OTA")
        d["OTL"] = d["TL"] - d["MORT"] - d["CC"]
        # households' Treasury / agency / municipal = sector-15 split scaled to the households-only total
        # (nonprofits hold ~1% of these and publish no split)
        s15 = v["TSY15"] + v["AGY15"] + v["MUNI15"]
        f = v["GM"] / s15 if s15 else 0
        d["BOND_TSY"], d["BOND_AGY"], d["BOND_MUNI"] = v["TSY15"] * f, v["AGY15"] * f, v["MUNI15"] * f
        d["BOND_CORP"] = v["BOND_CORP"]
        d["BOND_SCALE"] = f
        # households' net purchases by bond type: sector-15 flows minus the nonprofits' implied flow
        # (sector-15 total minus households' total), allocated to types by sector-15 holdings
        np_flow = v["F_TSY15"] + v["F_AGY15"] + v["F_MUNI15"] - v["F_GM"]
        for k in ("TSY", "AGY", "MUNI"):
            d[f"F_{k}"] = v[f"F_{k}15"] - (np_flow * v[f"{k}15"] / s15 if s15 else 0)
        d["F_CORP"], d["F_MMF"] = v["F_CORP"], v["F_MMF"]
        d["F_DEBT"] = v["F_GM"] + v["F_CORP"]
        res[q] = d
    return res


def fetch_dfa() -> dict:
    rows = list(csv.DictReader(io.StringIO(get(DFA_CSV).decode("utf-8-sig"))))
    res: dict[str, dict] = {g: {} for g in DFA_GROUPS}
    hh_all: dict[str, float] = {}
    for r in rows:
        y, q = r["Date"].split(":")
        key = f"{y}{q}"
        if int(y) < START_YEAR:
            continue
        num = lambda c: float(r[c]) if r.get(c) not in (None, "") else 0.0
        hh_all[key] = hh_all.get(key, 0.0) + num("Household count")
        for g, cat in DFA_GROUPS.items():
            if r["Category"] != cat:
                continue
            d = {k: sum(num(c) for c in cols) for k, cols in DFA.items()}
            d["OTA"] = d["TA"] - sum(d[k] for k, *_ in ASSETS if k != "OTA")
            d["OTL"] = d["TL"] - d["MORT"] - d["CC"]
            res[g][key] = d
    return res, hh_all


def z1_release() -> str | None:
    try:
        html = get(Z1_PAGE).decode("utf-8", "replace")
        m = re.search(r"Release Date:\s*([A-Z][a-z]+ \d{1,2}, \d{4})", html)
        return datetime.strptime(m.group(1), "%B %d, %Y").strftime("%Y-%m-%d") if m else None
    except Exception:
        return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="networth/data/networth.json")
    args = ap.parse_args()

    print("Downloading Z.1 bulk file ...", flush=True)
    z1 = fetch_z1()
    print("Downloading DFA ...", flush=True)
    dfa, hh_all = fetch_dfa()

    # All-households counts come from DFA (sum of all wealth groups); quarters newer than DFA
    # reuse the latest DFA count and are flagged in hh_carried.
    last_hh = max(hh_all)
    carried = []
    for q, d in z1.items():
        if q in hh_all:
            d["HH"] = hh_all[q]
        else:
            d["HH"] = hh_all[last_hh]
            carried.append(q)

    groups = {
        "all": {"label": "全體家戶", "source": "Z.1 B.101.h", "quarters": z1, "hh_carried": carried,
                "hh_carried_from": last_hh if carried else None},
        "bottom50": {"label": "Bottom 50%", "source": "DFA（財富第 0–50 百分位）", "quarters": dfa["bottom50"]},
        "next40": {"label": "Next 40%", "source": "DFA（財富第 50–90 百分位）", "quarters": dfa["next40"]},
    }
    for g in groups.values():
        g["latest"] = max(g["quarters"])

    data = {
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "z1_release": z1_release(),
        "latest": groups["all"]["latest"],
        "latest_dfa": groups["bottom50"]["latest"],
        "unit": "millions of dollars; HH = households",
        "items": {
            "assets": [dict(zip(("id", "zh", "en"), x)) for x in ASSETS],
            "liabilities": [dict(zip(("id", "zh", "en"), x)) for x in LIABS],
            "deposits": [dict(zip(("id", "zh", "en"), x)) for x in DEPOSITS],
            "bonds": [dict(zip(("id", "zh", "en"), x)) for x in BONDS],
        },
        "sources": {"z1": Z1_ZIP, "dfa": DFA_CSV, "z1_series": Z1, "dfa_columns": DFA},
        "groups": groups,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"Wrote {out}  (Z.1 release {data['z1_release']}, latest {data['latest']}, DFA {data['latest_dfa']})")
    for gk, g in groups.items():
        q = g["latest"]
        d = g["quarters"][q]
        print(f"  {g['label']:10s} {q}: assets {d['TA']/1e6:7.2f}T  liabilities {d['TL']/1e6:6.2f}T  "
              f"net worth {d['NW']/1e6:7.2f}T  deposits {d['DEP']/1e6:6.2f}T  households {d['HH']/1e6:6.2f}M")
        if gk == "all":
            print(f"             net purchases this quarter ($bn): Treasury {d['F_TSY']/1e3:+.0f}  agency {d['F_AGY']/1e3:+.0f}  "
                  f"municipal {d['F_MUNI']/1e3:+.0f}  corporate {d['F_CORP']/1e3:+.0f}  MMF {d['F_MMF']/1e3:+.0f}")
            print(f"             bonds: Treasury {d['BOND_TSY']/1e6:.2f}T  agency {d['BOND_AGY']/1e6:.2f}T  "
                  f"municipal {d['BOND_MUNI']/1e6:.2f}T  corporate {d['BOND_CORP']/1e6:.2f}T  "
                  f"(sector-15 scale {d['BOND_SCALE']:.3f})  MMF {d['MMF']/1e6:.2f}T")
            bad = [x for x in g["quarters"] if abs(sum(g["quarters"][x][k] for k, *_ in BONDS) - g["quarters"][x]["DEBT"]) > 1]
            if bad:
                print(f"  WARNING: bond parts do not add to debt securities in {bad[:4]}")
        chk = d["TA"] - d["TL"] - d["NW"]
        if abs(chk) > 0.002 * d["TA"]:
            print(f"  WARNING: {gk} {q} assets - liabilities - net worth = {chk:,.0f}")


if __name__ == "__main__":
    main()
