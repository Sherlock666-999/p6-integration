# V3.0 P6 產品化與模型治理報告

## 2026-11-22 10:44 唯讀共用配額與真實38根日K入庫

本輪已將唯讀網站與研究 Fugle transport 接到同一本持久控制檔：沿用既有配額／間距／活躍股設定、承接先前限制、完整60秒交接隔離及跨程序 request lease；缺檔或政策不符拒絕外連，不自動重建配額、不重試股利403。正式 ProviderControl 不寫入。兩個實際程序共3次出站（歷史2、報價1），8125十二項API最終全200／唯讀標頭，2330仍為FugleRestProvider，最後成交11/20，取得時間今天10:38:35。

兩檔2330／6488原10/23～11/20請求都HTTP200但缺10/23，父工作維持partial；將已取得、來源SHA／代號／市場驗明且完整的10/27～11/20十九日區段，各19根以原batch／游標離線入庫，額外HTTP0。沒有將子區段當成完整21日暖機。研究日K由8,250增至 **8,288筆、1,969檔、2025-03-03～2026-11-20**；本輪新增2025資料0、真實2026資料38，first_seen／available用今天實際處理時間，不回填歷史。直接Fugle來源各19根，仍缺10/23與尚未發生的11/23；其他價格來源分開，沒有拼接。

合格首次訓練特徵0、精確現金樣本0；3／5日已保存ready／pending／blocked各0／0／0，archive仍未建立。首次新契約真實訓練與獨立OOS未執行，舊負結果與15筆registry不變。完整公司行動、交易限制、成交成本與PIT證據仍欠缺；保持 **IN_PROGRESS／RESEARCH_ONLY／servable=false**。

Python3.12.14／3.10.11、Django5.2.18各 **870 passed、52 skipped、10 warnings**（596.47／622.68秒）；目標51 passed，公開網路guard marker0，MySQL opt-in本輪未跑。Django check通過、migration無差異；正式native readonly=1、29表筆數不變。保留初輪QA的301環境錯誤、交接期quote503、輔助程式誤讀日曆欄位而在HTTP前失敗的證據，沒有僅以exit0冒稱來源成功。

完整報告：`docs/v3/V3_SHARED_READONLY_CONTROL_REPORT.md`；機器證據：`work/v3-shared-control-final-evidence-20261122.json`。既有9個Windows工作保留，本輪未新註冊。**20:00工作仍選官方價格來源，未自動使用本輪Fugle資料；定時Fugle增量／明確來源接線仍未完成**。evaluate仍缺observed輸入、retrain仍blocked_data；不以手動38根入庫宣稱排程端到端通過。下一步優先完成同來源增量與20:00觀測接線、獨立標籤archive及必要結算證據，沒有擴大搜尋平台。


## 2026-11-22 10:14 補查完成：2025 櫃買日曆

有限查核官方114年度原始表成功（1次匿名HTTP 200），確認01-23／01-24僅結算不交易。新增2025研究日曆revision 1筆，實收10:13:28、實際入庫可得10:14:14台北時間；年度預定交易日245→243，舊as-of保留，沒有照抄TWSE或認證臨時休市完整性。連同2026，本輪共2次來源請求、2個研究日曆新版本。已達此項缺口的停止搜尋條件，不再擴大找來源。

生產碼自855 passed／52 skipped雙環境QA後未再修改；補查後正式MySQL仍readonly=1、29表筆數相同。新日K／合格特徵／精確現金訓練樣本仍0，首次訓練及獨立OOS未執行，既有負結果保留。8125的09:51真實Fugle驗收證據保留，未為本次補查重打行情。下一步：安全共享配額與同來源暖機，繼續解除公司行動／限制／PIT核算缺口；維持IN_PROGRESS／RESEARCH_ONLY。詳見 `docs/v3/V3_CALENDAR_CORRECTION_REPORT.md`、`work/v3-calendar-two-year-final-evidence-20261122.json`；下方舊檢查點的2025待核對已由本節解除。


## 2026-11-22 交易日曆實際修正與 8125 回歸

櫃買年度表的 rowspan／股票結算附註原未正確解析，已修正 `market/providers/trading_calendar.py` 並版本化快取。單次匿名官方 HTTP 200，2026 年增辨識 8 個休市日期，其中平日 4 日（02-12、02-13、04-06、10-26），年度預定交易日 247→243；不是完整實際可交易性認證。研究日曆只 append 1 個 revision，實際 available_at=11/22 09:34:41 台北時間，舊 as-of 不變。

2025 只讀跨市場比對仍差 01-23／01-24，未查核原始來源、未修改；不能照抄另一市場。兩股未來規劃窗口的 Fugle 快取各 18 日，過去缺 10/23、11/20，未來 11/23 未發生；不建立未來特徵、不混合價格來源。

研究日 K 8,250／1,969 檔、2025-03-03～2026-11-20，本輪新日 K 0、合格首次訓練特徵 0、精確現金樣本 0。3／5 日已保存 ready／pending／blocked 各 0／0／0（archive 尚未建立）；首次新目標訓練、獨立 OOS 未執行，舊負結果及 registry 保留。PIT、暖機、公司行動、交易限制、成本與結算證據仍未齊。

目標測試 39 passed；Python 3.12.14／3.10.11、Django 5.2.18 各 **855 passed、52 skipped、10 warnings**（596.32／619.14 秒），QA-only guard 公開網路 marker 0。52 MySQL opt-in 本輪未跑。保留錯誤測試路徑 exit 4 等原始失敗 log。

8125 受控重啟載入修正，五個實際 API 均 200／唯讀標頭；2330 為 FugleRestProvider，成交日 11/20、取得時間今天 09:51:34，未換 Fixture。正式 MySQL native readonly=1、29 表筆數不變；沒有 migration／發布。相對週報基線只改研究日曆及公開來源 journal，其他 archive 不變。完整 [本輪報告](V3_CALENDAR_CORRECTION_REPORT.md)；根目錄引用 `docs/v3/V3_CALENDAR_CORRECTION_REPORT.md`。整體維持 **IN_PROGRESS／RESEARCH_ONLY**。

本輪沒有新增排程、fit、evaluate 輸入或新聞寫入；既有九工作保留。data_sync／predict 仍缺完整事前資料鏈；evaluate=no_inputs、retrain=blocked_data 的既有實際證據保留，並非正式訓練驗收通過。


## 2026-11-22 每週證據報告與隔離修復

補上每週 report service／command／Windows worker，正式週日 04:00 工作保留，原八個工作不改。相同 action 的一次性驗收於 08:40 自動到點，實際 1 報告／1 journal；正式 worker 重跑沿用，重算 0。臨時 task 已移除。正式週期與休眠恢復尚未驗收，登入／接電條件與事件 log 限制有記錄；特徵／校準漂移、月紙上績效沒有成熟參考資料，明示未評估。

修復舊跨程序測試因固定冷卻過期而真的連外：首次雙環境各 1 failed／847 passed，兩次只進臨時庫，不作來源驗收。修復後加入 QA-only 外網 guard，雙環境各 **849 passed、52 skipped、10 warnings**，marker 0；正式 MySQL 唯讀／29 表 count、真實來源 SHA 不變，五個 8125 API 200／Fugle 保留。詳見 [本輪報告](V3_WEEKLY_MONITOR_REPORT.md)，P6 整體仍 IN_PROGRESS，首次精確訓練與 OOS 未執行。

