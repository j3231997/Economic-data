---
name: us-china-ag
description: 追蹤中國採購美國農產品的貿易協議達成率：黃豆每年 2,500 萬噸（行銷年度簽約、日曆年新簽約、日曆年裝運三種算法並列）與其他農產品每年 170 億美元（全年與按天數折算），用 USDA 每週出口銷售（ESR）、FGIS 港口檢驗、Census 海關出口（GATS）原始資料計算，產出互動網頁並更新「中國相關」文件的目錄。Use when the user asks to update, collect, or analyze China's US soybean / farm purchases, trade deal purchase commitments, USDA export sales to China, 中國買美國黃豆, 農產品採購達成率, 中美貿易協議達成率, 每週農產品出口銷售.
---

# 中國採購美國農產品達成率

網址：https://claude.ai/artifact/LkpCh8ETVWbseipkREDREk （slug `9ffbb4a6-0d8e-4858-84b8-2627ad41966d`，發布時更新這個，不要建立新的）

## 步驟

1. 抓資料（約 10 秒）：
   ```bash
   python3 .claude/skills/us-china-ag/scripts/fetch_china_ag.py
   ```
   寫到 `china_ag/data/`（`china_ag.json`、`esr_weekly.csv`、`census_monthly.csv`）。每週資料全部重抓；海關月資料只重抓最近 6 個月，`--full` 全部重抓（每年 6 月左右 Census 年度修正後做一次）。
2. 看終端輸出：
   - `week 舊 -> 新` 有沒有前進。沒前進代表 USDA 還沒公布，回報即可，不用重新發布。
   - 核對：2024 年農產品總額約 244 億、2025 年約 83 億美元（官方公布值）。
   - FGIS 和 ESR 的黃豆裝運量，同一截止週應該只差 1–2%（下一步會印出）。差很多先查原因，不要發布。
3. 產生網頁，並截圖或用瀏覽器確認沒有錯誤：
   ```bash
   python3 .claude/skills/us-china-ag/scripts/build_page.py
   ```
4. 發布：用 `publish_files` 把 `china_ag/output/china_ag.html` 以 `as: index.html` 發布到上面的 slug（先 `get_artifact` 取得 `base_version`）。
5. 更新「中國相關」文件（https://claude.ai/artifact/KDZBrYviQmgLrg3bVhEy9e ，Claude Docs）的「目錄」分頁：`中美貿易協議` 表格這一列的「現況一句話」和「最後更新」。直接改，不用建議模式；先讀該分頁取得目前的 block id。使用者指定放這裡，**不放總經數據入口**。
6. commit 並直接推到 main（見 CLAUDE.md）。
7. 回報：三種黃豆達成率、其他農產品達成率、最新一週淨購買量，和上次相比的變化。再搜尋一次新聞，補充資料截止日之後的 USDA 每日大額銷售（flash sales）和貿易商估計，註明不在本頁數字內；協議內容有變也要說。

## 公布時間（美東）

| 資料 | 時間 | 落後 |
|---|---|---|
| ESR 每週出口銷售 | 週四 8:30（遇假日順延） | 到前一週四 |
| FGIS 港口檢驗 | 週一 | 到前一週四，比 ESR 早 |
| Census 出口（GATS） | 每月初 | 約五週 |

## 計算方式

白宮沒有定義怎麼算（日曆年或行銷年度、簽約或裝運），所以並列，不要只報一個。承諾數字在 `pledges.json`，協議改變時改那裡。

- **行銷年度簽約**：Y 年承諾對應 Y/Y+1 行銷年度（9/1–8/31），已裝運＋未裝運。路透和多數市場報導用這個，標題數字也用這個。
- **日曆年新簽約**：各行銷年度簽約總額的變化量，不是把 `currentMYNetSales`＋`nextMYNetSales` 相加。9 月初換年度那週，同一筆會同時出現在舊年度的 next 和新年度的 current，相加會重複。
- **日曆年裝運**：FGIS 檢驗量。週四截止的一週算進天數較多的那一年（1/4 以後截止才算新年）。
- **協議以來總帳**：2025/10/30 起的淨購買，對 1,200 萬噸首批＋各年 2,500 萬噸。2026 年的日曆年購買有一部分是在補首批，這個算法不會重複計算。
- **其他農產品**：海關出口額扣掉黃豆。2026 年白宮寫「prorated」但沒給金額；「按天數折算」（5/17–12/31，約 107 億）是本頁自己的假設，引用時要講明。
- 農產品範圍用 USDA 的 WTO 定義（HS 1–24 扣水產，加棉花、生皮等），不含林產、水產。媒體的數字若含「相關產品」會較高。
- 「未知目的地」的黃豆訂單只列出，不計入中國。

## 注意

- API 用 `FAS_API_KEY` 環境變數，沒設就用公開的 `DEMO_KEY`，有流量限制；出現 429 就等一小時，或到 https://api.data.gov/signup/ 申請免費金鑰。
- GATS `/commodities` 的 `isAgCommodity` 旗標是反的（黃豆 false、觀賞魚 true），所以腳本自己列 HS 代碼。
- `esrqs.fas.usda.gov`（USDA 查詢網站）從雲端環境連不上，憑證驗證失敗；用 API，不要關掉憑證檢查。
- 換年：黃豆預設年度到 Y+1 年 9 月才換，其他農產品有新年度 1 月資料就換；兩個區塊各有年度按鈕。
