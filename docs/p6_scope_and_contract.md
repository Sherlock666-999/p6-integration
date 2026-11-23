# P6 即時行情本機範圍與契約

## 計畫依據與界線

本工作副本依《PROJECT_PLAN.md》1.0（2026-10-11）第 15 節 P6「即時行情擴充」執行。P6 是受控行情串接，不是雲端發布。預設仍使用 P4 的 TWSE 盤後資料與既有手動試算。即時資料只在明確設定 Fugle provider、後端 API key 與相應使用權後啟用；公開展示授權未提供前不得向訪客公開轉送行情。

## 2026-10-13 使用者需求更新（前端 REST 子項）

以下補充目前 P6 後端修正之後的前端範圍，不改寫 `PROJECT_PLAN.md` 或已完成的後端契約。後端反例複驗已通過並允許開始本子項；完成後仍須由檢驗對話檢查。本項只涵蓋 REST 前端與可重現日資料排名，不代表 P6 或整體產品已完成。

- 不做產品自選股、會員、ETF 或上櫃功能；原先「最多五檔自選」不再屬於產品範圍。`ProviderSymbolUse` 僅是後端 provider 活躍標的追蹤，不能當成使用者自選清單。
- 保留現有搜尋、行情、歷史圖表及試算介面。P6 REST 只更新使用者查詢的股票及常駐熱門榜五檔，依 symbol 去重；選中股票每 5 秒、其他熱門股每 18 秒輪詢。這是在 Fugle 文件所列 60 次／分鐘額度、專案 45 次／分鐘上限及全站最小間隔 2 秒下的預算安排：最壞每分鐘約 28.7 次上游報價，另有最多 12 次選中股變價後試算請求，仍低於本機 API 60 次／分鐘限制。各請求由單一計時器序列處理，至少間隔 2 秒，不重疊；上游 `Retry-After` 會延後全體行情輪詢。隱藏分頁暫停，恢復時排序並分隔補取。不掃描全市場，不使用 WebSocket、付費 snapshot／actives／movers。
- 熱門五檔使用免費、可重現的 P4 `OpenDataProvider` `DailyPrice`：取 TWSE active 普通股最近可用交易日的成交量前五名，不含 ETF、TPEX、無成交量資料及非官方／fixture rows。API 與畫面顯示實際日期、來源及「成交量」依據，並標示這是日資料排名而非盤中熱度。沒有可核實資料時顯示空排名，不建立假資料。Fixture 只將行情標為示範資料。
- 保留歷史圖表、實際累積資料日期／筆數及資料不足提示；切換股票正確載入資料，不製造歷史資料。無 key 時可驗 Fixture chart 與正常盤後資料回歸；2026-10-13 已在私人本機實際驗證 Fugle 日線／即時 API 與 MySQL cache，瀏覽器 live 複驗及真實輪詢節奏仍待完成。
- 移除買價旁 `apply-buy-quote` 按鈕、其 JS 綁定／啟用邏輯及過時提示，只保留行情區「套用行情價格」入口。買價使用現有欄寬，不重做其他版面。
- 使用者明確按行情區「套用行情價格」後才跟隨該股票的有效行情；只有 source status 成功、價格符合一般股票級距、provider 日期與最後成交日期一致且快取未過期時，變價才會更新買價及來源時間快照並觸發既有 debounce 試算。輸入框只 pulse 一次，尊重 `prefers-reduced-motion`，不搶焦點。空欄不自動填價；手動改價停止跟隨並標為手動；切換股票保留舊買價，直到再次明確套用。價格未變、失敗／過期／無成交、舊回應或其他 symbol 不得覆寫價格。只保留行情區一個「套用行情價格」入口。
- P6 使用隔離端口與資料庫，保持 P5 8123 不變。每個可驗子項完成後通知檢驗對話，等待通過／修正指令；P5 與雲端發布另待後續授權，不建立帳號、不接受條款、不付費。

REST fixture 僅為測試／示範資料，`source=FixtureIntradayProvider`、`data_mode=demo`。它不能標成即時行情或盤中成交。即時服務不建立常駐 collector、不於 worker 啟動時抓行情、不呼叫前端第三方 API，也不增加會員、ETF、上櫃或下單功能。

