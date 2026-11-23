# P1 歷史資料自動化設計

**版本：** V3.0 / P1 設計版  
**日期：** 2026-11-19（Asia/Taipei）  
**狀態：** 設計完成，等待使用者確認後才進行 schema、migration 或正式排程實作。

## 1. 設計原則與現況判斷

沿用既有 Django、MySQL 相容資料層、Windows 啟動方式及供應商適配器。程式碼已提供多種日常同步路徑，但不能據此推定全歷史資料已回補、所有來源權利已核准，或使用者關閉瀏覽器後 Windows 仍會自動啟動工作程序。

目前存在的資料更新執行器是 run_global_news_scheduler。ops/p6-local.ps1 可在啟動網站時以隱藏背景程序啟動 worker；瀏覽器關閉後，若 worker 與主機仍運作，排程程序可以繼續輪詢。現有檔案未建立 Windows 工作排程器開機工作；電腦關機、休眠或程序被停止期間不會抓資料，恢復後只能依目前 worker 的輪詢與來源 due 狀態續作。正式開機／喚醒補抓仍需 P1 實作與驗收。

本次未連正式 MySQL，因此資料庫實際保存筆數、日期覆蓋、每檔分鐘 K 缺漏率及來源新鮮度皆為**待查**。不以測試資料或歷史文件中的舊統計代替目前資料庫現況。

## 2. 現有來源、同步功能與覆蓋限制

| 類別 | 現有程式／資料 | 現況與 P1 限制 |
|---|---|---|
| 上市公司及收盤資料 | market/providers/open_data.py 的 OpenDataProvider；TWSE STOCK_DAY_ALL 與 MOPS t187ap03_L.csv；market/services/market_data.py | 官方快照提供最新可用收盤資料及上市公司名單；不能只靠該最新日 CSV 回補任意多年歷史。DailyPrice 以 (instrument, trade_date) 唯一並 upsert，修訂資料可能覆蓋舊值。 |
| 上櫃資料 | 現有 TPEx provider、歷史／日資料同步服務與官方來源文件 | 需逐項確認欄位、頻率、歷史日期範圍、單位與授權；不同市場不能假設同一 CSV 格式或交易日回應一致。 |
| 付費／授權行情 | market/providers/historical.py、minute_candles.py、intraday.py 的 Fugle adapters | 依 server-side FUGLE_API_KEY 和 INTRADAY_QUOTE_MODE 啟用；共用 ProviderControl 限流。設定預設每分鐘最多 45 次、至少間隔 2 秒。呼叫權限、API 方案、保留與研究用途須依帳戶合約確認，不在此推定。 |
| 分鐘 K | MinuteCandle、MinuteCandleSyncState、market/services/minute_candles.py | 現有程式以 1 分鐘完成及取得時間過濾；程式預設歷史拉取 90 日，保留清理截止約 120 日；盤中刷新預設 20 秒、歷史同步 12 小時。這些是程式預設，不等於實際資料完整或資料供應商保證。 |
| 三大法人 | market/providers/institutional_flows.py、InstitutionalFlowDaily、InstitutionalFlowSyncState、entry_market_data.py | 有 TWSE／TPEx 官方來源、交易日、source URL、fetched time 與同步狀態；增量與近期補抓已存在。仍需加入可查歷史覆蓋率及修訂版本，不以零買賣超填補缺資料。 |
| 公司主檔 | market/services/company_profiles.py、sync_company_profiles、公司主檔 | 已有公司名稱／市場清單更新路徑；來源資料日期、股票狀態變化與別名應納入版本快照，避免用目前公司名稱回寫過往期間。 |
| 基本面 | CompanyFundamentalSnapshot、market/services/company_fundamentals.py | 目前以最新快照及來源日期呈現；定期抓取已有程式，但不能還原每個歷史訊號時點能取得的財報版本。月營收、季報、估值需分來源記錄發布時間、修訂時間及可用時間。 |
| 重大訊息 | CompanyAnnouncement、company_announcements.py | 保存市場、股票代號、發布時間、首次取得時間、來源 URL；需擴充更正／撤銷版本關係並保留舊版本，不可只更新目前內容。 |
| 台灣個股新聞 | YahooStockNewsArticle、yahoo_stock_news.py | 股票 RSS 已有佇列、去重、首次取得與抓取時間；請在擴大抓取或長期保存前核對來源條款、頻率、摘要重製與分析用途。不要以 RSS 發布時間代替本系統首次取得時間。 |
| 海外新聞 | GlobalNewsEvent、GlobalNewsArticle、global_news.py、scheduler | 現有 Fed、ECB、BOJ、NVIDIA 等 RSS／新聞源與同步狀態；事件及來源文章有去重欄位。後續仍須保存評分所用新聞版本與模型版本以支援當時資訊重播。 |

