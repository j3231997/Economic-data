---
name: us-networth
description: 收集聯準會 Z.1 金融帳的美國家戶資產負債表（B.101.h，只含家戶）與財富分配帳 DFA（Bottom 50%、Next 40% = 財富第 50–90 百分位），把資產（不動產、存款、貨幣市場基金、債券、股票、退休金、耐久消費財、其他）、負債（房貸、消費信貸、其他）、淨值、存款（全體再拆活存／定存儲蓄）整理成 2012 年起逐年、2019Q1 起逐季資料，產出可切換族群、年度／近 9 季、總額／每戶平均的堆疊長條圖與凍結窗格原始數據表的互動網頁。Use when the user asks to update or analyze US household net worth, household balance sheet, Z.1 / Financial Accounts, DFA wealth distribution, 家戶淨值, 家戶資產負債, 家戶財富, bottom 50% 財富.
---

# 美國家戶資產負債與淨值（Z.1 / DFA）

網址：https://claude.ai/artifact/ML8WYMsUywbk2CWTxoK5mr （發布時更新這個 artifact，不要建立新的）

## 資料來源（都不需要 API 金鑰）

- **全體家戶**：Z.1 B.101.h（Balance Sheet of Households，不含非營利組織）。從 Data Download Program 整包 `https://www.federalreserve.gov/releases/z1/data/FRB_Z1_csv.zip`（壓縮約 65 MB、解開 3.3 GB 長表，腳本邊解邊篩，不落地）取季底存量（百萬美元）。家戶專屬序列是部門碼 19（`FL19…`）；B.101.h 裡只屬於家戶的項目沿用 15 碼（不動產 `FL155035015`、耐久財 `FL155111005`、退休金 `FL153050005`、非公司企業股權 `FL152090205`、房貸 `FL153165105`、消費信貸 `FL153166000`）。代碼清單在 `fetch_networth.py` 的 `Z1`。
- **分群**：DFA `https://www.federalreserve.gov/releases/z1/dataviz/download/dfa-networth-levels-detail.csv`，取 `Bottom50` 與 `Next40`（財富第 50–90 百分位；使用者說的「10~50%」就是這組）。家戶數（每戶平均用）也來自 DFA；全體家戶數 = DFA 各組加總。
- DFA 比 Z.1 晚 2–3 週更新，所以全體最新季常比分群新一季；Z.1 新一季的全體家戶數暫用 DFA 最新一季（`hh_carried`，網頁頁尾會註明）。

## 項目對應

| 項目 | Z.1 B.101.h | DFA |
|---|---|---|
| 不動產 | FL155035015 | Real estate |
| 存款 | 活存 FL193020005 ＋ 定期與儲蓄 FL193030205 | Deposits（不能拆） |
| 貨幣市場基金 | FL193034005 | Money market fund shares |
| 債券 | FL194022005（= 美國政府與市政債 FL193061005 ＋ 公司與外國債 FL193063005） | Debt securities |
| └ 公債／機構與 GSE 債／市政債（估） | 家戶＋非營利（15 碼）的 FL153061105／FL153061705／FL153062005，按比例縮放到 FL193061005 | 無 |
| 股票 | FL193064005（股票＋共同基金＋避險／私募債基金）＋ FL152090205（非公司企業股權） | Corporate equities and mutual fund shares ＋ Miscellaneous other equity |
| 退休金 | FL153050005（含年金） | DC ＋ DB ＋ Annuities |
| 耐久消費財 | FL155111005 | Consumer durables |
| 其他資產 | 總資產減上列（壽險準備、放款資產、雜項） | 同（Life insurance reserves、Loans、Misc.） |
| 房貸 / 消費信貸 | FL153165105 / FL153166000 | Home mortgages / Consumer credit |
| 其他負債 | 總負債減上兩項 | 同 |

項目順序、合併方式是使用者 2026-12-12 決定的（股票含非公司企業股權、退休金不拆 DB/DC、耐久財放退休金後、壽險年金準備併其他、MMF 不放進存款圖）。

## 步驟

1. 抓資料（約 10 秒）：
   ```bash
   python3 .claude/skills/us-networth/scripts/fetch_networth.py
   ```
   寫到 `networth/data/networth.json`。終端印出各族群最新一季的資產、負債、淨值、存款、家戶數；`ERROR: Z.1 series not found` 表示 Fed 改了代碼，到 B.101.h 表找新代碼改 `Z1`。`WARNING ... assets - liabilities - net worth` 表示加總對不起來。
