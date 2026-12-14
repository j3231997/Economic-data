---
name: us-usedcars
description: 比較美國 CPI 二手車與卡車指數（BLS CUSR0000SETA02，季調，經 FRED）和 Manheim 批發二手車價值指數（Cox Automotive，季調，1997/1 = 100），2015 年起逐月，產出可自由調整起點與 Manheim 領先月數的互動網頁（兩條指數重設為 100、YoY、MoM、各領先月數的相關係數表、逐月數據）。Use when the user asks to update or analyze CPI used cars vs Manheim, used car prices, wholesale used vehicle prices, 二手車 CPI, Manheim 指數, 二手車價格.
---

# CPI 二手車 vs Manheim

網址：https://claude.ai/artifact/RL6W6FZXQprLZNEVFUvQ3h （slug `c505d994-d338-4f97-823c-b048e8761910`，發布時更新這個，不要建立新的）

## 資料來源

- **CPI 二手車與卡車**：`CUSR0000SETA02`（季調），從 FRED 的 `fredgraph.csv` 抓，不需要金鑰、沒有每日額度。FRED 失敗才改用 BLS v1 API（每天 25 次、共用 IP 常常被用完）。數值和 `cpi/data/cpi.json` 的 SETA02 季調一致（含 2025-10）。
- **Manheim Used Vehicle Value Index**：Cox Automotive 每月第 5 個工作日左右公布上月完整月份，並附 Excel（`DATA` 工作表：A 月份、B 季調指數、E 未季調美元金額）。2025 年底起改放在 coxautoinc.com（`/insights/manheim-used-vehicle-value-index-<month>-<year>-trends/`）；舊的 site.manheim.com 頁面停在 2025/11，不要用。月中另有 mid-month 讀數（前 15 天），不在 Excel 裡，不採用。

## 步驟

1. 抓資料：
   ```bash
   python3 .claude/skills/us-usedcars/scripts/fetch_usedcars.py
   ```
   - 寫到 `usedcars/data/usedcars.json`（`cpi`、`manheim` 為 `YYYY-MM → 指數`，另有 `latest_cpi`、`latest_manheim`、`fetched_at`、Excel 來源網址）。
   - 腳本會依今天往回找近 4 個月的月度文章，再掃 `/insights/` 列表，取第一個找到的 `*Manheim-Used-Vehicle-Value-Index.xlsx`。找不到時，到 coxautoinc.com 找最新那篇 “Manheim Used Vehicle Value Index: <Month> <Year> Trends”，把 Excel 網址用 `--manheim-xlsx` 傳進去。
   - 終端最後印出兩者最新月份、MoM、YoY。
2. 確認：Manheim 最新月份的指數與 MoM／YoY 要和 Cox 文章第一段一致（例如 2026-11：207.0、+0.1%、+0.8%）；CPI 二手車 MoM 要和 BLS CPI 新聞稿 Table 2 的 Used cars and trucks 一致（2026-11：−1.6%）。
3. 產生網頁：
   ```bash
   python3 .claude/skills/us-usedcars/scripts/build_page.py
   ```
   輸出 `usedcars/output/usedcars.html`（完整 HTML）。
4. 發布：用 `publish_files` 把 `usedcars/output/usedcars.html` 以 `as: index.html` 發布到上面的 slug（先 `get_artifact` 取得 `base_version`）。
5. 更新入口頁：執行 `macro-hub` skill，重建並發布「總經數據入口」（記得傳 `--current`）。卡片在「通膨」分組。
6. commit 並直接推到 main（見 CLAUDE.md）。

## 網頁功能

- 「起點」滑桿（2015/01 到最新月份往前 6 個月）：決定畫圖與算相關係數的期間，指數在起點重設為 100；標題、摘要、重點數字、圖表、相關係數表和逐月表都跟著變。
- 「Manheim 領先」滑桿（0–6 個月）：把 Manheim 往右移，看批發價領先零售價的效果。
- 相關係數表：水準、MoM、3 個月變動、YoY，各領先 0–6 個月（CPI 第 t 月配 Manheim 第 t−N 月）。
- 一般經驗是 Manheim 領先 CPI 二手車約 2 個月：2019 年起算，3 個月變動率在領先 2 個月時相關約 +0.83；但 2025 年起兩者一度反向。

## 時間差

- Manheim 某月的完整讀數在次月初（約 5 號）公布，CPI 在次月中旬公布，所以月初通常 Manheim 會比 CPI 多一個月。入口頁卡片的「最新」標 Manheim 的月份。
