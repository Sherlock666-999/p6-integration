# V3 真實資料鏈解阻紀錄

日期：2026-11-22，Asia/Taipei。本輪優先完成真實來源驗證，沒有重建專案。

**結論：真實 Fugle 歷史回補成功，新增 42 根日 K；成熟標籤、首次精確現金目標訓練與獨立樣本外驗證仍為 blocked_data。不能宣稱整條資料鏈已通。** 所有新模型繼續 research_only／servable=false；原有負報酬研究結果沒有改動。

## 1. 逐股與逐來源覆蓋

全量唯讀掃描實際研究 archive，而非沿用舊報告的總數：

| 指標 | 本輪前 | 兩次真實回補後 |
|---|---:|---:|
| 日 K 原始版本／最新版本 | 8,208／8,208 | 8,250／8,250 |
| 不重複市場＋股票 | 1,969 | 1,969 |
| 股票＋來源群組 | 1,995 | 1,997 |
| 實際交易日期範圍 | 2025-10-14～2026-11-20 | 2025-03-03～2026-11-20 |
| 當根歷史日 K 的原交易日 20:00 前已實際取得 | 0 | 0 |
| 價格／OHLC／普通股級距驗證失敗 | 0 | 0 |

日期起訖不表示中間逐日連續，更不表示所有股票都有一年歷史。新資料沒有回填 first_seen_at／available_at；「本輪 PIT 有效數 0」限定指**原交易日訊號時可得**，不代表今天取得的價格永遠不能用於未來訊號。

來源分布：原有 cached-daily:FugleHistoricalProvider 6,239 根、TWSEOfficialDailyOpenData 1,086 根、TPEXOfficialDailyOpenData 883 根；新 FugleHistoricalProvider 42 根。兩種 Fugle archive 身分仍分開保存，不跨來源拼湊路徑。

| 市場／股票／來源 | 筆數 | 日期 | 官方年度日曆內的缺漏候選 |
|---|---:|---|---|
| TWSE 2330／既有 Fugle 快取 | 240 | 2025-11-21～2026-11-19 | 2026-07-10、10-23 |
| TPEx 6488／既有 Fugle 快取 | 241 | 2025-11-20～2026-11-19 | 2026-02-12、02-13、04-06、07-10、10-23、10-26 |
| TWSE 2330／本輪 Fugle | 21 | 2025-03-03～03-31 | 0；21 個預期交易日均收到 |
| TPEx 6488／本輪 Fugle | 21 | 2025-03-03～03-31 | 0；21 個預期交易日均收到 |
| 兩檔／各自官方每日行情 | 各 1 | 2026-11-20 | 該單日沒有缺漏，並非歷史回補 |

缺漏候選須再核對臨時休市、停牌及來源涵蓋範圍，不能直接判定行情錯誤。2025 年兩市場年度日曆本輪實際取得後才入 archive，沒有倒填其歷史可得時間。逐股完整明細見 work/v3-priority-data-audit-after-probe-20261122.json；回補前快照另存，不覆寫。

## 2. 真實來源驗收與共享限流安全

2026-11-22 02:02:38 與 02:02:41 左右，2330／6488 各實際 HTTP 一次，均回 200，各回補 21 根。請求日期為 2025-03-03～03-31，使用既有 FugleHistoricalProvider、adjusted=false、原始 OHLCV、股數單位及 sync_daily_batch 的完整批次檢查；未用 fixture。

沿用 shared_daily_fetch／_reserve_research_request 的限流程式。正式 ProviderControl／ProviderSymbolUse 只經 native READ ONLY 連線讀取，複製到獨立私有 33309 實例中的新隨機測試 schema；保守加入已知網站活動股票，再以原限流／冷卻函式執行。沒有另填永遠允許的 reserve callback，沒有換帳號規避額度。研究 HTTP 總上限 2 次；網站事先確認休市且使用已保存的 Fugle 報價。

這只是**一次有限額的隔離驗證**，不是可反覆重設額度的正式共享協調器。若擴大成長駐 Fugle 回補，仍須在不寫正式 MySQL 的前提下解決與 8125 同帳號預算的持續共享，不能一直複製後重新初始化。此次私有 quota 結束狀態有保留。

新 schema 實際 CREATE／DROP 各 1；既有 migrations 只在此新 schema 執行。之後確認無殘留測試 schema，驗證 port/datadir 後 SQL SHUTDOWN 私有實例。正式 33308 服務未停止。

原始授權行情回應只留私有 work 收據，記錄 SHA、取得時間與 HTTP 狀態；不隨報告對外散布、不輸出 API Key。

