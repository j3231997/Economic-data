#!/usr/bin/env python3
"""Fetch quarterly balance-of-payments main items for Korea and Taiwan, plus KRW / TWD vs USD.

Sources
  Korea  : Bank of Korea ECOS Open API, table 301Y013 (BPM6), USD millions. Uses the public
           "sample" key (max 10 rows per call), so each series is fetched in 10-quarter chunks.
  Taiwan : CBC press release "XXX年第N季國際收支" attachment (附表-國際收支.xlsx), sheets 3 (current
           + capital account) and 4 (financial account + reserves), USD 100 millions (億美元).
           Portfolio-investment equity / debt split comes from the CBC "國際收支平衡表季報" PDF
           (Imf_bop.pdf, 國際收支細表 季資料, USD millions); quarters the PDF no longer covers are kept
           from the previous data file (or the seed in tw_pi_seed.json).
  FX     : FRED / Fed H.10 noon buying rates DEXKOUS (KRW per USD), DEXTAUS (TWD per USD); quarter
           average and last business day.

Output (all flows in 億美元 = USD 100 million, signs as published, BPM6):
  current / capital account: positive = surplus (credit for exports, income received)
  financial account items: positive = increase in assets / liabilities (net = assets - liabilities)
  reserves: positive = reserve assets increase

Usage: python3 fetch_bop.py --start 2023Q1 --out bop/data/bop.json
Requires network to ecos.bok.or.kr, www.cbc.gov.tw, fred.stlouisfed.org; pdftotext; openpyxl.
"""
import argparse, csv, io, json, os, re, subprocess, sys, tempfile, time, urllib.request
from collections import defaultdict
from datetime import datetime, timezone

UA = {"User-Agent": "Mozilla/5.0 (economic-data fetch script)"}
HERE = os.path.dirname(os.path.abspath(__file__))

# Korea ECOS 301Y013 item codes -> our keys
KR_ITEMS = {
    "ca": "000000", "goods": "100000", "goods_x": "110000", "goods_m": "120000",
    "services": "200000", "primary": "300000", "secondary": "400000",
    "ka": "BOPC00000000", "fa_incl_res": "BOPF00000000",
    "di_net": "BOPF10000000", "di_a": "BOPF11000000", "di_l": "BOPF12000000",
    "pi_net": "BOPF20000000", "pi_a": "BOPF21000000", "pi_a_eq": "BOPF21100000", "pi_a_debt": "BOPF21200000",
    # holder sector of foreign equity bought (central bank is always 0, left out)
    "pi_a_eq_gov": "BOPF21120000", "pi_a_eq_bank": "BOPF21130000", "pi_a_eq_ofi": "BOPF21141000", "pi_a_eq_hh": "BOPF21142000",
    "pi_l": "BOPF22000000", "pi_l_eq": "BOPF22100000", "pi_l_debt": "BOPF22200000",
    "deriv": "BOPF33000000", "oi_net": "BOPF40000000", "oi_a": "BOPF41000000", "oi_l": "BOPF42000000",
    "reserves": "BOPF50000000", "eo": "BOPO00000000",
}


def get(url, binary=False, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=90) as r:
                b = r.read()
            return b if binary else b.decode("utf-8", "replace")
        except Exception as e:  # noqa
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def qrange(start, end):
    y, q = int(start[:4]), int(start[-1])
    out = []
    while f"{y}Q{q}" <= end:
        out.append(f"{y}Q{q}")
        q += 1
        if q == 5:
            y, q = y + 1, 1
    return out