## 2026-11-22 03:42 維護排程已註冊並由 Windows 啟動

新增四個 evaluate／retrain 日／月工作，保留原四個 data_sync／predict 工作。已由 Task Scheduler 手動 Start，對照四份 worker log 與四筆新 journal，實際結果 no_inputs／blocked_data、fit 0。原生 XML 月觸發及權限已核對，未驗收自然時間／休眠恢復／真實成熟資料寫入。最新完整證據及回退見 [P6 維護報告](V3_P6_MAINTENANCE_REPORT.md)；資料及模型仍受阻，不能宣告 P6 完整 PASSED。QA312／QA310 各 842 passed、52 skipped、10 warnings，正式 MySQL 唯讀，8125 Fugle 保留。

## 2026-11-22 evaluate／retrain 入口與阻塞隔離

新增純研究 maintenance worker、管理命令與 Windows plan／run／status／WhatIf 入口，重用原結算、精確資料集、訓練器、Registry、lease／checkpoint。固定股票池、資料／程式 SHA 版本、來源更新丟棄、不可變候選重用與無 publish 護欄已驗證。Windows 真實兩檢查點共四次 job 嘗試只寫研究作業狀態，evaluate=no_inputs、retrain=blocked_data、重跑不重算，真實 fit 0。

雙 QA 最終各 824 passed／52 skipped／10 warnings；fixture fit 不計真實模型。**evaluate／retrain Windows 任務尚未註冊或自然觸發**，不宣稱四類排程完整通過；原資料同步／20:00 四任務保留。來源不足時工程接線可以繼續，但首次真實訓練與 OOS、來源／成本設定、月候選觸發及自然資料寫入仍待完成。詳見 V3_P6_MAINTENANCE_REPORT.md。

## 2026-11-22 研究結算來源補強

新增真實 Fugle 含息分鐘端點 evidence，不改正式行情、資料庫或模型發布。IR0001 單日 271 根驗證並 promote 1 個 benchmark day；股利 403 後保留共享冷卻，私有 owned schema 清理及服務關閉。正式 readonly=1、29 表筆數一致，8125 2330 真實 Fugle 休市快取來源／日期／取得時間未變。雙 QA 全量各 816 passed／52 skipped／10 warnings，未新增瀏覽器驗收。仍缺完整資料鏈，evaluate／retrain 排程未提前啟用，官方同步／20:00 任務保留，P6 整體仍 IN_PROGRESS。詳見 V3_FUGLE_TOTAL_RETURN_EVIDENCE_REPORT.md。

## 2026-11-21 M3前瞻研究影子核心

新prospective JSON與時序train/cal、PIT價格輸入重算、研究shadow事件及事前保存，三個預設乾跑命令完成隔離工程。雙Python各553 passed；真實ready0、新模型／預測0，不改舊fold或正式服務。8125仍不可連線，未宣稱本輪實站通過。見 V3_PROSPECTIVE_SHADOW_CORE_REPORT.md；成熟標籤、監控、M1、完整資格／發布／恢復及四類作業仍IN_PROGRESS。

## 2026-11-21 候選審查控制台帳

實際15產物新增30個治理事件、重跑0、全數未具完整發布資格；模型registry未改。CAS／冪等、hash與原政策、停用／退役、Windows rollback乾跑及只讀API as_of metadata完成。這是候選審查增量，不是完整前瞻shadow或正式發布回退；後者及四類作業仍IN_PROGRESS。今日DB／8125停止，未重啟、未冒充實站驗收。見 V3_CANDIDATE_REVIEW_LEDGER_REPORT.md、V3_TEST_EVIDENCE.md。

## 2026-11-20 首頁狀態驗收

四區塊／獨立JS與overview聚合已完成，8125實際V3與只讀搜尋、舊刷新隔離的瀏覽器驗收通過。雙Python479 passed，新Node9組；桌機與手機、無JS／鍵盤、防串股、有效快取及64秒實際輪詢均有證據。無真實新模型事件，不宣稱預測或完整真實行情回歸。詳見 V3_STATUS_UI_ACCEPTANCE_REPORT.md。完整模型治理／影子／作業未完成，另確認舊Stop-OwnedService歸屬分支安全缺陷待修；下方「新UI待做」為歷史紀錄，此次狀態UI已補上。

## 2026-11-20 狀態API實站更新

七GET獨立API、實際門檻重算與研究metadata／覆蓋已實作；8125七股、22個200與一個400檢查符合。15研究artifact、發布0，沒有產生模型機率或新推薦。3.10及隨附3.12.14獨立QA均476 passed。網站重載後health／ready及既有新聞worker正常；新UI、完整發布／回退、影子與營運自動化仍待完成。詳見 V3_STATUS_API_ACCEPTANCE_REPORT.md、V3_API_STATUS_CONTRACT.md，下方歷史紀錄保留，P6整體IN_PROGRESS。

## 2026-11-20 限價模型治理

已加入獨立 limit_selector_json 類型與 horizon=1，與日線 fold／評估報告分開載入。登錄前必須重算訓練及所有保存決策；真實模型首次新增一筆、重跑零筆，25 檔重載一致。模型仍 research_only、servable=false。重現不等於統計驗證，P6 正式發布仍受阻，前瞻影子與產品狀態尚待工程工作。見 V3_LIMIT_SELECTION_REPORT.md；全套 385 passed。

更新日期：2026-11-19（Asia/Taipei）  
狀態：**BLOCKED（候選模型未達發布門檻）**

## 2026-11-20 歷史研究推論紀錄

新增 research_predictions 與 research_prediction_record，保存市場、股票、模型識別／版本、期限、訊號時間、模式、輸入及模型 SHA-256、特徵與研究輸出。相同識別重跑沿用原紀錄，改變輸入時拒絕覆寫。載入重新校驗紀錄雜湊。模式固定 historical_replay，validation_status=research_only、servable=false。

新增 replay_research_prediction，讀取已登錄 fold_model_json 與明確特徵 JSON，核對原模型測試期間。盤後訊號時間固定台北 20:00。輸出機率及估計報酬使用字串，輸入資料的歷史可用性標為 historical_availability_unverified。這個入口用於歷史稽核，前瞻影子觀測、正式發布門檻及 API 整合仍待完成。

以本機 2330 日 K 產生原七項價格特徵，實際保存 2026-06-04 三日及 2026-06-08 五日紀錄，重跑均新增零。資料位於 work/v3-prediction-replays.sqlite3。原始市場資料只有 SELECT，兩份研究紀錄只寫入獨立 SQLite。全套 324 passed、51 skipped、10 warnings。

## 2026-11-20 可重載模型登錄

ResearchRegistry 增加 register_model、validate_model_artifact 與 load_model。fold_model_json 與 evaluation_report 保存為不同 artifact_kind，評估報告無法當作模型載入。模型必須具備三組完整樣本 manifest、正確期限、有效數值、特徵 schema 及原凍結期間。登錄前執行零輸入 schema／計算驗證，載入時驗證模型與 manifest SHA-256。

