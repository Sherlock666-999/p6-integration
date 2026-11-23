# P6 每週研究證據報告與隔離測試網路修復

日期：2026-11-22，Asia/Taipei。此工作補上 Goal P6.4 的每週檢驗報告，不代表歷史資料解鎖、模型訓練或預測優勢驗收通過。

## 程式與輸出

- `market/services/research_weekly_monitor.py`：`run_weekly_monitor`；重用既有來源覆蓋、registry／發布審查、模型無關標籤、job lease 與 checkpoint。
- `market/management/commands/report_research_weekly.py`：預設乾跑，只有 `--execute` 才保存本機報告與獨立作業紀錄；輸入錯誤回一般錯誤訊息。
- `ops/v3-weekly-monitor.ps1`：plan／register／run／status／start／disable／remove；固定專案、研究 root、解譯器 SHA 與零請求／零訓練／零 MySQL 寫入配置。
- `tests/test_research_weekly_monitor.py`：乾跑、相同輸入重用、輸入改變保留舊版本、未知／毀損來源不當零、共用 lease、來源變動不提交、敏感 job payload 不匯出、保存報告毀損不覆寫及 CLI 錯誤。

報告位於 `work/v3-weekly-monitor/<ISO週>-<input SHA>.json`，附內容 SHA。輸入包含既有來源庫、模型與研究作業庫；**不讀 .env、不輸出新聞原文或 vendor 原始回應、不變更來源／模型**。只在獨立 `v3-weekly-monitor-jobs.sqlite3` 寫 journal。temporary 完整寫妥後以同磁碟原子 hard link 發布，已保存版本不覆寫；輸入或核心程式改動才形成新版本。

預設界限為輸入總檔案 200 MB、每期限標籤 snapshot 最多 10,000 列／20 MB、作業最多 10,000 列、報告 2 MB。超過界限會明示 unavailable／failed，不能靜默截斷或把未知當 0；將來全市場歷史擴大時需檢視分區／增量監控方案。當前十個存在的輸入 SQLite 均以唯讀 PRAGMA 核對為 delete journal；沒有以未檢查的 WAL 狀態宣稱主檔 SHA 足以涵蓋所有輸入。

## 真實排程驗收

正式週報工作：`TWStock-V3-Research-204D813C5BD6-WeeklyMonitor`，每週日台北 **04:00**，StartWhenAvailable、IgnoreNew、最多 15 分鐘、InteractiveToken／最小權限／隱藏視窗。需要已登入 Windows；沒有保存登入密碼或更改全機執行政策。

原生設定另核對 DisallowStartIfOnBatteries=true、StopIfGoingOnBatteries=true，**需接電，轉電池會停止**。這是目前任務條件，不以接電下的一次驗收宣稱電源切換也通過。

以實際檔案／工作註冊時間 **2026-11-22 08:34** 為準，當天 04:00 已過，故**沒有宣稱本週正式週期自然觸發通過**。另建立本專案擁有的一次性驗收工作，動作與正式週報完全一致，08:38 註冊，08:40 自動觸發，沒有手動 Start。

可對照的證據鏈：

1. 註冊前不存在週報目錄與週報 jobs archive；保存來源 SHA 與乾跑預期檔名。
2. 一次工作原生 LastRunTime=08:40:00、LastTaskResult=0，實際生成一份 5,847-byte 週報與一筆 journal；報告內容 SHA、輸入 SHA、時間、job 結果均一致。
3. 報告來自真正研究庫：8,250 根股價版本、15 筆 registry，published_models=0；3／5 日 observed label archive 缺少則 counts=null。績效／特徵漂移／校準漂移明示 not_evaluated，沒有以無資料當「穩定」。
4. 08:43 再以正式週報工作手動 Start，回 existing_report；仍只有一份報告、一筆 journal，**額外重算 0 次**。兩份 worker log 分別為 report_saved／existing_report。
5. 來源 archive SHA 全部不變。一時驗收工作完成後於 08:51 移除，保留正式週報工作、報告、journal 與證據。

證據：`work/v3-weekly-before-registration-20261122.json`、`v3-weekly-one-shot-registration-20261122.json`、`v3-weekly-one-shot-completion-20261122.json`、`v3-weekly-real-execution-20261122.json`、`v3-weekly-one-shot-cleanup-20261122.json`、`v3-weekly-input-journal-modes-20261122.json`。Task Scheduler Operational event log 本機停用，未更改其設定，沒有 Event 107 觸發原因紀錄；自然到點的判定依註冊時間／固定時程、未手動 Start、原生執行時間及實際落檔／journal。**正常每週觸發與真實休眠恢復仍待觀察。**

