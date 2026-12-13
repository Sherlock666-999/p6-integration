# 系統架構與 v1.1 現況

本文件描述目前產品，而非早期 P0–P6 計算器介面。歷史階段的實測結果仍保留在 `TASKS.md`、`REVIEW.md` 與驗收文件。v1.1 沿用現有 Django、資料庫、行情 provider、快取、共用節流及最後成功資料保留流程；本輪全球新聞另新增獨立 MySQL 模型／migration，不改行情資料表。

## 執行環境與元件責任

| 元件 | 現行責任 |
|---|---|
| `manage.py` | Django 管理與啟動入口，檔案標記 `# 主程式`。 |
| `config.settings`／URL 設定 | 載入既有環境設定、資料庫連線與安全 middleware，提供 HTML 與同網域 API。 |
| `market.views` | 搜尋、即時／盤後 quote、日線 history、成交量排行與 health/readiness JSON。 |
| `market.services.intraday` | 在明確 Fugle 模式呼叫既有即時行情 provider；沿用後端金鑰、共用請求間隔、快取及退避。 |
| `market.services.historical` | 讀取／更新日 OHLCV 序列，保留歷史 cache、來源與更新狀態。 |
| `market.services.minute_candles` / `market.services.intraday_entry_model` | 由背景 worker 同步 Fugle 已完成分鐘K，沿用既有 Fugle 節流；保存列雜湊變更才排進場評估，固定規則與時間向前回測。 |
| `market.providers.open_data` | TWSE 盤後資料及最近可用日成交量排行來源。 |
| `market.providers.demo`／fixture | 僅供明確的示範或測試情境；不是正式 quote 的錯誤備援。 |
| `market.providers.global_news` | 匿名讀取 Fed、ECB、BOJ、NVIDIA 官方 RSS；驗證同來源 HTTPS 原文連結，短 feed 摘要才抓取同網域 HTML 文章正文。 |
| `market.providers.yahoo_stock_news` | 選股後由背景 worker 讀取 Yahoo 奇摩股市個股 RSS；驗 HTTPS Yahoo 文章連結，不抓取文章全文。 |
| `market.services.yahoo_stock_news` | 每檔排程／退避、有限期 MySQL RSS 快取、公司名稱與產業關聯、可追溯五級情緒及證據信心。 |
| `market.services.news_analysis` | 繁中規則摘要、公司關聯、內文方向判讀及五類情緒彙總；不呼叫 AI/API key，不用外資交易資料。 |
| `market.services.news_evidence` | 載入使用者提供的詞庫作原文句定位及主題標記；逐事件分級、聲明狀態、更正及同文轉載指紋；詞庫命中本身不加分。 |
| `market.services.global_news` | MySQL 去重、source-level 排程／退避、同步 log 與唯讀新聞 JSON payload。 |
| `market.services.stock_evaluations` | 依交易市場＋代碼保存最新新聞／進場評估、來源指紋、共用背景佇列與版本修訂；API 先讀結果，輸入變動才排程重算。新聞評估規則版 `news-evidence-v6` 變更會重建快取。 |
| `market.services.company_fundamentals` | 背景批次讀取 TWSE／TPEx 月營收、損益、估值與股利官方資料；依 Instrument 保存最近快照，失敗保留 last-good 欄位。 |
| `market.services.holding_analysis` | 只以已保存日 K、基本面、新聞及官方法人資料建立短期風險摘要、長期資料檢視與獨立回檔觀察；不給未驗證目標價。 |
| `market.services.intraday_series` | 按市場＋代碼讀取最新已收完分鐘 K，為真實時間缺口輸出 null gap rows，附指數／法人資料狀態；不抓取上游。 |
| `market.services.news_evidence` | 只從 RSS 內文／公告說明辨認方向與已簽約、展望、傳聞、否認；標題只供事件及公司辨識。 |
| `run_global_news_scheduler` | 隱藏獨立常駐程序；關閉瀏覽器不會停止。主機恢復後依 MySQL next_attempt_at 補抓到期來源。 |
| Django ORM | 股票主檔、日線、各 provider 快取、新聞事件／原文／同步狀態／紀錄及 provider 節流資料。 |
| `market/templates/market` 與 static | 四分頁介面；原生 JavaScript 使用同網域 API，Canvas 僅繪製 API 提供的日線 OHLCV。 |

## 行情資料流

```text
瀏覽器
  ├─ GET / ───────────────> Django template（不查資料庫）
  └─ GET /api/v1/* ───────> API middleware ─> view ─> service/provider
                                                 └─> cache / ORM
                                                       └─> 現有 MySQL 相容資料庫

即時 quote: Fugle provider（僅在明確啟用時）→ 共用間隔／快取 → last-good 狀態
日線: Fugle historical cache 或已保存盤後 DailyPrice
排行: 最近可用來源日的成交股數，不是盤中熱度

獨立全球新聞 worker → 官方 RSS/Atom → 同來源文章頁面（限短摘要）→ MySQL 去重事件與同步 log
瀏覽器選股 → GET /api/v1/news/?market=…&symbol=… → MySQL 最近結果／指紋比較
                                                        ├─ 輸入相同：直接回保存版本
                                                        └─ 首次／新證據／更正／期間到期：同一股票共用一筆背景待辦
背景 worker → Yahoo RSS → 去重／關聯／證據判讀 → 保存結果與版本修訂
瀏覽器 ← 待處理時 2.5 秒短輪詢；完成後每 60 秒檢查新證據 ←┘

瀏覽器選股 → GET /api/v1/intraday/analysis/{symbol}/ → MySQL 保存結果 + 延長分鐘K訂閱
背景 worker → Fugle 1 分 K → 僅存完整K／同時段歷史量 → 變更時保存進場結果與修訂

背景 worker → 每市場批次下載 TWSE／TPEx 官方營收、損益、估值／股利資料 → MySQL CompanyFundamentalSnapshot
瀏覽器選股 → GET /api/v1/holdings/{symbol}/?market=… → 保存日 K、新聞、法人及基本面 → 計算摘要（不連外）
瀏覽器切分時 → GET /api/v1/intraday/candles/{symbol}/?market=… → 該股票最新已收完 session 的保存分鐘 K
```

