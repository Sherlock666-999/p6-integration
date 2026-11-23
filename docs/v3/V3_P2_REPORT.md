# V3.0 P2 三日／五日研究報告

## 2026-11-22 10:44 唯讀共用配額與真實38根日K入庫

本輪已將唯讀網站與研究 Fugle transport 接到同一本持久控制檔：沿用既有配額／間距／活躍股設定、承接先前限制、完整60秒交接隔離及跨程序 request lease；缺檔或政策不符拒絕外連，不自動重建配額、不重試股利403。正式 ProviderControl 不寫入。兩個實際程序共3次出站（歷史2、報價1），8125十二項API最終全200／唯讀標頭，2330仍為FugleRestProvider，最後成交11/20，取得時間今天10:38:35。

兩檔2330／6488原10/23～11/20請求都HTTP200但缺10/23，父工作維持partial；將已取得、來源SHA／代號／市場驗明且完整的10/27～11/20十九日區段，各19根以原batch／游標離線入庫，額外HTTP0。沒有將子區段當成完整21日暖機。研究日K由8,250增至 **8,288筆、1,969檔、2025-03-03～2026-11-20**；本輪新增2025資料0、真實2026資料38，first_seen／available用今天實際處理時間，不回填歷史。直接Fugle來源各19根，仍缺10/23與尚未發生的11/23；其他價格來源分開，沒有拼接。

合格首次訓練特徵0、精確現金樣本0；3／5日已保存ready／pending／blocked各0／0／0，archive仍未建立。首次新契約真實訓練與獨立OOS未執行，舊負結果與15筆registry不變。完整公司行動、交易限制、成交成本與PIT證據仍欠缺；保持 **IN_PROGRESS／RESEARCH_ONLY／servable=false**。

Python3.12.14／3.10.11、Django5.2.18各 **870 passed、52 skipped、10 warnings**（596.47／622.68秒）；目標51 passed，公開網路guard marker0，MySQL opt-in本輪未跑。Django check通過、migration無差異；正式native readonly=1、29表筆數不變。保留初輪QA的301環境錯誤、交接期quote503、輔助程式誤讀日曆欄位而在HTTP前失敗的證據，沒有僅以exit0冒稱來源成功。

完整報告：`docs/v3/V3_SHARED_READONLY_CONTROL_REPORT.md`；機器證據：`work/v3-shared-control-final-evidence-20261122.json`。既有9個Windows工作保留，本輪未新註冊。**20:00工作仍選官方價格來源，未自動使用本輪Fugle資料；定時Fugle增量／明確來源接線仍未完成**。evaluate仍缺observed輸入、retrain仍blocked_data；不以手動38根入庫宣稱排程端到端通過。下一步優先完成同來源增量與20:00觀測接線、獨立標籤archive及必要結算證據，沒有擴大搜尋平台。


更新日期：2026-11-19（Asia/Taipei）  
狀態：RESEARCH_ONLY；尚未核准為產品預測

## 2026-11-20 資料 manifest 與來源一致性

新增 research_manifest，原始日 K 依股票及完整資料列排序，保存逐檔日期、筆數及內容 SHA-256。數值以精確十進位文字正規化，輸入排序與等值小數位不改變內容雜湊。特徵或標籤、出場日期變動會改變樣本 manifest。分段模型另存 training_manifest、calibration_manifest、test_manifest，分別對應該段實際樣本，測試資料只用於事後稽核雜湊。

研究命令保存 series_provenance，含市場代號、來源、資料序列 ID 與抓取時間。同一股票出現多個合格序列時回報錯誤，可用 source 指定 provider，避免查詢順序默默覆蓋。register_research_report 也保留新的資料 manifest。

本機實際產生 25 檔日 K manifest，input_sha256 為 0e1a58d335440dd859a6901ae45eb5ddcbafdd16d9684dac2ef93d4ba5df7577，3／5 日各六份含樣本雜湊的模型。產物為 work/v3-daily-manifest-artifacts-2f4f21c60536465cb5a77db7cbc83f2b.json。這能識別本次資料內容，逐列歷史可用時間與公司行動仍不足。

全套初輪前端測試因時鐘使用真實日期但預期固定 2026-11-19 而失敗。修正測試虛擬時鐘以對齊固定行情 fixture，產品程式未變動。全套 316 passed、51 skipped、10 warnings；補充來源衝突回歸及 source 選項後，相關專項 8 passed。

## 分段模型參數輸出與重新載入

walk_forward_evaluate 新增 include_artifacts 選項，research_daily_forecast 提供 include-artifacts。每個成功分段保存特徵順序、訓練期標準化、Logistic 權重、Ridge 報酬／不利走勢權重、校準參數、訓練及校準標籤截止、凍結測試範圍與固定超參數。既有評估預設輸出維持原規則。

