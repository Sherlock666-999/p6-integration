# 台股觀測室 v1.1 JSON API 契約

2026-11-20新增獨立`/api/v3/`唯讀研究狀態端點，契約見 [V3_API_STATUS_CONTRACT.md](v3/V3_API_STATUS_CONTRACT.md)。v1語意未更動；V3尚無核准模型，預測值皆null，不能把既有規則摘要當成V3統計預測。

本文件描述目前啟用的行情及新聞評估 API。v1.1 已移除交易成本計算頁、`/calculation-guide/`、`POST /api/v1/calculate/` 與計算專用 CSRF token API。歷史 P1 規則和驗收紀錄保留在 `docs/calculation_rules.md`、`TASKS.md` 與 `REVIEW.md`，不代表它們仍是線上功能。

API 根路徑為 `/api/v1/`。目前所有產品 API 都是同網域 GET；價格用十進位字串，成交股數用整數，日期用 ISO 8601 日期，時間用 UTC ISO 8601 字串。缺少的上游欄位以 `null` 表示，不以 0 代替。錯誤均使用 JSON `error` envelope。

## 路由

| 方法與路徑 | 回應內容 | 失敗行為 |
|---|---|---|
| `GET /api/v1/instruments/?q=2330` | 最多 20 檔 active 上市普通股；回 `symbol`、`name`、`exchange`、`asset_type`、`count` | q 超過 50 字回 400；資料庫不可用回 503 |
| `GET /api/v1/intraday/hot/` | 最近可用來源日的 OpenDataProvider 成交量排行，最多五檔；非盤中熱度排行 | 沒有可核實資料回空清單；來源更新失敗保留已保存排名並揭露錯誤／重試狀態 |
| `GET /api/v1/quotes/{symbol}/` | TWSE 盤後報價快取 | 股票代碼格式錯誤回 400；未知普通股回 404；沒有快取報價或資料庫不可用回 503 |
| `GET /api/v1/intraday/quotes/{symbol}/` | 僅於明確啟用即時模式時查詢 Fugle 報價，回來源、成交日期、來源日期、最後成交時間、擷取時間、快取期限及市場狀態 | 未設定金鑰、未授權、上游失敗或資料庫不可用時回受控錯誤；可重試時提供 `Retry-After` |
| `GET /api/v1/intraday/analysis/{symbol}/?market=TWSE` | 讀取所選上市／上櫃股票最近保存的盤中評級與評估版本；建立背景分鐘K訂閱，不在選股請求中呼叫行情來源 | market 非 TWSE/TPEX 回 400；未知普通股回 404；資料庫失敗回 503 |
| `GET /api/v1/history/{symbol}/?limit=60` | 最近 1–500 筆已保存日線，`results` 依日期升冪排列；每列含 OHLC 和成交股數 | limit 不合法回 400；未知普通股回 404；上游失敗保留已保存資料並揭露狀態 |
| `GET /healthz` | `{"status":"ok"}`；不查資料庫 | 非 GET 回 405 |
| `GET /readyz` | 以資料庫 `SELECT 1` 檢查可用性 | 資料庫不可用回 503 `DATABASE_UNAVAILABLE`；非 GET 回 405 |

## 即時報價欄位

`GET /api/v1/intraday/quotes/{symbol}/` 成功時回 `symbol`、`price`、`trade_date`、`provider_date`、`last_trade_at`、`provider_asof`、`fetched_at`、`expires_at`、`source`、`data_mode`、`status`、`refresh_status`、`market_state`、`is_trial`、`is_close`、`is_delayed_close`、`last_error_code` 與 `retry_after_seconds`。價格為字串；時間若有提供為 UTC ISO 8601 字串。

正式即時價須標示真實 provider 與 `data_mode="realtime"`。`FixtureIntradayProvider` 只用於明確啟用的示範環境，必須標示為示範資料；正式資料不可由 fixture 或 `DemoProvider` 回退。瀏覽器不取得 Fugle API 金鑰。即時服務維持既有快取、共享 provider 間隔、限流、重試與最後有效值保留行為；失敗狀態不能被顯示為刷新成功。

盤後 quote 的 `source`、`data_mode`、`trade_date`、`fetched_at` 與 `service_status` 說明實際來源及快取狀態。OpenDataProvider 來源時間欄位若未提供，回 `null`。API 不以 DemoProvider 假裝真實行情。