[Fugle 歷史 K 線文件](https://developer.fugle.tw/docs/data/http-api/historical/candles/) 說明可查範圍、單次日期限制與成交量差異；本輪只認定兩檔該月已實測可用，不推定帳號已具有全部多年資料、股利或其他產品權限。TPEx Fugle 成交量範圍與 TPEx 官方日行情不同，禁止混接量能。

[TWSE 使用條款](https://www.twse.com.tw/zh/terms/use.html) 對自動下載與開放資料例外有不同規範，因此沒有因月報表 URL 可以開啟就批次爬取網站。既有開放資料資源 [TWSE 11549](https://data.gov.tw/dataset/11549)／[TPEx 11371](https://data.gov.tw/dataset/11371) 繼續保留；目前保存的是單日行情，不能當多年 PIT archive。

## 3. no_inputs 的直接原因

research_result_evaluation.py::evaluate_results 先讀**已保存的特徵訊號或預測紀錄**，不是直接把日 K 當樣本。實際 v3-daily-feature-observations.sqlite3 與 v3-prospective-predictions.sqlite3 尚不存在；兩市場本輪再執行 execute，均 feature_signals=0、prediction_records=0、status=no_inputs，沒有假造空 archive 或成功結算。

ResearchObservedLabelStore.observe 在缺特徵 archive 時明確返回 missing_features_archive；build_initial_cash_dataset 的 3 日／5 日均回 missing_features_archive、missing_labels_archive。這不是只差啟動訓練命令。

歷史日期、資料真正取得時間、訊號時間是三件事。8,250 根都在原訊號後才取得，現在的嚴格特徵契約不允許拿它們重建成當年已知的 21 日輸入。完整取得多年 OHLC 也不會自動消除這項阻塞；必須取得可核驗的當時版本／可得時間證據，或先持續保存今後合格訊號。沒有改寫這條安全規則。

## 4. 真實持有期接線與缺項

本輪讓 build_realized_inputs／evaluate_results／evaluate_research_results 明確接受 --price-source FugleHistoricalProvider；預設官方來源不變，拒絕未審來源、還原價來源與錯誤市場來源。完整路徑只讀單一來源，來源及實際 receipt 都留在 provenance／ReturnBar，不變更目標、PIT 或成本規則。

用兩檔真實 2025-03-03 20:00 訊號日期作**缺項診斷**：3 日持有 03-04、03-05、03-06；5 日再含 03-07、03-10。四個窗口的持有期 OHLC 均完整，且缺項中已沒有 missing_price_dates。這四個窗口不是訓練樣本，也不是已保存的 observed labels。

| 必要資料 | 實際狀態／阻塞 | 不採用的替代假設 |
|---|---|---|
| 歷史 OHLC | 兩檔該月真實接通；廣泛股票池／多年完整性未通 | 不用假日補值或混來源填缺 |
| 訊號特徵及當時版本 | 缺合格特徵 archive；新取得歷史價格與日曆都晚於原訊號 | 不倒填 available_at，不把現在查到的資料宣稱原日可得 |
| 完整持有期間 | 四個診斷窗口已成熟且價格完整 | 不把未成熟樣本標成 0 報酬 |
| 當日可交易／漲跌停限制 | 尚無已驗證的歷史交易限制 archive | 不由前收 ±10% 推定，也不以當日有成交保證進出場可成交 |
| 公司行動完整覆蓋 | action archive 目前無完整 coverage；官方既有 33／66 筆預告及 6 筆參考價不是完整實績帳 | 不用「查無紀錄」認證無除權息／減資 |
| 含息基準 | 官方已存 14 日收盤值，2026-11-02～11-19；沒有開盤值，且非該歷史窗口 | 不以前收或價格指數冒充含息開盤 |
| 精確費稅 | 既有整元手續費、最低費用、稅、股數與有效日期契約保留；本次只用原 coverage-diagnostic 情境檢查缺項 | 不將零滑價診斷情境宣稱券商歷史實績；不換成本口徑提高勝率 |
| observed labels archive | 未產生 ready 標籤；缺特徵時不造紀錄 | 不混入隔離測試樣本 |

含息基準開盤是現有 short-total-return-raw-cash-v2 的必要輸入。官方 close-only feed 不能滿足它；若最後確認無授權且可核驗的開盤來源，這是**目標契約對來源的結構性阻塞**，不是重試幾次就能解決。任何改目標版本都須另行明確設計、比較並保留原契約，本輪沒有偷偷移除此條件。

## 5. 本輪里程碑數字

| 指標 | 3 日 | 5 日 |
|---|---:|---:|
| 實際已保存標籤 ready／pending／blocked | 0／0／0 | 0／0／0 |
| 本輪真實窗口診斷 blocked（非標籤紀錄） | 2 | 2 |
| 首次精確現金目標資料集真實合格樣本 | 0 | 0 |
| 首次此目標真實訓練／獨立 OOS | 未執行 | 未執行 |

既有 legacy P2 真實資料研究及負績效報告仍保留；「本次首次精確現金目標訓練未執行」不等於抹去它們。沒有 Brier、LogLoss、校準、淨報酬或下檔績效可新增回報，也沒有上線勝率。

既有至少 100 筆／20 個訓練日、校準至少 30 筆／10 日、依出場日期 purging 等要求未變。訓練加校準不等於獨立最終測試；將來資料足夠仍須封存較晚 OOS，不能用校準資料宣稱獨立驗證。

## 6. 修改、驗證與安全

確認並修正 research_gaps.py::daily_gap_plan 的日期邊界：從 09:00 改為當日 00:00，避免誤報第一根官方午夜日 K 缺漏。沒有改合法交易日或用平日代替交易日曆。

修改來源：research_gaps.py、research_settlement_inputs.py、research_result_evaluation.py、evaluate_research_results.py；相關三個測試檔新增來源隔離及午夜日 K 回歸。修改前副本在 work/v3-priority-data-before-20261122-020713，新增診斷／實測腳本都在 work，啟動入口保留 # 主程式。沒有新 migration 或依賴。

Python 3.12.14／Django 5.2.18：針對性測試 30 passed；完整套件 **809 passed、52 skipped、10 warnings，103.58 秒**。52 個需 MySQL opt-in 的案例本輪未重跑，不冒稱通過；前輪獨立 MySQL 紀錄保留。

初次誤用系統 Python 3.10.11／Django 4.2.30，缺 whitenoise 等鎖定依賴，實跑 39 failed、770 passed、52 skipped。沒有為此修改全域 Python 或專案依賴；改回既有 work/v3-qa-env 的 Python 3.10.11／Django 5.2.18 重驗，最終 **809 passed、52 skipped、10 warnings，110.32 秒**。第一次 PowerShell --basetemp 參數組合亦曾使 pytest 啟動失敗，修正命令後再驗，沒有隱藏失敗紀錄。

實際主要命令與日誌：

```powershell
.\work\v3-qa312-env\Scripts\python.exe work/v3_priority_fugle_probe.py
.\work\v3-qa312-env\Scripts\python.exe work/v3_priority_data_audit_after_probe.py
.\work\v3-qa312-env\Scripts\python.exe work/v3_priority_real_chain_audit.py
# pytest 使用測試專用環境變數，不讀取正式連線或供應商密鑰：
# MYSQL_HOST=127.0.0.1、MYSQL_PORT=65534、測試專用 NAME／USER、
# FUGLE_API_KEY 清空、RUN_MYSQL_INTEGRATION=NO、INTRADAY_QUOTE_MODE=disabled。
$testDir='work/pytest-priority-full-'+[guid]::NewGuid().ToString('N')
.\work\v3-qa312-env\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $testDir
$testDir='work/pytest-priority-qa310-'+[guid]::NewGuid().ToString('N')
.\work\v3-qa-env\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $testDir
```

Fugle probe 是一次已完成的有限額驗證，不可照抄重跑來重設配額；私有 MySQL 現已關閉。針對性日誌為 work/v3-priority-source-targeted-fixed-20261122.log，完整日誌為 v3-priority-source-full-py312-20261122.log／v3-priority-source-full-qa310-20261122.log。錯誤環境及失敗命令另有原日誌。

正式 MySQL native 連線確認 transaction_read_only=1，29 表聚合筆數與前安全檢查點相同；此為唯讀狀態及筆數證據，不冒稱逐列內容完整比對。正式 MySQL 沒有本輪研究 INSERT／UPDATE／DDL。私有 33309 已安全停止，沒有修改正式唯讀政策、憑證或帳號授權。

8125 已實際 HTTP 核對：/healthz、/readyz、2330 搜尋、60 根歷史行情及即時報價 API 均 200；來源 FugleRestProvider／FugleHistoricalProvider、股票 2330、交易日 2026-11-20，相符。當時休市，使用真實已保存報價，並非本輪產生的新成交或 fixture。最初誤用 /health/、/ready/ 路徑的失敗另保留，核對 config/urls.py 後使用真實路由重驗。本輪沒有重新做瀏覽器操作／換股競態／手機畫面驗收。

## 7. 下一步及排程界線

1. 優先取得與兩檔已測窗口相符、授權明確的歷史交易限制、完整公司行動及含息基準開盤資料；不因網站可查就啟動未審爬蟲。缺一仍標示 blocked_data。
2. 對有真正歷史版本證據的輸入再建立特徵；對沒有的維持缺項，同時沿用已安裝的官方增量同步／20:00 研究訊號收集未來資料，不補造過去快照。
3. 先有一批真實 ready_research_label，再擴大回補與合格樣本；尚未解決精確目標必要資料時，不消耗大量 Fugle 額度堆更多不能訓練的 OHLC。
4. 真實資料鏈成立後才啟用 evaluate／retrain 正式安全排程。現有 TWSE／TPEx 同步與 20:00 任務保留，本輪沒有新增或重設排程，沒有讓訓練與 8125 請求共跑。

狀態：V3-P1／P2 的資料資格仍 BLOCKED_DATA；既有 P3～P6 模組保留，整體 V3／P6 IN_PROGRESS。未宣告最終目標完成。
