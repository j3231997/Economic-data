#!/usr/bin/env python3
"""Compute China's progress on its US farm-purchase pledges and build the page.

Usage (from the repo root):
    python3 .claude/skills/us-china-ag/scripts/build_page.py [--out china_ag/output/china_ag.html]

The output is a complete HTML document; publish it as index.html of the artifact.
`metrics()` is also imported by macro-hub's build_hub.py.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
ROOT = SKILL.parents[2]
D = dt.date.fromisoformat


def metrics(d: dict) -> dict:
    P = json.loads((SKILL / "pledges.json").read_text(encoding="utf-8"))
    china = {int(k): v for k, v in d["sales"]["801"]["china"].items() if v}
    weeks = sorted({r[0] for v in china.values() for r in v})
    last = weeks[-1]
    by = {y: {r[0]: r for r in v} for y, v in china.items()}

    def commit(y: int, w: str) -> int:
        """Shipped + outstanding for marketing year y as reported for week w (before it starts: next-year sales)."""
        if y in by and w in by[y]:
            return by[y][w][4] + by[y][w][5]
        if y in by and w > max(by[y]):
            r = china[y][-1]
            return r[4] + r[5]
        prev = by.get(y - 1, {}).get(w)
        return prev[6] if prev else 0

    # Sum over marketing years, so a sale rolled into the new year on Sept 1 is not counted twice.
    total = {w: sum(commit(y, w) for y in range(min(china), max(china) + 2)) for w in weeks}
    shipped = {w: sum(by[y][w][3] for y in by if w in by[y]) for w in weeks}
    before = lambda day: next(w for w in reversed(weeks) if w < day)
    wk = weeks[-60:]
    weekly = [[w, total[w] - total[weeks[weeks.index(w) - 1]], shipped[w]] for w in wk]
    avg4 = sum(x[1] for x in weekly[-4:]) / 4

    # The week ending Thursday belongs to the calendar year holding most of its days (ending Jan 4 or later).
    soy = {}
    for ys, target in P["soy_annual"].items():
        y = int(ys)
        rows = []
        my = y + 1
        end = dt.date(y + 1, 8, 31)
        start = dt.date(y, 9, 1)
        c = commit(my, last)
        if c:
            r = by.get(my, {}).get(last) or (china[my][-1] if my in china else None)
            sh = r[4] if r else 0
            asof = min(D(last), end)
            rows.append({"k": "my", "v": c, "ship": sh, "t": max(0, (asof - start).days + 1) / 365,
                         "asof": last, "left": max(0, target - c), "weeks": max(0, (end - asof).days / 7)})
        cy = [w for w in weeks if f"{y}-01-04" <= w < f"{y + 1}-01-04"]
        if cy:
            t = min(1.0, (min(D(cy[-1]), dt.date(y, 12, 31)) - dt.date(y, 1, 1)).days / 364)
            rows.append({"k": "cy", "v": total[cy[-1]] - total[before(f"{y}-01-04")], "t": t, "asof": cy[-1]})
        fg = d["inspections"].get(ys)
        if fg:
            w = max(fg)
            e = [x for x in weeks if x <= w and f"{y}-01-04" <= x]
            rows.append({"k": "ship", "v": sum(fg.values()), "asof": w,
                         "t": min(1.0, (min(D(w), dt.date(y, 12, 31)) - dt.date(y, 1, 1)).days / 364),
                         "esr": sum(shipped[x] for x in e), "esr_asof": e[-1] if e else None})
        if rows:
            soy[ys] = {"target": target, "rows": rows}

    F = P["soy_first"]
    base = total[before(F["start"])]
    since = {w: total[w] - base for w in weeks if w >= F["start"]}
    hit = next((w for w, v in since.items() if v >= F["target_t"]), None)
    at = lambda day: next(([w, since[w]] for w in reversed(list(since)) if w <= day), None)
    first = {"target": F["target_t"], "url": F["url"], "marks": [at("2026-01-01"), at("2026-02-28")], "hit": hit,
             "since": since[last], "rest": since[last] - F["target_t"]}

    # Cumulative commitments by week of the marketing year
    curves = {}
    for y, v in china.items():
        curves[f"{y - 1}/{str(y)[2:]}"] = [[(D(r[0]) - dt.date(y - 1, 9, 1)).days // 7, r[4] + r[5], r[4], r[0]]
                                            for r in v if D(r[0]) <= dt.date(y, 9, 5)]
    U = d["sales"]["801"].get("unknown", {})
    unk = [v[-1][5] + v[-1][6] for v in U.values() if v and v[-1][0] == last]

    # Everything except soybeans, US$ (Census exports, FAS value)
    M = d["months"]
    non = {k: sum(x["v"].values()) - x["v"].get("黃豆", 0) for k, x in M.items()}
    ag = {}
    for ys, target in P["ag_annual"].items():
        ks = [k for k in M if k[:4] == ys]
        if not ks:
            continue
        y, n = int(ys), len(ks)
        monthend = dt.date(y, n + 1, 1) - dt.timedelta(1) if n < 12 else dt.date(y, 12, 31)
        ytd = sum(non[k] for k in ks)
        run = sum(non[k] for k in sorted(M) if k <= ks[-1]) and sum(non[k] for k in [k for k in sorted(M) if k <= ks[-1]][-3:]) / 3
        rows = [{"k": "full", "v": ytd, "target": target, "t": n / 12}]
        s = P["ag_prorate"].get(ys)
        if s:
            s = D(s)
            span = (dt.date(y, 12, 31) - s).days + 1
            mlen = ((dt.date(y, s.month + 1, 1)) - dt.date(y, s.month, 1)).days
            v = sum(non[k] for k in ks if int(k[5:]) > s.month) + non[f"{ys}-{s.month:02d}"] * (mlen - s.day + 1) / mlen
            rows.append({"k": "pro", "v": v, "target": target * span / 365, "t": ((monthend - s).days + 1) / span, "start": str(s)})
        same = lambda yy, g: sum(M[f"{yy}-{m:02d}"]["v"].get(g, 0) for m in range(1, n + 1) if f"{yy}-{m:02d}" in M)
        items = [{"g": g, "v": same(y, g), "p1": same(y - 1, g), "p2": same(2024, g) if y > 2025 else None,
                  "s": [M[k]["v"].get(g, 0) for k in sorted(M) if k <= ks[-1]]} for g in d["groups"]]
        ag[ys] = {"n": n, "rows": rows, "est": ytd + run * (12 - n), "run": run, "items": items,
                  "soy": sum(M[k]["v"].get("黃豆", 0) for k in ks)}
    cum = {}
    for k in sorted(M):
        a = cum.setdefault(k[:4], [])
        a.append((a[-1] if a else 0) + non[k])

    pipe = []
    for code, s in d["sales"].items():
        if code == "801":
            continue
        y = max((k for k, v in s["china"].items() if v), default=None)
        if y:
            r, p = s["china"][y][-1], s["china"][y][-5:]
            pipe.append({"n": s["name"], "my": int(y), "start": s["start"], "acc": r[4], "out": r[5] + r[6],
                         "net4": sum(x[1] + x[2] for x in p[-4:]), "w": r[0], "bale": code == "1404"})
    # Default view: soybeans stay on year Y until the Y/Y+1 marketing year is over; other products follow the latest month.
    ysoy = str(min(2028, max(2026, D(last).year - (D(last).month < 9))))
    yag = str(min(2028, max(2026, int(d["latest_month"][:4]))))
    return {"fetched": d["fetched_at"], "week": last, "month": d["latest_month"], "soy": soy, "first": first, "curves": curves,
            "weekly": weekly, "avg4": avg4, "unknown": unk[0] if unk else None, "ag": ag, "cum": cum, "pipe": pipe,
            "rows": [r for y in sorted(china) for r in china[y]][-16:], "ysoy": ysoy if ysoy in soy else max(soy), "yag": yag if yag in ag else max(ag)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="china_ag/data/china_ag.json")
    ap.add_argument("--out", default="china_ag/output/china_ag.html")
    a = ap.parse_args()
    m = metrics(json.loads((ROOT / a.data).read_text(encoding="utf-8")))
    js = json.dumps(m, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = (SKILL / "template.html").read_text(encoding="utf-8").replace("/*__DATA__*/null", js)
    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"Wrote {out}")
    for y, s in m["soy"].items():
        for r in s["rows"]:
            print(f"soy {y} {r['k']:<4} {r['v']/1e6:6.2f} Mt = {r['v']/s['target']:.1%} (time {r['t']:.0%}, as of {r['asof']})"
                  + (f"  ESR shipped {r['esr']/1e6:.2f} Mt as of {r['esr_asof']}" if r["k"] == "ship" else ""))
    print("first tranche", {k: v for k, v in m["first"].items() if k != "url"})
    for y, s in m["ag"].items():
        for r in s["rows"]:
            print(f"ag  {y} {r['k']:<4} ${r['v']/1e9:.2f}B / {r['target']/1e9:.2f} = {r['v']/r['target']:.1%} (time {r['t']:.0%})")
        print(f"ag  {y} full-year estimate ${s['est']/1e9:.2f}B")


if __name__ == "__main__":
    main()