2. 產生網頁：
   ```bash
   python3 .claude/skills/us-networth/scripts/build_dashboard.py
   ```
   輸出 `networth/output/networth_dashboard.html`（完整 HTML，含 doctype）。
3. 發布：用 Artifact 的 publish_files 把這個檔案當 `index.html`，傳 slug `a4a28859-643a-487b-8dc1-c850fff607c9`（上面的網址）與目前版本。
4. 確認：全體家戶淨值要等於 Z.1 新聞稿 / B.101.h 的 Net worth。2026-12-12 驗證（2026Q3，12/10 公布）：資產 206.48 兆、負債 20.48 兆、淨值 186.00 兆、存款 14.17 兆；DFA 2026Q2 Bottom 50% 淨值 4.28 兆（6,762 萬戶）、Next 40% 53.43 兆（5,406 萬戶）。
5. 更新入口頁：執行 `macro-hub` skill，重建並發布「總經數據入口」（「家戶財富」分組，記得傳 `--current`），再 commit 推到 main（見 CLAUDE.md）。

## 網頁功能

- 最上方切換：族群（全體家戶／Bottom 50%／Next 40%）、期間（年度／季度近 9 季）、單位（兆美元／每戶平均千美元）。選擇與勾選狀態記在 localStorage。
- 年度：圖上只畫 2012、2019、目前年度的前三年（2023–2025）、目前（最新一季）；跳過的年份留虛線窄空格。年度值 = 各年 Q4 底存量。
- 5 張圖：資產、負債、淨值、存款（全體拆活存／定期與儲蓄；分群只有合計）、債券與貨幣市場基金（全體拆公債、機構與 GSE 債、市政債、公司與外國債＋MMF；分群只有債券合計＋MMF）。堆疊長條，上方標「勾選項目合計」與較前一根的變動；區塊高度夠的項目在長條內標數值。
- 資產、負債、存款的圖例是勾選框，另有「全選／全不選」；只畫勾選的項目，y 軸跟著勾選項目的合計自動調整，長條上方與拆解的合計也改成勾選合計。
- **變動拆解**（每張圖下方）：本期 vs 前一根長條，各項目的變動金額以左右發散長條表示（依絕對值排序），右側標金額與 pp（對合計變動率的貢獻，加總 = 長條上方的 %），最下方一句「主要來源」列出前兩大項目與占淨變動比重。淨值圖的拆解 = 各項資產變動 − 各項負債變動（負債增加以負值、淡色顯示）。
- 預設本期是最新一期；點任一根長條可改成拿那一根跟前一根比較（灰底標示），再點一次回到最新。
- 下方原始數據表：年度模式 2012 起每年＋最新一季、季度模式 2019Q1 起每季；表頭與項目欄凍結。

## 注意

- **債券細項是估算**：B.101.h 只公布家戶的「美國政府＋市政債」合計，公債／機構債／市政債的拆分只有「家戶＋非營利組織」（15 碼）。腳本用 15 碼的比例縮放到家戶合計（縮放係數 `BOND_SCALE` 約 0.95–0.99，終端會印出）。家戶部門是 Z.1 的剩餘項，直接持有的公司與外國債 2015Q4 起為 0（2012 年約 0.76 兆）；債券只算直接持有，債券基金在「股票」的共同基金裡，退休金間接持有的也不算。

- **活存／定存的斷層**：2020 年 4 月 Reg D 取消儲蓄存款每月提領 6 次限制，銀行把大量儲蓄存款改列支票存款，2020Q2 起「支票存款與現金」跳升、「定期與儲蓄存款」下降，是分類變動，不是行為改變。Z.1 的「定期與儲蓄存款」包含可隨時提領的儲蓄存款（MMDA），不等於純定存。
- Z.1 每季公布都會修正過去資料（尤其最近幾季與每年 9 月），所以每次都重抓整段。
- DFA 依 Z.1 總額分配，但更新較晚，所以同一季 DFA 加總和 Z.1 可能差 1% 左右（例如 2026Q2 DFA 合計淨值 185.7 兆 vs Z.1 187.3 兆）。
- 每戶平均是「總額 ÷ 家戶數」，族群成員每季會變動（排名重排），不是追蹤同一批家戶。