新增 register_fold_models，乾跑即逐份驗證所有模型參數與 manifest，檔案大小上限 5 MB。執行後每份模型以日期、版本及期限形成不可覆寫的識別。來源資料、來源序列與原評估門檻附於 manifest。正式啟用及影子預測的紀錄流程仍待完成。

實際從 work/v3-daily-manifest-artifacts-2f4f21c60536465cb5a77db7cbc83f2b.json 登錄十二份模型，版本 manifest-folds-v1，首次新增十二、重跑零。逐份 load_model 比對原始 JSON，十二份參數完全一致，均保持 research_only、servable=false。全套 320 passed、51 skipped、10 warnings，補充乾跑驗證後登錄專項 12 passed。

## 已完成的研究登錄工程

新增 research_registry.ResearchRegistry，於獨立 SQLite 保存不可覆寫的研究評估報告。每筆以 model_id、version、horizon 識別，保存報告 JSON、資料 manifest、各自 SHA-256、狀態及時間。相同版本重跑不新增，內容不同會拒絕。查詢時重驗兩份雜湊。

新增 register_research_report 及 model_registry_status。登錄的 artifact_kind 明確為 evaluation_report，狀態 research_only、servable=false。此階段尚未保存可執行模型參數，正式發布、影子推論、核准與回退流程仍待實作。登錄檔案的統計主張仍須以實驗內容及資料品質審查。

2026-11-19 13:57 UTC 實際登錄 work/v3_p2_research_20261119_r5.json，版本 p2-20261119-r5，3 日及 5 日共兩筆，重跑新增零。查詢回傳兩筆 checksum 通過、servable=false。登錄流程先發現 --version 與 Django 內建參數衝突，已修為 --run-version 並補命令實測。新增登錄程式後全套 308 passed、51 skipped、10 warnings；補充解析回歸後登錄專項 8 passed。

## 發布決策

本輪不把 P2/P3 研究模型接入正式預測 API，也不增加預測勝率、報酬機率或未驗證投資建議。保留現有報價、新聞、歷史圖與有明確「未驗證」標示的規則性摘要。

## 可核對依據

- P2 的 3 日與 5 日 walk-forward 研究未通過事先設定的發布條件：Brier score 未優於基準、ECE 高於門檻、成本後平均報酬的信賴區間下限未高於 0；5 日高預測機率組樣本數也低於最低要求，且實際表現差。細節見 `V3_P2_REPORT.md` 及 `work/v3_p2_research_20261119_r5.json`。
- P3 的 1,837 個下一交易日區間計畫中，1,427 個只是日 OHLC 下的 plausible fill。plausible fill 子集成本後平均報酬為 -0.804%，10-session moving-block bootstrap 95% 區間為 -0.969% 至 -0.486%；不能把觸及或日線推測成交說成實際成交。細節見 `V3_P3_REPORT.md` 及 `work/v3_p3_research_20261119_r2.json`。
- P4 缺少能與歷史訊號對齊的新聞 first-seen/version 時間；P5 缺少 PIT 財報及長期總報酬資料，兩者沒有可用 OOS 驗證結果。
- `market/services/composite_entry_model.py:11-119` 的 `entry-composite-v3` 是規則式分級：缺資料時回傳資料不足；資料齊全時以個股量價為起分，按多空方向門檻調整一級，再套大盤、續跌及跨因子風險上限。其輸出明確標記「綜合級別未經樣本外驗證」與 `confidence: 待驗證`，不是勝率模型。

## 正式發布前必備閘門

1. 每項輸入都有來源、時間戳、首次可得時間、版本與缺漏狀態；歷史回放只用當時可取得版本。
2. 交易成本、訊號時間、下一可成交時點、限價成交機率、停牌/漲跌停、公司行動與資料中斷均有可測試處理。
3. 以凍結測試集及多個時間段驗證，與簡單基準及舊規則模型比較；公布樣本數、區間估計、最大不利走勢及失敗案例。
4. 校準、淨報酬、風險與分級門檻通過事前登錄標準；未通過只可標為研究中，不可顯示機率或推薦級別。
5. 登錄模型/規則版本、訓練資料範圍、程式版本、部署時間、監控指標、停用門檻及回滾版本；部署先在隔離環境驗收。
6. 正式資料庫遷移、資料回補、外部排程或來源抓取的變更，需另行提供變更清單、影響、備份/回滾與使用者確認；本輪未執行。

## 現有產品狀態與下一步

網站已存在行情、搜尋換股、歷史圖、新聞與部分規則分析 API；這不代表 V3 預測產品已完成。先補齊合法 PIT 歷史資料並重做 P2–P5 驗證，再進入模型登錄、監控、UI/API 對外呈現及回滾驗收。未達門檻前，繼續清楚顯示研究狀態與資料不足。
# 2026-11-20 運維歸屬安全增量

修復未歸屬誤停，加入命令／程序樹／listener整體預檢、停止前PID重驗、原worker去重及stop-plan。mock與真實Windows隔離生命周期驗收完成；8125僅只讀核對，未重啟、未動DB。見 V3_PROCESS_OWNERSHIP_REPORT.md、V3_TEST_EVIDENCE.md。下方歷史「安全缺陷待修」已於本次解除；完整模型治理／前瞻／作業仍IN_PROGRESS。



## 2026-11-21 P6 Fugle 真實行情補充驗收

8125 已恢復 Fugle 真實來源，明確標示 MySQL 唯讀驗收；未發布 V3 模型。雙 Python 各 585 passed / 51 skipped / 10 warnings；真實瀏覽器 API 錯誤 0，1440/390/320 無水平溢出。休市日取得 2330 上個交易日 13:30 收盤價 2000 TWD。歷史／新聞保留舊時間，不假稱重新同步。正式背景寫入範圍待確認，整體 P6 尚未完成。詳見 [docs/v3/V3_FUGLE_SOURCE_ACCEPTANCE_REPORT.md](docs/v3/V3_FUGLE_SOURCE_ACCEPTANCE_REPORT.md)。


## 2026-11-21 前瞻到期結算核心與短標籤 v2

PASSED（隔離工程）：新增獨立、冪等、可追溯的影子到期結算；未成熟／缺資料不列勝負，成本修訂保留舊版，23 項新測試。短標籤 v2 補現金流與假設進出場時間；原長期版本保留。最終 Python 3.12／3.10 各 628 passed、51 skipped、10 warnings。真實七檔 ready_inputs=0、prospective model=0，本輪預測／訓練／真實結算均未執行，來源 archive SHA 未變。目標成本契約尚未對齊，結果 eligible_for_model_calibration=false；自動輸入 adapter／evaluate 批次尚未完成。正式 MySQL 未寫入，8125 唯讀 Fugle 模式不變。詳見 docs/v3/V3_SHADOW_OUTCOME_REPORT.md。整體 V3／P6 仍 IN_PROGRESS。


## 2026-11-21 精確成本模型目標與訓練接線

