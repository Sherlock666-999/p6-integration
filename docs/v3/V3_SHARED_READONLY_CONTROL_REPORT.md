# V3 唯讀共用配額與真實近期歷史接線報告

日期：2026-11-22，時間均註明台北時間。整體 **IN_PROGRESS／RESEARCH_ONLY**；首次精確現金 3／5 日模型訓練及獨立 OOS 仍未執行。

## 本輪真正改變的狀態

研究與 8125 原本不能在正式 MySQL 唯讀下共用持久 Fugle 配額。現在兩個實際程序已透過同一控制檔完成 **2 次歷史請求、1 次真實報價請求**；正式控制表沒有寫入。新增 **38 根真實 2026 日 K**，研究庫由 **8,250→8,288 筆**，仍為 **1,969 檔、2025-03-03～2026-11-20**。不是首次訓練完成，也沒有新增 2025 年 PIT 證據。

## 最小程式改動

| 檔案 | 實作 |
|---|---|
| `market/services/fugle_readonly_control.py` | `ReadonlyProviderControl`：SQLite 持久帳戶控制、交易鎖、request lease、分鐘配額、最小間距、活躍代號、單調冷卻與逐請求紀錄；不使用 ORM、網路或儲存 API Key |
| `market/providers/fugle_http.py` | `fugle_urlopen` 在明示唯讀設定下進入 `_controlled_open`，每次真正 HTTP 前先保留配額，收到失敗後先保存冷卻；原 TLS 驗證與禁止重新導向保留 |
| `config/readonly_acceptance_settings.py` | 固定私有控制檔 `work/v3-fugle-readonly-control.sqlite3`；服務不會自動建立、重建或重新播種 |
| `market/services/research_sources.py` | `shared_daily_fetch` 辨識明示唯讀控制，只接受原生 FugleHistoricalProvider 與預設受控 transport；拒絕另塞 reserve／失敗處理回呼繞過控制 |
| `market/management/commands/sync_research_incremental.py` | 新 `--readonly-control`，唯讀執行禁止 `--allow-control-writes`；原非唯讀環境的授權流程保留 |
| `tests/test_fugle_readonly_control.py` | 遺失檔案、交接隔離、跨程序、並發、間距、分鐘與活躍股上限、長 Retry-After、晚到失敗、帳戶／政策／時鐘不符、transport 與 CLI 護欄 |

沿用現有設定的 45 次／分鐘、2 秒間距、50 個活躍代號、60 秒活躍期（實際設定值由 settings 載入並與交接政策鎖定），request lease 60 秒。正式 DB 的原 `ProviderControl` 演算法及 schema 未改；此為**明確唯讀模式的持久後端與交接**，不是同一帳戶額外取得一份配額。

僅允許已核對的 quote／historical-candles 路徑。股利、減資等權限受限端點沒有因此開通；不重試原 403、不建立會員或付費服務。Key 只在既有伺服器設定及出站 header 使用，控制檔僅保存帳戶指紋，審查包不含該控制檔或帳戶指紋。

## 真實安全交接與實站

先以既有 `ops/p6-local.ps1 -Action stop-plan` 驗明舊 PID 23076／23596，備份私有啟動狀態，再透過原 stop 操作停止。沒有依 port 猜測或殺死其他程序。舊私有探測 MySQL 33309 也確認已停止。切換前只讀程序盤點未見其他 Django runserver／新聞 writer，正式 writer 繼續暫停。

**10:36:08.490934** 一次性建立控制檔：合併正式控制表、兩份先前研究收據的最大 next/backoff／活躍期限；另隔離完整 60 秒配額窗口，最早可請求 **10:37:08.490934**。舊 403 限制未刪除，已過期的帳戶冷卻沒有藉重新啟動被提前縮短；受限端點仍不允許。

以原已核准 Python 路徑及 `-ReadOnlyAcceptance -IntradayMode fugle` 啟動，新管理 PID 21720。原 8125 網址保持 **http://127.0.0.1:8125/**。啟動 log 有 ready，HTTP 實測正常；服務所屬 exec handle 未被當成已 terminal exit，也未為此重啟或終止網站。

第一輪 API 檢查比隔離期限早約 3.5 秒，quote 如實 **503**，控制檔未產生任何 HTTP 保留紀錄；該原始結果保留，不冒稱全程零失敗。隔離後最早實際出站為 **10:38:06**，確認沒有提前請求。

