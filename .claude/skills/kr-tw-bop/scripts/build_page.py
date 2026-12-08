#!/usr/bin/env python3
"""Build the KR/TW BOP + FX dashboard (HTML) and an Excel workbook from bop/data/bop.json.

Usage: python3 build_page.py --data bop/data/bop.json --out bop/output/kr_tw_bop.html --xlsx bop/output/kr_tw_bop.xlsx
"""
import argparse, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
ROWS = [("ca", "經常帳"), ("goods", "  商品貿易"), ("goods_x", "    出口"), ("goods_m", "    進口"), ("services", "  服務"),
        ("primary", "  初次所得"), ("secondary", "  二次所得"), ("ka", "資本帳"), ("fa", "金融帳（不含準備）"),
        ("di_net", "  直接投資淨額"), ("di_a", "    資產"), ("di_l", "    負債"), ("pi_net", "  證券投資淨額"),
        ("pi_a", "    資產"), ("pi_a_eq", "      股權和投資基金"), ("pi_a_eq_gov", "        政府（含國民年金）"), ("pi_a_eq_ofi", "        其他金融機構"), ("pi_a_eq_hh", "        非金融企業及家計"), ("pi_a_eq_bank", "        銀行"), ("pi_a_debt", "      債務證券"), ("pi_l", "    負債"),
        ("pi_l_eq", "      股權和投資基金"), ("pi_l_debt", "      債務證券"), ("deriv", "  衍生金融商品淨額"),
        ("oi_net", "  其他投資淨額"), ("oi_a", "    資產"), ("oi_l", "    負債"), ("eo", "誤差與遺漏"),
        ("reserves", "準備資產變動"), ("basic", "基本收支 = CA + KA − 直接投資淨額"), ("supply", "民間美元淨供給 = CA + KA − 金融帳")]


def derive(d):
    for c, cur in (("kr", "KRW"), ("tw", "TWD")):
        qs = list(d[c]["q"])
        fx = d["fx"][cur]
        for i, t in enumerate(qs):
            v = d[c]["q"][t]
            v["basic"] = round(v["ca"] + v["ka"] - v["di_net"], 2)
            v["supply"] = round(v["ca"] + v["ka"] - v["fa"], 2)
            v["fx_avg"], v["fx_end"] = fx[t]["avg"], fx[t]["end"]
            v["fx_chg"] = round((fx[qs[i - 1]]["avg"] / fx[t]["avg"] - 1) * 100, 2) if i else None


def write_xlsx(d, path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = Workbook()
    wb.remove(wb.active)
    for c, name, unit in (("kr", "韓國", "KRW/USD"), ("tw", "台灣", "TWD/USD")):
        ws = wb.create_sheet(name)
        qs = list(d[c]["q"])
        ws.append([f"{name} 國際收支主要項目（億美元，BPM6；金融帳正值 = 資產或負債增加，淨額正 = 淨流出）"])
        ws.append(["項目"] + [t + ("p" if d[c]["q"][t].get("flag") == "p" else "") for t in qs])
        for k, lab in ROWS:
            if any(k in d[c]["q"][t] for t in qs):
                ws.append([lab] + [d[c]["q"][t].get(k) for t in qs])
        ws.append([f"匯率季平均（{unit}）"] + [d[c]["q"][t]["fx_avg"] for t in qs])
        ws.append([f"匯率季底（{unit}）"] + [d[c]["q"][t]["fx_end"] for t in qs])
        ws.append(["匯率季平均變動 %（+ 為升值）"] + [d[c]["q"][t]["fx_chg"] for t in qs])
        ws.append([])
        ws.append(["來源：" + d[c]["source"] + "；匯率：" + d["fx"]["source"] + "；抓取 " + d["fetched_at"]])
        ws.column_dimensions["A"].width = 36
        ws["A1"].font = Font(bold=True)
        for cell in ws[2]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="EEEEE8")
        for row in ws.iter_rows(min_row=3, min_col=2):
            for cell in row:
                cell.number_format = "#,##0.00"
                cell.alignment = Alignment(horizontal="right")
        ws.freeze_panes = "B3"
    wb.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="bop/data/bop.json")
    ap.add_argument("--out", default="bop/output/kr_tw_bop.html")
    ap.add_argument("--xlsx", default="bop/output/kr_tw_bop.xlsx")
    a = ap.parse_args()
    d = json.load(open(a.data))
    tpl = open(os.path.join(HERE, "..", "template.html")).read()
    blob = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    open(a.out, "w").write(tpl.replace("__DATA__", blob))
    print("wrote", a.out)
    if a.xlsx:
        derive(d)
        write_xlsx(d, a.xlsx)
        print("wrote", a.xlsx)


if __name__ == "__main__":
    main()
