# V3.0 資料契約

## 2026-11-22 17:04 歷史日K真實小批回補與續傳驗收

本輪新增 retained-raw-ohlcv-receipt-v1：未調整OHLC／volume_shares，turnover若來源提供則保留於原始JSON並由批次plan引用；不新增或偽造SQL欄位。received_at為真實來源接收，first_seen／available為今天實際處理，source_published_at未知則null。完整來源URL、SHA、市場、代號及年度窗口都需吻合才能提升；衝突／缺日不改值、不當休市。分類C事後研究，不認證歷史PIT。歷史全集未確定時coverage=null；candidate absence不當source failure。新舊來源／absolute與excess目標不混合。詳見 V3_HISTORICAL_OHLCV_BACKFILL_REPORT.md。


## 2026-11-22 10:44 唯讀共用配額與真實38根日K入庫

本輪已將唯讀網站與研究 Fugle transport 接到同一本持久控制檔：沿用既有配額／間距／活躍股設定、承接先前限制、完整60秒交接隔離及跨程序 request lease；缺檔或政策不符拒絕外連，不自動重建配額、不重試股利403。正式 ProviderControl 不寫入。兩個實際程序共3次出站（歷史2、報價1），8125十二項API最終全200／唯讀標頭，2330仍為FugleRestProvider，最後成交11/20，取得時間今天10:38:35。

兩檔2330／6488原10/23～11/20請求都HTTP200但缺10/23，父工作維持partial；將已取得、來源SHA／代號／市場驗明且完整的10/27～11/20十九日區段，各19根以原batch／游標離線入庫，額外HTTP0。沒有將子區段當成完整21日暖機。研究日K由8,250增至 **8,288筆、1,969檔、2025-03-03～2026-11-20**；本輪新增2025資料0、真實2026資料38，first_seen／available用今天實際處理時間，不回填歷史。直接Fugle來源各19根，仍缺10/23與尚未發生的11/23；其他價格來源分開，沒有拼接。

合格首次訓練特徵0、精確現金樣本0；3／5日已保存ready／pending／blocked各0／0／0，archive仍未建立。首次新契約真實訓練與獨立OOS未執行，舊負結果與15筆registry不變。完整公司行動、交易限制、成交成本與PIT證據仍欠缺；保持 **IN_PROGRESS／RESEARCH_ONLY／servable=false**。

Python3.12.14／3.10.11、Django5.2.18各 **870 passed、52 skipped、10 warnings**（596.47／622.68秒）；目標51 passed，公開網路guard marker0，MySQL opt-in本輪未跑。Django check通過、migration無差異；正式native readonly=1、29表筆數不變。保留初輪QA的301環境錯誤、交接期quote503、輔助程式誤讀日曆欄位而在HTTP前失敗的證據，沒有僅以exit0冒稱來源成功。

完整報告：`docs/v3/V3_SHARED_READONLY_CONTROL_REPORT.md`；機器證據：`work/v3-shared-control-final-evidence-20261122.json`。既有9個Windows工作保留，本輪未新註冊。**20:00工作仍選官方價格來源，未自動使用本輪Fugle資料；定時Fugle增量／明確來源接線仍未完成**。evaluate仍缺observed輸入、retrain仍blocked_data；不以手動38根入庫宣稱排程端到端通過。下一步優先完成同來源增量與20:00觀測接線、獨立標籤archive及必要結算證據，沒有擴大搜尋平台。

控制檔為私人營運狀態，不是行情或模型archive；帳戶／政策固定，不存Key。原始receipt實收10:38:06／09，價格first_seen與available保守採10:40:05處理時間。十九日子窗口有獨立job key與父缺日，原二十日窗口不被重新標記complete。


## 2026-11-22 10:14 補查完成：2025 櫃買日曆

有限查核官方114年度原始表成功（1次匿名HTTP 200），確認01-23／01-24僅結算不交易。新增2025研究日曆revision 1筆，實收10:13:28、實際入庫可得10:14:14台北時間；年度預定交易日245→243，舊as-of保留，沒有照抄TWSE或認證臨時休市完整性。連同2026，本輪共2次來源請求、2個研究日曆新版本。已達此項缺口的停止搜尋條件，不再擴大找來源。

生產碼自855 passed／52 skipped雙環境QA後未再修改；補查後正式MySQL仍readonly=1、29表筆數相同。新日K／合格特徵／精確現金訓練樣本仍0，首次訓練及獨立OOS未執行，既有負結果保留。8125的09:51真實Fugle驗收證據保留，未為本次補查重打行情。下一步：安全共享配額與同來源暖機，繼續解除公司行動／限制／PIT核算缺口；維持IN_PROGRESS／RESEARCH_ONLY。詳見 `docs/v3/V3_CALENDAR_CORRECTION_REPORT.md`、`work/v3-calendar-two-year-final-evidence-20261122.json`；下方舊檢查點的2025待核對已由本節解除。