# ---------------------------------------------------------------- Korea
def fetch_korea(start, end):
    qs = qrange(start, end)
    chunks = [qs[i:i + 10] for i in range(0, len(qs), 10)]
    out = defaultdict(dict)
    for key, code in KR_ITEMS.items():
        for ch in chunks:
            url = f"https://ecos.bok.or.kr/api/StatisticSearch/sample/json/kr/1/10/301Y013/Q/{ch[0]}/{ch[-1]}/{code}"
            for i in range(4):
                d = json.loads(get(url))
                if "StatisticSearch" in d:
                    break
                time.sleep(3)
            for r in d.get("StatisticSearch", {}).get("row", []):
                out[r["TIME"]][key] = round(float(r["DATA_VALUE"]) / 100, 2)  # USD mn -> 億美元
    q = {t: v for t, v in out.items() if len(v) == len(KR_ITEMS)}
    for t, v in q.items():
        v["fa"] = round(v["fa_incl_res"] - v["reserves"], 2)  # FA excluding reserves, CBC-style
    return q


# ---------------------------------------------------------------- Taiwan
def roc_q(year, q):
    return f"{int(year) + 1911}Q{int(q)}"


def find_tw_release():
    html = get("https://www.cbc.gov.tw/tw/lp-302-1-1-60.html")
    m = re.search(r'href="(/tw/cp-302-[^"]+)"[^>]*title="(\d+年第\d季國際收支)"', html)
    if not m:
        sys.exit("cannot find latest 國際收支 press release on CBC news list")
    page = "https://www.cbc.gov.tw" + m.group(1)
    h = get(page)
    x = re.search(r'href="([^"]*dl-[^"]*)"[^>]*title="([^"]*國際收支\.xlsx)"', h)
    if not x:
        sys.exit("press release has no 附表-國際收支.xlsx: " + page)
    return m.group(2), page, x.group(1)


def parse_tw_xlsx(blob):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(blob), data_only=True)
    ws3, ws4 = wb.worksheets[2], wb.worksheets[3]

    def quarter_rows(ws, ncol):
        year, out = None, {}
        for r in ws.iter_rows(values_only=True):
            a, b, c = (str(x).strip() if x is not None else "" for x in r[:3])
            if b == "／" and a.isdigit():          # sheet 3 layout: 112 ／ 1r
                year, ql = a, c
            elif b == "／" and re.match(r"\d+", a):
                year, ql = re.match(r"\d+", a).group(), c
            elif a == "" and b == "" and re.match(r"^[1-4][rp]?$", c) and year:
                ql = c
            elif a == "／" and False:
                pass
            else:
                ql = None
            if ql:
                vals = [v for v in r[3:3 + ncol]]
                out[roc_q(year, ql[0])] = (vals, ql[1:] or "")
        return out

    # sheet 4 is laid out differently: year cell may hold '115', then '／', then quarter in col 2;
    # later quarters have the quarter label in column 0. Handle generically:
    def quarter_rows4(ws):
        year, out = None, {}
        for r in ws.iter_rows(values_only=True):
            cells = [x for x in r if x not in (None, "", " ")]
            if not cells:
                continue
            s0 = str(cells[0]).strip()
            if len(cells) >= 3 and str(cells[1]).strip() == "／" and s0.isdigit():
                year, ql, vals = s0, str(cells[2]).strip(), cells[3:]
            elif re.match(r"^[1-4][rp]?$", s0) and year:
                ql, vals = s0, cells[1:]
            else:
                continue
            if len(vals) >= 12 and all(isinstance(v, (int, float)) for v in vals[:12]):
                out[roc_q(year, ql[0])] = (vals[:12], ql[1:])
        return out

    s3 = quarter_rows(ws3, 8)
    s4 = quarter_rows4(ws4)
    q = {}
    for t, (v, flag) in s3.items():
        if t not in s4 or not all(isinstance(x, (int, float)) for x in v):
            continue
        f = s4[t][0]
        ca, goods, gx, gm, serv, prim, sec, ka = v
        fa, di_net, di_a, di_l, pi_net, pi_a, pi_l, deriv, oi_net, oi_a, oi_l, res = f
        rec = dict(ca=ca, goods=goods, goods_x=gx, goods_m=gm, services=serv, primary=prim, secondary=sec,
                   ka=ka, fa=fa, di_net=di_net, di_a=di_a, di_l=di_l, pi_net=pi_net, pi_a=pi_a, pi_l=pi_l,
                   deriv=deriv, oi_net=oi_net, oi_a=oi_a, oi_l=oi_l, reserves=res, flag=flag or s4[t][1])
        # CBC identity: CA + KA - FA + E&O = reserves
        rec["eo"] = round(res - ca - ka + fa, 2)
        rec["fa_incl_res"] = round(fa + res, 2)
        q[t] = rec
    return q


