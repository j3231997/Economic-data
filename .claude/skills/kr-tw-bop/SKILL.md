---
name: kr-tw-bop
description: 收集韓國（BOK ECOS）與台灣（中央銀行）按季的國際收支主要項目（經常帳、商品／服務／所得、直接投資、證券投資含股權／債務與資產／負債、衍生、其他投資、準備資產、誤差與遺漏），搭配韓元、新台幣兌美元季平均與季底匯率，算出基本收支、民間美元淨供給、匯率季變動與各項目對匯率的相關係數，產出可切換國家的資金供需圖、匯率圖、可展開明細表的互動網頁與 Excel。Use when the user asks to update, collect, or analyze Korea / Taiwan balance of payments, current account, capital flows vs KRW / TWD, 韓國國際收支, 台灣國際收支, 經常帳, 金融帳, 外資匯出入, 韓元, 新台幣匯率.
---

# 韓國、台灣國際收支與匯率（按季）

原則：抓大放小，只留看匯率時有用的大項。單位一律 **億美元**（USD 100 mn），正負號照兩國央行 BPM6。

資料來源（都不需要金鑰）：
- **韓國**：BOK ECOS Open API 表 `301Y013`（국제수지 BPM6，百萬美元），用公開的 `sample` 金鑰，每次最多 10 筆，所以腳本按 10 季分段抓。品項代碼在 `fetch_bop.py` 的 `KR_ITEMS`。BOK 的「금융계정」含準備資產，腳本另算 `fa` = 금융계정 − 준비자산，與台灣口徑一致；原值留在 `fa_incl_res`。
- **台灣**：
  - 中央銀行新聞稿「XXX年第N季國際收支」的附件 `附表-國際收支.xlsx`：表 3（經常帳、資本帳，從 111Q4 起每季）與表 4（金融帳、準備資產）。腳本從 `https://www.cbc.gov.tw/tw/lp-302-1-1-60.html` 找最新一則。
  - 證券投資的股權／債務拆分：中央銀行《國際收支平衡表季報》PDF（`dl-214671-...` 固定連結，`Imf_bop.pdf`）的「國際收支細表（季資料）」，只涵蓋最近 13 季；更早的季別沿用上一版 `bop.json`，再沒有就用 `scripts/tw_pi_seed.json`（112Q1、112Q2 取自當時新聞稿附表）。腳本保留「資產股權」和「負債債務」，另一半用最新總額相減，加總一定等於最新總額。
  - 誤差與遺漏 = 準備資產 − 經常帳 − 資本帳 + 金融帳（附表 4 沒有直接列）。
- **匯率**：FRED（Fed H.10 紐約中午買入價）`DEXKOUS`、`DEXTAUS`，取季平均與季底。與 BOK 的매매기준율季平均差距在幾韓元以內。

## 步驟

1. 抓資料（需要可連 `ecos.bok.or.kr`、`www.cbc.gov.tw`、`fred.stlouisfed.org`，並需要 `pdftotext`、`openpyxl`）：
   ```bash
   python3 .claude/skills/kr-tw-bop/scripts/fetch_bop.py --start 2023Q1 --out bop/data/bop.json
   ```
   終端會印出兩國最新一季的經常帳、金融帳、外資買賣股票、準備資產。ECOS 偶爾回 SSL 錯誤，腳本會重試。
   - `WARNING TW ...: no portfolio equity/debt split` 表示 PDF 找不到該季、也沒有舊值，去當季新聞稿附表 1 抄股權／債務，加進 `tw_pi_seed.json`。
2. 產生網頁與 Excel：
   ```bash
   python3 .claude/skills/kr-tw-bop/scripts/build_page.py --data bop/data/bop.json --out bop/output/kr_tw_bop.html --xlsx bop/output/kr_tw_bop.xlsx
   ```
3. 發布：用 `publish_files` 把 `bop/output/kr_tw_bop.html` 當 `index.html` 更新同一個網址 https://claude.ai/artifact/Sqa5JBznvkZ5ZhRCzSPzQ2 （slug `d13c8cd2-3b62-42c1-b420-8216e9e9719b`），不要建立新的。
4. 確認：
   - 韓國：經常帳 + 資本帳 − 금융계정 + 오차및누락 = 0。
   - 台灣：最新一季的數字要跟新聞稿附表 1 一致（2026Q3 驗證：經常帳 687.85、金融帳 622.10、證券投資負債 −56.62，其中股權 −106.39、準備資產 30.95、誤差與遺漏 −34.78）。
   - 兩國的頁首文字（`template.html` 的 lede）是依 2026Q3 的情況寫的，新一季若情況改變（例如順差縮小或本幣大升）要改寫。

## 公布時間

- 韓國：每月初公布前月國際收支（約 5–6 週落後），季資料隨季末月份一起出來。
- 台灣：每季結束後約 50 天（2、5、8、11 月中下旬）公布新聞稿；《國際收支平衡表季報》同時更新。

## 分析時注意

- **金融帳正 = 資金淨流出**。資產正 = 本國買外國資產；負債正 = 外資流入。圖上為了直覺，把金融帳各項反號（流入為正），加總正好等於準備資產變動。
- **民間美元淨供給** = 經常帳 + 資本帳 − 金融帳（不含準備）= 準備資產變動 − 誤差與遺漏。這段是外匯市場上真正要被消化的美元；央行沒買（準備資產沒增加）而這段為正，本幣通常要升。
- 台灣的「其他投資：資產」大，多半是銀行與企業把美元存在國外、貿易信用；壽險業買海外債在證券投資資產的債務證券。韓國散戶買美股在證券投資資產的股權。
- 相關係數只有 15 季，當線索就好。季平均匯率會把季內的大波動抹平，配合季底值一起看。
- 經常帳、金融帳都有修正（r），每次重抓整段，不要只追加最新一季。

## 更新入口頁

這個網頁更新後，接著執行 `macro-hub` skill，重建並發布「總經數據入口」（前提是這頁已加進入口頁的 `pages.json`）。
