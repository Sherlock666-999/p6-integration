# V3.0 資料覆蓋率報告

## 2026-11-28｜2330 六個月凍結樣本可得性

50 個既有訊號逐筆對回官方日曆、61 個交易日原始日 K、持有窗口及條件式淨報酬標籤，並驗證 67 份 `IR0001` 原始 HTTP 收據。暖機區間 50／50 有現行已審股務覆蓋，其中 32 個窗口有至少一則匹配的已接入股利公告。台積電 2023 年 5 月公告佐證 2330 的歷史上市身分。完整訊號前可用特徵 0 筆，原訓練截點前可用標籤 0 筆。另有一筆後段歷史結算，合格樣本外配對 0 筆。證據與來源見 [逐筆複驗](V3_P5_2330_HISTORICAL_COHORT_AUDIT_20261128.md)。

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


## 2026-11-22 每週報告檢查

週報實際讀到 8,250 股價版本、15 筆 registry；本輪來源 archive SHA 均不變，新研究日 K／PIT 合格特徵／精確訓練樣本均 0。原範圍 2025-03-03～2026-11-20、1,969 檔不變。兩次舊單元測試意外連外回應只存臨時庫，不合併、不計歷史增量；修復後 guard 下無外網嘗試 marker。

3／5 日 observed label archive 仍未建立，已保存標籤數各 0；監控報告使用 missing_archive／counts=null，不把缺來源當零績效。來源版本列數不等於獨立事件、合格 PIT 或完整市場覆蓋。詳見 V3_WEEKLY_MONITOR_REPORT.md 及 `work/v3-weekly-final-safety-20261122.json`。

## 2026-11-22 03:42 最新核對

研究日 K 實查 8,250 根、1,969 檔，2025-03-03～2026-11-20；最新 FinMind／absolute／P6 步驟新增日 K 0，當日先前 42 根已含在總數。FinMind 2330 取得 1 列 2025-03-18 原始事件收據，6488 回空，未認證完整公司行動或 PIT。合格首次訓練特徵 0；3／5 日已保存 ready／pending／blocked 各 0／0／0。

獨立 absolute adapter 在 2330／6488、3／5 日共四個真實窗口實跑，不再要求基準，仍因限制／完整行動／原時點特徵缺漏 blocked；沒有寫入標籤。新四 Windows 維護工作已實際啟動，新增 journal 4 筆，實際訓練 0；不是成功成熟結算或 OOS 證據。詳見 [本輪完整狀態](V3_MINIMAL_UNLOCK_STATUS.md) 及 `work/v3-unlock-final-evidence-20261122.json`。

## 2026-11-22 03:15 最小來源查核更新

股票價格不變：8,250 根／1,969 檔，2025-03-03～2026-11-20。本輪日 K 新增 0、原訊號 PIT 合格特徵 0。新增為 6488／11-23 provisional 限制 1 筆（tradable=null），另有 2330／2025-03-18 FinMind 除息結果**原始收據**1 列，未認證 action ledger。6488 相同月查詢回零，不證明無其他行動。

TWSE 暫停 API 1 列／2026-11；TPEx history 366 列／2026 年，兩次實際 200，沒有 2025 覆蓋。四個歷史頁面另查，TWSE 表單起點早於 2025 但尚未完成指定查詢，TPEx 本工具 403；不以 OpenAPI 短範圍否定官方歷史存在。FinMind 限制／停復牌需額外會員且未呼叫受限端點；免費資料只作私人研究查核，未擴大下載或網站再散布。

兩期間已保存 ready／pending／blocked 均 0／0／0，合格資料集樣本 0，未首次精確訓練／獨立 OOS。P6 新 maintenance job 庫留 4 次實際嘗試，不是 4 個模型或樣本。詳見 V3_FINMIND_GAP_VERIFICATION.md／V3_P6_MAINTENANCE_REPORT.md。

## 2026-11-22 02:31 含息基準新增真實 evidence

