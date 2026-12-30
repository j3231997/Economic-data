---
name: us-pce-spending
description: 收集美國 PCE 支出（個人消費支出，BEA NIPA Table 2.4.5U 名目、2.4.6U 實質連鎖美元）按產品分項的每月金額：商品（耐久財、非耐久財）與服務（住房水電、醫療、運輸、休閒、餐飲住宿、金融保險、其他），加上核心 PCE、BEA 控制組、核心服務，算出兩位小數 MoM、對總額的貢獻、3 個月平均、3 個月年化、3m/3m 年化、YoY 與前次公布的修正，產出可切換實質／名目、可展開/收合分項階層的互動網頁。Use when the user asks to update, collect, or analyze US consumer spending, real PCE, personal spending, personal outlays, PCE 支出, 個人消費支出, 實質消費. PCE 物價（通膨）用 us-pce。
---

# 美國 PCE 支出分項

網址：https://claude.ai/artifact/5UUr6WCDg7Y1CJwSoDVuok （更新時用這個網址，不要建立新的；slug `243acc23-e75a-41c3-9741-19f659868c07`）

資料來源（不需要 API 金鑰）：BEA NIPA 月資料平面檔 `https://apps.bea.gov/national/Release/TXT/NipaDataM.txt`，跟 `us-pce` 同一個檔案、同一天公布。單位都是百萬美元、季調年率。
- **名目**：Table 2.4.5U（`series.json` 的 `nom`），同層分項相加 = 母項。
- **實質**：Table 2.4.6U 2017 年連鎖美元（`real`），不能相加，所以占比一律用名目。
- **貢獻**：上月名目占比 × MoM。名目是精確值；實質是 BEA Table 2.8.2 的近似值（2026-11 商品 0.26、服務 0.08，與 BEA 相同）。
- **官方值**：Table 2.8.1 的一位小數實質 MoM（`real_mom`），抓資料時自動核對。
- `sign: -1`：「減：外國人在美支出」是服務的扣除項。`special`：斜體列，與分項重疊、不參與加總（核心 PCE、控制組、核心服務、能源、市場基礎核心 PCE）。控制組 `DCGPRC` 是 BEA 自己公布的序列，不是我們算的。

## 步驟

1. 抓資料（需要網路可連 `apps.bea.gov`）：
   ```bash
   python3 .claude/skills/us-pce-spending/scripts/fetch_pce_spending.py --start 2025-01 --out pce_spending/data/pce_spending.json
   ```
   - 寫到同一個檔案、不要先刪舊檔：BEA 檔案日期不同時，舊檔金額會存進 `prior`，網頁才有「MoM 修正 pp」。
   - `CHECK real MoM vs BEA Table 2.8.1` 要全部吻合（2026-11 驗證 575/575）；出現 `children fall short` 表示階層漏了項目。
   - `WARNING: no data for ...` 表示 BEA 改了代碼：下載 `https://apps.bea.gov/national/Release/TXT/SeriesRegister.txt`，用 `U20405:<行號>`、`U20406:<行號>` 找新代碼，改 `series.json`。
2. 產生網頁：
   ```bash
   python3 .claude/skills/us-pce-spending/scripts/build_dashboard.py --data pce_spending/data/pce_spending.json --out pce_spending/output/pce_spending_dashboard.html
   ```
3. 更新上面的網址（Artifact 工具，或 `publish_files` 以 `as: index.html` 傳到上面的 slug）。
4. 更新入口頁（見最後一節）。

## 分析時注意

- 新聞標題的「個人支出」（personal outlays／spending）通常指名目 PCE；看對 GDP 的貢獻要看實質。實質的 3m/3m 年化在季底月份約等於 GDP 報告的 PCE 季增年率（2026Q3：3.94 vs 3.9）。
- 零售銷售只涵蓋商品與外食、是名目值；PCE 另含約三分之二的服務。
- 每次公布都會修正前幾個月，每年 9 月左右有年度修正，所以一律重抓整段。
- MoM 上色中心：實質 0.20%、名目 0.40%，偏離 1.0 個百分點最深（template.html 的 `HEAT_CENTER`、`HEAT_FULL`）。

## 更新入口頁

這個網頁更新後，接著執行 `macro-hub` skill，重建並發布「總經數據入口」，讓入口頁的最新月份與重點數字同步。
