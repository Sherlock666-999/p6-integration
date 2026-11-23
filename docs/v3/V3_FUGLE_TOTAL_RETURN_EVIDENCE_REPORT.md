# Fugle 真實含息指數端點與股利權限驗收

日期：2026-11-22，Asia/Taipei。接續上一輪 42 根真實日 K 回補；本輪沒有新增股票日 K，也沒有重新初始化專案。

## 實際進展

原先「官方開放 feed 僅收盤、因此缺含息開盤」的阻塞，現在找到並實測了另一個合法授權來源。這是部分解除，不是完整標籤或訓練成功。

| 項目 | 本輪實際結果 |
|---|---|
| Fugle 歷史 IR0001 分鐘 K | HTTP 200，2025-03-04 共 271 根，09:00～13:30，無缺分鐘 |
| 指數身分 | 回應 symbol=IR0001、exchange=TWSE、market=TSE、type=INDEX、timeframe=1 |
| 原始取得時間 | 2026-11-22 02:24:14 台北，沒有回填成 2025 年已收到 |
| 結算 evidence 入庫 | 1 個真實含息指數日端點，來源 FugleTotalReturnMinuteEndpoints-v1 |
| 股利端點 | 實際 HTTP 403／UPSTREAM_PERMISSION_DENIED，現有帳號無該端點權限 |
| 資本變動端點 | 未呼叫；遵守既有共享錯誤冷卻，沒有繞過再試 |
| 本輪新增股票日 K／歷史訊號 PIT 特徵 | 0／0，原總量 8,250 根、1,969 檔、2025-03-03～2026-11-20 保留 |
| 本輪 ready 標籤／真實合格訓練樣本 | 3 日 0／0；5 日 0／0 |
| 首次精確目標訓練／獨立 OOS | 未執行；research_only、servable=false |