PASSED（隔離工程）：新增精確成本目標契約、來源證據重建資料列、JSON 訓練接線與影子／結算目標綁定。舊比例費用模型保留；不同成本或股數不混訓。新增 22 案，相關 74 passed；Python 3.12／3.10 完整回歸各 650 passed、51 skipped、10 warnings。真實七檔 ready_inputs=0、prospective model=0，本輪沒有真實訓練／新預測；來源 archive SHA 未變。目標相符只允許同定義研究比較，不是已校準或已通過 OOS。持有期成本／官方日曆 preflight 及自動資料 adapter 仍未接線。正式 MySQL 不寫入，8125 唯讀 Fugle 保留。詳見 docs/v3/V3_CASH_TARGET_TRAINING_REPORT.md，整體 V3／P6 仍 IN_PROGRESS。


## 2026-11-21 前瞻結果自動組建重訓資料

PASSED（隔離工程）：唯讀連結原預測、特徵、到期結果與日曆，自動形成精確成本訓練／校準 JSON。最新知識優先、同股同日去重、衝突不挑高收益、真實出場日期 purging；相同內容重跑不改檔，禁止覆寫不同版本。17 項新測試；Python 3.12／3.10 各 667 passed、51 skipped、10 warnings。真實 3／5 日預檢均因缺前瞻來源 archive 而 blocked_data，12 份既有研究檔 SHA 未變，未建空庫／訓練／發布。此路徑服務後續重訓，首次初始化仍需獨立於模型的標籤累積；整體 V3／P6 仍 IN_PROGRESS。詳見 docs/v3/V3_CASH_DATASET_ASSEMBLY_REPORT.md。


## 2026-11-21 無模型標籤累積與首次資料集

PASSED（隔離工程）：新增獨立觀測標籤，沒有模型／預測庫也可構建首次資料；區分當時觀測與事後重建，UTC 輸入先正規化再核算；未成熟／缺資料不計勝負，來源與股數目標須一致。16 項新測試；雙 Python 最終各 683 passed、51 skipped、10 warnings。真實 3／5 日預檢均 blocked_data，缺特徵／觀測標籤 archive；12 份既有研究檔 SHA 未變，未建立空庫／真實標籤／模型。自動來源 adapter 與作業排程仍待完成；Fugle 研究回補現行預算會寫 MySQL，不能繞過共享限流。8125 唯讀行情不變，整體 V3／P6 IN_PROGRESS。詳見 docs/v3/V3_MODEL_FREE_LABEL_REPORT.md。


## 2026-11-21 櫃買官方日線接線與格式重試

隔離工程：新增官方 CSV 解析、取得當時普通股主檔篩選、研究價格匯入與 dry-run 命令，來源不冒稱 Fugle，次日限價不當作當日限制。12 項新測試；最後 Python 3.12／3.10 各 695 passed、51 skipped、10 warnings，相關 26 passed。實際匿名試探 200／1020 列，但正式同步一次格式檢查失敗，journal 保留舊資料並退避至 19:37:08；立即重跑 requests=0。已修正 CSV 誤送 JSON Accept 標頭，真實原因仍待到期重試；未宣稱匯入成功。真實 promotion 預檢 0 列／blocked_data，研究價格庫 SHA 未變；正式 MySQL 唯讀與 29 表聚合筆數相同。8125 保留既有唯讀 Fugle，模型未發布；一次診斷重試等待中，不等同常駐排程驗收。整體 V3／P6 IN_PROGRESS，詳見 docs/v3/V3_TPEX_DAILY_DATA_INTEGRATION_REPORT.md。


## 2026-11-21 官方日線真實匯入與研究資料排程

真實資料：1020 列官方回應因 18 列「----」缺值標記曾整批失敗；保留兩次失敗、遵守退避，以同 SHA 回應離線重處理，requests=0／http_status=null，不冒稱新 HTTP 成功。實際匯入 883 檔上櫃普通股各一根 11/20 日 K，排除非主檔 125 列及不完整／零量 12 列；主檔 898 active，4804／8084／8291 本批缺席原因待查。原 6239 根逐列 SHA 一致，總 7122；重跑 0 新增、0 請求。

資料工作與 Windows 排程已接線；OfficialDaily 任務啟用，20:00 由排程服務手動觸發成功，退出碼 0，下一次自然時鐘 20:30 尚待觀察。本次只完成一類資料工作，其他特徵／推論／結算／重訓作業與完整歷史、公司行動、基準、新聞授權及統計資格仍待完成。16 個新增測試，相關 44 passed；安裝任務後修復 WhatIf 測試對實際專案未註冊的假設，改用臨時專案，未刪停真正任務。最後雙 Python 各 711 passed、51 skipped、10 warnings，266 檔來源 SHA 與最後測試版本一致。

正式 MySQL session 唯讀、29 表聚合筆數與基線一致；8125 API 顯示研究價格 7122、15 份模型產物／發布 0，2330 Fugle 休市快取 2000.00（最後成交 11/20 13:30、取得 11/21 14:00）。未宣稱本輪重新驗證上游憑證。noreload 程序尚未載入新日線來源 metadata；既有 p6-local restart 會走正常 worker 啟動，下一步須先補安全唯讀重啟再部署，不能用可能寫 MySQL 的流程。整體 V3／P6 IN_PROGRESS，模型 research_only。詳見 V3_PUBLIC_DAILY_JOB_REPORT.md 與 V3_TPEX_DAILY_DATA_INTEGRATION_REPORT.md。


## 2026-11-21 唯讀重啟修復、來源部署與時鐘排程驗收

已修復 p6-local restart 遺失唯讀政策並啟動正常寫入 worker 的缺口；增加明示 ReadOnlyAcceptance、沿用已保存 Python、啟動前驗證 Python／env、拒絕 provider 降級及已存在寫入 worker。正常模式保留原行為。7 項新增測試，相關 56 passed；最後雙 Python 各 718 passed、51 skipped、10 warnings，267 檔來源 SHA 與測試前一致。

實際停啟僅處理已驗證的網站程序，8125 重啟後 readonly=true、Fugle=true、新聞 writer 未啟動，正式 MySQL native readonly=1、29 表聚合筆數與基線一致。來源 metadata 已載入（5 類，新增上櫃日線 1020 列），研究價格 7122、模型產物 15／發布 0。2330 真實 Fugle 2000.00，最後成交 11/20 13:30 台北，11/21 20:28:53 重新取得；休市不是盤中新價。瀏覽器 1440／390／320 無溢出、0 頁面／API 錯誤，歷史 60 與既存新聞可讀但更新仍暫停。

20:30 未再手動啟動，依既定每日觸發、Task LastRunTime、退出碼 0 與對應日誌觀察到排程；下一次 11/22 20:30。Operational Event Log 原為停用，未啟用，非依 event 107 作證。兩次背景作業分為 20:00 服務手動觸發驗證與 20:30 自然時點；20:30 requests=0／inserted=0，不能冒稱第二次上游 HTTP 成功。新解析器下次正常 HTTP 取得仍待冷卻到期，模型及其餘作業／歷史覆蓋／統計門檻尚未完成。整體 V3／P6 IN_PROGRESS。詳見 V3_READONLY_RESTART_REPORT.md。


## 2026-11-21 上市官方日線與明確市場排程

