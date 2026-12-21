#!/usr/bin/env python3
"""Render the PCE data JSON (from fetch_pce.py) into a single self-contained HTML page.

Weights are nominal shares of total PCE (Table 2.4.5U) in the month before each change; the derived
supercore row (services excluding energy and housing) is computed from them.

Usage:
    python3 build_dashboard.py [--data pce/data/pce.json] [--out pce/output/pce_dashboard.html]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL_DIR / "template.html"
PLACEHOLDER = "/*__PCE_DATA__*/null"


def ym_prev(ym: str) -> str:
    y, m = map(int, ym.split("-"))
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def share(r: dict, total: dict, m: str) -> float | None:
    v, t = r["nomv"].get(m), total["nomv"].get(m)
    return None if v is None or not t else v / t * 100


def compute_derived(row: dict, rows: dict) -> None:
    """Derived aggregate = base minus parts, chained (first month = 100).

    change_t = (s_b*g_b - sum s_i*g_i) / (s_b - sum s_i), s = previous-month nominal share, g = unrounded
    % change of the price index. Nominal value = base minus parts.
    """
    d = row["derived"]
    terms = [(rows[d["base"]], 1)] + [(rows[c], -1) for c in d["minus"]]
    total = rows["DPCERG"]
    months = sorted(set.intersection(*(set(r["idx"]) for r, _ in terms)))
    level = {}
    for m in months:
        p = ym_prev(m)
        if p not in level:
            level[m] = 100.0
            continue
        w = [share(r, total, p) for r, _ in terms]
        num = sum(s * wi * (r["idx"][m] / r["idx"][p] - 1) for (r, s), wi in zip(terms, w))
        den = sum(s * wi for (_, s), wi in zip(terms, w))
        level[m] = level[p] * (1 + num / den)
    row["idx"] = level
    row["nomv"] = {m: sum(s * r["nomv"][m] for r, s in terms) for m in months if all(m in r["nomv"] for r, _ in terms)}
    row["formula"] = d["base"] + " − " + " − ".join(d["minus"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default="pce/data/pce.json")
    ap.add_argument("--out", default="pce/output/pce_dashboard.html")
    args = ap.parse_args()

    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    by_code = {r["code"]: r for r in data["rows"]}
    rows = []
    for meta in json.loads((SKILL_DIR / "series.json").read_text(encoding="utf-8"))["rows"]:
        if "derived" in meta:
            rows.append({**meta, "idx": {}, "nomv": {}})
            continue
        old = by_code.get(meta["code"])
        if old is None:
            print(f"WARNING: {meta['code']} is in series.json but not in the data file; re-run fetch_pce.py")
            continue
        rows.append({**meta, "idx": old["idx"], "nomv": old["nomv"]})
    rmap = {r["code"]: r for r in rows}
    for r in rows:
        if "derived" in r:
            compute_derived(r, rmap)
    latest = max(rmap["DPCERG"]["idx"])
    wm = ym_prev(latest)  # previous-month share applies to the latest change
    for r in rows:
        w = share(r, rmap["DPCERG"], wm)
        r["weight"] = None if w is None else round(w, 3)
    for r in rows:
        # The page template reads sa (MoM, 3m) and nsa (YoY); BEA publishes PCE prices seasonally adjusted only.
        r["sa"] = r["nsa"] = r.pop("idx")
        r.pop("nomv")
    for p in ("DPCERG", "DPCCRG", "IA000062", "SUPERCORE", "DHSGRG"):
        kids = [x["weight"] for x in rows if x["parent"] == p and not x.get("special") and not x.get("hidden")]
        print(f"  weight check {p}: {rmap[p]['weight']:.3f} vs children {sum(k or 0 for k in kids):.3f}")
    data["rows"] = [r for r in rows if not r.get("hidden")]
    data["weights_as_of"] = wm
    html = TEMPLATE.read_text(encoding="utf-8")
    if PLACEHOLDER not in html:
        raise SystemExit("template.html is missing the data placeholder")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html.replace(PLACEHOLDER, payload), encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