新增 research_model_artifacts.predict_fold_artifact，僅接受有限數值、正尺度、固定 schema 與正確特徵順序。訊號日期必須位於原分段測試期間，訓練及校準標籤必須已結束。輸出保留 research_only 與 servable=false。此日期護欄仍不足以補足原始日 K 的 PIT 與可成交資料缺漏。

本機執行 research_daily_forecast --horizons 3 5 --include-artifacts，3／5 日各六份模型，樣本外筆數維持 2574／2472。產物位於 work/v3-daily-fold-artifacts-7dbd07fbb60c4f5c9bbb02b671c7272c.json。使用本機 2330 的 2026-06-04 三日訊號及 2026-06-08 五日訊號比對，JSON 重新載入機率與原 _logit／校準計算完全一致。完整回歸 314 passed、51 skipped、10 warnings。

首次以複雜 shell 字串執行比對因命令列引號解析失敗，後改用 work/verify_v3_model_reload.py 實際完成。逐列資料 manifest、獨立 final holdout、完整成本及正式發布資格仍待完成。

## 執行方式與資料範圍

執行命令：python manage.py research_daily_forecast --horizons 3 5

命令只使用 Django ORM SELECT 讀取已保存日 K，沒有呼叫供應商、寫入資料表、執行 migration 或產生正式個股預測。資料來自本機 MySQL 8.4.11 中的 FugleHistoricalProvider 未調整日 K：267 個觀察交易日、25 檔、2025-10-14 至 2026-11-19。3 日標籤建立 5,309 列，791 個窗口因缺列而略過；5 日 5,253 列，797 個窗口略過。

完整原始聚合輸出：work/v3_p2_research_20261119_r5.json。

## 預先固定的規則

- 訊號時間：交易日收盤後，使用當日收盤、量及此前歷史特徵。
- 假設進場：下一個可用交易日開盤；第 3 或第 5 個 signal 之後交易日收盤出場。以共享比例成本估算買入手續費 0.1425%、賣出手續費 0.1425%、賣出證交稅 0.3%。
- 風險：進場日至出場日最低價相對假設進場開盤價的最大不利幅度。
- 特徵：1/5/20 日報酬、20 日報酬波動、收盤相對 SMA20、相對過去 20 日成交量比、量資料缺失旗標。
- 模型：標準化只在訓練段估計；L2 Logistic Regression 預測成本後是否獲利；前一段 30 個 signal session 作 Platt logistic calibration；Ridge 分別估計淨報酬與最大不利幅度。
- 樣本外切分：擴張訓練；訓練標籤須在校準期開始前成熟；校準標籤須在測試期開始前成熟；每 20 個交易日向前一 fold。沒有隨機打散。
- 基準：同 fold 的訓練獲利基準率；另以 5 日動能方向做非機率分類比較。0.60 機率選取組門檻在跑測試前固定。
- 機率發布門檻：至少 60 個 OOS 日期、500 列、3 folds；所有 folds 完成校準；Brier 至少比訓練基準改善 5%；ECE 不超過 5%；淨報酬 bootstrap 95% 區間下界高於 0；0.60 以上組至少 300 列；並且 PIT、成交與成本資料均足夠。全部條件需同時成立。
- 不確定區間：以 10 個連續 signal session 為移動區塊、日期內保留所有股票列，500 次 bootstrap；用來減輕重疊 3/5 日標籤造成的相鄰日期相關性。此區間仍受短樣本限制。

## 樣本外結果

| 預測週期 | OOS 列／日期／fold | 成本後獲利比例（10 日區塊 bootstrap 95%） | 平均淨報酬（10 日區塊 bootstrap 95%） | 平均／最差最大不利幅度 | Brier（訓練基準）／ECE | Ridge 淨報酬 MAE（訓練均值基準） |
|---|---:|---:|---:|---:|---:|---:|
| 3 日 | 2,574／111／6 | 37.80%（32.96%–43.30%） | -0.648%（-1.416% 至 +0.172%） | -3.794%／-26.422% | 0.24467（0.23529）／8.38% | 4.041%（4.047%） |
| 5 日 | 2,472／107／6 | 41.38%（34.68%–46.88%） | -0.348%（-1.948% 至 +0.663%） | -4.905%／-32.779% | 0.26069（0.24265）／10.17% | 5.531%（5.514%） |

5 日動能方向準確率為 49.15%（3 日評估為 49.53%），不足以支持模型。模型 Brier 比基準差：3 日約差 3.99%，5 日約差 7.43%；兩者 ECE 均超過 5%。0.60 以上組 3 日僅 7 列；5 日 205 列，樣本外勝率 35.61%、平均淨報酬 -3.554%、平均最大不利幅度 -10.619%。兩組均未達 300 列門檻。

## 結論與限制