### 現有保存模型的重要差異

- DailyPrice、HistoricalCandle、MinuteCandle 有唯一鍵與 upsert；這適合作為查詢快取，但不足以保存歷史修訂前版本。
- MinuteCandle 有 started_at、trade_date、OHLC、volume_lots、source、completed；**沒有**逐列 available_at、first_seen_at 或 source version。僅有 sync-state 時間無法回答「當日訊號形成前，這一根歷史 K 是否已經被系統取得」。
- HistoricalSeriesCache 記錄系列層級狀態／fetched time；HistoricalCandle 未記錄各列首次取得時間或修訂歷史。
- 基本面以 latest snapshot 為主；財報公告版本與修訂版本不可完整 PIT 重建。
- 公告含 first_seen_at，新聞含發布／取得時間；仍需把更正前後事件、原始事實版本和被哪些股票評分使用串起來。

## 3. 目標資料分層

建議保留現有查詢模型作為網站讀取快取，另以可稽核的不可覆寫版本層保存研究所需觀測。資料庫 migration 是破壞面較大的工作，以下只為設計，未實作。

### 3.1 建議新增的通用記錄

1. **DataSyncRun**：每次工作一筆，欄位包含 source_key、市場／標的範圍、任務種類（backfill/incremental/repair）、requested range、開始／結束時間、狀態、HTTP 狀態、嘗試次數、取回／新增／重複／無效筆數、error code、next retry、工作版本及 log reference。
2. **DataCheckpoint**：每一來源與範圍保存最後成功游標、交易日、水位、最近完整區間；由 transaction 與租約鎖保護，只有成功提交後才能前進。
3. **ObservationRevision**（依行情／公告／新聞各自 typed schema 或共用版本表評估）：保存穩定業務鍵、source/version、事件時間、公告／發布時間、first_seen_at、available_at、fetched_at、payload hash、修訂關係、驗證狀態。歷史資料如果無法證明當年到站時間，available_at 必須為 NULL 並標註不可 PIT 重播，不能推算或填成交易時間。
4. **DataGap／覆蓋報告**：保存來源、交易所、標的、頻率、預期日期／欄位、缺口類型、發現與補齊時間；由交易日曆計算預期樣本分母。
5. **SourceEntitlement**：維護來源條款 URL、帳戶／方案、允許用途、更新上限、可保存欄位與期限、審核時間及核准狀態。未核准的來源不得啟動歷史批次回補。

所有時間一律 UTC aware 儲存、API 明示 ISO-8601 offset、畫面統一轉 Asia/Taipei。行情成交單位以來源原始單位儲存，統一欄位命名為 volume_shares 或 volume_lots，禁止沒有 unit 的 volume。

### 3.2 穩定業務鍵與去重

- 日行情：source + market + symbol + trade_date + adjustment_basis。
- 分鐘行情：source + market + symbol + bar_start + timeframe + unit。
- 法人：source + market + symbol + trade_date + institution_type。
- 公告：優先官方公告 ID；沒有 ID 才用公司代號、來源、公告時間、內容標準化 hash。
- 新聞：保存 canonical URL hash 與事件指紋；改標題的轉載只連回同一 event，不另加方向分數。更正建立新 revision 並指向 supersedes/retracts 版本。

