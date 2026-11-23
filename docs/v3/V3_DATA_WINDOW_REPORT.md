# V3 資料窗口、退避與真實排程調整



## 2026-11-21 資料先於訊號與有限重試窗口

已實際調整兩個 owned official_daily 任務：每日 18:00 起每 15 分鐘檢查、最後 19:45，19:59 停止，預留 20:00 訊號。Windows 重複期間可能含終點，改用 119 分鐘避免 20:00 新啟動；原 20:00／五分鐘推論契約未改。新 reschedule 僅接受既有相符 action／設定／授權／來源與所有權，拒絕活動中任務，支援 WhatIf，私人 XML 留在 work。完整 Actions／Principals／Settings 節點與設定檔 SHA 前後相同；未改帳號、動作、來源範圍或 MySQL。

8 次是執行機會而非 8 次 HTTP；隔離測試中斷線僅 18:00／18:30／19:30 三次請求，Retry-After 三小時只有第一次，成功後同窗口也僅一次。既有 journal 決定請求與冷卻，未重設 quota。新窗口自然觸發尚待 11/22 18:00；晚恢復時 StartWhenAvailable 可能補抓，晚到資料仍不得回填進 20:00 訊號。

新增 5 案、相關 10 passed；完整雙 Python 各 732 passed、51 skipped、10 warnings，269 檔來源 SHA 穩定。正式 MySQL native readonly=1、29 表聚合筆數一致，8125 health／ready 正常；Fugle、模型及前端未變。此為 data_sync 的時序修正，不是 predict／evaluate／retrain 全部上線。後續先串接交易日、當日資料到站與錯過訊號的明確跳過，再接特徵／模型作業。整體 V3／P6 IN_PROGRESS。詳見 V3_DATA_WINDOW_REPORT.md。

## 平台依據與不變條件

[Microsoft RepetitionPattern](https://learn.microsoft.com/en-us/windows/win32/taskschd/repetitionpattern) 說明重複可能含期間終點；[Repeating a Task](https://learn.microsoft.com/en-us/windows/win32/taskschd/repeating-a-task) 說明 StopAtDurationEnd 對尚未結束執行的限制。以 PT1H59M／PT15M 使八個候選開始時間為 18:00、18:15、18:30、18:45、19:00、19:15、19:30、19:45；19:59 仍在執行會停止，完整交易需依原 SQLite 原子提交／lease 恢復。不假定所有請求都成功或資料已足夠。

Get-ResearchSchedulePolicy／Get-ResearchTrigger 僅為 official_daily 建立新窗口；要求主機 Taipei Standard Time，不改系統時區。reschedule 已驗證真實兩個任務，NextRun 均為 2026-11-22 18:00。原先 20:30 舊窗口觀察紀錄保留，不冒充新窗口已實際執行。StartWhenAvailable 保持原值，休眠後晚補資料只供後續訊號；後續 predict worker 必須跳過過期訊號，不得使用晚到資料重寫前瞻紀錄。

沒有新模型訓練／發布／預測；未呼叫資料 provider，未擷取新聞；調整前後正式 MySQL 29 表聚合筆數一致。原 p6／Fugle 程序未重啟。研究 data 尚需完整歷史、官方主檔增量、公司行動與執行／基準資料，不能把本輪排程成功當成可預測勝率。

## 真實與隔離證據

- work/v3-data-window-actual-verification-20261121.json：實際 Task Scheduler 時間／觸發器與非觸發器 fingerprint。
- work/v3-data-window-xml-verification-20261121.json：完整節點比較，只有 digest，不含登入者資料。
- tests/test_research_retry_window.py：合成時鐘與 provider，不是實際斷網或 429；不以真實來源製造錯誤。
- work/v3-data-window-final-targeted.log：10 passed。
- `work\pytest-v3-data-window-py312-f5382437b38742cfbb7ee794d9d808ab.log`
- `work\pytest-v3-data-window-py310-7f916bc0565c4577a54d68b23ec8ed3c.log`

Python 3.12.14／3.10.11 各 732 passed；51 個 MySQL opt-in 未執行，10 個既有棄用警告。原碼備份 work/v3-data-window-before-20261121-212446/，桌面當日有 source-only 修改前副本；敏感 task XML 只留 private work。無新依賴。