新增 TWSE 官方 CSV，沿用既有網址與檔名日期驗證；政府資料集 11549 為每日、免費、OGDL 1.0，保留 attribution。實際一次 HTTP 200 取得 1393 列，日期／檔名均 11/20；匯入 1086 根普通股日 K，排除主檔外 306、不完整／零量 1。TWSE 主檔 1089／active 1088，本批含 active 1087，1808 缺席待查。原 7122 根逐列 SHA 不變，現在 8208；與上櫃合計新增兩市場普通股日 K 1969 根，並非多年歷史或可用訓練樣本數。重跑 0 請求、0 新增，可得時間為 11/21 20:56，不回填為 11/20 已知。

上市工作使用獨立 source-key／OfficialSource 與 TWSE 任務名稱；上櫃既有任務、設定與授權範圍不擴張。兩者共用原 provider／journal／退避及 ordinary promotion，來源不混入 Fugle。上市任務已註冊且排程服務手動啟動退出 0，下次 11/22 20:30；上市自然時鐘觸發尚未觀察。新增 9 案，相關 53 passed；完整雙 Python 各 727 passed、51 skipped、10 warnings，268 檔 SHA 穩定。

已按唯讀流程部署 8125，來源 metadata 共 6 類，價格 8208、模型 15／發布 0，2330 Fugle 真實休市價 2000.00、21:15 重新取得。正式 MySQL session readonly=1、29 表聚合筆數相同。未改模型、舊績效、前端或正式 schema；整體 V3／P6 IN_PROGRESS，歷史深度、主檔定期更新、公司行動／執行限制、其餘作業與統計驗證仍待完成。詳見 V3_TWSE_DAILY_INTEGRATION_REPORT.md。


## 2026-11-21 資料先於訊號與有限重試窗口

已實際調整兩個 owned official_daily 任務：每日 18:00 起每 15 分鐘檢查、最後 19:45，19:59 停止，預留 20:00 訊號。Windows 重複期間可能含終點，改用 119 分鐘避免 20:00 新啟動；原 20:00／五分鐘推論契約未改。新 reschedule 僅接受既有相符 action／設定／授權／來源與所有權，拒絕活動中任務，支援 WhatIf，私人 XML 留在 work。完整 Actions／Principals／Settings 節點與設定檔 SHA 前後相同；未改帳號、動作、來源範圍或 MySQL。

8 次是執行機會而非 8 次 HTTP；隔離測試中斷線僅 18:00／18:30／19:30 三次請求，Retry-After 三小時只有第一次，成功後同窗口也僅一次。既有 journal 決定請求與冷卻，未重設 quota。新窗口自然觸發尚待 11/22 18:00；晚恢復時 StartWhenAvailable 可能補抓，晚到資料仍不得回填進 20:00 訊號。

新增 5 案、相關 10 passed；完整雙 Python 各 732 passed、51 skipped、10 warnings，269 檔來源 SHA 穩定。正式 MySQL native readonly=1、29 表聚合筆數一致，8125 health／ready 正常；Fugle、模型及前端未變。此為 data_sync 的時序修正，不是 predict／evaluate／retrain 全部上線。後續先串接交易日、當日資料到站與錯過訊號的明確跳過，再接特徵／模型作業。整體 V3／P6 IN_PROGRESS。詳見 V3_DATA_WINDOW_REPORT.md。


## 2026-11-21 每日研究作業與真實排程執行

完成 `research_daily_prediction.py` 與預設乾跑命令 `run_daily_research_prediction`：以台北當日 20:00／20:05 窗口、官方交易日曆、事前公司主檔及單一市場官方日線建立特徵。每市場最多 2,000 檔，超限明確拒絕；21 個完整交易日不足則列缺項。八個來源／輸出 archive 必須分離。獨立 job lease、同日／設定結果共用、當日錯過不回填、逐股錯誤隔離與批次期限均已測試。模型由明確身份指定，不能用 holdout 選最佳模型；精確現金成本契約及未來持有交易日／費用有效期先檢查，再沿用 registry／governance／shadow 既有控制。沒有模型時僅保留合格輸入，不能生成機率或宣稱已預測。

新增兩個 Windows owned prediction 任務，分別 TWSE／TPEX，每日台北 20:00、Interactive／Limited、IgnoreNew、StartWhenAvailable、最長 6 分鐘，不需瀏覽器。實際排程服務人工啟動在 22:01，皆 exit 0；今天週六，journal 分別記錄 22:02:02／22:02:05 `closed`，新特徵／預測／HTTP／MySQL 寫入均 0。自然 20:00 觸發尚未觀察，下次 11/22 20:00；開機但未登入、關機與主機休眠仍有限制，晚恢復不能補造過去預測。目前模型清單為空，排程首版只啟用合格輸入保存／缺項紀錄；自動模型選用、evaluate、retrain 仍待串接，不宣稱四類自動化完成。

首次真實啟動 exit 1 暴露 PowerShell `@('--'+$name,$path)` 被解析成單一參數，尚未進入 Python 計算。已改成 `@("--$name",$path)`；新回歸在含空白目錄真正呼叫 Python argparse，先紅再綠。另兩次新增整合測試曾因測試使用錯誤的 append 方法／history wrapper 欄位失敗，已修正測試並保留紀錄；沒有藉此更改研究規則。最終 19 項針對測試通過，涵蓋 real SQLite／完整合成訓練→事前登錄啟用→精確成本推論／重跑 0 次／未啟用拒絕；所有合成樣本僅工程測試，非真實績效。

完整雙 Python 回歸結果見下方 log。全套收集後新增了上述一項參數測試，並只修正 scheduler；`source_delta_during_full_suite` 保留這兩檔差異及最終 274 檔 SHA。其餘來源一致，差異由最終 19 案重驗覆蓋；不能把全套數字寫成包含尚未收集的新案例。51 個正式 MySQL opt-in 明確未執行；10 個舊版 CheckConstraint 警告未消失。

8125 首頁、V3 model-status 與 data-coverage 三個實際 HTTP 回應皆 200。未改前端、Fugle／fixture 選擇或正式模型；本輪沒有新瀏覽器畫面驗收。正式 MySQL 使用 native readonly=1，29 表聚合筆數與來源驗收基線相同；僅新增獨立研究 job archive，真實研究日線仍 8208、沒有新真實訓練或預測。整體 V3／P6 IN_PROGRESS。下一步：來源到精確成熟標籤的型別 adapter、到期 evaluate、初始資料集與定期 retrain／治理；主檔更新、資料深度、公司行動／交易限制及其他模型驗證仍缺，不能以排程成功當成預測有效。

實際完整結果：

- py312: 750 passed, 51 skipped, 10 warnings in 451.51s (0:07:31)；`work\pytest-daily-job-py312-091e5cc627274e75a07f985719221233.log`
- py310: 750 passed, 51 skipped, 10 warnings in 470.83s (0:07:50)；`work\pytest-daily-job-py310-7ed551de136f44d59ca4b08e6151dda8.log`

兩版本針對測試各 19 passed；`work/v3-daily-controller-native-fixed.log`（3.12）及 `work/v3-daily-controller-native-py310.log`（3.10）。Django check 無問題，命令完整 help exit 0。


## 2026-11-21 真實來源到期結果接合與撤回

