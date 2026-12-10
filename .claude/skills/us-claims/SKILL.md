---
name: us-claims
description: 收集美國每週初領失業金人數（Initial jobless claims，季調，DOL/ETA，經 FRED 的 ICSA）與 4 週平均（IC4WSA），2023 年起，顯示在「總經數據入口」勞動市場分組的寬版折線圖卡片（每週與 4 週平均兩條線，滑過看各週數值）。Use when the user asks to update or analyze US initial jobless claims, 初領失業金, 初請失業金, 失業救濟金申請, weekly claims.
---

# 美國初領失業金人數

沒有獨立網頁：資料畫在總經數據入口（https://claude.ai/artifact/9GhDBgXT3GNcX6XdjS8zh8 ）「勞動市場」裡的寬版卡片，卡片連結開 FRED 的 ICSA 序列。

## 步驟

1. 抓資料（每次重抓 2023-01-01 以來整段，春季季調因子修正會一起更新）：
   ```bash
   python3 .claude/skills/us-claims/scripts/fetch_claims.py
   ```
   寫到 `claims/data/claims.json`（`weeks` 為週六結束的週、`initial`、`avg4`，單位人）。
2. 確認：最新一週的初領人數與 4 週平均要跟 DOL 週四新聞稿（Unemployment Insurance Weekly Claims）一致。
3. 更新入口頁：執行 `macro-hub` skill，重建並發布「總經數據入口」（記得傳 `--current`）。

## 注意

- 每週四 8:30 ET 公布前一週（週六止）資料；最新一週是預估值（advance），下週會修正，所以卡片固定標 P。
- 4 週平均由 DOL 公布，不是自己算。
- 卡片數字：最新一週初領人數與週變化、4 週平均、一年前同期的 4 週平均。
