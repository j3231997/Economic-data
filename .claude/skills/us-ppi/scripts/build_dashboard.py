#!/usr/bin/env python3
"""Render the PPI data JSON (from fetch_ppi.py) into a single self-contained HTML page.

Usage:
    python3 build_dashboard.py [--data ppi/data/ppi.json] [--out ppi/output/ppi_dashboard.html] [--artifact]
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL_DIR / "template.html"
WEIGHTS = SKILL_DIR / "weights.json"
PLACEHOLDER = "/*__PPI_DATA__*/null"


def ym_prev(ym: str) -> str:
    y, m = map(int, ym.split("-"))
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def carried_weight(code: str, month: str, rows: dict, w: dict) -> float | None:
    """Relative importance of `code` in `month`, carried from the December anchor by relative price change.

    RI_m = RI_a * (I_m / I_a) / (FD_m / FD_a), NSA indexes (BLS's own update method between annual weights).
    """
    ri, a = w["weights"].get(code), w["as_of"]
    if ri is None or code not in rows:
        return None
    idx, fd = rows[code]["nsa"], rows["FD4"]["nsa"]
    if not all(k in d for d in (idx, fd) for k in (month, a)):
        return ri
    return ri * (idx[month] / idx[a]) / (fd[month] / fd[a])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default="ppi/data/ppi.json")
    ap.add_argument("--out", default="ppi/output/ppi_dashboard.html")
    ap.add_argument("--artifact", action="store_true",
                    help="write a page body for Artifact publishing (no doctype/html/head/body wrapper)")
    args = ap.parse_args()

    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    # Layout comes from the current series.json (editable without re-fetching); index values from the data file.
    by_code = {r["code"]: r for r in data["rows"]}
    rows = []
    for meta in json.loads((SKILL_DIR / "series.json").read_text(encoding="utf-8"))["rows"]:
        old = by_code.get(meta["code"])
        if old is None:
            print(f"WARNING: {meta['code']} is in series.json but not in the data file; re-run fetch_ppi.py")
            continue
        rows.append({**meta, "sa": old.get("sa", {}), "nsa": old.get("nsa", {})})
    data["rows"] = rows
    if WEIGHTS.exists():
        w = json.loads(WEIGHTS.read_text(encoding="utf-8"))
        rmap = {r["code"]: r for r in rows}
        latest = max(rows[0]["sa"])
        wm = ym_prev(latest)  # weight of the previous month applies to the latest month's change
        data["weights_month"] = wm
        data["weights_as_of"] = w["as_of"]
        for r in rows:
            r["weight"] = carried_weight(r["code"], wm, rmap, w)
            if r["weight"] is not None:
                r["weight"] = round(r["weight"], 3)
        # Sanity check: children of each additive aggregate should add up to it.
        for p in ("FD4", "FD41", "FD42"):
            kids = [r["weight"] for r in rows if r["parent"] == p and not r.get("special") and r["weight"] is not None]
            print(f"  weight check {p}: {rmap[p]['weight']:.3f} vs children {sum(kids):.3f}")
    html = TEMPLATE.read_text(encoding="utf-8")
    if PLACEHOLDER not in html:
        raise SystemExit("template.html is missing the data placeholder")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = html.replace(PLACEHOLDER, payload)
    if args.artifact:
        # The Artifact host adds its own doctype/head/body skeleton: keep <title>, <style> and the body content.
        head = re.search(r"<head>(.*?)</head>", html, re.S).group(1)
        head = "\n".join(re.findall(r"<title>.*?</title>|<style>.*?</style>", head, re.S))
        body = re.search(r"<body>(.*)</body>", html, re.S).group(1)
        html = head + "\n" + body
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