## 官方契約核對

- Fugle v1.0 股票日內報價：`GET https://api.fugle.tw/marketdata/v1.0/stock/intraday/quote/{symbol}`，後端以 `X-API-KEY` header 驗證。只使用股票代碼 path；host 固定為官方 HTTPS host。
- `lastTrade.price`／`lastTrade.time` 是最後實際成交價格及時間；不以可能包含試撮的 `lastPrice`、`lastTrial` 或 `previousClose` 替代。`lastUpdated` 是來源更新時間（epoch 微秒），`date` 是來源日期。`fetched_at` 另記本機收到回應時間。
- 專案按 Fugle 基本方案文件的 60 次／分鐘設定 REST 防護上限；預設 45 次／分鐘且每次至少相隔 2 秒，兩項共同生效，所以預設間隔實際最多 30 次／分鐘。全站 REST 活躍標的預設上限為 50，允許明確設定為 1–500。這是 provider 的全站保護設定，與產品五檔熱門榜展示數及 Fugle WebSocket 訂閱額度分開計算；前端僅追蹤當前查詢股票與五檔排名，最多六個 distinct symbol。未加入熱門股批次呼叫。
- Fugle 規範禁止未授權轉接、出售或再授權交易資訊。無公開展示授權時，即時模式僅供受控本機驗證；公開模式預設關閉。

參考：

- https://developer.fugle.tw/docs/data/http-api/intraday/quote/
- https://developer.fugle.tw/docs/data/http-api/getting-started/
- https://developer.fugle.tw/docs/pricing/
- https://developer.fugle.tw/docs/data/intro/
- https://developer.fugle.tw/docs/key/
- https://developer.fugle.tw/docs/data/error_codes/

## P6 API 欄位

`GET /api/v1/intraday/quotes/{symbol}/` 回傳字串價格與 ISO 8601 UTC 時間；沒有 lastTrade 時價格為 `null`，不回退到試撮、昨收或即時快照：

| 欄位 | 意義 |
|---|---|
| `price` | 最後實際成交價，十進位字串；無成交時為 null |
| `trade_date` | `last_trade_at` 在 Asia/Taipei 的日期 |
| `provider_date` | provider 回應頂層 `date` |
| `last_trade_at` | `lastTrade.time`，epoch 微秒轉成 UTC ISO 時間 |
| `provider_asof` | `lastUpdated`，epoch 微秒轉成 UTC ISO 時間 |
| `fetched_at` | 本機成功讀取 provider 回應的時間 |
| `expires_at` | 共用快取有效期限；前端只使用未過期資料帶入及跟隨 |
| `source`, `data_mode` | provider 名稱及 `realtime`／`demo` 模式 |
| `status`, `refresh_status`, `last_error_code` | 最新資料、刷新結果及可辨識的錯誤代碼 |
| `market_state`, `is_trial`, `is_close`, `is_delayed_close` | provider 原始狀態旗標的受限映射 |

`GET /api/v1/intraday/hot/` 回傳以最近可用日期、`OpenDataProvider` TWSE 普通股 `DailyPrice.volume_shares` 排序的最多五筆資料；`rank_date`、`ranking_basis=volume_shares`、`source`、symbol/name/exchange/成交量/收盤價同時回傳。資料不存在時回空 results 與 null rank_date，不回退或偽造排名。盤後模式仍使用原 `/api/v1/quotes/{symbol}/`，不執行高頻輪詢。P6 API 不更改買價、不更改計算核心；行情套用只能由使用者明確操作。

## 設定