upsert 可以更新 read model，但原始版本表只新增不覆寫。先在交易中驗證整批 schema、單位、日期及完整性，全部符合才提交並推進 checkpoint；格式改變、空檔或部分來源失敗要保留 last-good、記錄 partial/error，不能將缺漏轉為零。

## 4. 自動回補、增量與重試流程

### 4.1 啟動與初次回補

1. 啟動時讀取資料庫中的 entitlement、source config、checkpoint、交易日曆及各表 coverage；缺少授權、API key 或必要欄位時只回報 blocked 狀態，不自行擴大抓取。
2. 先選可回補的官方／授權來源，預覽預期日期、股票數、請求數、配額、儲存量與缺失欄位，留人工核准紀錄。
3. 以交易所交易日曆而非自然日估算待補區間；按股票／日期區塊小批次拉取。每批 idempotent，保存成功 checkpoint；中斷後由最後成功區間續跑。
4. TWSE STOCK_DAY_ALL 是最新日資料接口，不能靠反覆呼叫重建多年歷史。分鐘歷史也不能直接推導成交可得時間；只有具 PIT 欄位的來源才列入可驗證回測資料。
5. 每完成一批比對預期日期、重複鍵、行數、OHLC 邏輯、成交量單位、價格級距與來源資料日期；異常即停止該批，不污染 last-good 資料。

### 4.2 日常更新及補漏

- 使用現有 scheduler service functions；工作依各 source next_due_at 和 provider rate limit 執行，避免每個 poll 都重抓同一資料。
- 官方行情與法人：依交易所公告實際出檔時間於收盤後增量更新；對最近 N 個已開市日做日曆比對，找出中斷／延遲日期後排入低速補抓。
- 分鐘 K：盤中更新與歷史 backfill 分開排程。每根 K 只有在 interval 完成且到站後才標記可用；對形成中 K 另行標示，不進入正式模型。休眠恢復後先比對整段缺口，按配額補抓，不重複拉全 90 日。
- 基本面與公司主檔：依來源實際公告／更新週期安排，保存官方 source date；公布新版本才增加 snapshot，不用現在資料回填以前評估。
- 新聞：頻率遵守來源條款及 response headers；保留 published_at、first_seen_at、fetched_at、正文／摘要版本 hash。每日資料只標示官方來源頻率，不製造盤中即時感。

### 4.3 失敗處理

- 網路 timeout、暫時性 5xx：有限次 exponential backoff + jitter；若來源有有效 Retry-After，以其值為下限並限制安全上限。
- 429：該來源獨立 cooldown，不重試風暴，也不牽連行情查價或其他來源。
- 401／403、條款或授權失效、schema 漂移、單位未知：暫停該來源並要求檢查，不以更高頻重試掩蓋錯誤。
- 部分股票或日期失敗：成功列可先以交易分段提交，明確記 partial 和 gap；checkpoint 只能推進到連續完整水位，不可跨過缺漏。
- 保留最近成功快照並將狀態標舊；不刪除 last-good，不把失敗資料覆寫成空值／零。

## 5. Windows 背景工作設計

使用 Windows 工作排程器或與現有啟動器整合的受控排程，**此輪不安裝或修改工作排程器**。建議規格：

