#!/usr/bin/env python3
"""Build the macro-data hub page: one card per dashboard with its link, latest month,
headline figures and a 12-month mini chart, read from each dashboard's data JSON.

Usage (from the repo root):
    python3 .claude/skills/macro-hub/scripts/build_hub.py [--out hub/macro_hub.html]

The output is a page body for Artifact publishing (no doctype/html/head/body wrapper);
it also opens fine as a local file in a browser.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
ROOT = SKILL_DIR.parent.parent.parent


WRAP = '''<!doctype html><html><head><meta charset=utf8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover"><style>:root{color-scheme:light;box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}html{scroll-padding-top:env(safe-area-inset-top,0px)}body{margin:0;padding:0;font:14px -apple-system,BlinkMacSystemFont,sans-serif;background:#fff;color:#000}img{max-width:100%}[hidden]:not([hidden=until-found i]){display:none!important}</style></head><body>\n'''


def ym_prev(ym: str, n: int = 1) -> str:
    y, m = map(int, ym.split("-"))
    m -= n
    while m <= 0:
        m += 12
        y -= 1
    return f"{y}-{m:02d}"


def pct(a, b):
    return None if a is None or b is None or not b else (a / b - 1) * 100


def months_back(latest: str, n: int) -> list[str]:
    return [ym_prev(latest, i) for i in range(n - 1, -1, -1)]


def nfp(d: dict) -> dict:
    L = d["rows"][0]["levels"]
    latest = max(L)
    ch = lambda m: L[m] - L[ym_prev(m)] if m in L and ym_prev(m) in L else None
    avg3 = (L[latest] - L[ym_prev(latest, 3)]) / 3
    return {
        "latest": latest, "prelim": latest in d["rows"][0].get("prelim", []), "fetched": d["fetched_at"],
        "figures": [
            {"k": "非農就業 MoM", "v": ch(latest), "fmt": "k0", "sign": True},
            {"k": "3 個月平均", "v": avg3, "fmt": "k0", "sign": True},
            {"k": "就業人數", "v": L[latest] / 1000, "unit": "M", "fmt": "f1"},
        ],
        "chart": {"label": "非農 MoM（千人）", "type": "bar", "ref": 0,
                  "points": [[m, ch(m)] for m in months_back(latest, 12)]},
    }


def wages(d: dict) -> dict:
    L = d["rows"][0]["levels"]
    latest = max(L)
    mom = lambda m: pct(L.get(m), L.get(ym_prev(m)))
    return {
        "latest": latest, "prelim": latest in d["rows"][0].get("prelim", []), "fetched": d["fetched_at"],
        "figures": [
            {"k": "時薪 MoM", "v": mom(latest), "unit": "%", "fmt": "f2", "note": f"官方 {round(mom(latest) + 1e-9, 1):.1f}%"},
            {"k": "YoY", "v": pct(L[latest], L.get(ym_prev(latest, 12))), "unit": "%", "fmt": "f1"},
            {"k": "民間平均時薪", "v": L[latest], "unit": "$", "fmt": "f2", "prefix": True},
        ],
        "chart": {"label": "時薪 MoM %（虛線 0.30%）", "type": "bar", "ref": 0.3,
                  "points": [[m, mom(m)] for m in months_back(latest, 12)]},
    }


def jolts(d: dict) -> dict:
    t = d["rows"][0]["data"]
    J, R, Q = t["JO"]["level"], t["JO"]["rate"], t["QU"]["rate"]
    latest = max(J)
    u = d.get("unemployed", {}).get(latest)
    return {
        "latest": latest, "prelim": latest in d.get("prelim", []), "fetched": d["fetched_at"],
        "figures": [
            {"k": "職缺", "v": J[latest] / 1000, "unit": "M", "fmt": "f2",
             "note": f"MoM {J[latest] - J[ym_prev(latest)]:+,.0f}k"},
            {"k": "職缺率", "v": R[latest], "unit": "%", "fmt": "f1", "note": f"自願離職率 {Q[latest]:.1f}%"},
            {"k": "失業人數 ÷ 職缺", "v": u / J[latest] if u else None, "fmt": "f2"},
        ],
        "chart": {"label": "職缺（百萬）", "type": "line",
                  "points": [[m, J[m] / 1000 if m in J else None] for m in months_back(latest, 12)]},
    }


def cpi(d: dict) -> dict:
    rows = {r["code"]: r for r in d["rows"]}
    head, core = rows["SA0"], rows["SA0L1E"]
    latest = max(head["sa"])
    mom = lambda r, m: pct(r["sa"].get(m), r["sa"].get(ym_prev(m)))
    yoy = lambda r, m: pct(r["nsa"].get(m), r["nsa"].get(ym_prev(m, 12)))
    hm, cm = mom(head, latest), mom(core, latest)
    yn = lambda r: f"YoY {yoy(r, latest):.1f}%" if yoy(r, latest) is not None else "YoY 無資料（2025/10 未公布）"
    return {
        "latest": latest, "prelim": False, "fetched": d["fetched_at"],
        "figures": [
            {"k": "CPI MoM", "v": hm, "unit": "%", "fmt": "f2", "note": yn(head)},
            {"k": "核心 MoM", "v": cm, "unit": "%", "fmt": "f2", "note": yn(core)},
        ],
        "chart": {"label": "核心 CPI MoM %（虛線 0.20%）", "type": "bar", "ref": 0.2,
                  "points": [[m, mom(core, m)] for m in months_back(latest, 12)]},
    }


def ppi(d: dict) -> dict:
    rows = {r["code"]: r for r in d["rows"]}
    head, core = rows["FD4"], rows["FD49104"]
    latest = max(head["sa"])
    mom = lambda r, m: pct(r["sa"].get(m), r["sa"].get(ym_prev(m)))
    yoy = lambda r, m: pct(r["nsa"].get(m), r["nsa"].get(ym_prev(m, 12)))
    yn = lambda r: f"YoY {yoy(r, latest):.1f}%" if yoy(r, latest) is not None else "YoY 無資料"
    return {
        "latest": latest, "prelim": True, "fetched": d["fetched_at"],
        "figures": [
            {"k": "PPI MoM", "v": mom(head, latest), "unit": "%", "fmt": "f2", "note": yn(head)},
            {"k": "核心 MoM", "v": mom(core, latest), "unit": "%", "fmt": "f2", "note": yn(core) + "（除食品能源）"},
        ],
        "chart": {"label": "核心 PPI MoM %（虛線 0.20%）", "type": "bar", "ref": 0.2,
                  "points": [[m, mom(core, m)] for m in months_back(latest, 12)]},
    }


def pce(d: dict) -> dict:
    rows = {r["code"]: r for r in d["rows"]}
    head, core = rows["DPCERG"], rows["DPCCRG"]
    latest = max(head["idx"])
    mom = lambda r, m: pct(r["idx"].get(m), r["idx"].get(ym_prev(m)))
    yoy = lambda r, m: pct(r["idx"].get(m), r["idx"].get(ym_prev(m, 12)))
    return {
        "latest": latest, "prelim": False, "fetched": d["fetched_at"],
        "figures": [
            {"k": "PCE MoM", "v": mom(head, latest), "unit": "%", "fmt": "f2", "note": f"YoY {yoy(head, latest):.1f}%"},
            {"k": "核心 MoM", "v": mom(core, latest), "unit": "%", "fmt": "f2", "note": f"YoY {yoy(core, latest):.1f}%"},
        ],
        "chart": {"label": "核心 PCE MoM %（虛線 0.20%）", "type": "bar", "ref": 0.2,
                  "points": [[m, mom(core, m)] for m in months_back(latest, 12)]},
    }


def retail(d: dict) -> dict:
    rows = {r["id"]: r for r in d["rows"]}

    def lv(rid: str) -> dict:  # derived rows (control group) = base minus parts
        r = rows[rid]
        if "levels" in r:
            return r["levels"]
        dv = r["derived"]
        base, parts = lv(dv["base"]), [lv(x) for x in dv["minus"]]
        return {m: base[m] - sum(p[m] for p in parts) for m in base if all(m in p for p in parts)}

    T, C = lv("TOTAL"), lv("CONTROL")
    latest = d.get("latest") or max(T)
    mom = lambda L, m: pct(L.get(m), L.get(ym_prev(m)))
    tm, cm = mom(T, latest), mom(C, latest)
    return {
        "latest": latest, "prelim": latest > d.get("latest_mrts", latest), "fetched": d["fetched_at"],
        "figures": [
            {"k": "零售銷售 MoM", "v": tm, "unit": "%", "fmt": "f2",
             "note": f"官方 {round(tm + 1e-9, 1):.1f}%" if tm is not None else ""},
            {"k": "控制組 MoM", "v": cm, "unit": "%", "fmt": "f2",
             "note": f"官方 {round(cm + 1e-9, 1):.1f}%" if cm is not None else ""},
            {"k": "YoY", "v": pct(T.get(latest), T.get(ym_prev(latest, 12))), "unit": "%", "fmt": "f1"},
        ],
        "chart": {"label": "控制組 MoM %", "type": "bar", "ref": 0,
                  "points": [[m, mom(C, m)] for m in months_back(latest, 12)]},
    }


def pce_spending(d: dict) -> dict:
    rows = {r["id"]: r["levels"] for r in d["rows"]}
    N, R = rows["DPCERC"]["nom"], rows["DPCERC"]["real"]
    G, S = rows["DGDSRC"]["real"], rows["DSERRC"]["real"]
    latest = d["latest"]
    mom = lambda L, m: pct(L.get(m), L.get(ym_prev(m)))
    yoy = lambda L: pct(L.get(latest), L.get(ym_prev(latest, 12)))
    return {
        "latest": latest, "prelim": False, "fetched": d["fetched_at"],
        "figures": [
            {"k": "實質 PCE MoM", "v": mom(R, latest), "unit": "%", "fmt": "f2",
             "note": f"商品 {mom(G, latest):+.2f}%　服務 {mom(S, latest):+.2f}%"},
            {"k": "名目 PCE MoM", "v": mom(N, latest), "unit": "%", "fmt": "f2", "note": f"YoY {yoy(N):.1f}%"},
            {"k": "實質 YoY", "v": yoy(R), "unit": "%", "fmt": "f1"},
        ],
        "chart": {"label": "實質 PCE MoM %", "type": "bar", "ref": 0,
                  "points": [[m, mom(R, m)] for m in months_back(latest, 12)]},
    }


def durable(d: dict) -> dict:
    rows = {r["id"]: r for r in d["rows"]}
    N, X, K = (rows[k]["levels"]["NO"] for k in ("DUR", "XT", "NXA"))
    latest = d.get("latest") or max(N)
    mom = lambda L, m: pct(L.get(m), L.get(ym_prev(m)))
    note = lambda v: f"官方 {round(v + 1e-9, 1):.1f}%" if v is not None else ""
    dm, xm, km = mom(N, latest), mom(X, latest), mom(K, latest)
    return {
        "latest": latest, "prelim": d.get("report") == "advance" or latest in d.get("adv_months", []),
        "fetched": d["fetched_at"],
        "figures": [
            {"k": "耐久財訂單 MoM", "v": dm, "unit": "%", "fmt": "f2", "note": note(dm)},
            {"k": "除運輸 MoM", "v": xm, "unit": "%", "fmt": "f2", "note": note(xm)},
            {"k": "核心資本財訂單 MoM", "v": km, "unit": "%", "fmt": "f2", "note": note(km)},
        ],
        "chart": {"label": "核心資本財新訂單 MoM %", "type": "bar", "ref": 0,
                  "points": [[m, mom(K, m)] for m in months_back(latest, 12)]},
    }


def q_prev(q: str, n: int = 1) -> str:
    y, k = int(q[:4]), int(q[-1]) - n
    while k <= 0:
        k += 4
        y -= 1
    return f"{y}Q{k}"


def gdp(d: dict) -> dict:
    rows = {r["id"]: r for r in d["rows"]}
    G, P = rows["GDP"]["pct"], rows["PDFP"]["pct"]
    latest = d.get("latest") or max(G)
    est = {"A": "初值", "S": "第二次估計", "T": "第三次估計"}.get(d.get("estimate"), "")
    now = d.get("gdpnow") or {}
    nv = (now.get("growth", {}).get("GDP") or [None])[-1]
    nd = (now.get("dates") or [""])[-1]
    return {
        "latest": latest, "prelim": d.get("estimate") in ("A", "S"), "fetched": d["fetched_at"],
        "figures": [
            {"k": "實質 GDP 季增年率", "v": G.get(latest), "unit": "%", "fmt": "f1", "note": est},
            {"k": "核心 GDP", "v": P.get(latest), "unit": "%", "fmt": "f1", "note": "對民間國內最終銷售"},
            {"k": f"GDPNow {now.get('quarter', '')}", "v": nv, "unit": "%", "fmt": "f1",
             "note": f"{nd} 更新" if nd else ""},
        ],
        "chart": {"label": "實質 GDP 季增年率 %", "type": "bar", "ref": 0,
                  "points": [[q, G.get(q)] for q in (q_prev(latest, i) for i in range(7, -1, -1))]},
    }


def claims(d: dict) -> dict:
    W, I, A = d["weeks"], d["initial"], d["avg4"]
    yr = next((i for i, w in enumerate(W) if w >= f"{int(W[-1][:4]) - 1}{W[-1][4:]}"), None)
    return {
        "latest": W[-1], "prelim": True, "fetched": d["fetched_at"],
        "figures": [
            {"k": "初領失業金", "v": I[-1] / 1000, "fmt": "k0",
             "note": f"前週 {I[-2] / 1000:,.0f}k（{(I[-1] - I[-2]) / 1000:+,.0f}k）"},
            {"k": "4 週平均", "v": A[-1] / 1000 if A[-1] else None, "fmt": "k2",
             "note": f"前週 {A[-2] / 1000:,.2f}k" if A[-2] else ""},
            {"k": "一年前同期 4 週平均", "v": A[yr] / 1000 if yr is not None and A[yr] else None, "fmt": "k2",
             "note": f"{W[yr].replace('-', '/')} 當週" if yr is not None else ""},
        ],
        "chart": {"label": "初領失業金人數（千人，季調）", "type": "lines", "unit": "k",
                  "x": W, "series": [
                      {"name": "每週", "values": [v / 1000 for v in I], "style": "thin"},
                      {"name": "4 週平均", "values": [v / 1000 if v else None for v in A], "style": "bold"},
                  ]},
    }


def networth(d: dict) -> dict:
    A = d["groups"]["all"]["quarters"]
    B = d["groups"]["bottom50"]
    latest = d["latest"]
    nw = lambda q: A[q]["NW"] / 1e6 if q in A else None
    b = B["quarters"][B["latest"]]
    return {
        "latest": latest, "prelim": False, "fetched": d["fetched_at"],
        "figures": [
            {"k": "家戶淨值", "v": nw(latest), "unit": "兆", "fmt": "f1", "prefix": True,
             "note": f"季 {pct(nw(latest), nw(q_prev(latest))):+.1f}%　年 {pct(nw(latest), nw(q_prev(latest, 4))):+.1f}%"},
            {"k": "負債／資產", "v": A[latest]["TL"] / A[latest]["TA"] * 100, "unit": "%", "fmt": "f1",
             "note": f"負債 {A[latest]['TL'] / 1e6:.1f} 兆"},
            {"k": "Bottom 50% 每戶淨值", "v": b["NW"] * 1e3 / b["HH"], "unit": "k", "fmt": "f1",
             "note": f"{B['latest']}（DFA）"},
        ],
        "chart": {"label": "全體家戶淨值（兆美元）", "type": "bar",
                  "points": [[q, nw(q)] for q in (q_prev(latest, i) for i in range(7, -1, -1))]},
    }


def usedcars(d: dict) -> dict:
    C, H = d["cpi"], d["manheim"]
    lc, lh = max(C), max(H)
    yoy = lambda s, m: pct(s.get(m), s.get(ym_prev(m, 12)))
    mom = lambda s, m: pct(s.get(m), s.get(ym_prev(m)))
    gap = lambda m: yoy(H, m) - yoy(C, m) if yoy(H, m) is not None and yoy(C, m) is not None else None
    return {
        "latest": lh, "prelim": False, "fetched": d["fetched_at"],
        "figures": [
            {"k": "Manheim YoY", "v": yoy(H, lh), "unit": "%", "fmt": "f1",
             "note": f"{lh.replace('-', '/')} 指數 {H[lh]:.1f}"},
            {"k": "CPI 二手車 YoY", "v": yoy(C, lc), "unit": "%", "fmt": "f1",
             "note": f"{lc.replace('-', '/')} MoM {mom(C, lc):+.2f}%"},
        ],
        "chart": {"label": "Manheim YoY − CPI 二手車 YoY（pp）", "type": "bar", "ref": 0,
                  "points": [[m, gap(m)] for m in months_back(lc, 12)]},
    }


def tsa(d: dict) -> dict:
    D, latest = d["daily"], d["latest"]
    y, m = latest[:4], latest[:7]
    mean = lambda ks: (lambda a: sum(a) / len(a) if a else None)([D[k] for k in ks if k in D])
    prior = lambda ks, yr: [yr + k[4:] for k in ks]

    def month_yoy(ym: str):  # a month in progress is compared with the same dates a year earlier
        ks = [k for k in D if k[:7] == ym]
        base = [k for k in D if k[:7] == ym_prev(ym, 12)] if ym != m else prior(ks, str(int(y) - 1))
        return pct(mean(ks), mean(base))

    ytd = [k for k in D if k[:4] == y]
    mtd = [k for k in ytd if k[:7] == m]
    end = dt.date.fromisoformat(latest)
    week = lambda off: mean([(end - dt.timedelta(off + i)).isoformat() for i in range(7)])
    a = mean(ytd)
    return {
        "latest": latest, "prelim": False, "fetched": d["fetched_at"],
        "figures": [
            {"k": "近 7 天日均", "v": week(0) / 1e4, "unit": "萬", "fmt": "f1",
             "note": f"YoY {pct(week(0), week(364)):+.1f}%（同星期）"},
            {"k": f"{int(m[5:])} 月日均", "v": mean(mtd) / 1e4, "unit": "萬", "fmt": "f1",
             "note": f"YoY {month_yoy(m):+.1f}%（同日期）"},
            {"k": f"{y} 年至今日均", "v": a / 1e4, "unit": "萬", "fmt": "f1",
             "note": f"YoY {pct(a, mean(prior(ytd, str(int(y) - 1)))):+.1f}%"},
        ],
        "chart": {"label": "每月日均人次 YoY %", "type": "bar", "ref": 0,
                  "points": [[x, month_yoy(x)] for x in months_back(m, 12)]},
    }


def i92(d: dict) -> dict:
    total = lambda f: {m: sum(v.values()) for m, v in d[f].items()}
    A, B = total("foreign_arr"), total("us_dep")
    latest = d["latest"]
    yoy = lambda s, m: pct(s.get(m), s.get(ym_prev(m, 12)))
    vs19 = lambda s: pct(s[latest], s.get("2019" + latest[4:]))
    n = int(latest[5:])
    ytd = lambda s, y: sum(s[f"{y}-{m:02d}"] for m in range(1, n + 1))
    y = int(latest[:4])
    return {
        "latest": latest, "prelim": False, "fetched": d["fetched_at"],
        "figures": [
            {"k": "外國人入境", "v": A[latest] / 1e4, "unit": "萬", "fmt": "f1",
             "note": f"YoY {yoy(A, latest):+.1f}%，vs 2019 {vs19(A):+.1f}%"},
            {"k": "美國人出國", "v": B[latest] / 1e4, "unit": "萬", "fmt": "f1",
             "note": f"YoY {yoy(B, latest):+.1f}%，vs 2019 {vs19(B):+.1f}%"},
            {"k": "入境今年至今 YoY", "v": pct(ytd(A, y), ytd(A, y - 1)), "unit": "%", "fmt": "f1",
             "note": f"出國 {pct(ytd(B, y), ytd(B, y - 1)):+.1f}%"},
        ],
        "chart": {"label": "外國人搭機入境 YoY %", "type": "bar", "ref": 0,
                  "points": [[m, yoy(A, m)] for m in months_back(latest, 12)]},
    }


KINDS = {"i92": i92, "tsa": tsa, "claims": claims, "nfp": nfp, "wages": wages, "jolts": jolts, "cpi": cpi, "ppi": ppi, "pce": pce,
         "retail": retail, "pce_spending": pce_spending, "durable": durable, "gdp": gdp, "networth": networth, "usedcars": usedcars}


def read_live_cards(path: Path) -> dict:
    """Cards of the published hub, keyed by skill, from its `const HUB = {...};`."""
    s = path.read_text(encoding="utf-8")
    i = s.find("const HUB = ")
    if i < 0:
        raise SystemExit(f"{path}: no `const HUB = ` found; is this the hub page?")
    hub, _ = json.JSONDecoder().raw_decode(s, i + len("const HUB = "))
    return {c["skill"]: c for c in (hub or {}).get("cards", []) if c.get("skill")}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="hub/macro_hub.html")
    ap.add_argument("--current", help="the live hub page (index.html downloaded with the Artifact tool); "
                    "a card whose live data is newer than the repo's keeps its live figures")
    ap.add_argument("--publish-out", help="also write a complete HTML document here, for publish_files "
                    "(the Artifact tool adds this wrapper itself; publish_files does not)")
    args = ap.parse_args()

    live = read_live_cards(Path(args.current)) if args.current else {}
    if not args.current:
        print("WARNING: no --current given; cards are built from repo data only and may roll back the live hub")

    cfg = json.loads((SKILL_DIR / "pages.json").read_text(encoding="utf-8"))
    cards = []
    kept = []
    for p in cfg["pages"]:
        path = ROOT / p["data"]
        card = {k: p[k] for k in ("group", "title", "url", "release", "desc", "skill")}
        if p.get("wide"):
            card["wide"] = True
        if p.get("daily"):  # latest is a single day, not a week
            card["daily"] = True
        if path.exists():
            card.update(KINDS[p["kind"]](json.loads(path.read_text(encoding="utf-8"))))
        else:
            print(f"WARNING: {path} not found; card shows the link only")
        old = live.get(p["skill"])
        repo_fetched = card.get("fetched")
        if old and (old.get("fetched") or "") > (repo_fetched or ""):
            # Live hub has newer data than this checkout: keep its figures, never roll back.
            for k in ("latest", "prelim", "fetched", "figures", "chart"):
                if k in old:
                    card[k] = old[k]
                else:
                    card.pop(k, None)
            kept.append(f"{p['title']}: live {old.get('latest')} ({old.get('fetched')}) "
                        f"newer than repo {p['data']} ({repo_fetched or 'missing'})")
        cards.append(card)
    for k in kept:
        print(f"WARNING: kept live card, repo data is older — {k}. Merge the newer data into main.")
    payload = json.dumps({"groups": cfg["groups"], "cards": cards}, ensure_ascii=False, separators=(",", ":"))
    html = (SKILL_DIR / "template.html").read_text(encoding="utf-8")
    html = html.replace("/*__HUB_DATA__*/null", payload.replace("</", "<\\/"))
    out = ROOT / args.out if not Path(args.out).is_absolute() else Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"Wrote {out}")
    if args.publish_out:
        Path(args.publish_out).write_text(WRAP + html + "\n</body></html>\n", encoding="utf-8")
        print(f"Wrote {args.publish_out} (complete document for publish_files)")
    for c in cards:
        print(f"  {c['title']:<16} {c.get('latest', 'n/a')}")


if __name__ == "__main__":
    main()
