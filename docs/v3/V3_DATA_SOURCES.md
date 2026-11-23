# V3.0 資料來源盤點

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

本輪唯一新公開查核：https://www.tpex.org.tw/storage/zh-tw/web/bulletin/trading_date/trading_date_115.htm；1 次 200，實收09:17:46。只匯出結構化摘要與 SHA，不再散布原 HTML，不擴張授權主張。


2026-11-20官方研究來源：已核對data.gov.tw資料集11871／89748／11634／11633及OGDL1.0，新增上市TR收盤、上市櫃預告及上櫃參考表適配；實際4請求119觀測、重跑0請求。原始時間與版本保存，預告不等於已執行，收盤不補開盤。TPEx TR特定用途仍待核對，未下載；一般條款工具403不推論資料禁止使用或所有環境不可讀。來源完整網址、顯名及限制見 V3_OFFICIAL_FEED_INTEGRATION_REPORT.md。

2026-11-20新聞研究範圍已逐項補查，見 V3_NEWS_SOURCE_POLICY.md。快取接線與可核對原文、時間及筆數見 V3_NEWS_CACHE_INTEGRATION_REPORT.md。Yahoo說明頁本次404，不推論RSS失效，也不擴大分析用途；本輪未知權限來源metadata-only，原網站來源維持原狀。

更新日期：2026-11-19（Asia/Taipei）

本表來自程式碼靜態盤點。未在本輪大量呼叫外部來源；匿名權限、歷史回補範圍、頻率及使用權須依來源正式條款另行確認。

| 資料類別 | 專案已見服務/模型 | 點時與覆蓋限制 | P1/P2 要求 |
|---|---|---|---|
| 即時/歷史報價 | TWSE/TPEx 快照、Fugle provider、行情快取 | 即時與回補的授權、費率、歷史修訂需核實 | 保存 provider、fetched_at、availability |
| 分鐘 K | minute_candles service、MinuteCandle | 有歷史回補及保留期邏輯；逐列 first_seen_at、revision 不足 | 增加觀測版本/可得時間，先做 dry-run |
| 日 K/歷史圖 | 日行情 provider/cache | 需確認來源實際覆蓋、還原公司行動和更新時間 | 版本化並記錄缺漏 |
| 法人 | 現有法人流量服務/快取 | 資料發布時間與系統首次取得時間須分開 | 保存公告日、發布日、first_seen_at |
| 新聞/公告 | Yahoo RSS、Fed/ECB/BOJ/NVIDIA、台灣公告服務 | 來源條款、原文版本、更正及 point-in-time 存檔需逐一驗證 | event id、revision、發布/取得時間、來源授權 |
| 基本面 | 公司 profile、基本面快照及公告模型 | 目前有最新值路徑，重編/更正版本與 PIT 不完整 | 保存財務期、公告時間、取得時間、restate id |
| 市場/產業 | 現有大盤與個股報價來源 | 產業分類更新版本及歷史 constituent 需確認 | point-in-time 成分與分類 |

設定檔中確認有 Fugle API key 設定，但未輸出 key 值。此處不記錄機密。MySQL/MariaDB 伺服器版本與正式資料筆數未查。

## 2026-11-19 官方開放資料候選來源檢查

只核對官方資料集 metadata 與授權說明，未下載大批歷史資料、未進行回補：