新增研究專用 `ResearchReturnEvidenceStore`（當日交易限制與含息基準版本），保存市場／代號／有效交易日／來源／原始網址／文件 SHA／attribution／首次觀測與可得時間。Decimal、bool／未知狀態、修訂衝突、checksum、HTTPS 原始交易所及獨立 archive 有驗證。新修訂的未知值會撤回舊限制，不會回退到較早 true；只有指數收盤的證據可保存，但絕不補造開盤。這是保存與型別驗證，不等於自動確認每個網址的使用權或已取得原始文件；來源接入仍須通過取得／授權／receipt 驗證。

`build_realized_inputs` 從官方日曆選 T+1～T+3／T+5，以明確來源取得原始日線、當日有效限制、公司行動完整性及含息基準，輸出既有精確現金標籤所需型別。晚到交易限制的 available_at 與來源 hash 納入 ReturnBar；禁止套用別日限制、補造 tradable、把預告當完整公司行動或使用前收冒充基準開盤。PriceStore 新增相容的 exclusive end_at，事件區間與觀測截至時間分離，故不會為了限制持有日期而倒填取得時間。既有呼叫不傳 end_at 時保持原結果，來源不跨 Fugle／官方拼接。

新增批次 `evaluate_results`／`evaluate_research_results` 命令，預設乾跑、近十日／最多一萬筆明確 cohort，超限要求縮小日期，不靜默截斷。對每個已保存特徵分別觀測 3／5 日標籤；對每個事前預測使用該預測自己綁定的成本與股數，寫入既有不可覆寫 outcome。缺費用設定不假設費率，未成熟不算零盈虧；真實更正／撤回新增版本，重跑相同結果新增 0。各股錯誤與缺項隔離，報告區分 no_inputs、pending、blocked 和 ready／settled，最多展示 20 筆細節的限制有標明，總數不截斷。沒有 HTTP、ORM、模型訓練或正式發布。

工程隔離測試通過：完整合成價格／限制／含息基準／公司行動→PIT 特徵→標籤；手續費及稅後現金獨立核對為買進 100143、賣出 100553，僅合成案例，不是真實績效。事前註冊及 shadow 啟用的合成精確成本模型也能結算，target matched 但 eligible_for_model_calibration=false／servable=false；同結果重跑不重複寫入。撤回限制後原 ready 結果保留，新結果 blocked／label_win=null。期間邊界先紅再綠；一次測試因把 Decimal 的 100143.0 與顯示字串比較失敗，改為精確 Decimal 數值核對；另一輪假時鐘破壞 isinstance／UTC 正規化，已修正隔離時鐘，未改財務核心來配合測試。原始失敗 log 保留。

實際兩市場命令皆 exit 0、no_inputs（尚無每日合格特徵與前瞻預測），沒有新增研究標籤、outcome、模型或資料表。另七股（2330／2881／2882／2603／2618／1216、TPEX 6488）×3／5日，以 11/16 20:00 為診斷訊號，共 14 窗口為 blocked_data／pending_maturity。這不是事後生成預測；只檢查來源是否足以結算，使用明示且未驗證的標準成本診斷情境，未計算績效。當前缺官方持有期間價格、當日限制與完整公司行動；twse_total_return 真實 feed 仍只有收盤，尚無可核實開盤。action／constraint source 尚未配置，typed evidence archive 沒有建立。八個實際研究 archive SHA（含不存在狀態）前後一致，真實新增標籤 0，研究日線仍 8208。

8125 四個 HTTP 回應 200；2330 仍 FugleRestProvider／realtime，休市最後成交價 2000.00，最後成交 11/20 13:30 台北；取得時間沿用 11/21 21:15，不冒稱本次新抓取。沒有新瀏覽器畫面驗收。正式 MySQL native readonly=1、29 表聚合筆數與基線一致。未新增依賴、migration、正式資料寫入、模型或回測績效；short-total-return-raw-cash-v2 的含息基準依賴也未偷改。絕對報酬對 benchmark 的過度依賴是既有版本限制，若日後分離需新標籤／target 版本，不能混合訓練。

整體 V3／P6 仍 IN_PROGRESS。到期評估核心與 CLI 已完成，尚未註冊 evaluate／retrain 背景任務，不能宣稱四類自動化完成。下一步安全工程為版本化評估排程、來源原始 receipt 到 typed evidence 的合法接入與完整公司行動／限制／基準覆蓋，接著初始資料集與重訓作業；未具資料資格的模型持續 research_only。既有兩市場 data_sync 與 daily prediction 任務未改動，真實行情與研究資格分離。

本輪完整回歸（280 檔來源 SHA 與測試前一致）：

- py312: 771 passed, 51 skipped, 10 warnings in 444.15s (0:07:24)；`work\pytest-realized-inputs-py312-5d9fc4d16e564cdfa380dab6043d1206.log`
- py310: 771 passed, 51 skipped, 10 warnings in 466.64s (0:07:46)；`work\pytest-realized-inputs-py310-3558392fd7d24e2ca38d12290c554539.log`

針對測試 `work/v3-evaluate-targeted-final.log`：45 passed。Django check 無問題。51 個 MySQL opt-in 未執行，10 個既有 CheckConstraint 警告保留。


## 2026-11-21 獨立 MySQL 真實整合與更正追蹤修復

原本被略過的 MySQL 整合案例現已實跑。正式帳號建立新 test_v3_ 庫回 1044；scope 證據 created=false／writes=0，沒有提升正式權限或改用正式庫。改用既有 MySQL 8.4.11 執行檔、全新 ASCII 私有 work 資料目錄、獨立 127.0.0.1:33309 與隨機臨時帳號，沒有複製原資料。兩次 Unicode 路徑啟動遇 InnoDB 重複 tablespace 掃描，均中止並保留，沒有刪舊檔或停用檢查；採 ASCII 目錄後啟動成功，根因仍不擴大推斷為已確認的 MySQL bug。另處理本機 root host 與私有 CA 不相符的初始化設定，所有調整只在新測試實例；正式 my.ini、帳號／授權、TLS、datadir 及 33308 服務未改。

新增 DisposableMySQLScope 限制新 test_v3_audit_ 隨機庫：先證明不存在，只有 CREATE 成功才取得清理權；阻擋跨庫寫入、全域設定、OUTFILE 與未知操作，其他測試客戶端僅寫該庫。DB fixture 真正執行 Django setup_databases／現有 migration，測試結束由 Django DROP；失敗遷移的補清理也只能刪本次成功建立的庫。原正式資料庫從未作為測試 NAME，外部 DNS／HTTP 在該測試程序禁用；兩版本各使用不同新庫。實際私有 TLS 使用自身生成 CA 的 VERIFY_CA（僅 DEBUG 測試），記錄 cipher，不能當作正式 VERIFY_IDENTITY 驗收。兩次最後執行各建立／刪除 1 庫，denied=0、remaining=false，SQL/參數不寫入 scope 日誌，來源 hash 與當前一致。

