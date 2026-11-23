# V3 P6：Fugle 正式行情來源驗收

驗收日期：2026-11-21（Asia/Taipei）。本項補充原 V3 P0–P6 計畫，不代表整體 P6 完成。網址：http://127.0.0.1:8125/ 。

## 結論與範圍

8125 已恢復使用原有 FugleRestProvider 與既有有效憑證；未建立或補造行情。先前 `.env` 的 `INTRADAY_QUOTE_MODE=fixture` 是本次確認的設定問題，僅將此非機密選項改為 `fugle`，其他設定與憑證保留。沒有輸出 API Key。

使用者要求「不修改正式 MySQL」，因此目前使用明確標示的唯讀驗收模式。報價從 Fugle 取得，使用單程序記憶體快取；歷史圖、新聞讀取已保存資料並標示未更新。暫停寫入快取、限流表與新聞背景工作，未執行 migration、模型發布或正式資料更新。是否允許原有快取／排程正常寫入的範圍仍待使用者答覆，不以未答覆當成批准。

現有憑證可成功讀取，但 `FUGLE_PUBLIC_DISPLAY_AUTHORIZED` 仍為 false。本次僅核實原有 DEBUG 本機 loopback 使用，未核發公開展示授權、未開放公開服務。不能將本機成功等同公開部署許可。

## 強制驗收項目

| 項目 | 實際結果 |
| --- | --- |
| 原 Provider／憑證 | 原 FugleRestProvider 實際呼叫成功，憑證未變更 |
| 8125 真實行情 | 實站 HTML、報價 API、代碼、價格、來源一致 |
| Fixture 隔離 | DEBUG 本身不足以允許 Fixture；需測試專用設定。8125 啟動腳本拒絕 fixture 與 tests.* settings |
| 失敗處理 | 隔離測試驗證逾時、Retry-After、舊資料標示、無快取時失敗；無 Fixture 備援。未宣稱實際上游發生故障 |
| 模型獨立 | 實站查詢 registered_artifacts=15、published_models=0、site_recommendation_enabled=false；V3 仍 research_only |
| 來源一致 | 2330 台積電：API 2000 TWD、畫面 2,000、FugleRestProvider、交易日與最後成交時間一致 |
| 回歸測試 | 雙 Python 完整測試、前端 13 suites、實站瀏覽器通過，詳下 |
| MySQL 安全 | 既有 MySQL 8.4.11 服務重啟；連線 session transaction_read_only=1，加 HTTP SQL 寫入阻擋。29 個已檢查模型表筆數前後一致；未做逐列值雜湊，筆數不能單獨證明所有值未變 |

## 實站證據

最終瀏覽器結果：`work/v3-fugle-browser-20261121-140008/acceptance.json`，同目錄 `fugle-1440.png`、`fugle-390.png`。實際 Edge 158.0.4370.33，未攔截或替換網路回應。

- 2330：最後成交／來源時間為 2026-11-20 13:30 台北時間；2026-11-21 為星期六，畫面明示「已收盤（來源最後成交）」，不是盤中逐筆更新驗收。
- 最新取得時間另列 2026-11-21 14:00；已取得收盤報價不代表收盤價格在此時發生。
- 歷史圖：60 根已保存日 K，結束日期 2026-11-19，來源 FugleHistoricalProvider，READ_ONLY_ACCEPTANCE，沒有回補冒充新資料。
- 新聞：30 筆已保存資料，原評估時間 2026-11-20 15:56:33 台北時間；不宣稱本輪同步新文章。唯讀提示明確說明未啟動同步／背景重算。
- 舊進場訊號不當作當前推薦：顯示「暫不評級」、信心待驗證及缺少更新的理由。
- 1440／390／320 px 水平溢出均 0；頁面 JavaScript 錯誤 0、觀察到的 API 失敗 0。

早期實站遇到歷史、新聞、進場 API 三筆 503，已修復唯讀路徑並重驗；保留 `work/v3-fugle-browser-20261121-134132/acceptance.json`，不可把初輪結果當最終通過。中間新增測試曾有續行語法錯誤，修正後重新完整執行。

## 修改檔案與設計

