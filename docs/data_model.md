# Django ORM 資料模型與 P2／P4／新聞資料庫驗收

P0 將 MySQL 資料責任定案；P2 使用者指定的現有 XAMPP MariaDB 10.4.32 完成相同模型與 migration 驗收。資料庫引擎採 Django MySQL backend，mysqlclient driver；此結果不是 MySQL 8.4 測試結果。

## 關聯

    Instrument 1 ── * DailyPrice
    Instrument 1 ── * QuoteCache
    RefreshState 以 provider + scope 獨立識別，不綁定單一股票

## 資料表與欄位

| 模型／資料表 | 主要欄位 | 約束與責任 |
|---|---|---|
| Instrument／market_instrument | symbol VARCHAR(12)、name VARCHAR(100)、exchange VARCHAR(8)、asset_type VARCHAR(24)、currency CHAR(3)、lot_size、active | exchange + symbol 唯一；symbol 保留前導零；示範主檔只由管理命令明確載入 |
| DailyPrice／market_dailyprice | instrument_id、trade_date DATE、open/high/low/close DECIMAL(18,4) nullable、volume_shares BIGINT nullable、source、fetched_at | instrument + trade_date 唯一；成交量欄位只存股數；缺值存 NULL；instrument 使用 PROTECT |
| QuoteCache／market_quotecache | instrument_id、source、data_mode、price DECIMAL(18,4) nullable、trade_date nullable、last_trade_at、provider_asof、fetched_at、expires_at、last_attempt_at、last_error_code、status、market_state | instrument + source + data_mode 唯一；instrument 使用 PROTECT；DB check 約束價格與狀態相符 |
| CompanyFundamentalSnapshot／market_companyfundamentalsnapshot | instrument_id、metrics JSON、source_urls JSON、source_dates JSON、fetched_at、status | 每個 Instrument 一份最新官方基本面快照；日營收、損益、估值、股利分欄保存；來源欄位缺漏為 null，不改成零 |
| MarketFundamentalSyncState／market_fundamentalsyncstate | exchange、attempt/success/next time、status、source_status JSON、fetched_rows、updated_instruments、last_error_code | 每個市場一列，批次同步去重與失敗退避；來源部分失敗保留快照內各欄 last-good |
| RefreshState／market_refreshstate | provider、scope、lease_until、lease_token、next_retry_at、last_success_at、last_error_code、updated_at | provider + scope 唯一；P4 token 防止逾期 worker 寫入 |

全部主鍵為 Django BigAutoField。DateTimeField 以 UTC timezone-aware 方式存取；trade_date 僅為來源日期，不以擷取時間代替。DailyPrice.fetched_at 必填。QuoteCache 的成功時間、交易日期、到期時間可空；last_attempt_at 必填。

基本面官方來源按交易市場分開，每 12 小時背景批次取得，失敗時 30 分鐘後重試；視圖 API 不連外。`metrics.profit.period_basis="year_to_date"` 標記申報期的累計損益與 EPS，避免把年初至今累計誤當單季。各來源資料日期與快照擷取時間分開保存。分時 `MinuteCandle` 與公司基本面均依 Instrument 外鍵定位，因此同代碼不同市場不共用資料。

QuoteCache.data_mode enum 為 demo、after_hours；status 為 ok、stale、update_failed、unavailable；market_state 為 open、closed、unknown。沒有價格只能標 unavailable；失敗更新保留最後成功價格並更新錯誤狀態。

## 索引、外鍵與冪等政策

- Instrument(exchange, symbol)、DailyPrice(instrument, trade_date)、QuoteCache(instrument, source, data_mode)、RefreshState(provider, scope) 為具名聯合唯一限制。
- Instrument 有 active + asset_type + symbol 查詢索引。
- DailyPrice.volume_shares 的 DB check 接受 NULL 或非負整數；QuoteCache 價格必須為正數，status 與 price 可空性需一致。
- 刪除被行情引用的 Instrument 受 PROTECT 阻擋；停用以 active=false 表示，不物理刪除。
- load_demo 以 get_or_create 寫入固定示範資料。它不覆寫同代碼既有名稱、狀態或非示範 QuoteCache，重複執行不增加重複資料。
- record_quote_update 在 transaction.atomic 與 select_for_update 內更新快取。舊 attempt 不覆蓋較新 attempt；較舊成功回應不替換價格；失敗狀態保留 last good price。