此批 OOS 沒有提供可支持預測價值的證據；成本後平均報酬為負，概率校準也沒有勝過基準。10 日移動區塊 bootstrap 區間同時保留同日多股票資料及短期相鄰日期相關性，但 111/107 個 OOS 日期仍有限，且樣本不是全市場代表性樣本。不可把上述獲利比例說成未來個股獲利機率，也未接到總覽、進場建議或 API。

重要限制：歷史日 K 未調整、缺逐列 first_seen_at/available_at 和來源修訂版本；除權息、減資與拆併股可能扭曲價格路徑。次日開盤視為可成交並不保證實際成交，未模擬漲跌停排隊、委託量、容量、spread 或 slippage。成本只扣一般費率比例估算，未含券商折扣/最低費與法定捨入。資料只有 25 檔，且目前沒有可用的 point-in-time 大盤基準。

## 實作與測試

- 新增 market/services/daily_forecast_research.py、market/management/commands/research_daily_forecast.py、tests/test_daily_forecast_research.py。
- 新增 5 項隔離測試，最後執行結果 5 passed。測試含 next-open/exit-horizon、未來列不改變訊號特徵、標籤成熟時間、樣本不足及 horizon 型別。
- 不新增資料表、migration、前端欄位或排程；不寫正式 DB，不發布模型預測。


## 2026-11-21 前瞻到期結算核心與短標籤 v2

PASSED（隔離工程）：新增獨立、冪等、可追溯的影子到期結算；未成熟／缺資料不列勝負，成本修訂保留舊版，23 項新測試。短標籤 v2 補現金流與假設進出場時間；原長期版本保留。最終 Python 3.12／3.10 各 628 passed、51 skipped、10 warnings。真實七檔 ready_inputs=0、prospective model=0，本輪預測／訓練／真實結算均未執行，來源 archive SHA 未變。目標成本契約尚未對齊，結果 eligible_for_model_calibration=false；自動輸入 adapter／evaluate 批次尚未完成。正式 MySQL 未寫入，8125 唯讀 Fugle 模式不變。詳見 docs/v3/V3_SHADOW_OUTCOME_REPORT.md。整體 V3／P6 仍 IN_PROGRESS。


## 2026-11-21 精確成本模型目標與訓練接線

PASSED（隔離工程）：新增精確成本目標契約、來源證據重建資料列、JSON 訓練接線與影子／結算目標綁定。舊比例費用模型保留；不同成本或股數不混訓。新增 22 案，相關 74 passed；Python 3.12／3.10 完整回歸各 650 passed、51 skipped、10 warnings。真實七檔 ready_inputs=0、prospective model=0，本輪沒有真實訓練／新預測；來源 archive SHA 未變。目標相符只允許同定義研究比較，不是已校準或已通過 OOS。持有期成本／官方日曆 preflight 及自動資料 adapter 仍未接線。正式 MySQL 不寫入，8125 唯讀 Fugle 保留。詳見 docs/v3/V3_CASH_TARGET_TRAINING_REPORT.md，整體 V3／P6 仍 IN_PROGRESS。


## 2026-11-21 前瞻結果自動組建重訓資料

PASSED（隔離工程）：唯讀連結原預測、特徵、到期結果與日曆，自動形成精確成本訓練／校準 JSON。最新知識優先、同股同日去重、衝突不挑高收益、真實出場日期 purging；相同內容重跑不改檔，禁止覆寫不同版本。17 項新測試；Python 3.12／3.10 各 667 passed、51 skipped、10 warnings。真實 3／5 日預檢均因缺前瞻來源 archive 而 blocked_data，12 份既有研究檔 SHA 未變，未建空庫／訓練／發布。此路徑服務後續重訓，首次初始化仍需獨立於模型的標籤累積；整體 V3／P6 仍 IN_PROGRESS。詳見 docs/v3/V3_CASH_DATASET_ASSEMBLY_REPORT.md。


## 2026-11-21 無模型標籤累積與首次資料集

PASSED（隔離工程）：新增獨立觀測標籤，沒有模型／預測庫也可構建首次資料；區分當時觀測與事後重建，UTC 輸入先正規化再核算；未成熟／缺資料不計勝負，來源與股數目標須一致。16 項新測試；雙 Python 最終各 683 passed、51 skipped、10 warnings。真實 3／5 日預檢均 blocked_data，缺特徵／觀測標籤 archive；12 份既有研究檔 SHA 未變，未建立空庫／真實標籤／模型。自動來源 adapter 與作業排程仍待完成；Fugle 研究回補現行預算會寫 MySQL，不能繞過共享限流。8125 唯讀行情不變，整體 V3／P6 IN_PROGRESS。詳見 docs/v3/V3_MODEL_FREE_LABEL_REPORT.md。


## 2026-11-23 03:11 補充路線圖步驟1～3實跑

