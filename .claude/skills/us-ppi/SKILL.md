---
name: us-ppi
description: 收集美國 PPI 最終需求（Final Demand）分項指數（商品：食品／能源／核心商品；服務：貿易、運輸倉儲、其他服務；營建；核心 PPI 與除食品能源貿易），加上 BEA 估 PCE 用的細項（醫療服務、投資組合管理、證券經紀、機票），用 3 位小數指數算出兩位小數 MoM，與官方一位小數、3 個月平均、3 個月年化、YoY、權重與對最終需求的貢獻並列，產出可展開/收合分項階層的互動網頁。Use when the user asks to update, collect, or analyze US PPI, producer prices, final demand, core PPI, PPI components for PCE, 美國 PPI 分項, 生產者物價.
---

# 美國 PPI 最終需求分項兩位小數 MoM

網址：https://claude.ai/artifact/7e3QB5na7K4jEdirgmMtnG （發布時更新這個網址，不要建立新的）

資料來源：BLS PPI（Final Demand-Intermediate Demand 體系）。
- **MoM**：季調指數 `WPS<code>`，(本月 ÷ 上月 − 1) × 100，取兩位小數。新聞稿只公布一位小數。
- **YoY**：未季調指數 `WPU<code>`（官方 12 個月變動用未季調值）。
- 分項階層照 PPI 新聞稿 Table 1：最終需求 → 商品（食品、能源、核心商品）／服務（貿易、運輸倉儲、其他服務）／營建；核心 PPI（FD49104，除食品能源）與除食品能源貿易（FD49116）是特殊列，固定排在最終需求下方。定義在 `series.json`，要增減分項改那個檔即可。
- `"pce": true` 的列是 BEA 拿來估 PCE 物價的細項商品指數：醫療服務（醫師、門診、住院、護理之家、居家照護）、投資組合管理、證券經紀、航空客運。它們涵蓋所有需求（不只最終需求），不能跟母項相加，新聞稿也沒有權重，所以權重與貢獻欄空白。醫療服務總指數（51）、投資組合管理（4021）、證券經紀（4011）BLS 沒有季調序列，MoM 用未季調值，網頁標 `NSA`。

## 步驟

1. 抓資料（需要網路可連 `api.bls.gov`）：
   ```bash
   python3 .claude/skills/us-ppi/scripts/fetch_ppi.py --start 2025-01 --out ppi/data/ppi.json
   ```
   - 約 44 條序列。有 `BLS_API_KEY` 環境變數時用 v2 API（1 次請求）；沒有則用 v1（2 次請求，免金鑰每天 25 次額度、共用 IP 容易用完）。額度滿了請使用者把金鑰設成環境變數，不要貼在對話裡。
   - `Series does not exist for WPS51 / WPS4021 / WPS4011` 是正常的（見上面 NSA）。
   - 終端最後列出最新月份各分項兩位小數 MoM。
2. 權重（每年一次）：權重是 PPI 新聞稿 Table 1（`https://www.bls.gov/news.release/ppi.t01.htm`）的 "Relative importance" 欄，標前一年 12 月（例如 Dec. 2025）。BLS 每年 2 月公布 1 月 PPI 時換新的 12 月權重，這時用 WebFetch 讀 Table 1，更新 `weights.json` 的 `as_of`、`release` 與各值。不要用 curl 抓 bls.gov 網頁（403）；BLS API 沒有權重。
   - `build_dashboard.py` 會把 12 月權重依相對價格變動推算到最新月的前一個月：RI_m = RI_12月 × (I_m ÷ I_12月) ÷ (FD_m ÷ FD_12月)（未季調），並印出「子項加總 ≈ 母項」的檢查（最終需求 = 商品 + 服務 + 營建）。
3. 產生網頁：
   ```bash
   python3 .claude/skills/us-ppi/scripts/build_dashboard.py --data ppi/data/ppi.json --out ppi/output/ppi_dashboard.html
   python3 .claude/skills/us-ppi/scripts/build_dashboard.py --artifact --out <scratchpad>/ppi_artifact.html
   ```
   用 Artifact 工具發布 `--artifact` 版本，更新上面的網址。
4. 確認：最終需求、核心、商品、服務等列的「官方 1 位」要跟新聞稿 Table 1 最右欄（季調月變動）一致。2026-11 已驗證全部一致（最終需求 −0.13 → −0.1、核心 0.44 → 0.4、服務 0.46 → 0.5、能源 −6.82 → −6.8、機票 2.73 → 2.7、證券經紀 3.51 → 3.5）。
5. 更新入口頁（見最後一節）。

## 網頁功能

- 與 us-cpi 同一套：展開至 L0–L4、MoM 兩位／官方一位／3 個月平均（幾何）／3 個月年化／YoY（NSA）／季調指數切換；MoM 以 0.20% 為中心紅藍上色（`HEAT_CENTER`、`HEAT_FULL`）；x.x5 進位邊界點狀底線；權重排序或新聞稿順序。
- 月份後面的 `p`：最近 4 個月是初值。PPI 公布 4 個月後才定案（季調因子每年 2 月另外修正 5 年），所以每次都重抓整段，不要只追加最新月。
- 貢獻 pp = 權重 × 最新月 MoM ÷ 100；商品 + 服務 + 營建的貢獻加總 ≈ 最終需求 MoM。

## 分析時注意

- 核心 PPI 有兩種口徑：除食品能源（FD49104，新聞稿標題常用）和除食品、能源、貿易服務（FD49116，貿易服務是批發零售毛利，波動大，市場常看這個）。
- 貿易服務是「毛利」不是售價：商品售價漲得比進貨成本慢時，貿易服務會跌，常和核心商品反向。
- 估 core PCE 時看 `PCE` 標記的細項（醫療、投資組合管理、機票），而不是 PPI 總指數；投資組合管理跟股價連動，常在股市大漲跌的下個月反映。

## 更新入口頁

這個網頁更新後，接著執行 `macro-hub` skill，重建並發布「總經數據入口」，讓入口頁的最新月份與重點數字同步。