## 2026-11-22 交易日曆實際修正與 8125 回歸

櫃買年度表的 rowspan／股票結算附註原未正確解析，已修正 `market/providers/trading_calendar.py` 並版本化快取。單次匿名官方 HTTP 200，2026 年增辨識 8 個休市日期，其中平日 4 日（02-12、02-13、04-06、10-26），年度預定交易日 247→243；不是完整實際可交易性認證。研究日曆只 append 1 個 revision，實際 available_at=11/22 09:34:41 台北時間，舊 as-of 不變。

2025 只讀跨市場比對仍差 01-23／01-24，未查核原始來源、未修改；不能照抄另一市場。兩股未來規劃窗口的 Fugle 快取各 18 日，過去缺 10/23、11/20，未來 11/23 未發生；不建立未來特徵、不混合價格來源。

研究日 K 8,250／1,969 檔、2025-03-03～2026-11-20，本輪新日 K 0、合格首次訓練特徵 0、精確現金樣本 0。3／5 日已保存 ready／pending／blocked 各 0／0／0（archive 尚未建立）；首次新目標訓練、獨立 OOS 未執行，舊負結果及 registry 保留。PIT、暖機、公司行動、交易限制、成本與結算證據仍未齊。

目標測試 39 passed；Python 3.12.14／3.10.11、Django 5.2.18 各 **855 passed、52 skipped、10 warnings**（596.32／619.14 秒），QA-only guard 公開網路 marker 0。52 MySQL opt-in 本輪未跑。保留錯誤測試路徑 exit 4 等原始失敗 log。

8125 受控重啟載入修正，五個實際 API 均 200／唯讀標頭；2330 為 FugleRestProvider，成交日 11/20、取得時間今天 09:51:34，未換 Fixture。正式 MySQL native readonly=1、29 表筆數不變；沒有 migration／發布。相對週報基線只改研究日曆及公開來源 journal，其他 archive 不變。完整 [本輪報告](V3_CALENDAR_CORRECTION_REPORT.md)；根目錄引用 `docs/v3/V3_CALENDAR_CORRECTION_REPORT.md`。整體維持 **IN_PROGRESS／RESEARCH_ONLY**。

日曆新增 parser_version；修正版本以本機實際入庫時間可得，先前 revision 保留。年度開休市表不認證個股可交易性或緊急休市；2025 差異標記 requires_source_verification。


## 2026-11-22 獨立 absolute 目標

新增 `short-absolute-net-return-raw-cash-v1`／`exact-absolute-cash-target-v1`／`retained-absolute-cash-inputs-v1`，target_kind=absolute_net_return，benchmark_policy=not_used_absolute_target。股票淨報酬可不要求市場基準；基準及超額結果為 null，不是 0。公司行動 coverage、可交易性／上下限、原現金費稅、PIT 特徵與訓練門檻不放寬。原版本與完整輸出／hash 保留。

新舊 target 驗證器互斥；原 observed label archive、dataset、model 及 maintenance 排程尚未接新目標，不能混寫。新 schema 正式接線須另作版本與獨立 OOS。事後取得歷史價格的 receipt 不倒填；B 類重建另需發布及原版本證據，不以日期欄代替。詳見 `V3_ABSOLUTE_TARGET_REPORT.md`。

## 2026-11-22 部分交易限制、FinMind 收據與 maintenance

TPEXProvisionalNextSessionLimits-v1 僅保存原始 CSV 明列的下一交易日上下限：按已觀測官方年度日曆對應預定日期，tradable=null、對應 provisional。first_seen／available 為實際派生時間，source_date 另存。6488 已保存 source_date=11/20、預定 11/23，不回套舊日期，臨時休市或更正須新版本確認；不是完整可交易性。

FinMind 兩筆免費 DividendResult 原始收據另存私人證據，事件日期不等於發布／取得時間；未提供 dataset_version、published_at 則 null。2330 回一列、6488 回空，均不能認證完整 action coverage。原始更多小數與公告顯示精度待核對，未將其轉為合格 action／PIT 特徵。

research-maintenance-v1 的 job 身分為類別＋市場，作用期間為 evaluate 當日、retrain 當月，另綁固定股票池、來源／成本設定、檔案及 services／providers 程式 SHA。job archive 只保存 checkpoint／嘗試，不是市場觀察或模型樣本。候選版本綁 dataset_sha256／source_code_sha256，缺資料不建立假 features／labels，資料或程式變動才再檢查。retrain 仍使用舊 exact-cash 契約；未實作的新 absolute 契約不能混進既有資料集或模型。

## FugleTotalReturnMinuteEndpoints-v1（2026-11-22）

