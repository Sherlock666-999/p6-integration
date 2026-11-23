# M1盤中研究快照工程與實際資格驗收

時間：2026-11-23T11:24:06.368531+08:00。主規格 Goal Master P2.1 要求盤中／盤後資料集分開。既有日線3/5日現金標籤已存在；舊minute-entry-v2／30有效K回測不是M1的3/5日訓練標籤。此次補盤中輸入，沒有把尚缺的M1成交／現金標籤宣稱完成。範圍只2330，前端觀察室已解決，未改介面。

## 實作

新增market/services/research_intraday_inputs.py與market/management/commands/build_intraday_research_inputs.py；重用ResearchPriceStore、ResearchCalendarStore、ResearchFeatureStore及既有classify_completed_bars，不建立第二個行情庫、新聞分析器或模型。tests/test_research_intraday_inputs.py驗證獨立算式與實際管理入口。

FEATURE_VERSION=intraday-observed-price-input-v1、product=intraday_observed_3d_5d，專用v3-intraday-feature-observations.sqlite3；命令拒絕日線archive名稱與來源／輸出同路徑。固定訊號10:30／11:30／12:30，拒絕未來時點或其他股票。ready_intraday_input只代表輸入快照，不是ready_research_label；MODEL_TRAINABLE、BACKTEST_ELIGIBLE、FULLY_VALIDATED均false，target_contract_status明示仍需獨立盤中3/5日成交與現金標籤。沒有將新快照接入日線train或正式推薦。

訊號查詢必須有當時已取得的官方日曆及10個先前交易日。僅取bar_end≤signal且available_at≤signal的原始1m版本；first_seen不能早於K結束。每個歷史日也按相同鐘點截斷，保留實際分鐘行、來源、修訂及日曆證據SHA。來源限定已審查cached-minute:FugleMinuteCandleProvider，不拼接指數或未知股／張單位。普通股成交股數須能整除1000才轉張，不截斷餘數。

檢查合法價位、單一官方交易日、分鐘對齊、09:00～13:30、排除13:25～13:29集合競價。每批讀取archive≤100MB／10,000根；同訊號至少20根當日有效觀測、每個先前日至少20根、有09:00觀測、最近有成交分鐘距訊號不超過2分鐘。未知時間槽不補0，不將缺bar直接認定無成交。這些是本版保守輸入資格，並非交易所保證每分鐘有成交。

計算沿用原規則數學，Decimal localcontext precision34。day_return=最近已完成收盤／已觀測09:00開盤-1；short_trend=最近收盤／倒數第20個觀測收盤-1，即19個觀測間隔；同時段量比=目前觀測累計張數／先前同鐘點累計中位數；末分鐘量比同理；OHLC4加權VWAP只稱proxy。保留legacy_rule_observation（minute-entry-v2、非機率），不把1～5分當3/5日獲利率。

## 真實執行與結果

今日2026-11-23 10:30，dry-run及execute輸入SHA相同，inserted=0、blocked_data。11個預期交易日各0根可用資料：舊快取實際到11/23 10:37才入研究庫，不能倒填到10:30；今天本身尚無已保存分鐘K。原因：fewer_than_20_completed_current_minutes_available_at_signal, fewer_than_20_observed_minutes_in_prior_session, current_completed_minute_missing_or_stale, opening_minute_not_observed_in_each_session。

2026-11-20 10:30 execute亦inserted=0；首先遇到當時未留存日曆：calendar_not_available_at_signal, fewer_than_10_prior_scheduled_sessions, signal_not_in_observed_calendar。不把今日取得的官方日曆倒填至11/20。兩次blocked執行都沒有建立intraday feature archive，更無假標籤、損益、fit或預測。

本輪只讀既有來源，沒有市場API請求。另核對Fugle共享transport，唯讀allowlist目前僅intraday/quote與historical/candles，intraday/candles未啟用；共享控制scope為quote／daily，未修改guard、冷卻或正式ProviderControl。既有歷史分鐘曾取得不等於現帳號所有盤中端點都已核實授權；權限與安全取得流程尚未驗收，未繞過allowlist或為了測試冒使即時網站進入403帳號冷卻。這不是已實測API失敗，應標記該路徑未啟用／授權範圍待核，而不是宣稱Fugle沒有分鐘資料。

## 測試與安全

相關42 passed；完整Python3.12 1063 passed, 52 skipped, 10 warnings in 156.81s；Python3.10 1063 passed, 52 skipped, 10 warnings in 158.51s。52個MySQL opt-in此輪未執行，10個既有CheckConstraint warnings保留。

首輪1 failed／4 passed紀錄保留work/v3-intraday-input-target.log；失敗為測試預期把歷史累計算到10:29，但原規則實際按當日最新已收到10:28對齊，正確比較89／89=1。核對原碼與獨立算式後修正測試，不改演算法或真實數據。最後work/v3-intraday-input-target-final.log為42 passed。包含晚到K／未收完K排除、後來版本不回灌、回補時間不倒填、單位1001股拒絕、缺09:00／缺日曆阻擋、預設dry-run無庫、ready測試快照重跑0／檔案SHA不變、日線namespace拒絕；fixture僅工程驗證。

正式原生session read_only=1、29表筆數與基線完全一致，主要日K／calendar／registry SHA不變。本輪沒有migration、模型修改／fit、2026重評、前端改動、服務重啟、ProviderControl寫入或新Windows排程。8125繼續既有Fugle服務；本輪未做新瀏覽器視覺或報價回歸，不以單元測試冒稱實站驗收。

## 重現與下一步

```powershell
$env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
.\work\v3-qa312-env\Scripts\python.exe manage.py build_intraday_research_inputs --prices work/v3-cached-minute-observations.sqlite3 --calendars work/v3-calendar-observations.sqlite3 --features work/v3-intraday-feature-observations.sqlite3 --signal-at 2026-11-23T10:30:00+08:00 --execute
```

來源與輸出均為研究SQLite。若有真正ready輸入，同時多worker由原FeatureStore交易／唯一鍵保護，重跑不覆寫；blocked不落假向量。回退為停止呼叫新命令，保留新原始碼與證據即可；舊日線模型、資料庫與8125不需回復。

目前M1合格特徵0、3日／5日合格盤中標籤0、fit0；原已完成日線A級1110／1106及真實fit不變。下一最小資料條件是遵守同本共享限流的合法新分鐘來源、逐根實際取得時間與同時段歷史量能；下一必要工程為獨立盤中訊號後可成交時點與3/5日精確現金標籤，不能直接使用日線T+1開盤或30根分鐘結果。後者仍需公司行動／交易限制與成本證據，不因特徵ready跳過。原P3～P6其他資料阻礙與20:00自然觀察保持，Goal仍IN_PROGRESS。

證據：work/v3-intraday-input-acceptance.json、v3-intraday-input-actual-dry.log、v3-intraday-input-actual-execute.log、v3-intraday-input-historical-execute.log、v3-intraday-input-formal-readonly.json、v3-intraday-input-full-312.log、v3-intraday-input-full-310.log。