股票日 K 仍 8,250 根／1,969 檔／2025-03-03～2026-11-20，本輪新增日 K 0、原訊號 PIT 特徵 0。新增的是 Fugle IR0001／2025-03-04 **271 根真實來源分鐘**所驗證的 **1 日**含息指數開收盤 evidence，另存在 v3-return-evidence.sqlite3，不計入股票日 K 或訓練樣本。取得時間 2026-11-22 02:24:14 台北，沒有歷史回填。

既有官方 TR 14 日 close-only 保留；新來源只適用 TWSE，6488 仍缺 TPEx 可比基準。2330 固定 3／5 日窗口已有入場日基準，期末 03-06／03-10 仍缺。股利端點實際 403，未繞過冷卻；交易限制、公司行動覆蓋及合格特徵仍缺，兩期間 ready／pending／blocked 標籤紀錄均 0／0／0、真實合格資料集樣本 0，未訓練或獨立 OOS。詳見 V3_FUGLE_TOTAL_RETURN_EVIDENCE_REPORT.md。

## 2026-11-22 實際研究 archive 更新（舊快照保留於下）

實掃 1,969 支股票／1,997 個股票來源群組，日 K 8,250 根，2025-03-03～2026-11-20。來源：既有 Fugle 快取 6,239、TWSE 官方 1,086、TPEx 官方 883、新 Fugle 原始日線 42。42 根為兩檔各一次真實 HTTP 200 回補 2025-03-03～03-31，各 21 根、預期日曆缺漏 0；非 fixture。

逐股缺漏／起訖／來源／實際 receipt／PIT／品質檢查明細見 work/v3-priority-data-audit-after-probe-20261122.json，回補前 8,208 根報告另存 v3-priority-data-audit-20261122.json。2330 既有快取 240 根、缺漏候選 2 日；6488 快取 241 根、候選 6 日，需另核對臨時休市／停牌。日 K 價格／OHLC 級距驗證失敗 0；不代表成交條件完整。

所有資料在各自原交易日 20:00 前的實際 receipt 合格數 0。不得把歷史日期誤當可得時間，也不能把新取得年度日曆回填到過去訊號。資料可供未來訊號使用，並非永遠無效。合格特徵與 observed labels archive 仍缺，3／5 日 ready 標籤及首次資料集真實合格樣本均 0；四個真實持有期窗口僅通價格接線，尚缺限制／公司行動／含息開盤等，沒有訓練或獨立 OOS。完整拆解見 [本輪紀錄](V3_REAL_DATA_CHAIN_UNBLOCK_REPORT.md)。

更新日期：2026-11-19（Asia/Taipei）

## 狀態：PARTIAL_SNAPSHOT

2026-11-19 對專案設定中的本機 MySQL 8.4.11（127.0.0.1:33308）僅執行聚合 SELECT；未執行 migration、寫入、更新、刪除或供應商抓取。以下是當時資料庫快照，不代表來源授權、point-in-time 可得時間或每支股票完整覆蓋。

