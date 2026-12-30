---
name: us-tsa
description: 收集美國 TSA 機場安檢口每日搭機通關人次（tsa.gov Checkpoint Travel Numbers），2019 年起逐日，產出一年一條線的互動網頁：每 7 天一個點、每月一個點兩張折線圖，年度可在上方勾選隱藏，可切換日均／合計，附年增率與數據表。Use when the user asks to update, collect, or analyze TSA checkpoint volumes, TSA throughput, US air travel demand, TSA 搭機人次, 通關人次, 安檢人次, 美國航空客運量.
---

# 美國 TSA 搭機通關人次

網址：https://claude.ai/artifact/GT3EwqDurJj3txizAroQfS （slug `7d1bcc73-91a1-44ea-badf-de2179cd6c91`，發布時更新這個，不要建立新的）

## 步驟

1. 抓資料（每次重抓 2019 年以來全部，官方修正會一起更新）：
   ```bash
   python3 .claude/skills/us-tsa/scripts/fetch_tsa.py
   ```
   寫到 `tsa/data/tsa.json`（`daily` 為 `YYYY-MM-DD → 人次`）和 `tsa/data/tsa_daily.csv`。終端印出最新 7 天、新增與修正天數、缺日。
2. 確認：沒有缺日警告；最新一天的數字和 https://www.tsa.gov/travel/passenger-volumes 第一列一致。
3. 產生網頁：
   ```bash
   python3 .claude/skills/us-tsa/scripts/build_page.py
   ```
   輸出 `tsa/output/tsa.html`（完整 HTML，可直接用瀏覽器開）。
4. 發布：用 `publish_files` 把 `tsa/output/tsa.html` 以 `as: index.html` 發布到上面的 slug（先 `get_artifact` 取得 `base_version`）。
5. 更新入口頁：執行 `macro-hub` skill，重建並發布「總經數據入口」（記得傳 `--current`）。卡片在「航空旅運」分組。
6. commit 並直接推到 main（見 CLAUDE.md）。

## 計算方式

- 每 7 天一點，兩種對齊方式，按鈕切換：
  - **星期對齊（預設）**：ISO 週次，週一到週日，第 N 週對第 N 週。只畫滿 7 天的週（2019 年第 1 週缺 2018/12/31，所以不畫）；2020、2026 年有第 53 週，沒有年增率。實測 2025、2026 年的年增率雜訊比日期對齊小（長週末假期多半固定在星期幾）。
  - **日期對齊**：從 1/1 起每 7 天一段，各年用相同日期對齊，全年 52 點。最後一段 12/24–12/31 有 8 天；閏年 2/29 併入 2/26–3/4。
- 年度預設勾選 2019 和 2025 年起，2020–2024 預設不勾；使用者的選擇存在瀏覽器。
- 預設是期間內的每日平均，可切換成合計。每月圖與日期對齊的 7 天圖，還沒結束的期間：日均模式畫空心點，合計模式不畫。
- 年增率一律用每日平均計算；還沒結束的期間和去年相同日期比較。
- 重點數字的「近 7 天」和「最新一日」跟 364 天前（同星期）比較。
- 未季調；感恩節、復活節在各年可能落在不同段，相鄰幾段的年增率會失真。

## 注意

- 主頁只放當年資料，過去各年在 `/passenger-volumes/YYYY`；當年的 `/YYYY` 會回 404，屬正常。年初換年時，若去年的頁面還沒出現，腳本會沿用已存的資料並印出警告，等頁面出現後再抓一次補齊。
- 顏色跟著年度固定：2019 灰色虛線（疫情前基準），2020–2027 用 8 個色票，2028 年起重複顏色並改點線。最新年度自動加粗。