NUM = re.compile(r"(?<![\w.])(-?\d{1,3}(?:,\d{3})*|－)(?![\w.])")


def nums(line):
    toks = NUM.findall(line.split("....")[0] if re.match(r"^\s*-?\d", line) else line)
    return [0.0 if t == "－" else float(t.replace(",", "")) for t in toks]


def parse_tw_pdf(blob):
    """Portfolio investment equity / debt split from the quarterly standard presentation."""
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "bop.pdf")
        open(p, "wb").write(blob)
        txt = subprocess.run(["pdftotext", "-layout", p, "-"], capture_output=True, text=True, check=True).stdout
    lines = txt.split("\n")
    out = {}
    anchors = [i for i, l in enumerate(lines) if re.match(r"^\s*(金融帳3\.|\s*[\d,\s-]+Financial account3\.)", l)
               or ("Financial account3" in l and re.match(r"^\s*-?\d", l)) or l.strip().startswith("金融帳3")]
    for a in anchors:
        # quarter header: nearest previous line with >=6 'Q' tokens; year line just above
        h = next((i for i in range(a, max(a - 15, 0), -1) if len(re.findall(r"Q[1-4]", lines[i])) >= 6), None)
        if h is None:  # annual table
            continue
        y = next(i for i in range(h - 1, max(h - 6, 0), -1) if re.search(r"20\d\d", lines[i]))
        qtoks = [(m.start(), m.group(1)) for m in re.finditer(r"Q([1-4])[rp]?(?!~)", lines[h])]
        ytoks = [(m.start(), int(m.group())) for m in re.finditer(r"20\d\d", lines[y])]
        y0 = ytoks[0][1]
        # first quarter column belongs to the first year (years are centred over their quarters)
        seq, yy, prev = [], y0, None
        for _, qn in qtoks:
            qn = int(qn)
            if prev is not None and qn <= prev:
                yy += 1
            seq.append(f"{yy}Q{qn}")
            prev = qn
        english = not lines[a].strip().startswith("金融帳")
        labels = (["Portfolio investment", "Net acquisition of financial assets", "Equity and investment fund shares",
                   "Debt securities", "Net incurrence of liabilities", "Equity and investment fund shares",
                   "Debt securities"] if english else
                  ["證券投資", "資產", "股權和投資基金", "債務證券", "負債", "股權和投資基金", "債務證券"])
        keys = ["pi_net", "pi_a", "pi_a_eq", "pi_a_debt", "pi_l", "pi_l_eq", "pi_l_debt"]
        i, vals = a + 1, {}
        for lab, key in zip(labels, keys):
            while i < len(lines):
                text = re.sub(r"[\d,\-－.\s]", "", lines[i]) if english else lines[i].strip()
                lab_ok = (lab.replace(" ", "") in text.replace(" ", "")) if english else text.startswith(lab + "..")
                if lab_ok:
                    break
                i += 1
            ln = lines[i]
            v = nums(ln) if english else []
            j = i
            while len(v) < len(seq):
                j += 1
                v = nums(lines[j]) if re.match(r"^[\s\d,\-－]+$", lines[j]) and lines[j].strip() else []
                if j - i > 3:
                    break
            vals[key] = v[:len(seq)]
            i += 1
        if all(len(v) == len(seq) for v in vals.values()):
            for k_i, t in enumerate(seq):
                out[t] = {k: round(vals[k][k_i] / 100, 2) for k in keys}  # USD mn -> 億美元
    return out