| 資料 | 實際快照 | 解讀/限制 |
|---|---|---|
| 股票主檔 | 1,987 列，1,986 active：TWSE 普通股 1,088、TPEx 普通股 898；另 1 列 inactive | 主檔有近全市場股票，但不代表行情資料覆蓋相同 |
| 官方公司資料 | TWSE 1,099 筆、TPEx 898 筆，data_date 均為 2026-11-18 | TWSE 筆數大於本機 active 普通股，需核對是否包含 ETF/其他類別 |
| 日 K | 6,000 列、25 個成功 series，2025-10-14 至 2026-11-19；另 3 個 series unavailable | 25/1,986 ≈ 1.26% active universe；source 為 FugleHistoricalProvider、adjusted=false，樣本不足以代表全市場，亦缺逐列 available_at |
| 分鐘 K | 115,394 列、11 檔，2026-08-21 至 2026-11-19 | 11/1,986 ≈ 0.55%；兩個 sync state ok、九個 partial，不能作全市場分鐘模型 |
| 法人日資料 | 11,180 列，1,936 檔，2026-11-12 至 2026-11-19；TWSE/TPEX sync state 均成功至 2026-11-19 | 只有約 8 個日曆日期的近期資料，不足長期回測；資料列無系統首次取得時間 |
| 公司重大訊息 | 304 件、220 個代號，2026-11-16 至 2026-11-18 | 範圍短，尚未統計公告更正版本 |
| Yahoo 個股新聞 | 421 件、114 檔，2026-11-12 至 2026-11-19 | 無法據此推估完整個股新聞覆蓋率 |
| 全球新聞 | 94 個事件，2026-05-26 至 2026-11-19 | 不等同 94 個可用於台股方向模型的獨立證據 |
| 基本面快照 | 1,986 筆 ready | 最新快照數與股票池相近，但缺歷史可得版本，不能用於長期 PIT 回測 |

日 K 每月筆數（月份：列數/series 數）：2025-10 49/4、2025-11 232/25、2025-12 547/25、2026-01 525/25、2026-02 300/25、2026-03 550/25、2026-04 500/25、2026-05 500/25、2026-06 524/25、2026-07 547/25、2026-08 523/25、2026-09 496/25、2026-10 429/25、2026-11 278/21。不同月份列數不均，可能包含供應商缺漏或月份尚未結束；沒有依交易日行事曆計算逐檔缺漏率。

數據庫查詢僅輸出上述聚合數。現有 HistoricalCandle 為未調整價且 upsert，不保存歷史修訂/first_seen_at/available_at；此快照不能作為有效樣本外訓練資料。

## 待量測維度

| 資料 | 指標 |
|---|---|
| 上市/上櫃日 K | 市場/證券數、每檔首末日期、交易日預期列數、缺漏日 |
| 分鐘 K | 每檔每交易日預期/實際分鐘數、收盤/午休邊界、availability_unknown 列數 |
| 法人 | 日期×市場×證券覆蓋、來源發布延遲、資料缺口 |
| 新聞/公告 | 來源每日取得量、unique event、來源版本、公告代號映射率 |
| 基本面 | 公司/財務期覆蓋、首次取得時間、重編版本 |
| 同步工作 | 成功/失敗/重試、最後成功時間、落後時間、來源健康狀態 |

## 量測執行條件

P1 實作後先在隔離副本或只讀查詢上執行；輸出只包含聚合統計，不匯出個資或原始付費資料。資料來源、授權與 schema 確認後，將報告以新日期/版本追加，不覆寫歷史量測。

## 首次取得時間快照（2026-11-19，只讀聚合）

發布時間描述文章／公告所標示的時間，不等同系統在該時間已取得資料。以下另按資料列的首次取得／擷取欄位檢視，僅代表本機資料庫快照：

| 資料 | 目前列數與首次取得／擷取時間 | PIT 解讀 |
|---|---|---|
| Yahoo 個股新聞 | 412 列、114 檔；first_seen_at 介於 2026-11-18 08:07:06 至 2026-11-19 11:50:16（台北本機時間欄位） | 只覆蓋約兩日的系統取得區間；其中 5 列標記 include_in_overall。較早按 published_at 彙總曾得到 421 列，兩次查詢相差 9 列，不能把兩種時間口徑混為同一快照。 |
| 上市櫃重大訊息 | 304 列、220 檔；first_seen_at 介於 2026-11-18 07:42:10 至 2026-11-19 07:43:02 | 公告可能有更早發布時間，但本系統首次取得集中於上述區間；不足以重建 2026-07 起 P2/P3 OOS 訊號當下可見的事件集。 |
| 全球新聞文章 | 99 列、4 個來源；fetched_at 介於 2026-11-18 06:48:33 至 2026-11-19 01:26:07 | 部分文章 published_at 可早至 2026-05-26，但直到 11 月才首次抓取；不得將這些文章倒填成早期模型特徵。 |
| 全球來源同步紀錄 | 568 列；2026-11-18 06:48:31 至 2026-11-19 12:45:24；其中 478 筆 success、21 筆 failed，其餘為其他狀態 | 可觀察目前同步運作，不能補足歷史可得性；failed 記錄也說明來源覆蓋並非每次完整。 |
| 基本面快照 | 1,986 筆 ready；同批 fetched_at 為 2026-11-19 09:44 左右 | 每檔只有目前快照，沒有舊申報版本的首次取得時間、修訂鏈或逐期歷史，因此不可用來回測過去 6–12 個月訊號。 |

