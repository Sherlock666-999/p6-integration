# V3 官方日線資料工作與 Windows 排程入口

日期：2026-11-21（Asia/Taipei）。此增量屬 V3-P1／P6 自動化工程，不表示真實來源或模型已驗證。

## 20:00 排程已註冊並實際執行

任務 `TWStock-V3-Research-204D813C5BD6-OfficialDaily` 已啟用，20:00:47 由 Windows 排程服務手動觸發，20:00:54 完成資料工作，LastTaskResult=0。實讀真實來源 1020 列、可匯入普通股 883 根，requests=0／inserted=0（原冷卻有效），不是 Fixture。工作輸出仍明示最近來源成功處理為 offline_reparse。

下一次時鐘觸發：2026-11-21 20:30 台北時間；本輪截至上述時點，**尚未把未發生的自然時鐘觸發列為通過**。資料工作現在有一個實際排程，feature／predict／evaluate／retrain 的整合仍未完成，不能把單一 data job 當作四類作業全部驗收。

證據：`work/v3-public-scheduler-verification-20261121.json`、`work/v3-public-task-status-20261121.json`、`work/v3-task-8432936d05064d2eb44a08941b51ac75.log`。驗證所有權、動作、三個 archive 路徑、Hidden／readonly 設定後才啟動，未輸出登入者 SID 或任何憑證。啟用、IgnoreNew、StartWhenAvailable、台北時區及退出碼均有實測。

安裝真實任務後，原 WhatIf 測試因假定目前專案尚未註冊而失敗。已重現並將註冊 WhatIf 測試改在臨時專案執行；未刪除、停用或改寫實際任務，也未放寬腳本拒絕覆寫已存在任務的保護。專項 4 passed，最後安裝後完整回歸由 `work/pytest-v3-public-installed-final-py312-*.log`／py310 記錄；來源快照 `work/v3-public-final-source-20261121-200337.json`。

## 已實作

- `market/services/research_daily_pipeline.py::run_public_daily_data`：單一入口依序檢查公司主檔、沿用官方來源同步、篩選普通股並匯入獨立價格研究庫。沒有 ORM、新聞分析或模型訓練呼叫。
- `market/management/commands/run_public_daily_data.py`：預設 dry-run，明確 `--execute --source-authorized` 才執行。要求三個分離的 `.sqlite3`，拒絕路徑混用；缺公司主檔在發請求或建空庫前停止。
- 已存在的 `sync_official_feed` 繼續負責每來源 lease、請求 journal、去重、12 小時冷卻及失敗退避；沒有第二份 HTTP 抓取器。來源 failed／busy 時停止匯入，保留已存在價格。not_due 時可以讀已保存來源補做匯入，同內容重跑新增 0。
- `ops/v3-research.ps1 -JobKind official_daily` 沿用原排程工具；舊版 `fugle_history` 路徑、授權及 MySQL ProviderControl 寫入保護保留。新 OfficialDaily 任務與設定檔另用名稱，避免覆蓋舊工作。
- 官方模式固定 TPEX／`tpex_daily_quotes`／已保存的全部普通股主檔；單次請求預算 1，不把舊預設 2330／TWSE 當作此次範圍。MySQL 寫入授權固定 false，執行時使用 `config.readonly_acceptance_settings`，結束還原呼叫端設定。
- 每次輸出包含 version、mode、requests、acquisition、promotion、source_state、開始／結束時間、排除原因統計與模型／正式預測為停用的狀態。ready 只表示有可匯入日線，不表示特徵、模型、歷史覆蓋或預測資格完整；dry_run 也不是來源通過。

## 命令

```powershell
python manage.py run_public_daily_data --official-archive work/v3-public-official-feeds.sqlite3 --company-archive work/v3-company-observations.sqlite3 --price-archive work/v3-cached-price-observations.sqlite3 --dry-run
# 完成來源授權檢查後才使用 --execute --source-authorized。
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File ops/v3-research.ps1 -Action plan -JobKind official_daily -PythonPath work/v3-qa312-env/Scripts/python.exe
# 真實資料接線通過後，可用 register + SourceAuthorized 建立已核對的研究任務。
```

RemoteSigned 是該 PowerShell 子程序的明示執行參數；未更動機器或使用者的 ExecutionPolicy 設定。原先無此參數直接啟動 status 受限的紀錄仍保留，不能把該失敗冒稱執行成功。

規劃每日 20:30（Windows 本機時區）、StartWhenAvailable、IgnoreNew、限時 15 分鐘。沿用不存密碼的 Interactive／Limited principal：需要使用者登入；不是登出後或電腦關機仍可執行的服務。休眠後補執行仍只能取得來源目前提供的最新批次，不能以最新日線假補遺失的歷史交易日。

