# 台股觀測室審查紀錄

## 2026-11-28｜2330 六個月研究樣本複驗

Python 3.10 和 3.12 分別用真實研究庫重跑稽核，50 筆結果一致，7 份研究檔案（含模型登錄）前後 SHA 相同。完整回歸兩版各 1,358 通過、53 跳過，Django check 零問題。原訓練入口預檢回 `blocked_data`，合格訓練、樣本外配對和 fit 皆為 0。兩份新增證交所休市文件已保存且驗證，台積電一份股利更正原文在本機回 HTTP 403。詳細來源、重跑與測試見 [複驗報告](docs/v3/V3_P5_2330_HISTORICAL_COHORT_AUDIT_20261128.md)。

## 2026-11-22 19:26 2330官方19筆股利整合

本輪只處理TWSE2330普通股TWD、除息日2022-01-01～2026-11-20。19筆對實際下載公司PER COMMON SHARE表五欄完全一致，排除ADR及2026/12/10、2027/03/11未來除息。匯入前CorporateAction0筆，另有1筆2025/03/18 FinMind候選；本輪新增19筆來源可追溯CorporateAction（18件以前未見、1件補齊候選精度），重跑新增0、archive SHA不變。FinMind4.50002保留，公司最終4.50002042另建官方事件，沒有重複入帳。

沿用既有研究SQLite／CorporateAction／lease／cursor／journal，季度、除息日、基準日、發放日分開；Decimal原始精度、URL／body SHA／真實取得時間／revision完整。未修改short-total-return-raw-cash-v2，不把發放日與除息權益加兩次，不用還原價再加現金。只認證現金股利表，通用ActionCoverage仍missing，未假定沒有其他公司行動。

原始董事會可讀頁取得9筆日期證據，另10筆日期待補；全部19筆首次公開精確時間／最終小數金額歷史PIT未認證，announced_at=null、available_at為今天真實入庫。兩頁403未繞過；MOPS舊歷史入口200但65-byte JS導頁；公告datePublished1970等錯誤metadata未採用。仍先補官方已找到原頁／MOPS現行查詢，尚未判定TEJ必要，沒有要求重下載9份TEJ。

完整雙Python各924 passed、52 skipped、10 warnings（132.74／135.45秒）；相關30 passed，含10新案。正式native readonly=1、29表前後筆數相同；TEJ9檔、FinMind原收據、模型registry SHA不變；無migration、訓練／發布或新排程。下一資料優先2330歷史可交易性與非股利行動完整coverage。報告docs/v3/TSMC_2330_DIVIDEND_INTEGRATION_REPORT.md；機器證據work/v3-tsmc-dividend-final-evidence-20261122.json。


## 2026-11-22 18:00 TWSE2021暖機驗收，正式訓練保持關閉

已按本次新範圍只驗TWSE。CSV276,705筆／244日與封存payload逐欄對回，年度市場缺日0、重複0、有值OHLCV異常0。歷史TSE上市／下市／轉市場與證券編碼重建後，獨立研究庫新增231,168筆／963檔（2021-01-04～12-30），保留25檔後來下市股票；568筆普通股缺價不補造。非普通股排除44,969筆。原CSV及TEJ9檔雜湊不變，HTTP新增0。

續傳先943筆／1日，再230,225筆／243日，重跑新增0、archive SHA不變。既有ResearchPriceStore／lease／cursor／batch重用。數學暖機MA200／RSI14／MACD各941／960／957檔；再檢查2022/01/03身分、末日與無未解釋缺日，嚴格為834／849／846。113檔缺日待停牌／零成交證據核對。2330對既有Fugle244日OHLC與量差異0，來源未混合。

這是C類事後重建，合格PIT特徵0，2022 as-of實際0筆。原觀測標籤archive缺失，首次精確現金樣本0；2022～2024、2025校準、2026 OOS行情及行動／限制／基準／成本／PIT缺口已逐項盤點。沒有正式訓練／校準／OOS，不用不完整資料宣稱勝率。舊registry15筆與負結果保留，新排程未註冊。此任務不是恢復TPEx／全市場抓取或P2訓練。

完整雙Python各914 passed、52 skipped、10 warnings（173.14／172.54秒）；CSV／指標新測試6 passed，Django check通過、migration無差異。正式native readonly=1、29表聚合筆數一致；52項MySQL opt-in未執行。完整報告 docs/v3/TWSE_2021_WARMUP_VALIDATION_REPORT.md、V3_TRAINING_READINESS_REPORT.md；機器證據 work/v3-warmup-final-evidence-20261122.json。上一暫停回合的TWSE2023日曆補證與239根提升已完成並納入本次回歸，但本次新庫僅TWSE2021。


## 2026-11-22 17:04 歷史日K真實小批回補與續傳驗收

本輪實際使用既有Fugle下載2330／6488的2021～2026年小批資料：14次HTTP200、原始回應2,854根。已通過完整窗口檢查的2021、2022、2024上半年、2025批次新增 **1,658根**（另重用同來源42根），研究庫 **9,946根／1,969檔／2021-01-04～2026-11-20**。2023、2024下半年、2026共1,154根仍保留原始收據，年曆缺日未核實前不提升，不補造行情。年曆兩市場四年度共8次HTTP200、8個append版本；非全市場臨時休市完整認證。2025新增444根，不沿用舊報告的新增0。

2021受控停止後續傳新增244根，再次執行新增0／HTTP0／archive SHA不變。共享限流確實阻擋一個2024H2批次於HTTP前，原冷卻後重試；沒有重設配額。新增離線收據驗證／提升與串流覆蓋命令，沿用原價格庫、batch、lease、cursor，未重建行情系統。逐股逐年來源明細在 work/v3-history-coverage-final-20261122.json；歷史普通股全集／下市與轉市場身分尚未認證，全市場覆蓋率=null，不能把今天的1,969檔當歷史全集。

桌面TEJ9份實際為CSV；原始SHA全數不變，只讀必要欄位／彙總，不匯出個資或原始資料。新增日K均為今天實際取得的C類事後研究資料，**合格PIT特徵0、首次精確現金樣本0**。3／5日各ready／pending／blocked已保存筆數0／0／0（archive未建立，並非沒有資料阻礙）；首次此契約訓練與獨立OOS未執行。仍需歷史PIT、完整公司行動、可交易性與漲跌停、成交成本及適用含息基準。保留舊負結果／registry、research_only／servable=false。

完整Python3.12／3.10分別 **899 passed、52 skipped、10 warnings（135.46／140.59秒）**；新增收據／覆蓋／年曆／provider相關33 passed。52項MySQL opt-in未執行，公開網路guard marker0。初輪pytest暫存目錄權限錯誤保留，改用work獨立basetemp；不是修改測試答案。正式native readonly=1、29表筆數與本輪前一致，無migration；TEJ原檔、其他研究archive與舊結果不變。

8125最終十二項HTTP回歸全200／read-only-acceptance，查價仍FugleRestProvider，2330最後交易日11/20，實際取得11/22 16:59:24。首頁／搜尋／熱門股／雙股歷史／新聞／V3讀取可用；本輪未重做視覺驗收。首輪共享冷卻quote503保留，後續已正常，沒有Fixture備援。原本背景程序消失後，僅使用既有啟動腳本恢復原MySQL33308與8125，沒有初始化或替換庫。

此前未交付的明確Fugle來源接線也已包含本輪完整QA：20:00模型無關觀測可明確指定來源／單股範圍，官方預設與舊job key不變；research/backfill可使用已留存年曆與readonly control。ops腳本新增兩市場Fugle增量與獨立觀測profile，**4個新Windows任務尚未註冊**，不可宣稱自然排程端到端通過；原9個任務保留。當前優先歷史缺口，不以增加排程數取代回補。

狀態維持 **IN_PROGRESS**。下一步先核對既有收據缺日的獨立官方證據與歷史普通股生命週期／來源配額，通過後再擴大批次；不再盲目找其他平台，不大量請求授權未明的官方歷史頁。詳細規則、年度表、檔案、限制與操作見 docs/v3/V3_HISTORICAL_OHLCV_BACKFILL_REPORT.md；機器驗收 work/v3-history-final-evidence-20261122.json。不得將這次兩股工程驗收當作全市場、模型或P6全部完成。


本輪修改：market/providers/historical.py（可選turnover）、trading_calendar.py（v4句子範圍解析）、market/services/research_history_receipts.py、research_history_coverage.py、新promote_research_history_receipts／audit_research_history命令及對應測試。延續尚未交付的research_sources／research_daily_prediction、sync_research_incremental／backfill_research_data／run_daily_research_prediction、ops/v3-research.ps1／v3-daily-prediction.ps1接線與測試。來源與模型契約未降級，無Django模型／migration變更。

未驗證項目明確保留：全市場及歷史下市完整性、臨時休市全證據、來源總額度、全庫跨來源衝突、突然斷電續傳、PIT重建、精確現金訓練、OOS、四個新增排程真實觸發。來源HTTP／本機API／隔離測試分開，不用通過數冒稱資料完整。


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


## V3 2026-11-22 每週監控證據與隔離測試修復

新增唯讀 weekly evidence 流程；真正計時工作於 08:40 自動啟動，對上原生 LastRunTime、實際完整報告 SHA 與 journal。正式 worker 隨後重跑仍為一份報告、一筆 journal、額外重算 0；來源 archive 未變。正常週日時程與休眠尚未驗收，Operational event log 停用未更改，不能假稱有 Event 107。新正式工作有登入／接電限制，前瞻績效與模型漂移仍未評估。

第一輪雙 QA 各 1 failed／847 passed／52 skipped。確認舊 `test_official_scheduler_executes_isolated_saved_feed_without_network` 固定 11/21 冷卻跨日失效，各子程序真的發出一次 TPEx 請求；這不符合原隔離宣稱。僅進臨時測試 SQLite，沒有合併正式或研究庫，也不列真實來源驗收。修復測試實際 lease／reserve 及子程序 transport guard，價格、PIT 日期、模型標籤／門檻不改；備份與失敗 log 保留。最終全套另加 QA-only 非 loopback socket／getaddrinfo 阻擋，對網站環境沒有安裝或設定變更。

最終 Python 3.12.14／3.10.11、Django 5.2.18 各 **849 passed、52 skipped、10 warnings**，587.59／608.92 秒；外網嘗試 marker 0，8 項相關測試通過。Node 13 suites、Django check 通過、migration 乾跑無變更。MySQL opt-in 本輪未執行；正式連線唯讀=1、29 表筆數相同、來源 SHA 未變，8125 五個 API 200／Fugle 真實來源。

真實首次精確樣本仍 0，3／5 日已保存 ready／pending／blocked 均 0／0／0，未進行首次訓練／獨立 OOS，registry 15 筆及負報酬研究保留。完整證據 `docs/v3/V3_WEEKLY_MONITOR_REPORT.md`；Goal 保持 IN_PROGRESS。

## V3 2026-11-22 03:42 本輪審查

新增 absolute label 契約與 retained adapter，原 short-total-return-raw-cash-v2 完整結果雜湊保持一致；新舊契約互斥、未知行動與成交限制仍阻擋。四個真實歷史窗口均 blocked，沒有假標籤。FinMind 兩次實際 200 只提供 1／0 列除息結果，精度待核實，未宣稱完整行動或歷史可得證據。

P6 新四工作由 Windows Task Scheduler 啟動，原始 worker log 與 journal 可對照：兩次 no_inputs、兩次 blocked_data、fit 0；不是只看 last result。原四工作保留，月觸發 XML 已核對 12 個月份／Day=1。自然時間觸發、休眠及新資料成熟仍未通過實證；來源／成本尚未配置，正式發布關閉。

測試：相關 122 passed；Python 3.12.14／3.10.11（Django 5.2.18）各 842 passed、52 skipped、10 warnings，597.34／618.30 秒。MySQL opt-in 52 項本輪未跑。保留缺模組 RED、錯誤測試路徑、預設 Temp 權限與格式斷言失敗紀錄，修正後採專用 basetemp／Decimal 精確斷言，未改實際成本或樣本門檻。

安全：native readonly=1、29 表筆數不變、registry 既有結果保留；8125 healthz、readyz、coverage、6488 總覽、2330 Fugle 行情均 HTTP 200。無 migration、付費、公開上傳、403 繞過或 Fixture 切換。完整狀態見 `docs/v3/V3_MINIMAL_UNLOCK_STATUS.md`，仍 IN_PROGRESS／RESEARCH_ONLY。

## V3：2026-11-22 最小來源與 P6 獨立工作

兩個官方停復牌 API 實際 200，但本批不涵蓋 2025；另查使用者歷史頁，不把此結果解釋成官方沒有歷史資料。TWSE 有早於 2025 起點的表單，browser 工具缺 runtime 未完成送出；TPEx web 工具 403，未繞過。既有 TPEx CSV 真實 next-session limits 保存 6488／11-23 一筆，獨立重解析相符，但 tradable=null／provisional，不套回 11-20。

FinMind 免費私有 DividendResult 兩次 HTTP/API 200，2330 回一列 03-18、6488 回零；沒有付費憑證或查受限 PriceLimit／Suspended。原始公告與 vendor 精度差異仍待核對，不自判錯誤或任意抹差異，未認證完整 action coverage。新日 K 0、PIT 特徵 0、3／5 日標籤與真實合格樣本仍 0，未訓練／獨立 OOS。未擴充無關平台。

P6 新獨立 evaluate／retrain 入口沿用現有核心，資料／程式指紋、lease／checkpoint、候選不可變版本、來源更新不提交舊產物，沒有 publish。Windows 命令真實驗證兩檢查點共四次 job 嘗試，evaluate=no_inputs、retrain=blocked_data、重跑 unchanged_inputs；真實 fit 0，只有研究 job 狀態寫入，**未註冊新 Windows 排程**。fixture 的 fit 僅為工程檢驗，不能當模型成功。

本輪相關 46／15 passed；雙 QA 最終各 824 passed、52 skipped、10 warnings（127.62／131.71 秒），未重跑 MySQL opt-in。錯誤測試檔名、錯誤 exchange 查詢及模組未建立的失敗紀錄保留，修正後重驗。正式 native readonly=1／29 表筆數相同、8125 Fugle 真實來源／時間不變；無新 migration／付費／正式寫入或發布。absolute 目標拆分已確認有必要獨立版本審查，本輪沒有偷偷改舊契約。詳見兩份最新報告。

## V3：2026-11-22 IR0001 真實來源與權限

Fugle 歷史 IR0001 分鐘來源實測 HTTP 200，2025-03-04 09:00～13:30 共 271 根、缺分鐘 0。原始回應 SHA 核對後真正入庫 1 日 total-return benchmark；available／first_seen 為 11/22 02:24:14，不改為歷史日期。固定來源白名單與 parser 拒絕錯市場、價格指數、近鄰端點、未收 K、重複及交易限制冒用，指數量不當股票股數。

股利實際 403、資本變動未呼叫，沿用共享冷卻到 03:24:16；私有 schema 已清理、服務已關閉，沒有清除前輪未到期 quota 或寫正式 DB。正式 readonly=1、29 表筆數相同；8125 真實 Fugle 休市快取不變，沒有本輪瀏覽器驗收。相關 32 passed、雙 QA 全量各 816 passed／52 skipped／10 warnings（104.49／107.29 秒），MySQL opt-in 本輪未重跑。無新 migration／依賴／模型發布。

3／5 日期末 benchmark、公司行動、交易限制及歷史特徵仍缺，ready labels／真實合格資料集樣本均 0；未進行首次精確現金目標訓練或獨立 OOS。此為新的真實資料證據，並非勝率驗證。詳見 docs/v3/V3_FUGLE_TOTAL_RETURN_EVIDENCE_REPORT.md。

## V3：2026-11-22 真實資料回補與阻塞重驗

已實際使用授權 Fugle 兩次 HTTP 200，2330／6488 各匯入 21 根 2025-03 日 K，總量 8,250、股票 1,969。來源、時間及 SHA 保留，PIT 原訊號有效數仍 0；未倒填。正式 ProviderControl 只經 native READ ONLY 複製，實際限流寫入私有新 schema；schema 清理後私有服務已關閉，不把隔離配額重設當長駐方案。

修正官方午夜日 K 的首日缺漏邊界；結算與 evaluate 明示接受單一 Fugle 原始來源，拒絕未知／錯市場／還原價並禁止混拼。兩檔 3／5 日四個真實窗口價格完整，但缺特徵、交易限制、完整公司行動與含息基準開盤；evaluate 仍 no_inputs、已保存 ready／pending／blocked 均 0，首次資料集樣本 0。沒有真實精確目標訓練或獨立 OOS，也沒有修改既有負績效。

QA Python 3.12.14／3.10.11、Django 5.2.18 完整各 809 passed、52 skipped、10 warnings（103.58／110.32 秒），相關 30 passed。誤用系統 Django 4.2.30 缺 whitenoise 的 39 failed 與最初 pytest 參數啟動失敗留存，不冒稱全部嘗試通過；未改全域依賴。正式 readonly=1、29 表筆數相同；8125 healthz、readyz、搜尋、歷史與 Fugle 報價均實際 200，本輪未做瀏覽器驗收。沒有新 migration／正式資料寫入／模型發布／新增排程。見 docs/v3/V3_REAL_DATA_CHAIN_UNBLOCK_REPORT.md。

## V3：2026-11-21 前瞻研究核心

新增M3獨立前瞻模型與資料時間契約、既有Logistic／Ridge時序fit、源證據重算及影子事前保存；保持舊fold日期、正式發布關閉與原前端。信號錯過不補寫、重試不重訓／不重算、停用阻止新紀錄。隔離全鏈與三命令驗收通過，雙Python553 passed／51 skipped／10 warnings。真實七檔ready0，沒有新前瞻模型／訓練／預測，價格日曆registry SHA不變；兩檔無研究日線，其他缺可得性完整視窗。8125不可連線，沒有本輪實站行情／瀏覽器通過。詳見 docs/v3/V3_PROSPECTIVE_SHADOW_CORE_REPORT.md；到期結算、來源成熟資料接合、M1、完整治理與四類作業待完成。

## V3：2026-11-21 候選控制紀錄與安全停用

新增獨立治理事件，保存原模型／manifest及政策hash，CAS與請求ID防覆寫；實際15產物30事件、重跑0、原registry不變，全15尚無發布資格。控制台帳與真正模型服務分開：shadow／publish拒絕，rollback只代表disabled，不是假稱恢復舊模型。API只讀as_of metadata；Windows乾跑／WhatIf與隔離寫入有測試。今日8125／MySQL未運行，未做實站HTTP／瀏覽器驗收，沒有自動重啟、正式DB寫入或假預測。詳細證據見 docs/v3/V3_CANDIDATE_REVIEW_LEDGER_REPORT.md；完整治理／前瞻／作業仍未完成。

## V3：2026-11-20 首頁與混合瀏覽器驗收

新增V3四區塊／獨立JS及overview聚合，舊app僅兩選股連接點；保留黑灰、無成本試算。60秒／30股快取，雙身份／代碼／請求版本／Abort與429護欄，標示狀態讀取非預測時間。3.12全479 passed／51 skipped／10 warnings（43.45秒），3.10同結果（55.29秒）；新Node9組、舊11組。

8125真實頁面與V3／只讀搜尋，舊v1刷新157次攔成QA_READ_ONLY，沒有對正式庫製造資料。七股0.58～0.73秒，十次連點額外V3查詢0，延後2603仍保持最後2881；三寬度0溢出、鍵盤及無JS通過、page error0，兩頁64秒自動讀取2次。首輪無JS文字選擇器失敗已獨立確認實際備援存在，改CSS定位完整重驗；沒有刪除要求。詳見 docs/v3/V3_STATUS_UI_ACCEPTANCE_REPORT.md及最終acceptance.json，沒有新事件或新模型，不假稱真實內容入庫觸發更新。

原新聞worker保留；只重載驗證歸屬的網站。發現既有Stop-OwnedService未歸屬分支仍停listener卻輸出未停，列為已確認待修，不能放行完整運維／回退關卡。下方歷史紀錄保留。

## V3：2026-11-20 獨立狀態API

新增research_release／v3_status／v3_views／v3_urls／audit_release_candidates及24案例，registry與replay歷史查詢加時點／大小防護，v3沿用原限流錯誤。實際15 artifact，發布0；所有V3概率／建議null。8125七股14狀態請求200，未來查詢400，首頁與原搜尋正常；HTTP中位52.41ms／最大81.59ms不冒充前端換股時間。

3.10及新建3.12.14隔離環境各476 passed、51 skipped、10 warnings；更正先前未找到3.12的盤點。程序CWD／建立時間／參數確認後重載：基礎interpreter缺dotenv與本機HTTPS重導兩次失敗均保留，已用通過測試的3.12環境及本機DEBUG模式恢復8125。未改.env、生產TLS或正式DB，原新聞worker保留；只更新本機程序狀態／編碼，備份保留。完整契約、實際命令與限制見 docs/v3/V3_STATUS_API_ACCEPTANCE_REPORT.md；新UI與發布治理尚未完成。

## V3：2026-11-20 官方來源研究接入

新增research_official provider、ResearchPublicFeedStore／sync及命令與14項測試；audit_long_horizon_data新增唯讀public feed診斷。四個特定政府開放資料源均200，共119觀測，重跑來源請求0；格式及錯誤保留舊版本，source state／資料／run原子提交，過期worker拒絕。實際6488未來預告6元明列scheduled，上市TR14筆只close、open=null，未造完整性證明或放行長期模型。TPEx TR用途未核實，未抓其資料。

最終452 passed、51 skipped、10 warnings（47.99秒），Django check及隔離migration檢查正常。正式MySQL無寫入、未註冊排程／部署8125，未假稱十二小時後無人同步已執行。詳細來源、時間／SHA、命令、失敗與限制見 docs/v3/V3_OFFICIAL_FEED_INTEGRATION_REPORT.md；下方歷史紀錄保留。

## V3：2026-11-20 時點特徵接合

已核對並新增research_companies／research_calendar／research_fundamental_features／research_long_features／research_long_samples及三個命令，財報查詢擴充多來源as-of，股數權益迴圈共用。另補局部完整性撤回的版本依據／時點與輸入SHA。13個新測試，全套438 passed、51 skipped、10 warnings（19.28秒）；Django check正常、隔離設定下migration檢查無變更。

MySQL只SELECT現有公司資料，獨立庫首次1,987／重跑0；兩市場2026日曆首次2／重跑0。七檔v2首次6+1、固定時間重跑各0；缺價格窗口與公司行為完整性，全數blocked_data、servable=false。既有月營收派生值不能當完整原申報鏈，新聞可採方向皆null；真實長標籤／長模型仍0。沒有正式資料庫遷移、8125部署或新增績效主張。七位ISO小數秒的首次失敗及v1試組裝保留，最終改六位時間並採v2診斷版本。完整檔名、公式、實測表與缺項見 docs/v3/V3_PIT_FEATURE_ASSEMBLY_REPORT.md；保留下方歷次紀錄。

## V3：2026-11-20 長期核心與資料稽核

新增research_corporate_actions／research_total_return／research_long_labels／research_long_horizon、價格快取journal與長期readiness命令及四份測試。全套425 passed、51 skipped、10 warnings（15.29秒）；獨立研究schema／日K保存，未寫MySQL或修改holdings與8125。

真實26股6,239日K新增後重跑0。126日名目完整路徑1,277但PIT0、時間窗口1；252日0。公司行動、完整證明、真實長標籤均0，實際模型0、回測null。Ridge僅以隔離合成資料測試，不能當歷史績效。PIT特徵組裝、資料適配、自動工作串接與發布仍待完成。詳細口徑及所有產物見 docs/v3/V3_LONG_RETURN_CORE_REPORT.md；原紀錄保留。

## V3：2026-11-20 多來源研究接線

新增research_news_links／research_news_import／archive_research_cached_news及三份測試，研究store新增原子身份寫入與時點解析，特徵升v3，舊快照保留。未知來源分析權限只讀metadata；沒有擴大Yahoo／BOJ／NVIDIA內容分析。真實七檔217最新觀測，上市重跑新增0；v3快照新增6+1、重跑0，分數皆null。真實關聯0，十稿合一與更正僅隔離資料驗證，不假稱實際發生。

全套396 passed、51 skipped、10 warnings，14.17秒；來源查核、原文及所有檔名見 docs/v3/V3_NEWS_CACHE_INTEGRATION_REPORT.md。只寫獨立研究SQLite，未寫MySQL／執行migration／部署8125。歷史消融、價量融合與來源完整性仍未完成；原紀錄如下保留。

## V3：2026-11-20 條件效用與模型登錄

新增 research_limit_selection、validate_limit_order_model、register_limit_selector 及測試；調整 comparison（訊號特徵／JSON文字金額）、backtest命令（獨立selection cutoff）與 registry（限價模型種類及horizon1）。已先固定協定，1,859列訓練及1,837列較晚驗證全部等待；沒有新增獲利主張。完整模型重訓／決策重播一致，獨立研究SQLite新增1、重跑0、25檔重載一致；未寫MySQL、未改8125功能或部署。

全套385 passed、51 skipped、10 warnings（13.07秒）；日誌與雜湊見 docs/v3/V3_LIMIT_SELECTION_REPORT.md。仍缺PIT、實際成交與封存holdout，候選選出分支僅以隔離fixtures驗證；不得把等待的0現金報酬說成已驗證策略收益。原紀錄保留如下。

## V3 新流程：2026-11-20 限價與成交假設

新增 research_limit_orders、research_limit_comparison、backtest_limit_order_model、兩份測試。更新 trading_costs 公開同一 ordinary_stock_tick 供新研究使用，原策略與既有 API 不變。全套 373 passed、51 skipped、10 warnings（12.64 秒）；51 項一次性 MySQL 整合測試未執行。新測試 27 項覆蓋時序、跨股、價位、成交假設、成本、共同樣本及未來資料。

唯讀 MySQL 回放原資料 25 檔、1,837 筆，原 ATR 1,427 次、新 ATR 排除 108 次僅觸價後為 1,319 次假設成交。固定折價與分位數比較亦完成，但全部平均淨報酬負；嚴格模式缺交易限制，不提供全期績效。未修改 DB schema、未部署 8125、未發布勝率。原 P0/P1 等舊流程紀錄以下保留。詳細檔名、命令、缺項見 docs/v3/V3_LIMIT_ORDER_COMPARISON_REPORT.md。

## 持有觀察、官方基本面與已保存分時圖（P8，2026-11-19 Asia/Taipei）

### 實作與資料界線

- 新增持有觀察服務、基本面批次同步及只讀分鐘序列 API；全部使用 Instrument 的市場＋代碼，不依照幾檔樣本寫死資料。`CompanyFundamentalSnapshot` 與 `MarketFundamentalSyncState` migration `0014` 已套用於 8125 MySQL 8.4.11。
- 每市場成功取回 TWSE 4,534 列、寫入／更新 1,088 檔；TPEx 2,695 列、寫入／更新 898 檔，總計 1,986 份普通股快照。TWSE 與 TPEx 官方批次同步均 `status=ok`、`source_status.errors={}`；最新取得 2026-11-19 17:44 台北時間。交易所資料日期分開保留：2330／6488 月營收 11510、財報申報期 115Q3、估值 2026-11-18；2882 目前沒有可解析的最新申報損益。
- 官方法報頁傳回 2330 115Q3 EPS 78.75、淨利 2,042,923,054 千元；這是年初至今累計值，不是獨立一季。修正 API 及 UI 的 `period_basis=year_to_date`／「年初至今累計」標示。TWSE 估值來源給每股股利 `7.00000137`，頁面按金額用途顯示 `7.00` 元；TPEx 6488 顯示 `7.70` 元。資料來源原文日期與批次取得時間分列。
- 短期 1–5 日摘要列五日收盤變化、20 日中位量比、新聞摘要及最近公布法人；固定風險條件只產生「風險升高／維持觀察／資料不足」，不把新聞或法人直接換算為推薦。跌深觀察用 60 根日線、10% 回檔門檻和最近 5 日止穩條件，與盤中建議分開。長期資料不足時不猜目標價／獲利趨勢。
- 分時 API 僅回保存的 `completed=true` MinuteCandle，同 Instrument 與同交易日；無分鐘列以 null gap rows 表示。分鐘量以張，日量以股；指數及法人另列來源日期。沒有可核實的產業指數時明確顯示未取得。

### 8125 實際檢查

| 股票 | API／畫面資料 | 實際結果與缺項 |
|---|---|---|
| 2330 台積電（TWSE） | holdings、分鐘 K、搜尋／報價／歷史日 K／新聞／排行 | holdings 與分鐘 API HTTP 200；短期「風險升高」、五日收盤 −10.26%、量比 1.38 倍；基本面畫面顯示 115Q3 年初至今累計、每股股利 7.00 元及 2026-11-18 估值；持有策略卡與 TWSE 原始來源連結已在瀏覽器實際讀取。分鐘 K 交易日 2026-11-19，保存行數由 API 實讀；收盤後狀態 `closed_session`，截至 13:31 台北時間。 |
| 6488 環球晶（TPEX） | holdings、分鐘 K、網站搜尋 | holdings 與分鐘 API HTTP 200；短期摘要依 6488 本身保存日 K，月營收／財報／估值日期與 2330 分開；股利顯示 7.70 元。分鐘 K 同為 2026-11-19 已保存列，含實際缺分鐘；不是插值資料。 |
| 2882 國泰金（TWSE） | holdings、分鐘 K、官方法人／資料快照 | holdings 與分鐘 API HTTP 200；基本面狀態「資料待補齊」，`missing` 明列最新申報損益，未以 0 補值；短期日線資料不足。分鐘 K 265 根、6 個實際分鐘空隙，API `status=closed_session`、資料截至 13:31；同步狀態 `partial`，錯誤碼 `PUBLIC_DISPLAY_NOT_AUTHORIZED`。 |