獨立 ResearchReturnEvidenceStore 的 total_return_benchmark，限定 exchange=TWSE、symbol=IR0001、reference_market=TWSE／TWD／total_return_index。原始 Fugle minute body Decimal 解析，來源 URL 僅接受固定單日 historical/candles/IR0001 查詢；保留真實 HTTP body SHA、first_seen／available／修訂及 attribution。使用 09:00 分鐘 open 與 13:30 分鐘 close，末分鐘在 13:31 之後才可取得；不以前收或近鄰分鐘補端點。中間缺分鐘另報，指數 volume 未用作股票流動性。這是分鐘精度基準，不是觀測到股票成交或歷史特徵 PIT 認證。

此來源例外不適用 SessionConstraint、IX 價格指數、TPEx 或 TAIWAN_BROAD。原官方 close-only feed 保留且 open=null；沒有改標籤、費稅或市場可比性契約。實際 2025-03-04 一日 evidence 已入庫，取得時間 2026-11-22 02:24:14 台北，不能回填成當年已知。其餘端點、交易限制、公司行動及特徵仍缺。

## daily-prospective-shadow-v1／daily-shadow-input-v1（2026-11-21）

前瞻artifact與原fold分開，以shadow_model_json登錄。保存trained_at／valid_from／expires_at UTC、horizon=3或5、訓練／校準視窗與成熟時間、兩份樣本manifest、逐列輸入／標籤／日曆hash彙總、既有七特徵標準化／Logistic／Ridge／校準參數及成本版本。全為JSON，research_only，不載入執行序列化；時間／hash驗證不是來源／OOS認證。

daily-shadow-input-v1保存市場／代號／20:00訊號、官方年度日曆版本、21個連續排程日及已完成／已到站日K列、來源截至、行情日期、七項特徵與identity-bound SHA。FeatureStore的實際created_at另行回傳，回測as_of與當下建立時間不混同。無availability或缺窗為blocked_data，沒有向量；保存前重新用原始保留列重算特徵。

獨立research_shadow_prediction以exchange／symbol／model_id／model_version／horizon／signal_at為唯一鍵，保存實際prediction_at、來源截至、data_as_of、模型／manifest／feature／input／控制事件SHA、模型輸出、created_at及record SHA；mode固定prospective_shadow、label_status=pending_maturity、servable=false。新推論必須在訊號後5分鐘內，重試沿用原紀錄，晚補不得冒充事前預測。這是M3盤後模型，非M1盤中、已成交交易或到期績效；到期標籤接合待後續完成。

## candidate-review-ledger-v1（2026-11-21）

獨立`v3-model-governance.sqlite3`的research_lifecycle_event保存request_id唯一鍵、intent SHA、event JSON與SHA。事件包含model_id／version／horizon、expected_revision／實際revision、前後控制狀態、recorded_at UTC、模型及manifest SHA、原policy_document／policy SHA、audit、固定reason_code／actor代稱及previous_event SHA。BEGIN IMMEDIATE序列化，重試不覆寫，超10,000事件／10MB拒絕。不是Django模型或正式資料庫migration；不是模型權重、新聞、預測或績效資料。public API只給as_of metadata，不回actor。鏈式SHA不是簽章，尾部截斷需外部anchor比對。真實新增30事件不是30次交易／新模型訓練。

## official-research-open-data-v1（2026-11-20）

research_public_observation依source_key／event_key／內容修訂保存必要派生欄位、實際available、SHA與來源；同內容重試保留第一次版本時間，A→B→A保留第三修訂。feed snapshot保存成員ID與SHA，最新預告清單及歷史曾見資料分開。source state有next_attempt／last_success／failure_count，與job lease／run原子提交；失敗不抹舊資料。未產生CorporateAction或完整性證明。

benchmark_close的open=null，不能進次日開盤對齊標籤；exright_forecast／reference保留raw配股欄位及share_factor=null／usable_for_total_return=false。TPEx cash/share用CashDivdend而非CashDividend。金額文字，不經float；公告時點未知null，取得不倒填。來源／授權與119真實觀測證據見 V3_OFFICIAL_FEED_INTEGRATION_REPORT.md。

## long-pit-components-v2-diagnostics（2026-11-20）

公司與年度日曆以實際研究取得時間保存，不依來源資料日期倒填；日曆不保證臨時休市完整。長期向量為60日gross現金不再投資動能、月營收YoY、TTM淨利率、金融旗標與兩個缺值mask。動能要求61根已收完官方預期交易日日K及公司行為完整證明；缺資料vector=null。月營收75日、財季185日過期；YTD先差分、四季連續、來源或口徑衝突則缺值。金融淨利率不適用。新聞另存explanatory_news，未加入凍結基準向量。

每筆保存provenance、source_cutoff、input_sha256、缺日清單與不可覆寫feature_version；v1試組裝保留。LongSample接合須checksum／版本／公司／決策時間相符且標籤成熟；金額比例文字、mask整數，僅ML邊界轉數值。始終research_only／servable=false，不以零表示缺新聞或實際財報值。完整公式與實測見 V3_PIT_FEATURE_ASSEMBLY_REPORT.md。

