# 無模型標籤累積與首次資料集

## 2026-11-22 03:42 最新實證

研究日 K 8,250 根、1,969 檔；合格首次訓練 PIT 特徵 0，3／5 日已保存 ready／pending／blocked 均 0／0／0，仍無 features／observed labels archive。新 absolute 核心與唯讀 adapter 在四個真實窗口不再要求市場基準，但尚欠限制／完整行動／原時點特徵。此診斷未保存成標籤，新版本亦未混入本報告原模型無關標籤 archive。

P6 四個新結算／再訓練工作已註冊並由 Windows 啟動，實際 journal 為 no_inputs／blocked_data；沒有模型訓練。原 20:00 保存工作保留，下一有效交易日自然寫入仍待觀察。詳見 V3_MINIMAL_UNLOCK_STATUS.md；不可用 842 passed／52 skipped 代替真實資料成熟。

## 2026-11-22 真實來源進展

實際兩次 Fugle HTTP 200 新增 2330／6488 各 21 根歷史原始日 K，研究總量 8,250。單一明示 Fugle 來源已接入結算 adapter／evaluate／CLI，兩檔 3／5 日四個真實成熟窗口價格完整；未製造 ready label。實際合格特徵與 observed labels archive 仍缺，兩市場 evaluate_results 仍 no_inputs，兩期間資料集真實樣本均 0、已保存 ready／pending／blocked 各 0。四個 blocked 診斷窗口不冒充標籤紀錄；原訊號 PIT receipt 數 0、不回填。交易限制、完整公司行動及含息開盤亦未補齊。參見 [真實資料鏈解阻紀錄](V3_REAL_DATA_CHAIN_UNBLOCK_REPORT.md)，舊工程驗收保留於下。

日期：2026-11-21（Asia/Taipei）。範圍為 V3-P1／P2／P6 的研究管線工程；不代表實際背景排程或正式模型已啟用。

## 解除初始化循環

上一版自動資料集來自已保存的影子預測結果，適用後續重訓，不能作為唯一的首次訓練路徑。本輪新增：

1. `ResearchObservedLabelStore.observe`：以原有 FeatureStore 的日線訊號輸入為起點，不需要 ModelRegistry、模型或 PredictionRecord。接收資料工作產生的型別化行情／公司行動／基準／成本輸入，累積 3／5 日獨立標籤。
2. `research_initial_dataset.py::build_initial_cash_dataset`：唯讀連接特徵與觀測標籤 archive，自動產生首次訓練 JSON。
3. `build_initial_cash_dataset` 命令：預設 dry_run；execute 才建立不可覆寫 JSON，再交原 `train_research_shadow`。組建本身不 fit、不 publish、不連行情 API。
4. 抽出 `decode_cash_inputs` 與 `partition_cash_examples` 共用型別解析、固定時序切分及 purging；原後續重訓路徑保留，不另寫一套金融公式。

**這是累積與組建介面完成，不是資料蒐集已全自動上線。** 從既有合法資料來源自動產生完整 label_options 的 adapter、資料同步／標籤成熟排程及營運啟用仍待完成；沒有要求使用者每日手工填價格的新產品流程。

## 新資料契約

獨立研究 SQLite 表 `research_observed_cash_label` 保存 sample_key、observation_key（唯一）、市場／代號／訊號／持有期、as_of、computed_at、狀態、完整 JSON 及 SHA。與來源特徵／日曆檔分離，不在正式 MySQL 新增表。

每筆保留 feature_version、原 feature／input SHA、特徵建立時間、來源截止、完整目標成本契約、原始標籤輸入、持有日曆及核算結果。沒有 model_id、probability 或買進建議欄位；觀測訊號不是預測。

history_kind 明確區分：

- observed_daily_signal：訊號時點至其後 5 分鐘內實際保存的輸入。只證明輸入觀測，不宣稱已有當時預測。
- reconstructed_asof_input：其他時間以保留的可得證據重建輸入。仍須重算並驗證所有特徵來源在訊號前可得，不能把今日才取得的舊價格改成當年已知。

computed_at 是本輪真正計算標籤的時間，不倒填歷史。訓練列可用時間採這個時間；過去已成熟也不表示當時已計算。原始證據的可得時間與衍生計算時間分開保存。

先將金融／日期輸入正規化 UTC，再計算 short-total-return-raw-cash-v2。首次資料集重建時要求 input SHA 完全相符，不需要上一版重訓來源的時區重編碼相容處理。舊觀測版本不覆寫。

## 成熟、缺漏及冪等

持有日程從已觀測官方年度日曆取得，只讀必要年份；不因固定拉 60 日跨年而要求未用到的下一年資料。最多搜尋 60 個日曆日；不足時報搜尋限制，缺年度則缺資料，不自行用平日補日期。年度日曆不保證已涵蓋臨時休市的既有限制仍揭露。

