# V3 前瞻研究影子核心與實際資料就緒檢查

日期：2026-11-21（Asia/Taipei）。本輪完成**M3盤後20:00、次日開盤基準的3／5日研究影子核心**及命令，不是M1盤中模型、正式發布或實際交易驗收。V3整體保持IN_PROGRESS。

## 本次實作

| 位置 | 已完成行為 |
|---|---|
| daily_forecast_research.daily_price_features | 抽出共用21根完整日K的七項特徵，舊build_samples沿用同一公式；另以獨立算術驗證，不重調原策略參數 |
| research_shadow_models | ObservedTrainingRow、時序訓練／校準、獨立前瞻artifact驗證與推論；沿用原Logistic、Ridge及校準器，不修改凍結fold日期 |
| ResearchRegistry.register_shadow_model／load_shadow_run | 新shadow_model_json類型；原evaluation_report、fold_model_json、limit_selector_json保持原語意。前瞻模型必須在訊號前已登錄 |
| research_shadow_inputs | 依已觀測官方年度日曆取得21個連續交易日，讀取截至訊號已完成且已到站的版本；缺資料不補造 |
| ResearchFeatureStore.load_feature | 加回實際created_at，與來源截至／訊號時間分開；舊save冪等行為保留 |
| research_governance | 只有新前瞻schema能進入research shadow，仍可停用／退役；研究影子不要求宣稱OOS合格，publish關卡維持關閉 |
| research_shadow.ResearchShadowStore | 獨立SQLite事前紀錄，區分signal_at與實際prediction_at，原子保存、哈希、冪等重試、停用檢查及待成熟標籤狀態 |
| 三個Django命令 | train_research_shadow、build_daily_shadow_inputs、run_research_shadow，預設乾跑，不在HTTP抓資料／訓練／推論 |

### 特徵與訓練口徑

七項價格特徵：1／5／20日收盤報酬、20日報酬標準差、現價相對20日均價、當日股數量相對之前20日平均股數量、量能缺失旗標。價格來自Decimal文字；模型標準化與數值計算依既有ML契約用有限float，輸出機率及估計報酬為字串。

明確分開training與calibration資料，至少100／30列、20／10個訊號日期，訓練標籤結束必須早於校準訊號起點。每列需有特徵可得時間、標籤可得時間、輸入／標籤／日曆SHA及明確持有交易日清單；特徵不得晚於該列20:00，標籤必須在出場收盤及取得之後才成熟，且不晚於實際訓練。重複、未成熟、錯期別、單一類別及非有限值拒絕。

固定沿用Logistic L2=0.5、Ridge L2=1.0、校準L2=0.05。標準化只fit訓練段；校準段不混入訓練。沒有final holdout輸入或超參數搜尋，不重開原P2封存測試。3日與5日各自有標籤manifest、期別與artifact。最大不利走勢輸出只是Ridge歷史代理，**不是下檔分位數或可靠的最大跌幅保證**；保留原始回歸值及代理截界規則。

新schema為daily-prospective-shadow-v1、product=post_close_next_open、status=research_only。訓練至生效最多7天、生效後有效期最多31天是專案運維護欄，非經驗證的金融最優參數。原daily-fold-model-v1繼續限定原測試期間，未解除限制。

**時間戳與SHA驗證不等於資料真實性／來源授權證明**。訓練器不認證呼叫者自填的數據、公司行為、普通股歷史股票池、成交與成本標籤。完整來源／資料／執行審核、合規、OOS及批准仍是發布前置條件；沒有因此產生「已驗證勝率」。

### 輸入與事前紀錄

輸入需明確市場、代號、來源、20:00訊號、日曆及21筆日K。available_at未知的歷史回補列排除；延後到站或之後修訂不能改變較早訊號。官方年度行事曆仍不代表已涵蓋所有臨時停市，這項限制保留。

保存時從保留的日曆、價格列及取得時間重新核算七項特徵，拒絕僅更改裸向量。輸入SHA綁市場／代號／版本及來源。讀取快照檢查實際created_at、來源截至、訊號、模型登錄與控制啟用時間，不能用今天才建立的舊訊號紀錄冒充當時運行。

新推論只接受訊號開始後5分鐘內；過早、錯過、模型未生效／到期、啟用晚於訊號或已停用時拒絕。**沒有把漏掉的預測倒填**。允許重試讀回已存在的原紀錄，即使之後模型到期也不重算、不改原推論時間。相同身份換模型／輸入證據拒絕覆寫。保存mode=prospective_shadow、label_status=pending_maturity、servable=false。

影子輸出不接入首頁推薦、不下單。到期結算／前瞻績效監控尚待接合，不能把本輪pending_maturity或隔離fixture結果當成已獲利樣本。

## 命令與重跑