## 發現並修復的舊測試隔離問題

第一輪雙環境全套各有一項相同失敗：`test_official_scheduler_executes_isolated_saved_feed_without_network`。舊測試以 2026-11-21 固定時鐘建立 12 小時冷卻，隔天實際子程序已過冷卻，因此各發出一次 TPEx 官方請求，回 committed 而不是 not_due。

這兩次不符合原先「不連網」的測試說明，**不列為真實來源驗收、歷史增量或訓練資料**。回應只寫到專用 work basetemp 的測試 SQLite，未合併正式 MySQL／真正研究庫，相關臨時庫與原始回應不匯出。

修復只改測試控制：

- 價格、事件日期、原始 fixture first_seen／available、模型標籤與期待結果不改。
- 在臨時 feed store 以實際子程序時鐘 reserve 冷卻，使用原有 lease／reserve，不更改正式來源限流。
- 子程序以獨立 sitecustomize 封鎖 socket／DNS／urlopen，並驗證 guard 已載入、沒有網路嘗試。即使再次跨越冷卻，也只能安全失敗，不能偷偷取真實資料。
- fixture 的市場／股票設定改為資料實際對應的 TPEX／6488。
- 最終全套另以 QA 專用、繼承至 Python 子程序的 socket／getaddrinfo guard 阻擋非 loopback 連線，保留本機功能測試；不安裝至網站 venv、不修改正式 PYTHONPATH。

原測試備份：`work/v3-weekly-test-network-before-20261122/test_research_daily_quotes.py`。失敗 log 保留 `v3-weekly-full-py312-20261122.log`／py310，不覆蓋成成功紀錄。修復後相關 8 項通過；最終全套與網路 guard 證據另見 V3_TEST_EVIDENCE.md。

## 狀態與操作

```powershell
.\ops\v3-weekly-monitor.ps1 -Action status
.\ops\v3-weekly-monitor.ps1 -Action plan
# 需要人工查核時才啟動；相同週、相同輸入沿用原報告。
.\ops\v3-weekly-monitor.ps1 -Action start
# 安全回退：停用未來排程，當前只讀工作待其完成。
.\ops\v3-weekly-monitor.ps1 -Action disable
.\ops\v3-weekly-monitor.ps1 -Action remove -WhatIf
```

remove 拒絕移除活動中的工作，且保留 config／報告／研究資料；沒有自動刪除使用者檔案。網站仍以原來方式開啟 8125，瀏覽器關閉不影響已登入使用者的排程。

本輪只完成週報與營運證據的工程接線。**特徵分布漂移、校準漂移與月紙上績效仍待版本相符的成熟結果及固定參考分布，未完成統計監控驗證，也不會自動發布或停用模型。** 真實首次精確訓練樣本仍 0，PIT／完整行動／交易限制／成本阻礙維持，整體 Goal 不結案。

## 最終重驗結果

相關 8 項通過。外網 guard 下 Python 3.12.14／3.10.11、Django 5.2.18 各 **849 passed、52 skipped、10 warnings**（587.59／608.92s），兩次原生程序均已 terminal exit 0；沒有 blocked marker。52 項 MySQL opt-in 本輪未跑。Node 13 suites 與語法通過，Django check 無問題、migration 乾跑無變更。失敗 log 與修復前測試備份保留。

`work/v3-weekly-final-safety-20261122.json` 驗證來源 SHA 與正式 29 表 count 不變、唯讀連線=1，8125 healthz／readyz／data-coverage／6488 總覽／2330 行情皆 200，真實 FugleRestProvider 保留；無新行情或模型發布。當前研究日 K 8,250、1,969 檔、2025-03-03～2026-11-20，本輪日 K／合格 PIT／首次精確樣本增量均 0，3／5 日已保存標籤各 0／0／0，首次訓練／獨立 OOS 未執行。

下一個獨立工作是核對原 Fugle 快取能否作未來訊號的暖機來源。既有 20:00 worker 固定官方來源；需明確來源身分、原始價量口徑與缺漏檢查，不混接、不回填歷史，亦不能用新週報或測試通過數冒充資料解鎖。
