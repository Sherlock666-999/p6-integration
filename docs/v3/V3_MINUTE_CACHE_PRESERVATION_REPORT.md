# 2330 舊分鐘快取保存與 P6 覆蓋監控驗收

驗收時間：2026-11-23T11:09:13.856770+08:00。範圍僅 TWSE 普通股 2330，主目標仍 IN_PROGRESS。使用者已找到研究觀察介面；本輪沒有新增導覽或變更介面。

## 實際工程與資料結果

重用 ResearchPriceStore、PriceObservation、作業鎖、游標、逐批交易與版本去重，新增 research_minute_cache.py 及 archive_research_minute_cache.py。預設 dry-run，--execute 才寫獨立研究 SQLite；沒有 HTTP 行情請求、ProviderControl 寫入、migration 或正式 MySQL 寫入。上限每批31日／10,000根，實跑7日一批。讀取正式快取前驗證原生 session read_only=1。

既有 FugleMinuteCandleProvider 快取 15,951 根全部保存至 work/v3-cached-minute-observations.sqlite3；61個有資料日期，2026-08-21 09:00 至 2026-11-20 09:26（台北）。首次新增15,951，逐批重跑新增0，再整批重跑新增0；首見時間不變。完成標記與實際分鐘結束時間共同檢查，形成中的 K 不納入。

first_seen_at／available_at 是2026-11-23 10:37:41.643397～10:37:45.529031實際讀取時間。舊 MySQL 無逐根原始取得時間，不能用批次 SyncState 冒充。原始 HTTP 收據、歷史精確發布時間均未知；新增行校驗 SHA 不是原始供應商 HTTP SHA。historical_pit_certified=false。今日10:30 as-of查詢0根，今日真正盤中分鐘資料0根；不得由舊資料推論盤中模型已可訓練。

價格保持 Decimal。官方普通股分鐘 volume 單位為張，轉存股數乘1000；日K為股，指數分鐘為金額，不能共用換算。參考 [Fugle分鐘K](https://developer.fugle.tw/docs/data/http-api/intraday/candles/) 與 [歷史K說明](https://developer.fugle.tw/docs/data/http-api/historical/candles/)。本輪只查公開文件，沒有新增行情 API 呼叫。

普通股可能時間槽266個（09:00～13:24及13:30），13:25～13:29集合競價不應產生一般分鐘K；不可套用指數271根規則。無成交可能沒有K，未觀測時間槽不直接判定來源損毀，也不補造0量K。時間違規0、集合競價異常0、原始0量0；目前日曆範圍內異常交易日期0、整日未觀測日期0。非266根日期：2026-08-24：255 根；2026-08-25：261 根；2026-08-31：263 根；2026-09-03：263 根；2026-09-04：263 根；2026-09-15：260 根；2026-09-16：265 根；2026-09-17：265 根；2026-10-07：265 根；2026-10-20：265 根；2026-10-29：265 根；2026-11-20：27 根。末日只有09:26，並非11/20完整交易日。日曆比對使用今天已知證據，不偽稱歷史日曆PIT。

## API 與週報

/api/v3/data-coverage/ 新增 minute_prices，清楚標示真實取得時間與 historical_pit_certified=false；未更改新聞、報價、圖表或既有模型。週報加入分鐘庫指紋，另修正已納入統計但未列入指紋的 fundamentals、news、long_labels、long_features 四庫，避免同日資料變動後仍重用舊報告。回歸逐一確認四庫變動使輸入版本更新、舊報告保留。

既有 Windows 作業入口真實執行，首次 report_saved，重跑 existing_report／changed=false；input_sha256=3a360e209ac1c138a284b6cd3fc784f306375a6809e6992b7c635a9b46359347，report_sha256=9540cdfb2b54f7d2c703b16ce3ce587e2a03aebb36988deebdbfb7eb5debaa64。requests=0、mysql_writes=0、training_performed=false、servable=false。這是人工呼叫既有作業入口，不冒稱本輪已等到週日自然觸發。

8125 九個實際 GET 均 HTTP200（首頁、healthz、readyz、搜尋、熱門股、歷史圖資料、覆蓋、研究觀測、2330即時報價）。報價來源 FugleRestProvider，股票2330，價格2005.00，交易日2026-11-23，last_trade_at=2026-11-23T03:06:40.167612Z，data_mode=realtime。market_state=unknown，未知就保持未知，不猜開盤狀態。本輪是 HTTP/API 驗收，未宣稱新增瀏覽器視覺驗收。網址 http://127.0.0.1:8125/ 。

## 測試、安全與重跑

Python3.12：1049 passed, 52 skipped, 10 warnings in 152.41s；Python3.10：1049 passed, 52 skipped, 10 warnings in 173.98s。另相關測試51 passed；52項需明確隔離MySQL授權的 opt-in 測試未執行；10個原有 CheckConstraint warnings 保留。測試環境DB_PORT=65534、無Fugle key、使用隔離網路防護，未用測試通過代替來源驗收。

正式原生 session_transaction_read_only=1，29表聚合筆數與既有基線完全一致。主要日K archive、calendar、模型 registry 保存前後 SHA 不變；短期舊fit、Ridge、原2026結果都未覆寫。這輪fit=0、正式推薦關閉；新聞寫入worker在唯讀驗收模式仍暫停，不能宣稱新聞已持續更新。

重現命令（專案根目錄；沿用既有唯讀設定）：
```powershell
$env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
.\work\v3-qa312-env\Scripts\python.exe manage.py archive_research_minute_cache --archive work/v3-cached-minute-observations.sqlite3 --since 2026-11-16 --until 2026-11-20
# 審查dry-run後，另加 --execute；相同資料不重複新增
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ops/v3-weekly-monitor.ps1 -Action run -ConfigPath work/v3-weekly-monitor-task.json
```

實際整批續傳腳本 work/v3_preserve_2330_minutes.py；覆蓋檢查 work/v3_minute_coverage_check.py。驗收工具啟動入口有 # 主程式。移除新API coverage/spec與週報指紋項可回退程式；原檔備份在work/v3-status-before-minute-coverage-20261123.py及v3-weekly-before-minute-coverage-20261123.py。研究庫及證據保留，不需刪除正式資料或還原資料庫。

## 證據及尚未完成

- work/v3-minute-cache-acceptance-20261123T023741/acceptance.json（首次保存）
- work/v3-minute-cache-acceptance-20261123T024144/acceptance.json（整批重跑）
- work/v3-minute-cache-coverage-20261123T024329.json（逐日時間槽、時序）
- work/v3-minute-live-20261123T030639.json（真實API）
- work/v3-minute-final-formal-readonly.json（29表唯讀）
- work/v3-minute-weekly-native.log、v3-minute-weekly-repeat.log（作業入口與去重）
- work/v3-minute-complete-312.log、v3-minute-complete-310.log（完整QA）

短期既有A級可訓練1110／1106並已真實fit的歷史成果保持；B/C仍0，不能稱正式買進模型。此次沒有新增任何3/5日或長期合格標籤。M1仍缺當時真正可得的盤中量價及對應訊號後可成交條件；這批舊分鐘存檔不能補造事前觀測。長期126/252標籤仍0；P3真實成交、P4歷史新聞PIT、P5長期完整公司行動／基準等尚有資料限制。20:00前瞻排程與其成熟結果仍待自然觀察，不用歷史重播冒稱自然通過。下一步沿用2330範圍檢查原Goal剩餘安全工程與前瞻來源，不重試被拒絕API、不新增股票池或調整2026測試集。
