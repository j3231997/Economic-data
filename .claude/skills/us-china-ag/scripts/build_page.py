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

    # First tranche and running total since the deal. `at(day)` = position in the last weekly report up to that day.
    F = P["soy_first"]
    U = {int(k): {r[0]: r for r in v} for k, v in d["sales"]["801"].get("unknown", {}).items() if v}
    SW = {int(k): v for k, v in d["sales"]["801"].get("switch", {}).items()}
    since_w = [w for w in weeks if w >= F["start"]]
    base = total[before(F["start"])]
    since, run_ship, ship_cum = {}, 0, {}
    for w in since_w:
        run_ship += shipped[w]
        since[w], ship_cum[w] = total[w] - base, run_ship

    def at(day: str) -> dict:
        w = next(w for w in reversed(since_w) if w <= day)
        nxt = next((x for x in since_w if x > day), None)
        if nxt and (D(nxt) - D(day)).days <= 1:  # a week ending the day after the deadline covers it better
            w = nxt
        u = sum(r[5] for y in U.values() for k, r in y.items() if k == w)
        # what later moved from "unknown" to China in the marketing year running at that date
        later = sum(r[1] for r in SW.get(next(y for y in china if D(w) <= dt.date(y, 9, 4)), []) if r[0] > w)
        return {"w": w, "v": since[w], "ship": ship_cum[w], "unk": u, "later": later}

    # Required path: the first tranche by its original deadline, then each year's pledge spread evenly over the calendar year.
    path = [[F["start"], 0], [F["due"], F["target_t"]]]
    for ys, t in P["soy_annual"].items():
        path.append([f"{ys}-12-31", path[-1][1] + t])

    def need(day: str) -> float:
        for (d0, v0), (d1, v1) in zip(path, path[1:]):
            if d0 <= day <= d1:
                return v0 + (v1 - v0) * (D(day) - D(d0)).days / (D(d1) - D(d0)).days
        return path[-1][1]

    track = [[w, since[w], ship_cum[w], round(need(w))] for w in since_w]
    first = {"target": F["target_t"], "url": F["url"], "due": F["due"], "due2": F["due2"], "marks": [at(F["due"]), at(F["due2"])],
             "hit": next((w for w in since_w if since[w] >= F["target_t"]), None), "since": since[last],
             "track": track, "path": path, "low": min((r for r in track if r[0] > F["due"]), key=lambda r: r[1] - r[3])}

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
            asof = min(D(last), end)
            rows.append({"k": "my", "v": c, "ship": r[4] if r else 0, "t": max(0, (asof - start).days + 1) / 365,
                         "asof": last, "left": max(0, target - c), "weeks": max(0, (end - asof).days / 7)})
        cy = [w for w in weeks if f"{y}-01-04" <= w < f"{y + 1}-01-04"]
        if cy:
            t = min(1.0, (min(D(cy[-1]), dt.date(y, 12, 31)) - dt.date(y, 1, 1)).days / 364)
            prev = before(f"{y}-01-04")
            gross, gship = total[cy[-1]] - total[prev], sum(shipped[w] for w in cy)
            # 2026 purchases first had to finish the 2025 tranche; take that part out so it is not counted twice.
            late = max(0, F["target_t"] - since[prev]) if y == 2026 else 0
            lship = max(0, F["target_t"] - ship_cum[prev]) if y == 2026 else 0
            fg = d["inspections"].get(ys)
            rows.append({"k": "cy", "v": max(0, gross - late), "ship": max(0, gship - lship), "gross": gross, "gship": gship,
                         "late": late, "t": t, "asof": cy[-1], "fgis": [max(fg), sum(fg.values())] if fg else None})
        if rows:
            soy[ys] = {"target": target, "rows": rows}

    # How much of what was bought got shipped, per finished marketing year
    kept = [[f"{y - 1}/{str(y)[2:]}", max(r[4] + r[5] for r in v), v[-1][4]] for y, v in china.items() if D(last) > dt.date(y, 9, 10)]

    # Share of sales switched out of "unknown" that went to China, by marketing year
    moved = [[f"{y - 1}/{str(y)[2:]}", sum(r[1] for r in v), sum(r[2] for r in v)] for y, v in SW.items()]
    moved = [r for r in moved if r[2]]

    # Cumulative commitments by week of the marketing year
    curves = {}
    for y, v in list(china.items())[-4:]:
        curves[f"{y - 1}/{str(y)[2:]}"] = [[(D(r[0]) - dt.date(y - 1, 9, 1)).days // 7, r[4] + r[5], r[4], r[0]]
                                            for r in v if D(r[0]) <= dt.date(y, 9, 5)]
    unk = [y[last][5] + y[last][6] for k, y in sorted(U.items(), reverse=True) if last in y]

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
    return {"fetched": d["fetched_at"], "week": last, "month": d["latest_month"], "soy": soy, "kept": kept, "moved": moved, "media": {k: v for k, v in P.get("soy_media", {}).items() if k != "_"}, "first": first, "curves": curves,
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
                  + (f"  gross {r['gross']/1e6:.2f}; shipped ESR {r['gship']/1e6:.2f} Mt, FGIS {r['fgis'][1]/1e6:.2f} Mt to {r['fgis'][0]}" if r["k"] == "cy" and r["fgis"] else ""))
    print("first tranche", {k: v for k, v in m["first"].items() if k in ("marks", "hit", "since", "low")})
    print("switched from unknown, China share:", ", ".join(f"{a} {b/c:.0%}" for a, b, c in m["moved"]))
    print("shipped / peak bought:", ", ".join(f"{a} {c/b:.0%}" for a, b, c in m["kept"]))
    for y, s in m["ag"].items():
        for r in s["rows"]:
            print(f"ag  {y} {r['k']:<4} ${r['v']/1e9:.2f}B / {r['target']/1e9:.2f} = {r['v']/r['target']:.1%} (time {r['t']:.0%})")
        print(f"ag  {y} full-year estimate ${s['est']/1e9:.2f}B")


if __name__ == "__main__":
    main()
