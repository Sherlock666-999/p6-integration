# 台股觀測室 v1.1 範圍、資料來源與限制

## 本次版本的有效範圍

v1.1 沿用目前 Django 專案、既有資料庫連線、行情 provider、快取、共享 provider 限流與最後有效資料保留流程。首頁重新整理為「總覽、量價與進場、全球新聞、持有策略」四分頁，從既有行情 API 載入股票搜尋、選股後即時報價、日成交量排行及歷史日線 OHLCV。

交易成本計算器已從產品頁面與 JSON API 移除，包括 `/calculation-guide/`、`/api/v1/calculate/`、CSRF token 專用端點、`market.services.calculator` 及專用試算測試。舊 P1 計算規則和測試結果留作階段紀錄，不代表計算器仍能在目前網站使用。

## 目前實際資料管線

| 資料 | Provider／儲存 | v1.1 顯示方式 |
|---|---|---|
| 即時最後成交價 | 設定為 Fugle 時呼叫 `FugleRestProvider`，使用既有 Django cache table、TTL、失敗退避及 provider 共用配額 | 顯示實際 source、data mode、交易日、最後成交時間、來源時間、擷取時間和市場狀態。只有有效、未過期且日期一致的報價標示為即時；錯誤時保留最近成功報價並標出更新失敗。 |
| 盤後報價 | `OpenDataProvider` 與 `QuoteCache` | 顯示來源日期與盤後資料狀態，不稱為即時行情。 |
| 歷史日 OHLCV | Fugle historical cache；無 Fugle history 時沿用已保存 `DailyPrice` | API 回傳 OHLC 價格字串與原始 `volume_shares` 整數；介面將股數換算為張數（1 張 = 1,000 股），保留完整 source/date/cache metadata。 |
| 最近成交量排行 | 最近可用來源日的 `DailyPrice` | 顯示排名日與來源，明示它不是盤中熱度。空資料或更新失敗不製作示範排名。 |
| Fixture／Demo | `FixtureIntradayProvider` 和 `DemoProvider` | 只能在明確啟用的示範模式使用並標示示範資料，不回退成正式行情。 |

修改前保存的 P6 實際行情基線 `work/v1.1-before-change-market-snapshot.json` 記錄：2026-11-18 12:36（Asia/Taipei）2330、2409 搜尋成功；Fugle quote 分別為 2,175.00、27.60，兩者 `data_mode=realtime`、交易日 2026-11-18、刷新成功。兩檔歷史 API 各有 60 筆日線，範圍 2026-08-19 至 2026-11-17。當時熱門排行 API 的日期為 2026-10-15，故該排名只能按實際舊資料日期標示，不能描述為 2026-11-18 當日排行。

## 尚未接通或未驗證的資料與模型

- 分時 K 線及分鐘成交量：目前有 `MinuteCandle` 保存、背景同步及 `/api/v1/intraday/candles/{symbol}/` DB-only API。只顯示已收完且已保存的分鐘資料，實際缺分鐘保留空隙；來源同步可能因 `PUBLIC_DISPLAY_NOT_AUTHORIZED` 呈 partial，畫面標明保存日期及錯誤，不將 last-good 稱為新同步或公開授權。
- 進場評級與明日區間：目前沒有經 walk-forward 回測確認的五級評分模型，也沒有版本化的昨晚原案／盤中修正／下一交易日初估／收盤正式版本。畫面顯示「暫不評級／資料不足」，不生成假訊號。
- 全球新聞：本機後續接入已改由 [`global_news_sources_and_rules.md`](global_news_sources_and_rules.md) 紀錄：4 個官方 RSS、15 分鐘背景同步、MySQL 持久化與有限供應鏈／政策規則。規則只覆蓋明確辨識的 2330、2317、3189、3711，仍不是全市場新聞影響模型；不可顯示原型中的虛構新聞。
- 法人與大盤資料：已保存上市／上櫃每日法人實績及 TWSE／TPEx 指數分鐘資料；沒有可核實的產業指數時明確標缺項。海外新聞推測不能代替盤後已公布外資實績。
- 長期持有基本面：已接入 TWSE／TPEx 官方月營收、損益、估值與可用股利資料並以背景批次保存；來源欄位及財報累計基準見 [`holdings_and_intraday_rules.md`](holdings_and_intraday_rules.md)。尚未有可驗證的 6–12 月報酬模型或目標價，缺少前期時顯示缺項。
- 回測：本次沒有建立或執行策略回測；不得將原型的示意預測、模擬股價或新聞當成研究樣本。
- 行情授權：私人 Fugle API 使用權不自動等於公開展示或再散布授權。網站依目前本機設定使用；公開部署仍須逐項核實 provider 授權和流量限制。

## 展示與驗收邊界

「行情核心與部分保存資料分析已實測」和「完整投資分析功能已驗證」是不同狀態。8125 局部驗收通過不代表所有股票、分鐘更新授權、新聞／進場模型、回測、公開服務或整體產品已驗證。資料過期、缺欄或上游中斷時，介面應保留最後成功內容並顯示來源時間／錯誤狀態，沒有最後有效內容時顯示資料不可用。