- 觸發：電腦開機後延遲啟動，使用者登入後檢查 worker 心跳；喚醒事件觸發一次缺口檢查。
- 執行身份：最小權限專用 Windows 帳戶，可讀取專案與必要資料庫連線設定；API 密鑰由帳戶環境／Windows 保護儲存取得，不放在工作命令列、批次檔明文或 log。
- 單例：同一 worker 同時最多一個；已有 lease／DB checkpoint 鎖需沿用並加程序層互斥，避免多個 VS Code／網站實例重複抓取。
- 故障：非零 exit code、stdout/stderr 分檔輪替、啟動失敗重試、心跳逾時告警；worker 不可因瀏覽器關閉而停止。
- 休眠：電腦睡眠時無法即時執行；喚醒後先產生 gap report，再受控補抓。若 BIOS／Windows 不允許喚醒，不宣稱能在睡眠中更新。
- 網站和資料 worker 分離：網站服務重新載入不應重複建立 worker；行情查價 API 不等待長時間歷史回補。

## 6. 監控與資料覆蓋率

每日產生 DATA_COVERAGE_REPORT，至少依 source、market、symbol、data type、頻率和年月呈現：預期交易日數、可用日期數、完整 OHLCV 比率、分鐘 K 到站延遲分布、公告／新聞版本數、缺漏與補齊數、最後成功／失敗時間、資料日期落後、未知 available_at 數、授權狀態及容量。股票池與交易日曆更新後重算分母，歷史退出／更名股票不能從訓練樣本中無聲消失。

監控警戒應區分「來源今日尚未發布」與「來源應有資料但同步缺漏」。沒有交易日行情不能標成 0 報酬；沒有新聞不能標成中性；available_at 未知的舊資料不得混進 PIT 模型評估。

## 7. P1 任務與驗收清單

1. [ ] 建立來源及用途清冊：URL、資料欄位、匿名／帳戶、授權、速率、保留與再散布限制；未核准項標 blocked。
2. [ ] 盤點各表筆數與日期覆蓋（唯讀），完成 TWSE、TPEx、Fugle、法人、公告、基本面、新聞的 coverage baseline；不在本輪查詢正式 DB。
3. [ ] 確定 DataSyncRun、checkpoint、版本／availability、gap、entitlement schema；提供可回滾 migration 計畫並等待核准。
4. [ ] 先用隔離測試 DB 驗證 idempotent 回補、來源修訂、缺漏補抓、部分成功、429/Retry-After、休眠恢復、單例鎖、資料單位與 PIT cutoff。
5. [ ] 以有授權的小範圍建立 backfill dry-run 報告，列出請求量／速率／日期／儲存預估，取得批准後才執行正式資料回補。
6. [ ] 建立 Windows Task Scheduler 安裝／移除腳本、服務帳戶、啟停、心跳、輪替 log 及 resume 驗收；不將 secret 寫入腳本。
7. [ ] 驗收覆蓋率報告能找到缺漏，修補後 checkpoint 只前進至連續完整日期；失敗不得清除最後成功資料。
8. [ ] 形成每日資料健康報表與操作者 runbook，測試停機、重開、休眠、資料源限制及配額耗盡情境。

**P1 通過條件：** 來源權利與可回補範圍有核准證據；歷史／增量資料有可重現版本和明確時間欄位；可安全重啟與補漏；覆蓋率可量化；每日背景工作不阻塞即時查價；不得把 available_at 未知資料納入樣本外勝率。

## 8. 原始設計交付範圍（後續已擴充）

最初 P0/P1 設計階段未新增／套用 migration、未回補歷史資料、未啟動外部抓取或安裝 Task Scheduler，也未執行 P2～P6。使用者後續要求持續完成 V3，因此 P2 離線研究已另行執行並記錄於 docs/v3/V3_P2_REPORT.md；P1 migration、正式回補、外部排程與資料來源完整性仍未完成。

### 2026-11-19 補充

依使用者後續指示，已接續執行 P2 研究。為評估現有歷史資料可用度，僅對專案設定中的本機 MySQL 8.4.11 執行聚合 SELECT；未寫入、更新、刪除、migration 或觸發來源同步。實際 coverage 快照見 docs/v3/DATA_COVERAGE_REPORT.md。P1 schema migration、正式回補及 Windows 工作排程仍未執行。

