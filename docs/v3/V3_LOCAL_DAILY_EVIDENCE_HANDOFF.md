# 本機 Codex 交接：2330 盤後日線紀錄

在 **原本 Windows Codex 的同一個專案工作樹**執行。報的是原件，不需啟動網站、推論、同步、重新啟動排程或連正式資料庫。

```powershell
# 最近一次排程服務執行；既有 status 路徑以專案根目錄雜湊核對任務所有權。
.\ops\v3-daily-prediction.ps1 -Action status -Exchange TWSE -PriceProfile official

# 指定台北日期的 20:00 日線原始紀錄；請勿用 run 重做。
python -B -m ops.read_2330_daily_evidence --date 2026-11-27
```

- 第一個指令回傳真正的任務名 `TWStock-V3-Research-<本機工作樹後綴>-Prediction-TWSE`、狀態、LastRun、結束碼及下次時間。這是**最近一次**執行，不是固定日期的歷程。若時間不符，可查原本已留存的 Task Scheduler Operational 歷程；沒留存就註明。不要用 Fugle 任務代替，也不要開啟原本未啟用的記錄或手動重跑。
- 第二個指令只讀同工作樹兩個指定 SQLite 檔。JSON 分開顯示台灣 20:00 的 UTC 時間、截至 20:05 的視窗、官方 TWSE 作業 journal 與該訊號的 2330 前瞻預測記錄。可貼 JSON；不含本機路徑、交易價格、模型輸出、原始 journal payload、憑證或個資。 `-B` 避免寫入 Python bytecode。
- **兩份證據不互相取代。** 歷程缺少、最後一次時間已被更新，不能靠 SQLite 判斷自然觸發／手動觸發；日誌和預測也沒有可證明「這筆是哪次任務寫入」的連結，所以不得用時間相近強行歸屬。作業報告的筆數按其工作範圍，可能為全市場；預測資料庫則只驗 2330 的指定訊號、3／5 日期、已知研究版本與內容雜湊。資料本身仍是研究結果，不代表成交或獲利。
- `missing_archive`、`unreadable_archive`、`archive_busy_or_nonstandard_journal` 和 `no_matching_records` 都不是「作業新增 0 筆」。只有已驗證的作業摘要可明示該作業報告 0；失敗、仍在進行或因租約逾時而中斷的作業沒有可驗的筆數。 `partial_evidence` 是有無法核對的欄位或超過 32 筆，不能把列出的子集當全集。未知原因只標記有省略，不會貼出原文。
- 工具不建立 archive、不連線至外部、不執行排程。一般 DELETE journal 下用 SQLite read-only 開檔；為避免碰觸運行中的 journal，看到 sidecar 或 WAL 格式便停止讀取，不要關閉資料庫程序或轉換 journal 模式來強行取證。
