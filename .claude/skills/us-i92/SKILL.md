---
name: us-i92
description: 收集美國 NTTO APIS／I-92 每月國際航空旅客：美國人搭機出國（分歐洲、墨西哥、加勒比海、中南美洲、亞洲、其他）與外國人搭機入境美國（分歐洲、加拿大、亞洲、其他），2019 年起，產出互動網頁：出國、入境各一部分，各有總人次一年一條線折線圖、各地區對年增率貢獻的堆疊長條圖、各地區一年一條線的小圖、數據表。Use when the user asks to update, collect, or analyze I-92 / APIS data, US outbound travel, inbound international visitors by air, NTTO air passenger data, 美國人出國人次, 外國人入境美國人次, 國際航空旅客.
---

# 美國國際航空旅客 I-92

網址：https://claude.ai/artifact/9fCZyQEVEiqet7zJMkj3i9 （slug `461e807a-e4e7-46c5-a1fa-1718c8c0691a`，發布時更新這個，不要建立新的）

## 步驟

1. 抓資料（每次重抓 2019 年以來全部，官方修正會一起更新）：
   ```bash
   python3 .claude/skills/us-i92/scripts/fetch_i92.py
   ```
   寫到 `i92/data/i92.json`：`us_dep`（美國人出境）、`foreign_arr`（外國人入境），`月份 → 地區代碼 → 人次`；`source_updated` 是官方更新日。印出最新月份、年增率、修正月份。出現 `CHECK FAILED` 就不要發布，先查原因。
2. 確認：在 https://www.trade.gov/us-international-air-travel-statistics-i-92-data 的監測頁，比對今年累計的 Foreign Arrivals（Originating）與 U.S. Citizen Departures（Originating）。2026 年 1–11 月為 50,164,204 與 68,007,102，和本資料一致。
3. 產生網頁：
   ```bash
   python3 .claude/skills/us-i92/scripts/build_page.py
   ```
   輸出 `i92/output/i92.html`（完整 HTML）。
4. 發布：用 `publish_files` 把 `i92/output/i92.html` 以 `as: index.html` 發布到上面的 slug（先 `get_artifact` 取得 `base_version`）。
5. 更新入口頁：執行 `macro-hub` skill，重建並發布「總經數據入口」（記得傳 `--current`）。卡片在「航空旅運」分組。
6. commit 並直接推到 main（見 CLAUDE.md）。

## 資料來源與定義

- 官方公開的 Power BI 監測頁（I-92/APIS International Air Passenger Monitor），腳本用該頁自己的公開 token 查彙總數，不需要金鑰。版面或資料模型改了就會失敗，要重新看監測頁的查詢。
- 篩選和監測頁預設一樣：U.S. Flag + Foreign Flag 航空公司，不含身分不明的通用航空；外國人 = 總人次 − 持美國證件人次。
- **地區是直飛航班的另一端機場，不是國籍、居住地或最終目的地**。要看旅客居住國，用 I-94（不同資料）。
- 官方 Excel（US-Outbound-to-World-Regions.xlsx）只有出境、更新較慢；各地區數字和本資料一致，只有 Canada (Air) 不同，因為它改用加拿大統計局。Excel 的 Grand Total 含陸路，不能直接比。
- 中南美洲 = 中美洲 + 南美洲。其他（出國）= 加拿大、中東、大洋洲、非洲；其他（入境）= 墨西哥、中南美洲、加勒比海、中東、大洋洲、非洲。都含極少數地區不明。

## 網頁設計

- 分兩部分：先美國人出國、再外國人入境，各自依序是總人次（一年一條線）、貢獻圖、各地區小圖、數據表；最上方的年度勾選同時控制所有一年一條線的圖。
- 分地區用兩種圖：貢獻堆疊長條（近 24 個月，加總等於總數年增率）回答「誰在拉動」；一年一條線的小圖回答「各地區和往年比如何」。不用單一堆疊圖，因為季節性太強、上層地區的變化看不出來。
- 各小圖縱軸刻度不同；年度顏色與 `us-tsa` 相同，預設勾 2019 和 2025 年起。
- 總人次圖縱軸固定放大：出國 300–900 萬、入境 350–650 萬（`template.html` 的 `ax`）；勾選到低於下限的年度（2020–2022）時自動改從 0 開始。
- 最上方標題用今年至今的年增率，2019 年比較放在副標。
- 數據表有兩張：最新月份與今年至今（人次、YoY、vs 2019、占比），以及最新年度的逐月年增率。
- 未季調；復活節落在 3 月或 4 月會讓這兩個月的年增率失真，要合併看。