## 歷史 OHLCV 欄位

`GET /api/v1/history/{symbol}/?limit=N` 回應外層包含 `symbol`、`count`、`start_date`、`end_date`、`available_count`、`available_start_date`、`available_end_date`、`source`、`data_mode`、`status`、`refresh_status`、`last_error_code`、`retry_after_seconds`、`fetched_at`、`expires_at` 和 `results`。

每個 `results` 項目包含：

- `trade_date`：交易日期字串。
- `open`、`high`、`low`、`close`：兩位小數的價格十進位字串或 `null`（沿用現行序列化格式）。
- `volume_shares`：整數股數或 `null`。前端依 1 張 = 1,000 股換算為張數顯示；資料庫和 API 仍保留原股數。
- `source`：該列實際資料來源。

`count` 和 `start_date`／`end_date` 描述本次回傳子集；`available_count` 和 `available_start_date`／`available_end_date` 描述完整保存範圍。歷史刷新失敗時不清除最後成功的 candles，回應必須保留錯誤狀態和最後取得時間。DemoProvider 不製造歷史資料。

## 搜尋、排名與資料日期

搜尋僅回傳 active 上市普通股，最多 20 筆；代碼完全相符優先，其次代碼前綴、名稱包含，再依 symbol／exchange 升冪。股票代碼以字串儲存，保留前導零。相同代碼跨市場時，單一股票 endpoint 依 exchange 升冪選第一筆。

熱門股以最近可用來源日的 `volume_shares` 遞減排序，symbol／exchange 升冪決勝，回最多五筆。回應明示 `rank_date`、`ranking_basis="volume_shares"` 和 provider。這不是盤中熱度，不以示範資料補排名。

前端目前每 5 秒輪詢選中股票、約每 18 秒輪詢可見熱門股，並遵從伺服器 `Retry-After`、provider 最小間隔及頁籤可見狀態。熱門排名約每 90 秒更新一次；所有實際請求仍受後端共享快取、provider 控制及 API rate limit 限制。歷史日線只在換股或明確重新整理時讀取，不會冒充分鐘線。

## 盤中進場評估

`GET /api/v1/intraday/analysis/{symbol}/?market=TWSE` 回 `symbol`、`market`、`instrument_name`、`poll_after_seconds`、`sync` 與 `evaluation`。`evaluation` 包含 `status`、`version`、`calculation_count`、`data_as_of`、`evaluated_at`、`change_reason` 及保存的 `result`。選股直接顯示 MySQL 最近結果；沒有結果時只排一個背景工作。輸入分鐘列指紋未變時重複點選不增加計算次數。

`result` 可包含 `rating`（極度不推薦／不推薦／普通／推薦／極度推薦）、`last_session_rating`、`confidence`、`confidence_reason`、`rules_version`、`validity_period`、`reasons`、`main_risks`、`continuation_risk`、`invalidation`、`missing`、`data_as_of`、`market_state`、量價 `metrics` 及 `backtest`。另有 `preliminary_rating`／`preliminary_last_session_rating`（個股量價暫估）、`composite`（五級綜合結果、規則版、信心、缺項與風險上限）、`market`（市場指數方向與理由）、`institutions`（官方法人明細、分母日期與來源）、`news_signal`（已保存且合格的直接短期事件）及 `model_validation_status`。資料不足或過期時綜合 `rating=null` 並回報缺項；信心回「待驗證」，不提供機率。