測試過程曾意外在 traceback 顯示臨時測試帳號密碼，這是可避免的操作錯誤。已立即 ALTER USER 撤換，遮蔽工作區日誌；未遮蔽鑑識原件只留私有測試目錄，不交付。新增逐行緩衝 RedactingStream，連跨多次 write／flush 的憑證也遮蔽，5 項隔離測試通過。正式 DB／Fugle 憑證未變或顯示。當前臨時帳號只屬於已關閉的私有實例；instance.json、private-account.sql、憑證 PEM、資料目錄與敏感原始錯誤 log 均不匯出。

真正的產品缺陷：Yahoo 同網址更正改變事件內容簽章後，舊 _snapshot 只以故事簽章追蹤，導致 change_reason 錯標 new_evidence。新增獨立原文 URL 身份 digest 和 news-source-identity-v2；跨簽章仍能辨識 evidence_correction。舊快照格式第一次升級標 source_identity_updated，不冒稱新市場事實。URL marker 僅是輸入來源追蹤，不是額外計分事件；story grouping、新聞情緒規則 news-evidence-v6、獨立事件計分、模型權重與績效均未改。原整合更正案例由失敗到通過，新增兩項單元回歸。

其他失敗屬測試契約／隔離問題，未放寬網站：runner 必須在 Django setup 前允許 testserver；各獨立案例清除其自身程序的 rate limiter 計數，案例內仍使用真實限流。缺大盤／法人／新聞時 composite rating 依既有保護為 null，只能有 preliminary 暫估；更新過時測試，沒有讓缺項產生推薦。歷史 OHLCV 原 API 已輸出兩位小數，修正舊四位字串預期並補明文件。共享額度測試改用一致的合成時鐘，同分鐘確實累積 2、跨分鐘正確重設為 1；不修改真實配額、租約時限或回測資料。保留各輪 31/20、47/4、49/2、50/1 等失敗紀錄，沒有重試後隱藏它們。

最後雙版本獨立 MySQL 各 52 passed／0 skipped／3 migration deprecation warnings；一般完整回歸各 803 passed／52 skipped／10 warnings。52 項 skip 只代表一般純測試命令不連 MySQL，它們已在上述獨立實例另外通過，不能把兩種環境寫成同一命令零略過。完整純測試使用不存在的 unit DB 名與未監聽 65534 埠、空測試密碼／空 Fugle Key，不能意外接入正式庫。新增 30 項 SQL scope／遮蔽測試，加兩項更正單元及一項分鐘邊界參數；不是新策略回測。

私有實例於驗證無 test_v3_audit_ 庫後以 SQL SHUTDOWN 正常關閉，33309 已不監聽；正式 33308 listener 仍原 PID 16656。正式 native readonly=1，29 表聚合筆數在重啟前後及基線一致。8125 依 stop-plan 驗證原 PID 歸屬後以 fugle／ReadOnlyAcceptance 重啟，root PID 7980（listener 20088）、health/ready 正常、無 news writer。六個實際 HTTP 均 200：首頁／2330 搜尋／報價／60 根歷史／30 則已保存新聞／V3 狀態。23:13:34 台北真實 Fugle 重新取得 2330=2000.00，最後成交仍 11/20 13:30、market_state=closed，沒有 fixture fallback 或補造盤中價格；歷史 60 根至 11/19、明示 stale。新更正機制部署，但沒有在正式庫製造更正事件；更正案例僅隔離實例通過，沒有新瀏覽器畫面驗收。

本輪沒有 migration 新檔、正式 schema／資料寫入、模型／績效覆寫、真實訓練或預測。V3／P6 整體 IN_PROGRESS：evaluate／retrain 排程與模型資格接合仍待做，歷史深度、當日限制、完整公司行動與含息基準開盤等缺項仍存在。不能把 MySQL 整合通過當成統計模型已驗證；正常新聞 writer 仍因正式資料零寫入要求而暫停。

實際結果：

- py312：803 passed, 52 skipped, 10 warnings in 105.24s (0:01:45)；獨立 MySQL 52 passed、3 warnings。
- py310：803 passed, 52 skipped, 10 warnings in 108.22s (0:01:48)；獨立 MySQL 52 passed、3 warnings。

- `work\pytest-mysql-safety-py312-6648f64cde0342898529413dd16afced.log`
- `work\v3-disposable-mysql-clock-final-py312.log`
- `work\v3-disposable-mysql-result-ca1091c159cc.json`
- `work\pytest-mysql-safety-py310-2bb37baacd764158be0b871a130a591f.log`
- `work\v3-disposable-mysql-clock-final-py310.log`
- `work\v3-disposable-mysql-result-ff7f2198cea1.json`


## 2026-11-23 03:11 補充路線圖步驟1～3實跑

步驟1基準收尾DONE_VERIFIED/RESEARCH_ONLY，2366列明細與API一致。步驟2真實資料歷史predict→save→evaluate、重跑0通過，已接既有shadow/absolute結算/查閱；自然推論仍因成本contract只涵蓋至11/20而BLOCKED_DATA、自然預測/成熟PENDING_OBSERVATION。既有20:00任務仍model-free，未暗中啟用raw配置。步驟3已執行預凍結C0/C1共36fit，3/5日三fold皆小幅改善，配對Brier/LogLoss區塊95%上界<0，可保留研究挑戰者；C2無新增合格PIT版本而BLOCKED_DATA。未新評2026、未發布、未覆寫模型。

完整QA兩Python各1004 passed/52 skipped，最後查閱guard改動各33相關passed；正式MySQL唯讀1、29表筆數不變，Fugle/研究API HTTP200。所有研究局限及真實命令在docs/v3/V3_ROADMAP_2330_BATCH_REPORT.md；證據work/v3-2330-minimal-observation與work/v3-2330-bounded-experiment-3ad8687c9bb8。整體Goal仍IN_PROGRESS，不以補充小批次取代原P0～P6。下一步未來成本版本與既有任務選擇接線，不再開新搜尋輪。


## 2026-11-23 04:02 未來成本、官方暖機與C0/C1並行研究接線

已核對留存TWSE/MOF原件，新增11/23～12/31研究成本/tick版本，原經濟參數與歷史target不變；兩期限preflight已無成本缺項。官方最新日線明確連接既有官方批次暖機，價差衝突拒絕；新取得TWSA事後休市證據只append真實取得時間，未重算舊2026。21日預覽現在只缺尚未發生的11/23日K。

固定C1 5/10在原訓練成員共6fit、0校準器，2025分類損失略改善但Ridge RMSE略變差；未新評2026。C0/C1×3/5共4研究runtime接入既有20:00配置，30天有限shadow、不發布。21:00接入原Composite action/conditional session證據，修正不能只讀coverage漏事件的adapter。任務定義未改、配置有備份；實跑waiting/no_inputs、0自然預測與結果，不能宣稱自然端到端完成。

兩Python完整各1017/1017 passed、52 skipped、10 warnings；正式MySQL唯讀1、29表筆數不變。8125十三項HTTP200，真實Fugle/搜尋/熱門/歷史/新聞/研究API保留，無新視覺驗收。詳見docs/v3/V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md、work/v3-parallel-live-evidence.json及v3-parallel-activation-evidence.json。原Goal IN_PROGRESS；下一步原P6自然資料到站/成熟證據與其他P3～P5獨立缺口，不追加校準或2026調參。


## 2026-11-23 04:12 P6近期研究觀測介面

