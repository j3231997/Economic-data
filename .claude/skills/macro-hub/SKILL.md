---
name: macro-hub
description: 重建並發布「總經數據入口」網頁：依勞動市場 / 通膨 / 零售與消費支出 / 耐久財 / GDP / 家戶財富 / 航空旅運分組列出各總經儀表板（NFP、時薪、JOLTS、初領失業金、CPI、PPI、PCE、CPI 二手車 vs Manheim、零售、PCE 支出、耐久財、GDP、家戶淨值、TSA 搭機通關人次、I-92 國際航空旅客）的連結、最新月份、重點數字與近 12 個月小圖。Use when the user asks to update or open the macro hub (總經入口、總經數據入口), after any us-nfp / us-wages / us-jolts / us-claims / us-cpi / us-ppi / us-pce / us-retail / us-pce-spending / us-durable-goods / us-gdp / us-networth / us-usedcars / us-tsa / us-i92 update, or when a new macro dashboard is added.
---

# 總經數據入口

網址：https://claude.ai/artifact/9GhDBgXT3GNcX6XdjS8zh8 （發布時傳這個 `url`，不要建立新的）

入口頁的卡片清單在 `pages.json`（分組、標題、網址、資料檔、公布時間、說明）；重點數字和小圖由 `scripts/build_hub.py` 從各儀表板的資料 JSON 讀出，所以入口頁永遠跟最近一次抓的資料一致。

## 步驟

1. 先更新要更新的指標（各自的 skill：抓資料、產生網頁、發布到原網址）。
2. 下載線上入口頁：用 Artifact 工具 `read` 上面的網址（不帶 path，算作看過最新版），再帶 `path="index.html"` 下載頁面檔，記下存檔路徑。
3. 重建入口頁，一定要傳 `--current`：
   ```bash
   python3 .claude/skills/macro-hub/scripts/build_hub.py --current <下載的 index.html> --out hub/macro_hub.html
   ```
   - 每張卡比較 repo 資料與線上卡片的 `fetched`，線上比較新就保留線上的數字並印出 `WARNING: kept live card`。看到這個警告代表 repo 的資料檔比網頁舊：照 CLAUDE.md 找出較新的資料（其他 `origin/claude/*` 分支）合併進 main。
   - 沒有傳 `--current` 時只用 repo 資料，會把線上較新的卡片蓋回舊值（2026-12-03 的 bug）。
4. 用 Artifact 工具發布 `hub/macro_hub.html`，傳上面的 `url` 更新同一個網址；被拒說有較新版本時，從步驟 2 重做。
   - **沒有 Artifact 工具、只有 claude-artifacts 工具時**：步驟 2 改用 `read_artifact` 讀入口頁並記下 `version`，再跑 `python3 .claude/skills/macro-hub/scripts/live_from_transcript.py <暫存>/live.html` 存成檔案；步驟 3 加 `--publish-out <暫存>/hub_index.html`；步驟 4 用 `publish_files` 把該檔以 `as: index.html` 發布到 slug `42fa0bd1-9b85-40a6-8e76-3c9df5d3b103`，`base_version` 用剛才的 `version`。
5. 把 `hub/macro_hub.html` 跟資料一起 commit，直接推到 main（見 CLAUDE.md）。

## 寬版卡片

`pages.json` 加 `"wide": true` 的卡片佔滿整列；extractor 回傳 `chart.type = "lines"`（`x` 週序列、`series` 多條線，`style` 為 `bold`／`thin`）會畫成有 y 軸、年份刻度、滑過讀數的大折線圖。初領失業金（us-claims）用這種卡片，沒有獨立網頁，`url` 指向 FRED。

逐日資料的卡片加 `"daily": true`（目前是 us-tsa），「最新」標籤才會只寫日期、不加「當週」。

## 新增一個總經儀表板

1. 在 `pages.json` 加一筆：`kind`、`group`（沒有的分組要加進 `groups`）、`title`、`skill`、`url`、`data`、`release`、`desc`。
2. 在 `build_hub.py` 加同名的 extractor 函式（回傳 `latest`、`prelim`、`fetched`、`figures`、`chart`），並登記到 `KINDS`。
3. 該指標的 SKILL.md 最後加一步「重建並發布總經數據入口（macro-hub）」。
4. 重建並發布入口頁。