| 實際出站 | 時間／結果 |
|---|---|
| 2330 歷史 D | 10:38:06 收到 HTTP 200，19 根，TWSE／TSE／2330／D |
| 6488 歷史 D | 10:38:09 收到 HTTP 200，19 根，TPEx／OTC／6488／D |
| 2330 報價 | 10:38:35 取得，FugleRestProvider／realtime／ok，最後成交日 11/20 |

兩程序的三次出站全部在同一本持久 request journal，均 `received`；後續再讀 2330 已確認收盤快取，出站次數仍為 3。休市價格與本輪前一致，沒有 Fixture 或補造週末價格。跨程序 403／長 Retry-After 的故障測試只在隔離測試控制檔執行，沒有向正式帳戶製造拒絕或修改正式冷卻。

最終十二項 HTTP 檢查全部 **200** 且有唯讀標頭：首頁、healthz、readyz、2330／6488 搜尋、熱門股、兩檔歷史、V3 coverage、6488 overview、2330 新聞、2330 Fugle 報價。搜尋約 **46／49 ms**，兩檔歷史約 **52／57 ms**，新 quote 約 **214 ms**；只是這次本機 API 延遲，沒有宣稱瀏覽器 p95。兩檔歷史各 60 根，仍明示 `stale／READ_ONLY_ACCEPTANCE`；正式歷史快取並沒有改成研究庫或假裝已刷新。新聞讀取 30 筆，並未恢復正式 news writer。本輪沒有新瀏覽器畫面驗收。

正式 MySQL 切換前後原生 readonly **1**、**29 表筆數完全相同**。沒有正式 migration、模型發布、重訓或密鑰輸出。

## 真實資料、缺漏與未完成暖機