## 長期權益／資料版本（2026-11-20）

CorporateAction保存市場／股票、source/event/revision、effective_date、kind、每舊股現金及股數因子、公告／首次取得／available時間。ActionCoverage保存有證據SHA的完整性區間與版本，完整區間不得含未來日期；最新不完整聲明覆蓋舊完整聲明。查詢先選事件最新版本再按生效日期過濾，避免移日後舊資料復活。

long-total-return-raw-cash-v1：raw OHLC+行動，股利不再投資、舊股權益先計、拆併改股數，入除息日不拿前股東股利。基準必須TWD／明確TR index與可比市場。沒有未驗證交易條件旗標時缺交易限制即停止。label.available_at是最晚來源可得時間，first_computed_at另存，不宣稱當時已實際跑模型。金額文字及SHA、標籤版本不可覆寫；126／252分開。

LongSample須有feature_available<=signal、exit<=label_available、成本／標籤版本及兩份SHA。金融與非金融分組，缺值用零placeholder+mask；不允許金融沿用製造業margin。Ridge只用成熟訓練資料與縮放，資料不足blocked_data；下行殘差是未校準代理，無獲利機率。

## 新聞身份／關聯（2026-11-20）

research_news_identity保存公司、事件、來源、kind=substantive_evidence/original_resource、digest與available_at。research_news_story_link保存同股兩端、理由／依據SHA及生效時間，不早於端點已知時點。原事件不改寫；同一SQLite讀取快照只解析截止前關聯，另列original_story_id、association_available_at及理由。原available_at不改。

news-story-baseline-v3-linked-corrections：candidate_story_groups含metadata，證據皆不足另列unverified_identity_groups，不計可核實獨立事件。source_cutoff涵蓋關聯知悉時間，input SHA含解析身份。未知發布日不新增方向，可信否認仍撤回舊說法。研究取得時間是實際讀取時間，不用出版時間回填；v1／v2保存快照保留。

## conditional-limit-utility-v1（2026-11-20）

訓練只採 target_date < evaluation_cutoff，候選分位數標籤又須早於 candidate_cutoff。保存 training_sha256、candidate_fits_sha256、model_sha256、條件統計及固定 rule；價量／費率數值保存 Decimal 文字，bool fill 指標必須明確，不允許未成交列有非零現金基準、不一致條件收益或正向 adverse bound。

條件特徵 zone_width_fraction 是訊號時已知、合法價位量化後的 ATR 半區間寬度／前收，並非精確 ATR。選價函式不接受目標日 outcome。選出候選必須再驗證合法 Decimal 價格、建立時間與訊號日及單日有效期。頻率只能稱 estimated_scenario_fill_frequency，真實 actual_fill_probability=null。無合格者 wait，沒有產生假推薦。

登錄 kind=limit_selector_json、horizon=1；與 fold_model_json 及 evaluation_report 分離載入。所有狀態 research_only／servable=false。研究模型與實際推論不寫既有 Django 模型表。

## 單日買進限價研究契約（2026-11-20）

BuyLimitPlan：exchange/symbol、order_created_at、input_available_at、eligible_start_at、valid_until、limit_price Decimal、shares 整數股、unit board/odd、cancel_below 可空。日期與價格級距版本限 2025–2026。DailyExecutionBar：完整 OHLC、trade_date、available_at、volume_shares、tradable bool/null、limit_down/up Decimal/null。禁止跨公司／市場／交易日配對；日 K 無法解析部分時段訂單。

輸出 touched 為獨立布林或 null，status 使用 fillable_under_assumption/unfilled/cancelled/blocked_data。actually_observed_fill 永遠 false；estimated_fill_probability/no_fill_probability 未估計則 null。未知狀態不能變成未成交 0 報酬。完整有效訊號才提供整體平均；部分有效另標 valued_subset。回放假設的 20:00 available time 不等於來源歷史 first_seen，頂層必須標 unverified。研究表不寫入既有 Django schema。

更新日期：2026-11-19（Asia/Taipei）

## 通用欄位

每個來源列至少應具備：

| 欄位 | 意義 | 規則 |
|---|---|---|
| source_id | 固定來源識別碼 | 不因顯示名稱變更而重用 |
| instrument_id | 市場與證券識別 | 上市/上櫃、代號及證券類別須明確 |
| event_at | 事件發生時間 | 不可與發布時間混用 |
| published_at | 來源發布時間 | 保留原時區、正規化 UTC |
| first_seen_at | 系統首次成功取得時間 | 不回填成發布時間 |
| available_at | 特徵可供模型使用時間 | 不早於 first_seen_at 及成功解析時間 |
| fetched_at | 本次抓取時間 | 每次取得保留同步紀錄 |
| source_revision | 來源版本/內容雜湊 | 更正新增版本，不覆寫歷史 |
| payload_hash | 正規化內容雜湊 | 用於冪等與去重，不作語意真值 |
| schema_version | 欄位版本 | 解析器改版可追溯 |