以上資料截至 2026-11-19 的唯讀查詢；MySQL 僅執行 SELECT，未觸發同步、provider、migration 或資料寫入。由於新聞／公告／基本面缺少完整 PIT 版本，不能以現在保存的內容重建早期訊號，也不能把「早已發布」推定為「當時已知」。


## 2026-11-22 21:47 2330 真實資料接入與首次訓練入口驗收

新增官方 CSV 2330 1,182 筆，2022～26 各 246／238／242／243／213；TEJ 15 份 XLSX 全找到，隔離寫入 1,427 筆日K及 56,703 個原單位指標值（不是獨立樣本）。月營收70期、法人／融資融券各1427期；財報23期與資本形成11事件日期保留證據，未冒稱語義／完整性已通過。重跑新增0。2023/12/08 官方下載有DNS缺日，另有Fugle，不混冒來源。

實跑 1,183 個歷史訊號，合格 PIT feature=0；3／5 日首次資料集 blocked_data、合格樣本各0、fit/OOS皆未執行。另抽核兩日兩週期缺交易限制、完整ActionCoverage與含息基準端點；11/20訊號兩週期pending_maturity。未初始化空label archive，已持久化ready/pending/blocked各0；診斷結果與archive筆數分開。保留原成本、目標、切分及research_only。

下一優先是帶證據的歷史as-of重建契約接線，並非再下載相同資料。正式MySQL readonly=1／29表總數一致；8125 Fugle實價HTTP200，原始15 XLSX與9 TEJ CSV SHA未變。未操作使用者下載程序，未訓練／發布新模型。完整證據與限制：`docs/v3/TSMC_2330_FIRST_TRAINING_ACCEPTANCE.md`、`work/v3-2330-actual-training-preflight-20261122.json`。


最終驗證：Python 3.12.14 全套 941 passed、52 skipped、10 warnings（203.23 秒）；Python 3.10.11 上一快照全套940 passed、52 skipped，最後接線相關35 passed（不是最終全套941）。QA公開網路阻擋標記0，manage.py check=0 issues。正式MySQL仍readonly，fit/OOS=0；完整紀錄見 TSMC_2330_FIRST_TRAINING_ACCEPTANCE.md。


## 2026-11-23 00:32 2330三項接線完成與首次真實研究fit

A研究合格樣本3日0→1110、5日0→1106；B/C仍各0。已實際Logistic/Ridge fit；purge及5交易日embargo後訓練695/693、驗證183/181、校準40/38，2026歷史評估168/164。2026先前已曝光，非新盲測。價格歷史公開事實重建與2026真實取得時間分開，成交量時序未核實先排除；11筆資本變動及19筆股利經來源範圍審查，1179筆條件式成交狀態獨立衍生，原None證據未改寫。

兩模型Brier/LogLoss劣於頻率基準，沒有已證實預測優勢；research_only、servable=false，正式推薦關閉。332筆歷史結果已由8125 `/api/v3/experiments/2330/?horizon=3d` 或 `5d` HTTP200提供，未聲稱已製作圖形實驗室。Fugle行情HTTP200，MySQL session唯讀1、29表筆數不變，無migration。重跑fit=0／新增features與labels=0。Python3.12／3.10完整QA各982/982 passed、52 skipped（未跑正式MySQL寫入測試）。