API key 僅由後端環境讀取，不放入 HTML、JSON、JavaScript 或瀏覽器請求。來源失敗時保留可用的最後成功資料並回報錯誤／重試狀態；不會把 DemoProvider 價格冒充即時行情。前端搜尋、選股與熱門排行更新沿用既有 API 限流、`Retry-After` 及頁面可見狀態控制。

`GET /api/v1/news/` 與 `GET /api/v1/intraday/analysis/` 都先讀 MySQL 保存結果，再合併需要的背景待辦。新聞來源變更只排受影響股票。選股後分鐘訂閱保留 180 秒；worker 僅於盤中每20秒查一次即時 1 分 K，歷史 90 日同步採12小時快取。分鐘列 hash 未變時不增加進場計算次數；報價 tick 不觸發新聞或進場評分。完整分鐘資料與版本規則見 `intraday_entry_rules.md`。

## 目前頁面與資料界線

市場首頁 `/` 使用市場資料 API `/api/v1/`。模型研究 `/research/` 使用獨立模板與腳本讀取 `/api/v3/`。兩組 API 各自計算單程序請求頻率。模型資格、研究庫及排程狀態僅在研究入口顯示。進場規則與區間留在市場的「量價與進場」，切到該頁籤才查詢，離開時停止輪詢。

首頁包含總覽、量價與進場、全球新聞、基本面與持有四個分頁。總覽有個股報價、日線圖、五日和二十日均線、來源日期及最近可用日成交量排行。圖表支援走勢／K 線、5 日／1 月、hover、點選鎖定、方向鍵、Space 及 Escape。分時按鈕在無分鐘 OHLCV 時清楚顯示待同步，不使用最後成交點拼出假分時線。

目前行情資料可顯示真實最後成交價、日線與 Fugle 完整 1 分鐘整股 OHLCV。P0 修正後的 `minute-entry-v2` 產生個股量價暫估，評分門檻沿用 v1；訊號切片改為只採完成時間不晚於固定訊號時間的分鐘 K，並排除零成交 K。`entry-composite-v3` 在四因子齊全時產生綜合試用評級；共同因子樣本外未驗證時信心維持「待驗證」。`next-session-zone-v1` 以保存日 K、ATR(14) 與上市／上櫃官方年度行事曆計算下一交易日回檔區間，並區分觸及與合理成交；比例費用估算未含券商最低費、折讓及滑價，仍是研究試用，不是進場信心或投資建議。分鐘 K 到站時間尚未逐根保存，歷史盤中結果只可視為重播。隔日及中長期策略未驗證。Yahoo 摘要保持原樣，情緒與信心為本機規則判讀，無法宣稱全市場新聞已完整覆蓋。

持有策略分頁新增已保存資料摘要：1–5 日固定風險條件、官方資料只讀的 6–12 月基本面面板、及獨立的跌深觀察；這些都不是回測合格的進場模型。分時圖只使用 DB 內同市場＋股票代碼＋交易日期的 completed MinuteCandle，明列時間、來源、張數、缺分鐘及同步狀態。分鐘來源權限或同步失敗時可瀏覽 last-good，但不能稱為公開授權或新資料更新。規則見 [`holdings_and_intraday_rules.md`](holdings_and_intraday_rules.md)。

交易成本計算頁、`market.services.calculator`、`POST /api/v1/calculate/` 及計算專用 CSRF API 已從目前產品移除。`docs/calculation_rules.md` 和舊 P1/P3 測試紀錄是歷史資料，不表示現行 UI/API 仍提供計算功能。

## API、安全與模型

產品 API 為同網域唯讀 GET，契約詳見 [`api_contract.md`](api_contract.md)。`/healthz` 不查資料庫，`/readyz` 執行 `SELECT 1`。API middleware 依來源 IP 使用單程序滑動視窗限流；超限回 429 與 `Retry-After`。CSRF middleware 保留 Django 預設設定，但目前沒有計算 POST 或資料寫入 API。

主要模型還包括 `market_stockevaluation`／`market_stockevaluationrevision`、`market_minutecandle`、分鐘來源狀態與活動訂閱、`market_companyfundamentalsnapshot`、`market_fundamentalsyncstate`，以及 Yahoo 個股新聞、全球新聞事件／文章與來源同步紀錄。股票評估和基本面快照都依 Instrument 的 exchange＋symbol 定位；新聞與進場評估分別保存輸入雜湊、結果、資料截至時間、評估時間、版本、計算次數及最近變更原因。完整欄位、約束及關聯見 [`data_model.md`](data_model.md)。

## 驗證邊界

單元／回歸測試可驗證行情 API、前端互動、錯誤處理和頁面內容；本機 live quote/history smoke 只代表檢查當時資料庫與 provider。新聞證據 API／UI 可與原文逐件核對；這不等於進場模型、回測、公開授權、雲端部署或整體產品已驗證。來源條款、新聞證據規則及限制見 [`global_news_sources_and_rules.md`](global_news_sources_and_rules.md) 與 [`news_evidence_rules.md`](news_evidence_rules.md)；實際命令、版本、結果及尚未執行項目見 `TASKS.md` 和 `REVIEW.md`。