所有時間儲存 UTC，UI 轉 Asia/Taipei。金融數值使用 Decimal 或明確的定點尺度，不經二進位 float 建立。

## K 線

識別鍵為 instrument_id、interval、bar_started_at、revision。需記錄 OHLCV、volume_unit、is_final、first_seen_at、available_at、provider、provider_revision。未完成 K 不得供歷史訊號或回測使用。歷史供應商回補資料若無法還原當時可得時間，須標記 availability_unknown。

## 公告、新聞與財報

research_news_event 唯一鍵為市場、代號、event_id、來源及修訂。story_id 保留跨來源同事件識別，但目前資料仍須可信分組程序提供。連結與證據只保存 SHA-256，原文與支持句由既有系統依來源權利處理。baseline_score 保留舊規則 -2 至 2 的整數或 null，分析版本單獨保存。已否認／撤回及待確認內容使用 null 方向分數。發布時間未知可為 null，首次取得必填，可用時間未知則排除於 as-of 查詢。

保存原文標題/連結/來源、published_at、first_seen_at、available_at、全文雜湊、解析版本、事件群組、修正/撤回關係。事件去重不得抹除來源版本。公司季報/年度資料要保存財務期間、公告時間、可取得時間、單位、幣別、重編/更正狀態。

## 標籤與預測

research_prediction_record 已實作歷史研究紀錄。唯一鍵包含市場、代號、模型識別、版本、期限、訊號 UTC 時間與模式。payload 保存模型參數雜湊、輸入特徵雜湊、輸出及資料可用性限制，另有 payload 校驗雜湊與實際建立時間。歷史模式不替代系統當時已運行的前瞻預測紀錄。

research_feature_snapshot 已實作市場、代號、prediction_at、feature_version 唯一鍵，保存來源輸入 SHA-256、source_cutoff、JSON 與內容 SHA-256。source_cutoff 可以 null，代表沒有來源輸入，並由 feature JSON 保留缺值旗標。拒絕 source_cutoff 晚於 prediction_at、同鍵不同內容及非有限 JSON 數值。時間以帶時區、最多六位 microsecond 的 ISO 輸入。

標籤包含 signal_at、可成交時間/價格規則、持有期間、原始未調整價格及公司行動調整規則、交易成本版本、label_available_at。預測記錄 model_version、feature_snapshot_id、feature_as_of、prediction_created_at、horizon、輸出值與狀態。訓練列的所有特徵可得時間必須不晚於決策時間。

## 現況落差

研究財報檔案現已具備 research_fundamental_release。唯一鍵為市場、代號、來源、期末、指標、period_basis 與 revision。period_basis 限 single_period／year_to_date／instant。數值使用 Decimal 文字或 null，公告、首次觀測與可用時間均正規化 UTC。查詢必須固定來源，依期末、指標與口徑各取訊號時點可見的最後修訂。單位改變或數值更正必須使用新版本。真實資料匯入與版本恢復仍須來源提供明確修訂證據。

現有 MinuteCandle 沒有逐列 first_seen_at/available_at/revision；部分快照僅保存最新值；新聞與財報歷史更正版本不完整。P1 提案需以新增表保存觀測版本與同步狀態，正式遷移前先做 schema review 及備份/回滾計畫。

## 已實作的行情研究檔案

`ResearchPriceStore` 在獨立 SQLite 檔案保存已完成日 K 與分鐘 K 的版本。鍵為市場、代號、週期、來源、起始時間與來源版本。代號保留原文字，價格以十進位文字儲存，成交量使用股數整數或空值。時間以固定精度的 UTC 字串儲存，首次觀測不可早於收 K，模型可用時間不可早於首次觀測。可用時間未知時保留原列並排除於時點回放。

單批寫入使用交易。相同版本且內容相符時沿用首次紀錄。內容若有修訂，來源須提供新的版本識別碼。時點查詢固定市場、股票、週期與來源，按可用時間在截止時間內選取最後可見修訂。同時可用時，依寫入順序選取最後一筆。舊快取收集工作與本儲存層目前尚未接線。
# 前瞻到期結果獨立 archive（2026-11-21）

`research_shadow_outcome` 僅位於專用研究 SQLite，正式 MySQL 不新增表。實際 DDL 見 `market/services/research_shadow_outcomes.py::SCHEMA`。

| 欄位 | 型別與規則 |
| --- | --- |
| prediction_sha256 | TEXT；指向原不可變 prospective prediction，不接受 historical replay |
| settlement_key | TEXT UNIQUE；原預測＋標籤版本＋輸入＋狀態／缺項雜湊，重跑冪等 |
| status | pending_maturity / blocked_data / settled_research，前兩者無勝負數值 |
| computed_at | UTC TEXT；首次實際計算時間，不回填成歷史計算 |
| as_of | UTC TEXT；觀測截止，原預測時間 ≤ as_of ≤ computed_at |
| record_json / record_sha256 | 可驗證內容及其 SHA；含股票、模型、週期、來源輸入、成本、標籤與限制 |