- ready_research_label：持有期成熟，價格、可交易性／上下限、成交量、公司行動完整覆蓋及總報酬基準通過原精確核算。
- pending_maturity：持有期尚未結束，label_win／淨報酬為 null。
- blocked_data：缺資料、未知可執行條件或日曆不足；不能當零收益／敗率。缺原特徵或來源 archive 時不建立虛構觀測或空資料庫。

sample_key 綁定訊號、原特徵、持有期及完整成本；observation_key 綁定來源輸入、日曆及狀態，排除執行時鐘。相同事實重跑沿用首次記錄；新資料或狀態才新增修訂。BEGIN IMMEDIATE／唯一鍵使兩工作同時寫入只新增一次。若原特徵的不可變時間／版本資訊被改動，重跑不得靜默沿用舊來源。

首次資料集按最新知識截止、計算時間選修訂；撤回或缺資料會排除舊 ready 值。核對原特徵、觀測內容、金融值及來源 SHA 後，使用共用 20% 日期校準、至少 10 校準日／30 列、100 訓練列／20 訓練日及真實出場日 purging 規則。這些是工程門檻，不是統計充分性的保證。

## 實際測試

新增 `tests/test_research_observed_labels.py` 16 案。相關測試先有 52 passed、10 warnings（`work/v3-observed-labels-reviewed.log`）；最後補上宣告成本／股數與保留輸入一致的檢查，本模組最終 16 passed（`work/v3-observed-labels-final-targeted.log`）。包含：完全沒有模型／預測庫仍可組建首次資料；重建不冒充即時觀測；預設不建檔；最新缺價移除舊結果；UTC input SHA 往返相同；組建 JSON 接原訓練命令 fit 隔離候選；缺特徵不製造資料；損毀停止；換公司／週期／日曆拒絕；5 日分開；未成熟 null；並行只新增一次；即時觀測分類；目標股數不能與原始委託輸入不一致。

隔離測資為 140 個獨立訊號，切為 107 訓練、30 校準、3 列 purging，**不是實際市場或前瞻績效**。為驗證 observed_daily_signal 分支而設定的時間戳記只在隔離 fixture；真實資料沒有改時間。初輪 red log 是新模組尚未存在的 collection error；實作後相關測試由 48 增至 52 passed，均保留。

最後核對前完整回歸為 682 passed；最後來源的雙 Python 日誌為 `work/pytest-v3-observed-labels-final-py312-*.log` 與 py310 對應檔，以最後完成結果為準。沒有新的套件、金融公式或正式 migration。

## 真實環境與尚缺工作

`work/v3_initial_dataset_preflight.py` 對實際專案執行 3／5 日首次組建預檢，結果記於 `work/v3-initial-dataset-actual-preflight-20261121.json`。缺少的來源檔不假稱已初始化為零筆；不輸出假資料集、不訓練、不發布，既有研究 archive 不變。原 `build_daily_shadow_inputs` 仍是無模型依賴的特徵入口，沿用即可。

實際資料 source adapter 尚需合法的完整價格、交易限制、公司行動／基準及可得時間。沒有這些資料時不能靠模組已存在宣稱標籤完成。四類背景工作整合、正式資料授權與啟用、模型研究品質及發布仍未完成。8125 繼續唯讀 Fugle，正常 MySQL 快取／新聞寫入範圍仍待使用者確認，本輪未改變。

本輪另核對 `research_sources.py::_reserve_research_request`／`shared_daily_fetch`：既有研究回補會寫共享 ProviderControl 與限流狀態，因此不能在目前禁止正式 MySQL 寫入的範圍直接啟動，也不能繞過共享預算另起不受控 Fugle 抓取器。這與明示的 8125 單程序唯讀報價驗收模式分開。候選官方開放日行情已列於 V3_DATA_SOURCES.md，但其匿名入口／使用範圍仍須實測核對，不能把先前工具 403 一概當成來源禁止，亦不能推定免費多年歷史完整可用。

## 還原與下一步

共用解析與切分的原來源保留於 `work/v3-observed-labels-before-20261121-182530/`。還原兩檔並撤回新增觀測服務、首次組建服務／命令與測試，可還原本增量；沒有真實資料表、模型或歷史績效需回退。

下一步將獨立觀測介面接入有界資料工作，從可信保留來源組建 label_options；逐項處理實際缺失資料，最後接入 evaluate／retrain／Windows 作業。仍須分開初次訓練、樣本外驗證、影子觀察與正式發布；整體 V3／P6 繼續 IN_PROGRESS。


## 最終完整回歸

Python 3.12.14 與 3.10.11 各 683 passed、51 skipped、10 warnings。51 個是需明確 opt-in 的 MySQL 測試，未對正式 DB 執行；10 個是既有 CheckConstraint.check 棄用警告。

- `work\pytest-v3-observed-labels-final-py312-660221137b664f98af36002ed20023ed.log`
- `work\pytest-v3-observed-labels-final-py310-37a889672b294d279dfabf16c99de4ab.log`