| 環境變數 | 預設 | 用途 |
|---|---:|---|
| `INTRADAY_QUOTE_MODE` | `disabled` | `disabled`、`fixture` 或 `fugle` |
| `FUGLE_API_KEY` | 空 | 只讀取後端環境；不得放進 HTML、JS 或版本庫 |
| `INTRADAY_PUBLIC_REALTIME_AUTHORIZED` | `0` | 公開環境需在取得相應授權後才可明確設為 1 |
| `INTRADAY_TIMEOUT_SECONDS` | 5 | 單次 REST timeout，允許 1–30 秒 |
| `INTRADAY_QUOTE_TTL_SECONDS` | 5 | 全站共用 quote cache TTL，允許 1–300 秒；配合選中股票 5 秒輪詢 |
| `INTRADAY_MAX_REQUESTS_PER_MINUTE` | 45 | provider 全站資料庫限流；應低於帳號方案上限 |
| `INTRADAY_MIN_REQUEST_INTERVAL_SECONDS` | 2 | provider 全站請求間隔 |
| `INTRADAY_MAX_ACTIVE_SYMBOLS` | 50 | provider 全站 REST 活躍標的上限，允許 1–500；不同於產品五檔自選／展示上限及 WebSocket 訂閱上限 |
| `INTRADAY_ACTIVE_SYMBOL_SECONDS` | 60 | 以使用者後端請求續租可見標的；閒置後釋放額度 |
| `INTRADAY_AFTER_CLOSE_RETRY_SECONDS` | 30 | 13:30 後未確認最終收盤回應的快取重試秒數，允許 5–600 |
| `HISTORICAL_CACHE_TTL_SECONDS` | 3600 | Fugle 歷史日線快取期限，允許 60–86400 秒 |
| `HISTORICAL_PUBLIC_DATA_AUTHORIZED` | `0` | production 的 Fugle 歷史資料公開展示授權旗標；私用本機驗證不代表公開授權 |

## Fugle 歷史日線接入

- `INTRADAY_QUOTE_MODE=fugle` 時，`GET /api/v1/history/{symbol}/` 使用後端 `FugleHistoricalProvider`；`disabled`／`fixture` 保留原 `DailyPrice` 盤後來源，不生成 demo 歷史資料。API key 僅由後端 `.env` 讀取並放在 `X-API-KEY` header，不送到瀏覽器。
- 即時及歷史 provider 共用拒絕 HTTP redirect 的 urllib transport，避免將 `X-API-KEY` 轉送至重新導向目的地；使用 Python 預設 HTTPS handler 與 TLS 憑證／主機名稱驗證。
- provider 只呼叫固定 HTTPS host 的官方 daily candles endpoint，使用 daily、unadjusted 欄位，單次日期範圍向前 364 日，小於官方單次查詢一年限制。解析會拒絕錯誤股票、日期、時間框架、重複日期、超界 OHLC／成交量或不一致的高低價。
- `HistoricalSeriesCache` 保存來源、時間框架、調整方式、更新狀態、期限、錯誤及資料日期範圍；`HistoricalCandle` 以 series/date 唯一鍵保存資料。成功回應以 transaction 取代 series rows；失敗保留最後成功 rows。404 明確表示目前沒有該區間資料；空回應不會清除已有資料。
- 每個 symbol 使用 DB lease 防止重複刷新。歷史與即時報價共用 Fugle 的 45 次／分鐘專案上限、每次至少 2 秒、90 秒內有效標的追蹤及全站 Retry-After／cooldown；不對上游隱藏重試。錯誤回應保留資料並明確回傳 `refresh_status` 與可重試時間。
- 私人本機連線可以由使用者自行設定 Fugle key 並驗證。production 預設不允許公開歷史內容；須另設 `HISTORICAL_PUBLIC_DATA_AUTHORIZED=1` 才能啟用。個人 key 或可連線不等於允許公眾展示／再散布。

## 快取、失敗與收盤規則

