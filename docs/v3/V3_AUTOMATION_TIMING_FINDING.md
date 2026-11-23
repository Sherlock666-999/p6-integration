# V3 資料排程與前瞻訊號時序差異

核對時間：2026-11-21 21:20（Asia/Taipei）。此項是啟用模型作業之前必須處理的整合缺口，目前未發布任何 V3 模型。

實際程式 `market/services/research_shadow.py` 在輸入驗證及 `ResearchShadowStore.prediction_by_sha` 檢查台北時間 `time(20)`，且推論必須在 signal_at 後五分鐘內完成。現有兩個 official_daily 資料任務則每日 20:30 執行；若直接接上 20:00 的同日推論，當日行情尚未被此採集工作取得。不得將 20:30 取得時間回填成 20:00 已知，亦不應為配合資料任意改寫已保存訊號契約。

下一步先調整資料工作執行窗口，使首次取得與適度失敗重試位於 20:00 前；保留每來源 journal 的冷卻／Retry-After，不以多排程繞過限流。單一每日觸發也不足以在 30 分鐘退避到期後及時重試，應在有限夜間窗口重試檢查，成功或未到期時不再發請求。資料仍缺少或晚到時，20:00 作業須輸出具體缺項／本次不預測。

現階段資料任務已獨立於瀏覽器運作，但 feature／predict／evaluate／retrain 並未全部啟用。20:00 手動服務驗證與 20:30 自然觸發的已觀察結果仍為有效歷史紀錄；它們不等於完整模型作業鏈已驗收。新窗口及排程修改完成後另測，不能以目前的成功退出碼替代時序驗證。


## 2026-11-21 資料先於訊號與有限重試窗口

已實際調整兩個 owned official_daily 任務：每日 18:00 起每 15 分鐘檢查、最後 19:45，19:59 停止，預留 20:00 訊號。Windows 重複期間可能含終點，改用 119 分鐘避免 20:00 新啟動；原 20:00／五分鐘推論契約未改。新 reschedule 僅接受既有相符 action／設定／授權／來源與所有權，拒絕活動中任務，支援 WhatIf，私人 XML 留在 work。完整 Actions／Principals／Settings 節點與設定檔 SHA 前後相同；未改帳號、動作、來源範圍或 MySQL。

8 次是執行機會而非 8 次 HTTP；隔離測試中斷線僅 18:00／18:30／19:30 三次請求，Retry-After 三小時只有第一次，成功後同窗口也僅一次。既有 journal 決定請求與冷卻，未重設 quota。新窗口自然觸發尚待 11/22 18:00；晚恢復時 StartWhenAvailable 可能補抓，晚到資料仍不得回填進 20:00 訊號。

新增 5 案、相關 10 passed；完整雙 Python 各 732 passed、51 skipped、10 warnings，269 檔來源 SHA 穩定。正式 MySQL native readonly=1、29 表聚合筆數一致，8125 health／ready 正常；Fugle、模型及前端未變。此為 data_sync 的時序修正，不是 predict／evaluate／retrain 全部上線。後續先串接交易日、當日資料到站與錯過訊號的明確跳過，再接特徵／模型作業。整體 V3／P6 IN_PROGRESS。詳見 V3_DATA_WINDOW_REPORT.md。
