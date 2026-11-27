# 本機首頁的「測試紀錄」

首頁「總覽」的研究狀態區下方新增獨立的工程測試區。顯示此儲存庫最近 8 次 GitHub Actions 工作流程，包括名稱、狀態、分支、提交版本、台灣時間和原始執行連結。工程測試通過不代表模型獲利，與「本機隔離測試」分開顯示。沒有新的執行紀錄時不會造資料。

## 只在本機選擇啟用

1. 只在直接存取的 loopback 網站（例如 `http://127.0.0.1:8125/`）使用。不要對 LAN、反向代理、公開主機或轉接服務啟用。
2. 使用者在 GitHub 建立只選定 `Sherlock666-999/p6-integration`，且只允許 **Actions: Read** 的 fine-grained token。在 Windows 本機受保護且未追蹤的 `.env` 或網站程序環境設定 `LOCAL_CI_STATUS_ENABLED=1` 和 `LOCAL_CI_STATUS_TOKEN`。不要把 token 貼到聊天、命令參數、截圖、日誌或提交。網站程序需要讀到設定，既有服務重啟應排在市場觀測驗收之外。
3. 開啟首頁「總覽」並捲到「測試紀錄」。首輪應顯示最近查核時間；核對一筆真實執行的分支、狀態與 GitHub Actions 原始連結。面板只在頁面可見時每約 90 秒重新查詢；每個伺服器程序共用短期快取，不新增 Windows 工作排程，不發動任何測試。
4. 無設定、API 無法取得或資料過期時有明確標籤。GitHub 暫時故障時，最多顯示一小時內的上次成功快照並標註舊資料。若只想手動查看，保留預設關閉，使用區塊內的 GitHub Actions 連結。

停用：移除憑證、設定 `LOCAL_CI_STATUS_ENABLED=0`，於安全時段依既有流程重啟網站。此功能不接觸 MySQL、行情提供者、模型、交易或原有排程。


## 把後續 Windows 隔離測試顯示在首頁

在 8125 使用的同一份專案工作樹根目錄，用已安裝 `requirements-test.txt` 的 Python 啟動：

```powershell
python -m ops.run_local_tests --scope frontend
# 完整 Python 回歸
python -m ops.run_local_tests
# Node.js 前端：兩個語法檢查和兩個模擬回歸腳本
python -m ops.run_local_tests --scope javascript
```

另有 Python 3.10／3.12 時，分別使用對應環境的 Python 執行。指令先套用隔離測試環境、不載入正式 `.env`、停用正式來源及 MySQL 整合測試、使用新的臨時測試目錄。它不會啟動網站或改工作排程。結束碼沿用 pytest，不會因為記錄成功而把測試失敗當成成功。

「本機隔離測試」每次顯示最多 8 筆，包括範圍、狀態、Python 或 Node.js 版本、Git 版本、是否有未提交改動與測試數；不需要 GitHub token。持續一小時未完成的紀錄標成「未回報完成」，不把電腦關閉或程序中止當成通過。JavaScript 範圍需在 PATH 安裝 Node.js（CI 使用 Node.js 22）；頁面列四個檢查指令的通過／失敗數，不冒充各腳本內部測試數。缺少 Node.js 或中斷不算通過。直接跑 pytest、node、Windows 實機排程或模型資料驗收不會自動收錄。摘要只保留在未追蹤的 `work/local-ci-evidence/`，不含測試名稱、log、密鑰或資料庫內容、不上傳。停用 GitHub 查核後本機紀錄仍可查看。