來源依據：[Fugle 歷史 K 線文件](https://developer.fugle.tw/docs/data/http-api/historical/candles/) 區分報酬指數日 K 與分鐘 K 的可用性；[TWSE 指數代碼規格](https://www.twse.com.tw/downloads/en/products/FIXFAST_manual-Eng.pdf) 對應 IR0001 為發行量加權股價報酬指數。本輪另以實際 API 身分及時間驗證，沒有拿搜尋結果或示範回應當資料。[Fugle 股利文件](https://developer.fugle.tw/docs/data/http-api/corporate-actions/dividends/) 註明方案限制；實際 403 是本帳號該端點限制，不推論所有 Fugle 功能都無權限或申購其他方案。

## 資料語意與程式接線

新增 market/services/research_fugle_benchmark.py::promote_benchmark_receipt，重用 ResearchReturnEvidenceStore 與 build_realized_inputs，沒有新增第二套標籤或報酬公式。

- 接收已保留的原始 HTTP body 與真實 fetched_at，使用 Decimal 解析；存 body SHA、原始網址、首次取得／可得時間、修訂及 attribution。
- 僅接受 TWSE／TSE／INDEX／IR0001 的 1 分鐘回應；固定 09:00 那根的 open、13:30 那根的 close。缺端點不拿鄰近分鐘或前收替代；末根按 13:31 完成後才可取得，採保守收 K 時點。
- 檢查分鐘所屬日期、時區、排序、重複、OHLC、非有限值與資料量；中間缺分鐘另列 minute_gaps。本輪實際為 0。
- 指數 volume 不解讀為股票成交股數、張數或流動性，不進股票價格 archive。
- research_return_evidence.py 的原始來源限制只增加一個明確的 Fugle 含息指數例外：指定 source ID、TWSE／IR0001、reference_market=TWSE 及逐字相符的單日查詢 URL。股票交易限制仍須交易所原始證據，不接受 Fugle 指數 URL；普通價格指數 IX0001、其他主機、加密鑰參數或改為 TAIWAN_BROAD 都不通過。
- 這是「09:00 第一個分鐘指數值／13:30 最後分鐘值」的基準精度，不是逐筆成交價，也不宣稱台積電或整個市場能在該值成交。不能拿 TWSE 代表 TPEx 或全台灣市場。

已用 work/v3_promote_real_benchmark.py 核對實際 HTTP 收據 SHA，再執行乾跑與真正入庫。新 evidence archive 有 1 筆；股票價格、日曆、公司行動及其他既存研究 archive SHA 不變。原始授權行情 body 留在私有 work，不隨外部報告匯出。

## 標籤尚缺哪些資料

使用剛入庫的 IR0001，對真實 2330／2025-03-03 訊號重新執行 build_realized_inputs：

| 期間 | 股價路徑 | 含息基準 | 狀態 |
|---|---|---|---|
| 3 日，03-04～03-06 | 3 根真實日 K 完整 | 03-04 已有；03-06 尚缺 | blocked_data |
| 5 日，03-04～03-10 | 5 根真實日 K 完整 | 03-04 已有；03-10 尚缺 | blocked_data |

同時仍缺交易限制、完整公司行動覆蓋及合格歷史特徵。股利查詢即使成功也不等於完整資本變動帳；沒有因本輪 403 放寬 coverage，沒有為了訓練移除含息基準要求。6488 尚無可比較的 TPEx 含息基準。

已保存的 observed labels 仍為兩期間 ready／pending／blocked 各 0／0／0（archive 尚缺）；上表是診斷，不當作已保存標籤。first real exact-cash training 及獨立樣本外樣本數仍 0，沒有可新增報告的勝率、Brier、LogLoss 或報酬。

## 限流、隔離與正式資料庫

本輪重啟的是前輪已建立的私有 MySQL 實例，驗證 datadir、33309 port 及執行檔 SHA，沒有重新初始化、重設帳號或執行 init-file。PowerShell 僅用單次子程序 ExecutionPolicy Bypass 執行自有腳本，沒有改系統執行原則；首次直接執行被系統拒絕的紀錄保留。

研究用新隨機 schema 先證明不存在，沿用 DisposableMySQLScope 保護。正式 ProviderControl／ProviderSymbolUse 只經 native READ ONLY 複製；又合併前輪私有結束狀態，保留較晚的 next_request_at、backoff_until、同分鐘累加請求數及活動股票，沒有重設未到期 quota。實際請求仍走 shared_daily_fetch／_reserve_research_request 及原錯誤處理。這是有限額驗證，不是反覆建隔離庫規避正式共享配額的背景方案。

Fugle 計畫上限 3 次，實際 2 次：指數 200、股利 403。403 後記錄 backoff_until=2026-11-22 03:24:16 台北，立即停止，未執行第三項或換帳號。結束 quota 狀態留私有 work。已清理本次 owned schema，確認無殘留後 SQL SHUTDOWN 私有實例；正式 33308 服務、帳號、唯讀政策及 .env 未改。

正式 native transaction_read_only=1、29 表聚合筆數與前輪一致。8125 2330 API 仍為 FugleRestProvider、交易日 2026-11-20、market_state=closed、refresh_status=cached，原取得時間不變。本輪沒有瀏覽器畫面驗收，不宣稱有新成交或新盤中報價。兩個官方同步與兩個 20:00 研究任務保留，沒有註冊 evaluate／retrain 或開啟正式推薦。

## 驗證與可回復性

新增 tests/test_research_fugle_benchmark.py，涵蓋指數／市場／週期身分、原文網址、不得冒充交易限制、來源取得時間、端點缺失、末根未完成、重複分鐘及冪等；測試資料清楚隔離。先出現模組尚未存在的 collection error，實作後相關 32 passed、10 warnings；雙 QA Python 3.12.14／3.10.11、Django 5.2.18 全量各 **816 passed、52 skipped、10 warnings**（104.49／107.29 秒）。52 個 MySQL opt-in 案本輪未重跑，不以隔離測試冒充本輪來源成功。

回復時還原 work/v3-benchmark-before-20261122-022604/research_return_evidence.py，停用新 benchmark promoter；新 evidence 另保留供追溯，不清除或修改舊標籤／價格／績效。本輪沒有 Django migration 或新依賴。

關鍵證據：work/v3-settlement-source-real-probe-20261122.json、v3-real-benchmark-promotion-20261122.json、v3-benchmark-safety-summary-20261122.json、v3-private-mysql-settlement-shutdown-20261122.json。私有憑證、原始授權行情、quota 狀態及資料庫目錄不匯出。

下一步：在既有冷卻到期且配額協調允許時，補查同一固定窗口缺少的含息端點；股利 403 需改用已驗證授權的官方來源或取得現有帳號適當權限，不能一直重試。歷史 PIT 特徵與交易限制仍須獨立補齊，不能僅靠取得指數解除所有 blocked_data。


實際主要命令（已有完成報告的 probe 不重跑；原始帳號狀態另行保護）：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File work/v3_resume_owned_private_mysql.ps1
.\work\v3-qa312-env\Scripts\python.exe work/v3_settlement_source_probe.py
.\work\v3-qa312-env\Scripts\python.exe work/v3_shutdown_private_mysql_settlement_20261122.py
.\work\v3-qa312-env\Scripts\python.exe work/v3_promote_real_benchmark.py
# pytest 使用未連線測試 DB、清空 key、disabled provider 的隔離子程序設定。
$testDir='work/pytest-benchmark-py312-'+[guid]::NewGuid().ToString('N')
.\work\v3-qa312-env\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $testDir
$testDir='work/pytest-benchmark-py310-'+[guid]::NewGuid().ToString('N')
.\work\v3-qa-env\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $testDir
```

日誌 work/v3-settlement-source-probe-check-20261122.log、v3-real-benchmark-promotion-check-20261122.log、v3-benchmark-targeted-20261122.log、v3-benchmark-full-py312-20261122.log／py310。私有實例已停止，以上不是要求使用者現在照抄啟動回補。