步驟1基準收尾DONE_VERIFIED/RESEARCH_ONLY，2366列明細與API一致。步驟2真實資料歷史predict→save→evaluate、重跑0通過，已接既有shadow/absolute結算/查閱；自然推論仍因成本contract只涵蓋至11/20而BLOCKED_DATA、自然預測/成熟PENDING_OBSERVATION。既有20:00任務仍model-free，未暗中啟用raw配置。步驟3已執行預凍結C0/C1共36fit，3/5日三fold皆小幅改善，配對Brier/LogLoss區塊95%上界<0，可保留研究挑戰者；C2無新增合格PIT版本而BLOCKED_DATA。未新評2026、未發布、未覆寫模型。

完整QA兩Python各1004 passed/52 skipped，最後查閱guard改動各33相關passed；正式MySQL唯讀1、29表筆數不變，Fugle/研究API HTTP200。所有研究局限及真實命令在docs/v3/V3_ROADMAP_2330_BATCH_REPORT.md；證據work/v3-2330-minimal-observation與work/v3-2330-bounded-experiment-3ad8687c9bb8。整體Goal仍IN_PROGRESS，不以補充小批次取代原P0～P6。下一步未來成本版本與既有任務選擇接線，不再開新搜尋輪。


## 2026-11-23 04:02 未來成本、官方暖機與C0/C1並行研究接線

已核對留存TWSE/MOF原件，新增11/23～12/31研究成本/tick版本，原經濟參數與歷史target不變；兩期限preflight已無成本缺項。官方最新日線明確連接既有官方批次暖機，價差衝突拒絕；新取得TWSA事後休市證據只append真實取得時間，未重算舊2026。21日預覽現在只缺尚未發生的11/23日K。

固定C1 5/10在原訓練成員共6fit、0校準器，2025分類損失略改善但Ridge RMSE略變差；未新評2026。C0/C1×3/5共4研究runtime接入既有20:00配置，30天有限shadow、不發布。21:00接入原Composite action/conditional session證據，修正不能只讀coverage漏事件的adapter。任務定義未改、配置有備份；實跑waiting/no_inputs、0自然預測與結果，不能宣稱自然端到端完成。

兩Python完整各1017/1017 passed、52 skipped、10 warnings；正式MySQL唯讀1、29表筆數不變。8125十三項HTTP200，真實Fugle/搜尋/熱門/歷史/新聞/研究API保留，無新視覺驗收。詳見docs/v3/V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md、work/v3-parallel-live-evidence.json及v3-parallel-activation-evidence.json。原Goal IN_PROGRESS；下一步原P6自然資料到站/成熟證據與其他P3～P5獨立缺口，不追加校準或2026調參。


## 2026-11-23 11:24 M1盤中PIT研究快照

新增獨立intraday-observed-price-input-v1／管理命令，沿用既有價格／日曆／FeatureStore／minute-entry-v2數學，與日線模型分離。完成K、實際到站、歷史同鐘點、10先前交易日及股張單位核對，ready輸入亦不冒充3/5日label。真實11/23 10:30與11/20 10:30均blocked、inserted0；前者分鐘實際取得晚於訊號、後者日曆當時未留存；未建立假快照、fit0。Fugle盤中端點未在共享唯讀allowlist啟用，未繞過或冒險重試403。正式MySQL唯讀1／29表、主要archive／registry SHA不變。雙Python 1063 passed, 52 skipped, 10 warnings in 156.81s／1063 passed, 52 skipped, 10 warnings in 158.51s，相關42 passed。詳見V3_INTRADAY_INPUT_READINESS_REPORT.md及work/v3-intraday-input-acceptance.json。僅2330、觀察室不再修改；Goal IN_PROGRESS，下一步獨立盤中成交與現金標籤工程／合法新分鐘觀測。


## 2026-11-23 11:39 M1盤中3/5日獨立現金結算核心

新增research_intraday_labels／research_intraday_settlement／audit_intraday_cash_readiness，沿用費稅與shareholder_path，不改日線v2標籤／模型。明訂entry部分日算day1，訊號後首根分鐘開盤／exit13:30僅條件式情境，入場前低點不算後續風險；原始receipt／當日限制／action缺漏不造交易。實際11/23 10:30候選兩期限未成熟且缺輸入；3日11/25、5日11/27，M1已存標籤0／fit0，不假報ready。正式MySQL唯讀1／29表與主要archive SHA不變。8125四項HTTP200，Fugle真實報價2040.00／研究API仍null機率。相關63 passed，雙Python 1081 passed, 52 skipped, 10 warnings in 152.26s／1081 passed, 52 skipped, 10 warnings in 156.55s。詳見V3_INTRADAY_CASH_LABEL_ENGINE_REPORT.md及work/v3-intraday-label-acceptance.json。Goal IN_PROGRESS；僅2330，尚需M1標籤持久層／訓練與真實資料／成熟，原日線fit保留。
