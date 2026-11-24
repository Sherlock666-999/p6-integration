# M1 GitHub 整合審查｜2026-11-24

- 原 Codex 審查分支：`codex/review-m1-2330-source-20261124`，`153c34b8ee2420e04b25c130f2a51a976d0e7d68`；保留原分支與原提交。
- 整合基線：`37686ed0d53492965ff5aa650cc2b7f8a6e4810c`，保留已合併 PR #4、#5、#6、#7、#8，以及 PR #7 對未來長期特徵的負向回歸測試。
- 僅選入 M1 差異及 11/24 本機自然鏈驗收報告；附錄與原始驗收時間是歷史證據，非本輪 GitHub 或當前本機運作證明。
- 審查修正：一般非唯讀舊 Provider 仍沿用原有 ORM/原路徑控制；新 M1 receipt/probe 必須使用核准的唯讀共用帳本，不得因缺帳本落入舊 transport。新 minute 非 probe 請求必須確認留存權限，只有 one-shot probe 可在未確認留存時進入。補三項隔離回歸測試；沒有擴張新 M1 歷史來源、取消授權檢查或新增真實出站。
- Codex 的本機 1265 passed/53 skipped 是原分支紀錄；整合版必須重新經 GitHub Python 3.10/3.12、前端檢查後才可宣告通過。
- 真實 probe 一次 HTTP 200、266 根完整分鐘 K，不代表資料留存已授權、自然盤中 PIT、成熟標籤或模型已解鎖。維持預設拒絕、research_only=true、servable=false。
- 本輪不改正式 MySQL、Windows 排程、共用配額檔、原 C0/C1 模型或本機 Codex 工作樹；不提交原始行情、API Key 或私有權限文件。

尚待獨立確認：CI、整合差異與使用條件；源資料留存權限、自然交易時段 receipt/PIT、十個交易日暖機、成熟標籤和凍結訓練計畫均不得因工程整合而視為已通過。