- `train_research_shadow --dataset <JSON> --registry <SQLite> --model-id ... --model-version ... --horizon 3|5 --valid-from <aware ISO>`：預設只驗時序及manifest，不fit。--execute才fit並登錄；同版本、同輸入SHA與有效期重跑沿用原artifact，不重訓；意圖改變需新版本。
- dataset schema=observed-shadow-training-v1，含training與calibration陣列。每列含sample（symbol、signal_date、entry_date、exit_date、七features、Decimal文字net_return／raw_return／max_adverse）、feature_available_at、label_available_at、input_sha256、label_sha256、calendar_sha256及holding_sessions。這是待接合保存的PIT快照／成熟標籤的介面，不是要求使用者每天手填。
- `build_daily_shadow_inputs --prices ... --calendars ... --features ... --exchange ... --symbols ... --source ... --signal-at ...`：預設只讀診斷；--execute也只保存ready輸入，全部受阻時不建立假快照檔。
- `run_research_shadow --registry ... --features ... --governance ... --archive ... --exchange ... --symbol ... --model-id ... --model-version ... --horizon ... --signal-at ...`：預設完整預檢，不推論；--execute才原子保存研究影子紀錄。prediction archive不得與來源／控制庫相同。

三者沒有provider呼叫、正式DB操作、Windows排程啟用或正式發布。自動化工作接合、成熟標籤匯入與月度訓練仍待後續工程。

## 實際資料檢查：零預測，不製造模型

`work/v3_shadow_readiness_audit.py`（含「# 主程式」）使用既有獨立研究檔，按已觀測官方日曆選最近已經過的20:00訊號：**2026-11-20 20:00台北**。這是歷史輸入診斷，非當時事前推論。

| 市場／代號 | 實際結果 | 原因 |
|---|---|---|
| TWSE 2330 | blocked_data | 缺符合當時available_at的完整21日日K視窗 |
| TWSE 2881 | blocked_data | 同上 |
| TWSE 2882 | blocked_data | 此獨立研究價格檔沒有該股日線序列 |
| TWSE 2603 | blocked_data | 缺符合當時available_at的完整21日日K視窗 |
| TWSE 2618 | blocked_data | 同上 |
| TWSE 1216 | blocked_data | 此獨立研究價格檔沒有該股日線序列 |
| TPEX 6488 | blocked_data | 缺符合當時available_at的完整21日日K視窗 |

可用輸入0、新前瞻登錄模型0、新真實訓練0、新真實預測0。價格／日曆／模型registry SHA前後不變，證據 `work/v3-shadow-real-readiness-20261121.json`。沒有將舊價格的available_at改成歷史日期，也沒有重新訓練原模型來湊成果。

另實跑TWSE六檔的build_daily_shadow_inputs --execute，ready=0／inserted=0，`work/v3-daily-shadow-inputs.sqlite3`前後均未建立；證據 `work/v3-shadow-real-cli-inputs-20261121.json`。沒有假資料保存，沒有來源請求。

## 測試、回復與限制

最終來源檢查修正publish拒絕原因為「正式serving尚未實作」，避免將已存在的研究runtime誤寫為不存在；補驗完整Python3.12.14：**553 passed、51 skipped、10 warnings，44.53秒，exit0**；日誌 `work/pytest-v3-shadow-final-reviewed-py312-da1dbe48353f4f1dacf1e7b2565c43b5.log`。Python3.10.11同553／51／10，45.40秒，exit0，`work/pytest-v3-shadow-final-reviewed-py310-a9980e730714458a8ef90a2f06c8457b.log`。採DJANGO_DEBUG=1、PYTHONUTF8=1、RUN_MYSQL_INTEGRATION=NO及各venv的 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一work目錄>`；51項MySQL opt-in未執行，10個為既有棄用警告。前輪同553／51／10的58.35／59.65秒日誌保留，不取代最終修訂來源結果。

新增29項測試，包括獨立特徵算術、時序與成熟、兩期別、artifact有效期與非法值、延遲修訂、未知availability、裸向量不可信、乾跑不推論、訓練及推論冪等、停用、防回填、紀錄損壞與命令入口。隔離fixture可完成訓練→登錄→研究shadow→保存→重試，但**沒有列為真實模型／新聞／前瞻績效**。fixture時計含未來日期僅用於隔離工程測試，未寫入真實registry／影子檔。

隔離Django check無問題、makemigrations --check --dry-run無變更。無新依賴或Django migration。原價格／新聞／搜尋／圖表／成本試算已移除狀態的前端程式未修改，完整既有測試保留。

本輪未啟動或重啟DB／網站；8125健康／就緒連線仍不可用，證據 `work/v3-shadow-runtime-check-20261121.json`。**未完成今日8125瀏覽器／真實行情回歸**，不沿用昨日畫面作本輪實站通過。

修改前六份來源／測試副本：`work/v3-shadow-before-20261121-130508/`。可整組回復對應原檔，保留研究資料；新模組不需刪DB。現有registry／治理檔沒有新增真實模型或shadow啟用事件。

仍需完成：PIT快照與成熟短期標籤的正式接合、影子到期結算與監控、M1盤中3／5日統計模型、完整資格／正式批准／舊合格模型恢復、四類背景工作與Windows整合，以及P4公平消融與P5真實長期資料。工程測試通過不解除上述限制，整體Goal仍進行中。