| 用途 | 官方候選 | metadata 所示欄位／條件 | 研究判斷 |
|---|---|---|---|
| 上市日行情 | [證交所個股日收盤價及月平均價（data.gov.tw/11548）](https://data.gov.tw/dataset/11548) | 股票代號、日期、收盤價、月平均價；每日更新、免費、政府資料開放授權條款第 1 版 | 只列日收盤與月均價，不含 P2/P3 所需的完整 OHLCV；另須確認下載資源是否只保留最新更新批次。 |
| 上櫃日行情 | [櫃買中心上櫃股票收盤行情（data.gov.tw/11371）](https://data.gov.tw/dataset/11371) | 代號、日期、開高低收、成交股數/金額等；每日更新、免費、政府資料開放授權條款第 1 版；資料涵蓋股票、權證、ETF、ETN | 欄位較完整，但必須先篩出普通股；公開頁面仍未證明可以任意回查多年歷史或保留修訂版本，先做單次小範圍驗證。 |
| 上市月營收 | [上市公司每月營業收入彙總表（data.gov.tw/18420）](https://data.gov.tw/dataset/18420) | 出表日期、資料年月、公司代號、當月/累計營收與年增等；免費、政府資料開放授權條款第 1 版 | 出表日期可作公開日期候選，但需驗證歷史檔是否保留原始值、更正版本及完整期間；該頁 metadata 的更新頻率標示每年。 |
| 上櫃月營收 | [上櫃公司每月營業收入彙總表（data.gov.tw/56510）](https://data.gov.tw/dataset/56510) | 出表日期、資料年月、公司代號與營收等；免費、政府資料開放授權條款第 1 版 | 需同樣驗證歷史保存、修訂及公告可得時間；metadata 顯示每月更新。 |

[政府資料開放授權條款第 1 版](https://data.gov.tw/about/doc?chapter=14&doc=5)允許免授權金使用並保留註明來源等義務；每個資料集仍應依其實際授權欄位與內容確認。證交所說明歷史交易資料可經 Data E-Shop 訂閱，故不能把免費的每日開放資料頁面推定為免費多年逐檔歷史 OHLCV API；見[證交所資訊服務說明](https://www.twse.com.tw/en/products/information/information.html)及[官方問答](https://wwwc.twse.com.tw/en/products/information/qa.html)。

上述來源可以作為縮小授權風險的候選，但不能直接解除 P2/P3/P5 阻塞：先以一檔、一日期範圍測試實際檔案的歷史深度、欄位、每日更新、使用限制與版本保留，再估算全市場回補請求量。未完成這些檢查前，不啟動大量抓取。

### 匿名資源入口可讀性試探

本輪以網頁讀取工具各嘗試一次開啟資料集列出的 CSV 入口，沒有執行批次下載：上市月營收入口回應逾時；TWSE 個股日收盤 CSV 因 `text/csv` 格式未被工具解析；TPEx 日行情入口回應 HTTP 403。這些結果受本次讀取工具及其網路出口影響，不能推論使用者電腦的瀏覽器或來源一定不可用，也不能視為已確認匿名 API 成功。整合前應由隔離下載器以單次 GET 記錄 HTTP status、content-type、檔案長度與資料日期；若 403/逾時重現，先查官方替代下載入口或取得正式授權，不做繞過。


## 2026-11-21 櫃買官方日線接線與格式重試

匿名 CSV／Swagger 本機單次皆 200，CSV 1020 列；官方同步初次格式失敗，尚未匯入成功。CSV 預期 text/csv，已新增回歸；來源 https://data.gov.tw/dataset/11371、授權 https://data.gov.tw/license，保留 attribution。不得由今日最新日線推定免費多年歷史，或把次日限價當成當日限制。詳見 V3_TPEX_DAILY_DATA_INTEGRATION_REPORT.md。


## 2026-11-21 官方日線真實匯入與研究資料排程

TPEx 資料集 https://data.gov.tw/dataset/11371／OGDL https://data.gov.tw/license 已匿名實測並匯入 883 根真實日線。每日最新批次，不宣稱免費多年歷史。來源 observation 1020、普通股可用 883、主檔外 125、缺報價／零量普通股 12；3 檔主檔本批缺席待查。原始私人 CSV 不匯出。下一次正常 HTTP＋解析器整批成功仍待來源冷卻到期後觀察；最新成功為離線重處理，兩者分開。


## 2026-11-21 上市官方日線與明確市場排程

新增 TWSE 官方 CSV，沿用既有網址與檔名日期驗證；政府資料集 11549 為每日、免費、OGDL 1.0，保留 attribution。實際一次 HTTP 200 取得 1393 列，日期／檔名均 11/20；匯入 1086 根普通股日 K，排除主檔外 306、不完整／零量 1。TWSE 主檔 1089／active 1088，本批含 active 1087，1808 缺席待查。原 7122 根逐列 SHA 不變，現在 8208；與上櫃合計新增兩市場普通股日 K 1969 根，並非多年歷史或可用訓練樣本數。重跑 0 請求、0 新增，可得時間為 11/21 20:56，不回填為 11/20 已知。

上市工作使用獨立 source-key／OfficialSource 與 TWSE 任務名稱；上櫃既有任務、設定與授權範圍不擴張。兩者共用原 provider／journal／退避及 ordinary promotion，來源不混入 Fugle。上市任務已註冊且排程服務手動啟動退出 0，下次 11/22 20:30；上市自然時鐘觸發尚未觀察。新增 9 案，相關 53 passed；完整雙 Python 各 727 passed、51 skipped、10 warnings，268 檔 SHA 穩定。

已按唯讀流程部署 8125，來源 metadata 共 6 類，價格 8208、模型 15／發布 0，2330 Fugle 真實休市價 2000.00、21:15 重新取得。正式 MySQL session readonly=1、29 表聚合筆數相同。未改模型、舊績效、前端或正式 schema；整體 V3／P6 IN_PROGRESS，歷史深度、主檔定期更新、公司行動／執行限制、其餘作業與統計驗證仍待完成。詳見 V3_TWSE_DAILY_INTEGRATION_REPORT.md。
# 2026-11-22 真實歷史來源驗證補充

保留下方既有來源與審查紀錄。本輪已用現有授權 FugleHistoricalProvider 實際回補 TWSE 2330／TPEx 6488 的 2025-03-03～03-31 原始日 K，各 HTTP 200／21 根，非 fixture；來源總量增至 8,250。原始 response 只留私有 work，不散布授權行情。取得時間為 2026-11-22 02:02 台北，未倒填成原交易日可得，歷史 PIT 特徵仍缺。

請求沿用既有 shared_daily_fetch／ProviderControl 限流與冷卻邏輯，只在私有全新 MySQL schema 寫入；正式共享狀態只讀複製。一次驗證共 2 次請求，私有結束狀態留存，清理後服務已停止；不能反覆重設隔離庫當長期配額方案。多年擴張尚未執行。

[Fugle 歷史文件](https://developer.fugle.tw/docs/data/http-api/historical/candles/) 列明 raw／adjusted 與 TPEx 成交量範圍差異；使用 adjusted=false、不跨來源拼量。文件列有歷史範圍不代表本帳號全部權限已驗證。[Fugle 股利文件](https://developer.fugle.tw/docs/data/http-api/corporate-actions/dividends/) 有方案限制，未購買／假定開通。TWSE 網站自動下載受 [使用條款](https://www.twse.com.tw/zh/terms/use.html) 約束，官方開放資料例外須逐資源核對，未啟動未審月報表爬蟲。含息開盤、完整公司行動及歷史交易限制仍缺，詳見 V3_REAL_DATA_CHAIN_UNBLOCK_REPORT.md。



## 2026-11-22 02:31 Fugle 含息分鐘真實驗收

Fugle 文件中的 IR 指數日 K 不可用，不代表歷史分鐘 K 不可用。本輪 IR0001／2025-03-04 真實 HTTP 200，271 根、09:00～13:30，已保存一日 TWSE 含息開收盤 evidence，first_seen／available 為 2026-11-22 02:24:14 台北。原始行情不外散，指數 volume 不當股票成交股數，不冒稱 TPEx 或全台基準。

股利端點實際 403／UPSTREAM_PERMISSION_DENIED，不再只標方案未知；資本變動未呼叫，遵守原共享 backoff 至台北 03:24:16。未購買方案、換帳號或重設未到期 quota。尚缺其餘含息端點、完整公司行動、交易限制及歷史 PIT 特徵，未產生真實 ready label／訓練。來源、單日精度、隔離安全與原始證據見 V3_FUGLE_TOTAL_RETURN_EVIDENCE_REPORT.md。
# 2026-11-22 最小歷史來源查核補充

本輪 FinMind TaiwanStockDividendResult 匿名免費查詢，2330／6488、2025-03-01～03-31 各一次，HTTP/API 均 200，回 1／0 列。保留真實 requested／received／first_seen／available 與 SHA，未提供 publication／dataset version 則 null；原始 body 私人保存，不接入網站再散布。官方方案／條款限定免費非商業用途及資料再散布，沒有宣稱未來公開／商用授權。PriceLimit／Suspended 需額外會員，無憑證所以未呼叫。來源：https://finmind.github.io/tutor/TaiwanMarket/DataList/ 、https://finmind.github.io/Pricing/ 、https://finmind.github.io/Disclaimer/ 。

台積電原始公告 https://pr.tsmc.com/english/news/3186 可核對計畫的發布日期與除息日；顯示金額與 vendor 精度差異仍待最終實發口徑核對，不判錯或強制抹平。沒有匯為完整 CorporateAction／coverage、未倒填可得時間。

另查 TWSE／TPEx 官方停復牌各一次 200，實際僅 2026；使用者四個歷史頁面分開查核，TWSE 表單起點早於 2025，但 browser runtime 缺件未完成送出，TPEx web 工具 403，沒有繞過。這不是官方無 2025 年資料的結論。沒有擴展 TEJ／FinLab 等平台，細節與停止條件見 V3_FINMIND_GAP_VERIFICATION.md。



## 2026-11-23T04:02:34.825181+08:00 凍結研究前瞻接線

已核對留存TWSE/MOF原件，新增11/23～12/31研究成本/tick版本，原經濟參數與歷史target不變；兩期限preflight已無成本缺項。官方最新日線明確連接既有官方批次暖機，價差衝突拒絕；新取得TWSA事後休市證據只append真實取得時間，未重算舊2026。21日預覽現在只缺尚未發生的11/23日K。

固定C1 5/10在原訓練成員共6fit、0校準器，2025分類損失略改善但Ridge RMSE略變差；未新評2026。C0/C1×3/5共4研究runtime接入既有20:00配置，30天有限shadow、不發布。21:00接入原Composite action/conditional session證據，修正不能只讀coverage漏事件的adapter。任務定義未改、配置有備份；實跑waiting/no_inputs、0自然預測與結果，不能宣稱自然端到端完成。

兩Python完整各1017/1017 passed、52 skipped、10 warnings；正式MySQL唯讀1、29表筆數不變。8125十三項HTTP200，真實Fugle/搜尋/熱門/歷史/新聞/研究API保留，無新視覺驗收。詳見docs/v3/V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md、work/v3-parallel-live-evidence.json及v3-parallel-activation-evidence.json。原Goal IN_PROGRESS；下一步原P6自然資料到站/成熟證據與其他P3～P5獨立缺口，不追加校準或2026調參。

詳細契約、來源、命令與回退：V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md。


## 2026-11-23 11:09 2330分鐘保存與覆蓋監控驗收

新增15,951根既有分鐘快取／61日（8/21～11/20），真實取得11/23 10:37，逐批及整批重跑新增0；無原始逐根收據，historical_pit_certified=false，不啟動M1訓練。補分鐘coverage API、週報指紋，並修正fundamental/news/long兩庫未納入輸入指紋問題。正式MySQL唯讀1／29表不變，日K/calendar/registry SHA不變；8125九個GET HTTP200且Fugle即時來源保持。雙環境1049 passed, 52 skipped, 10 warnings in 152.41s／1049 passed, 52 skipped, 10 warnings in 173.98s。本輪fit0、無新標籤／發布／migration／前端變動；週報人工呼叫真實入口成功、重跑沿用，不稱自然觸發。完整證據見 V3_MINUTE_CACHE_PRESERVATION_REPORT.md。Goal IN_PROGRESS；僅2330，觀察室已解決，20:00自然觀測／長期PIT等限制仍保留。