## 本輪證據與界線

後續真實資料接線已完成：1020 列來源觀測經保留回應離線重處理，883 根普通股日 K 實際匯入，重跑 0 新增、0 請求。原 6239 根價格內容逐列雜湊保持相同。Source last_success 額外區分 offline_reparse／network_fetch，避免把離線修正時間當成新 HTTP 取得時間。細節見 V3_TPEX_DAILY_DATA_INTEGRATION_REPORT.md 最新進度。

`reprocess_public_daily_receipt` 需要匹配私人 CSV 的 SHA、擷取證據與原失敗 journal，預設不寫入；execute 也不發請求。只接受格式失敗的已保留回應，重新解析可得時間取本次處理時間，另保存原回應取得時間上界，不回填歷史。相同回應／原 run／解析版本重跑不寫入。保留既有失敗紀錄，延後或保留原冷卻，不能縮短 Retry-After。原失敗未保存精確 HTTP status，離線結果明示 null。

舊回應不得覆蓋較新的來源更正；最新日線的交易日期亦不得倒退。兩項先有失敗測試再修正。相關最後 44 passed；最後完整雙 Python 日誌為 `work/pytest-v3-public-final-py312-*.log`／py310，來源版本由 `work/v3-public-final-source-20261121-195019.json`（266 檔 SHA）保存，完成後再記錄最終數目。

隔離 source job／scheduler 相關初輪 34 passed；新增 CLI 預設唯讀與實際 PowerShell 執行個案後，該二檔 22 passed。後續完整雙 Python 以 `work/pytest-v3-public-daily-job-py312-*.log`／py310 對應檔記錄，完成後補入進度。

PowerShell 實際執行測試使用臨時資料夾的合成 CSV／公司／價格庫，journal 未到期所以 requests=0；驗證命令接線、冪等與隔離，不是實際網站／真實行情驗收。較早真實來源預檢 `work/v3-public-daily-real-dry-run-20261121.json` 曾為 0 列，後續實際接線結果已如上更新。真實 Windows plan 存於 `work/v3-public-daily-windows-plan-20261121.json`，enabled=false、source_authorized=false，這份是註冊前計畫，不是任務已啟用證據；實際註冊／執行結果須另查後續紀錄。

前一輪真實來源格式失敗與單次診斷重試另見 `V3_TPEX_DAILY_DATA_INTEGRATION_REPORT.md`；不清除其 journal，不搶先發第二個請求。標籤來源 adapter、feature／predict／evaluate／retrain 的完整作業整合及正式統計資格仍待完成；模型繼續 research_only。

## 還原

原排程工具與先前日線測試備份：`work/v3-public-pipeline-before-20261121-192441/`，桌面當日亦有「官方資料作業_修改前」副本。未執行正式 MySQL migration。若後續註冊任務，須先以正確 JobKind 檢查其所有權後 disable／remove，再處理程式還原；不能只刪檔留下仍會呼叫的排程。


## 安裝後最後版本完整回歸

Python 3.12.14／3.10.11 各 711 passed、51 skipped、10 warnings。51 項 MySQL opt-in 未執行；10 項既有 CheckConstraint.check 棄用警告。最新 266 檔來源 SHA 已逐檔核對與測試前相同；沒有新套件。

- `work\pytest-v3-public-installed-final-py312-f416a8f2f19b45dca9cfa05926239895.log`
- `work\pytest-v3-public-installed-final-py310-08e8daaf2d584613a50182d2b0b231e4.log`


8125 的資料覆蓋 API 實讀 7122 列，模型 15／發布 0、報價為原 Fugle 休市快取；本輪沒有重新渲染畫面。新來源 metadata 尚待安全唯讀部署；目前正常 p6-local restart 會啟動正常 worker，不可在禁止正式 MySQL 寫入下直接使用。此為下一個需先處理的啟動安全缺口，不把 API 舊程序當成新來源 UI 已驗收。證據 work/v3-public-site-api-verification-20261121.json。


## 2026-11-21 唯讀重啟修復、來源部署與時鐘排程驗收

已修復 p6-local restart 遺失唯讀政策並啟動正常寫入 worker 的缺口；增加明示 ReadOnlyAcceptance、沿用已保存 Python、啟動前驗證 Python／env、拒絕 provider 降級及已存在寫入 worker。正常模式保留原行為。7 項新增測試，相關 56 passed；最後雙 Python 各 718 passed、51 skipped、10 warnings，267 檔來源 SHA 與測試前一致。