## P4 官方盤後資料寫入

- `RefreshState(provider="OpenDataProvider", scope="latest")` 以 MySQL 唯一列共享全站 90 秒租約。短交易以 `select_for_update` 取得／續接租約並設定隨機 `lease_token`；CSV 網路請求及解析均在 transaction 外。
- 套用來源前，第二個短交易鎖定 RefreshState 並要求 token 相同、租約仍有效，再一次性 upsert 公司主檔、DailyPrice、QuoteCache 和成功狀態。舊 worker token 不符時完全不寫入；來源日期較既有最大日舊時整批拒絕。
- 普通股主檔按官方上市公司主檔的代碼白名單載入，排除 `-DR`。資料代碼始終是字串。成交量欄位 `volume_shares` 單位為股；每日 OHLC 以 Decimal 欄位保存。
- 同一 `instrument + trade_date` 的 DailyPrice 以唯一約束及 bulk upsert 冪等更新；缺價為 NULL。QuoteCache 只更新有正收盤價的普通股；沒有有效價時不寫 0，也不以 DemoProvider 替代。
- 刷新失敗更新全站狀態與有價快取錯誤碼／`update_failed`，但不改最後成功的價格、`trade_date`、`fetched_at`。429 冷卻保留來源 Retry-After，且不得短於 30 分鐘。

## P4 XAMPP 實測資料

執行 `python manage.py migrate --noinput` 後，`market.0002_refreshstate_lease_token` 已在既有 `stock_site` 套用；未刪除或清空任何表。真實官方同步來源日期為 2026-10-08，寫入 1,082 筆 OpenDataProvider 日行情、1,079 筆有收盤價的盤後報價與 1,085 個 active 普通股 Instrument；DemoProvider 的 4 筆示範快取仍保留，但 quote API 不會回退使用它們。ETF 0050／00400A 與 TDR 9105／9110 不在 active 普通股名單。整合測試使用 test_stock_site_disposable，測後確認該測試 schema 不存在。

本輪仍只使用本機 XAMPP MariaDB 10.4.32 與 Django 4.2.30。計畫目標 Django 5.2／MySQL 8.4 尚未在此環境測試；正式部署升級與驗收留待 P5，不宣稱已驗證。

## 全球新聞持久化

目前 P6 本機工作區沿用隔離 MySQL 8.4.11 runtime；全球新聞接入新增 migration `0006_globalnewssyncstate_globalnewsevent_and_more` 建立四張全球新聞表。它不修改既有行情表、行情快取或股票主檔。2026-11-18 實際套用後有 95 篇來源文章、90 個去重事件、4 個來源狀態與 8 筆同步 log；詳見 [`REVIEW.md`](../REVIEW.md)。

| 模型／資料表 | 主要欄位 | 約束與責任 |
|---|---|---|
| GlobalNewsEvent／market_globalnewsevent | event_key、title、category、summary_zh、fact_codes JSON、published_at | 新增事件優先以足夠長的正規化原文內文 SHA-256 合併標題變體；僅標題時以標題雜湊保守識別。保存去重事件及規則證據代碼。 |
| GlobalNewsArticle／market_globalnewsarticle | event_id、source_key/name、title、source_text、original_url、url_sha256、published_at、fetched_at | source_key + URL SHA-256 唯一；保留各原始發布者連結、標題及可用原文證據；更正時替換同 URL 內容。 |
| GlobalNewsSyncState／market_globalnewssyncstate | source_key、feed_url、attempt/success/next time、ETag、HTTP/error、failure_count、筆數 | 每來源唯一列；15 分鐘 due time 與錯誤退避持久化，失敗時不刪除既有文章。 |
| GlobalNewsSyncLog／market_globalnewssynclog | source key/name、started/finished、status、HTTP、fetched/inserted/duplicate、error_code | 每次每來源同步一筆，供查核背景排程及零新增成功。 |

