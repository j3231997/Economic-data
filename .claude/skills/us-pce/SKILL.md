---
name: us-pce
description: 收集美國 PCE 物價指數分項（BEA NIPA Table 2.4.4U 價格指數、2.4.5U 名目支出）：食品／能源／核心 PCE，核心再拆核心商品、住房（房租 + OER）、超級核心服務（除能源、住房：醫療、金融保險、餐飲住宿、運輸、休閒、其他服務等），加上市場基礎核心 PCE，用 3 位小數指數算出兩位小數 MoM，與官方一位小數、3 個月平均、3 個月年化、YoY、名目支出權重與貢獻並列，產出可展開/收合分項階層的互動網頁。Use when the user asks to update, collect, or analyze US PCE prices, PCE inflation, core PCE, supercore PCE, PCE deflator, 美國 PCE 物價, 核心 PCE.
---

# 美國 PCE 物價指數分項兩位小數 MoM

同一份 BEA 檔案、同一天公布的還有 PCE 支出（名目／實質金額），在 `us-pce-spending` skill；更新這個時也一起更新那個。

網址：https://claude.ai/artifact/D4dwwfjW72f6hn31rXagGS （發布時更新這個網址，不要建立新的）

資料來源（不需要 API 金鑰）：BEA NIPA 月資料平面檔 `https://apps.bea.gov/national/Release/TXT/NipaDataM.txt`（約 37 MB，格式「代碼, 期間, 值」）。HTTP `Last-Modified` 記成 BEA 檔案日期。
- **價格指數**：Table 2.4.4U（2017 = 100，季調，3 位小數）。MoM = (本月 ÷ 上月 − 1) × 100 取兩位小數；YoY 也用同一條（BEA 只公布季調值）。
- **權重**：Table 2.4.5U 同一行的名目支出（`series.json` 的 `nom`），權重 = 前一個月名目支出占 PCE 總額 %，每月自動算，不用手動維護。貢獻 pp = 權重 × MoM ÷ 100，是 BEA Fisher 貢獻的近似值，加總會跟母項差約 0.001。
- **官方值**：同檔案的 Table 2.8.7 `DPCERGM`（PCE）、`DPCCRGM`（核心）是 BEA 公布的一位小數 MoM，抓資料時一併存入 `official_mom` 並在終端比對。
- 階層定義在 `series.json`（照 CPI 網頁的拆法）：PCE → 食品（在家食品與飲料）／能源（汽油等能源商品、電力天然氣）／核心 PCE；核心之下三塊可直接相加：核心商品、住房（房租 + OER + 農舍、團體住宿）、超級核心服務。市場基礎核心 PCE（`DPCXRG`，排除設算價格）是 `special` 斜體列。
- **超級核心**：BEA 沒有公布，`build_dashboard.py` 用「除能源的服務（`IA000063`，hidden）− 住房（`DHSGRG`）」計算：g = (s_服務·g_服務 − s_住房·g_住房) ÷ (s_服務 − s_住房)，s 是前一個月名目占比，g 是未捨入 MoM，逐月連鎖成指數（首月 = 100）。底下 8 塊（醫療、運輸、休閒、餐飲住宿、金融保險、其他服務、水費、非營利機構）權重加總 = 超級核心。
- 核心商品的子項加總比核心商品少約 0.06（沒列出的「國外淨支出」）；住房的子項加總比住房少約 0.15（農舍租金、團體住宿沒列出）。

## 步驟

1. 抓資料（需要網路可連 `apps.bea.gov`）：
   ```bash
   python3 .claude/skills/us-pce/scripts/fetch_pce.py --start 2025-01 --out pce/data/pce.json
   ```
   - 只用 Python 標準函式庫。終端最後印出 `CHECK` 兩行（兩位小數 vs BEA 一位小數）和最新月份各分項 MoM。
   - `WARNING: no data for ...` 表示 BEA 改了序列代碼：下載 `https://apps.bea.gov/national/Release/TXT/SeriesRegister.txt`，用 `U20404:<行號>`（價格）、`U20405:<行號>`（名目）找新代碼，改 `series.json`。
2. 產生網頁：
   ```bash
   python3 .claude/skills/us-pce/scripts/build_dashboard.py --data pce/data/pce.json --out pce/output/pce_dashboard.html
   ```
   終端會印出權重檢查（子項加總 vs 母項，差距見上）。
3. 用 Artifact 工具發布 `pce/output/pce_dashboard.html`，更新上面的網址。
4. 確認：PCE 與核心的「官方 1 位」要等於 `CHECK` 印出的 BEA 值。2026-12 驗證：2024-01～2026-10 每個月兩位小數四捨五入後都等於 Table 2.8.7（2026-10 PCE 0.32 → 0.3、核心 0.29 → 0.3）。
5. 更新入口頁（見最後一節）。

## 網頁功能

- 與 us-cpi 同一套：展開至 L0–L5（預設 L3）、MoM 兩位／官方一位／3 個月平均（幾何）／3 個月年化／YoY／指數切換；MoM 以 0.20% 為中心紅藍上色；x.x5 進位邊界點狀底線；權重排序或 BEA 原順序。

## 分析時注意

- PCE 在 CPI、PPI 之後約兩週公布（BEA Personal Income and Outlays，通常每月最後一週），市場多半已用 CPI + PPI 的細項預估過。PCE 與 CPI 的主要差異：住房權重小很多（約 15% vs CPI 約 35%），醫療權重大（含雇主與政府代付，用 PPI 醫療細項估），還有 CPI 沒有的設算金融服務與投資組合管理（跟股價連動，PPI 的 portfolio management）。
- 每次公布都會修正前幾個月，每年 9 月左右的年度修正會改寫過去幾年，所以一律重抓整段，不要只追加最新月。
- 設算價格（設算金融服務、非營利機構）波動大又不是市場交易價格，看趨勢時可對照「市場基礎核心 PCE」。

## 更新入口頁

這個網頁更新後，接著執行 `macro-hub` skill，重建並發布「總經數據入口」，讓入口頁的最新月份與重點數字同步。