依原始來源 [Fugle Historical Candles 文件](https://developer.fugle.tw/docs/data/http-api/historical/candles/) 的小於一年日期查詢，以既有合法帳戶測試兩檔 **10/23～11/20**，沒有新增平台。文件對歷史涵蓋範圍的描述不代表本帳戶所有端點已開通，也沒有從文件推定 from 是排他邊界。

兩個實際回應都只含 **10/27～11/20 的 19 日**，缺 **10/23**。原完整窗口同步因此各為 `partial`，插入 0；保留原 job 與缺日。不能由供應商缺資料直接把 10/23 改為休市，也沒有拼接另一來源、補價或猜測查詢邊界。

為保存已取得的真實資料，將**獨立且明確命名的完整 19 日連續區段**以原 `sync_daily_batch` 的離線 receipt adapter 入庫：校驗原 body SHA、公司代號、交易市場、D 週期與十九個官方日程日期，兩股各 append 19 根。此步 **HTTP 0**，保留原 20 日父工作 `partial`，並記錄父 job ID、原 10/23 缺口、來源回應 SHA 與實收時間；沒有把子區段說成 20／21 日完整暖機。

入庫使用當下處理時間 **10:40:05** 作 first_seen／available，比 HTTP 實收時間更保守；不倒填成歷史交易日或假造過去20:00已取得。原始 JSON 僅本機私有保留，不在審查包散布。

本輪來源 body SHA：

- 2330：`9e246e0da54e6ddd419fcafb7158acaa79fc024a4117fe58e3783bf0be11a396`
- 6488：`3226ec1df8f8395e07f55196965cb4c1b1a2f18395d09e5c344eaf35f583b88b`

截至本輪，11/23 的未來21日窗口：直接 Fugle 來源各 **19 根、過去缺 10/23、未來 11/23 尚未發生**。另快取來源各18根、官方來源各1根，分開統計，沒有跨來源拼成合格特徵。原缺11/20在直接來源已取得；快取來源缺11/20仍如實保留。

| 指標 | 實際結果 |
|---|---|
| 新增 2025 日 K | 0 |
| 新增真實 2026 日 K | 38（十九日區段各19） |
| 全庫 | 8,288 筆／1,969 檔／2025-03-03～2026-11-20；不代表各股連續覆蓋 |
| 合格首次訓練 PIT 特徵 | 0 |
| 3日 ready／pending／blocked | 0／0／0，相應 archive 未建立 |
| 5日 ready／pending／blocked | 0／0／0，相應 archive 未建立 |
| 首次精確現金訓練樣本 | 0 |
| 首次新契約訓練／獨立OOS | 未執行；不能提供虛構 Brier、淨勝率、信賴區間 |

舊15筆 registry、既有負報酬研究結果、公司行動及其他來源 archive 均保留。相對週報基線，原有 archive 只有先前日曆、公開來源 journal 與本輪股價 archive 改變；另新增私有控制檔。沒有認證歷史公司行動、停牌／漲跌停、成交、券商成本或完整含息基準。

## 實際檢查與失敗保留

目標測試：**51 passed／10 warnings，8.10 秒**。原第一輪因 QA 未設定 `DJANGO_DEBUG=1`，舊首頁測試收到 HTTPS 301，結果 1 failed／39 passed，保留原 log；補正隔離環境後才通過，沒有修改該舊測試來掩蓋。

```powershell
# 僅隔離 QA venv；實際命令參數與環境見 work/ 原始 log
python -m pytest -q -p no:cacheprovider --basetemp <各自獨立目錄>
python manage.py check
python manage.py makemigrations --check --dry-run
```

- Python 3.12.14／Django 5.2.18：**870 passed、52 skipped、10 warnings，596.47 秒，exit 0**。
- Python 3.10.11／Django 5.2.18：**870 passed、52 skipped、10 warnings，622.68 秒，exit 0**。
- QA-only 公開網路 guard 的拒絕 marker **0**；52 個 MySQL opt-in 本輪未執行，不冒稱已通過。
- Django check 無問題；migration check 無差異，沒有執行 migrate。
- 本輪回補輔助程式第一版誤取 `fetched_at` 而非保留日曆的 `provider_fetched_at`，在開始 HTTP／建立新同步 job 前即失敗，回報 `BATCH_PROCESSING_FAILED`、新增0。核對實際 schema 與 journal 確認出站0後，才修正輔助程式並執行有明確剩餘預算的兩次請求；失敗紀錄與原程式保留。這不是供應商或正式算法錯誤，也不把原程式 exit0 當成來源成功。

## 操作、回退與下一步

明示唯讀模式可用既有 incremental 命令（範例不代表本輪又發出請求）：

```powershell
$env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
python manage.py sync_research_incremental --archive work/v3-cached-price-observations.sqlite3 --exchange TWSE --symbols 2330 --since 2026-11-20 --until 2026-11-20 --max-requests 1 --execute --source-authorized --readonly-control
```

不可附 `--allow-control-writes`，不可刪掉控制檔來重設配額。Key、政策不符或控制檔缺失會拒絕外連，不切回空配額／Fixture。高階 `backfill_research_data` 的唯讀排程接線尚未補齊；本輪真實驗證重用的是既有核心 batch、游標、作業鎖與原生 provider，不冒稱所有 CLI／定時回補已驗收。

備份位於 `work/v3-shared-control-before-20261122/`。停用用現有 `ops/p6-local.ps1 -Action stop -Port 8125`，保留控制檔與所有研究版本。若須回退程式，先停止所有共用帳戶程序並重新核對未過期限制；不允許直接退回 RAM 控制後繼續請求來逃避已記錄的冷卻。私有 runtime、API Key、控制 SQLite、原回應不匯出。

搜尋策略：本輪未擴大平台；兩次既有來源成功後不重抓同一區段，已收資料可離線驗證。10/23 缺口仍明確待查，未宣稱達成完整資料／訓練的停止條件。

下一優先工作是把已受控的同來源增量資料接到既有排程，以及為20:00觀測加入明確、不可混用的價格來源契約。現在 daily-prediction 仍選官方來源，**不會自動改用本輪 Fugle 十九日資料**；不能宣稱未來已會產生完整特徵。持續保留官方 data_sync 與20:00工作；evaluate 仍無 observed 輸入、retrain 仍 blocked_data。公司行動、可交易性、完整成本與標籤 archive 仍須接通；未達標保持 research_only／servable=false，不啟用正式買入建議。

## 證據

- `work/v3-shared-control-handoff-20261122.json`
- `work/v3-shared-control-real-warmup-20261122.json`（本地錯誤、0 HTTP）
- `work/v3-shared-control-real-warmup-corrected-20261122.json`（真實兩次回應、partial）
- `work/v3-shared-control-received-suffix-promotion-20261122.json`（離線38根、父缺口保留）
- `work/v3-next-session-warmup-audit-shared-control-20261122.json`
- `work/v3-shared-control-site-regression-20261122.json`／`...-final-20261122.json`
- `work/v3-shared-control-final-evidence-20261122.json`
- `work/v3-shared-control-before-formal-20261122.json`／`...-after-formal-20261122.json`
- `work/v3-shared-control-full-py312-20261122.log`／`...-py310-20261122.log`