結果 JSON 的 label_win 僅在 settled_research 為整數 0 或 1，淨報酬恰為零屬 0；缺資料不填 0。財務數值為 Decimal 文字，假設成交現金流由短標籤 v2 保留；長標籤契約不變。同一原預測有多個資料／成本修訂時，不能將修訂當成多筆獨立績效。當前 eligible_for_model_calibration=false，待模型目標成本契約對齊。



## 2026-11-21 前瞻到期結算核心與短標籤 v2

PASSED（隔離工程）：新增獨立、冪等、可追溯的影子到期結算；未成熟／缺資料不列勝負，成本修訂保留舊版，23 項新測試。短標籤 v2 補現金流與假設進出場時間；原長期版本保留。最終 Python 3.12／3.10 各 628 passed、51 skipped、10 warnings。真實七檔 ready_inputs=0、prospective model=0，本輪預測／訓練／真實結算均未執行，來源 archive SHA 未變。目標成本契約尚未對齊，結果 eligible_for_model_calibration=false；自動輸入 adapter／evaluate 批次尚未完成。正式 MySQL 未寫入，8125 唯讀 Fugle 模式不變。詳見 docs/v3/V3_SHADOW_OUTCOME_REPORT.md。整體 V3／P6 仍 IN_PROGRESS。


## 2026-11-21 精確成本模型目標與訓練接線

模型 schema `daily-prospective-shadow-cash-v1` 綁定 `exact-cash-target-v1`、`short-total-return-raw-cash-v2`、`tw-stock-cash-order-v1`、完整 CostProfile SHA 與委託股數。新資料列重建特徵／標籤，label_available_at 為原始標籤計算時間，來源可得時間與持有日曆另存。舊 schema 與估算模型保留，不能混訓。影子記錄保存目標契約；結算以整份契約相符及完整標籤判斷 eligible_for_target_matched_research_evaluation，eligible_for_model_calibration 仍 false。這不是統計合格證明。


## 2026-11-21 前瞻結果自動組建重訓資料

延用 observed-shadow-training-cash-v1，增加 construction_policy、split_policy、cohort、input_manifest、label_rebuild_policy、data_as_of 與 evidence_scope。input_manifest 連結原 prediction／outcome／feature／calendar SHA、原標籤輸入 SHA 及 UTC 重建 SHA。原資料不覆寫；重建須核對全部財務、現金流、時間及執行契約，不假稱舊 hash 由新表示重驗成功。資料來源為前瞻結果，只是後續重訓路徑，不是初始資料 bootstrap。


## 2026-11-21 無模型標籤累積與首次資料集

新增專用 SQLite `research_observed_cash_label`：sample_key、observation_key UNIQUE、exchange／symbol／signal_at／horizon、as_of、computed_at、status、record_json／SHA。JSON schema model-free-cash-label-v1，綁定 feature_version／SHA／保存時間、目標成本、完整 UTC 型別輸入、持有日曆及結果；history_kind 區分 observed_daily_signal 與 reconstructed_asof_input，沒有機率或模型欄位。ready 才有 label_win；未成熟及缺資料 null。所有新輸入先 UTC 正規化，bootstrap 逐次重建須精確核對 input SHA，不使用 legacy 重編碼相容處理。首次訓練 JSON 延用 observed-shadow-training-cash-v1，evidence_scope=observed_labels_without_model_dependency。


## 2026-11-21 櫃買官方日線接線與格式重試

新增 tpex_daily_quotes 公開來源 payload：trade_date、OHLC 十進位文字／缺值 null、volume_shares 整數、next_session_limit_up/down、limit_scope、parser_version／dataset／license_url／attribution。公共 feed 保留所有證券，promotion 才依取得當時主檔過濾普通股；研究價格來源 TPEXOfficialDailyOpenData，first_seen／available_at 不能回填交易日，未確認可成交與當日上下限不補造。


## 2026-11-21 官方日線真實匯入與研究資料排程

新增 offline_reparse：原格式失敗 run、CSV SHA、擷取證據須相符，來源可得時間為本次成功解析時間，原接收時間上界另存 raw_received_no_later_than。request_count=0、http_status=null，不偽造 HTTP 次數；原先更長的冷卻不得縮短。同原 run／回應／解析版本重跑不寫；舊回應不能撤銷後到的來源更正，最新交易日期不能倒退。沒有新增正式 MySQL schema。


## 2026-11-21 上市官方日線與明確市場排程