- 回歸 API 直接請求：`/healthz`、`/readyz`、搜尋 6488、2330 quote、2330 日線、2330 news、熱門排行均 HTTP 200。2330 歷史 API 回 60 筆、最新日期 2026-11-19，完整保存 241 筆；quote 取得 2,100.00 元、13:30 最後成交、來源 FugleRestProvider，當時 API 狀態 `ok/cached` 且市場 `closed`，不是盤中更新。
- 新 API 首次直接檢查曾回 404；原因是服務還跑舊 URL 設定。重啟網站及 worker 後兩條新 API 均回 200。直接在 IAB 開 `127.0.0.1` 曾遇到瀏覽器既有 HTTPS 轉址錯誤；同一 8125 以 `localhost` 可開，使用者 Edge 原有 `127.0.0.1:8125` 分頁亦實際顯示網站。
- 驗收期間的多次手動 API smoke 與頁面輪詢合計觸發每 IP 60 次／分鐘限流。瀏覽器因此短暫顯示 `RATE_LIMITED`，保留最近有效 2,100 元及時間；這不是 MySQL 故障或 Fugle 報價欄位為空。使用者原有 Edge 的其他分頁是大學／Gemini／Google One，僅一個既有股票網站分頁；本輪關閉了新增的 IAB 驗收頁，避免兩個股票頁面同時輪詢。後續重開驗證需在限流冷卻後，確認 UI 由 `Retry-After` 恢復。

### 自動與程式檢查

- 實際命令：`python manage.py sync_company_fundamentals --force` → TWSE 4,534 rows／1,088 instruments、TPEx 2,695 rows／898 instruments，兩者 `ok`。
- 完整 pytest：`python -m pytest -q -p no:cacheprovider --basetemp=..\pytest-holdings-final2-20261119 --tb=short` → **188 passed、51 skipped、10 warnings**。51 個 MySQL disposable-schema 測試因未設 `RUN_MYSQL_INTEGRATION=YES` 明確略過；10 warnings 是既有 Django 6 `CheckConstraint.check` 棄用提示。
- 前端：`node --check market/static/market/js/app.js` 與 `node --check tests/frontend_regressions.cjs` 成功；`node tests/frontend_regressions.cjs` → **11 suites passed**。
- `manage.py check --database default` → no issues；`manage.py makemigrations --check --dry-run` → `No changes detected`。P8 migration `0014` 已套用；本輪財報基準／畫面修正未再增加 migration。

### 限制、未驗證範圍與修改檔案

- 2330／6488／2882 保存分鐘 K 的來源同步皆可能受 `PUBLIC_DISPLAY_NOT_AUTHORIZED` 限制；本地既存列可供此本機網站讀取，但本驗收不構成公開展示或再散布授權，也不能稱為新鮮盤中行情。2882 股利／估值有資料，但尚缺損益；三檔沒有通用產業指數。長期模型、短期摘要與跌深規則仍非回測合格投資策略。
- 使用者可開啟網站：`http://127.0.0.1:8125/`。本次新增功能為局部通過；其他全市場資料完整性、公開授權及整體網站仍未驗證。
- 本批變更檔案：`market/models.py`、migration `0014_marketfundamentalsyncstate_and_more.py`、`market/services/company_fundamentals.py`、`market/services/holding_analysis.py`、`market/services/intraday_series.py`、`market/views.py`、`market/urls.py`、背景排程與 `sync_company_fundamentals` 管理命令、首頁 template／JS／CSS、`tests/test_holding_analysis.py`、`tests/test_api.py`、`tests/test_pages.py`、`tests/frontend_regressions.cjs`、`docs/holdings_and_intraday_rules.md`、`docs/api_contract.md`、`docs/architecture.md`、`docs/data_model.md`、`docs/acceptance_cases.md`、`docs/v1_1_scope_and_sources.md`、`TASKS.md`、`REVIEW.md`。

## 綜合進場分歧處理與 8125 直連修復（2026-11-19 Asia/Taipei）

### 修正內容

- 將綜合模型升至 `entry-composite-v3`，版本納入評估輸入指紋。可信的直接短期新聞多空並存只封鎖向上調級，不單獨把評級封頂普通；一般偏空共識仍可向下調級。沒有新聞單獨標為 `no_news`，不誤稱多空並存或中性。
- 具強／中證據、原文支持、直接指向本股的單篇混合事件可觸發新聞衝突，即使它沒有淨方向分數；傳聞、展望／長期計畫、間接產業新聞及全球背景不納入。跨因子衝突只在不同因子各有相反方向時套普通上限；續跌上限仍可降至不推薦。上限回傳實際是否改級及前後級別。
- 前端顯示起評級別、方向調整、各風險上限是否實際影響級別及最終級別。首頁 app.js URL 更新為 SHA 前綴 `9bec378e7bb8dc8b`。實際瀏覽器測試另發現舊 HTTP→HTTPS 301 逐 API 路徑被快取；根頁繞過後 API 仍升級成 HTTPS。現由 `fetchJson()` 對所有 API URL 加 `client_build=p6-httpfix-20261119-v1`，避開各路徑舊快取。
- 本機啟動器只對 loopback runserver process 設定 `DJANGO_DEBUG=1`，修復 `.env` 為 `DJANGO_DEBUG=0` 時的 HTTPS 強制轉址；沒有修改 production settings、安全設定或資料庫。

### 測試與 8125 實站結果

- 規則測試覆蓋：起評 4 級遇新聞多空並存不得升級；起評 1 級有跨因子衝突仍維持 1 級並回報普通上限未改級；新聞衝突與高續跌風險併存時上限 2 級；無新聞與可信混合單篇分別處理；新聞衝突時一致偏空仍可下調。Python 3.12.14 聚焦模型／保存評估測試 **16 passed、10 warnings**；加入頁面測試後合併為 **23 passed**（`DJANGO_DEBUG=1`）。
- UI 測試以起評 1 級案例檢查最終評級不會被上限提升，且理由會逐步顯示起評、跨因子說明、上限未改級與最終級別。前端回歸 **10 suites passed**；`node --check` app.js 與 regression 腳本均通過。
- `manage.py check --database default` 無問題；`manage.py makemigrations --check --dry-run` 顯示 `No changes detected`；本輪無 schema migration。
- 最後重啟服務狀態：`P6_LOCAL=ready PID=22564 PORT=8125 MODE=fugle`；`GLOBAL_NEWS_WORKER=running PID=9904`。直接 HTTP、沒有轉址標頭：首頁 200；首頁 app.js 靜態檔 200 且 SHA 與 HTML query 完全一致。
- 實際瀏覽器先重現 2330 首頁「目前無法取得報價」。HTTP 根頁及 app.js 都有 200，但伺服器記錄隨後的 API 請求被瀏覽器導向 HTTPS；因此根因是舊的 API 路徑 301 快取，不是 MySQL 或 quote API 本身。加入 `client_build` 後重新開頁，2330 卡片實際顯示 2,100 元、最後成交 2026-11-19 13:30、已收盤且保留最後有效報價；同頁歷史日 K、摘要、新聞摘要及 v3 盤後參考均載入。這是瀏覽器畫面驗收，報價是保存的收盤資料。
- 2330（TWSE）進場 API 200、評估 ready v160、composite v3、收盤後參考「不推薦」；新聞 API 200、新聞評估 ready v12。6488（TPEX）進場 API 200、評估 ready v19、composite v3、收盤後參考「不推薦」；新聞 API 200、新聞評估 ready v2。兩檔代號／市場均吻合。前端使用的兩檔盤中報價 API 均 200；2330 搜尋及 2330／6488 歷史 K API 均 200。
- 服務驗收時 2330 新聞情緒為「偏多」、收錄 40 件近窗事件；6488 為「待確認」、22 件。新聞事件數不代表均為方向評級事件，不能推論全部都納入分數。

### 限制

- 兩檔最新進場資料的狀態是「盤後參考」，分鐘 K 截至 2026-11-19 13:31 台北時間。Fugle 新分鐘與指數同步回報 `PUBLIC_DISPLAY_NOT_AUTHORIZED`、`sync=partial`；這次證明網站和保存資料 API 可用，不證明新盤中資料可持續抓取。
- 舊版 `/api/v1/quotes/6488/` 回 503 `QUOTE_UNAVAILABLE`；首頁採用的 `/api/v1/intraday/quotes/6488/` 回 200 並提供已保存報價。模型共同因子樣本外數仍為 0，進場信心維持待驗證。
- `entry-composite-v2` 過往測試與實測段落保留為歷史紀錄；目前版本以 v3 規則、輸入指紋與實站結果為準。此為本機 8125 局部驗收，不等於整體產品或投資效能已驗證。

## 下一交易日買入區間與日線回測（2026-11-19 Asia/Taipei）

### 實作