首頁模型可信度新增可展開的3/5日自然觀測/歷史重播/C0-C1版本，沿用黑灰樣式與既有60秒讀取；換股清空、晚回拒絕、重複選不重讀。實站發現中斷後切回的快取缺口已修復。8125 Edge真實API、1440/390/320零水平溢出、鍵盤/無JS/延遲換股及切回皆通過，page errors0；PNG已查看。最後UI相關雙Python各40 passed，Node11套；完整1017快照在UI之前，未混算。正式MySQL唯讀1/29表不變，無fit/2026新評估。詳見docs/v3/V3_RESEARCH_OBSERVATION_UI_REPORT.md與work/v3-observation-ui-20261123T041103/acceptance.json。Goal仍IN_PROGRESS，正式推薦關閉。


## 2026-11-23 04:24 P6版本綁定前瞻診斷

新增純讀取prospective monitor，接既有weekly v2：原始機率/實際現金標籤描述統計、註冊/模型/target/成熟時間核對、撤回優先、runtime到期提醒。未成熟/回播/版本不符不計分，不做fit/發布/2026新評估。真實Windows任務Running→Ready/result0，4個effective版本自然樣本皆0、metrics=null；同輸入重跑沿用原報告。不是自然週日觸發或成熟驗收。完整雙Python各1026/1026 passed、52 skipped、10 warnings；正式MySQL唯讀1/29表不變。詳見docs/v3/V3_P6_PROSPECTIVE_MONITOR_REPORT.md、work/v3-prospective-monitor-acceptance.json。Goal仍IN_PROGRESS；不把此工作替代校準漂移、紙上策略/資金回測或長期模型工程。


## 2026-11-23 11:09 2330分鐘保存與覆蓋監控驗收

新增15,951根既有分鐘快取／61日（8/21～11/20），真實取得11/23 10:37，逐批及整批重跑新增0；無原始逐根收據，historical_pit_certified=false，不啟動M1訓練。補分鐘coverage API、週報指紋，並修正fundamental/news/long兩庫未納入輸入指紋問題。正式MySQL唯讀1／29表不變，日K/calendar/registry SHA不變；8125九個GET HTTP200且Fugle即時來源保持。雙環境1049 passed, 52 skipped, 10 warnings in 152.41s／1049 passed, 52 skipped, 10 warnings in 173.98s。本輪fit0、無新標籤／發布／migration／前端變動；週報人工呼叫真實入口成功、重跑沿用，不稱自然觸發。完整證據見 V3_MINUTE_CACHE_PRESERVATION_REPORT.md。Goal IN_PROGRESS；僅2330，觀察室已解決，20:00自然觀測／長期PIT等限制仍保留。


## 2026-11-23 11:15 P6凍結參考特徵診斷

新增research_feature_monitor，接原prospective／weekly背景流程；依凍結訓練standardizer檢查事前快照SHA與原21日來源，輸出標準化距離／缺證據，不fit、不校準、不發布。四個2330 C0/C1×3/5真實前瞻向量目前0、pending_prospective_inputs；人工Windows入口成功、重跑沿用，不能宣稱統計漂移驗證或自然觸發。正式MySQL唯讀1／29表、主要archive／registry SHA不變。雙Python 1058 passed, 52 skipped, 10 warnings in 177.43s／1058 passed, 52 skipped, 10 warnings in 181.76s；相關26 passed。完整紀錄 V3_FEATURE_INPUT_MONITOR_REPORT.md、work/v3-feature-distance-acceptance.json。Goal IN_PROGRESS；研究觀察室已解決、只2330、長期與自然成熟等資料限制保留。


## 2026-11-23 11:39 M1盤中3/5日獨立現金結算核心

新增research_intraday_labels／research_intraday_settlement／audit_intraday_cash_readiness，沿用費稅與shareholder_path，不改日線v2標籤／模型。明訂entry部分日算day1，訊號後首根分鐘開盤／exit13:30僅條件式情境，入場前低點不算後續風險；原始receipt／當日限制／action缺漏不造交易。實際11/23 10:30候選兩期限未成熟且缺輸入；3日11/25、5日11/27，M1已存標籤0／fit0，不假報ready。正式MySQL唯讀1／29表與主要archive SHA不變。8125四項HTTP200，Fugle真實報價2040.00／研究API仍null機率。相關63 passed，雙Python 1081 passed, 52 skipped, 10 warnings in 152.26s／1081 passed, 52 skipped, 10 warnings in 156.55s。詳見V3_INTRADAY_CASH_LABEL_ENGINE_REPORT.md及work/v3-intraday-label-acceptance.json。Goal IN_PROGRESS；僅2330，尚需M1標籤持久層／訓練與真實資料／成熟，原日線fit保留。


## 2026-11-23 20:37:33 台北｜PR#4 Windows真實資料驗收

main已含PR#3 merge 2816490；獨立分支不合併。修正第一方資產LF、合成時鐘／並發測試可攜性及只讀API／UI將手動事前紀錄錯稱自然的問題；金融演算法未改，原失敗日誌保留。
2330新逐筆A資格1148／1146、實際訓練695／693，驗證183／181、校準40／38，六段特徵與淨標籤逐筆語義SHA完全重現原模型；四C0/C1可載入。本輪真實fit0／新增模型0，不重評或擴增原2026測試集。
實際20:00之後由既有入口執行：新增1筆真實日線PIT快照、4筆C0/C1×3/5事前研究預測；模式=manual_existing_approved_job。來源截至2026-11-23T11:31:30.579740+00:00，快照建立2026-11-23T12:00:51.629208+00:00；四筆推論皆在真實20:00～20:05視窗。同參數重跑沿用原結果、快照及預測新增皆0；本輪fit仍0、模型新增0。原始SHA與model/target綁定已核對，metrics=null、成熟結果0。這是新前瞻觀測，與已曝光2026歷史評估分開；不是新盲測績效或正式買進建議。機器證據work/pr4-2000-acceptance.json。Windows自然任務仍因電池條件未獲驗證，不把手動執行稱自然觸發。
官方日線一次HTTP200，19:31:30台北真實取得11/23日K、2330收2030.00，既有普通股作業合法追加1087列；當前21官方日線21/21、衝突0。此為手動既有作業，非自然觸發，未提前保存20:00快照。
M1兩期限合格0、plan未凍結、來源權限未解除；長期v3特徵／成熟label／樣本0，TR及行動／PIT仍缺。電池放電與任務禁止電池啟動設定阻擋自然作業，未變更任務。
資料接線針對性56 passed；最終修正雙環境各32 passed／1 skipped；完整雙Python各1224/1224 passed、53 skipped、10 warnings；Django check皆0 issues，Node13+12套通過。53 skip為52 MySQL opt-in及1缺symlink權限，未當通過。正式MySQL read_only=1／29表不變、registry SHA不變、任務9定義不變；歸屬確認後唯讀重啟8125，Fugle真實收盤資料及4筆事前紀錄保留、錯誤自然標示已修。
詳見 docs/v3/V3_PR4_REAL_DATA_TRAINING_ACCEPTANCE_20261123.md；機器聚合 docs/v3/evidence/pr4-windows-real-data-20261123.json。research_only／servable=false，原Goal IN_PROGRESS。