`sync` 回最近完成 K 時間、90 日回補資料日期範圍、保存列數、同步狀態、錯誤碼及 `volume_unit="張（整股分鐘K）"`；另含 `market_index`（`IX0001`／`IX0043`、同步狀態、最後完成時間、列數、`turnover_unit="新臺幣元／分鐘"`）及 `institutional_flow`（最新官方資料日、最近成功時間、HTTP 狀態與當日發布註記）。1 分 K 時戳是 K 起始時間；後端只保留起始時間加一分鐘不晚於擷取時間的列。歷史及日內分鐘資料共用 `FugleRestProvider` 的每分鐘額度和請求間隔。其資料單位和時間語義以 [Fugle Intraday Candles](https://developer.fugle.tw/docs/data/http-api/intraday/candles/) 及 [Fugle Historical Candles](https://developer.fugle.tw/docs/data/http-api/historical/candles/) 為準。

### 綜合進場 v2 因子

- `market` 將上市普通股配至 `IX0001`、上櫃普通股配至 `IX0043`；分鐘指數成交量是新臺幣成交金額。`institutions` 只保存外陸資（不含外資自營商）、投信、自營商（自行＋避險）三種互斥類別，不重複加總交易所總計。
- `institutions.five_day_net_volume_ratio` 只有在最近五個法人交易日都有全日成交股數時才是字串數值。分母先用日期與 provider 完整一致的 `DailyPrice`，不足時用一份完整 Fugle 未還原日 K 快取；來源、單位與五個實際日期分別在 `volume_basis_source`、`volume_basis_unit`、`volume_basis_dates`。若分母不全，該比率及五日分母均為 `null`，`status="partial"`，不得以部分日期計算。
- `composite` 需要個股量價、大盤、法人及已保存新聞評估四項輸入。任一來源過期、不足或等待評估時不產生綜合級別，保留 `preliminary_rating` 並回明確缺項。即使四項齊全，`confidence="待驗證"`，目前只將 v1 量價回測作 baseline；v2 需累積 point-in-time 影子資料後再做時間向前比較。不得把現有歷史新聞回填至其發布前的日期。

固定評級、續跌降級、時間切分、下一根可成交 K 假設與回測欄位詳見 [`intraday_entry_rules.md`](intraday_entry_rules.md)。回測只有本機已保存分鐘資料的盤中 30 根成交 K 範圍；它不代表新聞加權、明日區間、隔日或中長期策略已驗證。

## 下一交易日買入區間

`GET /api/v1/intraday/next-range/{symbol}/?market=TWSE|TPEX` 僅讀現有 MySQL 日線與該市場官方年度交易日表，不觸發歷史行情或報價同步。回傳有效日期、前一交易日基準、單一日線來源與資料時間、`next-session-zone-v1` 固定規則區間、交易行事曆來源、失效條件、成本假設及訓練／樣本外統計。

`status="ready"` 才提供 `range.lower`、`range.upper`。日線沒有對齊前一官方交易日、OHLC 不完整、歷史不足或官方行事曆無法解析時 `range=null` 並附狀態與原因。回測分開列觸及、合理成交、成交後成本報酬、平均與最差最大不利幅度及缺少的下一交易日 K 數；日線不能確認的成交順序不列合理成交。此研究仍為試用狀態，信心待驗證，不回傳上漲機率。完整公式與成交假設見 [`next_session_buy_range.md`](next_session_buy_range.md)。

首頁標題依 `valid_for_date` 相對台北當日顯示「本日買入區間」或「下一交易日買入區間」。回測快取以股票代碼及完整日 OHLC 指紋隔離，不能讓同市場、同來源、同交易日的不同股票共用結果。

## 持有觀察與保存分時資料

| 方法與路徑 | 回應內容 | 失敗行為 |
|---|---|---|
| `GET /api/v1/holdings/{symbol}/?market=TWSE|TPEX` | 依市場＋股票代碼查保存日線、基本面快照、已存新聞評估與法人實績；回 `short_term`、`long_term`、`dip_buy` 及 `fundamental_sync` | `market` 非 TWSE/TPEX 回 400；找不到普通股回 404；DB 錯誤回 503。不在 GET 中呼叫來源 |
| `GET /api/v1/intraday/candles/{symbol}/?market=TWSE|TPEX` | 依市場＋代碼回最新交易日已收完分鐘 K、時間、來源、保存同步狀態、指數／法人上下文 | 無分鐘列回 HTTP 200 與 `status="missing"`、空 `rows` 和明確說明；未知股 404，DB 錯誤 503 |

`holdings` 的 `short_term` 為未來 1–5 個交易日資料摘要、風險規則與缺項；`long_term` 為 6–12 個月官方月營收、截至申報期的年初至今累計損益／EPS、估值、股利及來源日期／連結；`dip_buy` 為獨立的 60 根日線回檔觀察。各區塊均回規則版、`data_as_of`、`evaluated_at`、理由／風險／失效條件與 `missing`。資料不足不構成中性或推薦。

`intraday/candles` 回 `symbol`、`market`、`instrument_name`、`status`、`trade_date`、`data_as_of`、`fetched_at`、`source`、`volume_unit`、`rows`、`sync`、`market_context`、`institutional_flow` 及 `market_index_sync`。每筆真實 K 含 `started_at`、OHLC 字串與 `volume_lots` 整數；時間空隙由 `gap=true` 列表示，OHLCV 為 null。前端將時間轉成台北時間。狀態可能是 `current_session`、`stale`、`closed_session`、`latest_saved_session` 或 `missing`。這兩條 API 都只讀 MySQL；新聞／行情同步錯誤不清除已保存資料，也不代表目前市場仍在盤中。

官方資料的最新損益欄位以期別呈現並帶 `period_basis="year_to_date"`；畫面須標示「年初至今累計」，不得把累計數誤稱單季數。股利每股金額顯示至兩位小數，原始來源日期與提案狀態可追溯。回應保留缺值為 null，來源日期不等於背景取得時間。

## 錯誤與安全

錯誤 envelope：

```json
{"error":{"code":"DATABASE_UNAVAILABLE","message":"資料庫目前無法使用，請稍後再試。"}}
```

常見狀態碼：400 `INVALID_QUERY`、`INVALID_LIMIT`、`INVALID_SYMBOL`；404 `NOT_FOUND`、`INSTRUMENT_NOT_FOUND`；405 `METHOD_NOT_ALLOWED` 並帶 `Allow`；429 `RATE_LIMITED` 並帶 `Retry-After`；503 `DATABASE_UNAVAILABLE`、`QUOTE_UNAVAILABLE` 或 provider 專用錯誤。內部錯誤不回傳 traceback、SQL、密鑰或上游回應原文。

前端把 `RATE_LIMITED` 顯示為「查詢達到頻率限制」並按 `Retry-After` 自動重試，不會誤標成資料庫故障；資料庫不可用時另顯示「資料庫暫時不可用」。背景 worker 與已保存結果獨立運作，UI 收到錯誤不會清除資料庫 last-good。

所有 `/api/v1/` 請求使用程序內滑動視窗限流，以 `REMOTE_ADDR` 為 key，不信任任意 `X-Forwarded-For`。此限流在單一程序重啟後重設，不是跨 worker 的共享限流。客戶端仍只有 GET；新聞 GET 在首次評估或輸入變更時，會由服務端寫入共用評估佇列／結果快取，不提供客戶端任意寫資料的端點；CSRF middleware 仍維持 Django 預設設定。

## 驗收範圍

- API 契約以 `tests/test_api.py`、`tests/test_pages.py`、行情 provider 測試、`tests/test_stock_evaluations.py` 及 `tests/test_mysql_integration.py` 為準。MySQL 整合需有權限建立／移除明確 `test_` 前綴測試 schema。
- Fugle 金鑰只在後端環境設定；API JSON、HTML 和瀏覽器 JavaScript 均不得包含金鑰。
- 畫面可用真實最後成交價、日 OHLCV、Fugle 1 分鐘整股 OHLCV、TWSE／TPEx 指數分 K 與官方法人資料；進場顯示個股量價暫估和 `entry-composite-v3` 綜合暫估。可信新聞多空並存時會阻止上調但不單獨封頂；分開因子衝突才套普通上限，續跌風險仍可套不推薦上限。API 的 composite result 回起評級別、調整原因、最終級別及逐項風險上限是否實際改級。v3 尚未做共同因子的時間向前樣本外比較，信心維持「待驗證」。下一交易日區間與日線回測已接入但只屬固定規則試用；隔日評級及中長期策略未驗證。不得把可用指標或局部實站測試視為整體功能已驗證。
- P1 計算核心曾獨立驗證，已由 v1.1 移出產品，不再是目前 API／介面功能。

## 全球新聞

`GET /api/v1/news/?market=TWSE&symbol=2330&limit=30` 先讀取 MySQL 保存的最近評估，使用市場＋代碼隔離；不會在使用者請求期間連外抓取。輸入雜湊未變時沿用相同版本；首次無結果、新新聞／更正、規則版變更或近 7 日統計窗變動才合併排入背景工作。來源同步會將受影響的已評估股票定向入列；worker 週期性檢查近窗到期時間。`market` 可為 `TWSE`／`TPEX`，`symbol` 必須是該市場可用普通股代碼，`limit` 預設 30、有效範圍 1–60。錯誤回 400 `INVALID_SYMBOL`／`INVALID_MARKET`／`INVALID_LIMIT`、404 `INSTRUMENT_NOT_FOUND` 或 503 `DATABASE_UNAVAILABLE`。

首次尚無評估時，回 `overall_sentiment="待評估"` 並在 `evaluation.news.status` 標 `queued`；同一股票的重複 GET／多分頁共用同一工作。已有版本但新工作排隊時，回舊結果並附 `evaluation.news.stale=true`，背景完成後由前端替換。`evaluation.news` 與 `evaluation.entry` 各自回 `status`、`version`、`calculation_count`、`data_as_of`、`evaluated_at`、`change_reason`；新聞另有 `expires_at`、`error_code`／`stale`，進場另有 `result`。每筆修訂另存 `StockEvaluationRevision`，同類別保留最近 50 版。

回應另含 `market`、`industry_code`、`industry`、公司主檔資料日、`period_days=7`、`unique_event_count`、直接／間接／全球背景事件數、`evidence_strength`、`news_evidence`、`yahoo_sync_status` 及 `evaluation` 版本資訊。`overall_sentiment` 為「偏多、偏空、中性、多空並存、待確認」之一；首次工作中為「待評估」。近七日無可判讀事件時回「待確認」，資料不足不視為中性。

`news_evidence` 包含 `level`（強／中／弱／不足）、判定 `reason`、`period_days`、直接／間接／全球事件數及可分級的關聯事件數。每篇 `results[]` 含原始事件標題、繁中 `summary_zh`、`published_at`、`first_seen_at`、`category`、個股 `relation_status`、個股 `sentiment`、新聞方向信心、`score`、可追溯 `reason`、`include_in_overall`、`sources[]` 與 `evidence`。`evidence` 逐件回傳證據等級／理由、公司與事件時間、聲明狀態、來源角色／發布者、原文支持句、原文 URL、個股影響與影響期間。來源連結依來源欄位提供；公司重大訊息的目前來源為含該筆公告的官方每日資料檔，畫面會標示其更新型態。

Yahoo 標題／RSS 摘要原樣顯示並連回 Yahoo 完整文章；來源名稱與供稿媒體分開保存。足夠長的同文轉載以正文指紋合併，標題農場不提高事件數、證據或方向分數。Yahoo 每檔最多保存最近 20 筆、7 日。新聞證據分級不是方向強弱或報酬機率；逐項規則見 [`news_evidence_rules.md`](news_evidence_rules.md)。

方向只能由 RSS 摘要或文章／公告內文中可追溯的營運訊號計算；標題或照抄標題的摘要只建立事件／公司線索，顯示「待確認」且排除方向彙總。洽談中尚未簽約不當作已確認訂單；正式展望保留預估期間；傳聞不計分，公司否認時撤回舊分數，更正時按新正文重算並留修訂原因。以每件原文支持評分，不以轉載數加權。對明確的董事會擴產計畫，若公司、廠區、產品／廠別與決議階段相同，跨標題版本會共用事件身份；不依投資金額或標題相似度合併。輸出 `evidence.decision_status`、`production_status`、`planned_capacity`、`long_term_impact`，分開呈現決議報導、實際建廠階段與條件式長期影響。規則版為 `news-evidence-v6`。

進場評級與信心分開回傳於 `evaluation.entry.result`：`status` 是五級評級或「暫不評級」，`confidence` 是「高／中／低／待驗證」之一。現況缺少已驗證的分鐘資料與樣本外回測時固定為「待驗證」，不回傳上漲機率；不可由新聞證據強弱推導進場信心。

API 時間為 ISO 8601 Asia/Taipei（`+08:00`）。`sources` 會揭露週期、最近成功／失敗狀態和筆數；`sync_runs` 最多 16 筆，可核對來源 HTTP 200／304、同步時間及新增零筆。海外新聞情緒不是外資買賣超。資料來源、來源使用條件、判讀規則、排程與限制詳見 [`global_news_sources_and_rules.md`](global_news_sources_and_rules.md) 及 [`news_evidence_rules.md`](news_evidence_rules.md)。