新增 TWSE 官方 CSV，沿用既有網址與檔名日期驗證；政府資料集 11549 為每日、免費、OGDL 1.0，保留 attribution。實際一次 HTTP 200 取得 1393 列，日期／檔名均 11/20；匯入 1086 根普通股日 K，排除主檔外 306、不完整／零量 1。TWSE 主檔 1089／active 1088，本批含 active 1087，1808 缺席待查。原 7122 根逐列 SHA 不變，現在 8208；與上櫃合計新增兩市場普通股日 K 1969 根，並非多年歷史或可用訓練樣本數。重跑 0 請求、0 新增，可得時間為 11/21 20:56，不回填為 11/20 已知。

上市工作使用獨立 source-key／OfficialSource 與 TWSE 任務名稱；上櫃既有任務、設定與授權範圍不擴張。兩者共用原 provider／journal／退避及 ordinary promotion，來源不混入 Fugle。上市任務已註冊且排程服務手動啟動退出 0，下次 11/22 20:30；上市自然時鐘觸發尚未觀察。新增 9 案，相關 53 passed；完整雙 Python 各 727 passed、51 skipped、10 warnings，268 檔 SHA 穩定。

已按唯讀流程部署 8125，來源 metadata 共 6 類，價格 8208、模型 15／發布 0，2330 Fugle 真實休市價 2000.00、21:15 重新取得。正式 MySQL session readonly=1、29 表聚合筆數相同。未改模型、舊績效、前端或正式 schema；整體 V3／P6 IN_PROGRESS，歷史深度、主檔定期更新、公司行動／執行限制、其餘作業與統計驗證仍待完成。詳見 V3_TWSE_DAILY_INTEGRATION_REPORT.md。


## 2026-11-21 真實來源到期結果接合與撤回

研究 evidence SQLite 表 `research_return_evidence` 主鍵身份為 kind／exchange／symbol／source／trade_date／revision，payload 與 SHA、available_at 一起驗證。kind 為 session_constraint 或 total_return_benchmark；前者 tradable 可 true／false／null，limit_down／limit_up 必須同時有值或同時 null；後者 open／close 可未知，僅接受 total_return_index／TWD／明確 reference_market。日期是證據生效交易日，不是來源抓取日，也不能把次日漲跌幅限制套到當日。文件 SHA／網址／attribution／first_seen／available 均必填，available >= first_seen，基準日資料不得先於 13:30 完成；這些欄位不自行證明使用授權或成交。

as_of 僅取可得的最新修訂，未知修訂會撤回舊值；最多 60 日窗口、不截斷。原日線以 end_at exclusive 限制事件範圍，prediction_at 獨立限制觀測時間。含限制的 ReturnBar 可得時間取價格與限制最大值，revision 為兩者 payload 的組合 hash。v1 adapter 只接受既有兩官方普通股 raw daily source，沒有跨來源補價。結果選項明確 allow_unverified_execution=false，不因讀到價格而解除成交保護。


## 2026-11-23T04:02:34.825181+08:00 凍結研究前瞻接線

已核對留存TWSE/MOF原件，新增11/23～12/31研究成本/tick版本，原經濟參數與歷史target不變；兩期限preflight已無成本缺項。官方最新日線明確連接既有官方批次暖機，價差衝突拒絕；新取得TWSA事後休市證據只append真實取得時間，未重算舊2026。21日預覽現在只缺尚未發生的11/23日K。

固定C1 5/10在原訓練成員共6fit、0校準器，2025分類損失略改善但Ridge RMSE略變差；未新評2026。C0/C1×3/5共4研究runtime接入既有20:00配置，30天有限shadow、不發布。21:00接入原Composite action/conditional session證據，修正不能只讀coverage漏事件的adapter。任務定義未改、配置有備份；實跑waiting/no_inputs、0自然預測與結果，不能宣稱自然端到端完成。

兩Python完整各1017/1017 passed、52 skipped、10 warnings；正式MySQL唯讀1、29表筆數不變。8125十三項HTTP200，真實Fugle/搜尋/熱門/歷史/新聞/研究API保留，無新視覺驗收。詳見docs/v3/V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md、work/v3-parallel-live-evidence.json及v3-parallel-activation-evidence.json。原Goal IN_PROGRESS；下一步原P6自然資料到站/成熟證據與其他P3～P5獨立缺口，不追加校準或2026調參。

詳細契約、來源、命令與回退：V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md。


## 2026-11-23 11:09 2330分鐘保存與覆蓋監控驗收

新增15,951根既有分鐘快取／61日（8/21～11/20），真實取得11/23 10:37，逐批及整批重跑新增0；無原始逐根收據，historical_pit_certified=false，不啟動M1訓練。補分鐘coverage API、週報指紋，並修正fundamental/news/long兩庫未納入輸入指紋問題。正式MySQL唯讀1／29表不變，日K/calendar/registry SHA不變；8125九個GET HTTP200且Fugle即時來源保持。雙環境1049 passed, 52 skipped, 10 warnings in 152.41s／1049 passed, 52 skipped, 10 warnings in 173.98s。本輪fit0、無新標籤／發布／migration／前端變動；週報人工呼叫真實入口成功、重跑沿用，不稱自然觸發。完整證據見 V3_MINUTE_CACHE_PRESERVATION_REPORT.md。Goal IN_PROGRESS；僅2330，觀察室已解決，20:00自然觀測／長期PIT等限制仍保留。