日期時間以 timezone-aware UTC 存 MySQL，API 轉換為 Asia/Taipei `+08:00`。RSS 僅保存繁中摘要及可識別事實代碼，不保存或向前端重送完整文章。

## 股票評估與修訂（migrations 0010–0011）

| 模型／資料表 | 主要欄位 | 約束與責任 |
|---|---|---|
| StockEvaluation／market_stockevaluation | instrument_id、news/entry status、input/requested hash、snapshot/result JSON、data_as_of、news_expires_at、evaluated_at、version、calculation_count、change_reason、lease_until | 每個 Instrument（市場＋代碼）唯一一列，同時作共用佇列與最近結果；不以每次 API GET 建立新工作。新聞、進場欄位分開保存；`news_expires_at` 保存相關事件最早離開近 7 日窗的時間。 |
| StockEvaluationRevision／market_stockevaluationrevision | evaluation_id、kind、version、input_hash、data_as_of、evaluated_at、change_reason、result JSON | 每種評估每個 version 唯一；保留最近 50 版，供回查首次評估、新證據、更正及統計窗到期原因。 |
| YahooStockNewsArticle／market_yahoostocknewsarticle | instrument_id、item_key、title、summary、original_url、claim_status、sentiment、confidence、score、evidence_terms、include_in_overall | item_key 為原文 URL 雜湊；標題更換仍更新同事件，否認／更正可以清除方向分數。 |

API 選股時計算本機來源指紋，若與保存版本相同只讀舊結果；來源同步可主動將變更的全球事件、個股 RSS、重大訊息及公司關聯欄位送入對應股票的共用待辦。worker 每輪檢查 `news_expires_at`，只對輸入確實因七日窗改變的股票重彙總。worker 計算期間再次比對請求與實際輸入雜湊，過舊結果不寫回。即時逐筆報價不使新聞重算。

## 盤中分鐘K與進場評估（migration 0012）

| 模型／資料表 | 主要欄位 | 約束與責任 |
|---|---|---|
| MinuteCandle／market_minutecandle | instrument_id、started_at、trade_date、OHLC DECIMAL(18,4)、volume_lots、source、completed | 股票＋分鐘起始時間唯一；僅保存供應商發布且完整收完的整股分鐘K；張為成交量單位，未成交分鐘不補列。 |
| MinuteCandleSyncState／market_minutecandlesyncstate | instrument_id、status、日內／歷史成功時間、next_attempt_at、latest_completed_at、history_data_start/end、row_count、last_error_code | 每檔一列；失敗不刪除舊分鐘K，保存最後成功資料日期與錯誤碼。 |
| MinuteCandleSubscription／market_minutecandlesubscription | instrument_id、active_until、last_seen_at | 每檔至多一列；由選股讀結果時續租 180 秒，供背景 worker 只刷新正在查看的股票。 |

`StockEvaluation.entry_input_hash` 對規則版本及保存的完整分鐘輸入計算 SHA-256。新 K 或歷史列更正才重排一次；重複 API GET、相同 K 或逐筆 quote 不會增加 `entry_calculation_count`。`StockEvaluationRevision` 保存每次進場判斷的完整結果、計算時間、資料截至時間與變更原因。分鐘規則及回測假設見 [`intraday_entry_rules.md`](intraday_entry_rules.md)。

## 遷移範圍與 XAMPP 實際結果

P2 只在新建的專案 schema stock_site 套用 migration。遷移建立 django_content_type、django_migrations 與四張 market_* 表。實測 stock_site 有 4 個 Instrument、4 個 DemoProvider demo QuoteCache、0 筆 DailyPrice；測試用的 test_stock_site_disposable 於 pytest teardown 後刪除。沒有修改其他 schema。

實際版本是 XAMPP MariaDB 10.4.32、Django 4.2.30、mysqlclient 2.3.0。Django 5.2 不支援本機 MariaDB 10.4，故依使用者指示使用 Django 4.2。該 Django 版本已停止安全支援，正式部署前需升級資料庫與 Django。P2 不宣稱通過 MySQL 8.4 驗收。