def fetch_taiwan(prev, start):
    title, page, xurl = find_tw_release()
    print(f"TW release: {title} {page}", file=sys.stderr)
    q = {t: v for t, v in parse_tw_xlsx(get(xurl, binary=True)).items() if t >= start}
    pdf = get("https://www.cbc.gov.tw/tw/dl-214671-1ee33d23a88c465c8edeb477fe6e43ca.html", binary=True)
    split = parse_tw_pdf(pdf)
    seed = json.load(open(os.path.join(HERE, "tw_pi_seed.json")))["quarters"]
    old = (prev or {}).get("tw", {}).get("q", {})
    for t, rec in q.items():
        s = split.get(t)
        src = "pdf"
        if s and abs(s["pi_l"] - rec["pi_l"]) < 0.06 and abs(s["pi_a"] - rec["pi_a"]) < 0.06:
            pass
        elif t in old and "pi_l_eq" in old[t]:
            s, src = old[t], "prev"
        elif t in seed:
            s, src = seed[t], "seed"
        else:
            print(f"WARNING TW {t}: no portfolio equity/debt split", file=sys.stderr)
            continue
        # keep the split consistent with the latest totals: debt = total - equity
        rec["pi_a_eq"] = s["pi_a_eq"]; rec["pi_a_debt"] = round(rec["pi_a"] - s["pi_a_eq"], 2)
        rec["pi_l_debt"] = s["pi_l_debt"]; rec["pi_l_eq"] = round(rec["pi_l"] - s["pi_l_debt"], 2)
        rec["split_src"] = src
    return q, {"release": title, "page": page, "xlsx": xurl}


# ---------------------------------------------------------------- FX
def fetch_fx(series, start):
    y = int(start[:4])
    txt = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}&cosd={y}-01-01")
    q = defaultdict(list)
    for r in csv.DictReader(io.StringIO(txt)):
        v = r[series]
        if v and v != ".":
            d = r["observation_date"]
            q[f"{d[:4]}Q{(int(d[5:7]) - 1) // 3 + 1}"].append((d, float(v)))
    out = {}
    for t, obs in q.items():
        out[t] = {"avg": round(sum(v for _, v in obs) / len(obs), 3), "end": obs[-1][1], "last_date": obs[-1][0],
                  "n": len(obs)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2023Q1")
    ap.add_argument("--out", default="bop/data/bop.json")
    a = ap.parse_args()
    prev = json.load(open(a.out)) if os.path.exists(a.out) else None
    now = datetime.now(timezone.utc)
    end = f"{now.year}Q4"
    kr = fetch_korea(a.start, end)
    tw, twmeta = fetch_taiwan(prev, a.start)
    fx = {"KRW": fetch_fx("DEXKOUS", a.start), "TWD": fetch_fx("DEXTAUS", a.start)}
    data = {
        "fetched_at": now.isoformat(timespec="seconds"),
        "unit": "億美元 (USD 100 mn)",
        "start": a.start,
        "kr": {"latest": max(kr), "source": "Bank of Korea ECOS 301Y013 (BPM6)", "q": dict(sorted(kr.items()))},
        "tw": {"latest": max(tw), "source": "中央銀行 國際收支新聞稿附表 + 國際收支平衡表季報", **twmeta,
               "q": dict(sorted(tw.items()))},
        "fx": {"source": "FRED (Fed H.10 noon buying rates): DEXKOUS, DEXTAUS", **fx},
    }
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump(data, open(a.out, "w"), ensure_ascii=False, indent=1)
    for c in ("kr", "tw"):
        L = data[c]["latest"]; v = data[c]["q"][L]
        print(f"{c.upper()} latest {L}: CA {v['ca']:.1f}  goods {v['goods']:.1f}  FA(ex res) {v['fa']:.1f}  "
              f"PI liab {v['pi_l']:.1f} (eq {v.get('pi_l_eq', float('nan')):.1f})  reserves {v['reserves']:.1f}  E&O {v['eo']:.1f}")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