詳見 `docs/v3/TSMC_2330_FIRST_REAL_FIT_VALIDATION.md`；逐筆2366列在 `work/v3-2330-qualification-after-20261122T161417/`；實際驗收 `work/v3-2330-firstfit-final-validation.json`。剩餘：2026-07-10／10-23日曆與缺價不一致、原始修訂vintage／完整執行證據／含息基準／獨立前瞻統計。既有0樣本與未fit記錄保留為歷史狀態，以上為目前最新結果。


## 2026-11-23T04:10:34.441027+08:00 前瞻接線後唯讀覆蓋實查

現有研究庫D日K共11367版本列、1969個市場+代號，日期2021-01-04～2026-11-20；2330跨來源獨立日期1427。版本列不是獨立日期或合格PIT樣本；本輪新增日K與下載皆0，沒有重複抓取已提供資料。逐年度/市場/來源及2330來源分布見`work/v3-research-coverage-checkpoint-20261123.json`，不是全市場完整性認證。

原凍結資格保留：3/5日MODEL_TRAINABLE=1110/1106，BACKTEST_ELIGIBLE/FULLY_VALIDATED各0；合格特徵各1120、成熟可核算淨標籤1170/1164（兩者交集才是A，不能相加）。原audit時間與SHA保留，未因新日曆補證重算舊2026結果。當日21日暖機預覽只缺尚未發生的11/23日K；尚無自然事前預測/成熟結果，歷史工程重播分開。

TWSE兩筆2026休市的後取得證據及未來研究cost版本已另立；actual available_at=今日，沒有倒填歷史PIT。原含息基準/真實執行、盤中分鐘時序、歷史新聞同樣本消融與長期公告版本仍有各自資料缺口，不以目前價格筆數宣稱全面就緒。詳見`V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md`。


## 2026-11-23 10:31 P5長期研究作業接線

沿用既有long features/labels/Ridge，新增有界dry-run、train、evaluate分離管理命令；原門檻/126-252日契約、purging/embargo不變，manifest/索引身份/環境綁定及重跑不fit已驗證。Composite action adapter接入長期特徵與audit，避免coverage無事件。真實2330 v2候選1筆仍blocked，126/252成熟label0，四入口fit0/登錄0；來源及registry SHA未變。13HTTP200/Fugle保留，正式MySQL唯讀1/29表不變。最終雙Python各1033 passed、52 skipped、10 warnings。詳見docs/v3/V3_LONG_TRAINING_ORCHESTRATION_REPORT.md及work/v3-long-training-orchestration-evidence.json。使用者確認先只做2330、觀察室已找到；前端未再改，未擴股。P5真實資料BLOCKED_DATA/整體Goal IN_PROGRESS，並非短期fit退回0。


## 2026-11-23 11:09 2330分鐘保存與覆蓋監控驗收

新增15,951根既有分鐘快取／61日（8/21～11/20），真實取得11/23 10:37，逐批及整批重跑新增0；無原始逐根收據，historical_pit_certified=false，不啟動M1訓練。補分鐘coverage API、週報指紋，並修正fundamental/news/long兩庫未納入輸入指紋問題。正式MySQL唯讀1／29表不變，日K/calendar/registry SHA不變；8125九個GET HTTP200且Fugle即時來源保持。雙環境1049 passed, 52 skipped, 10 warnings in 152.41s／1049 passed, 52 skipped, 10 warnings in 173.98s。本輪fit0、無新標籤／發布／migration／前端變動；週報人工呼叫真實入口成功、重跑沿用，不稱自然觸發。完整證據見 V3_MINUTE_CACHE_PRESERVATION_REPORT.md。Goal IN_PROGRESS；僅2330，觀察室已解決，20:00自然觀測／長期PIT等限制仍保留。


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