- 新增純規則模型 `next-session-zone-v1`：用同一個已保存日線來源的 15 根完整連續 OHLC，計算 14 根 True Range 的 ATR(14)；前一交易日收盤為區間上緣，下緣為收盤減半 ATR，向下對齊台股普通股價格級距。有效日按台北時間和官方休市表推算，必須用該有效日前一官方交易日日 K；若日線落後或 OHLC 缺根，明確不提供區間。
- 新增上市／上櫃官方年度交易日解析：[證交所年度開休市資料](https://www.twse.com.tw/zh/trading/holiday.html)及[櫃買中心年度行事曆](https://www.tpex.org.tw/storage/zh-tw/web/bulletin/trading_date/trading_date_116.htm)，均免費匿名讀取；按市場與年度在程序內快取 24 小時。解析失敗不推測日期。非年度表內的臨時停市仍須交易所公告確認。
- 回測依官方交易日順序作固定 70/30 時序切分。分別統計日內區間觸及、保守合理成交、買賣手續費各 0.1425%／賣出證交稅 0.3% 後的收盤報酬、成交後平均／最差最大不利幅度與缺少的下一日 K。未計券商折扣、最低費、滑價、融資及零股。開盤跳空到區間下方時取消計畫；不因日 K 高低值猜測觸及順序。回測只標試用，不轉成勝率或投資信心。
- 新增 `GET /api/v1/intraday/next-range/{symbol}/?market=TWSE|TPEX`。只讀 MySQL 已保存日 K，不會觸發 Fugle quote/history 抓取。首頁顯示有效日、基準、來源與更新時間、區間、回測分期及失效條件；按台北日期動態分別標示「本日買入區間」與「下一交易日買入區間」。每 15 分鐘刷新，隱藏分頁暫停，快速換股有 request id／AbortController 保護。
- 修正回測快取隔離：快取 key 包含交易市場、股票代號、來源、最後日期、列數及完整日 OHLC SHA-256 指紋。2317/2330 同市場、同來源、同最後資料日也不會共用回測結果；已增加兩股票與 OHLC 修訂版本隔離測試。

### P6 MySQL 及 8125 實測

| 股票 | 日 K | 區間有效日／基準日 | 區間 | 樣本外回測 |
|---|---|---|---|---|
| 2330 台積電（TWSE） | FugleHistoricalProvider，240 根，最新 2026-11-18 | 2026-11-19／2026-11-18 | 2,125–2,175 元 | n=59；觸及 47（79.66%），合理成交 39（66.10%），成本後平均報酬 −0.56%，平均／最差最大不利幅度 −0.53%／−1.82%；缺少下一交易日日 K 2 根。 |
| 6488 環球晶（TPEX） | FugleHistoricalProvider，241 根，最新 2026-11-18 | 2026-11-19／2026-11-18 | 516–544 元 | n=50；觸及 41（82.00%），合理成交 38（76.00%），成本後平均報酬 −0.44%，平均／最差最大不利幅度 −2.67%／−7.99%；缺少下一交易日日 K 4 根。 |

- 8125 重啟：`P6_DB=ready VERSION=8.4.11 PORT=33308`、網站 PID 17440／8125 ready、新聞 worker PID 18264。以各一個實際 GET 驗收上市 2330、上櫃 6488，兩次皆 HTTP 200、`status=ready`，回傳市場／代號、有效日、基準日、來源、區間及不同樣本外數據。此為 P6 MySQL 快取與本機服務驗收，不是公開站上線。
- 同市場防串股核對：直接讀 P6 DB 的 2317（TWSE）時，其日 K 只到 2026-11-17，下一目標日為 11-19、前一官方交易日應為 11-18，故得到 `daily_history_lagging` 且 `range=null`，不錯用 2330 的區間。2330／2317 回測 key 股票代碼與 OHLC 指紋不同；回測結果亦分別為 −0.56% 與 −0.80% OOS 平均報酬。這項是同一程序內的真實資料服務測試；前端另以快速切換／延遲舊回應模擬測例確認不覆蓋新選股。
- UI 用自動化 DOM 測試檢查有效日期能切換「本日／下一交易日」標題、回測資料文字與跨股票覆寫防護；本批沒有另開瀏覽器截圖驗收。搜尋、報價與歷史圖的程式路徑未改；P7 已有各自回歸證據。

### 驗證命令與結果

- Python 3.12.14 全套：`..\p5-venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=work\pytest-next-range-final-20261119` → **177 passed、51 skipped、10 warnings in 8.17s**。51 個是需 `RUN_MYSQL_INTEGRATION=YES` 才會以 disposable schema 執行的整合案例；沒有用它操作網站的 P6 schema。10 warnings 均為既有 Django `CheckConstraint.check` 棄用提示。
- 聚焦規則／行事曆／頁面測試 → **15 passed**。`node --check` app.js 與前端回歸 → **10 suites passed**；含本日標籤、回測欄位及延遲舊回應不串股案例。
- `manage.py check --database default` → no issues；`manage.py makemigrations --check --dry-run` → `No changes detected`。本批沒有 model／schema migration。
- 最新前端 JS SHA-256 前綴 `67b8a5f74e227cde` 與首頁載入版本相符。

### 限制

- 兩檔 OOS 成本後平均報酬皆為負；區間沒有證明正向優勢，仍是小樣本試用，不能稱「可驗證投資策略」。缺下一日 K 數字會在統計中排除並回報；個股停牌、無成交與未保存日線可能造成樣本選擇偏差。
- 日 K 無法驗證逐筆路徑、限價委託簿排隊或實際成交。成本採標準費率假設，不含使用者券商折扣及最低費。只測 2330、6488 可用區間及 2317 落後分支；沒有全市場完整驗收。Fugle 日線仍受本機個人帳號權限與快取期間限制，沒有授權公開再散布。
- **此為 8125 局部功能驗證，不代表整體功能已驗證。** v2 綜合進場及下一交易日區間的信心均待驗證。

### 修改檔案

`market/providers/trading_calendar.py`、`market/services/next_day_range_model.py`、`market/services/next_day_range.py`、`market/views.py`、`market/urls.py`、`market/templates/market/home.html`、`market/static/market/js/app.js`、`tests/test_next_day_range_model.py`、`tests/test_trading_calendar.py`、`tests/test_pages.py`、`tests/frontend_regressions.cjs`、`docs/next_session_buy_range.md`、`docs/api_contract.md`、`docs/architecture.md`、`TASKS.md`、`REVIEW.md`。新增資料模型／migration：無。

## 綜合進場評級 v2／市場與法人資料（2026-11-19 Asia/Taipei）

### 實作內容

- 新增 `MarketIndexMinuteCandle` 與同步狀態、`InstitutionalFlowDaily` 與同步狀態；migration `0013_institutionalflowsyncstate_institutionalflowdaily_and_more` 已套用在 8125 使用的本機 MySQL 8.4.11。指數共用同步，映射 TWSE → `IX0001`、TPEx → `IX0043`。依 [Fugle Historical Candles 文件](https://developer.fugle.tw/docs/data/http-api/historical/candles/)：個股分鐘成交量是張、日 K 成交量是股、指數分鐘成交量是成交金額，且分鐘量與日量的涵蓋範圍不同。本實作不以分鐘 K 加總充當法人全日成交股數分母。
- 法人來源：TWSE T86 與 TPEx 官方每日法人明細（[TWSE T86](https://www.twse.com.tw/zh/trading/foreign/t86.html)、[TPEx 三大法人](https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge.php?l=zh-tw)）。解析外陸資（不含外資自營商）、投信、自營商自行＋避險三個互斥類別；排除官方彙總避免重複。僅當五日期間成交股數列全且來自同一來源時才計算五日淨額／成交量比；優先日成交主檔，否則採同一筆未還原 Fugle 日 K 快取。回傳來源及日期；缺一日便回 null，不把部分日分母拿來除完整法人淨額。
- 新增 `entry-composite-v2`：組合個股量價暫估、市場指數、法人及已保存的個股直接短期新聞。因子方向互相衝突時封頂普通；指數下跌至少 0.5% 且累計成交金額至少 1.5 倍時封頂普通；個股放量破近 20 根低點且連三根收低時封頂不推薦。個股相對指數改採共同的前收盤報酬基準，避免把個股開盤至今報酬和指數前收至今報酬直接相減。任何因子缺漏或過期，保留個股量價暫估但 `composite.rating=null` 並回缺項。信心與五級分開，保持待驗證。
- 新聞僅採入庫去重後、直接關聯、強／中證據、含原文支持且短期營運／風險事實；全球背景、未確認傳聞、否認／洽談／展望及規劃產能不加權。空的合格新聞因子會附明確理由，不解讀為已有中性新聞。
- 法人同步成功後依預期盤後發布時點安排重試；資料未更新時保留已保存列並顯示今日待公布／等待官方更新／非交易日狀態。資料服務啟動與背景排程均接入 index、法人同步。
- 前端分別呈現個股量價暫估、大盤因子、法人實績、新聞因素、綜合五級、缺項、續跌風險與模型驗證狀態。修復五級色階一律顯示「尚未評分」的問題，使目前級別有視覺與輔助科技標示。

### 8125 實站驗收（2026-11-19 約 10:18–10:20 台北）

| 股票 | 分 K／指數 | 官方法人（最新 2026-11-18） | 分母與綜合結果 |
|---|---|---|---|
| 2330 台積電（TWSE） | 個股已收完 K 至 10:17；`IX0001` 至 10:17；指數約 −2.83%，同時段成交金額為歷史中位數 1.06 倍，個股相對大盤 +1.45 個百分點。 | 外陸資 −15,452,905 股、投信 +3,383,133 股、自營商 +5,184,878 股。 | 使用完整 11/12、13、16、17、18 Fugle 日 K 股數；法人互斥淨額／成交量 −10.28%。個股量價暫估「普通」，市場／法人方向衝突封頂後綜合「普通」。新聞合格直接短期事件 0 件；理由明示無採用事件。v1 baseline 49 筆，樣本外 15；v2 樣本數 0。 |
| 6488 環球晶（TPEx） | 個股已收完 K 至 10:18；`IX0043` 至 10:18。 | 外陸資 −434,263 股、投信 −560,338 股、自營商 +279,159 股。 | 使用完整 11/12、13、16、17、18 Fugle 日 K 股數；法人互斥淨額／成交量 +1.59%。當次個股量價與綜合暫估均為「極度不推薦」；信心仍待驗證。 |

- 兩檔 API 均回 `ready`，minute/index/official flow 均有當日或最近已公布日期、資料截至時間、來源欄位；當時 official flow 註記 11/19 日法人待盤後發布。`/healthz`=`ok`、`/readyz`=`ready`。全程無 API key 洩漏。
- 背景分鐘更新後續保存到 10:27：2330 與 6488 的最新個股 K 均為 10:27，IX0001 指數 K 10:27、IX0043 10:26，狀態均 `ok`；兩檔最新綜合結果均已更新為「不推薦」，各自版本 34／14、計算次數 34／14。2330 v2 仍顯示與市場相對強、但法人偏空方向衝突而封頂；6488 個股量價與大盤方向偏空。兩者 v2 樣本仍為 0、信心仍待驗證。資料仍在 5 分鐘有效窗內，沒有沿用 10:19 舊結果。
- 本輪高頻驗收期間，API 的 per-IP 節流一度回 `429 RATE_LIMITED`，而前端原先把任何評估／新聞失敗都說成資料庫讀取失敗。已修成獨立節流訊息與依 `Retry-After` 延遲重試，資料庫停用時才說資料庫故障。`/readyz` 在節流期間仍為 `ready`；這是測試流量造成的 429，不是 MySQL 故障。此回歸由新增的前端測例固定。
- P7 最後一次瀏覽器刷新約 10:32 顯示 2330「不推薦」、評估版本 39／計算 39 次、評估時間 10:32:27、個股與市場分鐘資料截至 10:32。大盤因子為 −3.30%，同時段成交金額比 1.03，個股相對 +1.23 個百分點；法人五日比率 −10.28%，沒有合格短期直接新聞。報價最後成交 2,130 元、10:32:51；其後來源受限時仍保留最近有效報價並明示 rate limit。這是 P7 時間快照；不能套用到其後行情。
- 2330 分鐘資料剛啟動時一度停在 09:39，系統因已超過五分鐘自動撤下盤中評級並明列缺項；背景同步追上 10:17 後才重新產生結果。這驗證了過期保護與恢復路徑；不隱藏初始延遲。

### 命令與結果

- Python 3.12.14 聚焦測試：`pytest -q -p no:cacheprovider tests/test_entry_composite_model.py tests/test_entry_market_providers.py tests/test_intraday_entry_model.py tests/test_stock_evaluations.py tests/test_news_evidence_indicators.py` → **24 passed, 10 warnings**；警告都是既有 Django `CheckConstraint.check` 棄用提醒。
- 前端：`node --check market/static/market/js/app.js`、`node --check tests/frontend_regressions.cjs` 通過；`node tests/frontend_regressions.cjs` → **8 suites passed**，含 `RATE_LIMITED` UI 不誤標資料庫故障的檢查。
- `manage.py check --database default` → no issues；`manage.py makemigrations --check --dry-run` → `No changes detected`。
- 完整 pytest `pytest -q -p no:cacheprovider --basetemp=work\pytest-entry-all-final-20261119` → **168 passed、51 skipped、10 warnings**。51 個是需 `RUN_MYSQL_INTEGRATION=YES` 才會建立 disposable test schema 的 opt-in 測試；沒有對網站正式 P6 schema 執行 destructive 測試。
- P6 網站啟動腳本重啟後 `P6_DB=ready VERSION=8.4.11 PORT=33308`、`P6_LOCAL=ready PORT=8125 MODE=fugle`、`GLOBAL_NEWS_WORKER=running`。

### 回測範圍與限制

- 個股 `minute-entry-v1` 舊規則回測仍為獨立 baseline。2330 共 49 筆 10:30 盤中訊號、34 筆訓練、15 筆樣本外，樣本外期間 2026-10-29 至 2026-11-18；各級樣本不足時仍待驗證。這些是分鐘 K 的 30 根持有期結果，不是 v2 效能。
- `entry-composite-v2` 的共同因子／point-in-time 新聞歷史樣本數 0，不能比較「量價」與「量價＋新聞」增益，也沒有驗證五級分數的報酬表現。沒有將目前新聞回填至較早交易日，沒有宣稱上漲機率或勝率已過門檻。新聞及模型仍是本機規則暫估。
- Fugle 官方文件指出全日日 K 成交量含整股、盤中零股、盤後定價、盤後零股及鉅額成交，而分 K 只計盤中整股；兩者不可直接相加比對。法人分母因此只使用同日期完整來源日 K，不使用分鐘張數。交易所報表發布時間可能不同，18:15 只是服務重試時間；週末及交易假日的交易日判定目前以已保存來源日期／工作日狀態保護，沒有獨立官方交易日曆快取。
- 網站於本機 `8125` 部分實測通過；未完成網站所有支援股票的 API／UI 逐檔驗收，也未完成公開部署或授權驗收。**整體產品與 entry-composite-v2 效能尚未驗證。**

### 修改檔案

本輪涉及 `market/models.py`、已套用 migration `0013_institutionalflowsyncstate_institutionalflowdaily_and_more.py`、`market/providers/market_index.py`、`market/providers/institutional_flows.py`、`market/services/entry_market_data.py`、`market/services/composite_entry_model.py`、`market/services/minute_candles.py`、`market/services/stock_evaluations.py`、scheduler、前端 JS/CSS/template、`tests/test_entry_composite_model.py`、`tests/test_entry_market_providers.py`、`tests/frontend_regressions.cjs`、`docs/intraday_entry_rules.md`、`docs/api_contract.md`、`TASKS.md` 及 `REVIEW.md`。本輪沒有新增 schema migration。

## 南亞擴產事件辨識與同案去重（2026-11-19 Asia/Taipei）

### 結論

本輪只驗收已入庫的南亞玻纖布五廠新聞：兩篇不同標題的 Yahoo 稿件被辨識為同一項擴產事件，事件數不再重複計算，兩個原文連結仍可分別開啟。證據標為「中」，因可追溯的中央社具名報導有具體公司、董事會與廠區內容，但尚未查到同一董事會原始公告。畫面將「報導稱董事會通過」和「產能仍是規劃」分開顯示，不推定已投產、已有訂單或已實現收入。這是南亞單一事件的局部驗收，**不是全市場新聞判讀或整體功能已驗證**。

### 實作與實站結果

- `capacity_project_signature()` 以股票代碼、廠區、產品／廠別和專案階段建立事件識別；金額及標題文字不參與識別。輸入快照也使用此公司事件 key，確保新聞卡與已保存評估採同一事件邊界。
- `capacity_project_details()` 把董事會決議報導來源與工程／產能階段拆開；中長期影響描述為條件式，不把擴產直接轉成短線多方方向分數。
- MySQL 原始文章 ID 68「南亞受惠投信連14買站上300元 擬斥資115億元建廠支應玻纖布強勁需求」與 ID 71「南亞投資115億元興建玻纖布5廠 擴大電子材料布局」均有彰化彰濱廠區、玻纖布五廠及董事會投資決議，合併為一張卡並保留兩條 Yahoo 原文。第二篇供稿為中央社。實站事件數由 29 降為 28，直接事件由 4 降為 3。
- 8125 API 實際回傳：整體情緒「待確認」；專案卡證據「中」，提供中央社正文支持句、兩個原文連結、發布與首次取得時間、決議核實限制、產能規劃狀態及條件式長期影響。前端 `/#news` 以 1303 南亞顯示同一張卡；「新聞證據」與「短線進場信心」可分開展開，進場信心為「待驗證」。頁面亦觀察到 Fugle 報價更新，沒有改動行情路徑。
- 網站由 `ops/p6.ps1 restart` 重啟後 `/healthz=ok`、`/readyz=ready`；MySQL 8.4.11 可用，沒有新增 schema 或 migration。

### 驗證

- `pytest -q -p no:cacheprovider tests/test_news_evidence_indicators.py tests/test_stock_evaluations.py tests/test_yahoo_stock_news.py tests/test_global_news.py tests/test_pages.py`：**42 passed、9 warnings**。新增測例以兩篇實際南亞文章文字獨立驗證同案分組、證據中、董事會報導與規劃產能區分；另回歸評估快取、Yahoo 新聞與頁面 API。
- `node --check market/static/market/js/app.js`：通過；`node tests/frontend_regressions.cjs`：**7 suites passed**。
- `manage.py check --database default`：無問題；`makemigrations --check --dry-run`：`No changes detected`。
- Python 測試警告為既有 Django `CheckConstraint.check` 棄用提示；本輪未新增 migration。

### 限制

- 目前對這項南亞計畫只保留具名媒體證據，沒有抓到公司原始公告，故不能標為強證據或官方核實。兩篇新聞寫法不同但共享具體工廠識別條件；未測試所有語意近似改寫，也不宣稱通用語意去重已完成。
- 這次聚焦事件識別與前端顯示，沒有完成指定多檔股票的逐檔驗收、分鐘行情與進場模型驗證。缺少分鐘 OHLCV、相近條件樣本外驗證與校準時，進場信心仍為「待驗證」，不得解讀成中性或投資建議。

## 每股評估快取、標題去重與更正留痕（2026-11-19 Asia/Taipei）

### 審查結論

`work/p6-integration` 首版評估更新機制已接入現行 Django／MySQL 8.4.11 與 `http://127.0.0.1:8125/`。選股先讀按市場＋代碼保存的新聞／進場結果；來源 fingerprint 不變時沿用原版，有新來源內容、更正、統計期間變動或規則版更新時才排共同背景工作。新聞評估結果留版本及變更原因；舊計算若輸入已變，不可覆蓋新版本。這代表「每股新聞評估的快取、佇列、證據修訂與選股 UI 局部驗收已完成」，**不代表整體網站或盤中評級已驗證**。

### 實作與資料結構

- migration `0010_globalnewsarticle_source_text_and_more.py` 及 `0011_stockevaluation_news_expires_at.py` 已套用至 8125 的隔離 MySQL 8.4.11。`StockEvaluation` 以 `Instrument` 外鍵唯一，因此由 exchange＋symbol 隔離；保存新聞／進場各自的狀態、輸入 hash／snapshot、結果、資料截至時間、評估時間、版本、實際計算次數、原因及新聞窗最早到期時間。`StockEvaluationRevision` 保存各類最近 50 個修訂。`GlobalNewsArticle.source_text` 保存可取得的來源正文證據；Yahoo 原文仍以固定 URL hash 更新單一文章列。
- `cached_evaluation_payload()` 先取保存結果、比較本機輸入 fingerprint，必要時同一股票排一次 queue；首次無結果回「待評估」。已有結果遇新工作仍顯示上一版並標 stale。全球事件新增／更正只排有關聯的已保存股票；個股 RSS、重大訊息及公司別名／產業資料變更會排入對應股票；worker 每輪檢查七日窗到期，只重彙總輸入真的變動者。評估前及寫回前比較來源指紋；更正期間輸入再次變化時不提交過期結果。報價 tick 不觸發新聞分析。
- `news-evidence-v3` 方向規則：標題用於辨識公司／事件；政策方向、Yahoo 情緒由原文／RSS 內文證據決定。只命中標題或摘要照抄標題標待確認並排除方向分數；正式展望保留預估期間且低信心；傳聞排除；公司否認會撤銷同一原文事件分數。足夠長的相同內文用 SHA-256 event identity 去重標題變體與逐字轉載。
- 前端新聞 API 帶上目前市場＋代碼，並以 request id、AbortController、股票和市場四重條件阻止舊 response 覆蓋目前選股。待處理工作短輪詢，完成後切換到保存版本；穩定頁面每 60 秒檢查新資料。入場版獨立呈現資料缺項，不從日線或逐筆價格產生假盤中評級。

### 8125 實站及 MySQL 驗收

| 檢查 | 實際結果 |
|---|---|
| 服務與 migration | `ops/p6.ps1 restart -Port 8125 -IntradayMode fugle -PythonPath ..\\p5-venv\\Scripts\\python.exe` → P6 MySQL 8.4.11 ready，網站 PID 18380、`GLOBAL_NEWS_WORKER` PID 19080。migration 0010、0011 均已套用，改後 models 無 migration drift。 |
| 同輸入及跨 client | 2881 富邦金，初次測量時背景來源同步使輸入改變，worker 將新聞版由 v1 更新至 v2，計算次數 1→2；等待完成後兩批各 10 次併發 API GET（兩個獨立 HTTP client）均回新聞 v2，MySQL 維持新聞 `ready v2 / calculation_count=2`、進場 `unavailable v1 / calculation_count=1`。穩定來源下重複 20 次沒有新增計算。這是兩個 client 的併發實測，**不是**兩個實際 browser tab。 |
| 首次排程併發 | 先前對 2330 無評估狀態以兩個 client 同送 10 次；回應均 queued，背景 worker 完成後新聞 v1／計算 1 次、進場 v1／計算 1 次；再請求 10 次版本及計算數穩定。依 `work/verify_stock_evaluation_live_20261119.py` 記錄。 |
| 快速換股實站 | 8125 UI 搜尋並選取 `2603 長榮 → 2618 長榮航 → 2881 富邦金`。每檔 title 及載入中的新聞摘要依序替換；最後在總覽與 `#news` 都看到 `2881 富邦金`、金融保險、新聞評估 v1／計算 1 次、進場暫不評級 v1／計算 1 次、近 7 日 39 件（直接 14、間接 0、沒有方向性證據）。畫面出現富邦金 Yahoo 原文與官方重大訊息；沒有留下舊長榮新聞。沒有記錄精確毫秒 paint 數字。 |
| 競態延遲 response | `node tests/frontend_regressions.cjs` 加入 2603 長榮新聞回應刻意暫停，先切 2618 後 2881，再釋放 2603；最後標題與評估仍屬 2881，通過。這是延遲 response 前端模擬，非外網 latency control。 |
| 標題農場／來源內文 | 單元測試將平實、聳動、問句 headline 配同一正式內文，方向、證據／信心與 event key 一致；標題只有「ECB cuts rates」時不產生利率方向事實，內文有正式升息決策句才辨識出 `policy_rate_hike`。臨時 fixture 未入正式 DB。 |
| 同 URL 更正撤回 | `work/verify_stock_evaluation_mysql_rollback.py` 在 8125 MySQL 的 outer transaction 中插入 9Z01 測試標的，所有 assert 完成後故意 rollback。更正前 v1=`偏多`, `score=1`, included；舊結果在新證據排隊時標 `stale=true`；更正後 v2=`denied／待確認`, `score=null`, excluded，原因 `evidence_correction`；revision `[1 first_evaluation, 2 evidence_correction]`，計算次數 2。transaction 已回滾，測試標的與文章未留下。 |
| 來源觸發與七日窗到期 | `work/verify_stock_evaluation_scheduling_rollback.py` 在隔離 MySQL outer transaction 中驗證新增 global event 只將關聯測試股票 9Z91 排入 queue，無關股票 9Z92 保持 ready；七日窗到期後建立新版本，原因 `statistics_window_expired`，計算次數增至 3，事件移出 snapshot。測試資料全部 rollback。 |
| 行情／搜尋／圖表／排行 | `work/verify_p6_live_routes.py`：health/readiness、2881 instruments search、Fugle `/intraday/quotes/2881/`、history、hot API 均 HTTP 200。quote 149.00，`FugleRestProvider`, `status=ok`, `refresh_status=cached`, 來源時間 `2026-11-18T05:30:00Z`；history 60 根至 2026-11-18；OpenDataProvider hot 5 檔、rank date 2026-11-18。可用的是保存行情，不宣稱當刻上游新鮮報價。 |
| 分鐘 K 的單次評估 | 未驗收／缺來源：沒有確認收完分鐘 OHLCV，也沒有已驗證的續跌降級模型；UI 明示缺分鐘 K、歷史同時段量能和已驗證模型，進場狀態為暫不評級。未製造 candle fixture 冒充實站行情。 |

### 命令與測試結果

使用 Python **3.12.14**（`..\\p5-venv\\Scripts\\python.exe`）：

```powershell
& ..\\p5-venv\\Scripts\\python.exe -m pytest -q -p no:cacheprovider --basetemp=work\\pytest-stock-eval-final2-20261119
node --check market\\static\\market\\js\\app.js
node --check tests\\frontend_regressions.cjs
node tests\\frontend_regressions.cjs
& ..\\p5-venv\\Scripts\\python.exe manage.py check --database default
& ..\\p5-venv\\Scripts\\python.exe manage.py makemigrations --check --dry-run
& ..\\p5-venv\\Scripts\\python.exe manage.py shell -c "exec(compile(open('work/verify_stock_evaluation_scheduling_rollback.py', encoding='utf-8').read(), 'work/verify_stock_evaluation_scheduling_rollback.py', 'exec'))"
```

- 最後完成的完整非-opt-in 套件：**147 passed, 50 skipped, 7 warnings**。50 項是 MySQL integration 模組在沒有 `RUN_MYSQL_INTEGRATION=YES` 時明確略過；7 項為既有 Django `CheckConstraint.check` deprecation warnings。
- 聚焦規則測試：`tests/test_yahoo_stock_news.py tests/test_stock_evaluations.py tests/test_global_news.py` → **30 passed, 7 warnings**。
- Node 前端語法檢查 exit 0，market regression suite **7 suites passed**；Django system check 無問題；migration drift 為 `No changes detected`。
- MySQL integration opt-in 案例因測試 fixture setup 受限：runner 嘗試建立獨立 `test_stock_p6_intraday` 時 MySQL 1044，`stock_p6_app` 沒有 CREATE DATABASE 權限。未授予新權限、未把 destructive pytest 指向正式 app schema；50 個該套件案例明確略過。本輪更正撤回、來源定向排隊與七日窗到期另以正式 MySQL outer transaction 驗證，所有測試資料均在 assert 後 rollback。

### 限制與未解決問題

- 每股計算快取與事件更正有 MySQL 實站驗證，但不表示每一來源／每一標的都達到全市場新聞覆蓋；規則不理解內文全文全部語義，間接產業關聯仍有限。
- 對同文標題農場有隔離單元案例；跨媒體「語意相近但措辭不同」的新聞仍可能重複或需人工查看。內文指紋只合併足夠長且正規化後相同的內容，沒有把模糊近似內容硬合併。
- 沒有分鐘 K、歷史同時段量能或驗證的入場風險模型；放量破低降級及同 candle 去重只能待行情源與規則完成後再驗。行情目前展示 Fugle cached 資料或其他保存日行情的情境須以實際 timestamp/refresh status 判斷。
- 兩個真實 browser tabs 的手動同時開啟未做；以兩個 HTTP client 和 MySQL coalescing 實測。切股操作次序已於 8125 手動 UI 實測，額外的延遲 response 由前端 mock 驗收。精確切股 paint latency 未埋點。
- 此次只完成本輪評估更新，不替代公司基本面研究、進場評級、回測校準、整體功能驗證、公開授權／部署或整體網站驗收。**整體功能尚未驗證**。

### 修改檔案

新增 `market/services/stock_evaluations.py`、`market/services/news_evidence.py`、migrations `0010`–`0011`、`tests/test_stock_evaluations.py`、`work/verify_stock_evaluation_mysql_rollback.py`、`work/verify_stock_evaluation_scheduling_rollback.py`、`work/verify_live_repeat_queries.py`、`work/verify_p6_live_routes.py`；修改公司主檔／重大訊息／Yahoo／全球新聞同步觸發、scheduler、API、前端、測試與相關 `docs/`、`TASKS.md`、`REVIEW.md`。

## Yahoo 個股新聞自動接入與信心判讀（2026-11-18 Asia/Taipei）

### 審查結論

Yahoo 奇摩股市個股 RSS 已接進既有 Django／MySQL 8125 網站。使用者搜尋並選股後，網站先讀 MySQL 索引；該股票首次查詢或 RSS 快取超過 15 分鐘時，API 將同步排入已運行的背景 worker。API 不會同步等待 Yahoo；worker 完成後，頁面對目前代號短輪詢並自動替換為新結果。實際瀏覽器已確認選股後自動入列、成功同步、原股新聞不串到新股，且上櫃普通股標示正確。

本次完成的是 Yahoo RSS 接入與有限規則式個股情緒／信心判定，**不是整體網站或交易決策功能已驗證**。情緒不代表未來報酬機率；HFT 即時性、盤中買賣訊號與回測仍未完成。

### 實作內容

- `market/migrations/0009_yahoo_stock_news.py` 及 model 新增每股票 Yahoo 同步狀態、文章快取、發布／首次取得／抓取時間、供稿媒體、原文連結、關聯級別、五級情緒、信心、證據詞與是否列入綜合判讀。
- `market/providers/yahoo_stock_news.py` 匿名 HTTPS GET 個股 RSS；驗證股票代碼及 Yahoo HTTPS 原文網址，限制回應大小與逾時，不抓取 Yahoo 文章全文，也不在前端直接連外抓取。
- `market/services/yahoo_stock_news.py` 對每檔股票限制 900 秒刷新間隔，全站最短間隔 5 秒；用既有背景排程，每輪最多處理一檔，失敗保留 last-good 並退避。RSS 標題、摘要及發布時間保存於 MySQL。
- 公司主檔以 2026-11-17 官方資料建立：TWSE 1,099 列、TPEX 898 列；網站 active 普通股 TWSE 1,089 檔、TPEX 898 檔。Yahoo 個股 feed 以代號請求；產業關聯使用交易所產業分類及關鍵字，長榮 2603 與長榮航 2618 作為不同股票處理。
- 分析是可追溯的本機規則：標題直接指名公司才列直接關聯；若只在 RSS 摘要提到公司則待確認；間接產業關聯需命中官方產業類別詞。方向性營運語句須在 RSS 摘要內有證據才可納入總體；沒有方向訊號、訊號相抵或證據不足時不納入。Yahoo RSS 只有摘要，因此信心最高限制為「中」；產業間接關聯標「低」並註明曝險未知。
- 供稿媒體從 RSS 摘要可辨識的開頭標記整理，例：MoneyDJ、中央社、非凡新聞、財訊快報；其餘顯示「Yahoo股市（供稿：未標示）」。56 筆既存 Yahoo 文章已依此規則回填：14 筆辨識為四種具名媒體，42 筆標為未標示。
- `market/services/global_news.py`、前端 `app.js` 與 API 契約讓總覽／新聞頁顯示 Yahoo 事件、信心、證據理由、新聞發布時間、首次取得時間、最近同步時間與原文連結。API 仍只讀 MySQL 並排隊，不把新聞上游延遲帶到報價查詢。
- 前端依所選 Instrument 的市場別顯示「上市普通股」或「上櫃普通股」，搜尋說明也涵蓋上市與上櫃。新增上櫃市場顯示回歸案例。

Yahoo 條款限定 RSS 個人私人非商業用途，要求保留「Yahoo股市」來源、供稿來源與未修改標題，連回 Yahoo 完整文章，且 RSS 顯示不得加入廣告；Yahoo 可撤回 feed 使用權。[Yahoo 股市 RSS 說明](https://tw.stock.yahoo.com/rss-help)、[Yahoo 服務條款 RSS 段落](https://legal.yahoo.com/tw/zh-hant/yahoo/terms/otos/index.html)。本機私人非商業接法依此保留標題／摘要、標示來源與供稿媒體、連結 Yahoo 原文。公開或商用部署前須另取得允許的使用權；不能把 RSS 公開展示視為已授權。

### 8125 實際驗收

| 檢查 | 實際結果 |
|---|---|
| 網站及服務 | 重啟後 `http://127.0.0.1:8125/` 為可用，`/healthz=ok`、`/readyz=ready`；MySQL 8.4.11 port 33308 ready；網站 PID 21484、`GLOBAL_NEWS_WORKER` PID 21332。現行服務連本機隔離 P6 MySQL，非 XAMPP MariaDB。 |
| Migration／主檔 | `showmigrations market` 顯示 0001–0009 全部 `[X]`；0009 Yahoo RSS 資料表已套用。公司主檔實際計數 TWSE 1,099、TPEX 898；可搜尋 active 普通股 TWSE 1,089、TPEX 898。 |
| Yahoo 個股同步 | 2026-11-18 +08:00：2330 首次 23:23:19，HTTP 200、抓 20、新增 6；2881 23:29:18 抓 20、新增 12；2603 23:29:23 抓 20、新增 9；2618 23:29:29 抓 20、新增 4；1216 23:29:35 抓 20、新增 12；1240 茂生農經（上櫃）23:29:40 抓 20、新增 0；6488 環球晶（上櫃）23:31:06 抓 20、新增 0。後續 2330 23:38:38 再取得 HTTP 200、20 筆、0 新增、9 重複。全部 stock feed HTTP 200、`success`。 |
| 瀏覽器觸發／自動顯示 | 在 `/#news` 搜尋並選 2618，頁面立刻以 `2618 長榮航` 替換原 `2330 台積電` 標題與新聞，總體顯示無足夠方向證據／證據不足。搜尋選 6488 後顯示 `6488 環球晶`、`上櫃普通股 · TWD`、`上櫃 · 半導體業`。使用者選股時頁面顯示 RSS 背景更新狀態；未手動重整即顯示最近成功同步時間 `2026-11-18 23:31:06`、新增 0、`無足夠資料｜證據不足`。 |
| 真實 Yahoo 個股新聞 | 2330 卡片顯示 Yahoo 實際 RSS 標題，例如「科林研發竹南中心動土 攜手台積電加速AI晶片製造」，發布時間 `2026-11-18 18:55:03`、首次取得 `23:23:19`、Yahoo 原文連結。直接提到公司但無方向性營運證據的事件呈現「待確認／信心低」且排除綜合判讀。標題「輝達擴大供鏈合作 點名台積電.鴻海等6台廠」也標待確認，因摘要的擴產敘述沒有符合目前方向詞規則；沒有虛構偏多判斷。另可顯示可辨識媒體，例如「非凡新聞」及「財訊快報」。 |
| 原有行情與日線 | API 搜尋 `1240` 正確回 TPEX「茂生農經」；2330 quote HTTP 200、日線 history HTTP 200、最近 3 筆為歷史可用資料。瀏覽器顯示 2330 最近有效價 2,175、FugleRestProvider，最後一次報價來源為 13:30 並標「使用已保存資料」；因此只驗到報價／搜尋／歷史回歸，不宣稱當刻行情上游成功或持續盤中更新。 |
| 更新後的檔案回歸 | Python 3.12 venv，`RUN_MYSQL_INTEGRATION=NO`：`& $python -m pytest -q -p no:cacheprovider --basetemp=work\pytest-p6-yahoo-final-2-20261118` → **140 passed、47 skipped、7 warnings**。47 項為 opt-in MySQL integration，未執行；7 項為 Django 6 `CheckConstraint.check` deprecation。`node --check market\static\market\js\app.js`、`node --check tests\frontend_regressions.cjs` exit 0；`node tests\frontend_regressions.cjs` → **6 suites passed**。`manage.py check --database default` 無問題；`manage.py makemigrations --check --dry-run` → `No changes detected`。 |

### 限制與未完成

- 15 分鐘是專案本機刷新節流，不是 Yahoo 保證的發稿延遲或每秒即時資料；使用者切股時，快取尚新會立即顯示已收錄內容，僅到期時發起外站更新。RSS 當下沒直接／間接命中時，顯示清楚的資料不足，例 6488 無 Yahoo 個股對照文章。Yahoo feed 可變更或被撤回。
- 判讀是保守、有限詞組的規則，不是模型信心校準、LLM 讀全文或投資建議。信心「低／中」是證據強弱標記，不等於價格上漲機率；Yahoo 原文頁才包含完整文章，app 只保存 RSS 摘要。
- 本輪未執行 47 個 MySQL disposable integration 測試；live 服務對主 MySQL 的 migration／API／Yahoo sync log 與存檔有實際檢查。未做 Yahoo timeout 的 live injection；保留 last-good／退避由既有單元案例覆蓋。worker 本輪有重啟及 ready 確認，未測 Windows 主機休眠／喚醒。
- 本次最小上櫃行情標籤修正不代表所有 TPEX 股票的報價 provider 覆蓋已驗證。全球新聞及重大訊息為其他來源索引；Yahoo 首批 feed 測到兩檔上櫃股票都有 HTTP 200，但 1240、6488 的 Yahoo RSS 沒命中可保存文章。
- 使用者先前較大工作要求中的盤中分鐘 K／量能、歷史同時段量比、法人資料、放量破低降級、五級進場規則與 walk-forward 回測比較尚未接入／完成。歷史 P1 計算核心已驗證；Yahoo 新聞與部分行情分別局部實機驗證；**整體功能未驗證**。不可用舊 P1 測試結果宣稱整站完成。

### 修改檔案

新增 `market/migrations/0009_yahoo_stock_news.py`、`market/providers/yahoo_stock_news.py`、`market/services/yahoo_stock_news.py`、`market/services/stock_industries.py`、`market/services/company_profiles.py`、`tests/test_yahoo_stock_news.py`。修改 `market/models.py`、`market/services/global_news.py`、`market/management/commands/sync_company_profiles.py`、`market/management/commands/run_global_news_scheduler.py`、`ops/p6-local.ps1`、`market/static/market/js/app.js`、`market/templates/market/home.html`、`tests/frontend_regressions.cjs`、`docs/api_contract.md`、`docs/architecture.md`、`docs/acceptance_cases.md`、`docs/global_news_sources_and_rules.md`、`TASKS.md`、`REVIEW.md`。

## 上市櫃重大訊息接入：局部驗證（2026-11-18）

新增 migration 0008 與官方每日 CSV 匯入，並接入既有新聞 worker。2026-11-18 台北時間 15:42:11 上市 HTTP 200 取得並新增 94 筆；15:42:15 上櫃 HTTP 200 取得並新增 62 筆。兩來源各有一筆首次成功 log，尚無第二次自然排程的驗收。失敗時保留資料與退避已實作，尚未做實際來源故障注入。每日檔按 24 小時同步；停機與休眠期間不會同步，恢復後 worker 再檢查到期時間。

8125 實機選擇 2881，看到 2026-11-17 16:29:35 的富邦金重大訊息，首次取得時間 2026-11-18 15:42:10，依公司代號配對且標「待確認」。其來源連結是每日彙總 CSV，非單篇永久連結，頁面已清楚標示；16:28:29 與 16:29:35 相同標題均被保存，未證明兩筆是不同獨立事件，亦未將它們計入情緒。上櫃 62 筆已入庫，但網站搜尋仍沒有上櫃普通股。新聞獨立事件統計尚未實作。

`RUN_MYSQL_INTEGRATION=NO ..\p5-venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=work\pytest-announce-20261118`：128 passed、47 skipped、7 warnings；47 個 MySQL 整合案例未執行。`node --check`、前端 regression 5 suites、Django `check --database default`、`makemigrations --check --dry-run` 均通過。8125 僅做富邦金公告局部實站確認；指定七檔、兩輪排程、快速連切、回測及盤中風險模型尚未完成。

## 全市場主檔擴充：未完成（2026-11-18）

本輪新增 `market_companyprofile` 與 0007 migration，並以 `manage.py sync_company_profiles` 匿名下載 MOPS 的 `t187ap03_L.csv`、`t187ap03_O.csv`。實際匯入上市 1099、上櫃 898 筆，官方資料日期 2026-11-17；網站現有 active 上市普通股 1089／1089 代碼對應，現有 active 上櫃普通股 0 檔。這是官方公司列數而不是普通股統計；沒有匯入或修改網站股票搜尋資料。主檔僅人工執行一次，尚無定期更新、產業代碼名稱解讀或停用公司處理。`2330`、`2603`、`2618`、`2881`、`1216` 主檔皆存在。

`manage.py check --database default` 通過、`makemigrations --check --dry-run` 無變動；`pytest tests/test_company_profiles.py` 得 2 passed、7 warnings。8125 health、ready 與既有新聞 worker 仍運作，但新主檔尚未接入 API 或畫面，不能視為新聞情緒功能驗收。台灣來源、個股／產業關聯、回測、實站七檔與續跌重播均未實作或驗證，第二階段不能宣稱完成。

## 台灣新聞擴充進行中（2026-11-18）

本機測得上市、上櫃重大訊息 CSV HTTP 200；Yahoo 個股 RSS 以 `s=2330`、`s=2618` 分別取得 20 筆且內容不同。未完成來源條款與供稿媒體可分析用途的逐項確認；未接入資料庫或排程，無七檔股票、兩輪背景同步或真實新稿自動顯示驗收紀錄。

前端修改 `market/static/market/js/app.js`：可見頁面每 60 秒靜默重讀目前選股新聞、頁面重新可見時重讀；沿用請求 ID、選股檢查及中止舊請求。更新模板 JS 資源版本。`node --check` 和 `node tests/frontend_regressions.cjs` 通過（5 suites）；`pytest tests/test_pages.py tests/test_global_news.py -q -p no:cacheprovider --basetemp=work/pytest-news-poll-20261118` → 17 passed、7 warnings。尚未實機驗證本輪新功能。

## 全球新聞接入與 8125 實機複審（2026-11-18 Asia/Taipei）

### 結論

已在既有 `http://127.0.0.1:8125/` 接入四個可匿名讀取的官方 RSS／Atom，將新聞及同步紀錄保存至目前本機 P6 MySQL 8.4.11，並以獨立背景程序每 15 分鐘檢查到期來源。完成 migration、四來源首次同步、瀏覽器關閉期間第二輪同步、重新開頁核對與行情 API 回歸。**新聞、選股判讀及指定行情路徑已在本機局部驗證；不是整體功能已驗證。**

新聞來源與使用條件已逐一核對：美國聯準會公開 feed 及其 disclaimer；ECB 官方 RSS 及網站 disclaimer；BOJ 官方 RSS 及 copyright 條款；NVIDIA Newsroom RSS 及 RSS 使用條款。四個 feed 初次匿名 GET 均為 HTTP 200，不需要 API key；原始發布連結限於來源官方 HTTPS 主機，NVIDIA 原文連結另在實際頁面開啟並核對標題／內文。這些來源條款不授予任意公開轉載權：NVIDIA RSS 為個人、非商業用途；BOJ 重製為非商業並須標示來源。現在的實測限本機個人使用，公開或商業用途須另取得權利。

### 實際執行與資料庫證據

| 項目 | 實際結果 |
|---|---|
| 執行版本 | Python 3.12.14、Django 5.2.18、pytest 9.1.1、mysqlclient 2.3.0、Node.js v24.15.0；網站使用本機隔離 MySQL 8.4.11（`127.0.0.1:33308`、`stock_p6_intraday`），不是 XAMPP MariaDB。 |
| migration | `manage.py showmigrations market` 顯示 0001–0006 均已套用；`0006_globalnewssyncstate_globalnewsevent_and_more` 建立新聞事件、原文文章、來源狀態與同步 log 四表。 |
| 首次網站啟動同步 | worker 14:48:31 開始。Fed 14:48:33 HTTP 200，15 fetched／15 inserted；ECB 14:48:38 HTTP 200，15／15；BOJ 14:48:43 HTTP 200，45／45；NVIDIA 14:48:46 HTTP 200，20／20。 |
| 關閉驗收瀏覽器期間排程 | 驗收用網站／原文 IAB 分頁已關閉，`cua.getState()` 顯示 IAB `tabs=[]`；15:04:03–15:04:06 worker 仍各自寫入第二輪 log。Fed HTTP 304，0 fetched／0 inserted；ECB HTTP 200，15 fetched／0 inserted／15 duplicate；BOJ HTTP 200，45／0／45；NVIDIA HTTP 200，20／0／20。四來源皆成功；無新增新聞，符合來源當時未發布新文章的實際狀態。 |
| MySQL 實際列數 | 直接由 Django ORM 查詢：`GlobalNewsArticle=95`、`GlobalNewsEvent=90`、`GlobalNewsSyncState=4`、`GlobalNewsSyncLog=8`。文章與事件數不同，證明重複事件合併；第二輪每來源 log 顯示新增 0／重複數，沒有生成展示用假新聞。 |
| 回開 8125 | 第二輪後重新開啟 `http://127.0.0.1:8125/#news`；首頁顯示 15:04:03–15:04:06 最近成功同步時間、四來源新增 0 與首則新聞。`/healthz=ok`、`/readyz=ready`，Django PID 17644、worker PID 22700 持續存活。 |

### 真實新聞及個股判讀

- 文章：[NVIDIA Newsroom 原文](https://nvidianews.nvidia.com/news/nvidia-expands-commitments-with-supply-chain-partners-to-support-ai-infrastructure-buildout)。網站標題 “NVIDIA Expands Commitments With Supply Chain Partners to Support AI Infrastructure Buildout” 與原文完全相符；原始發布日為 2026-11-17，頁面依台北時間顯示 `2026-11-18 06:18:00`。
- 原文證據：News Summary 明載 Vera Rubin NVL72／Vera CPU 已於第三季開始量產出貨，使用 TSMC 5nm、3nm 與 CoWoS；另載 Foxconn 加深次世代 GPU／網路平台合作，運用全球生產網絡支援 AI 基礎設施放量。
- `2330 台積電`：**偏多、信心中**。理由指出先進製程／CoWoS 需求延續，且明示原文沒有台積電個別訂單金額，不能推算其營收。
- `2317 鴻海`：**偏多、信心中**。理由指出 GPU／網路平台合作及 AI 基建放量可能增加系統組裝需求，且明示原文未公布鴻海訂單或營收金額。
- 切換股票時，`2317` 總覽顯示「偏多」；控制驗收切換至無足夠關聯新聞的 `2601`，總覽更新為「資料不足」。重新切回 `2317` 後，全球新聞頁顯示其鴻海專屬理由。API 比對另確認 2330／2317 各 1 筆納入評級，2603／2303 為 0 筆、資料不足。這驗證新聞情緒讀取的是所選 symbol，並未把海外新聞冒充外資實際買賣超。

### 行情回歸與自動化測試

| 檢查 | 實際結果 |
|---|---|
| 搜尋 | `/api/v1/instruments/?q=2330` 與 `?q=2317` 各回 1 筆，名稱分別為台積電與鴻海。 |
| 報價 | 兩檔 `/api/v1/intraday/quotes/{symbol}/` 均 HTTP 200、`status=ok`、`data_mode=realtime`、`source=FugleRestProvider`；2330 `2175.00`、2317 `221.00`。兩回應 `refresh_status=cached`，故僅驗證有效快取回應，未宣稱驗收當下新打 Fugle 成功。 |
| 歷史 | 兩檔 `/api/v1/history/{symbol}/?limit=60` 均 HTTP 200，回傳 60 筆、完整保存 240 筆，`FugleHistoricalProvider`；範圍 2026-08-19 至 2026-11-17。頁面實際渲染日線圖。 |
| Python | 設 `RUN_MYSQL_INTEGRATION=NO` 執行 `..\p5-venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=work\pytest-globalnews-20261118-a` → **124 passed、47 skipped、7 warnings in 4.43s**。47 個是 opt-in MySQL integration cases；未讓測試建立／刪除 schema。7 個警告均為既有 Django 6 `CheckConstraint.check` deprecation。 |
| Django | `manage.py check --database default` → `System check identified no issues (0 silenced).`；`manage.py makemigrations --check --dry-run` → `No changes detected.` |
| JavaScript／前端 | `node --check market\static\market\js\app.js`、`node --check tests\frontend_regressions.cjs` exit 0；`node tests\frontend_regressions.cjs` → `frontend market regression checks passed (5 suites)`，涵蓋搜尋、換股、quote/history、新聞情緒更新。 |

### 修復、限制與狀態邊界

- 第一次啟動 worker 時外層網站的 `INTRADAY_QUOTE_MODE=fugle` 未傳入獨立 worker，worker 曾因讀到空值而退出。已修改 `ops/p6-local.ps1`，新聞 worker 將自己的模式明確固定為 `disabled`；它只使用新聞 models，不呼叫行情來源。重新啟動後確認 PID 22700 常駐並完成 15:04 第二輪。`manage.py` 原有 `# 主程式` 標記保留。
- source timeout 的舊資料保留與 60／120／240／480／900 秒退避由 `tests/test_global_news.py` 的 mock timeout 案例驗證；本輪沒有對實際官方站點製造逾時。HTTP 失敗時服務會保留 last-good，但仍須觀察長期上游行為。
- 主機休眠後由持久化 due time 加最多 30 秒輪詢補抓，程式邏輯已實作；未為本輪強制 Windows 休眠／喚醒。worker 與 Django 是兩個本機程序，不需瀏覽器保持開啟；停止網站時腳本會停止所屬 worker。
- 分析規則只覆蓋 2330／2317／3189／3711 可辨識供應鏈線索；其他股票大多資料不足，不可視為全市場情緒模型。Fed／ECB／BOJ／NVIDIA 當下已證實匿名可讀，NVIDIA RSS 與 BOJ 權利條件仍限制本服務用途。
- **計算核心已驗證**僅指歷史 P1 計算項目；本輪已驗證全球新聞／指定行情路徑。網站其他功能、分鐘線、法人實際買賣超、基本面、交易策略、整體安全與雲端部署仍未完整驗證，不能改標為整體功能已驗證。

## v1.1 行情觀測室初次改版審查（2026-11-18 Asia/Taipei；新聞後續接入見上節）

### 審查結論

先核對 ZIP 僅含的 3 個原始項目並全部解壓／閱讀：製作指令 TXT、內嵌 CSS／JavaScript 的互動首頁 HTML、五頁製作計畫 PDF（逐頁檢視）。其餘頁面 PNG 及樣式／腳本摘出檔是檢閱輔助檔，非原 ZIP entry。依這些規格將現行專案調整為行情觀測室，沿用既有 Django、資料庫連線、provider 與 cache。實際確認本機 8125 網站可載入新頁面，且既有 Fugle 即時 API 與歷史日線 API 可回傳資料。**計算核心已驗證**是歷史 P1 結果；本輪沒有計算產品功能。**行情／前端局部已驗證**不等於**整體功能已驗證**。

### 實際檢查

| 檢查 | 結果 |
|---|---|
| 測試環境 | Python 3.12.14、Django 5.2.18、pytest 9.1.1、mysqlclient 2.3.0、Node.js v24.15.0。 |
| 非 MySQL 整合 pytest 全套；設 `RUN_MYSQL_INTEGRATION=NO` 並使用 `--basetemp=work\pytest-v11-final-20261118-a` | **113 passed、47 skipped、7 warnings in 4.18s**。Skipped 是 `tests/test_mysql_integration.py` 的 opt-in cases；本輪沒有建立／刪除 test schema。7 個 warnings 是既有 `CheckConstraint.check` Django 6 deprecation。 |
| `manage.py check` | exit 0；`System check identified no issues (0 silenced).` |
| `manage.py makemigrations --check --dry-run` | exit 0；`No changes detected`。沒有新增 migration。 |
| `node --check market\static\market\js\app.js`、`node --check tests\frontend_regressions.cjs`、`node tests\frontend_regressions.cjs` | 均 exit 0；`frontend market regression checks passed (4 suites)`，涵蓋換股、舊值保留／恢復、頁籤、分時缺資料、日線期間、hover、點選鎖定／解除與鍵盤控制。 |
| 既有網站重新載入 | `ops/p6-local.ps1 restart -Port 8125 -IntradayMode fugle -PythonPath ..\p5-venv\Scripts\python.exe` 回 `P6_LOCAL=ready`；Django PID 6920，`/readyz=ready`。只重啟網站程序，沒有重啟 DB 或套 migration。 |
| 首頁與搜尋／quote API | `/` HTTP 200、四分頁存在、計算器不再顯示；2330／2409 搜尋各 1 筆。direct smoke 的 quote 分別為 2175.00／27.40，來源 `FugleRestProvider`、`realtime`、交易日 2026-11-18、status `ok`；quote JSON 未含 `api_key` 欄位。 |
| History API | 2330 回 `FugleHistoricalProvider`、60 筆，範圍 2026-08-19 至 2026-11-17；OHLC 為兩位小數字串、`volume_shares` 為整數。 |
| 瀏覽器版面 | 390／768／1440 viewport 的 document 寬度為 375／753／1425，均無水平溢位。390／768 為單欄；1440 圖表約 956.7px、進場欄約 403.9px，符合桌面 70/30。四個頁籤可實際切換。 |
| 初次改版時資料不足狀態 | 當時新聞、持有分析與進場模型頁均顯示未接通／資料不足；新聞後續接入見上節。排行明示實際資料日 2026-10-15，沒有冒稱為盤中熱門。 |

### 限制與待解問題

- 直接 API smoke 時 2330／2409 quote 成功；之後瀏覽器輪詢可見間歇 provider 更新失敗並保留最近有效價、來源及時間。多檔 hot quote 也曾失敗。根因未確認，沒有固定更新頻率或連續可用承諾。
- MySQL 整合 47 案例因明確設定 `RUN_MYSQL_INTEGRATION=NO` 而 skip；本輪只用 ready check 和既有 GET API 確認連線及資料，沒有測新的資料庫併發或持久性。
- 分時分鐘資料、公開／商用新聞權利、法人／產業資料、基本面、評級、明日區間、walk-forward 回測與公開 Fugle 授權未接通／未驗證。四個官方新聞來源已在本輪本機驗收；規則覆蓋有限。雲端、Linux TLS 及部署亦不在本輪驗收。
- 第一次全測試使用使用者 Temp 路徑時因 WinError 5 有 8 個案例無法建立 tmp fixture；改在專案 `work/` 使用新的 `--basetemp` 後，最後整套非 MySQL 測試結果如上。初次頁面測試暴露測試前提與 WhiteNoise streaming response 不符；修正 assertion／讀檔方式及完整色碼後，14 個 API／頁面案例通過並納入 113 passed。

### 修改範圍

現行首頁／樣式／JS、行情 history JSON 欄位、舊計算 URL／頁面／module 移除、API／架構／範圍／驗收／主計畫文件、GitHub disposable MySQL workflow smoke、API／頁面／前端 regression tests、TASKS／REVIEW／README；新增 `docs/v1_1_scope_and_sources.md`。沒有新增資料表或 migration。`manage.py` 保留 `# 主程式`。完整清單見 `TASKS.md` 的 v1.1 修改檔案項。

## 歷史 P6 後端、REST 前端整合與獨立複驗追蹤

日期：2026-10-14（Asia/Taipei）；以下保留 2026-10-13 及前階段驗收紀錄。
最新來源版獨立全套回歸：**208 passed、11 warnings**；16 個後端專項、32 個獨立 JS 案例、4 個換股掛載案例通過。正式 app table 11/11 前後指紋相同，測試 schema／帳號已清除。另於 2026-10-14 09:07 起完成實際開盤 quote/history、OUI01 幾何與資源快取實機驗收；夜間觀察依使用者要求跳過、沒有記為通過。來源 ZIP／MANIFEST／checksums 已建立、獨立核對及複製至桌面日期資料夾，檢驗端最終核包待回覆；P5 雲端驗收仍待完成。
狀態：F01–F04 10/10、RUF 17/17、嚴格隔離 188+10、HUI01／QSW01、NCL01 及 OUI01 獨立複驗通過。固定 P6 MySQL 8.4.11 runtime、11 表完整排序內容備份／還原、DB restart 持續性與 8129 啟停已通過。開盤視窗觀察到即時變價、共享限流下的多檔更新、一次更新失敗後恢復及手動改價保留。P6 來源交付包已獲核准。現續作 P5 TLS identity preflight；整體網站的免費部署與公開服務仍未驗證。

## P5 production TLS hostname identity preflight（2026-10-14）

### 修改內容

- 新增 `config/database_tls.py` 集中建構嚴格的 MySQL TLS options；production 要求 CA 檔存在且可讀、`MYSQL_SSL_MODE=VERIFY_IDENTITY`，拒絕 `VERIFY_CA`、`REQUIRED`、`PREFERRED`、`DISABLED` 及未知模式。開發可無 TLS，或明確選 `VERIFY_CA`。`config/settings.py` 和 `.env.production.example` 已接用此規則。
- 新增 `tests/test_database_tls_settings.py`，驗證 dev/prod 模式、缺 CA／錯模式、環境範例的盤後行情與 Fugle public flags 狀態。
- 新增 disposable `compose.mysql-tls-test.yaml`、ephemeral certificate generator、`tests/mysql_tls_identity_probe.py`，擴充手動 `disposable-mysql84.yml`：以同一 app Dockerfile + MySQL 8.4.11 `require_secure_transport=ON` server，測正確 CA+hostname、wrong CA、same-IP wrong hostname、TLS disabled。探針列印實際 Python、mysqlclient、Connector/C、extension 路徑和 `ldd` 動態連結；要求 `libmariadb.so.3`，並從 encrypted session 讀取 `Ssl_cipher`、確認 MySQL server `require_secure_transport=ON`。探針只載入 Django settings/資料庫，不呼叫 provider；production 盤後 `MARKET_DATA_AUTO_REFRESH=1` 保留，Fugle/public flags disabled。Compose 使用 `--env-file /dev/null`，Django 使用 `PYTHON_DOTENV_DISABLED=1`。
- 根據 reviewer 提醒修正負向測試的假陽性：wrong CA／hostname 僅接受 MySQL client error 2026；TLS disabled 僅接受 server error 3159；一般連線、DNS、認證或 DB 錯誤會 fail。每個 negative 前後都重建正確 TLS session。測試只印錯誤碼和分類、不印 driver raw message 或 connection kwargs。
- 更新 `.env.production.example`、`docs/deployment.md`、`docs/p5_acceptance_cases.md`、`docs/p5_external_preflight_2026-10-12.md`、`README.md`、`TASKS.md`。migration、API schema、P1 calculator、XAMPP database/data、Fugle local env/mode 未改。

### 實際檢查

| 命令／檢查 | 結果 |
|---|---|
| Windows local venv：Python 3.12.14、Django 5.2.18、mysqlclient 2.3.0、pytest 9.1.1 | 依賴版本已由實際 runtime 查得；`MySQLdb.get_client_info()` 為 3.4.9、extension 是 Windows `.pyd`，**不代表 Docker Linux runtime**。 |
| `PYTHON_DOTENV_DISABLED=1 ..\p5-venv\Scripts\python.exe -m py_compile config\database_tls.py tests\test_database_tls_settings.py tests\mysql_tls_identity_probe.py` | 通過，三個 Python 檔案可編譯。 |
| 同一 Python 環境：`-m pytest -q -p no:cacheprovider tests\test_database_tls_settings.py tests\test_calculator.py` | **69 passed, 7 warnings in 0.21s**；警告為既有 Django 6 `CheckConstraint.check` deprecation。 |
| production dummy env 匯入 `config.settings`、`django.setup()` 並檢查 `DATABASES.default.OPTIONS.ssl_mode` | 輸出 `production_ssl_mode=VERIFY_IDENTITY`；使用暫存佔位 CA，沒有連線資料庫。 |
| 單獨 `tests\test_database_tls_settings.py` | **13 passed, 7 warnings in 0.12s**。 |
| Linux Docker TLS positive/negative probe／Compose schema／GitHub Actions workflow | **未執行／未解析**。本機無 Docker／Compose、GitHub CLI 和 YAML parser；沒有專案 repository runner。沒有 Linux `ldd`、TLS handshake 或 MySQL runtime error code 的實際證據。 |
| Aiven／Render | 未設定 endpoint、CA、帳號或雲端服務；無登入、建資源、傳送憑證或付費操作。 |

### 審查結論與尚缺項

production 設定與隔離檢查路徑已準備，local tests 通過；**不得標記 Linux TLS identity 通過**。目前能證明的是 Windows venv 設定和 P1 計算核心 regression，不能證明 Debian Bookworm `libmariadb3` 是否拒絕錯誤 hostname。需要使用者先建立專用 GitHub private repository 並推送不含 `.env`、私鑰、資料庫備份的來源，再手動觸發 disposable workflow；檢驗端 review 本修正後，若 CI 的四種情境與 `ldd` fingerprint 全部符合預期，才可進行實際 Aiven endpoint／CA 的 TLS 驗收。沒有開始 P7，也未操作本機資料庫。

## P6 開盤實測與 OUI01 獨立複驗（2026-10-14）

- 單次接續排程於 09:07（Asia/Taipei）觸發，網站及資料庫恢復後才開始。09:00 精確瞬間沒有實錄；夜間 60 秒觀察依明確要求跳過。實測摘要與限制見 [開盤驗收 JSON](docs/p6_opening_acceptance_2026-10-14.json)。
- 五檔視窗 09:10:05–09:11:35，90.022 秒、30 個 provider quote claim、聚合最小間隔 2.001 秒；36 個 localhost quote API GET。六檔視窗 09:13:21–09:15:21，120.013 秒、30 個 claim、聚合最小間隔 2.002 秒；39 個 localhost quote API GET。這些 HTTP 數字是整體本機來源，無法歸因單一瀏覽器；檢驗程式沒有自行送行情請求。
- 五檔包含 2409／6770／2303／1312／1301；六檔再加入查詢股 2330。Provider／交易日期一致為 2026-10-14，實際看到 2409 34.50→34.55 及 2330 2,505→2,510→2,515→2,520。手動將 2330 改為 2,500，觀察 50.096 秒仍有行情更新，但買價未被覆寫；換股需重新套用且保留舊買價。來源時間與本機記錄約有一秒差，成交年齡也含最後成交不活躍時間，不能當作網路延遲。
- 更新並非固定每五秒保證：觀察到選中股約 6–18.33 秒；2409 6–13.2 秒樣本包含手動刷新。非選中熱門股多約 18–21.5 秒，2409 曾因共享退避達 37.57 秒。一次 quote upstream connection failure 後恢復；history 2330 初次失敗保留 241 根舊資料，受控 retry 遇共享限流，停止另一 live 輪詢後於 09:20:13 成功更新至 241 根／最新日 2026-10-13／錯誤清除。
- OUI01 原 621px 跟隨→過期狀態讓張數欄位上移 19.031px。只改 `app.css` 為來源提示保留可自然擴張的最小高度。獨立四寬、五狀態檢查全部通過；最大相對幾何差（390／621／768／1440）為 0.000023／0.052094／0／0px，來源提示未裁切、頁面無水平溢位、焦點／selection／來源快照保留。證據見 [OUI01 幾何 JSON](docs/p6_oui01_geometry_2026-10-14.json)。
- 交付前在 8125 發現瀏覽器沒有重新請求 `/static/market/css/app.css`：裸 HTTP 來源 bytes 已是新版，但舊、新 IAB 分頁 computed `min-block-size` 都仍為 0px。已在模板資源 URL 加來源 SHA256 前16碼 query（CSS `?v=2fa4589732e3530e`、JS `?v=3fd763d3ce7a2fd0`）；Django `{% static %}` 產生的 production manifest hashed path 不變，且 CSS／JS bytes 未修改。完整來源 SHA256：CSS `2fa4589732e3530e590f3304ab5170c1ccd81a57c0d008ca81dbe8e245f097f3`、JS `3fd763d3ce7a2fd06d0f395a09e209a056f05514ff10ee976dac501097c8fa9f`。
- 實際執行 Python 3.12.14／Django 5.2.18／pytest 9.1.1：`..\p5-venv\Scripts\python.exe -m pytest tests\test_pages.py -q` → **8 passed, 7 warnings**；新增 assertion 以來源檔 SHA 前16碼核對頁面版本 query。Node.js v24.15.0 的 `node --check market\static\market\js\app.js` exit 0；`node tests\frontend_regressions.cjs` 為 `frontend regression checks passed`。檢驗端另以隔離 dummy env 與 DB port 1 驗證相同 8 個頁面測試，8 passed、7 個既有 warnings，沒有連資料庫或呼叫行情來源。
- 8125 實際 reload 通過：重啟後 1280×720 IAB 的 CSS URL 帶 `?v=2fa4589732e3530e`、app JS 帶 `?v=3fd763d3ce7a2fd0`；computed `min-block-size=162.688px`、hint 高 162.6875px。Live mode 為 Fugle，檢查未輸出 key。原始無敏感資訊結果見 [資源快取實機驗收 JSON](docs/p6_static_asset_cache_acceptance_2026-10-14.json)。production static manifest 原有 hashed 路徑仍由 `{% static %}` 產生，內容 query 碼與源 SHA 對應。
- `node --check market/static/market/js/app.js` 與 `node tests/frontend_regressions.cjs` 通過；36 個獨立前端案例 0 failure。後端／整合來源 SHA 未變，208 項套件及 16 個後端專項沿用先前獨立通過結果，沒有因 CSS 修正重跑。
- 最終來源交付包及複驗：116 個來源檔列入 `MANIFEST.sha256`（小寫 SHA-256、兩空格、相對 POSIX 路徑），ZIP 共117個 entry（含manifest）。打包器檢查 CRC、manifest、密鑰排除、protected hashes及資源版本碼通過；獨立 archive review 最終 **PASS**：116 檔比對、0禁入項、0 source mismatch、0實際 private values，PROJECT_PLAN／calculator未變。首次檢查器將安全的 pytest.ini 誤列禁入；更正只允許 pytest.ini 後重跑 PASS，ZIP 未改。輸出 `SHA256SUMS.txt` 5項及桌面副本6檔 SHA256 均相符。ZIP排除 `staticfiles/`；未執行 collectstatic，不把舊生成快取納入包。交付說明、核對 JSON、ZIP SHA 和逐檔sum與ZIP放在交付資料夾。
- 個人 Fugle 權限僅用於私人本機實測，不能延伸為公開展示授權。沒有完整 TWSE 休市日曆、不中斷保證或公開即時資料權限；P5 TLS/Docker/雲端部署及正式上線操作仍未執行。

## NCL01 收盤快取跨午夜與週末（2026-10-14）

### 修正

- 後端確認快取成功、沒有錯誤、`is_close=true`、非延遲／非試撮、有正成交價且 `provider_date=trade_date` 後，將有效的 weekday 最終收盤快取保留到下一平日 09:00（Asia/Taipei）。期間的直接 API refresh 也會被阻擋；原價格、來源日期及 fetched_at 均不重寫。
- 前端在同一有限 checkpoint 前保留該報價並暫停選中股／熱門股的上游請求；到 09:00 將其標 stale、停用套用並排入重查。failure／delayed／unknown 狀態會解除先前 overnight hold，回到正常 TTL／共享 retry/backoff。
- 09:00 僅是產品檢查時間，按星期一至五計算；沒有 TWSE 休市日曆，不能推論交易所開市或資料已更新。

### 實際檢查

| 命令／檢查 | 結果 |
|---|---|
| Python 3.12.14：`pytest -q --tb=short tests/test_market_close_window.py` | **18 passed, 7 warnings in 0.08s**；跨午夜、週末、checkpoint 邊界、正式條件與失敗／未知條件。 |
| disposable MySQL runner `work/run_ncl01_mysql.ps1` | Django 5.2.18、mysqlclient 2.3.0、pytest 9.1.1、MySQL 8.4.11：**7 passed, 10 warnings in 1.91s**。MySQL 案例包括週二→週三、週五→週一 checkpoint；checkpoint 前 ProviderControl request counter 不變，到點重新讀取來源日。 |
| Node.js v24.15.0：`node --check` app.js／frontend regression；`node tests/frontend_regressions.cjs` | 全部 exit 0；含午夜／週末、09:00 前零請求、到點後一次查詢、原 quote JSON 保持及 failure/delay/unknown 解除 hold。 |
| 正式資料保護 | MySQL 8.4.11 `stock_p6_intraday` 前後兩份唯讀 snapshot 比較：11/11 app tables 的 rows、columns SHA-256、ordered content SHA-256 相同；臨時 test schema 和帳號在測後均 absent。完整摘要見 [NCL01 JSON](docs/p6_ncl01_check_2026-10-14.json)。 |

正式 app 帳號第一次建立專用測試 schema 時收到 MySQL 1044，發生在案例執行前；正式資料未變。第二次採一次性帳號與唯一 `test_` schema、測後清理，實際 7 個 MySQL 測試全通過。獨立檢驗端已另以隔離 schema 完成最終來源版全套 **208 passed、11 warnings**，16 個後端專項全 PASS，32 個 JS 案例、4 個換股掛載案例及 frontend regression 全 PASS；11 張 app table hash 相同、測試 schema／帳號清除。先前 188+10 保留為歷史驗收。

真實夜間 60 秒觀察未執行，不列為通過。後續 09:07 開盤時段已完成且通過；09:00 精確瞬間沒有觀測。8125 版本 URL 實際載入複驗及來源包核對通過，完整本機交付包已送檢；P5 免費雲端 TLS、Docker、部署與實際操作驗收尚待後續子項。

## P6 啟動入口修正與交付（2026-10-14）

入口原先捕捉子 PowerShell 的輸出，等待背景 server 持有的串流而未正常返回；沒有把該次等待標為通過。改為私人暫存輸出檔、只等待子 shell 本身退出，保留 process Handle 取得退出碼；每一步失敗即停止，不輸出 ready。

| 檢查 | 實際結果 |
|---|---|
| Windows powershell.exe 呼叫入口 start／背景服務 | 正常返回0，8128 healthz=ok、readyz=ready |
| 重複 start | 原 PID 32176 保留，不重啟既有 ready server |
| restart／stop | 新 PID 16816 ready；stop 後8128真正無監聽 |
| 缺少 PythonPath | exit1，沒有 P6_LOCAL_READY，沒有啟動假服務 |
| 獨立入口複驗（8129） | start、重複start保留15400、restart12632、stop portfree全部exit0；既有DB與8125保持 |
| 核心與主計畫 | PROJECT_PLAN SHA 668991EDA3CAB306FC7DD98009118DF8F4C17BBB14CE356F3CBECB5F213EC36F；calculator SHA 4564082833F8DE70F99C4033AB4F7E9BC4F04C511D9F452EB2AC0B2D407B1CE6，未修改 |

本輪交付檔案：ops/p6.ps1、ops/p6-db.ps1、ops/p6-db-snapshot.py、啟動台股網站.cmd、操作規格、兩份不含資料內容的檢查 JSON，以及 README/TASKS/REVIEW/API驗收狀態文件。自己的8128已停止。未重跑既有188項套件；保留188+10、RUF17、HUI01、QSW01及持久化通過紀錄。

完成內容為本機可啟動程式與持久資料庫。實際開盤連續變價速度／配額使用、最近history上游失敗原因及雲端部署仍未驗；凌晨證據不當作盤中實測。交付包排除 .env、密鑰、SQL、runtime、datadir、venv與私人工作log。

## P6 固定 runtime、備份還原與啟動入口（2026-10-13）

- 固定 MySQL runtime 為 Documents\Codex\work\p6-mysql84-runtime；只 bind 127.0.0.1:33308。官方 275 檔 binary／lib／share SHA 一致；最新原 datadir 正常關閉後 182 檔離線 copy SHA 一致，兩份 Temp 舊資料均保留。
- 原資料、SQL 隔離還原、固定 runtime、DB runbook restart 後 11 張表主鍵排序完整內容及欄位 SHA 全同；獨立檢驗再取 CLI 指紋亦相同。還原測試 schema 清除，私人 SQL 備份留在固定 runtime\backups，不進交付包。
- ops/p6-db.ps1 提供 start/status/stop/restart/backup，依實際版號／port／datadir 拒絕操作非本 runtime。ops/p6-db-snapshot.py 只輸出指紋，不輸出 rows；Python 入口有「# 主程式」。
- ops/p6.ps1 與「啟動台股網站.cmd」先確認 DB，再啟動網站；每步檢查退出碼。已有 ready 網站保留 PID；stop 預設只停網站，-WithDatabase 才正常停止 P6 DB。
- 獨立 8129 start／restart／stop 全數 ready 且 port 真正釋放。新 MySQL launcher/listener 16696/18820 使用固定 bin/my.ini，XAMPP PID 34072 保持。沒有重跑已通過的 188 項套件，未變更主計畫與金融核心。
- HUI01 最新 1440／768／390 正常→失敗幾何相同、位置差小於0.03px；手機錯誤 details 96px 無裁切。QSW01 真實 2409→6770→2409 每次11欄明細完整，手動34.15保留；清空查詢列歸零。
- 收盤後 61.56 秒 quote last_attempt/is_close/date 及 ProviderControl 全不變。localhost HTTP 是整體紀錄，不能據此宣稱HTTP停止或盤中多標的刷新節奏已驗。
- 完整指紋：[docs/p6_db_persistence_2026-10-13.json](docs/p6_db_persistence_2026-10-13.json)。操作與限制：[docs/p6_local_runbook_and_data.md](docs/p6_local_runbook_and_data.md)。

## 最新整合結果與待辦（2026-10-13）

### 修正與資料狀態

- 熱門有效即時報價現在以單一最早到期計時器監看 `expires_at`；到期後即重畫為「最後有效即時行情／行情已過期」，不必等待新的成功回覆。隱藏分頁停止這個計時器，分頁恢復時先重判狀態。只更新 keyed row 的固定文字節點，保留 row／button 身分。
- P6 隔離 MySQL 8.4.11 唯讀核對：`OpenDataProvider` 有 1,083 筆 `DailyPrice`，最新日期 2026-10-13。2330 的 `FugleHistoricalProvider` series 為 `ok`、快取 241 根日線、資料日期 2025-10-14 至 2026-10-12，無錯誤碼。歷史 API `limit=60` 私人 live 請求回 HTTP 200，當次回傳最近 60 根；較長的完整 364 日範圍留在後端快取。
- 新增 `ops/p6-local.ps1`，提供 PowerShell `start/status/restart/stop/check`。它固定 loopback、確認 `/healthz` 及 `/readyz`、不執行 migration，且僅在記錄 PID 與程序起始時間相符時停止自己啟動的 server。README 已加上操作步驟。
- 2330 的資料庫 `IntradayQuoteCache` 留有實際 `FugleRestProvider` 成功回應：`data_mode=realtime`、`status=ok`，交易／provider 日期同為 2026-10-13；`fetched_at=2026-10-13T06:48:48.575295Z`，TTL 五秒。該回應在核對時已過期，資料仍保留供狀態回報，不會當作新鮮行情套用。
- HTTP live 呼叫使用後端 `.env` 的私有 key，沒有讀印或傳給瀏覽器；quote、history 呼叫各一次，未以多標的真實輪詢耗用額度。瀏覽器 live 模式與即時更新頻率的獨立檢驗仍在進行。
- 僅使用 P6 隔離 DB `127.0.0.1:33308`；XAMPP `3306` 未修改或連線。
- 歷史 API 與 UI 已改為分開表示「本次 limit 回傳範圍」及「完整保存範圍」；`source` 顯示 Fugle／TWSE provider，refresh error/cooldown、舊資料保留與 retry 秒數均有文字。計算說明頁依 mode 顯示正確歷史來源及私人授權界線。
- 獨立 GUI 在 8128 已實際看到 Fugle source、完整 241 筆／2025-10-14 至 2026-10-12 與圖表 60 筆範圍、history refresh error 及舊日線保留；亦確認套用 2330 行情後輸入手動 2500 停止跟隨，切至 2409 保留 2500。接續細查發現 quote details 列被清空後未重建，見下方 QSW01；不能把當時的換股操作記作整體 UI 全通過。
- `ops/p6-local.ps1` 可用 `-IntradayMode fugle` 對單一 server 子程序啟用本機私有模式；實測在 8128 啟動、`/healthz=ok`、`/readyz=ready`。首頁 HTML 顯示 fugle mode；計算說明頁顯示 `FugleHistoricalProvider`，沒有錯稱 Fugle 歷史來自 TWSE。

### 實際檢查

| 命令／檢查 | 結果 |
|---|---|
| `node tests/frontend_regressions.cjs`（Node.js v24.15.0） | 最新 QSW01 修正後 `frontend regression checks passed`；包含 TTL 到期／隱藏恢復、歷史 provider／完整日期／刷新失敗與 retry、兩次換股加 clear/reselect 的 detail row 掛載與值。 |
| `& '..\p5-venv\Scripts\python.exe' manage.py check` | `System check identified no issues (0 silenced).` |
| `& '..\p5-venv\Scripts\python.exe' manage.py makemigrations --check --dry-run` | `No changes detected`。 |
| `& '..\p5-venv\Scripts\python.exe' -m pytest -q`，未開啟 MySQL 整合 opt-in | 143 passed、45 skipped；45 項是 `RUN_MYSQL_INTEGRATION` 保護下的 MySQL 測試，不能據此宣稱 MySQL 部分通過。 |
| `& '..\p5-venv\Scripts\python.exe' work\run_p6_mysql_tests.py` | QSW01 前的最後一輪完整 MySQL 測試：Python 3.12.14、Django 5.2.18、mysqlclient 2.3.0、pytest 9.1.1、MySQL 8.4.11；**188 passed, 11 warnings in 6.69s**。一次性 test schema 與測試帳號測後均不存在。QSW01 是 JS/DOM 修正；此後 Node 專項通過，獨立檢驗端已完成188+10全通過、11表前後指紋一致，測試schema/account清除。 |
| `ops\p6-local.ps1` 啟停／重啟 | 隔離測試 port 8127 start 後 healthz=ok／readyz=ready；check 無錯誤、migration 無 drift；restart 後新 PID ready；stop 後 TCP 8127 連線失敗。另於 8128 實測 launcher PID 10364 與 listener PID 9952 不同；runbook stop 後程序均不存在且 netstat 無 LISTENING。用臨時 TCP listener 占用 port 時，start 拒絕；status/stop 不會操作未由腳本啟動的 listener。 |
| `manage.py test --verbosity 1` | Django unittest discovery 回報 0 tests；本專案實際測試入口是 pytest，故以 wrapper 的 188 passed 作完整套件結果。 |
| 8128 私人 Fugle HTTP／HTML／guide 核對 | 首頁 mode=fugle；history API 回 60 筆、完整 cache 241 筆（2025-10-14–2026-10-12），此次 refresh=`failed`／`UPSTREAM_CONNECTION_FAILED`，舊列仍保留；quote=`ok`／`cached`／2026-10-13。API 回應沒有 key。Guide 顯示 Fugle provider，未把歷史誤標為 TWSE。 |

用應用帳號直接要求建立 MySQL 測試 schema 時曾回 1044 權限錯誤，沒有建立或刪除主庫。改用既有測試 wrapper 短暫建立受限測試帳號與 `test_` schema，完成後確認兩者清除，正式 MySQL 結果為 188 passed。11 個 warning 是 Django `CheckConstraint.check` 棄用及測試時尚未建立 `staticfiles/` 資料夾，未造成測試失敗。

### QSW01：換股後 quote details 空白（已修正，四項獨立 DOM 檢查通過）

- 原因：`selectInstrument()`／`clearSearchSelection()` 只呼叫 `quoteDetails.replaceChildren()`，未清除 `state.quoteDetailRows`；之後 `addQuoteDetail()` 找到脫離 DOM 的舊 row，更新文字但沒有重新 append。
- 修正：新增 `clearQuoteDetails()`，同時清除 DOM 與 map；所有選股清空路徑改呼叫 helper。
- 新 Node 案例呼叫實際的 `selectInstrument()`／`clearSearchSelection()`：2330→2409→2883→清空→2330。每一檔驗證價格與交易日期正確、price/date row 的 `parentNode` 是 `quoteDetails`；舊 row 不再掛載，重新選取會建立掛載的新 row。
- `node tests/frontend_regressions.cjs`、`node --check market/static/market/js/app.js`、`node --check tests/frontend_regressions.cjs` 通過。新版 app.js SHA256 為 `ABA33CEE6648B8234712E14BA7AAD89F776E9618896703E66ACFE190DD032DBA`。
- 8128 啟動器記錄 PID 10364，Windows venv/runtime 的 TCP listener PID 為 9952。執行 runbook stop 後兩個 process 均消失、`127.0.0.1:8128` 無 `LISTENING`；已釋放 port 供獨立全套測試。

### 尚未解決

- 獨立 HUI01／QSW01 GUI、嚴格隔離 188+10 與收盤後61.56秒觀察已完成；11表測試前後指紋一致。固定runtime、DB restart及8129獨立啟停完成；簡單啟動入口與交付包接續驗收。
- 本次 history upstream 嘗試回 `UPSTREAM_CONNECTION_FAILED`；資料庫中既有 241 根歷史日線完整保留、API 將失敗狀態傳回前端。尚未確認這次上游連線失敗是暫時網路問題或來源端問題，也沒有在共享 cooldown 內反覆重試。
- 前端 fake-clock 輪詢排程限制已測通；目前還沒有以多標的 live browser session 量測一整分鐘的真實 upstream request 間隔／數量。這不影響已通過的後端共享限流／最小間隔 MySQL 案例。
- 本機固定runtime、備份／隔離還原與DB restart持續性已完成；盤中多標的真實節奏、跨機 fresh setup、雲端與整體產品仍未完成。沒有開始P7。

## P6 版面穩定與內容收斂（2026-10-13；獨立複驗待回覆）

### 修改

- `app.js` 報價細節改為 11 個固定 keyed 欄位；正常輪詢只更新文字，不再整體替換 `<dl>` 或在錯誤時插入額外卡片。熱門列以 symbol 重用列與按鈕，排名更新只調整必要節點。
- `app.css` 增加報價／熱榜狀態列的最低閱讀高度，保留錯誤文字；採炭黑導覽、淺中性色卡片、深紅焦點與操作、tabular numbers。保留漲跌及錯誤的文字標示，沒有只以色彩表示。
- 修正手機買價輸入欄 flex 高度：390px viewport 下由 192px 修為 44.125px。
- `home.html` 將長操作說明改為短句；完整搜尋、模式、限制、費率、價格級距、套用跟隨停止與資料範圍細節集中於 `calculation_guide.html`。更正 P6 盤後／盤中／demo 資料範圍。
- `tests/frontend_regressions.cjs` 增加報價列節點重用、固定欄數、狀態不新增卡片、買價值／焦點／selection 保持，以及熱榜列與按鈕重用斷言。

### 實際檢查

| 檢查 | 結果 |
|---|---|
| `node --check market/static/market/js/app.js` | exit 0 |
| `node --check tests/frontend_regressions.cjs`；`node tests/frontend_regressions.cjs` | exit 0；frontend regression checks passed |
| `& '../p5-venv/Scripts/python.exe' -B work/run_p6_mysql_tests.py` | Python 3.12.14、Django 5.2.18、Node.js v24.15.0；MySQL 8.4.11；169 passed、8 warnings in 11.23s；專用測試 schema/account 測後均 absent |
| 新模板 1440x900 | 文件寬 1425px、雙欄；無水平溢位，5 檔，買價欄 44.125px |
| 新模板 768x1024 | 文件寬 753px、單欄；無水平溢位，表單內維持兩欄，狀態 37.438px |
| 新模板 390x844 | 文件寬 375px、單欄／熱榜垂直列；無水平溢位，來源長提示正常換行，買價欄 44.125px |
| 1280x720 fixture 背景更新 | 兩次量測間報價區、狀態與細節高度相同；熱榜區及列表差 0.021px；`scrollY=340`、焦點、125.00 輸入及 selection 0–6 保持 |
| 鍵盤／動態規則 | `:focus-visible` 生效，輸入焦點 2.67px 紅外框；深色導覽另用白色外框。CSS 含 reduced-motion 規則，但瀏覽器未提供 OS 偏好切換，僅核對規則存在 |

### 範圍與限制

- 8126 新模板預覽以 `INTRADAY_QUOTE_MODE=disabled`、`MARKET_DATA_AUTO_REFRESH=0` 啟動；檢視到官方 2409 盤後價 35.55、交易日 2026-10-12 及 1 筆歷史資料。未呼叫 Fugle。
- 8125 fixture 頁於首輪量測時首頁 HTML 為舊模板快取；獨立檢驗端另於新模板進行 1440／768／390 正常→失敗→恢復，9 個 settled samples 幾何、scroll 差異為 0。最新 JS 到期計時修正已完成本機回歸，後續HUI01／QSW01與收盤後觀察完成；盤中連續變價節奏另待實測。
- 本機 IAB 截圖已直接檢視，未從該工作階段匯出 PNG；獨立檢驗端的畫面／幾何證據保存在其 P6 UI 複驗輸出資料夾。
- 這個 UI 子項未修改 migration、DB schema、P5／XAMPP 或雲端。後續私人 live API 與 MySQL cache 已完成實際驗證；多標的真實輪詢節奏、完整本機操作／重啟及整體產品仍未完成。

本輪完成後來源 fingerprint（2026-10-13）：

```text
ABA33CEE6648B8234712E14BA7AAD89F776E9618896703E66ACFE190DD032DBA  market/static/market/js/app.js
A9C2980C5E4B3E53B6F54302BB6C2EF2FE55997AEE2C439B42736EA025D43BAB  market/static/market/css/app.css
6CF811BF37616D49655D6E9248463E7BAE0EFCA360661F944B4D82C0A984A9A9  market/templates/market/home.html
6FE3969DDC2A8097D54F8AD2D68BAB53F5AB527D2CA1CC95CF5432BBE4F45836  market/templates/market/calculation_guide.html
5007628BA83098E8D80D069B2B2819522C2AA90358253113F4F394C04A6E3FBC  market/page_views.py
18BD2C7CF9B36810DE703EA1FFD9899E63612A40CE673DC2AC8B2FCB882F7A1C  market/views.py
DC7C70D9B62F9F7795BC823A3C38D940BF41A7006336064E1750BB20B76D8929  tests/frontend_regressions.cjs
BE3E15635095DC9A9CA8ED76D66276A229D9EA08D2F81957FC6F39E98033E0A7  tests/test_mysql_integration.py
E48C97D0DD22DC79BC4FB4BBAB5D8CEA291D0F31BE8FCF170FA5B87B9E4405E7  ops/p6-local.ps1
```

### 之後的收斂順序

已按使用者授權更新為：本 UI 子項獨立驗收 → 私人本機 Fugle 即時 quote＋真實 history provider/cache/圖表 → 於現有查詢股＋hot5範圍實測免費更新頻率並按結果選最小最佳化 → 本機啟停／重啟、診斷與可重現交付包 → 完成本機網站獨立驗收後，最後處理既有 P5 免費雲端部署。公開部署只使用授權 TWSE 盤後資料；個人 key 只由後端讀取、不輸出、不公開行情再散布。詳細 dated 計畫見 `docs/p6_plan_convergence_2026-10-13.md`。沒有新增 P7 或付費／會員功能。

歷史階段紀錄（私人 live 呼叫前）：檢驗端回報 Fugle key 已位於忽略 `.env`，官方 quote/history 權限已確認。當時尚未實際驗證 live API；此後的 HTTP 200 結果及目前瀏覽器複驗狀態，見本文件最前方「最新整合結果與待辦」。key 未讀印或輸出。

## P6 RUF01–RUF04 修正與官方資料重新驗收（2026-10-13）

### 修正內容

- RUF01：保留 Retry-After 秒數及 HTTP-date 的完整等待期限；quote／ranking timer 單次等待不超過 2,147,000,000ms，醒來後重算剩餘期限。超長 deadline 不交給原生計時器單次等待，避免 32 位溢位成即時輪詢。隱藏頁面停止 timer，恢復後仍先等待到期。
- RUF02：熱門股只保存新鮮且符合價格級距的行情或確認正式收盤價。no-trade／過期／失敗回覆只更新錯誤狀態，不覆寫最後有效行情；畫面同列最後有效價與擷取時間、目前狀態。沒有有效即時價才顯示標明日收盤的官方 close。
- RUF03：靜默輪詢不顯示載入閃爍，但成功復原、過期、no-trade 與失敗均更新 quote status。一般即時行情依 quote expires_at 停用套用；台北當日、非延遲、日期相符的正式收盤行情不排 TTL timer，舊 timer callback 也會確認 quote 物件仍是原排程值。延遲收盤及舊日期仍遵守 TTL；過期 click 保留買價、更新提示／狀態並排入重查。
- RUF04：前端每 90 秒刷新排名、可見分頁恢復時立即刷新；失敗保留最後成功排名。成功空列表可清除舊排名，移除標的會從 quote target／due map 移除。伺服器 hot endpoint 共用 refresh_if_needed、90 秒 lease、當日完成判斷及 Retry-After 冷卻，不會每次 GET 都打上游。
- 新增無第三方套件的 Node 假時鐘回歸與 pytest wrapper，覆蓋 90 天 JSON Retry-After、HTTP-date、bounded timer、隱藏／恢復頁面、每分鐘輪詢上限、最小 2 秒間隔、quote TTL、過期套用、靜默成功復原、最後有效行情保留、排名 0→5／5→0／日期更新／失敗保留／排程去重。檔案：tests/frontend_regressions.cjs、tests/test_frontend_regressions.py。
- GET /api/v1/intraday/hot/ 現在呼叫既有 refresh_if_needed，回 refresh_status、retry_after_seconds、refresh_error_code；可重試時亦回 Retry-After header。排名仍只取官方最近日期 TWSE 普通股成交量，不製造 demo 排名。

### 實際環境與命令結果

環境：Python 3.12.14、Django 5.2.18、mysqlclient 2.3.0、pytest 9.1.1、Node.js v24.15.0、隔離 MySQL 8.4.11（127.0.0.1:33308）。pytest wrapper 使用一次性 test_stock_p6_intraday 與臨時帳號；P5 MySQL／XAMPP 3306 未連線或修改。

| 命令／檢查 | 實際結果 |
|---|---|
| node --check market/static/market/js/app.js | exit 0 |
| node --check tests/frontend_regressions.cjs | exit 0 |
| node tests/frontend_regressions.cjs | frontend regression checks passed |
| Python 3.12.14 venv work/run_p6_mysql_tests.py | 169 passed、8 warnings in 12.32s；測後確認專用 test schema 與帳號已清除 |
| Codex bundled Python 執行 work/run_p6_mysql_tests.py 初次嘗試 | pytest 未執行（No module named pytest）；wrapper 已清理 test schema／帳號。改用既有 Python 3.12.14 venv 後完整通過 |
| manage.py check | System check identified no issues (0 silenced) |
| manage.py makemigrations --check --dry-run | No changes detected |
| P6 DB 設定唯讀核對 | DB_NAME=stock_p6_intraday、DB_HOST=127.0.0.1、DB_PORT=33308 |
| manage.py sync_market_data 及隨後 DB 唯讀核對 | source=OpenDataProvider 共 1,083 筆，MAX(trade_date)=2026-10-12；RefreshState.last_success_at=2026-10-13 01:21:40 UTC、last_error_code=null、lease_until=null、next_retry_at=null。管理命令執行回傳為非同步工具 session、stdout 未保存；DB commit 狀態確認同步成功。 |
| P6 8125 HTTP GET：healthz／readyz／intraday/hot／history/2330 | 均為 200；health=ok、ready=ready、hot rank_date=2026-10-12、refresh_status=before_close、5 檔 2409/1301/1101/2609/1312；2330 history count=1、日期 2026-10-12 |
| IAB 本機瀏覽器 | 首頁讀到五檔官方排名；選 2409 顯示 FixtureIntradayProvider、data_mode=demo、123.50。TTL 過期後套用按鈕停用並標示過期；下一次成功回覆將狀態改為行情已恢復。手動輸入 125.00 後仍保留，試算買進總支出 125,178.00、每股成本 125.1780、兩平 126.00。 |
| P6 server restart | 原 8125 使用 --noreload。第一次用 Codex bundled Python 重啟時缺 python-dotenv，沒有啟動；改用既有 Python 3.12.14 venv 在 P6 工作目錄恢復，後續 healthz／API 通過。P5 8123／MySQL 33306 與 XAMPP 未操作。 |

8 個 warnings 為既有 Django 6 CheckConstraint.check 棄用與測試中未建立 staticfiles 目錄，沒有測試失敗。沒有 migration 變更。

### 最終獨立複驗與最新來源結果（2026-10-13）

- 最終 app.js SHA256：`aa49ec1d8c1171b20b19d322589bcbafca790384bf3d519a717552d827a715a7`。
- 主工作端在該來源下重跑 `& '..\\p5-venv\\Scripts\\python.exe' -B work\\run_p6_mysql_tests.py`：**169 passed、8 warnings in 11.39s**；wrapper 回報 `TEST_SCHEMA_AFTER=ABSENT`、`TEST_ACCOUNT_AFTER=ABSENT`。
- 同一來源重跑 `node --check market/static/market/js/app.js`、`node --check tests/frontend_regressions.cjs`、`node tests/frontend_regressions.cjs`：全部 exit 0，回報 `frontend regression checks passed`。Python `tests\\test_frontend_regressions.py`：**1 passed、4 warnings in 0.35s**。
- 獨立 runner 17/17 通過：90 日 JSON／HTTP seconds／HTTP-date 完整 deadline 與分段 timer、一般報價 TTL、同日 final 不 stale、延遲／舊日期仍過期、queued callback 遇同物件及替換 final 均不倒退、熱門價保留、排名生命週期與隱藏頁面 timer。
- 獨立 MySQL 複驗：169 全套及 10 項後端反例通過；P6 九張應用表測前後逐列 hash 相同，專用 schema／loopback 測試帳號測後清理。獨立報告及機器證據：`outputs/台股網站_P6_RUF複驗通過與版面穩定下一計畫_2026-10-13_100355/`。
- fixture GUI 以隔離 8126 驗收服務確認 130 成功→170 失敗仍保留 130→132 恢復後更新狀態；同日正式收盤且 `expires_at` 已過仍顯示可套用，明確套用後買價 132.00。Fixture 是 demo 驗收，不代表 live 行情驗收；檢驗用 8126 服務已停止，P6 8125 已恢復。

### 當時的下一個 P6 子項（10:03 紀錄；現已接續）

使用者提出行情失敗時版面會跳動。獨立量測正常→失敗時行情區高度增加 109.26 CSS px、熱門區增加 45.14 CSS px、未操作捲動位置移動 45.33 px。已將 DOM 重用、狀態區穩定、焦點／輸入／selection／scroll 保持，以及 1440／768／390 三種寬度實測寫入 `docs/p6_layout_stability_plan.md`。這是計畫，尚未開始此子項驗收。

### 修改檔案與限制

修改：market/static/market/js/app.js、market/views.py、tests/test_mysql_integration.py、tests/frontend_regressions.cjs、tests/test_frontend_regressions.py、docs/api_contract.md、docs/acceptance_cases.md、docs/p6_layout_stability_plan.md、TASKS.md、REVIEW.md、README.md。manage.py 未修改，仍含 # 主程式。RUF GUI 使用明確標示的 fixture；本輪沒有把 live 行情接入列為驗收範圍。

整體狀態（截至此 RUF 紀錄）：計算核心與 P6 REST／MySQL／RUF fixture GUI 已驗證；版面穩定已列為接續子項，live 行情、長期歷史、WebSocket、雲端部署與整體網站功能未完整驗證。最新版面結果見本文件最前段。沒有開始 P7。
## 2026-10-13 使用者需求更新（前端後續範圍）

依收到的最新需求，先等後端反例獨立複驗通過；檢驗 chat 已回報通過並允許前端 REST 子項，本次按該核准完成實作。需求同步到 `docs/p6_scope_and_contract.md` 與 `TASKS.md`，`PROJECT_PLAN.md` 原文保留：

- 不做產品自選股／會員／ETF／上櫃；熱門五檔是免費、帶實際來源日期的排行，不是自選清單。`ProviderSymbolUse` 僅為內部 REST 活躍標的追蹤。
- 保留搜尋、行情、圖表、試算；只更新目前查詢股票與常駐五檔，依 symbol 去重，選中股 5 秒、其他熱門股 18 秒，隱藏分頁暫停、恢復時至少間隔 2 秒逐筆補取，尊重 Retry-After。最壞約 28.7 次上游 quote／分鐘，低於實際 30 次／分鐘的全站最小間隔上限；最多約 40.7 次本機 API 輪詢＋試算／分鐘，低於 API 60 次／分鐘。使用最近可用交易日官方 `DailyPrice` TWSE 普通股成交量前五名，明示日期與依據，不標成盤中熱度；不掃全市場、不用 WebSocket 或付費 snapshot／actives／movers。
- 保留真實圖表累積日期／筆數及資料不足提示，不造歷史。Fixture 行情標示為示範；日成交量排名只取官方日資料，沒有資料時回空結果；live 行情與歷史回補仍待驗。
- 移除買價旁 `apply-buy-quote` 重複按鈕及其 JS 綁定；只保留行情區明確套用。套用後同一股票只有新鮮、成功且有變動的行情可每 30 秒更新買價／時間並觸發 debounce 試算；不自動填空欄，手動修改停追隨，切股保留原買價。無效、過期、失敗、無成交、舊回應或其他 symbol 不改價；pulse 一次、不搶焦點且尊重 reduced motion。
- P6 用隔離端口／DB，P5 8123 不變；各子項完成後通知檢驗並等候通過／修正。P5 及雲端發布另行授權，不建立外部帳號、不接受條款、不付費。

## 獨立反例修正

- **F01 盤後刷新：** `IntradayQuoteCache.last_attempt_at` 改為 nullable、移除時間預設，讓未嘗試的快取可明確辨識；新增 `market.0004_intraday_cache_attempt_nullable`，未改寫 `0003`。P5 `QuoteCache` 欄位未修改。只在 `is_close=true`、非延遲且 provider 日期為台北當日時停止；未確認成功回應依 30 秒設定 TTL（範圍 5–600 秒）再試，失敗依共享 cooldown 再試。
- **F02 跨標的共享退避：** `_apply_quote` 僅在既有 provider backoff 不晚於目前請求時間時清除；`_release_failure` 以本次 retry deadline 和既有 deadline 的較晚者更新。MySQL 測試涵蓋長 429 後短 timeout、短 timeout 後長 429，及 A/B 在途後 C 仍遇 cooldown。
- **F03 Fixture：** 日期改以 `Asia/Taipei` 取得，UTC 16:30 的跨日案例回報正確台北日期；預設價由不合法 `123.45` 改為合法 `123.50`，測試直接將 Fixture 價送入既有 calculator 成功。沒有改計算級距或核心。
- **F04 Retry-After：** 相對秒數以實際收到失敗的時間起算；HTTP-date 保留來源絕對 deadline。`last_attempt_at` 仍記錄原請求開始時間。服務層尊重 90 日等可表示值，極端秒數按 failure receipt time 在 datetime 邊界飽和。測試延遲 10 秒收到 600 秒退避、HTTP-date、極大 header 及 MySQL 服務層 `10**30`。
- 同步修正全站保護設定：REST 活躍標的預設 50、可設 1–500，與五檔產品自選／展示量及 WebSocket 訂閱上限分開；請求率預設 45／分鐘、最大 60／分鐘，最小間隔 2 秒。P6 前端仍未開始，因此沒有此處的使用者輪詢頁面。

## 實際執行檢查

環境：Python 3.12.14、Django 5.2.18、mysqlclient 2.3.0、pytest 9.1.1、隔離 MySQL 8.4.11（127.0.0.1:33308）。測試 wrapper 使用一次性受限 MySQL 帳號及 `test_` schema；未輸出密碼。XAMPP 3306、P5 MySQL 33306 及 P5 網站未連線或修改。

| 命令／檢查 | 結果 |
|---|---|
| `& 'C:\Users\abcd2\Documents\ChatGPT\台股網站系統\work\p5-venv\Scripts\python.exe' -m pytest -q -p no:cacheprovider tests\test_intraday_provider.py` | **19 passed, 0 failed, 4 warnings**；含跨時區日期、fixture 價格／calculator、90 日與 HTTP-date Retry-After 及 datetime 邊界。 |
| `& 'C:\Users\abcd2\Documents\ChatGPT\台股網站系統\work\p5-venv\Scripts\python.exe' manage.py check --database default` | System check identified no issues。 |
| `& 'C:\Users\abcd2\Documents\ChatGPT\台股網站系統\work\p5-venv\Scripts\python.exe' manage.py makemigrations --check --dry-run` | No changes detected。 |
| `& 'C:\Users\abcd2\Documents\ChatGPT\台股網站系統\work\p5-venv\Scripts\python.exe' manage.py migrate --noinput` | 在 P6 隔離 `stock_p6_intraday` 成功套用 `market.0004_intraday_cache_attempt_nullable`；`showmigrations market` 顯示 0001–0004 全部已套用。 |
| `& 'C:\Users\abcd2\Documents\ChatGPT\台股網站系統\work\p5-venv\Scripts\python.exe' work\run_p6_mysql_tests.py` | **163 passed, 0 failed, 8 warnings in 5.84s**。測後確認 `test_stock_p6_intraday` 不存在，`stock_p6_test@127.0.0.1` 帳號不存在。完整輸出保存於 `work/p6_pytest_mysql.log`。 |

第一次全套測試為 157 passed／1 failed，原因是新增的逾時測試 fixture 回傳而未拋出例外；已修正 fixture 並完整重跑，結果如上。8 warnings 為既有 Django 6 `CheckConstraint.check` 棄用 7 項及未建立 `staticfiles/` 目錄 1 項；沒有測試失敗。

## 修改檔案與限制

程式／migration：`market/models.py`、`market/services/intraday.py`、`market/providers/intraday.py`、`market/migrations/0004_intraday_cache_attempt_nullable.py`、`config/settings.py`。測試：`tests/test_intraday_provider.py`、`tests/test_mysql_integration.py`。規格／設定／紀錄：`docs/p6_scope_and_contract.md`、`docs/api_contract.md`、`.env.example`、`.env.production.example`、`TASKS.md`、`REVIEW.md`。本機忽略的 `.env` 只將 REST 標的上限改為 50 並加入 30 秒盤後重試值，未顯示或寫出 credentials。

歷史狀態（P6 REST 首輪驗收當時）：尚未設定 Fugle API key／未確認展示權限，故沒有呼叫 live API。檢驗端於 2026-10-13 後續回報 key 已只存於忽略 `.env`，並確認官方 quote/history 權限。`FixtureIntradayProvider` 仍是明確 demo source；live 行情與整體產品依然不等於已驗證。

# P5 獨立審查修正及複驗紀錄

日期：2026-10-12（Asia/Taipei）
狀態：F01/F02 獨立複驗通過；後續官方 MySQL 8.4.11 本機整合、實際行情同步、本機備份還原及資料庫／網站重啟後 HTTP/API 檢查通過。套用行情交易日遺失已修正，檢驗 chat 於正常網站完成修正後 GUI 複驗，本機 P5 驗收通過。R08/R10 外部唯讀預檢發現 Docker runtime、雲端端點／憑證與 CA 未配置，因此未進行 image build、TLS 或雲端操作；整體產品未宣稱完成，P6 未開始。

## P5 Compose 與手動 MySQL 8.4 CI 設定檢查（2026-10-12）

### 已準備

- `compose.yaml` 使用現有 Dockerfile、`mysql:8.4.11`、Compose 具名 volume 及 MySQL/app healthcheck。app 等 MySQL healthy 才啟動，host ports 固定 loopback 預設 8124/33307；容器間 app 連 `db:3306`。不掛載 XAMPP、沒有 host networking、DemoProvider seed、Docker secret/CA 或自動行情 sync。
- `.env.compose.example` 只放開發佔位值；`.gitignore` 明確保留此範本但排除實際 `.env.compose`。README 與 `docs/deployment.md` 已加複製、手動官方 sync、health、停機與具名 volume 說明，並標示 DEBUG=1/無 TLS 只適合本機開發。
- `.github/workflows/disposable-mysql84.yml` 手動 workflow_dispatch：在 GitHub-hosted runner 執行 Compose Docker build/up、readyz/healthz、DB-backed instruments API、CSRF calculator API smoke，再跑完整 pytest 與專用 `test_` MySQL DB；不使用 Aiven、不觸及正式資料、不同步行情、不排程、不 publish/deploy。使用 checkout v7.0.1 與 setup-python v7.0.0。

### 本機靜態檢查與未執行項目

- `Get-Command docker,docker-compose` 沒有找到 Docker CLI/runtime。故尚不能跑 `docker compose config`、Docker build/run、API smoke 或 MySQL tests；workflow 尚未推入 GitHub、未手動觸發，均標記為未驗證。
- 16 項靜態設定斷言全數通過；但目前沒有 Docker/YAML parser（PyYAML、Node `yaml`/`js-yaml`、actionlint、yq 均不可用），所以不把這些斷言當 Compose YAML schema 或 GitHub workflow parser 驗證。
- `netstat -ano -p tcp`：已知 listener 為 XAMPP 3306 PID 8900、隔離 MySQL 33306 PID 16276、正常網站 8123 PID 32336；新設定選用未監聽的 33307 和 8124，只 bind 127.0.0.1。Compose 沒啟動，未改動現有 listener。
- `.dockerignore` 排除 `.env*`（保留 production 範本例外）、測試、work、staticfiles 與 `.git`；Dockerfile 不以 `COPY . .`，明確複製執行所需檔案。靜態核對未取代實際 build 驗證。
- 沒有修改既有 tests 或 calculator；本次未重跑已通過的 127 項 MySQL 套件。詳細差異與限制見 `docs/p5_compose_ci_preparation_2026-10-12.md`。

## P5 R07/R10 本機 MySQL 8.4.11 整合與持續性複驗（2026-10-12）

### 結果

- 隔離使用官方 MySQL 8.4.11 Windows ZIP，綁定 `127.0.0.1:33306`；下載 ZIP SHA-256：`a492371d687d2bab088b0062581144a0044b8964baefdf4faa579292b423d25c`。使用 Python 3.12.14、Django 5.2.18、mysqlclient 2.3.0、pytest 9.1.1。使用者既有 XAMPP MariaDB 10.4.32 維持在 3306，整個 P5 驗證未對其連線或寫入。
- `manage.py check --database default` 無問題；`migrate --noinput` 套用 contenttypes 0001／0002、market 0001／0002；`makemigrations --check --dry-run` 回報 `No changes detected`。
- 設定 `RUN_MYSQL_INTEGRATION=YES`、`MYSQL_TEST_DATABASE=test_p5_r07_20261012`、`MYSQL_TEST_ALLOW_DROP=YES` 後執行 `work\\p5-venv\\Scripts\\python.exe -m pytest -q`：**127 passed, 0 failed, 6 warnings in 3.91s**。警告是 Django 6 `CheckConstraint.check` 棄用相關警告；測試 schema 執行後不存在。獨立 reviewer 以另一個 disposable schema 完整執行同一套 MySQL 整合測試，亦回報 **127 passed, 0 failed**。
- 首次完整 DB 測試有兩個 lease 測試使用固定歷史時間，與執行時 lease 到期時刻不一致；實作按即時 lease 規則工作。測試改以 `timezone.now()` 建立執行時間，兩個目標案例與完整 MySQL 套件均通過；獨立 reviewer 確認只調整這兩個測試，沒有改產品計算或 lease 邏輯。
- OpenDataProvider 實際同步 2026-10-12 盤後資料：1,085 instruments、1,083 daily prices、1,080 quote caches、1 refresh state；新資料庫沒有 DemoProvider 行情。2330 API 回傳 `2540.00`、來源 `OpenDataProvider`、交易日 `2026-10-12`。
- 測試前後應用資料內容 SHA-256 均為 `de1813567d2f6c6a17106e847d2d2944e5ba1cc1cf53ee13ac10600a884930e8`；一次性 pytest schema 測後已刪除。Migration 列表共 4 筆。

### 備份／還原及重啟檢查

- 使用官方 `mysqldump` 8.4.11 將 `stock_p5_local` 匯出並還原到隔離資料庫 `stock_p5_restore_20261012`。四張業務表的列數及逐列 SHA-256 完全相同，migration、行情日期範圍與唯讀 instruments／quote／history JSON 也相同，三個 API 均回 HTTP 200。
- 原始 SQL 為 390,804 bytes，SHA-256 `5b33e4b95739f1f806e7045b54ee5dec1590726ff82d59aa6bafc78f6bd92cfb`。SQL、資料庫設定及連線憑證保存在私人工作目錄，不納入程式 ZIP 或桌面交付。
- 已安全停止並重啟 P5 隔離 MySQL 8.4.11，再重啟本機 Django 服務。XAMPP 3306 程序在前後保持原樣。重啟後 `/`、`/api/v1/instruments/?q=2330`、`/api/v1/quotes/2330/`、`/api/v1/history/2330/?limit=5` 全數回 HTTP 200；行情仍為 2026-10-12、2,540.00 元、OpenDataProvider。
- 檢驗工作區曾在正常網站部分實測 2330 搜尋、選股、行情套用及 1／2 張試算，發現套用買價後來源提示遺失交易日。`market/static/market/js/app.js` 已在保存帶入行情資料時一併保存 `trade_date`；來源標籤格式化函數會顯示該欄。修正後 `node --check market/static/market/js/app.js` exit 0。
- 初次修正後 GUI 複驗曾中斷；其後檢驗 chat 使用 IAB 完成真正畫面與點擊複驗：正常網站 2330／2540.00／2026-10-12，套用後交易日正確；刷新保留日期、切換 2317 保留已帶入的 2330 快照、手動修改 2500 顯示手動來源、1／2 張試算與歷史圖表均通過。已保存 DOM 紀錄與整頁截圖；此結果另外補足先前 HTTP/API smoke 的範圍。詳細結果見 `docs/p5_local_independent_review_2026-10-12.txt`。

### 未驗證範圍

- 以上是本機 MySQL 8.4.11 資料庫整合，沒有設定或驗證 TLS、CA、Aiven、Render、Docker build、公開 HTTPS、雲端 health check、quota、cold start 或 rollback。
- 計算核心已驗證與整體功能已完整驗證仍是不同狀態；整體網站尚未宣稱完整驗證。P6 未開始。

### 本次文件修改

- `TASKS.md`、`REVIEW.md`、`docs/p5_acceptance_cases.md`、`docs/deployment.md`、`docs/p5_external_preflight_2026-10-12.md`，以及 `market/static/market/js/app.js`（套用行情時保存交易日）。沒有新增 migration；計算核心與產品資料模型未更動。

## P5 R08／R10 外部環境唯讀預檢（2026-10-12）

- 專案 `Dockerfile` 與 `.env.production.example` 存在；PATH 與常見安裝位置均無 Docker、Docker Compose、Podman。Aiven (`avn`) 與 Render CLI 也不存在。未安裝任何工具。
- 只檢查專案 `.env` 及目前 shell 環境內的設定鍵是否存在，未顯示值；沒有 `MYSQL_SSL_CA`、`MYSQL_SSL_MODE`、Aiven host/service URI、Render API key/service ID/public URL。專案目錄內沒有 `.pem`、`.crt`、`.cer` CA 憑證。
- 沒有可用 Aiven／Render endpoint 或 token，故沒有登入／查詢外部資源，也未作網路請求、建立資源、接受條款或啟用付費服務。
- **R08 外部部署未執行**：沒有 Docker runtime，無法 build/run；缺 Aiven TLS CA 與連線端點、Render service 設定及 URL，無法驗證 TLS、公開 HTTPS 或 health endpoint。
- **R10 雲端維運未執行**：本機 MySQL 8.4.11 dump／隔離還原及重啟持續性已通過；缺 Aiven 可建立暫存 DB 的連線權限及 Render 已部署 service，因此未做雲端 backup／restore、cold-start、redeploy、quota 或 rollback。
- 各項缺件與最小必要設定列於 `docs/p5_external_preflight_2026-10-12.md`。取得既有授權環境後可接續 P5；P6 未開始。


## P5 F01/F02 修正後獨立複驗（2026-10-12）

以下保留 F01/F02 獨立審查當時的範圍與結果；該次報告尚未執行 MySQL 8.4。後續 MySQL 8.4.11、備份／還原及重啟驗收已完成，最新狀態見本文件前一節。

- **結論：通過。** 獨立檢驗接受 P5 本機程式與部署準備交付；這不代表整體產品、MySQL 8.4 整合或雲端部署已驗證。P6 未授權且未開始。
- 複驗對象 ZIP SHA-256：`5d071e9f888524b4e404dc4d7fc768e0b67869540e024faef75cb79e0c8d339e`；77 檔、CRC 通過，無實際 `.env`、venv、work 或快取。計畫與 calculator hash 均保持核准版本；UI JS/CSS/首頁、Provider、Dockerfile、settings、entrypoint 未改。Chart.js 只移除失效 source map 註記，程式及 MIT 授權保留。
- 獨立完整 pytest：**105 passed, 22 skipped, 3 warnings in 2.13s**。22 個資料庫整合案例未執行；3 個警告是 Django 6 `CheckConstraint.check` 棄用。
- F01：以 Docker 相同 storage 的 `collectstatic` 成功；新 Python 行程使用正常 `config.settings`、`DEBUG=False` 驗首頁 200、manifest CSS 200／11,794 bytes、app JS 200／47,882 bytes、Chart.js 200／208,480 bytes、未知 Host 400、HTTP 轉 HTTPS 301。`check --deploy` 僅有 `security.W021`。未做真 TLS handshake、資料庫登入或 Docker build。
- F02：首次初始化文件覆蓋相容資料庫、CA、migration、一次性同步、搜尋及來源日期核對，含失敗、cooldown、busy 重試；同步不放進 Gunicorn 啟動，不載入 DemoProvider、不刪表。獨立使用正常 API/middleware、SQLite 記憶體 DB、實際 OpenDataProvider parser 與固定 CSV：空 DB、timeout 三次、30 分鐘冷卻、31 分鐘後重試成功、搜尋與盤後 quote、次日重複匯入 2/2/1 筆，以及損壞 CSV 不覆寫既有資料均通過。這是控制流程證據，不是真實市場價格或 MySQL 相容性證據。
- `market_data` backend upsert 調整已檢視；SQLite 需要 conflict target 時提供唯一欄位，MySQL/MariaDB 不傳 target、維持原路徑。沒有真 MySQL 執行證據。
- 仍待外部驗收：R07 Django 5.2／MySQL 8.4 migration、CRUD、API、lease／併發／冪等；R08 Docker build/run、Render/Aiven TLS、公開 HTTPS URL、正式 health check；R10 備份還原、重啟持久性、冷啟動、配額及 rollback。XAMPP MariaDB 10.4.32 不符合 Django 5.2 支援版本。
- 完整獨立報告已隨交付保存為 `docs/p5_independent_review_2026-10-12.txt`。

## F01：collectstatic source map

- Chart.js v4.5.1 的 vendor 檔尾端引用不存在的 chart.umd.min.js.map。只移除了失效的 sourceMappingURL 註記；頂端 MIT 授權標頭及 CHARTJS-LICENSE.md 保留，JS 程式內容其餘不變。
- 實際執行 work\p5-venv\Scripts\python.exe manage.py collectstatic --noinput：首次 4 個 static files copied、12 post-processed；修正後再次執行為 0 copied、4 unmodified、11 post-processed，命令均 exit 0。
- DEBUG=False 模擬頁面 GET / 回 200；manifest 產生的 app.css、app.js、chart.umd.min.js 均回 200 且串流內容非空；未知 Host 回 400。沒有只用語法檢查代替 static 驗收。
- Docker CLI 仍不存在，未宣稱 Docker image build 已驗證。

## F02：空資料庫首次官方同步

- docs/deployment.md 新增管理者工作站一次性流程：配置相容 MySQL／MariaDB、CA TLS、migrate、手動 sync_market_data、啟動 runserver、搜尋 2330／核對 OpenDataProvider 盤後報價。也記錄 Render Free 無 SSH 的 Aiven 管理工作站路徑；同步不放入 Gunicorn worker 啟動，不載入 DemoProvider、不刪表。
- README 指向該流程。同步失敗時記錄錯誤碼、交易性保留資料、30 分鐘或較長 Retry-After 冷卻、busy／cooldown 的重試方式；不可只以命令 exit 0 判斷已有資料。
- tests/test_initial_sync.py 透過獨立 subprocess 與真正 API/middleware，在新的 SQLite 記憶體資料庫重現空資料庫搜尋空結果、quote 為 INSTRUMENT_NOT_FOUND、readyz 200、upstream 未呼叫；固定官方 CSV 格式 fixtures 呼叫 sync_market_data 後可搜尋 0123 並取得 OpenDataProvider／after_hours、1235.00、2026-10-08 報價。
- 測試另驗首次 UPSTREAM_TIMEOUT 明確失敗、冷卻 1801 秒後用同一命令重試成功、次日重複同步後 Instrument／DailyPrice／QuoteCache 數量不變。fixtures 是控制流程測試，不是真實市場報價或 MySQL 相容性證據。
- 首次同步測試暴露 Django SQLite upsert 必須帶 conflict target。market/services/market_data.py 現依 backend feature 僅於支援指定 conflict target 的 backend 傳入三組唯一欄位；MySQL/MariaDB 路徑不傳入 target。計算核心及 PROJECT_PLAN.md 未修改，沒有新增 migration。

## 修正後實際檢查

| 檢查 | 結果 |
|---|---|
| Python 3.12.14 pytest -q | **105 passed, 22 skipped, 3 warnings in 1.81s**；22 skips 均為 opt-in MySQL 整合；3 warnings 為既有 Django 6 CheckConstraint.check 棄用。 |
| 首次同步專項 | tests/test_initial_sync.py **1 passed**；在新 subprocess 執行 SQLite migration、失敗重試、搜尋／報價與重複匯入檢查。 |
| collectstatic | 成功；輸出 CSS/JS/Chart hashed manifest URLs。 |
| DEBUG=False 模擬頁面／靜態資產 | 首頁 200；CSS 200／11,794 bytes；app JS 200／47,882 bytes；Chart.js 200／208,480 bytes；未知 Host 400。 |
| Django check／migration drift／SQLite migrate | check 無問題；No changes detected；contenttypes 與 market 0001／0002 migration 套用成功。 |
| pip check／Node syntax | No broken requirements found；node --check exit 0。 |
| 密鑰樣式掃描 | 71 個來源／文件檔檢查，0 項已知密鑰樣式命中；3 個 .env 命名檔依檔名排除且未讀取。 |

該次專項測試 fixture 本身不作為 MySQL 8.4 或真實資料庫驗收。該次複驗時 MySQL 8.4 尚未連線；後續本機整合結果見上方。既有 XAMPP MariaDB 10.4.32 仍低於 Django 5.2 要求；Docker image、Aiven TLS、Render URL／cold start／rollback 仍未驗。計算核心已驗證與整體功能已驗證仍為不同狀態。

# P5 首輪交付驗收紀錄（F01/F02 修正見上方）

日期：2026-10-12（Asia/Taipei）
範圍：承接已獲批准的 P4，依 P5 handoff 完成部署準備及 UX01–UX06；沿用 P1 計算核心、P2 API／資料模型與 P4 OpenDataProvider，完成後停止，未開始 P6。

## 結論

- **計算核心已驗證**：沿用 P1 Decimal 計算核心；P5 未變更金融算法。P5 完整測試套件中計算測試仍通過。
- **P5 本機 UX 已驗證**：測試 fixture 下檢查行情來源提示、明確套用、整股／零股輸入、預算、錯誤處理、過期結果及不同視窗寬度。
- **部署準備已完成，實際部署未驗證**：加入 Dockerfile、entrypoint、production 設定、WhiteNoise、環境範本及 Render／Aiven 操作文件；本機未安裝 Docker，未連線 MySQL 8.4，也未建立雲端服務。
- **整體功能尚未完整驗證**：計算核心已驗證、P5 本機 UX 已驗證，不等於整體網站與正式資料庫／部署已驗證。未開始 P6。

## 完成內容與修改檔案

- Production 安全設定及依賴：config/settings.py、requirements.txt、requirements-test.txt。
- Docker 部署準備：Dockerfile、.dockerignore、ops/entrypoint.sh、.env.production.example。entrypoint 限定 migration 成功後啟動 Gunicorn；不載入 demo、不刪表。manage.py 入口保留「# 主程式」。
- UX 修正：market/templates/market/home.html、market/static/market/js/app.js、market/static/market/css/app.css、market/templates/market/calculation_guide.html。
- 測試修正：tests/p3_browser_fixtures.py 保留實際 CalculationError.field；tests/test_pages.py 加入預算超過股數上限的欄位錯誤回歸案例。
- 操作與驗收文件：docs/deployment.md、docs/p5_acceptance_cases.md、docs/p5_source_diff.patch、README.md、TASKS.md、本文件。P5 沒有新增 Django migration。

## 環境與依賴版本

本次 Python 環境：Python 3.12.14。實際 pip freeze：

asgiref==3.12.1
colorama==0.4.6
Django==5.2.18
gunicorn==26.2.0
iniconfig==2.3.1
mysqlclient==2.3.0
packaging==26.3
pluggy==1.6.0
Pygments==2.21.0
pytest==9.1.1
python-dotenv==1.2.4
sqlparse==0.6.0
tzdata==2026.5
whitenoise==6.12.0

## 命令與實際結果

| 命令／檢查 | 實際結果 |
|---|---|
| work\p5-venv\Scripts\python.exe -m pytest -q | **104 passed, 22 skipped, 3 warnings in 1.08s**。22 個 skip 全是需另行啟用之 MySQL 整合測試；3 個 warning 是 Django 6 將 CheckConstraint.check 改名為 condition 的棄用警告。 |
| work\p5-venv\Scripts\python.exe -m pip check | No broken requirements found. |
| manage.py check，DJANGO_SETTINGS_MODULE=tests.p3_browser_settings | System check identified no issues (0 silenced). |
| manage.py makemigrations --check --dry-run，SQLite 記憶體測試設定 | No changes detected。 |
| manage.py migrate --noinput，SQLite 記憶體測試設定 | contenttypes 0001／0002、market 0001／0002 均套用成功；不代表 MySQL 相容性。 |
| node --check market/static/market/js/app.js | exit 0，語法檢查通過。 |
| manage.py check --deploy | 使用虛構的 deployment 值與 dummy CA；檢查成功，只有 security.W021（未啟用 HSTS preload）。未登入資料庫，也未作 TLS handshake。 |
| 已知密鑰樣式掃描 | 67 個來源／文件檔案檢查、0 命中；4 個 .env 命名檔只依檔名排除，未讀取。掃描只檢查列明的私鑰標記、AWS access key、常見測試／正式 token 樣式，不是所有形式密鑰的證明。 |
| Docker／DB 命令可用性（F01/F02 初次驗收當時） | 當時找不到 Docker、mysql、mysqldump、mariadb-dump CLI，因此該輪沒有 Docker build、MySQL 整合或備份／還原執行。後續另下載官方 MySQL 8.4.11 ZIP 並完成本機資料庫整合、dump／restore；Docker 及雲端仍未驗。 |

check --deploy 前的兩次 harness 嘗試未進入檢查：第一次使用的測試 secret 不符合專案最小長度，第二次漏用專案要求的 MYSQL_* 變數。調整成符合規則的虛構值後，最終結果如上；沒有對資料庫執行寫入。

## 本機瀏覽器驗收

依 docs/p5_acceptance_cases.md 實測 UX01–UX06：

- 選股／刷新只更新行情；不自動改買價。按鈕套用買價時保留賣價、數量與費率。
- 整股以張數呈現並轉成股數送 API；整股與零股輸入分開保存。零股 1／999 股有效，0／1,000 無效；預算超過專案股數上限回傳明確欄位錯誤。
- 預算輸入接受正確千分位，拒絕錯誤分組、科學記號、NaN、Infinity。預算不足結果顯示 0 股、零費用與完整餘額。
- 輸入錯誤會聚焦欄位並在需要時展開費率設定；舊結果標示為待更新／輸入錯誤；延遲舊回應未覆蓋新結果。
- 390／768／1440 CSS px 視窗均確認行情及套用按鈕可見，scrollWidth 等於 clientWidth，無水平溢出。

本機瀏覽器使用 tests.p3_browser_settings 和明確標示的 BrowserFixture。測試入口 http://127.0.0.1:8000/api/v1/quotes/2330/ 回傳 605.00、data_mode=demo、trade_date=null；這是固定測試資料，不是台積電當前或盤後報價。該 fixture 只用於隔離 UI／API 驗收。真實盤後頁面需由正常 config.settings、相容的資料庫及已同步行情資料提供；本次未啟動或宣稱這項整合可用。

## 限制與尚未完成

- Django 5.2 支援 MySQL 8.0.11+ 或 MariaDB 10.5+；使用者 XAMPP MariaDB 10.4.32 低於要求。P5 未對該資料庫執行 migration 或寫入。
- 未驗 MySQL 8.4 migration／CRUD／API／TLS；SQLite 測試不能替代。
- 未執行 Docker image build、Render／Aiven 資源建立、正式 URL／Health Check、冷啟動、雲端配額／rollback、備份／還原。
- P5 本機 UX 與計算核心已驗證，不等於整體功能已完整驗證；**整體產品尚未完成驗證**。P5 完成後停止，未開始 P6。

# P4 真實盤後行情與同步實作／驗收紀錄

日期：2026-10-12（Asia/Taipei）  
範圍：指定「檢驗台股網站各階段完整性」對話已明確核准 P3 並授權 P4。本次沿用已核准計算核心及 P2／P3 系統，只完成官方上市盤後資料 Provider、CSV parser、資料庫共享 lease、JSON quote API、管理同步命令、來源揭露及 P4 測試；完成後停止，沒有開始 P5。

## 結論

- **計算核心已驗證**：沿用已審查的 `market.services.calculator`；P4 未修改計算算法，SHA-256 仍為 `4564082833f8de70f99c4033ab4f7e9bc4f04c511d9f452eb2ac0b2d407b1ce6`。
- **P2 API／資料庫已驗證**：本次使用 XAMPP MariaDB 10.4.32、Django 4.2.30，不是 MySQL 8.4。
- **P3 前端已獲獨立批准**：複核對話明確回覆 P3 通過並授權 P4。P4 更新了首頁與說明頁的真實資料來源／授權文字，未實作後續操作流程修正。
- **P4 修正已完成，等待獨立複核**：複核提出 F01–F03 後已修正；Python 3.12.14 一般測試 103 passed、22 skipped，XAMPP MariaDB 整合測試 125 passed。修補包已送回指定複核對話，待明確回覆；未獲明確通過前不開始 P5。
- **整體產品尚未完整驗證**：未驗 MySQL 8.4、正式部署、服務自動排程、重啟／重新部署持久性或真實上游故障注入；資料源於查核日提供的最新交易日是 2026-10-08，頁面及 API 保留該日。

## 1. 官方來源與實際取得資料

- 盤後來源：TWSE `https://www.twse.com.tw/exchangeReport/STOCK_DAY_ALL?response=open_data`，政府資料開放平臺資料集 11549。普通股白名單：上市公司資料集 18419，TWSE resource `https://mopsfin.twse.com.tw/opendata/t187ap03_L.csv`。授權依政府資料開放授權條款第 1 版；頁面明示資料提供機關與來源連結。
- 2026-10-12 約 13:12（台北時間）以 Python 3.12.14 `urllib` 實際 GET 兩來源均 HTTP 200。盤後 CSV 回 `text/csv;charset=utf-8`，filename `STOCK_DAY_ALL_20261008.csv`，共 1,380 列；各列民國日期 `1151008`，解析成西元 2026-10-08。成交量單位按 TWSE 說明採股數，沒有除以 1,000。
- 上市公司主檔回 1,095 列；排除 10 筆 `-DR` 後白名單 1,085 檔。與盤後來源合併後為 1,082 筆普通股日行情，1,079 筆有有效收盤價。0050／00400A ETF 與 9105／9110 TDR 未列入 active 普通股。
- 專案日期不替代來源日期；`last_trade_at`、`provider_asof` 為 null，不推測成交時間。資料集欄名、授權與 parser 規則見 `docs/data_sources.md`；頁面不宣稱即時行情。

## 2. 完成內容與修改檔案

- 新增 `market/providers/open_data.py`：使用標準庫 HTTP／CSV；UTF-8-SIG、欄位、千分位、`--`／空值、Decimal 價格、前導零字串代碼、民國日與檔名日嚴格解析；最多 3 次有界重試；429 解析 Retry-After；來源 schema／空資料等使用穩定錯誤碼。
- 新增 `market/services/market_data.py`：在 `RefreshState(OpenDataProvider, latest)` 使用 90 秒 lease 與 token fencing。claim／落地各用短交易；HTTP 抓取／解析均在交易外。舊 token 或失效 lease 無法寫入；日行情以唯一鍵 upsert；來源日期不能倒退；錯誤保留最後成功價格、日期及擷取時間。
- 獨立複核修正 F01：只有最新 `DailyPrice.trade_date` 已達台北當日才停止當日刷新；抓取成功但資料日仍舊時，以 `last_success_at + 30 分鐘` 建立共享 cooldown，冷卻後可再抓。
- 獨立複核修正 F02：每列拒絕 DictReader 短列的缺值及多欄列的 overflow；市場 CSV 與公司主檔使用相同結構檢查。完整欄位內的空字串／`--` 仍為合法 NULL，格式錯誤會在資料落地前拒絕。
- 獨立複核修正 F03：Retry-After 只接 ASCII 整數秒或可解析 HTTP-date，以整數／timedelta 計算；過長 header、非有限值與 datetime 不可表示值受控拒絕。服務層拒絕非整數／越界秒數並使用 30 分鐘 cooldown、釋放 lease、保留舊行情。合法 90 日秒數及 HTTP-date 未縮短。
- 新增 `market/management/commands/sync_market_data.py`；新增 `market/migrations/0002_refreshstate_lease_token.py`，並新增 `tests/test_open_data.py` 及兩份固定 CSV fixture。手動命令允許盤後前執行；相同交易日以唯一鍵冪等 upsert，若 15:00 前同步的來源日期落後本機日期，盤後 API 可再嘗試取得新資料。
- 更新 `market/models.py`、`market/views.py`、`config/settings.py`、`market/static/market/js/app.js`、`market/templates/market/{home,calculation_guide,base}.html`、`market/static/market/css/app.css`、`tests/test_mysql_integration.py`、`tests/test_pages.py`、`tests/conftest.py`、`tests/p3_browser_settings.py`。
- 更新 `README.md`、`docs/data_sources.md`、`docs/data_model.md`、`docs/architecture.md`、`docs/api_contract.md`、`docs/acceptance_cases.md`、`docs/p3_acceptance_cases.md`（標註後續核准）、`TASKS.md`、`REVIEW.md`。
- 保留 P0–P3 紀錄與原計畫。使用者另授權未來 P5 UX 修正寫入 `PROJECT_PLAN.md`；該計畫補充 SHA-256 為 `668991EDA3CAB306FC7DD98009118DF8F4C17BBB14CE356F3CBECB5F213EC36F`。這是 P5 待辦，非 P4 缺陷判定，也未在本階段實作。

## 3. 資料庫 migration 及實際同步

- 執行 `work\\p4-venv\\Scripts\\python.exe manage.py migrate --noinput`，`market.0002_refreshstate_lease_token` 套用至既有 `stock_site`。沒有清除或覆寫 schema；原有 4 筆 DemoProvider 快取仍在資料庫，但 quote API 不會讀取它們作為 fallback。
- 執行 `work\\p4-venv\\Scripts\\python.exe manage.py sync_market_data`，HTTP 來源回應正常並成功更新；13:14 同日重跑因成功狀態而跳過。若 15:00 前的手動同步仍只拿到較舊來源日，盤後 API 仍可能再嘗試一次；相同交易日靠唯一鍵 upsert 保持無重複列。
- 同步後唯讀查詢：`stock_site` 為 MariaDB 10.4.32；1,085 active ordinary-stock Instrument、1,082 OpenDataProvider DailyPrice（trade_date 2026-10-08）、1,079 有價 OpenDataProvider after_hours QuoteCache、4 筆原始 Demo QuoteCache、1 筆 RefreshState；最近成功狀態無錯誤。測試用 `test_stock_site_disposable` 不存在。
- 實際 Django API：2330 quote 200，來源 `OpenDataProvider`、模式 `after_hours`、資料日 `2026-10-08`、價格字串 `2550.00`；歷史回傳來源日 2026-10-08。搜尋 0050／00400A／9105 的普通股結果數為 0。

## 4. 實際依賴版本

使用隔離環境 `work\\p4-venv`，實際 `pip freeze`：

```text
Python==3.12.14
asgiref==3.12.1
colorama==0.4.6
Django==4.2.30
iniconfig==2.3.1
mysqlclient==2.3.0
packaging==26.3
pluggy==1.6.0
Pygments==2.21.0
pytest==9.1.1
python-dotenv==1.2.4
sqlparse==0.6.0
tzdata==2026.5
```

資料庫伺服器 `10.4.32-MariaDB`（XAMPP）。本機 Python 3.12 下 Django 4.2.30 為沿用 XAMPP 相容例外；MySQL 8.4／Django 5.2 尚未驗證，Django 4.2.30 已停止安全支援。

## 5. 實際執行命令與結果

| 命令／檢查 | 實際結果 |
|---|---|
| `work\\p4-venv\\Scripts\\python.exe -m pytest -q` | **103 passed, 22 skipped in 1.26s**；skip 均為 opt-in MariaDB 測試 |
| 設 `RUN_MYSQL_INTEGRATION=YES`、`MYSQL_TEST_DATABASE=test_stock_site_disposable`、`MYSQL_TEST_ALLOW_DROP=YES`，執行同一 pytest 命令 | 交付前重跑為 **125 passed in 3.84s**；測試資料庫由 runner 清理 |
| `work\\p4-venv\\Scripts\\python.exe manage.py check --database default` | System check identified no issues |
| `work\\p4-venv\\Scripts\\python.exe manage.py makemigrations --check --dry-run` | No changes detected |
| `work\\p4-venv\\Scripts\\python.exe -m pip check` | No broken requirements found |
| `node --check market\\static\\market\\js\\app.js` | exit 0 |
| `manage.py migrate --noinput` | `market.0002_refreshstate_lease_token` 成功套用 |
| `manage.py sync_market_data`，其後 13:14 同日重跑 | 首次新增來源日資料；第二次跳過，資料列無重複；盤後仍可在早期來源日落後時再嘗試更新 |
| MariaDB 整合併發案例 | 10 個同時 request 共用 1 個 lease 並只呼叫來源 1 次；網路在 transaction 外；失去 lease 的舊 worker 無法寫入 |
| F01 刷新時間線 | Taipei 15:05 得到 2026-10-08 → updated；15:10 → cooldown、25 分鐘且無新抓取；15:36 得到 2026-10-12 → updated；15:40 → up_to_date、不再呼叫來源 |
| F02 parser fixtures／整合 | 市場 CSV／公司主檔短列及超欄列回 `SOURCE_FORMAT_CHANGED`；完整列空字串及 `--` 仍為 NULL；透過真 Provider parser 注入短列後，既有 DailyPrice／QuoteCache 及來源日期未變 |
| F03 Retry-After | 1e21、NaN、Infinity、無效格式及超長 header 不拋例外；回 `failed/UPSTREAM_RATE_LIMITED`、30 分鐘 cooldown 且 lease 已釋放；90 日秒數及 HTTP-date 冷卻完整保留 |
| 唯讀 ORM 檢查 | 1,085 active 普通股、1,082 日行情、1,079 有價盤後快取、4 個 Demo 快取、RefreshState 無錯誤 |

交付前再次唯讀檢查，應用資料表筆數為 Instrument 1,085、DailyPrice 1,082、QuoteCache 1,083、RefreshState 1；`test_stock_site_disposable` 查無資料庫。一般 pytest、MariaDB 整合 pytest、Django system check、migration drift check、pip check 與 JavaScript 語法檢查均於本次交付前實際重跑並通過。

**T10 的 HTTP timeout／401／403／429／5xx／empty／schema 改變及異常 Retry-After 均由固定 mock／fixture 測試**，並非把真實 TWSE 服務故意打壞；實際 live GET 只證明本次來源可連及成功解析。T12 的十請求併發及 F01 時間線在 XAMPP MariaDB 整合測試中執行。T14 不包括重啟／重新部署後持久性驗收。

## 6. 需求狀態與未解決問題

- R01：目前只載入 TWSE 上市普通股白名單；上櫃、ETF、TDR 及其他商品不在本階段範圍。
- R02：來源、資料日期、擷取時間、after_hours 與非即時屬性已透過 API／頁面揭露；來源只提供最新可用日，網站無人請求時可能漏收後續交易日，因本階段沒有自動排程或背景 worker。
- R07：只聲稱 Django 4.2.30 + XAMPP MariaDB 10.4.32 本機驗證；不宣稱 MySQL 8.4。
- T14：部署、程序重啟與資料持久性未驗；P5 尚未開始。
- 上游故障測試是 mock；沒有真上游錯誤注入。全產品功能尚未完整驗證。
- 使用者已追加 P5 操作防錯需求，列於 `PROJECT_PLAN.md` P5 計畫補充；本輪未開始實作。

P4 修正回歸已完成並通知驗收對話重審；目前等候明確通過。沒有開始 P5／P6。

---

# P3 前端實作與驗收紀錄（階段歷史）

日期：2026-10-11（Asia/Taipei）  
範圍：收到 P2_REVIEW_APPROVAL 後，只執行 P3 Django Templates／原生 JavaScript／CSS 前端，不開始 P4。

## 結論

- **計算核心已驗證**：沿用已審查的 `market.services.calculator`，P3 未修改計算算法。
- **P2 API／MariaDB 已驗證**：本機 XAMPP MariaDB 10.4.32、Django 4.2.30 的既有 API 與資料模型未改；本次回歸 80 passed。
- **P3 當時狀態：等待獨立複驗**：此段為提交複核時的歷史快照。後續指定驗收對話已於 2026-10-12 明確通過 P3 並核准 P4。
- **當時整體產品尚未完整驗證**：P4 真實行情及共享更新、P5 生產部署／持久性、P6 後續擴充均未開始；DemoProvider 不代表真行情。P4 狀態見本檔最前面的最新紀錄。

## P3 複驗修正紀錄（2026-10-12）

### F01：買進價格來源提示

- app.js 不再以「目前選擇的股票有報價」推斷買進價格來源；改保存實際帶入時的股票代碼、價格、來源、資料模式、擷取時間及報價版本。
- 選股及刷新仍不改買價、股數、折扣或最低費。選股未帶入時提示仍為手動／範例；由 A 換至 B 時保留並顯示 A 的帶入快照，明示 B 尚未帶入；A 報價刷新後同時顯示原帶入值與新報價；手動改價會清除行情快照並標示手動。
- 在 tests.p3_browser_settings 隔離 fixture 的 Codex In-app Browser 實測五個狀態：未帶入 2330 報價 600 時價格欄維持 100；帶入後只有買價變成 600 且股數仍為 1,000；切至 2317 後價格仍為 600 並顯示來源為 2330；刷新 2330 顯示新報價 605 而買價保留 600；手動改成 590 後顯示手動輸入。fixture 使用記憶體 SQLite，未寫入 stock_site。

### F02：README pytest 可重現性

- tests/conftest.py 在 Django 載入設定前，只為 pytest 行程把 testserver 附加至一般本機 allowed hosts；新增一項回歸斷言。config/settings.py、.env 與 .env.example 的正式主機設定未放寬。
- README 保留一般執行命令 python -m pytest -q，並說明 testserver 僅存在於 pytest 行程。執行時 .env 的 DJANGO_ALLOWED_HOSTS 為 127.0.0.1,localhost。
- 一般測試實際結果：77 passed, 4 skipped in 1.68s。4 項 skip 為 opt-in MariaDB 測試。
- 啟用 RUN_MYSQL_INTEGRATION=YES、MYSQL_TEST_DATABASE=test_stock_site_disposable、MYSQL_TEST_ALLOW_DROP=YES：81 passed in 3.42s。測試前以唯讀查詢確認專用測試 schema 不存在；測試結束由 runner 移除。
- 一般 config.settings 的 ALLOWED_HOSTS 唯讀結果為 127.0.0.1,localhost；沒有 testserver。

### 修正檔案與環境

- 修改：market/static/market/js/app.js、tests/conftest.py、tests/test_pages.py、tests/p3_browser_fixtures.py、README.md、docs/p3_acceptance_cases.md、TASKS.md、REVIEW.md。
- 複驗命令：專案根目錄執行 .\\.venv\\Scripts\\python.exe -m pytest -q；整合回歸使用上述三個一次性環境變數；Django check --database default、makemigrations --check --dry-run、pip check、Node --check market/static/market/js/app.js。
- 實際結果：一般 pytest 77 passed／4 skipped；MariaDB 整合 81 passed；Django system check 無問題；無 migration 變更；pip check 無壞依賴；JS syntax exit 0。
- 本輪使用 Python 3.10.11、Django 4.2.30、mysqlclient 2.3.0、pytest 9.1.1、XAMPP MariaDB 10.4.32。專案仍指定 Python 3.12.14；本輪 Python 3.10 結果不取代既有 3.12 驗收。Django 4.2.30 停止安全支援的正式部署限制不變。
- 當時 P3 修正已完成並通知驗收 CHAT 複驗；其後已收到明確核准並獲授權開始 P4，結果見本檔最前面的 P4 記錄。

## 完成內容與修改檔案

- 更新 `config/settings.py`、`config/urls.py`：加入 `django.contrib.staticfiles`、本機 static root，註冊首頁與計算說明頁；只在 DEBUG 加入 static serving。
- 新增 `market/page_views.py`、`market/templates/market/base.html`、`home.html`、`calculation_guide.html`。頁面 view 僅 render template，不查資料庫。
- 新增 `market/static/market/css/app.css`、`js/app.js`、`vendor/chart.umd.min.js`、`vendor/CHARTJS-LICENSE.md`。Chart.js 4.5.1 由 npm 官方套件來源取得，MIT 授權；來源與 SHA-256 見 `docs/vendor.md`。執行時無 CDN 或外部網路依賴。
- 新增 `tests/test_pages.py`、`tests/p3_browser_settings.py`、`tests/p3_browser_fixtures.py`。瀏覽器 fixture 只供 UI 測試，攔截 API 並使用 SQLite 記憶體設定，不安裝於正式 `config.settings`，不寫入 `stock_site`。
- 新增 `docs/p3_acceptance_cases.md`；更新 README、架構、API 契約、T01–T15 狀態、TASKS 與本 REVIEW。
- `manage.py` 第一行仍為 `# 主程式`；P1 `calculator.py`、ORM models、migration、API views／契約均未改，沒有新增 migration。

## 實際環境與檢查結果

環境：Python 3.12.14、Django 4.2.30、mysqlclient 2.3.0、pytest 9.1.1、python-dotenv 1.2.4、XAMPP MariaDB 10.4.32；JavaScript 使用 Codex bundled Node runtime。

| 命令／檢查 | 實際結果 |
|---|---|
| `work\p2-venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` | **76 passed, 4 skipped in 0.51s**；4 個 skip 為需 opt-in 的 MariaDB 整合測試 |
| 設定 `RUN_MYSQL_INTEGRATION=YES`、`MYSQL_TEST_DATABASE=test_stock_site_disposable`、`MYSQL_TEST_ALLOW_DROP=YES` 及 XAMPP 連線後執行同一 pytest 命令 | **80 passed in 1.41s**；結束後測試 schema 已刪除 |
| `manage.py check --database default` | `System check identified no issues.` |
| `manage.py makemigrations --check --dry-run` | `No changes detected` |
| `manage.py migrate --plan` | `No planned migration operations.` |
| `work\p2-venv\Scripts\python.exe -m pip check` | `No broken requirements found.` |
| bundled Node `--check market\static\market\js\app.js` | exit 0，JavaScript 語法檢查通過 |
| `review_checks\api_smoke.py`，`API_SMOKE_DATABASE=available`、`MYSQL_PORT=3306` | healthz／readyz／instruments／calculate 全部 200；quote／history 讀取成功 |
| 同 smoke，`API_SMOKE_DATABASE=unavailable`、`MYSQL_PORT=1` | healthz 200、readyz 503、instruments 503、帶有效 CSRF 的 calculate 200 |
| XAMPP 測試前後唯讀資料核對 | `stock_site` 維持 4 Instruments／4 QuoteCache／0 DailyPrice；`test_stock_site_disposable` 不存在；P3 與 pytest 未改應用資料 |

## 瀏覽器 UI01–UI14 實測

- 使用 Codex In-app Browser。`tests.p3_browser_settings` 以 SQLite `:memory:` 和 test-only fixture 驗收 1 筆、多筆／null 缺口、0 筆、錯誤狀態及延遲回應；此 fixture 不代表行情真實性。
- 另外以正式 `config.settings` 在本機 XAMPP 3306 啟動頁面，搜尋 2330 實際顯示 `DemoProvider`、`示範資料`、`未提供交易日期`。報價 600.00 帶入後只改買價，原本 2,000 股保持不變。
- 同一 XAMPP 頁面執行買 100 × 1,000、賣 110：買進費 143.00、買進總支出 100,143.00、賣出費 157.00、稅 330.00、賣出淨入 109,513.00、淨利 9,370.00、報酬率 9.3566%、兩平價 101.00。
- fixture 瀏覽器驗證零股一股總支出 120.00／兩平 140.00；預算 100,000 買到 998 股、支出 99,942、餘 58；預算 100,300 時提示 999 股零股上限。預算不足 100 時回 0 股、買金額／費用／支出為零、保留預算、成本與兩平 null。空賣價不顯示賣出／損益值。
- 前端費率以字串位移送至 API；預設 0.1425% 回應金額符合 0.001425。折數 2.8／10／0 驗證；費率及最低費都設 0 時仍有 330 元賣出稅。
- 輸入驗證實測整股 999、零股 1,000、小數股數 1.5、價格 100.1 與科學記號 1e2 都拒絕，不靜默修正；後端 400 field error 標到價格欄。
- race fixture 讓舊搜尋、舊報價與舊歷史延遲 5 秒，且第一個買價 100 試算延遲 5 秒。切至 FAST／買價 110 後，等延遲回應完成，頁面仍保留較新股票／結果。
- DB 離線 UI 用正式 `config.settings`、`MYSQL_PORT=1` 的本機 WSGI 應用驗收：首頁載入，搜尋提示資料庫不可用，帶 CSRF 的手動 calculate 成功。離線時 `manage.py runserver` 會在 migration preflight 嘗試連資料庫，所以此瀏覽器案例以 `wsgiref.simple_server` 呼叫正式 `config.wsgi.application`；沒有改應用程式或略過 API 行為。
- CSRF 瀏覽器 fixture 先回一次 `403 CSRF_FAILED`；日誌實際記錄原 POST 403、重取 token、單次重送 POST 200。P2 啟用 CSRF 檢查的 client 測試無 token 會拒絕。另驗 429 顯示 `Retry-After: 9`、HTML 503 使用安全提示、伺服器中斷顯示連線錯誤且不自動重送。
- 圖表實測 0、1、3 筆，單筆說明不足完整日線；3 筆依日期排序且 null 顯示「無收盤資料」，換至 2330 清除舊表格及圖表。惡意股票名稱與 JSON 錯誤字串 `<img ...>` 顯示為文字，DOM 未建立 img。鍵盤 ArrowDown／Enter 可選股，明細 disclosure 可操作。
- 以新瀏覽器分頁套 viewport：`window.innerWidth` 390／768／1440；document `scrollWidth` 與 `clientWidth` 相同（375／753／1425），390／768 顯示單欄、1440 雙欄。13 個表單 control 有 label；鍵盤 focus-visible 樣式存在；檢查的 12 組前景／背景對比比率至少 4.5:1，最低 5.17:1。
- 兩頁回應 200；CSS、JS、Chart.js 都從 `/static/` 載入；瀏覽器 console errors 為 0。完整 UI 表見 `docs/p3_acceptance_cases.md`。

瀏覽器驗收服務的實際啟動方式（只在本機執行）：

```powershell
# 隔離 UI fixture，API 由 test-only middleware 回應
$env:DJANGO_SETTINGS_MODULE = 'tests.p3_browser_settings'
$env:DJANGO_DEBUG = '1'
.\work\p2-venv\Scripts\python.exe manage.py runserver 127.0.0.1:8001 --noreload

# 實際 XAMPP MariaDB 3306，GET 查詢及 calculate 不寫應用資料
$env:DJANGO_SETTINGS_MODULE = 'config.settings'
$env:DJANGO_DEBUG = '1'
$env:MYSQL_DATABASE = 'stock_site'
$env:MYSQL_USER = 'root'
$env:MYSQL_HOST = '127.0.0.1'
$env:MYSQL_PORT = '3306'
.\work\p2-venv\Scripts\python.exe manage.py runserver 127.0.0.1:8003 --noreload

# DB 離線 UI；MYSQL_PORT=1 為沒有服務的本機連接埠，不會停止 XAMPP。
$env:MYSQL_PORT = '1'
$env:MYSQL_CONNECT_TIMEOUT = '1'
.\work\p2-venv\Scripts\python.exe -c "from wsgiref.simple_server import make_server; from config.wsgi import application; make_server('127.0.0.1',8002,application).serve_forever()"
```

DB 離線案例使用正式 Django WSGI application。Django `runserver` 啟動時的 migration preflight 會嘗試連線資料庫，因此離線案例改用 Python 標準函式庫 WSGI server 承載相同 `config.wsgi.application`；請求路由、middleware、CSRF 及 API 程式碼不變。

## 未解決事項與停止點

- T10 真行情 provider 的 timeout／授權錯誤／恢復、T12 多請求共享上游刷新控制、T14 重啟／重新部署持久性均未驗證；P3 延遲 UI race 不等同共享 lease 壓力測試。
- P3 顯示的是 DemoProvider 固定示範資料；未接盤後 CSV、授權即時來源、行情同步或真實市場完整主檔。
- 本機仍使用 MariaDB 10.4.32（不是 MySQL 8.4）及 Django 4.2.30；該 Django 版本已停止安全支援。正式部署前要先升級資料庫／框架並重跑檢查。
- 整體產品尚未完整驗證。本次完成 P3 後停止，沒有開始 P4、P5 或 P6。

## 交付包與雜湊

- 交付包：`outputs\台股行情與交易成本網站_P3_前端交付_2026-10-11.zip`，包含 62 個專案檔案，含程式、migration、測試、規格及審查紀錄。
- 同目錄提供逐檔 `SHA256SUMS.txt` 及 ZIP `.sha256` sidecar；逐一核對 62 個來源檔案、ZIP hash 與 Desktop 日期資料夾三份副本，全部相符。
- ZIP 排除 `.env`、venv、`work/`、`outputs/`、資料庫檔案、bytecode 與測試快取；封裝內容檢查通過。
- 封存後再核對 `market/services/calculator.py` 的 SHA-256 與核准 P1 版本相同，未改動計算核心。

# P2 外部審查修正與重新驗證追記

日期：2026-10-11（Asia/Taipei）

## 結論

外部審查的 P2_REVIEW.md 指出 F01（未知股票的業務 404 被 middleware 改寫）及 F02（測試入口未防止應用與測試資料庫同名）。本次已修正兩項問題，保留既有測試，新增回歸測試並完成本機覆核與 XAMPP MariaDB 整合回歸。修正包已重新打包，等待外部複審；此狀態是 P2 階段的歷史快照，後續已收到 P2_REVIEW_APPROVAL 並獲准開始 P3。

「計算核心已驗證」與「整體網站功能已驗證」分開記錄：P1 計算核心維持已驗證；P2 API／MariaDB 修正後通過本機驗收；整體網站仍未驗證，P3 UI、真實行情及部署均未完成。

## 修正內容

- `market/middleware.py` 現在保留既有 JSON error envelope 的 code、message、field_errors；只將未處理路由 404 包成 `NOT_FOUND`。quote/history 的未知股票保持 `INSTRUMENT_NOT_FOUND`。
- 新增 `config/test_database_guard.py`，共用驗證實際 Django `DATABASES["default"].NAME` 與 `TEST.NAME`、`MYSQL_TEST_ALLOW_DROP=YES` 及 `test_` 命名政策。資料庫名稱去除首尾空白並以不區分大小寫方式比較；空設定、非 disposable 名稱或同名設定皆 fail closed。
- `manage.py test` 在執行 Django runner 前檢查；`project_database` fixture 在 `close`、連線、查詢版本或 `setup_databases` 前檢查。
- 新增 HTTP 404/error-envelope 回歸案例，以及以 mock 攔截 runner、連線及 setup 的同名資料庫安全案例。未為負向測試建立或刪除應用資料庫。
- 未修改 `market/services/calculator.py`、CSRF 設定、migration 或其他資料庫 schema。

## 實際環境與命令結果

環境：Python 3.12.14、Django 4.2.30、mysqlclient 2.3.0、pytest 9.1.1、python-dotenv 1.2.4；實際資料庫為 XAMPP MariaDB 10.4.32。所有 MariaDB 驗收均使用現有 `stock_site` 作應用 schema 與獨立 `test_stock_site_disposable` 作測試 schema。

| 實際命令／檢查 | 結果 |
|---|---|
| `work\p2-venv\Scripts\python.exe -m pytest -q -p no:cacheprovider`（未啟用 DB 整合） | **72 passed, 4 skipped**；4 個 skip 是需 MariaDB 的整合案例，稍後已在真 DB 完整執行 |
| `work\p2-venv\Scripts\python.exe C:\Users\abcd2\AppData\Local\Temp\verify_p2_review.py C:\Users\abcd2\Documents\Codex\2026-10-11\project-plan-md-14-p0-api` | **5/5 通過**；quotes/history 未知股票、深層 JSON client error、manage.py 同名防護、pytest fixture 同名防護 |
| 設定 `MYSQL_DATABASE=stock_site`、`MYSQL_TEST_DATABASE=test_stock_site_disposable`、`MYSQL_TEST_ALLOW_DROP=YES`、`RUN_MYSQL_INTEGRATION=YES` 及本機 XAMPP 連線後，執行 `work\p2-venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` | **76 passed, 0 skipped in 2.15s**；測試 schema 僅由 Django 測試 runner 建立並在結束後移除 |
| `work\p2-venv\Scripts\python.exe manage.py check --database default` | System check identified no issues |
| `work\p2-venv\Scripts\python.exe manage.py makemigrations --check --dry-run` | No changes detected |
| `manage.py showmigrations`；`manage.py migrate --plan` | contenttypes 兩個 migration 與 market.0001 均為 `[X]`；No planned migration operations |
| `work\p2-venv\Scripts\python.exe -m pip check` | No broken requirements found |
| `API_SMOKE_DATABASE=available`、XAMPP `MYSQL_PORT=3306` 執行 `review_checks\api_smoke.py` | healthz、readyz、instruments、quote、history、CSRF calculate 均成功；示範報價來源為 DemoProvider，history 為空 |
| `API_SMOKE_DATABASE=unavailable`、`MYSQL_PORT=1` 執行 `review_checks\api_smoke.py` | healthz 200、readyz 503、instruments 503、calculate 200；XAMPP 服務未停止 |

完整整合測試前的唯讀核對：`SELECT VERSION()` 回報 10.4.32-MariaDB；只有 `stock_site` 存在，`test_stock_site_disposable` 不存在；應用資料為 4 Instruments、4 筆 DemoProvider/demo QuoteCache、0 DailyPrice。測試後同樣只看到 `stock_site`，且 4／4／0 筆資料仍在，測試 schema 已清除。

真 DB 測試所用 PowerShell 設定為 `MYSQL_DATABASE=stock_site`、`MYSQL_USER=root`、`MYSQL_HOST=127.0.0.1`、`MYSQL_PORT=3306`、`MYSQL_TEST_DATABASE=test_stock_site_disposable`、`MYSQL_TEST_ALLOW_DROP=YES`、`RUN_MYSQL_INTEGRATION=YES`。本機 XAMPP 密碼未寫入本文件或交付包；本次專案根目錄沒有 `.env`。

## 修改檔案及交付狀態

本次修改：`config/test_database_guard.py`、`manage.py`、`market/middleware.py`、`tests/test_api.py`、`tests/test_database_safety.py`、`tests/test_mysql_integration.py`、`docs/api_contract.md`、`README.md`、`TASKS.md`、`REVIEW.md`。`manage.py` 保留首行 `# 主程式`。

修正包位於 `outputs\台股行情與交易成本網站_P2_修正_Django_XAMPP_API`，ZIP 與 SHA-256 sidecar 位於專案 `outputs` 及 `C:\Users\abcd2\Desktop\codex生成\2026-10-11`；套件內容、manifest 與兩份副本在封裝後以 SHA-256 逐檔驗證。交付不含 `.env`、venv、bytecode 或資料庫檔案。

尚未完成／未驗證：外部複審核准尚未收到；T10 真行情上游故障與恢復、T12 共享刷新併發、T14 重啟／部署持久性、T15 UI／瀏覽器均未驗證；整體網站功能尚未驗證。Django 4.2.30 已停止安全支援，本機 XAMPP 相容例外不可直接視為部署設定。P2 修正完成即停止，沒有開始 P3。

---

# P2 階段審查紀錄

日期：2026-10-11（Asia/Taipei）  
範圍：沿用已核准的 P1 計算核心，只執行 P2 Django、現有 XAMPP 資料庫、JSON API 與 DemoProvider。以下為本機實測結果；其後的 P1、P0 歷史全文保留。

## 1. 結論與資料庫版本調整

P2 核心範圍已在使用者現有 XAMPP 服務上完成驗證。使用者指示「直接接入現有 XAMPP 資料庫即可，無須強制照計畫執行」，因此採用實際服務版本，而不是把 MySQL 8.4 當成阻擋條件。

本機 XAMPP 回報 MariaDB 10.4.32。Django 5.2 對此版本拒絕連線；切換至支援 MariaDB 10.4 的 Django 4.2.30 後，system check、migration、ORM 與 API 驗收通過。這項調整只為本機 P2 相容性。Django 官方文件說明 Django 4.2 支援 MariaDB 10.4 以上及 Python 3.12（4.2.8 起），但其安全支援已於 2026 年 4 月結束。P2 結果不是 MySQL 8.4 驗收，也不應直接部署到公開服務。正式部署前須升級資料庫和 Django，重跑整套驗收。參考 [Django 4.2 資料庫支援](https://docs.djangoproject.com/en/4.2/ref/databases/)、[Django 4.2.8 發行說明](https://docs.djangoproject.com/en/4.2/releases/4.2.8/)及 [Django 5.2 發行說明](https://docs.djangoproject.com/en/5.2/releases/5.2/)。

本次先確認沒有既有 stock_site 專案 schema，再於 XAMPP 服務中建立新的專用 stock_site。沒有刪除、覆蓋或變更其他 schema。測試只建立 test_stock_site_disposable，並在整合測試結束時移除。

## 2. 完成內容與修改檔案

- 新增 Django 入口 manage.py，首行為 # 主程式；新增 config/settings.py、urls.py、asgi.py、wsgi.py。
- 新增 Django market app、Instrument／DailyPrice／QuoteCache／RefreshState models、0001_initial migration。
- 新增 JSON API、CSRF token 端點、限速／body 限制 middleware、資料查詢及資料庫健康檢查。
- 沿用既有 market/services/calculator.py；未修改 P1 算法。
- 新增 market/services/quotes.py 原子更新政策及 market/providers/demo.py 固定示範資料。
- 新增 load_demo 管理命令；只明確呼叫才載入，不在啟動或 migration 時灌入。
- 新增／更新 tests/test_api.py、tests/test_mysql_integration.py、tests/conftest.py；保留既有 P1 計算測試及契約範例測試。
- 新增 review_checks/api_smoke.py，檢查 MariaDB 正常與連線失敗時的 API 行為。
- 更新 requirements.txt、requirements-test.txt、.env.example、.gitignore。
- 新增 README.md，更新 docs/architecture.md、docs/data_model.md、docs/api_contract.md、docs/acceptance_cases.md、TASKS.md、REVIEW.md。
- 保留 PROJECT_PLAN.md、P1_REVIEW_APPROVAL.md、P2_HANDOFF.md 與 P0/P1 審查紀錄。

## 3. XAMPP migration 與資料保護結果

實際連線：XAMPP MariaDB 10.4.32，127.0.0.1:3306。套用 migration 後查得：

- market_instrument：4 筆
- market_quotecache：4 筆
- market_dailyprice：0 筆
- test_stock_site_disposable：整合測試結束後不存在
- stock_site 資料表：django_content_type、django_migrations、market_dailyprice、market_instrument、market_quotecache、market_refreshstate
- contenttypes.0001_initial、contenttypes.0002_remove_content_type_name、market.0001_initial 均已套用

四筆報價均來自 DemoProvider，data_mode=demo，無交易日期、成交時間或假造日歷史。資料庫中的 root 空密碼只於本機執行期環境使用；沒有寫入任何交付檔，也沒有建立 .env 交付。

## 4. 實際依賴版本

Python 3.12.14；XAMPP MariaDB 10.4.32；Django 4.2.30；mysqlclient 2.3.0；pytest 9.1.1；python-dotenv 1.2.4。

隔離環境 pip freeze：

    asgiref==3.12.1
    colorama==0.4.6
    Django==4.2.30
    iniconfig==2.3.1
    mysqlclient==2.3.0
    packaging==26.3
    pluggy==1.6.0
    Pygments==2.21.0
    pytest==9.1.1
    python-dotenv==1.2.4
    sqlparse==0.6.0
    tzdata==2026.5

## 5. 實際執行命令與結果

1. XAMPP 整合全回歸：

       設定 RUN_MYSQL_INTEGRATION=YES
       設定 MYSQL_DATABASE=stock_site
       設定 MYSQL_TEST_DATABASE=test_stock_site_disposable
       設定 MYSQL_TEST_ALLOW_DROP=YES
       使用 root／本機 XAMPP 連線執行 work/p2-venv/Scripts/python.exe -m pytest -q

   結果：69 passed in 2.28s。整合測試建立並刪除 test_stock_site_disposable，不使用 stock_site 當測試資料庫。

2. 未啟用整合 DB 開關執行 work/p2-venv/Scripts/python.exe -m pytest -q：65 passed, 4 skipped。四項 skip 是明確標記的 MySQL/MariaDB 專用測試。

3. 設定 MYSQL_DATABASE=stock_site、XAMPP root、本機 127.0.0.1:3306，執行 manage.py check --database default：System check identified no issues。

4. 同一環境執行 manage.py makemigrations --check --dry-run：No changes detected。

5. 執行 manage.py migrate --noinput：contenttypes 與 market migration 建立成功；後續再執行為 No migrations to apply。manage.py showmigrations 顯示三個 migration 均為 [X]。

6. 執行隔離環境 pip check：No broken requirements found。

7. 執行 review_checks/independent_audit.py：PASS，700 組獨立財務案例、100 組預算枚舉、12 組價格級距檢查。

8. 執行 review_checks/api_smoke.py，MYSQL_PORT=3306、API_SMOKE_DATABASE=available：search、quote、history、healthz、readyz、帶 CSRF calculate 均回 200；2330 報價標示 DemoProvider/demo，history 為空，calculate buy_total=100143.00。

9. XAMPP 不停止，以 MYSQL_PORT=1、API_SMOKE_DATABASE=unavailable 模擬資料庫連線拒絕再執行同一 smoke：healthz 200、readyz 503、instruments 503、有效 CSRF 的 calculate 200。命令輸出有兩行預期的 Service Unavailable 記錄，測試退出碼為 0。

10. 以 MySQL client 唯讀查詢 SELECT VERSION()、schema、資料表及筆數：版本為 10.4.32-MariaDB；僅列出 stock_site，4／4／0 筆；測試 schema 不存在。

## 6. P2 API／資料庫驗收

- Search、quote、history、calculate、csrf、healthz、readyz 均已實際執行。
- 測試驗證有效 CSRF 成功、缺 token 回 403、JSON number／非法 JSON／Content-Type／方法／body 大小錯誤、query 長度、限速和 Retry-After。
- MariaDB 整合測試驗證 migration、唯一限制、NULL、0050 前導零、日期與歷史順序、Demo 載入冪等、非示範快取保留，以及舊回應不覆蓋最新快取。
- calculate 路徑不查 DB、不保存試算；XAMPP 正常和連線拒絕兩種情況都由受 CSRF 檢查的 client 實測成功。
- DemoProvider 是固定本機 fixture，沒有任何真行情網路請求。未以 demo 冒充真實資料。

## 7. 產品狀態與未解決事項

「計算核心已驗證」不等於「整體功能已驗證」。R03–R06 計算核心已驗證，API adapter／資料庫已驗證其 P2 接線；因 P3 UI 未做，整體需求仍未驗證。R07 的 Django／MariaDB API 及資料庫範圍已驗證，整體網站／部署仍未完成。詳見 TASKS.md 與 docs/acceptance_cases.md。

未解決或未執行：

- Django 4.2.30 已停止安全支援。正式對外部署前，需升級 MariaDB 和 Django，再重跑 check、migration、pytest 與 API 驗收。
- 未使用 MySQL 8.4；本報告只聲稱本機 XAMPP MariaDB 10.4.32 驗證。
- T10 真實行情上游故障與恢復未驗；P2 沒有真實 provider。
- T12 多請求刷新共享鎖壓力測試未驗；P2 沒有上游同步服務。
- T14 重啟／重新部署後持久性未驗。
- T15 完整 UI／瀏覽器／手機寬度未驗，P3 未開始。
- 程序內 rate-limit 不跨 worker 共用；後續公開部署前需評估共享限流。
- .env.example 僅含佔位值；未交付使用者實際密碼或本機 .env。

P2 已按使用者指定的 XAMPP 範圍完成。本階段到此停止，沒有開始 P3。

---


## 8. P2 交付副本與檔案比對

- 專案輸出目錄：C:\Users\abcd2\Documents\Codex\2026-10-11\project-plan-md-14-p0-api\outputs\台股行情與交易成本網站_P2_Django_XAMPP_API
- 使用者桌面日期目錄：C:\Users\abcd2\Desktop\codex生成\2026-10-11\台股行情與交易成本網站_P2_Django_XAMPP_API
- ZIP 交付檔分別放在專案 outputs 與桌面日期目錄；內含 47 個程式／文件／migration 檔及 SHA256SUMS.txt。
- 每個檔案以 SHA-256 對照專案來源、outputs 副本、桌面副本及 ZIP 內檔案；交付時逐檔比對通過。SHA256SUMS.txt 列出全部 47 個 payload 檔案，不包含 manifest 自己。ZIP 整體雜湊記錄在目錄旁的 SHA-256 sidecar。
- 不包含 .env、venv、pytest 快取、work 暫存或任何資料庫檔案。
- P2 交付後停止，沒有建立 P3 UI。

# P1 外部複核追記

日期：2026-10-11（Asia/Taipei）。原 P1 與 P0 紀錄完整保留於下方。

本次審查重跑原版 56 項 pytest 測試通過，另以整數分／Fraction 獨立驗證 700 組財務案例、100 組預算枚舉與 12 組價格級距。發現 API 範例與 P1 折數欄位不一致，已同步 `PROJECT_PLAN.md`、`docs/api_contract.md`，新增 `tests/test_api_contract_examples.py`；計算模組及原測試未改動。

審查修正版：Python 3.12.14、pytest 9.1.1，`python -m pytest` → **57 passed in 0.07s**。原紀錄迭代敘述內的「最終55項」與原版實際56項不一致；當前結果以本追記及 `P1_REVIEW_APPROVAL.md` 為準。

結論：P1 計算核心合格，文件不一致已修正；批准開始 P2，按 `P2_HANDOFF.md` 執行。P2 尚未實作或驗證。

---

# P1 階段審查紀錄

日期：2026-10-11（Asia/Taipei）  
範圍：承接 P0，只完成純 Python 計算核心、規則文件與測試；沒有開始 P2。

## 1. 完成內容

- 新增 `docs/calculation_rules.md`，固定 Decimal context、輸入／搜尋 guardrails、費用／稅額規則、合法價格級距、空值行為與穩定錯誤碼；明確註明專案上限不是交易所或券商限制。
- 新增純 Python `market.services.calculator.calculate()`；無 Django、資料庫、網路或密鑰依賴。
- 新增 Python 3.12.14 測試 venv（放在 `work/`），以固定版本 pytest 執行；依賴完整記錄於 `requirements-test.txt`。
- 同步 `docs/api_contract.md`、`docs/acceptance_cases.md`，保留 P0 紀錄。R03–R06 的計算核心已驗證；整體產品功能仍未驗證。
- T10–T15 維持未執行，沒有新增測試冒充行情、MySQL、UI 或部署驗收。

## 2. 修改檔案

- 新增：`.python-version`、`.gitignore`、`requirements-test.txt`、`pytest.ini`。
- 新增：`market/__init__.py`、`market/services/__init__.py`、`market/services/calculator.py`。
- 新增：`tests/test_calculator.py`。
- 新增：`docs/calculation_rules.md`。
- 更新：`docs/api_contract.md`、`docs/acceptance_cases.md`、`TASKS.md`、`REVIEW.md`。
- 保留：P0 的架構、模型、資料來源文件與 PROJECT_PLAN.md；沒有 Python 啟動入口，因此沒有 manage.py 或 `# 主程式` 標記。
- 桌面交付副本：`C:\Users\abcd2\Desktop\codex生成\2026-10-11\台股行情與交易成本網站_P1_計算核心`；17 個交付檔案逐檔 SHA-256 比對通過。

## 3. 實際執行命令與結果

1. `C:\Users\abcd2\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe --version` → Python 3.12.14。
2. `$py = 'C:\Users\abcd2\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'; & $py -m venv 'work\p1-venv'` → 建立隔離測試環境。
3. `& 'work\p1-venv\Scripts\python.exe' -m pip install --disable-pip-version-check pytest` → 安裝 pytest 9.1.1。
4. `work\p1-venv\Scripts\python.exe -m pip freeze` →

   ```text
   colorama==0.4.6
   iniconfig==2.3.1
   packaging==26.3
   pluggy==1.6.0
   Pygments==2.21.0
   pytest==9.1.1
   ```

5. `& 'work\p1-venv\Scripts\python.exe' -m pytest` → 最終 **56 passed in 0.17s**（Python 3.12.14、pytest 9.1.1）。
6. 測試迭代中先發現測試請求 builder 在預算模式仍帶入股數欄位，及獨立價格列舉漏掉級距起點；修正後又發現 3 個預算輸入案例使用了互斥模式。修正測試 fixture／oracle 後重跑全套，最終 55 項全數通過；計算契約本身維持「模式互斥」規則。
7. `requirements-test.txt` 與隔離環境 `pip freeze` 比對通過；3 個 API JSON 區塊均可解析；`REVIEW.md` 同時保留 P0、P1 紀錄。結果：`DOC_ENV_CHECK=PASS pinned_packages=6 valid_api_json=3`。

未執行 Django、MySQL、HTTP API、行情網路、瀏覽器或部署檢查；P1 範圍不包含這些元件。

## 4. 計算核心行為

- `calculate(mapping)` 僅接受 JSON-like mapping；金額、價格、費率、折數及預算必須是一般十進位字串；股數必須是非 bool JSON 整數。未知欄位或模式衝突會以 `CalculationError` 的穩定 `code` 拒絕。
- 買賣費率採基礎率乘 `discount / 10`；費用 ROUND_HALF_UP 到整元後套最低費；賣出稅 ROUND_DOWN 到整元。
- 買進總支出和預算試算共用完整成本計算。預算搜尋二分比較每次完整買進成本；整股達 10,000,000 後會檢查下一個整股單，仍買得起就回 `QUANTITY_LIMIT_EXCEEDED`。
- 損益兩平以未量化的買進總支出／股數向上取合法級距，逐候選重算賣出手續費和稅，不假設淨收入單調；搜尋耗盡回 `SEARCH_LIMIT_EXCEEDED`。
- 回應金額字串量化兩位、每股成本及報酬率四位，量化 ROUND_HALF_UP；0 股與無賣價按規格回 null 欄位，不收最低費、不做除零。
- 所有主計算入口使用 `localcontext()`、precision 34，不改變呼叫者的 Decimal 全域 context。

## 5. 驗收結果與需求狀態

- T01–T09 計算部分及補充案例已通過 pytest（56 passed）；包括標準金額、最低費、零手續費仍扣稅、整股／零股校驗、預算最大量、價格邊界、null、折數、輸入上下限、欄位名稱型別、ROUND_HALF_UP／ROUND_DOWN 邊界、0 股輸出、預算超股數上限、兩平搜尋耗盡、全域 context 隔離及獨立枚舉。
- `TASKS.md` 將 R03–R06 標為「計算核心已驗證、整體功能進行中」；R09 的手動價格計算核心也已驗證，但整體仍進行中。R01、R02、R07、R08 未開始；R10 進行中。
- T10–T15 仍為未執行。所有 HTTP/API、行情、資料庫、前端與部署功能尚未驗證。

## 6. 未解決事項與下一階段

- P1 的計算規則及核心已交付；P2 才建立 Django API、MySQL models/migration 與 DemoProvider。這些尚未執行。
- `requirements-test.txt` 固定 P1 的實際測試依賴；其他新環境需有 Python 3.12.14 並執行 `python -m pip install -r requirements-test.txt`。本機系統 PATH 原先沒有 `python`／`py`，此次使用 Codex 隨附 Python 3.12.14 建立 `work/p1-venv`。
- API adapter 日後需將 `CalculationError.code/message/field` 映射為 HTTP 400 與 `field_errors`；P1 尚無 HTTP 層。
- 本階段沒有建立任何啟動入口、密鑰、DB 設定或外部服務。

---

# P0 階段審查紀錄

日期：2026-10-11（Asia/Taipei）  
範圍：只完成 P0 規格固定；未開始 P1 計算核心或完整網站。

## 1. 完成內容與需求

- 完成 P0 規格交付：架構、資料流、MySQL 資料模型、API 契約、資料來源及 T01–T15 驗收案例。
- 已依總指令把桌面提供的計畫複製到專案根目錄 `PROJECT_PLAN.md`。
- TASKS.md 已逐項追蹤 R01–R10；所有產品需求仍標示「未開始」，因為文件規格不等於功能實作或驗證。
- P0 沒有建立 Python 檔案、Django 專案、migration、前端、測試程式或雲端資源。未建立啟動入口，所以目前沒有 Python 檔可加 `# 主程式`；未來建立 `manage.py` 時必須照規格標記。

## 2. 修改檔案

- `PROJECT_PLAN.md`：計畫原檔副本。
- `TASKS.md`：P0 交付狀態、R01–R10 追蹤及後續階段。
- `REVIEW.md`：本階段審查與檢查證據。
- `docs/architecture.md`：元件責任、資料流、部署與程式邊界。
- `docs/data_model.md`：四個 MySQL 模型、欄位責任、唯一約束與待定細節。
- `docs/api_contract.md`：端點、JSON 型別、試算欄位、回應及錯誤狀態。
- `docs/acceptance_cases.md`：T01–T15 的輸入、預期結果及驗收方法。
- `docs/data_sources.md`：指定盤後 CSV、授權參照、Provider 欄位及 P4 查核清單。

## 3. 實際執行的檢查與結果

1. `Get-Location; Get-ChildItem -Force`：工作區原先只有 `outputs/`、`work/`，沒有既有程式、規格或任務文件。
2. `Get-Content -Raw -LiteralPath 'C:\Users\abcd2\Desktop\PROJECT_PLAN.md'`，並分段讀取全文：已讀完 17 節；特別依第 14 節只執行 P0，沒有執行第 15 節後續階段。
3. `Copy-Item -LiteralPath 'C:\Users\abcd2\Desktop\PROJECT_PLAN.md' -Destination 'PROJECT_PLAN.md' -Force`：成功。SHA-256 與來源相同。
4. PowerShell 文件檢查：使用 `Test-Path`、`Get-Item.Length` 確認 8 個預期檔案存在且非空；以 `Get-FileHash -Algorithm SHA256` 比對計畫副本；用 `[regex]::Matches` 擷取 `docs/api_contract.md` 的 JSON 區塊並以 `ConvertFrom-Json` 解析；掃描 TASKS.md 的 R01–R10 與驗收文件的 T01–T15。最終結果：`FINAL_DOC_CHECK=PASS`，3 個 JSON 範例均可解析。
5. Decimal 十進位覆算（非應用程式測試）：使用 PowerShell `[decimal]::Round`（`MidpointRounding.AwayFromZero`）及 `[decimal]::Floor` 計算費用、稅額和報酬率：
   - T01：買手續費 143、買總額 100143、賣手續費 157、稅 330、淨收入 109513、淨利 9370；報酬率 `9370 / 100143 × 100` 四捨五入至 4 位為 9.3566%。計畫所列損益兩平候選 100.5 元淨利 −87、101 元淨利 410。
   - T02：買總額 120；前一合法價格 139.5 元的淨收入 119.5；140 元淨收入 120，因此預期兩平價 140。
   - T06：998 股總成本 99942；999 股總成本 100042，超出 100000 預算。
   - 初次檢查 API 範例報酬率時發現範例值有誤，已修正為 9.3566%；後續完整文件檢查重新執行通過。
6. 未執行 pytest、Django check、MySQL、瀏覽器或真實 CSV 連線檢查：工作區尚無程式、依賴或資料庫；這些不是 P0 文件檢查項目。不能據此宣稱任何產品需求通過。

## 4. 數值驗收結果

上列 T01、T02、T06 僅以 Decimal 公式獨立覆算，符合 PROJECT_PLAN.md 預期。其餘 T03–T15 是已整理的未執行驗收案例。使用者操作、API、算法、MySQL、行情來源、響應式介面與雲端部署均尚未驗證。

## 5. 資料如何流動、核心責任

目前沒有執行中的資料流或核心函數。未來搜尋／行情由瀏覽器呼叫 Django，Django 讀取 MySQL 快取；需要更新時由 QuoteProvider 在取得短期刷新租約後讀取來源，再保存行情與狀態。試算請求由 View 驗證後交給獨立的 `market.services.calculator`，以 Decimal 計算買進費用、賣出淨額、預算最大股數及第一個合法損益兩平價格；回應以十進位字串傳至前端，由前端格式化顯示。手動輸入價格不依賴行情或資料庫。

## 6. 尚未解決／待後續決定

- P2：股票主檔首次載入、搜尋比對／排序與下市代碼保留方式未定。
- P2：請求 body、價格、股數、預算、報酬率計算精度及損益兩平候選數的數值上限未定。
- P2：API 空查詢處理、rate-limit 的範圍與窗口、錯誤狀態細節未定。
- P2：`volume_unit` 保存方式、欄位長度、NULL 與刪除策略、`QuoteCache` 狀態 enum 和舊值更新原子性需定案。
- P4：CSV 當前欄名、編碼、數字／日期格式、成交量單位與資料集授權尚未重新查證；P0 沒有對來源連線。
- 即時行情對外展示權限、服務額度與部署資源仍未確認。首版預設只用有明確授權的盤後資料；本輪未接入即時 API。
- P1：`return_percent` 的輸出量化規則仍待定；四位小數僅是 API 範例呈示。

## 7. 下一階段需要的設定

P1 只需建立 Python 3.12 的純計算與測試環境；不需要行情金鑰或雲端帳號，也不需要連線資料庫。使用固定費率／最低費用設定，按 acceptance_cases.md 測試。任何 Python 啟動入口（如未來建立 `manage.py`）都須包含註解 `# 主程式`。本次沒有取得或輸出任何密鑰。

## 8. 已知限制

目前交付只證明規格文件存在、彼此含有預期章節／編號、JSON 範例格式正確及部分計畫數值可覆算。它不證明行情來源目前可連、資料庫模型可遷移、算法已實作、介面符合尺寸、應用可部署或服務可用。

## 9. 日期資料夾副本

依交付偏好，8 個 Markdown 文件另存於 `C:\Users\abcd2\Desktop\codex生成\2026-10-11\台股行情與交易成本網站_P0_規格`，保留 `docs/` 子目錄。建立日期資料夾時取得了對應的檔案系統權限；工作區內的檔案仍是專案版本。


# V3 2026-11-20 程序歸屬安全審查

已實際重現並修復舊Stop-OwnedService未歸屬仍誤停的缺陷；沒有用8125做停止測試。新增命令樹／listener完整預檢、PID重用、worker去重及stop-plan只讀CLI。隔離dummy程序實際啟停驗證Windows venv父子程序；原8125網站與新聞worker只讀驗證正常、未重啟、正式DB未改。初輪真實程序測試因已退出Process handle仍存在而失敗，修正HasExited後通過；保存失敗與最終log，詳見 docs/v3/V3_PROCESS_OWNERSHIP_REPORT.md。先前紀錄的該安全待辦已解除，完整模型治理與排程尚未完成。



## 2026-11-21 P6 Fugle 真實行情補充驗收

8125 已恢復 Fugle 真實來源，明確標示 MySQL 唯讀驗收；未發布 V3 模型。雙 Python 各 585 passed / 51 skipped / 10 warnings；真實瀏覽器 API 錯誤 0，1440/390/320 無水平溢出。休市日取得 2330 上個交易日 13:30 收盤價 2000 TWD。歷史／新聞保留舊時間，不假稱重新同步。正式背景寫入範圍待確認，整體 P6 尚未完成。詳見 [docs/v3/V3_FUGLE_SOURCE_ACCEPTANCE_REPORT.md](docs/v3/V3_FUGLE_SOURCE_ACCEPTANCE_REPORT.md)。


## 2026-11-21 3／5 日精確成本標籤增量

沿用共同股東權益與精確費稅路徑，新版短期標籤與原比例費用模型分開版本；未成熟、缺資料或無法確認成交均不列績效。新增 20 案；Python 3.12／3.10 完整測試各 605 passed、51 skipped、10 warnings。未修改正式 MySQL、未訓練或發布模型。真實完整公司行動／基準資料與前瞻到期結算仍未完成，整體 V3／P6 繼續 IN_PROGRESS。規格：V3_SHORT_LABEL_CONTRACT.md（docs/v3/）。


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


## 2026-11-21 模型作業啟用前的排程時序差異

已核對 research_shadow.py 固定 20:00 訊號／五分鐘推論窗口，而 official_daily 現為 20:30；模型作業啟用前須先安排資料與有限重試窗口在訊號之前。不得回填可得時間或以成功退出碼宣稱完整作業鏈通過。詳見 docs/v3/V3_AUTOMATION_TIMING_FINDING.md。此項下一輪優先實作，整體 goal 保持 active。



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


## 2026-11-22 21:47 2330 真實資料接入與首次訓練入口驗收

新增官方 CSV 2330 1,182 筆，2022～26 各 246／238／242／243／213；TEJ 15 份 XLSX 全找到，隔離寫入 1,427 筆日K及 56,703 個原單位指標值（不是獨立樣本）。月營收70期、法人／融資融券各1427期；財報23期與資本形成11事件日期保留證據，未冒稱語義／完整性已通過。重跑新增0。2023/12/08 官方下載有DNS缺日，另有Fugle，不混冒來源。

實跑 1,183 個歷史訊號，合格 PIT feature=0；3／5 日首次資料集 blocked_data、合格樣本各0、fit/OOS皆未執行。另抽核兩日兩週期缺交易限制、完整ActionCoverage與含息基準端點；11/20訊號兩週期pending_maturity。未初始化空label archive，已持久化ready/pending/blocked各0；診斷結果與archive筆數分開。保留原成本、目標、切分及research_only。

下一優先是帶證據的歷史as-of重建契約接線，並非再下載相同資料。正式MySQL readonly=1／29表總數一致；8125 Fugle實價HTTP200，原始15 XLSX與9 TEJ CSV SHA未變。未操作使用者下載程序，未訓練／發布新模型。完整證據與限制：`docs/v3/TSMC_2330_FIRST_TRAINING_ACCEPTANCE.md`、`work/v3-2330-actual-training-preflight-20261122.json`。


最終驗證：Python 3.12.14 全套 941 passed、52 skipped、10 warnings（203.23 秒）；Python 3.10.11 上一快照全套940 passed、52 skipped，最後接線相關35 passed（不是最終全套941）。QA公開網路阻擋標記0，manage.py check=0 issues。正式MySQL仍readonly，fit/OOS=0；完整紀錄見 TSMC_2330_FIRST_TRAINING_ACCEPTANCE.md。


## 2026-11-23 00:32 2330三項接線完成與首次真實研究fit

A研究合格樣本3日0→1110、5日0→1106；B/C仍各0。已實際Logistic/Ridge fit；purge及5交易日embargo後訓練695/693、驗證183/181、校準40/38，2026歷史評估168/164。2026先前已曝光，非新盲測。價格歷史公開事實重建與2026真實取得時間分開，成交量時序未核實先排除；11筆資本變動及19筆股利經來源範圍審查，1179筆條件式成交狀態獨立衍生，原None證據未改寫。

兩模型Brier/LogLoss劣於頻率基準，沒有已證實預測優勢；research_only、servable=false，正式推薦關閉。332筆歷史結果已由8125 `/api/v3/experiments/2330/?horizon=3d` 或 `5d` HTTP200提供，未聲稱已製作圖形實驗室。Fugle行情HTTP200，MySQL session唯讀1、29表筆數不變，無migration。重跑fit=0／新增features與labels=0。Python3.12／3.10完整QA各982/982 passed、52 skipped（未跑正式MySQL寫入測試）。

詳見 `docs/v3/TSMC_2330_FIRST_REAL_FIT_VALIDATION.md`；逐筆2366列在 `work/v3-2330-qualification-after-20261122T161417/`；實際驗收 `work/v3-2330-firstfit-final-validation.json`。剩餘：2026-07-10／10-23日曆與缺價不一致、原始修訂vintage／完整執行證據／含息基準／獨立前瞻統計。既有0樣本與未fit記錄保留為歷史狀態，以上為目前最新結果。


## 2026-11-23 01:30 原始Logistic機率研究候選

已依校準交接建立2330 3日/5日raw_probability候選，基礎模型及校準器fit=0。包內原始機率與基準的2025、2026誤差數值重現，精確標籤end及5交易日embargo成員核對完成，與探索列間隔差異保留。相關72 passed。研究限定、servable=false、篩選未通過，不宣稱勝率提升。原17筆registry報告保留，新增2筆研究候選；Ridge連續目標及原報告不變。MySQL唯讀1且29表筆數不變，Fugle及新舊API實站HTTP200。詳見docs/v3/TSMC_2330_RAW_PROBABILITY_CANDIDATE.md，證據work\v3-2330-raw-candidate-20261123T012815。


## 2026-11-23 02:52 補充路線圖步驟1有限基準收尾

已完整逐節讀取補充路線圖2026-11-23.1（SHA b1e99f35763514052b134cc6a8def2d44112793d4759ab084056df3200b74261）。本輪實際執行 `work/v3_2330_baseline_acceptance.py` 兩次，最後exit=0；未fit、未修改模型或資料來源。第一次新驗收器曾把所有已知缺口一律排除，以及以未正規化UTC字串接成員資料；查明來源後修正驗收器，沒有改原結果迎合檢查。

**步驟1：DONE_VERIFIED，統計RESEARCH_ONLY。** 既有2366筆訊號／期限列唯一；合格A=1110/1106，訓練695/693、驗證183/181、真正校準40/38、已曝光2026歷史評估168/164。各層資格仍分開，B/C=0，predictive_edge_verified/servable=false。使用原逐筆資格、raw候選validation.json與registry，原API/新API全量結果逐筆與所指版本一致，原registry檔SHA前後不變。沒有再fit或開校準搜尋。

新增 `work/v3-2330-baseline-acceptance/qualification.csv`：symbol、signal、feature_asof、entry、label_end、label_mature_at（沿用現金標籤available_at，未證明券商款項交割）、分割成員、使用旗標、排除、purge原因、來源/特徵/標籤/模型版本與資格。比較表與資料manifest在同目錄acceptance.json，原模型/raw/訓練頻率/訓練動能同日期同標籤。

**差異處理：** 2023-12-08有42個特徵窗口列受官方收據缺日影響，這些未進A；8個持有窗口列使用完整Fugle來源結算路徑，保留來源與回補時間，不混接官方路徑，故可保留。2026-07-10涉及40個特徵窗口、8個持有窗口；10-23涉及38個特徵窗口、8個持有窗口，納入A皆0。上述窗口計數跨3/5期限且可重疊，不能相加當獨立股票日；原各1183分母保留。不猜休市、不補價。精確成員既有證據 `work/v3-2330-raw-candidate-20261123T012815/validation.json` 已覆核，未重跑校準比較。

**步驟2：IN_PROGRESS。** 已有研究結果API查閱；讀碼確認既有daily_prediction/shadow/governance/evaluate仍只允許先前prospective full-cash artifact。raw候選為evaluation_report，且absolute契約、價格限定的量缺值策略與full-cash/全量日量特徵不同，不能直接將其改名shadow或繞過guard。固定成本profile及tick版本目前僅核實至2026-11-20，不能默默套進未來持有期。下一項為最小版本化runtime/target接合及明確blocked/skip、歷史重播、既有job依賴接線；不解除原contract或正式發布門檻。自然20:00預測與首筆成熟結果仍PENDING_OBSERVATION。

**步驟3：尚未執行新fit。** 已先凍結有限實驗協議 `work/v3-2330-bounded-improvement-protocol.json`；C0原L2 .5/1、C1固定5/10，2023下半年/2024上下半年內部前推，真正label_end+5交易日embargo；C2無核准新增歷史特徵版本而BLOCKED_DATA，不新增抓取。判準、資料角色、相依區塊區間及最大組數已先記錄，2026不作選擇。待步驟2工程驗收即執行，不等待自然觀測成熟。

正式MySQL無寫入、migration、授權更動或新worker啟用；本輪僅本機研究只讀盤點、逐筆派生報告、API GET及協議封存。最近相關72 passed仍引用其原log，本輪沒有冒稱新全套回歸。主目標及補充步驟1→2→3持續執行中，不宣告P6或全部目標完成。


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


## 2026-11-23 10:31 P5長期研究作業接線

沿用既有long features/labels/Ridge，新增有界dry-run、train、evaluate分離管理命令；原門檻/126-252日契約、purging/embargo不變，manifest/索引身份/環境綁定及重跑不fit已驗證。Composite action adapter接入長期特徵與audit，避免coverage無事件。真實2330 v2候選1筆仍blocked，126/252成熟label0，四入口fit0/登錄0；來源及registry SHA未變。13HTTP200/Fugle保留，正式MySQL唯讀1/29表不變。最終雙Python各1033 passed、52 skipped、10 warnings。詳見docs/v3/V3_LONG_TRAINING_ORCHESTRATION_REPORT.md及work/v3-long-training-orchestration-evidence.json。使用者確認先只做2330、觀察室已找到；前端未再改，未擴股。P5真實資料BLOCKED_DATA/整體Goal IN_PROGRESS，並非短期fit退回0。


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


## 2026-11-23 20:37:33 台北｜PR#4 Windows真實資料驗收

main已含PR#3 merge 2816490；獨立分支不合併。修正第一方資產LF、合成時鐘／並發測試可攜性及只讀API／UI將手動事前紀錄錯稱自然的問題；金融演算法未改，原失敗日誌保留。
2330新逐筆A資格1148／1146、實際訓練695／693，驗證183／181、校準40／38，六段特徵與淨標籤逐筆語義SHA完全重現原模型；四C0/C1可載入。本輪真實fit0／新增模型0，不重評或擴增原2026測試集。
實際20:00之後由既有入口執行：新增1筆真實日線PIT快照、4筆C0/C1×3/5事前研究預測；模式=manual_existing_approved_job。來源截至2026-11-23T11:31:30.579740+00:00，快照建立2026-11-23T12:00:51.629208+00:00；四筆推論皆在真實20:00～20:05視窗。同參數重跑沿用原結果、快照及預測新增皆0；本輪fit仍0、模型新增0。原始SHA與model/target綁定已核對，metrics=null、成熟結果0。這是新前瞻觀測，與已曝光2026歷史評估分開；不是新盲測績效或正式買進建議。機器證據work/pr4-2000-acceptance.json。Windows自然任務仍因電池條件未獲驗證，不把手動執行稱自然觸發。
官方日線一次HTTP200，19:31:30台北真實取得11/23日K、2330收2030.00，既有普通股作業合法追加1087列；當前21官方日線21/21、衝突0。此為手動既有作業，非自然觸發，未提前保存20:00快照。
M1兩期限合格0、plan未凍結、來源權限未解除；長期v3特徵／成熟label／樣本0，TR及行動／PIT仍缺。電池放電與任務禁止電池啟動設定阻擋自然作業，未變更任務。
資料接線針對性56 passed；最終修正雙環境各32 passed／1 skipped；完整雙Python各1224/1224 passed、53 skipped、10 warnings；Django check皆0 issues，Node13+12套通過。53 skip為52 MySQL opt-in及1缺symlink權限，未當通過。正式MySQL read_only=1／29表不變、registry SHA不變、任務9定義不變；歸屬確認後唯讀重啟8125，Fugle真實收盤資料及4筆事前紀錄保留、錯誤自然標示已修。
詳見 docs/v3/V3_PR4_REAL_DATA_TRAINING_ACCEPTANCE_20261123.md；機器聚合 docs/v3/evidence/pr4-windows-real-data-20261123.json。research_only／servable=false，原Goal IN_PROGRESS。


## 2026-11-24 03:16｜M1分鐘來源接線檢查點

本輪真實HTTP200一次，TWSE2330一分K266根，01:59:57台北取得11/23盤後資料。共用minute scope成功、45/min原帳本seed不變；不記成daily。供應商原始留存條件尚未核實，所以只做已授權one-shot記憶體驗證、沒有留body／新來源研究列。真實PIT／成熟標籤／訓練樣本／fit／新模型皆0，不宣稱M1_MODEL_READY。新Guard預設拒絕，quote與日K、C0/C1、前端、MySQL唯讀與Windows定義保留。
雙Python各82針對性；完整1265／1265 passed、各53 skipped、10 warnings，Django check皆0 issues；原失敗日誌保留，無新增skip。詳見V3_M1_MINUTE_SOURCE_IMPLEMENTATION_ACCEPTANCE_20261124.md及evidence/m1-minute-source-unblock-20261124.json。原Goal IN_PROGRESS，剩留存證據、真實前瞻暖機／PIT、成熟label與凍結plan。

## 2026-11-27｜V3 P4 新聞及同樣本比較驗收

官方公告、指數、月營收與 FinMind 個股法人均取得真實 200 回應，2330 目前 1 則公告、5 筆新增指數、3 筆上一交易日法人淨股數與 1 筆月營收年增率。重跑法人、指數和月營收共 0 請求。四組使用同批成熟現金標籤、真實成本與查得到收據的時點特徵，隔離案例覆蓋晚到收據、外股回應、權限／限流、未成熟標籤、時間順序、相同樣本和不確定區間。

真實預檢 3／5 日各配對 0、fit 0。3 日缺可成交限制與股務覆蓋，5 日待到期，兩者都缺原訊號當時的公告與市場收盤資料。研究標記維持 `research_only`／`servable=false`。19:55 沿用原 TWSE 研究工作，加入本機法人 opt-in。9 項 Windows 定義與電源設定前後一致，模型登錄、日線特徵、前瞻預測及結算庫 SHA 相同。8125 及 MySQL 未對本機連線開放，本輪未啟動。

針對性測試雙環境各 100 通過，最後小幅收尾的相關回歸各 29 通過，Django check 都為 0 issues。前端隔離案例 13＋17 套通過。完整回歸首輪誤用網站唯讀配置，兩個既有隔離回補測試因此提前在唯讀入口擋下。保留原日誌，依專案 CI 以無正式資料庫及供應商憑證的獨立設定重跑。來源及限制詳見 `docs/v3/V3_P4_REPORT.md`，測試及採集收據索引見本機 `work/p4-news-20261127/`。

晚間實測與核准範圍見 `docs/v3/V3_M1_P4_LIVE_ACCEPTANCE_20261127.md`。Python 3.10、3.12 各 102 針對性、24 結算重建測試通過，Django check 各零問題。完整回歸重跑中止於既有 M1 長案例。11/27 官網日 K 當時連線失敗、23:50 補成功，原 20:00 預測 0。真實分鐘新增 798，暖機 10／10。新的單一 10:29:20 工作 Ready，電源與原九項任務定義未變。驗收保留跨年費用規則與研究限定。