實際停啟僅處理已驗證的網站程序，8125 重啟後 readonly=true、Fugle=true、新聞 writer 未啟動，正式 MySQL native readonly=1、29 表聚合筆數與基線一致。來源 metadata 已載入（5 類，新增上櫃日線 1020 列），研究價格 7122、模型產物 15／發布 0。2330 真實 Fugle 2000.00，最後成交 11/20 13:30 台北，11/21 20:28:53 重新取得；休市不是盤中新價。瀏覽器 1440／390／320 無溢出、0 頁面／API 錯誤，歷史 60 與既存新聞可讀但更新仍暫停。

20:30 未再手動啟動，依既定每日觸發、Task LastRunTime、退出碼 0 與對應日誌觀察到排程；下一次 11/22 20:30。Operational Event Log 原為停用，未啟用，非依 event 107 作證。兩次背景作業分為 20:00 服務手動觸發驗證與 20:30 自然時點；20:30 requests=0／inserted=0，不能冒稱第二次上游 HTTP 成功。新解析器下次正常 HTTP 取得仍待冷卻到期，模型及其餘作業／歷史覆蓋／統計門檻尚未完成。整體 V3／P6 IN_PROGRESS。詳見 V3_READONLY_RESTART_REPORT.md。


## 2026-11-21 上市官方日線與明確市場排程

新增 TWSE 官方 CSV，沿用既有網址與檔名日期驗證；政府資料集 11549 為每日、免費、OGDL 1.0，保留 attribution。實際一次 HTTP 200 取得 1393 列，日期／檔名均 11/20；匯入 1086 根普通股日 K，排除主檔外 306、不完整／零量 1。TWSE 主檔 1089／active 1088，本批含 active 1087，1808 缺席待查。原 7122 根逐列 SHA 不變，現在 8208；與上櫃合計新增兩市場普通股日 K 1969 根，並非多年歷史或可用訓練樣本數。重跑 0 請求、0 新增，可得時間為 11/21 20:56，不回填為 11/20 已知。

上市工作使用獨立 source-key／OfficialSource 與 TWSE 任務名稱；上櫃既有任務、設定與授權範圍不擴張。兩者共用原 provider／journal／退避及 ordinary promotion，來源不混入 Fugle。上市任務已註冊且排程服務手動啟動退出 0，下次 11/22 20:30；上市自然時鐘觸發尚未觀察。新增 9 案，相關 53 passed；完整雙 Python 各 727 passed、51 skipped、10 warnings，268 檔 SHA 穩定。

已按唯讀流程部署 8125，來源 metadata 共 6 類，價格 8208、模型 15／發布 0，2330 Fugle 真實休市價 2000.00、21:15 重新取得。正式 MySQL session readonly=1、29 表聚合筆數相同。未改模型、舊績效、前端或正式 schema；整體 V3／P6 IN_PROGRESS，歷史深度、主檔定期更新、公司行動／執行限制、其餘作業與統計驗證仍待完成。詳見 V3_TWSE_DAILY_INTEGRATION_REPORT.md。


## 2026-11-21 資料先於訊號與有限重試窗口

已實際調整兩個 owned official_daily 任務：每日 18:00 起每 15 分鐘檢查、最後 19:45，19:59 停止，預留 20:00 訊號。Windows 重複期間可能含終點，改用 119 分鐘避免 20:00 新啟動；原 20:00／五分鐘推論契約未改。新 reschedule 僅接受既有相符 action／設定／授權／來源與所有權，拒絕活動中任務，支援 WhatIf，私人 XML 留在 work。完整 Actions／Principals／Settings 節點與設定檔 SHA 前後相同；未改帳號、動作、來源範圍或 MySQL。

8 次是執行機會而非 8 次 HTTP；隔離測試中斷線僅 18:00／18:30／19:30 三次請求，Retry-After 三小時只有第一次，成功後同窗口也僅一次。既有 journal 決定請求與冷卻，未重設 quota。新窗口自然觸發尚待 11/22 18:00；晚恢復時 StartWhenAvailable 可能補抓，晚到資料仍不得回填進 20:00 訊號。

新增 5 案、相關 10 passed；完整雙 Python 各 732 passed、51 skipped、10 warnings，269 檔來源 SHA 穩定。正式 MySQL native readonly=1、29 表聚合筆數一致，8125 health／ready 正常；Fugle、模型及前端未變。此為 data_sync 的時序修正，不是 predict／evaluate／retrain 全部上線。後續先串接交易日、當日資料到站與錯過訊號的明確跳過，再接特徵／模型作業。整體 V3／P6 IN_PROGRESS。詳見 V3_DATA_WINDOW_REPORT.md。