- 以 `(provider, symbol)` DB lease 合併併發刷新；各 worker 共用同一快取與 lease。DB transaction 不包住網路請求。
- provider 控制列以資料庫鎖序列化全站 REST 活躍標的、分鐘額度及最小間隔。活躍標的按過期時間釋放；不可把產品五檔自選／展示限制當作 provider 的 REST 活躍標的上限。
- 401／403 以 60 分鐘退避；429 相對秒數從收到失敗時起算，HTTP-date 使用來源絕對期限，尊重可由資料庫時間欄位表示的長間隔，只在 datetime 可表示邊界飽和。重疊請求的失敗只延長、不縮短現有全站期限；連線、timeout 與格式錯誤至少退避 30 秒。單次請求不做隱藏重試。
- 失敗保留最後成功成交資料；較舊的來源日期、`lastUpdated`、成交時間或較舊 fetch 回應不得覆寫新資料。沒有成交時 status 為 `no_trade`，價格只可能是資料庫已保存的最後實際成交，時間與日期仍指向該筆成交。
- 13:30（Asia/Taipei）後，只有 `is_close=true`、非延遲／非試撮、有正的最後成交價，且 provider 日期等於成交日期的來源回應才可成為正式收盤快取。weekday 收盤快取可跨午夜及週末保留到下一個平日 09:00（Asia/Taipei）；到點即恢復確認，不改寫來源日期、成交日期、價格或 `fetched_at`。後端即使收到直接 API 請求，也不得在保留期間重抓上游。失敗、延遲、試撮、無成交、日期未知／不一致或其他非正式回應都會解除保留並依 TTL、共享退避重試。未嘗試過的快取以 `last_attempt_at=null` 表示；不得自行填入收盤價、收盤時間或來源日期。09:00 是專案排程檢查點，不含交易所休市日曆，不代表當天必定開市或已取得新行情。
- Fixture 使用台北日曆日期，預設成交價為合法普通股級距價格 `123.50`，可直接送入既有計算核心；來源仍明確標示 `FixtureIntradayProvider`／`demo`，不得當成即時行情。
- 瀏覽器僅輪詢自己的 Django API；只輪詢目前選中的股票與熱門榜五檔，按 symbol 去重。選中股 5 秒、其他熱門股 18 秒，每筆上游請求至少相隔 2 秒。切到隱藏分頁即停止計時器，重新顯示後依序補取；收到 `Retry-After` 或共享退避時暫停整體排程。價格跟隨只由明確「套用行情價格」啟動；無效或過期行情不可更新買價。

## 驗收對照

| 案例 | 預期 |
|---|---|
| Fugle fixture | lastTrade 與 lastTrial 價格不同；只採 lastTrade，mode 為 demo |
| 無成交資料 | lastTrade null；不拿 lastPrice、lastTrial、previousClose 冒充成交 |
| 時間欄位 | epoch 微秒精確轉換；缺欄、bool、超界、舊交易日皆拒絕或保留舊值 |
| HTTP 401/403 | 錯誤碼可辨識、保留最後成功值、暫停呼叫 |
| HTTP 429 | 延遲 10 秒才收到的相對 `Retry-After: 600` 至少冷卻到接收時間後 600 秒；HTTP-date 保留絕對期限；90 日值完整保留；超出 datetime 範圍時安全飽和；重疊失敗不縮短期限 |
| Timeout／無效 JSON | 一次呼叫即退出、退避、保留最後成功值 |
| 同股並發 | 同一全站 cache／lease；上游只呼叫一次 |
| 全站限制 | 以獨立可調 provider REST 活躍標的上限、每分鐘額度及最小間隔由 DB 限制；不將五檔自選／展示上限套用為 REST 上限 |
| 舊回應 | 不覆寫較新 provider_asof、成交時間、來源日期或 fetched_at |
| 13:30 後／NCL01 | 未確認的延遲／舊日期回應及 timeout 在設定冷卻後重試；有效正式 weekday close 跨午夜／週末保留到下一平日 09:00，再以來源重新確認 |
| NCL01 收盤快取跨日 | 正式 weekday close 經過午夜／週末；09:00 前零上游請求，09:00 恢復檢查，原來源日期與擷取時間不變；失敗／延遲／未知日期不得持續保留 |
| API key 缺失 | 不呼叫網路；明確顯示未設定，盤後／手動計算仍可用 |
| 公開權限 | 預設即時模式 disabled；未授權的 production fugle 模式拒絕啟動 |

私人 Fugle key 保存在被 Git 忽略的 `.env`，quote/history 權限已核實；先前本機 live quote/history API 均曾 HTTP 200，MySQL cache 有實際來源資料。2026-10-13 最新 history refresh 嘗試回 `UPSTREAM_CONNECTION_FAILED`，API 保留 241 根既有歷史列並回報錯誤；quote API 回成功快取。瀏覽器 live 操作、後續 history refresh 成功重試、免費方案多標的輪詢頻率及公開展示／再散布授權仍待核驗；個人 API key 不作公開行情展示依據。