## 2026-11-23 11:15 P6凍結參考特徵診斷

新增research_feature_monitor，接原prospective／weekly背景流程；依凍結訓練standardizer檢查事前快照SHA與原21日來源，輸出標準化距離／缺證據，不fit、不校準、不發布。四個2330 C0/C1×3/5真實前瞻向量目前0、pending_prospective_inputs；人工Windows入口成功、重跑沿用，不能宣稱統計漂移驗證或自然觸發。正式MySQL唯讀1／29表、主要archive／registry SHA不變。雙Python 1058 passed, 52 skipped, 10 warnings in 177.43s／1058 passed, 52 skipped, 10 warnings in 181.76s；相關26 passed。完整紀錄 V3_FEATURE_INPUT_MONITOR_REPORT.md、work/v3-feature-distance-acceptance.json。Goal IN_PROGRESS；研究觀察室已解決、只2330、長期與自然成熟等資料限制保留。


## 2026-11-23 11:24 M1盤中PIT研究快照

新增獨立intraday-observed-price-input-v1／管理命令，沿用既有價格／日曆／FeatureStore／minute-entry-v2數學，與日線模型分離。完成K、實際到站、歷史同鐘點、10先前交易日及股張單位核對，ready輸入亦不冒充3/5日label。真實11/23 10:30與11/20 10:30均blocked、inserted0；前者分鐘實際取得晚於訊號、後者日曆當時未留存；未建立假快照、fit0。Fugle盤中端點未在共享唯讀allowlist啟用，未繞過或冒險重試403。正式MySQL唯讀1／29表、主要archive／registry SHA不變。雙Python 1063 passed, 52 skipped, 10 warnings in 156.81s／1063 passed, 52 skipped, 10 warnings in 158.51s，相關42 passed。詳見V3_INTRADAY_INPUT_READINESS_REPORT.md及work/v3-intraday-input-acceptance.json。僅2330、觀察室不再修改；Goal IN_PROGRESS，下一步獨立盤中成交與現金標籤工程／合法新分鐘觀測。


## 2026-11-23 11:39 M1盤中3/5日獨立現金結算核心

新增research_intraday_labels／research_intraday_settlement／audit_intraday_cash_readiness，沿用費稅與shareholder_path，不改日線v2標籤／模型。明訂entry部分日算day1，訊號後首根分鐘開盤／exit13:30僅條件式情境，入場前低點不算後續風險；原始receipt／當日限制／action缺漏不造交易。實際11/23 10:30候選兩期限未成熟且缺輸入；3日11/25、5日11/27，M1已存標籤0／fit0，不假報ready。正式MySQL唯讀1／29表與主要archive SHA不變。8125四項HTTP200，Fugle真實報價2040.00／研究API仍null機率。相關63 passed，雙Python 1081 passed, 52 skipped, 10 warnings in 152.26s／1081 passed, 52 skipped, 10 warnings in 156.55s。詳見V3_INTRADAY_CASH_LABEL_ENGINE_REPORT.md及work/v3-intraday-label-acceptance.json。Goal IN_PROGRESS；僅2330，尚需M1標籤持久層／訓練與真實資料／成熟，原日線fit保留。


## 2026-11-23 12:38:58 台北｜M1 持久層最終驗收（最新檢查點）

狀態 **M1_LABEL_PERSISTENCE_VERIFIED**，**不是 M1_MODEL_READY**。本段為最新狀態，先前數字保留作歷史檢查點。
Python 3.10／3.12 完整回歸各 1094 passed、52 skipped、10 warnings；兩邊 Django check 0 issues、退出碼皆 0；針對性 36 passed。
3／5 日各 1 筆稽核、真實 PIT 快照 0、合格標籤 0、可訓練樣本 0、本輪 fit 0；重跑新增 0／重算 0。
成熟與缺證據獨立、A→撤回→A 恢復及冪等、原始 HTTP SHA 不可由快取 SHA 替代均已通過隔離測試；不代表真實交易績效。
正式 MySQL session read_only=1、29 表筆數不變；25 原 archive／registry SHA 不變，9 任務 XML 不變；Guard／allowlist／配額政策未改。
8125 Fugle 真實報價 HTTP200；M1 仍 research_only、servable=false。來源權限 BLOCKED_SOURCE_PERMISSION；下一自然觀測 PENDING_OBSERVATION，不訓練、不註冊排程。
完整驗收：docs/v3/M1_LABEL_PERSISTENCE_FINAL_ACCEPTANCE_20261123_123858.md；機器證據：work/v3-m1-label-persistence-verified-20261123_123858.json。總 Goal 維持 IN_PROGRESS。