- `config/settings.py`、`market/services/intraday.py`：Fixture 需明確測試設定；正常 Fugle 路徑維持原 Provider。
- `config/readonly_acceptance_settings.py`、`market/readonly_acceptance.py`：獨立唯讀設定、資料庫 session 保護及 HTTP SQL 阻擋；不改資料庫全域權限。
- `market/services/intraday_readonly.py`：真實 Fugle 專用記憶體快取、節流、失敗冷卻及舊資料標示。限單程序驗收，非分散式配額或永久快取；最多記住 50 個代碼至程序重啟。
- `market/services/historical.py`、`market/services/stock_evaluations.py`：唯讀時不新增／排入工作，保留原取得與評估時間；正常模式原有路徑不變。
- `market/page_views.py`、`market/templates/market/home.html`、`market/static/market/js/app.js`：明示唯讀、收盤及已保存資料，沿用原黑灰介面及移除成本試算的狀態。
- `ops/p6-db.ps1`：修正 PowerShell 下已停止 MySQL 的原生探測錯誤，讓既有資料目錄正常啟動。
- `ops/p6-local.ps1`、`ops/p6.ps1`：8125 拒絕測試來源；唯讀網站不啟動新聞 worker；僅停止經歸屬驗證的網站程序。
- 測試：`tests/test_live_provider_guard.py`、`tests/test_readonly_live_quote.py`、`tests/test_p6_database_probe.py`、`tests/p6_process_ownership.ps1`、`tests/frontend_regressions.cjs`、`tests/test_mysql_integration.py`。

## 實際執行與限制

Python 3.12.14：585 passed、51 skipped、10 warnings（46.16 秒）；Python 3.10.11：585 passed、51 skipped、10 warnings（47.15 秒）。Django 5.2.18、pytest 9.1.1。略過的是明確 opt-in 的 disposable MySQL 測試，未對正式 MySQL 執行；10 個警告為既有 CheckConstraint.check 棄用警告。

命令：`python -m pytest -q -p no:cacheprovider --basetemp=<獨立 work 目錄>`；測試環境 `INTRADAY_QUOTE_MODE=disabled`、`RUN_MYSQL_INTEGRATION=NO`。完整日誌為 `work/pytest-v3-fugle-delivery-py312-*.log`、`work/pytest-v3-fugle-delivery-py310-*.log`。`node tests/frontend_regressions.cjs`：13 suites 通過。真實網站另由 `work/v3_fugle_browser_acceptance.py` 驗收，不以 Fixture 測試取代。

正常模式的持久化快取、新聞背景同步與開盤中逐筆變動，本輪未作實站通過聲明。當前 8125 是清楚標示的本機唯讀真行情驗收模式，不是整體正式營運驗收完成。

## 還原與後續

修改前的來源備份保留於 `work/v3-fugle-before-20261121-133205/`；設定修復記錄為 `work/v3-fugle-mode-restoration-20261121.json`（僅非機密狀態）。不複製完整 .env。還原程式須先停止經驗證歸屬的網站程序，依備份逐項還原；不可把舊 fixture 選項當成正常營運設定。

本項完成後持續原 V3：短期 3／5 日精確成本標籤、前瞻 shadow 到期結算、資料覆蓋與模型治理尚需工程及真實時間累積。不得改動既有負績效或宣稱已有合格勝率；正式模型發布與整體 P6 仍未完成。


## 2026-11-21 唯讀重啟修復、來源部署與時鐘排程驗收

已修復 p6-local restart 遺失唯讀政策並啟動正常寫入 worker 的缺口；增加明示 ReadOnlyAcceptance、沿用已保存 Python、啟動前驗證 Python／env、拒絕 provider 降級及已存在寫入 worker。正常模式保留原行為。7 項新增測試，相關 56 passed；最後雙 Python 各 718 passed、51 skipped、10 warnings，267 檔來源 SHA 與測試前一致。

實際停啟僅處理已驗證的網站程序，8125 重啟後 readonly=true、Fugle=true、新聞 writer 未啟動，正式 MySQL native readonly=1、29 表聚合筆數與基線一致。來源 metadata 已載入（5 類，新增上櫃日線 1020 列），研究價格 7122、模型產物 15／發布 0。2330 真實 Fugle 2000.00，最後成交 11/20 13:30 台北，11/21 20:28:53 重新取得；休市不是盤中新價。瀏覽器 1440／390／320 無溢出、0 頁面／API 錯誤，歷史 60 與既存新聞可讀但更新仍暫停。

20:30 未再手動啟動，依既定每日觸發、Task LastRunTime、退出碼 0 與對應日誌觀察到排程；下一次 11/22 20:30。Operational Event Log 原為停用，未啟用，非依 event 107 作證。兩次背景作業分為 20:00 服務手動觸發驗證與 20:30 自然時點；20:30 requests=0／inserted=0，不能冒稱第二次上游 HTTP 成功。新解析器下次正常 HTTP 取得仍待冷卻到期，模型及其餘作業／歷史覆蓋／統計門檻尚未完成。整體 V3／P6 IN_PROGRESS。詳見 V3_READONLY_RESTART_REPORT.md。
