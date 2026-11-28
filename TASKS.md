# 任務追蹤

## 2026-11-28｜2330 六個月研究樣本複驗

- [x] 唯讀接入原始佐證並逐筆核對 50 個凍結窗口、67 份含息指數收據。
- [x] 以既定截止重新執行 126 日訓練預檢，留存逐筆缺證原因。
- [ ] 補齊歷史時點的完整股務與行情發布版本證據。達門檻後執行 fit 與獨立樣本外評估。

詳見 [2330 逐筆驗收](docs/v3/V3_P5_2330_HISTORICAL_COHORT_AUDIT_20261128.md)。

## 2026-11-22 19:26 2330官方19筆股利整合

- [x] 盤點既有CorporateAction／官方研究事件／FinMind／已提供TEJ，未重下載。
- [x] 19筆逐欄核對公司普通股表，TWSE2330／TWD身分、原始精度及截止範圍驗證。
- [x] 既有研究庫append19事件、metadata／修訂、重跑零新增、原v2權益計算回歸。
- [x] 官方／MOPS有界查核、9筆董事會日期、精確時間19筆未認證如實保留。
- [x] 雙Python各924通過／52跳過、正式唯讀／原檔／模型SHA安全核對及交付報告。
- [ ] 19筆首次公開時間及最終金額歷史PIT：先免費官方／MOPS補證，不直接要TEJ。
- [ ] 下一資料：2330停復牌／處置／每日漲跌停與非股利行動完整覆蓋。本輪不擴股、不訓練。

詳見docs/v3/TSMC_2330_DIVIDEND_INTEGRATION_REPORT.md。保留原V3與舊P0～P6紀錄。


## 2026-11-22 18:00 TWSE2021暖機驗收，正式訓練保持關閉

- [x] 找到並逐日核對使用者TWSE2021 CSV與封存payload／年度日曆／重複及OHLCV。
- [x] 歷史普通股篩選、後來下市者保留、ETF／ETN／DR／權證等排除。
- [x] 231,168筆獨立研究庫與實際取得證據、受控續傳與重跑零新增。
- [x] MA200／RSI14／MACD樣本數、連續性、初值敏感度、2022年初身分與PIT區分驗證。
- [x] TWSE2022～2026行情／股利／減資／限制／PIT／精確標籤缺口盤點。
- [x] 暖機驗證與正式訓練就緒報告、雙Python各914通過／52跳過、正式唯讀與原檔SHA確認。
- [ ] 2022～2024正式訓練、2025校準、2026 OOS：本次未授權執行且資料閘門未通過，不自動開始。

報告：docs/v3/TWSE_2021_WARMUP_VALIDATION_REPORT.md、V3_TRAINING_READINESS_REPORT.md。僅TWSE，不擴入TPEx；保留先前P0～P6記錄。


## 2026-11-22 17:04 歷史日K真實小批回補與續傳驗收

本節為V3新工作流，保留舊網站P0～P6記錄。

- [x] 核對現有來源、8,288筆基線、正式唯讀、TEJ九檔不改原件。
- [x] 2330／6488的2021真實試跑、244根各股、單位／SHA／完整窗口驗證與受控續傳。
- [x] 小批擴至2022、2024H1、2025，新增累計1,658根；其餘問題窗口保留原始證據。
- [x] 離線收據提升、串流市場／股／年／來源覆蓋命令及雙Python完整QA各899 passed、52 skipped。
- [x] 正式readonly=1／29表筆數／TEJ SHA不變；8125十二項API真實Fugle回歸。
- [ ] 補獨立臨時休市／來源缺日證據，提升2023／2024H2／2026已收到批次。
- [ ] 歷史普通股、下市／下櫃、轉市場／代號身分對照及批量授權／配額驗收。
- [ ] 2021～2026全市場續傳回補；目前未完成，不能報全市場覆蓋率。
- [ ] PIT特徵、完整行動／限制／費稅與基準、成熟3／5日標籤、首次真實訓練及獨立OOS。
- [ ] 新Fugle兩市場4個任務註冊及自然觸發驗收；原P6工作保留，未宣告全數通過。

實際結果9,946根／1,969檔；合格新契約訓練樣本0。命令、原始證據索引、年度表及回退見 docs/v3/V3_HISTORICAL_OHLCV_BACKFILL_REPORT.md。


## 2026-11-22 10:44 唯讀共用配額與真實38根日K入庫

本輪已將唯讀網站與研究 Fugle transport 接到同一本持久控制檔：沿用既有配額／間距／活躍股設定、承接先前限制、完整60秒交接隔離及跨程序 request lease；缺檔或政策不符拒絕外連，不自動重建配額、不重試股利403。正式 ProviderControl 不寫入。兩個實際程序共3次出站（歷史2、報價1），8125十二項API最終全200／唯讀標頭，2330仍為FugleRestProvider，最後成交11/20，取得時間今天10:38:35。

兩檔2330／6488原10/23～11/20請求都HTTP200但缺10/23，父工作維持partial；將已取得、來源SHA／代號／市場驗明且完整的10/27～11/20十九日區段，各19根以原batch／游標離線入庫，額外HTTP0。沒有將子區段當成完整21日暖機。研究日K由8,250增至 **8,288筆、1,969檔、2025-03-03～2026-11-20**；本輪新增2025資料0、真實2026資料38，first_seen／available用今天實際處理時間，不回填歷史。直接Fugle來源各19根，仍缺10/23與尚未發生的11/23；其他價格來源分開，沒有拼接。

合格首次訓練特徵0、精確現金樣本0；3／5日已保存ready／pending／blocked各0／0／0，archive仍未建立。首次新契約真實訓練與獨立OOS未執行，舊負結果與15筆registry不變。完整公司行動、交易限制、成交成本與PIT證據仍欠缺；保持 **IN_PROGRESS／RESEARCH_ONLY／servable=false**。

Python3.12.14／3.10.11、Django5.2.18各 **870 passed、52 skipped、10 warnings**（596.47／622.68秒）；目標51 passed，公開網路guard marker0，MySQL opt-in本輪未跑。Django check通過、migration無差異；正式native readonly=1、29表筆數不變。保留初輪QA的301環境錯誤、交接期quote503、輔助程式誤讀日曆欄位而在HTTP前失敗的證據，沒有僅以exit0冒稱來源成功。

完整報告：`docs/v3/V3_SHARED_READONLY_CONTROL_REPORT.md`；機器證據：`work/v3-shared-control-final-evidence-20261122.json`。既有9個Windows工作保留，本輪未新註冊。**20:00工作仍選官方價格來源，未自動使用本輪Fugle資料；定時Fugle增量／明確來源接線仍未完成**。evaluate仍缺observed輸入、retrain仍blocked_data；不以手動38根入庫宣稱排程端到端通過。下一步優先完成同來源增量與20:00觀測接線、獨立標籤archive及必要結算證據，沒有擴大搜尋平台。

- [x] 持久唯讀配額、跨程序限流／冷卻測試、真實網站與歷史共用三次出站。
- [x] 真實十九日區段各19根入庫，原缺日與partial保留。
- [ ] 定時同來源增量與20:00價格來源契約；首次成熟標籤、合格資料集與獨立OOS。


## 2026-11-22 10:14 補查完成：2025 櫃買日曆

有限查核官方114年度原始表成功（1次匿名HTTP 200），確認01-23／01-24僅結算不交易。新增2025研究日曆revision 1筆，實收10:13:28、實際入庫可得10:14:14台北時間；年度預定交易日245→243，舊as-of保留，沒有照抄TWSE或認證臨時休市完整性。連同2026，本輪共2次來源請求、2個研究日曆新版本。已達此項缺口的停止搜尋條件，不再擴大找來源。

生產碼自855 passed／52 skipped雙環境QA後未再修改；補查後正式MySQL仍readonly=1、29表筆數相同。新日K／合格特徵／精確現金訓練樣本仍0，首次訓練及獨立OOS未執行，既有負結果保留。8125的09:51真實Fugle驗收證據保留，未為本次補查重打行情。下一步：安全共享配額與同來源暖機，繼續解除公司行動／限制／PIT核算缺口；維持IN_PROGRESS／RESEARCH_ONLY。詳見 `docs/v3/V3_CALENDAR_CORRECTION_REPORT.md`、`work/v3-calendar-two-year-final-evidence-20261122.json`；下方舊檢查點的2025待核對已由本節解除。


## 2026-11-22 交易日曆實際修正與 8125 回歸

櫃買年度表的 rowspan／股票結算附註原未正確解析，已修正 `market/providers/trading_calendar.py` 並版本化快取。單次匿名官方 HTTP 200，2026 年增辨識 8 個休市日期，其中平日 4 日（02-12、02-13、04-06、10-26），年度預定交易日 247→243；不是完整實際可交易性認證。研究日曆只 append 1 個 revision，實際 available_at=11/22 09:34:41 台北時間，舊 as-of 不變。

2025 只讀跨市場比對仍差 01-23／01-24，未查核原始來源、未修改；不能照抄另一市場。兩股未來規劃窗口的 Fugle 快取各 18 日，過去缺 10/23、11/20，未來 11/23 未發生；不建立未來特徵、不混合價格來源。

研究日 K 8,250／1,969 檔、2025-03-03～2026-11-20，本輪新日 K 0、合格首次訓練特徵 0、精確現金樣本 0。3／5 日已保存 ready／pending／blocked 各 0／0／0（archive 尚未建立）；首次新目標訓練、獨立 OOS 未執行，舊負結果及 registry 保留。PIT、暖機、公司行動、交易限制、成本與結算證據仍未齊。

目標測試 39 passed；Python 3.12.14／3.10.11、Django 5.2.18 各 **855 passed、52 skipped、10 warnings**（596.32／619.14 秒），QA-only guard 公開網路 marker 0。52 MySQL opt-in 本輪未跑。保留錯誤測試路徑 exit 4 等原始失敗 log。

8125 受控重啟載入修正，五個實際 API 均 200／唯讀標頭；2330 為 FugleRestProvider，成交日 11/20、取得時間今天 09:51:34，未換 Fixture。正式 MySQL native readonly=1、29 表筆數不變；沒有 migration／發布。相對週報基線只改研究日曆及公開來源 journal，其他 archive 不變。完整 [本輪報告](V3_CALENDAR_CORRECTION_REPORT.md)；根目錄引用 `docs/v3/V3_CALENDAR_CORRECTION_REPORT.md`。整體維持 **IN_PROGRESS／RESEARCH_ONLY**。

- [x] 原始來源有限查核、解析修復、版本化研究日曆、雙環境測試及實際8125回歸。
- [ ] 核對2025原始日曆及10/23缺口；建立安全共享配額協調與完整同來源暖機。
- [ ] 完整公司行動／限制／現金核算證據，首次合格3日與5日資料集、真實訓練及獨立OOS。


## V3 2026-11-22 每週證據與安全重驗

- [x] 新每週研究報告 command／service／Windows worker，乾跑、輸入／程式指紋、共用 lease、原子不可覆寫報告、零請求／零訓練／零 MySQL 寫入。
- [x] 一次性計時觸發真實寫 1 報告／1 journal，正式 worker 重跑 existing_report、重算 0；臨時 task 已移除，正式週日 04:00 保留。
- [x] 查明舊測試固定冷卻跨日失效並修復，保存兩次臨時測試請求證據；不計真實來源驗收或研究增量。
- [x] 最終雙 QA 各 849 passed／52 skipped；外網阻擋與零 marker、13 Node suites、Django check、migration 乾跑、正式唯讀與 8125 Fugle 重驗。
- [ ] 合格真實標籤、首次精確訓練、獨立 OOS；資料缺口維持 BLOCKED_DATA。
- [ ] 正式每週時程及休眠恢復驗收，合格特徵／校準漂移與月紙上績效。
- [ ] 核對現有 Fugle 快取能否以明確單一來源支援未來 20:00 暖機；禁止與官方日線靜默拼接、回填 first_seen／available。

細節及限制：`docs/v3/V3_WEEKLY_MONITOR_REPORT.md`；本輪不宣稱整體 P6 完工。

## V3 2026-11-22 03:42 最小資料解阻與 P6

- [x] FinMind 兩次匿名小窗口真實查詢、發行公司公告交叉核對；付費端點未呼叫，原始受限資料不隨副本散布。
- [x] 新 absolute 版本核算與唯讀來源 adapter；原超額目標／歷史研究結果保留。18 個新隔離測試及四個真實窗口診斷。
- [x] evaluate／retrain 既有流程維護入口與獨立 jobs archive，未變輸入重用、來源程式版本雜湊、候選不可發布。
- [x] 新四 Windows Task Scheduler 工作註冊、手動 Start、實際 log／journal 寫入及日／月觸發 XML 核對；原四工作保留。
- [x] 最終兩 QA 環境各 842 passed／52 skipped／10 warnings；正式 readonly=1、29 表筆數未變、8125 Fugle 實際 API 回歸。
- [ ] 原時點 PIT、完整行動／限制及合格成本證據，首次精確訓練與獨立 OOS（BLOCKED_DATA）。
- [ ] absolute 獨立 archive／dataset／model 接線及其 OOS，不能混入原模型。
- [ ] 自然排程時間、休眠補跑、有效交易日 20:00 原時點特徵與成熟標籤的實際寫入驗收。

詳細檔案、數量、時間及限制見 `docs/v3/V3_MINIMAL_UNLOCK_STATUS.md`。本節不將工程測試或排程 exit 0 當成資料／模型驗收通過。

## V3：2026-11-22 最小歷史解鎖與 P6 入口

- [x] TWSE／TPEx 停復牌各一實際匿名查核，確認本次回應只有 2026 年，沒有推論官方歷史頁不存在。
- [x] 原始收據獨立重解析與官方日曆對應，保存 6488 次交易日 provisional 限制；tradable=null、不補造可成交性。
- [x] 使用者指定四個歷史頁面查核：TWSE 表單可見但工具缺件未完成查詢，TPEx 工具 403；保留授權／PIT 待驗證。
- [x] FinMind 免費 DividendResult 真實 2330／6488 兩次 200，取得一列 2025 年收據；付費限制不繞過，未擴展其他平台。
- [x] P6 evaluate／retrain 命令、Windows plan／run／status、作業鎖、資料／程式指紋、不可變候選重用與失效保護；實際 job 狀態寫入，真實模型 fit 0。
- [x] 雙 QA 全測各 824 passed／52 skipped／10 warnings，正式資料庫與 8125 保護維持；fixture fit 與真實結果分開。
- [ ] 新增獨立版本化 absolute_net_return 目標，保留原含息超額目標；不豁免成本、成交及公司行動。
- [ ] 歷史 PIT／完整限制／公司行動精度與 coverage、合格標籤、首次真實 3／5 日訓練與獨立 OOS。
- [ ] evaluate／retrain Windows 正式註冊、自然觸發與真正成熟結果／候選資料寫入驗收（目前只完成手動入口實跑）。

詳見 docs/v3/V3_FINMIND_GAP_VERIFICATION.md、V3_P6_MAINTENANCE_REPORT.md；維持 research_only。

## V3：2026-11-22 真實含息分鐘證據

- [x] 官方文件及真實 API 核對 IR0001 身分；2025-03-04 271 根完整分鐘 HTTP 200。
- [x] 實際 promote 1 日含息基準開收盤 evidence，保留原始 SHA／來源／取得時間；不回填特徵 PIT。
- [x] 只對固定 TWSE IR0001 及原始單日網址開放 evidence 來源，不冒充 TPEx、全台基準、價格指數或股票交易限制。
- [x] 股利端點實測 403，保留冷卻至台北 03:24:16、停止第三項；私有 quota 延續、schema 清理及 SQL SHUTDOWN，正式 MySQL 只讀。
- [x] 相關 32 passed、雙 QA 各 816 passed／52 skipped／10 warnings；8125 Fugle 休市快取來源與時間不變。
- [ ] 補齊固定窗口期末含息端點、交易限制、完整公司行動及歷史 PIT 特徵；兩期間合格標籤／訓練樣本仍 0。
- [ ] 真實首次精確訓練、獨立 OOS 與其後 evaluate／retrain 安全排程仍待資料門檻，不以此部分成果宣告完成。

詳見 docs/v3/V3_FUGLE_TOTAL_RETURN_EVIDENCE_REPORT.md，前輪紀錄保留。

## V3：2026-11-22 真實歷史資料鏈解阻

- [x] 全量實掃原 8,208 根研究日 K，逐股／來源日期、缺漏候選、PIT 與品質明細留存。
- [x] 真實 Fugle 兩檔小批回補：2330／6488 各 21 根，總計 8,250 根；保留取得時間與回應 SHA。
- [x] 沿用限流程式在私有 MySQL 驗證，正式資料只讀；owned schema 清理、私有實例安全關閉。
- [x] 修正午夜官方日 K 首日誤判缺漏；顯式 Fugle 原始來源接入 settlement／evaluate／CLI，不跨來源補拼。
- [x] 四個真實成熟持有期價格窗口接線與 no_inputs 根因診斷；雙 QA 全測各 809 passed／52 skipped／10 warnings，8125 Fugle API 保留。
- [ ] 合法完整交易限制／公司行動／含息開盤及歷史 PIT 特徵／標籤 archive，仍 blocked_data。
- [ ] 真實 ready_research_label、首次 3／5 日精確目標訓練及獨立 OOS（真實合格樣本 0，不上線）。
- [ ] 真實鏈可用後才啟用 evaluate／retrain 安全排程；原 P3～P6、官方同步與 20:00 任務保留。

詳見 docs/v3/V3_REAL_DATA_CHAIN_UNBLOCK_REPORT.md 與 V3_PROGRESS.md；不是宣告整體完成。

## V3：2026-11-21 M3前瞻研究核心

- [x] 3／5日獨立前瞻JSON及時序訓練／校準合約，舊fold維持凍結。
- [x] 21日可得價格／官方年度日曆輸入與來源重算，共用舊七項特徵公式。
- [x] 研究shadow控制、五分鐘窗、防回填、事前時間／hash／冪等紀錄及三個乾跑命令。
- [x] 雙Python553 passed；實際七股受阻清單、來源SHA不變，無真實新模型／預測。
- [ ] 連接保存的PIT快照／成熟短期標籤、到期結算與監控，M1盤中模型。
- [ ] 完整資格／正式批准／恢復舊合格模型及四類Windows工作；本輪未做實站8125驗收。

## V3：2026-11-21 候選審查台帳

- [x] 獨立append-only控制台帳、CAS／冪等、原政策及模型hash綁定、異常安全拒絕。
- [x] 真實15研究產物審查30事件，重跑新增0、原registry不變；無模型或預測發布。
- [x] 唯讀API as_of與控制metadata；Windows rollback計畫／WhatIf及隔離控制寫入測試。
- [ ] 前瞻runtime／輸入合約、shadow、資格審核、正式發布與恢復舊合格模型；當前rollback只停用研究控制紀錄。
- [ ] 四類背景作業與完整安全初始化／排程；正式啟用及資料限制仍守原關卡。
- [ ] 今日8125實站驗收：目前DB／網站未運行，僅隔離API驗證，不引用昨日結果冒充。

## V3：2026-11-20 首頁狀態呈現

- [x] 四區塊、可展開理由／版本／缺項、未驗證／規則觀察分開。
- [x] 單次overview六狀態、60秒／30股快取、跨市場與延遲舊回應護欄、429共用冷卻。
- [x] 8125七股混合唯讀瀏覽器驗收、桌機／手機／鍵盤／無JS、兩頁64秒自動讀取。
- [x] 479 passed（3.10／3.12），新Node9組與舊11組，未產生假績效。
- [ ] 修復已確認Stop-OwnedService未歸屬分支仍停止listener的安全缺陷。
- [ ] 完整發布／回退、前瞻影子、四類作業及P4／P5資料驗證。

詳見 docs/v3/V3_STATUS_UI_ACCEPTANCE_REPORT.md；行情刷新在此瀏覽器驗收被隔離，不宣稱正式報價／圖表資料全新實站驗收。

## V3：2026-11-20 狀態API／3.12

- [x] 獨立v3七GET路由、nullable未驗證輸出、普通股／市場／時點與錯誤／限流護欄。
- [x] registry有界時點讀取、門檻重算、歷史實際紀錄時間及長特徵跨股／cutoff校驗。
- [x] 研究庫覆蓋口徑、唯讀audit_release_candidates與實際15artifact／發布0。
- [x] 七股8125實測、首頁／搜尋／靜態檔煙霧檢查，原新聞worker保留。
- [x] 找到3.12.14隨附runtime，獨立QA全476 passed；3.10同為476 passed，51skipped。
- [ ] 新UI、完整發布／回退狀態機、前瞻影子與成熟績效、四類背景作業、P4／P5資料驗證。

詳見 docs/v3/V3_STATUS_API_ACCEPTANCE_REPORT.md，不表示整體V3已完成。

## V3：2026-11-20 官方研究來源

- [x] 上市TR、上市／上櫃除權息預告及上櫃參考表特定來源／授權核對與bounded適配。
- [x] 獨立research public feed版本、membership、冷卻／退避、租約與run原子保存。
- [x] 真實4請求119觀測、重跑4來源共0請求；readiness讀取。
- [x] 14項新測試、全套452 passed、51 skipped；Django檢查通過。
- [ ] 預告以外的完整公司行為鏈、對齊開盤的TR基準、TPEx指數用途核實、普通股映射及自動作業整合。

見 docs/v3/V3_OFFICIAL_FEED_INTEGRATION_REPORT.md；尚未解除P5資料阻擋或發布新模型。

## V3：2026-11-20 PIT 公司／日曆及特徵組裝

- [x] 公司、日曆不可覆寫研究版本與決策時點查詢；現有來源／公司快取重用。
- [x] 多來源財報as-of、累計轉單季、四季TTM／金融mask與衝突防護。
- [x] 61根已收完日K窗口、共用股利拆併處理、缺日／完整性阻擋、新聞解釋另列。
- [x] immutable特徵保存與checksum／股票／時間校驗後接入LongSample。
- [x] 真實1,987公司、兩市場日曆、七檔v2快照及各重跑0；438 passed、51 skipped；局部完整性撤回的時間／輸入可追溯。
- [ ] 公司行為／TR來源、缺日核實、完整PIT財務及自動標籤訓練／登錄、P4消融與P6治理。

詳見 docs/v3/V3_PIT_FEATURE_ASSEMBLY_REPORT.md。七檔皆blocked_data，不宣稱真實長期回測或8125驗收通過。

## V3：2026-11-20 長期標籤與基準核心

- [x] 公司行動／完整性版本schema及修訂時點查詢。
- [x] raw價＋現金權益／拆併、獨立TR基準、126／252日標籤與不可覆寫保存。
- [x] 金融分組Ridge核心、成本政策／成熟purging／缺值mask／JSON及有限誤差防護。
- [x] 現有26股6,239日K研究journal，重跑0；真實readiness及425 passed。
- [ ] 正式行動／TR基準、完整PIT特徵組裝、自動標籤訓練與模型登錄；真實模型仍0。

見 docs/v3/V3_LONG_RETURN_CORE_REPORT.md。不是完整P5驗收，未更動原holdings API或8125。

## V3：2026-11-20 多來源研究新聞

- [x] 既有官方／Yahoo／四海外快取接線，不抓新來源或寫MySQL。
- [x] 權限分流、公司主檔／全體別名、穩定公司版本與批次不重算。
- [x] 時點關聯、保守去重、否認撤回、未知發布日邊界及v3特徵。
- [x] 七檔217最新觀測，固定as_of重跑新增0；396 passed、51 skipped。
- [ ] 來源完整性／無新聞日證據、跨網址更正引用、價量融合與歷史消融。

詳見 docs/v3/V3_NEWS_CACHE_INTEGRATION_REPORT.md。沒有新的8125部署驗收，原網站來源及首頁保留。

## V3：2026-11-20 條件效用選價

- [x] 固定三段時序、風險效用及等待門檻，補同股／區間寬度條件統計。
- [x] 未來結果與選價輸入隔離、標籤成熟清除、JSON重現／損毀防護。
- [x] 實際1,859訓練、1,837較晚訊號全等待；完整重播一致。
- [x] 限價模型獨立種類登錄，新增1、重跑0；25檔重載一致。
- [x] 385 passed、51 skipped、10 warnings；報告與規則文件完成。
- [ ] PIT／真實執行／封存holdout、P4跨來源融合、P5長期模型及P6影子推論與產品狀態。

詳見 docs/v3/V3_LIMIT_SELECTION_REPORT.md。這是V3研究進度，不覆寫下方舊網站階段紀錄。

## V3 新流程：2026-11-20 限價研究（不同於下方歷史 P0～P8）

- [x] 訂單有效時間、股別／日期、合法價格、無量／鎖價／跳空與觸價分離。
- [x] 嚴格資料缺漏與明確假設模式；共用版本化成本。
- [x] 同 1,837 筆比較原 ATR、開盤、新 ATR、固定折價、訓練分位數；保留原比例收益。
- [x] 真實本機唯讀回放、配對移動區塊區間及 373 passed 回歸紀錄。
- [ ] 官方歷史限制／PIT、分鐘執行、條件成交模型、效用選價與封存 holdout；未發布模型。

證據：docs/v3/V3_LIMIT_ORDER_COMPARISON_REPORT.md；未更動網站功能或正式 MySQL。

## 持有觀察、官方基本面與已保存分時圖（P8，2026-11-19 Asia/Taipei）

- 依市場＋股票代碼共用持有分析及分鐘 K API；新增短期 1–5 日風險摘要、6–12 月官方基本面檢視、獨立跌深觀察、保存分鐘 OHLCV 圖表。明確列來源日期、評估時間、缺項、資料狀態，不以逐筆價補分鐘 K 或產生未驗證目標價。
- 依 TWSE／TPEx 公開資料每市場批次更新 1,986 檔普通股快照：TWSE 1,088、TPEx 898。官方財報數值包含截至申報期的年度累計；現在 API 回 `period_basis=year_to_date`，首頁標為「年初至今累計」，避免把 115Q3 EPS 78.75 誤讀成單季 EPS。股利／估值畫面固定兩位小數。
- 新增 `GET /api/v1/holdings/{symbol}/?market=...` 與 `GET /api/v1/intraday/candles/{symbol}/?market=...`；前者讀保存日 K、法人、新聞及基本面，後者只讀同一股票、交易日已收完分鐘 K，按真實缺分鐘回傳 null gap rows。
- 重新啟動前實際查 8125 發現新增 API 仍為 404，原因是服務程序尚未載入新 URL；用 `ops/p6-local.ps1 restart` 後 route 全回 200。實際瀏覽器已讀到 2330 台積電的短期／長期／跌深卡片與官方原始連結；API 抽查上市 2330、上櫃 6488、金融股 2882。續跌 K 線保存資料受來源授權狀態限制，詳見 REVIEW。
- 測試：完整 pytest **188 passed、51 skipped、10 warnings**；前端 regression **11 suites passed**；`manage.py check --database default` 無問題；`makemigrations --check --dry-run` 無 schema drift。51 項是明確 opt-in 的 disposable MySQL 整合測試，本輪未建立／刪除正式資料庫或測試 schema。
- 保留已完成 P0–P7 記錄；未開始 P9。功能已接入，但整體投資分析及公開資料授權仍未驗證。

## 綜合進場分歧處理與 8125 直連修復（2026-11-19 Asia/Taipei）

- 綜合規則升為 `entry-composite-v3`。可信、直接且短期的新聞多空並存會阻止偏多升級，但不單獨套用「普通」上限；其他三組因子一致偏空時仍可按規則下調。新聞為空明確保留 `no_news` 狀態。
- 單篇有強／中證據、直接指向本股、原文支持短線正負影響的混合事件，即使沒有淨方向分數也可列為新聞多空並存；傳聞、長期展望、產業間接及全球背景不觸發。
- 跨因子多空相反仍有普通級上限，續跌風險仍有不推薦級上限；每項回報 `cap_code`、前後級別與 `affected`。低於上限的原評級不會被抬高。首頁同列起評級別、方向調整、上限是否實際改級及最終級別。
- `entry-composite-v3` 納入評估輸入雜湊；回傳 composite version v3。首頁 JS SHA 前綴為 `9bec378e7bb8dc8b`。實站實測發現瀏覽器快取了舊 HTTP→HTTPS 301，首頁能載入但 API 請求仍走 HTTPS；所有前端 API URL 現加 `client_build=p6-httpfix-20261119-v1`，繞過舊路徑快取。
- 本機啟動器僅在 loopback runserver 程序設定 `DJANGO_DEBUG=1`，避免沿用 `.env` 的 `DJANGO_DEBUG=0` 導致伺服器再發 HTTPS 轉址；正式設定檔與資料庫未修改。最後重啟後 8125 網站 PID 22564、新聞 worker PID 9904。
- **瀏覽器實測**：新頁以 HTTP 直接載入 200；修正前首頁顯示「目前無法取得報價」，且伺服器記錄頁面 API 請求遭舊轉址升級為 HTTPS。加入 client build 後重新開頁，2330 台積電實際顯示 2,100 元、最後成交 13:30、保留最近有效報價提示；日線圖與最新日線摘要載入，進場評估為 v3 盤後參考，新聞區顯示偏多及近七日事件摘要。這確認了畫面訊息的根因與修復；不是盤中即時成交驗收。
- 無代理 API 驗收：2330（TWSE）與 6488（TPEX）的進場 API 均 200、評估已保存為 v3；兩檔新聞 API、盤中報價 API 均 200，股票代號／市場配對正確；搜尋 2330 與兩檔歷史 K API 均 200。資料屬收盤後參考，個股分鐘資料截至台北 13:31。
- 驗證：Python 3.12.14 聚焦 pytest **16 passed、10 warnings**；頁面／模型合併測試 **23 passed**（本機測試明確設 `DJANGO_DEBUG=1`）；前端回歸 **10 suites passed**；`manage.py check --database default` 無問題；`makemigrations --check --dry-run` 無 migration drift。警告是既有 Django `CheckConstraint.check` 棄用提示。
- 限制：新分鐘／指數同步回傳 `PUBLIC_DISPLAY_NOT_AUTHORIZED`，同步狀態為 partial；畫面與 API 明示使用已保存收盤後參考資料，不能稱為目前盤中即時刷新。舊 `/api/v1/quotes/6488/` 回 503（沒有可用盤後報價），首頁使用的 `/api/v1/intraday/quotes/6488/` 回 200。綜合模型仍無共同因子樣本外結果，信心待驗證。

## 下一交易日買入區間與日線回測：固定規則試用（2026-11-19 Asia/Taipei）

- 接入上市證交所及上櫃櫃買中心官方年度開休市表；按市場別及年度解析，失效／缺漏時不推測下一交易日。套用台北時間 13:30 前當日有效、收盤後／休市日找下一個官方交易日；基準日必須吻合該日期前一官方交易日。
- 新增 `next-session-zone-v1`：以同一日線來源 15 根連續 OHLC 計算 ATR(14)；前收為區間上緣、下緣為前收減半 ATR，向下對齊普通股合法價級距。日線過期、缺根、不完整或前一交易日不符時回「暫不提供」，不拿舊資料假裝下一交易日。
- 新增日線 walk-forward 回測：較早 70%／較晚 30%，固定參數；分別回報觸及、保守合理成交、往返手續費／賣出證交稅後同日收盤報酬、成交後最大不利幅度及缺少的下一交易日日 K。開盤向下跳空落在區間下方時取消計畫、不猜當日順序。回測狀態仍為「試用；研究中」，不宣稱信心或勝率。
- 首頁「明日買入區間」更新成「下一交易日買入區間」，依當前市場＋代碼載入有效日、基準日期、來源時間、區間、回測分期及失效條件；快速換股時舊回應不能覆蓋新股票。每 15 分鐘更新顯示，隱藏頁籤暫停。
- 根據串接審查補上回測快取的市場＋股票代碼＋完整日 OHLC 指紋；避免同市場、同來源、相同最新日期股票串用結果。頁面標題依有效日期即時區分「本日買入區間」及「下一交易日買入區間」。
- P6 MySQL 已保存日 K 實測：2330（上市）基準 11/18、有效日 11/19、區間 2,125–2,175 元；樣本外 59 筆、觸及 47、合理成交 39、成本後平均報酬 −0.56%、平均／最差最大不利幅度 −0.53%／−1.82%、缺少下一日 K 2 筆。6488（上櫃）區間 516–544 元；樣本外 50 筆、觸及 41、合理成交 38、成本後平均報酬 −0.44%、平均／最差最大不利幅度 −2.67%／−7.99%、缺漏 4 筆。數據沒有支撐正向進場優勢。
- 規則與契約見 `docs/next_session_buy_range.md`、`docs/api_contract.md`、`docs/architecture.md`；新增 `/api/v1/intraday/next-range/{symbol}/`，只讀本機 MySQL 已保存日 K，另外匿名讀取官方行事曆（程序內快取），不觸發行情抓取。沒有新增 DB model 或 migration。
- 測試：Python 3.12.14 全套 **177 passed、51 skipped、10 warnings**；聚焦區間／行事曆／頁面測試 **15 passed**；前端 **10 suites passed**；Django check 無問題、migration drift 為 0。新增固定 ATR／價級、觸及與成交分流、上下跳空、同日逆勢幅度、日期排序切分、缺日 K、快取不串股與延遲舊回應測例。51 項是需 disposable MySQL schema 的 opt-in tests，未觸碰 P6 正式 schema；詳見 `REVIEW.md`。
- 限制：回放 K 線無法證明委託簿排隊或實際成交，成本未計券商折扣、最低費、滑價、融資與零股；樣本只取資料庫現存約一年的單一 Fugle 日線；個股暫停／無交易等缺 K 已排除並計數。僅 8125 本機及兩檔資料局部驗收；整體功能仍未驗證。

## 綜合進場評級 v2 與實站驗收：局部完成（2026-11-19 Asia/Taipei）

- 接上共用上市加權指數 `IX0001`／上櫃櫃買指數 `IX0043` Fugle 分鐘 K；成交金額以 `BigInteger` 儲存、API／畫面明示新臺幣元，不當成股數或張數。
- 接上 TWSE T86 與 TPEx 官方每日三大法人；外陸資排除外資自營商，分開存投信及自營商（自行＋避險），不重加交易所彙總列。法人五日比率優先採同日期、同 provider 的 `DailyPrice`；缺項時改採一份完整未還原 Fugle 日 K 系列（成交量為股），不拼接不完整日期、不把分鐘張數混入日成交股數。分母不全時五日比率為 null 並列缺項。
- 新增 `entry-composite-v2`：綜合個股量價、大盤、法人、已保存的本股短期營運新聞；矛盾封頂普通，大盤放量走弱封頂普通，個股放量破低續跌封頂不推薦。保留個股量價暫估與綜合評級兩行；信心始終「待驗證」。
- 首次取得 2330／6488 的即時指數與分鐘 K 後，於 8125 實測：2330 台積電（TWSE／IX0001）10:17 分鐘資料，綜合暫估「普通」；6488 環球晶（TPEX／IX0043）10:18 分鐘資料，綜合暫估「極度不推薦」。兩檔均有 2026-11-18 官方法人明細及同源五日日 K 股數分母；說明與情緒因子均依所選股票更新。證據詳見本文件下方審查紀錄。
- 8125 瀏覽器畫面確認 2330 的四因子理由、日期、資料截至時間與獨立信心；修正五級色階仍固定顯示「尚未評分」的前端問題，使其依目前綜合評級標示。另修正 `RATE_LIMITED` 曾被 UI 誤說成資料庫故障，現在顯示節流提示並依 `Retry-After` 重試。搜尋、即時報價、日 K 圖與熱門清單仍在同一頁面可用。
- 2330 個股量價 v1 回測共有 49 筆（訓練 34、樣本外 15，至 2026-11-18）；entry-composite-v2 樣本外數為 0，尚無 point-in-time 新聞與共同因子歷史，沒有以現在新聞回填歷史或宣稱新聞增益。
- 檢查：Python 3.12.14 targeted pytest **24 passed**；完整 pytest **168 passed、51 skipped、10 warnings**（MySQL disposable DB opt-in 未啟用，51 項明確略過）；前端 regression **8 suites passed**；`manage.py check --database default` 無問題；`makemigrations --check --dry-run` 無 migration drift。10 個 warnings 為既有 Django `CheckConstraint.check` 棄用提示。
- 規則與 API 文件已更新於 `docs/intraday_entry_rules.md`、`docs/api_contract.md`；使用資料庫 migration `0013_institutionalflowsyncstate_institutionalflowdaily_and_more` 已套用於本機 P6 MySQL 8.4.11。
- **限制：**即使四項輸入存在，entry-composite-v2 仍是待驗證的可解釋暫估，不是回測合格或投資建議。官方法人基準目前為最近五個工作日；交易所假日及供應商更新時間由資料狀態處理，18:15 是服務重試時點，不是交易所保證公布時刻。此為 8125 局部實測，不等於整體產品已驗證。

## 南亞擴產事件辨識與跨稿去重：局部完成（2026-11-19 Asia/Taipei）

- 將南亞（1303）兩篇 Yahoo 報導依公司、彰濱廠區、玻纖布五廠及董事會投資決議辨識為同一項事件；不以金額或標題相似度單獨合併。兩篇原文入口均保留於同一事件卡，獨立事件數由 29 降為 28，直接事件由 4 降為 3。
- 事件證據標為「中」：可追溯的中央社具名供稿支持董事會通過擬投資，但本次沒有取得公司原始公告，故未升為「強」。輸出分開標示「報導稱董事會已通過」與「新廠、年產能仍屬規劃，未證明已開工或投產」；長期影響列明需完工、投產、客戶驗證及稼動率等條件，不把規劃當成訂單、收入或短期方向分數。
- 8125 `/api/v1/news/?market=TWSE&symbol=1303` 和瀏覽器 `/#news` 實測：南亞總評「待確認」；事件卡顯示兩篇原文連結、發布時間、首次取得時間、來源供稿者與支持句。卡片另設可展開的「新聞證據」及「短線進場信心」；進場信心為「待驗證」，沒有分鐘 OHLCV／樣本外校準就不提供評級或上漲機率。原報價仍由既有 Fugle provider 更新。
- 實測文章：Yahoo（供稿未標示）「南亞受惠投信連14買站上300元 擬斥資115億元建廠支應玻纖布強勁需求」及 Yahoo（供稿中央社）「南亞投資115億元興建玻纖布5廠 擴大電子材料布局」。資料庫中的兩篇正文均提及同一彰濱玻纖布五廠計畫，第二篇原文可追溯到中央社記者報導；未將外媒報導冒稱官方公告。
- 規則版本升為 `news-evidence-v6`，輸入快照依公司事件分組；即使標題／摘要改寫仍可用特定廠區、產品和廠別辨識此擴產事件。補充規則文件、API 契約及真實資料單元案例。
- 檢查命令：`pytest -q -p no:cacheprovider tests/test_news_evidence_indicators.py tests/test_stock_evaluations.py tests/test_yahoo_stock_news.py tests/test_global_news.py tests/test_pages.py` → **42 passed、9 warnings**；`node --check market/static/market/js/app.js`、`node tests/frontend_regressions.cjs` → **7 suites passed**；`manage.py check --database default` 無問題；`makemigrations --check --dry-run` → `No changes detected`。警告為既有 Django `CheckConstraint.check` 棄用警告。本輪沒有新增 migration。
- **限制／尚未完成：**目前僅確認這兩篇同一擴產計畫的資料，沒有連到南亞原始董事會公告；此局部驗收不代表其餘股票或所有語意改寫均已完成同案去重。其餘指定股票的逐檔新聞實測、跨全市場證據完整性及進場模型仍需分開驗收；沒有分鐘資料及可用樣本外回測，進場仍為待驗證。整體功能尚未驗證。
- 本批修改檔案：`market/services/news_evidence.py`、`market/services/global_news.py`、`market/services/stock_evaluations.py`、`market/static/market/js/app.js`、`market/templates/market/home.html`、`tests/test_news_evidence_indicators.py`、`docs/news_evidence_rules.md`、`docs/api_contract.md`、`docs/global_news_sources_and_rules.md`、`docs/architecture.md`、`TASKS.md`、`REVIEW.md`。

## 每股評估保存與證據更正：首版完成、盤中驗收受資料限制（2026-11-19 Asia/Taipei）

- 對 `Instrument(exchange, symbol)` 新增共用 `StockEvaluation` 最近結果／待辦，以及 `StockEvaluationRevision` 版本紀錄；migration `0010_globalnewsarticle_source_text_and_more` 與 `0011_stockevaluation_news_expires_at` 已套用於實際 8125 MySQL 8.4.11。新聞與進場評估分開記錄資料截至、評估時間、輸入 hash、規則版本、版號、計算次數及原因；保存近窗最早到期時間，最多保留各類最近 50 版。
- API 選股先回保存結果，同一來源指紋不重算；首次沒有結果顯示待評估並共用一筆 queue。來源同步新增／更正全球事件、個股 RSS、重大訊息或公司關聯主檔變更時，只排入有關聯且已有評估的股票；worker 每輪另檢查到期的七日窗。背景計算開始及提交前重新核對指紋，新聞到達時不讓舊工作覆蓋新版。行情逐筆更新沒有呼叫新聞評分。
- 評估規則升為 `news-evidence-v3`。全球政策動作方向只由來源內文證據判定；Yahoo 個股方向只由 RSS 內文（扣除照抄標題）判定。標題變體用足夠長原文指紋去重；相同 Yahoo 原文 URL 更正沿用單一文章列。正式展望保留期間且低信心；傳聞排除；公司否認時撤回原方向分數並記 `evidence_correction`。
- 8125 實站以 2881 富邦金做 2 批各 10 次 API 並行查詢（兩個獨立 HTTP client）。初次測量時背景來源同步使輸入改變，worker 將新聞版由 v1 更新至 v2，計算次數 1→2；等待完成後兩批各 10 次同為 v2、計算數穩定 2，進場為 unavailable v1／計算 1 次，未新增計算。早先 2330 首次無評估的 live smoke：10 次回應共用同一工作，完成後新聞 v1／計算 1 次、進場 v1／計算 1 次；再 10 次仍穩定。
- 8125 UI 已快速選換 2603 長榮 → 2618 長榮航 → 2881 富邦金。最後選中富邦金後，總覽和新聞頁均為 2881；富邦金 Yahoo 文章／官方公告以及全球市場事件沒有混入長榮內容。選股會立刻先顯示待評估，worker 完成後顯示 39 件、直接 14、間接 0、方向資料不足、證據不足；新聞與進場版各 1／計算 1 次。沒有設 browser paint 量測，未提供毫秒數。刻意延遲長榮回應後才釋放的前端回歸通過，舊回應不能覆蓋富邦金。
- 隔離標題農場測試：平實／聳動／問句三種 headline 使用同一正文，方向與信心一致、同一原文內文指紋只建立一個事件 key。原文為「公司已公布年增營收」時可偏多；同 URL 更正為「公司否認新增合約」後的實際 MySQL rollback 驗證：v1 偏多 score=1 且納入 → v2 待確認 score=null 且排除；舊版先標 stale；原因 `evidence_correction`，兩個計算版本都留在 revisions。測試 transaction 已完整回滾，未污染正式新聞。
- 另以 `work/verify_stock_evaluation_scheduling_rollback.py` 在正式 MySQL transaction 內建立隔離股票／事件後回滾：變更全球事件只排入有關聯股票 9Z91（queued），無關股票 9Z92 維持 ready；同一事件到七日窗期後新增一版，原因 `statistics_window_expired`、計算次數 3，事件已移出輸入 snapshot。所有 fixture 隨 outer transaction 回滾。
- 原功能實站 smoke：`/healthz`、`/readyz`、2881 搜尋、`/api/v1/intraday/quotes/2881/`、歷史、熱門排行均 HTTP 200。Fugle 報價 149.00、cached、來源時間 2026-11-18；歷史 60 根最新至 2026-11-18；OpenDataProvider 熱門排行 5 檔日期 2026-11-18。行情在此驗收為保存資料，非當刻新鮮上游行情。
- Python venv 3.12.14。最後完整 pytest **147 passed、50 skipped、7 warnings**；Django check／migration drift 通過，Node 語法檢查與前端回歸 7 suites 通過。MySQL opt-in pytest 嘗試 `CREATE DATABASE test_stock_p6_intraday` 收到 1044，`stock_p6_app` 無建立測試庫權限；未對網站資料庫執行 destructive pytest。該套件 50 項因此保持 skipped，新增 targeted queue／七日到期與更正案例改以正式 MySQL transaction rollback 驗證。
- **尚未完成／不可宣稱通過：**專案沒有確認收完的分鐘 K 資料或模型，故無法重送同一分鐘 K 驗證「只更新一次」，進場評估只保存「暫不評級」與分鐘 OHLCV、歷史同時段量能、續跌模型缺項；沒有同一分鐘 K 的實站測試。一般日線／報價也沒有分鐘 K 含意。兩個實際瀏覽器分頁同時開啟的手動驗收未做，以兩個獨立 HTTP client 及 MySQL row coalescing 驗證併發；整體網站與投資評級功能未驗證。
- 修改涵蓋 `market/models.py`、migrations `0010`–`0011`、評估／證據服務、全球新聞／Yahoo／重大訊息／公司主檔同步與背景 scheduler、API view、前端、`tests/`、`docs/`；新增 MySQL rollback 驗證腳本。完整審查見 `REVIEW.md` 2026-11-19 章節。

## Yahoo 個股新聞串接與信心判讀：已完成（2026-11-18 Asia/Taipei）

- 使用者搜尋並選定股票後，前端讀取該代號的本機新聞索引；首次或 RSS 快取逾 15 分鐘時，API 排入背景 worker 抓取 `https://tw.stock.yahoo.com/rss?s={代號}`，不讓查價請求等待外站。前端每 2.5 秒只輪詢目前選股；舊選股請求有 symbol／request-id 保護，不覆蓋目前畫面。
- 新增 Yahoo 個股 RSS 狀態與新聞資料表、migration 0009；migration 已套用於 8125 使用的本機 MySQL 8.4.11。保留 Yahoo 標題、摘要、發布時間、Yahoo 原文網址與可辨識供稿媒體；不抓取 Yahoo 文章全文。供稿媒體可從 RSS 摘要前綴辨識；沒有來源標記時明示「未標示」。56 筆既存條目已依相同規則回填：14 筆辨識為中央社、MoneyDJ、財訊快報或非凡新聞，其餘 42 筆標記「未標示」。
- 個股判讀為本機明確規則，不呼叫 AI：標題直指公司／官方別名或已知產業詞時才建立關聯；需有 RSS 摘要中的營運方向證據才納入整體情緒。輸出五級情緒及低／中信心；RSS 摘要證據將信心上限設為「中」。只有標題、摘要不足、多空衝突或關聯不明時顯示「待確認」並排除綜合情緒；產業影響標低信心且指出曝險未知。
- 8125 實際切換 2330 台積電→2618 長榮航→6488 環球晶：頁面清除／替換個股新聞；選中 6488 時自動排入 RSS，無需重新整理即更新為成功同步 23:31:06、HTTP 200、20 筆抓取、新增 0，顯示「無足夠資料／證據不足」。確認上櫃標籤為「上櫃普通股」、產業為半導體業。2330 頁面顯示真實 Yahoo 標題、供稿媒體、發布／首次取得時間及「閱讀原文」連結；例如「輝達擴大供鏈合作 點名台積電.鴻海等6台廠」因 RSS 摘要沒有可用方向性營運詞組，正確標為待確認、低信心，不納入該股綜合情緒。
- 逐檔實際 RSS 同步（全部 HTTP 200、每檔抓取 20 筆）：2330 台積電新增 6；2881 富邦金新增 12；2603 長榮新增 9；2618 長榮航新增 4；1216 統一新增 12；1240 茂生農經（上櫃）新增 0；6488 環球晶（上櫃）新增 0。新增 0 代表該 RSS 回傳內容未命中可保存的個股／產業關聯，不代表 Yahoo 來源故障。2330 後續一次成功同步為 0 新增、9 筆重複，驗證重複項不重複插入。
- 官方公司主檔已可供搜尋／關聯：資料日 2026-11-17，TWSE 1,099 列、TPEX 898 列；網站 active 普通股上市 1,089 檔、上櫃 898 檔。TPEX 股票搜尋與新聞 API 實測通過。
- 原行情搜尋、報價與日線 API 做了回歸：2330 股票搜尋／quote／history 回應正常；歷史日線由 FugleHistoricalProvider 提供。報價畫面在驗收中曾標示來源更新未完成或使用已保存資料；這不代表當下即時上游取價成功。6488 上櫃顯示 544 元、2026-11-18 最後交易時間 13:30，並標示已保存資料。
- Yahoo RSS 官方條款允許個人私人非商業使用，要求保留 Yahoo 股市標示、標題及合作媒體來源、RSS 摘要原樣展示並連結完整文章，且不得插入廣告；本機版本沿用 Yahoo 標題／摘要及 Yahoo 原文連結，供稿媒體若 RSS 未標示則明示未標示。僅供本機私人非商業用途；公開或商業使用須先取得授權。[Yahoo RSS 說明](https://tw.stock.yahoo.com/rss-help) · [Yahoo RSS 服務條款](https://legal.yahoo.com/tw/zh-hant/yahoo/terms/otos/index.html)
- 重新執行全套非 MySQL pytest：**140 passed、47 skipped、7 warnings**；47 項是 `RUN_MYSQL_INTEGRATION=NO` 時明確略過的 MySQL 整合測試；7 項為既有 Django `CheckConstraint.check` 棄用警告。Node 語法檢查通過、前端回歸 **6 suites** 通過；Django system check 無問題；migration drift 檢查為 `No changes detected`。`showmigrations market` 確認 0001–0009 已套用。8125 與 `GLOBAL_NEWS_WORKER` 重啟後均為 running／ready。
- 本階段局部整合完成，不宣稱「整體功能已驗證」。歷史 P1 純 Python 計算核心曾獨立驗證；整站、雲端與公開／商業新聞授權尚未驗證。使用者先前要求的分鐘量價、續跌降級、五級進場模型及 walk-forward 回測尚未在本階段完成。完整記錄見 `REVIEW.md` 新增的 Yahoo 驗收章節。

## 上市櫃重大訊息接入：局部完成（2026-11-18）

- 新增 `CompanyAnnouncement` 與 migration 0008；官方上市／上櫃每日 CSV 在既有新聞 worker 中分開同步，每 24 小時檢查，來源失敗保留舊資料並退避重試。依市場、公司代號、發布時間與標題保存；並不具備不同發布時間或不同標題的同一事件去重能力。
- 2026-11-18 15:42 台北時間實際首輪：上市 HTTP 200、94 筆新增；上櫃 HTTP 200、62 筆新增。僅有一輪，沒有第二次無人操作的實際紀錄。上櫃已有資料入庫，但網站上櫃股票搜尋尚未接入。
- 8125 實際查詢 2881 富邦金：可看到市場及代號對應的重大訊息、發布及首次取得時間，情緒標「待確認」，未計入綜合評級。連結是官方每日彙總 CSV，內容會更新，不是永久單篇原文；畫面已明示此限制。來源頁面依每日更新標示同步時間。
- 新增 `market/services/company_announcements.py`、`tests/test_company_announcements.py`，修改 `market/models.py`、`market/services/global_news.py`、`market/management/commands/run_global_news_scheduler.py`、`market/static/market/js/app.js`、`market/templates/market/home.html`。`manage.py migrate` 已在本機 P6 MySQL 成功套用 0008。非 MySQL pytest 128 passed、47 skipped、7 warnings；前端回歸 5 suites、Django check 與 migration drift 檢查通過。
- 未完成：Yahoo／其他媒體個股新聞、同一事件跨媒體去重、上櫃搜尋、全市場產業與情緒分析、統計期間／證據強弱；新聞首次取得之單篇永久原文連結；分鐘量價、進場建議、回測與指定七檔／快速連切／續跌案例實站驗收。整體目標尚未完成。

## 全市場主檔及進場建議擴充：進行中（2026-11-18）

- 新增 `CompanyProfile`、migration 0007、`sync_company_profiles`，以證交所 MOPS 上市／上櫃公司基本資料 CSV 手動匯入，保留市場、代碼、公司全名、簡稱、英文簡稱、官方產業代碼與資料日期；兩個 feed 都成功取得才進行交易式匯入。不刪除來源中消失的舊列。尚未接入週期排程與新聞判讀，產業代碼尚未轉成產業名稱。
- 實際匯入（資料日期 2026-11-17）：上市官方 1099 筆、上櫃 898 筆；網站 active 普通股上市 1089 檔，1089 檔與主檔代碼配對；現有網站 active 上櫃普通股為 0，故上櫃搜尋與配對尚未完成。官方公司列表包含網站不支援的項目，未應視為普通股數量。
- `manage.py migrate --noinput` 已在本機 P6 MySQL 套用 0007；`check --database default` 無錯誤、`makemigrations --check --dry-run` 無變更；`pytest tests/test_company_profiles.py` 為 2 passed、7 warnings。
- 未完成：台灣個股新聞與重大訊息擷取／關聯與去重、上櫃搜尋、新聞情緒統計、全市場規則、背景定期主檔更新、分鐘行情／續跌規則、回測及使用者要求的 8125 實站驗收。此階段不宣稱完成。

## 台灣個股新聞擴充進行中（2026-11-18）

- 本機匿名讀取上市、上櫃重大訊息 CSV 均回 HTTP 200；Yahoo `rss?s=2330` 與 `rss?s=2618` 各回 20 筆且內容不同。尚未接入資料庫或排程，亦未建立完整公司索引。
- 前端新增頁面可見時每 60 秒靜默讀取目前選股新聞、頁面重新可見時立即讀取；原有請求編號與取消機制保留。Node 前端回歸 5 suites 通過；`pytest tests/test_pages.py tests/test_global_news.py` 為 17 passed、7 warnings。尚未在 8125 實測自動顯示新稿。
- 待完成：兩類台灣來源接入及權利核對、公司與產業索引、事件去重及影響規則、三層展示、真實來源兩輪排程與七檔股票／延遲／競態／自動刷新驗收。不可將這次工作標為完成。

截至 2026-11-18（Asia/Taipei），v1.1 行情觀測室沿用既有 8125 Django／MySQL／Fugle 行情管線；本輪新增 Fed、ECB、BOJ、NVIDIA 官方新聞 RSS、MySQL 保存與獨立排程，並在關閉驗收網站分頁後實際觀察到第二輪同步。非 MySQL pytest **124 passed、47 skipped、7 warnings**；Django system check、migration drift check、Node 語法與 5 組前端互動回歸通過。即時行情、搜尋、換股及歷史日線另在 8125 實測；行情刷新狀態仍可能使用最後成功快取。雲端、公開行情授權、分鐘線與投資分析模型未因此驗證。

本文件區分「計算核心已驗證（歷史 P1）」、「行情／前端局部已驗證」與「整體產品已驗證」。P0–P6 紀錄完整保留；v1.1 移除線上計算 UI/API，不改寫過去各階段測試為現行產品能力。局部行情與版面通過不等於整體產品、公開雲端或資料授權通過。

## 全球新聞接入與 8125 實機驗收（2026-11-18）

### 完成內容

- 新增與行情 provider 隔離的全球新聞讀取與服務：匿名讀取四個官方 RSS／Atom，限制來源網域及 HTTPS 原文連結；短 RSS 摘要會在同一官方網域補讀文章正文。以 MySQL 儲存事件、來源文章、每來源同步狀態及同步 log；事件依標題正規化去重，來源文章依來源與 URL 去重。
- 新增獨立管理命令 `run_global_news_scheduler`，由 `ops/p6-local.ps1` 在網站 ready 後隱藏啟動。預設每來源 900 秒；瀏覽器關閉期間 worker 持續執行。PowerShell worker 明確設 `INTRADAY_QUOTE_MODE=disabled`，不依賴外層 shell 的行情模式；它只處理新聞資料，不執行行情呼叫。`ops/p6.ps1 status` 可確認網站和 worker 狀態，stop 會停止所屬網站及 worker，資料庫仍獨立運作。
- 新聞頁顯示來源、標題、繁中摘要、原始發布時間、最近成功同步時間與「閱讀原文」，兩種時間均以台北時間呈現。總覽依目前選股載入新聞情緒；理由指出可回查的公司／供應鏈證據，信心中／低；無證據的消息排除於個股綜合評級，並明示海外新聞情緒不等於外資實際買賣超。
- `2330` 台積電與 `2317` 鴻海目前有明確供應鏈規則；`3189` 景碩與 `3711` 日月光投控有部分證據規則。其他標的標示「資料不足」／「與本股關聯不足」；標題不足以證實的事件標示「待確認」。
- 新增 migration `0006_globalnewssyncstate_globalnewsevent_and_more`；本輪已套用於本機 P6 MySQL 8.4.11 的 `stock_p6_intraday`，未改行情表或 XAMPP MariaDB。

### 實際驗收結果

| 檢查 | 結果 |
|---|---|
| 8125 啟動狀態 | `http://127.0.0.1:8125/` 可開啟；`/healthz=ok`、`/readyz=ready`。Django PID 17644、`GLOBAL_NEWS_WORKER` PID 22700；MySQL 8.4.11 port 33308 ready。 |
| Migration／資料持久化 | `showmigrations market` 顯示 0001–0006 全部已套用。MySQL 實際有 95 篇來源文章、90 個去重事件、4 個來源狀態、8 筆同步 log。 |
| 第一輪啟動同步 | 2026-11-18 14:48:31–14:48:46（+08:00）：Fed HTTP 200 抓取／新增 15／15；ECB 200、15／15；BOJ 200、45／45；NVIDIA 200、20／20。 |
| 第二輪背景同步 | 網站驗收分頁全關閉且確認 IAB `tabs=[]` 後，worker 於 15:04:03–15:04:06 完成四來源第二輪：Fed HTTP 304、0 新增；ECB HTTP 200、15 抓取／0 新增／15 重複；BOJ 200、45／0／45；NVIDIA 200、20／0／20。其後重新開啟 8125，四來源最新成功時間仍正確顯示為 15:04:03–15:04:06，新增 0。沒有為展示而製造新聞。 |
| 真實事件與兩股判讀 | 官方 NVIDIA 原文標題為 “NVIDIA Expands Commitments With Supply Chain Partners to Support AI Infrastructure Buildout”，原始發布時間 2026-11-17（台灣顯示 2026-11-18 06:18）。畫面「閱讀原文」打開 NVIDIA Newsroom，標題完全相符；原文列出 Vera Rubin／Vera 已開始量產出貨、採用台積電 5nm／3nm／CoWoS，並指出 Foxconn 深化次世代 GPU 與網路平台合作。2330 為「偏多／信心中」，理由連結先進製程及 CoWoS 需求且聲明未披露台積電訂單金額；2317 為「偏多／信心中」，理由連結 GPU／網路平台合作及 AI 基建放量且聲明未披露鴻海訂單營收。 |
| 總覽隨選股更新 | 8125 實機切換 2317 時總覽為「偏多」；切換無足夠新聞關聯的 2601 時總覽變為「資料不足」。API 直接比對：2330／2317 各 1 則關聯新聞、偏多；2603／2303 為資料不足、0 則。 |
| 行情回歸 | `GET /api/v1/instruments/?q=2330|2317` 各回 1 筆正確股票；兩檔 intraday quote 都為 HTTP 200、`status=ok`、`data_mode=realtime`，2330 2175.00、2317 221.00，`refresh_status=cached`（顯示快取而非宣稱當刻新取）。兩檔 history 各回 HTTP 200、60 根／240 根已保存、FugleHistoricalProvider、2026-08-19 至 2026-11-17。前端換股／搜尋回歸通過。 |
| 程式及測試 | Python 3.12.14、Django 5.2.18、pytest 9.1.1、mysqlclient 2.3.0、Node.js v24.15.0、MySQL 8.4.11。完整非 MySQL pytest：**124 passed、47 skipped、7 warnings in 4.43s**。Django `check --database default` 無問題；`makemigrations --check --dry-run` 無變更。`node --check` 兩個檔案 exit 0，`node tests/frontend_regressions.cjs` → `frontend market regression checks passed (5 suites)`。 |

### 限制與待處理

- pytest 的 47 個 opt-in MySQL integration cases 未執行；本輪實際 8125／MySQL 持久化由已套 migration、API、來源狀態、文章／事件／log row count 與兩輪 log 證明。來源 timeout 保留舊資料及退避以 mocked 單元案例檢查，未在外站實際斷網注入。
- Fed、ECB、BOJ、NVIDIA 四源涵蓋跨區政策與 NVIDIA 產業供應鏈；並不代表全球新聞完整。個股規則只涵蓋 2330、2317、3189、3711 的有限線索。可見情緒是規則化的海外新聞影響判讀，不是投資建議或外資買賣超。
- 來源權利範圍依官方條款有限：NVIDIA RSS 條款限個人非商業用途；BOJ 重製亦限非商業且須標示來源。這一版供本機個人使用；公開／商用前須重新取得授權。Fed／ECB 仍須標來源及遵守各自使用條款。
- 已驗證 worker 在驗收網站分頁關閉後繼續執行；沒有強制令 Windows 整台休眠再喚醒。主機恢復補抓是依持久化 `next_attempt_at` 與 30 秒輪詢實作，未做 OS 休眠實測。個別來源逾時時保留資料／重試由單元案例驗證。
- 新聞更新與查價在不同程序；quote/history API 回應正常，但驗收回應標示 cached，不能視為同一刻成功向 Fugle 取到新報價。分鐘 OHLCV、法人實際買賣超、進場／持有模型、雲端部署、公開行情再散布授權及整體網站驗收仍未完成。**P1 計算核心已驗證（歷史紀錄）與本輪全球新聞／行情局部整合已驗證，都不代表整體功能已驗證。**

### 本輪主要修改檔案

新增 `docs/global_news_sources_and_rules.md`、`market/providers/global_news.py`、`market/services/global_news.py`、`market/services/news_analysis.py`、`market/management/commands/sync_global_news.py`、`market/management/commands/run_global_news_scheduler.py`、`market/migrations/0006_globalnewssyncstate_globalnewsevent_and_more.py`、`tests/test_global_news.py`。修改 `market/models.py`、`market/views.py`、`market/urls.py`、`market/templates/market/home.html`、`market/static/market/js/app.js`、`market/static/market/css/app.css`、`tests/frontend_regressions.cjs`、`tests/test_pages.py`、`ops/p6-local.ps1`、README、`PROJECT_PLAN.md`、`docs/api_contract.md`、`docs/architecture.md`、`docs/data_model.md`、`docs/acceptance_cases.md`、本文件與 `REVIEW.md`。`manage.py` 原有「# 主程式」標記保留。

## v1.1 行情觀測室初次改版紀錄（2026-11-18；全球新聞後續接入見上節）

### 完成內容

- 從交接 ZIP 完整解壓並閱讀全部 3 個原始項目：製作指令 TXT、含內嵌 CSS／JavaScript 的互動首頁 HTML、五頁製作計畫 PDF（逐頁檢視）。另有供檢視用的五頁 PNG 與 HTML 樣式／腳本摘出檔，並非 ZIP 原始項目。沿用目前 Django、既有資料庫連線、Fugle quote/history provider、cache、provider 節流及 last-good 流程，未複製原型中的示意行情、假新聞或預測數字。
- 首頁改為「總覽、量價與進場、全球新聞、持有策略」四分頁。總覽顯示目前選股即時／盤後資料、來源與日期、真實日 OHLCV 圖、成交量排行；無分鐘 OHLCV 時明示資料待同步，未用最後成交點合成分時走勢。
- 初次改版時，進場評級、明日區間、全球新聞、法人實績、基本面及回測未具來源／模型，當時顯示資料不足／暫不評級；全球新聞後續接入與驗收見上節，其餘仍未接通，沒有產生投資訊號。
- 從現行產品移除計算表單、計算說明頁、`market.services.calculator`、calculate API、專用 CSRF API 及舊計算測試。歷史 P1 規則／P0–P6 驗收保留並標示為歷史。
- 新增 `docs/v1_1_scope_and_sources.md`；同步現行 API、架構、驗收、主計畫修訂、README、部署說明、`TASKS.md` 與 `REVIEW.md`。沒有新增 migration；`manage.py` 仍以 `# 主程式` 開頭。

### 實際檢查結果

| 檢查 | 實際結果 |
|---|---|
| Python 3.12.14／Django 5.2.18／pytest 9.1.1／mysqlclient 2.3.0／Node.js v24.15.0 | 由實際執行環境讀得。 |
| `..\p5-venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=work\pytest-v11-final-20261118-a`，設 `RUN_MYSQL_INTEGRATION=NO` | **113 passed、47 skipped、7 warnings in 4.18s**。47 項均是明確停用的 MySQL 整合案例；警告為既有 Django 6 `CheckConstraint.check` deprecation。 |
| `manage.py check` | `System check identified no issues (0 silenced).` |
| `manage.py makemigrations --check --dry-run` | `No changes detected`；本輪沒有 migration／schema 變更。 |
| `node --check market\static\market\js\app.js`、`node --check tests\frontend_regressions.cjs`、`node tests\frontend_regressions.cjs` | 均 exit 0；`frontend market regression checks passed (4 suites)`。 |
| 既有本機網站 `http://127.0.0.1:8125/` | 僅重啟 Django 程序（PID 6920），未重啟資料庫或執行 migration；`/readyz=ready`、首頁 200、四分頁存在、計算器不再顯示。 |
| 實際 API smoke（Fugle） | 2330／2409 搜尋各 1 筆；quote 分別 2175.00／27.40、來源 `FugleRestProvider`、`data_mode=realtime`、交易日 2026-11-18、status=ok。2330 history 為 `FugleHistoricalProvider` 60 筆，2026-08-19 至 2026-11-17，OHLC 為字串、`volume_shares` 為整數；quote JSON 未含 `api_key` 欄位。 |
| 實際瀏覽器 390／768／1440 viewport | document 寬度分別 375／753／1425，沒有水平溢位；390／768 單欄，1440 圖表／進場欄約 70/30；總覽、量價與進場、全球新聞、持有策略均能切換。 |
| 初次改版時的新聞／策略與排行狀態 | 當時新聞及持有策略顯示資料不足；全球新聞後續接入見上節。成交量排行顯示其實際來源日 2026-10-15，不偽稱為 11-18 盤中熱門。 |

### 限制及待處理

- 直接 API smoke 初次成功；之後可見頁面輪詢曾回報來源更新失敗並保留 2330 最近有效報價，熱門股亦有多檔更新失敗。這證實錯誤狀態與保留行為可見，但本輪未查明間歇 Fugle／網路失敗根因，也未承諾固定更新間隔。
- 本輪設定 `RUN_MYSQL_INTEGRATION=NO`，避免在目前資料庫上建立／刪除 test schema；47 個 MySQL 整合案例列為 skipped，不能宣稱資料庫併發或持久性本輪通過。
- 分時分鐘 OHLCV、可公開／商用的新聞使用授權、法人流向、基本面、預測模型、walk-forward 回測、公開 Fugle 授權、Linux TLS、Docker 與雲端部署仍未接通或未驗證。**行情及新聞局部已驗證不等於整體網站已驗證。**
- 初次全測試使用 Windows 使用者 Temp 路徑時因 WinError 5 有 8 個測試在 tmp fixture 初始化失敗；改用專案 `work/` 下獨立 `--basetemp` 後全套非 MySQL 測試結果如上。第一次頁面測試亦曾因 assertion／WhiteNoise streaming response 使用方式不符而失敗；修正測試後 14 個 API／頁面案例通過並納入後續全套結果。

### 修改檔案

主要修改：`README.md`、`PROJECT_PLAN.md`、`TASKS.md`、`REVIEW.md`、`.github/workflows/disposable-mysql84.yml`、`docs/api_contract.md`、`docs/architecture.md`、`docs/acceptance_cases.md`、`docs/calculation_rules.md`、`docs/deployment.md`、`docs/p3_acceptance_cases.md`、新增 `docs/v1_1_scope_and_sources.md`、`market/views.py`、`market/urls.py`、`market/page_views.py`、`market/middleware.py`、`market/models.py`、`market/migrations/0001_initial.py`、`market/templates/market/base.html`、`market/templates/market/home.html`、`market/static/market/css/app.css`、`market/static/market/js/app.js`、`tests/test_api.py`、`tests/test_pages.py`、`tests/test_intraday_provider.py`、`tests/test_frontend_regressions.py`、`tests/frontend_regressions.cjs`、`market/__init__.py`。移除現行產品的 calculator 模組／頁面與專用舊測試。

## 歷史 P5 TLS hostname identity 續作（2026-10-14）

- production `config.settings` 改由 `config/database_tls.py` 集中建立 TLS 選項：`DEBUG=False` 必須提供可讀 CA 檔並明確使用 `VERIFY_IDENTITY`；開發模式可沿用無 TLS，或明確選 `VERIFY_CA`。`.env.production.example`、Render 與管理者工作站文件均同步為 `VERIFY_IDENTITY`。
- 新增 `compose.mysql-tls-test.yaml`、`tests/generate_mysql_tls_test_certs.sh`、`tests/mysql_tls_identity_probe.py`，並擴充手動 `.github/workflows/disposable-mysql84.yml`。探針建置同一 Dockerfile，記錄 mysqlclient／Connector/C 版本、extension 路徑、`ldd` TLS/MySQL 動態連結庫；在隔離 MySQL 8.4.11 `require_secure_transport=ON` 中驗證正確 CA+hostname、錯誤 CA、同 IP 錯誤 hostname、停用 TLS。錯誤 CA／hostname 僅接受 client TLS 驗證錯誤碼 2026，停用 TLS 僅接受 server error 3159；一般連線／DNS／認證／DB 錯誤不會計為通過。每個 negative 前後皆重建正確 encrypted session。測試保留 `.env.production.example` 的盤後 `MARKET_DATA_AUTO_REFRESH=1`，不觸發行情 API；Fugle mode/key 與公開行情授權關閉，Compose 指定 `--env-file /dev/null`、Django 設 `PYTHON_DOTENV_DISABLED=1`，不讀本機 `.env` 且不發布 port。
- 實際本機檢查：Python 3.12.14、Django 5.2.18、mysqlclient 2.3.0、pytest 9.1.1；本機 Windows venv `MySQLdb.get_client_info()` 回 `3.4.9`、extension 為 Windows `.pyd`，這不是 Docker Linux runtime 證據。`PYTHON_DOTENV_DISABLED=1 ..\p5-venv\Scripts\python.exe -m py_compile config\database_tls.py tests\test_database_tls_settings.py tests\mysql_tls_identity_probe.py` 成功；同一環境執行 `-m pytest -q -p no:cacheprovider tests\test_database_tls_settings.py tests\test_calculator.py` → **69 passed, 7 warnings in 0.21s**。另以 production dummy env 匯入正常 `config.settings`、`django.setup()` 並讀取 `OPTIONS.ssl_mode`，回 `VERIFY_IDENTITY`；沒有連資料庫。單獨 settings tests 為 **13 passed, 7 warnings in 0.12s**。警告均為既有 Django 6 `CheckConstraint.check` deprecation。
- 真正 Linux／Docker runtime probe 尚未執行：此工作區沒有 Docker、GitHub CLI 或 YAML parser；專案尚無自有 GitHub repository／runner，且沒有 Aiven endpoint／CA。不得把上述 unit tests 標記為 TLS handshake 或 hostname 驗證通過。待使用者建立專案專用 private repository 後，手動執行 workflow；TLS probe 通過後仍須對實際 Aiven endpoint／CA 另行驗證。
- 修改檔案：`config/database_tls.py`、`config/settings.py`、`.env.production.example`、`tests/test_database_tls_settings.py`、`tests/mysql_tls_identity_probe.py`、`tests/generate_mysql_tls_test_certs.sh`、`compose.mysql-tls-test.yaml`、`.github/workflows/disposable-mysql84.yml`、`docs/deployment.md`、`docs/p5_acceptance_cases.md`、`docs/p5_external_preflight_2026-10-12.md`、`README.md`、`TASKS.md`、`REVIEW.md`。
- This is deployment-preflight preparation only. **計算核心已驗證** does not mean **整體功能已驗證**; P5 TLS identity, Linux/Docker, Aiven and Render remain pending; no P7 work started.

## P6 開盤實測與 OUI01 來源提示版面修正（2026-10-14）

- 實測由單次排程於台北 09:07 觸發；服務恢復後觀察兩組本機只讀聚合視窗。**09:00 精確瞬間沒有觀測紀錄**。夜間 60 秒觀察依使用者要求跳過，不列為通過。
- 09:10:05–09:11:35（90.022 秒）觀察 5 檔熱門股、30 次 provider quote claim；聚合最小間隔 2.001 秒。trade_date/provider_date 為 2026-10-14。視窗共記錄 36 個本機 quote API GET，無法歸因單一瀏覽器。
- 09:13:21–09:15:21（120.013 秒）觀察 6 檔（加查詢股 2330）、30 次 quote claim；聚合最小間隔 2.002 秒，共 39 個本機 quote API GET。報價有實際變價並套用：2409 34.50→34.55；2330 2,505→2,510→2,515→2,520。手動改 2330 為 2,500 後觀察 50.096 秒，行情持續更新但買價不被覆寫；換股保留先前買價並停止跟隨。
- 觀察到選中股更新約 6–18.33 秒；2409 的 6–13.2 秒區間含手動重新載入，不是純輪詢頻率。非選中熱門股多約 18–21.5 秒，但受共享退避影響，2409 曾達 37.57 秒。這是當時資料與請求量的實測，不是每檔固定更新承諾。
- 期間有一次 quote upstream connection failure，之後恢復；2330 history 第一次失敗時保留舊 241 根，兩次受控重試受到共享 rate limit。停止檢驗頁 live polling 後，09:20:13 一次受控重試成功，完整 241 根更新至 2026-10-13，錯誤旗標清除。資料證據見 [開盤驗收 JSON](docs/p6_opening_acceptance_2026-10-14.json)。
- OUI01：原 621px viewport 跟隨→過期時，提示換行使張數欄位移動 19.031px。僅調整 `app.css` 的 `#price-source-hint` 最小高度（一般 8.7em、>900px 12.4em），內容仍可自然展開；390／621／768／1440px 的 follow、expired、failure、recovered、manual 五狀態均不裁切、不產生水平溢位。最大欄位相對幾何差依寬度為 0.000023／0.052094／0／0px；焦點、selection 及來源快照保留。詳見 [OUI01 幾何證據](docs/p6_oui01_geometry_2026-10-14.json)。
- 交付前發現 8125 的舊 IAB 分頁及新分頁都沒有重新請求同一路徑 CSS，computed `min-block-size` 仍為 0px。於 `base.html` CSS 與 `home.html` JS URL 加來源 SHA256 前 16 碼 query version（CSS `2fa4589732e3530e`、JS `3fd763d3ce7a2fd0`）；Django production manifest hashed path 保留，無定時刷新或額外大型資源請求。CSS／JS bytes 未變，完整 SHA256 分別為 `2fa4589732e3530e590f3304ab5170c1ccd81a57c0d008ca81dbe8e245f097f3` 與 `3fd763d3ce7a2fd06d0f395a09e209a056f05514ff10ee976dac501097c8fa9f`。
- 實機核對已通過：檢驗端重啟 8125 後於 1280×720 IAB 重新載入，CSS URL 為 `/static/market/css/app.css?v=2fa4589732e3530e`、JS 為 `/static/market/js/app.js?v=3fd763d3ce7a2fd0`；computed `min-block-size=162.688px`、實際提示高度 `162.6875px`，不再是舊版 0px。可用 Fugle 模式未輸出 key。證據見 [資源快取實機驗收 JSON](docs/p6_static_asset_cache_acceptance_2026-10-14.json)。
- 版本 URL 的來源一致性測試：Python 3.12.14／Django 5.2.18／pytest 9.1.1 執行 `..\p5-venv\Scripts\python.exe -m pytest tests\test_pages.py -q` → **8 passed, 7 warnings**；Node.js v24.15.0 的 `node --check market\static\market\js\app.js` exit 0，`node tests\frontend_regressions.cjs` 顯示 `frontend regression checks passed`。審查端亦以 dummy env、DB port 1 執行 8 個頁面測試，未連資料庫／打行情，8 passed、7 個既有警告；XML 留於排除封包的 `work`。
- `node --check market/static/market/js/app.js` 及 `node tests/frontend_regressions.cjs` 均通過；檢驗端 36 個前端案例 0 failure。OUI01 與資源 URL 修正未更動後端來源、API、輪詢、migration 或資料表，先前 208 項後端／整合套件沿用已獨立通過結果。
- 最終封裝已完成：`MANIFEST.sha256` 採每行「小寫 SHA-256、兩個空格、相對 POSIX 路徑」，列出 116 個來源檔；ZIP 共 117 個 entry（含 manifest）。CRC、逐檔 manifest hash、私密值掃描、主計畫／計算核心 protected hash、CSS／JS 版本碼一致性都通過。獨立核包比對 116 檔均一致，禁入檔／source mismatch／private value 均為 0，主計畫及 calculator 未變。`SHA256SUMS.txt` 內五項檔案 hash 全部相符；複製到今日桌面日期資料夾的六個檔案逐一比對 hash 全部一致。ZIP 排除 `staticfiles/` 舊生成快取；未執行 `collectstatic`，沒有打包該快取。詳細 ZIP SHA 與名稱列於同資料夾 `交付說明.md`、`交付核對結果.json`。
- 限制：quote 的成交年齡同時受最後成交不活躍與來源／本機約 1 秒時鐘差影響，不能當成網路延遲。偶發連線失敗及共享限流會保留舊資料；無全年休市日曆，也不保證免費來源不中斷。個人 Fugle key 僅用於本機檢驗，公開授權仍為 false。夜間觀察跳過、09:00瞬間無實錄；P5 TLS／Docker／雲端部署尚未執行，P7 未開始。

## P6 NCL01 收盤快取跨午夜與週末（2026-10-14）

- 修正正式收盤 quote 在午夜後因來源日期變舊而每 TTL 重抓的問題。只有有正的最後成交價、weekday provider/trade date 相符、`is_close=true`、非延遲及非試撮的快取，才保留至下一個平日 09:00（Asia/Taipei）；期間不改日期、價格或 `fetched_at`，09:00 再確認。
- 失敗、延遲、試撮、無成交、未知／不相符日期會解除保留並按 TTL／共享退避重試。前端亦於 09:00 標記舊報價、停用套用並恢復輪詢；遇到失敗／延遲／未知狀態時釋放先前 hold。09:00 是專案排程點，不代表交易所開市；目前未配置交易所休市日曆。

| 命令／檢查 | 實際結果 |
|---|---|
| `..\p5-venv\Scripts\python.exe -m pytest -q --tb=short tests\test_market_close_window.py` | Python 3.12.14、pytest 9.1.1：**18 passed, 7 warnings in 0.08s**。 |
| `powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File work\run_ncl01_mysql.ps1` | MySQL 8.4.11、Django 5.2.18、mysqlclient 2.3.0：**7 passed, 10 warnings in 1.91s**；含午夜／週末兩種 MySQL cache 時序及失敗／延遲分支；test schema/account 均已清除。 |
| `node --check market\static\market\js\app.js`; `node --check tests\frontend_regressions.cjs`; `node tests\frontend_regressions.cjs` | 全部 exit 0；`frontend regression checks passed`。 |
| `ops\p6-db-snapshot.py` 前後快照 | MySQL 正式 schema 11 張 app table 的 row count、欄位 SHA-256、完整內容 SHA-256 全數相同。摘要證據見 [NCL01 檢查 JSON](docs/p6_ncl01_check_2026-10-14.json)。 |

第一次使用正式 app 帳號建測試 schema 因 MySQL 1044 權限錯誤而在案例執行前中止，沒有改動正式資料；改用一次性、最低必要授權的測試帳號後完成上述案例並清除。獨立檢驗端已針對最終來源版本全套回歸 **208 passed、11 warnings**；16 個後端專項及 32 個 JS 案例、4 個換股掛載案例也全通過，11 張正式資料表指紋相同。

真實夜間 60 秒觀察未執行、不列為通過；其後 09:07 開盤實測、OUI01及資源版本 URL 獨立複驗已通過。最終 ZIP／MANIFEST／checksums 已交付並等待檢驗端核包；雲端 TLS、Docker build、部署及上線操作仍待後續 P5 驗收。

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

## P6 歷史來源、資料範圍揭露與本機 Fugle 啟動（2026-10-13）

- 歷史 API 新增 `available_count`、`available_start_date`、`available_end_date`，表示完整保存資料；既有 `count`／`start_date`／`end_date` 繼續表示本次 limit 子集。前端分別顯示來源、完整快取範圍、圖表範圍、刷新錯誤碼及可重試秒數。上游失敗但有舊資料時仍顯示舊圖並明確警告；請求無資料時顯示來源與錯誤，不留下另一檔股票的舊列。
- 計算說明頁依 provider 模式揭露歷史來源：Fugle 模式顯示 `FugleHistoricalProvider` 及私人／不可推論公開授權的範圍；其他模式說明 TWSE 盤後 CSV。熱門排名仍是 TWSE 日成交量資料。
- `ops/p6-local.ps1` 新增 process-local `-IntradayMode fugle`（同時支援 inherit／disabled／fixture）。模式只傳給該 Django 子程序，啟動腳本恢復呼叫端環境；key 繼續由後端 `.env` 讀取。8128 綁定 loopback，沒有碰 8125、P5、XAMPP 或 3306。

### 本次實際檢查

| 命令／檢查 | 實際結果 |
|---|---|
| `node tests/frontend_regressions.cjs` | `frontend regression checks passed`；包含 Fugle provider 標示、完整／圖表日期分開、保存資料更新失敗及 retry 文字、切股請求失敗不殘留舊股票列。 |
| `& '..\p5-venv\Scripts\python.exe' work\run_p6_mysql_tests.py` | Python 3.12.14／Django 5.2.18／mysqlclient 2.3.0／pytest 9.1.1／MySQL 8.4.11：**188 passed, 11 warnings in 6.69s**；test schema 與測試帳號測後均不存在。 |
| `manage.py check`；`manage.py makemigrations --check --dry-run` | `System check identified no issues`；`No changes detected`。 |
| PowerShell AST parse；`git diff --check` | PowerShell parse passed；diff whitespace check 無錯誤。 |
| `ops\p6-local.ps1 start -Port 8128 -IntradayMode fugle -PythonPath ..\p5-venv\Scripts\python.exe` | PID 10364 啟動；`/healthz=ok`、`/readyz=ready`。首頁 HTML 為 `data-intraday-mode="fugle"`。 |
| `GET /api/v1/history/2330/?limit=60`（8128） | API 回 60 筆；來源 `FugleHistoricalProvider`；完整 cache 241 筆、2025-10-14 至 2026-10-12。本次來源刷新失敗 `UPSTREAM_CONNECTION_FAILED`，已保存日線仍回傳並揭露失敗；不記為本次上游刷新成功。 |
| `GET /api/v1/intraday/quotes/2330/`（8128） | source=`FugleRestProvider`、mode=`realtime`、status=`ok`、refresh_status=`cached`、trade_date=`2026-10-13`；API 欄位中未包含 key。 |
| `GET /calculation-guide/`（8128） | Fugle 模式顯示 `FugleHistoricalProvider`；未顯示「盤後報價及歷史日線來自 TWSE」的錯誤模式說明。 |

獨立 HUI01／QSW01 GUI、嚴格隔離188+10已通過；11表測試前後指紋一致且測試schema/account清除。61.56秒收盤後觀察cache／ProviderControl不變。持久runtime、11表完整內容備份還原、DB restart及入口獨立複驗完成；整體网站仍未標示完整驗證。

## P6 換股行情明細重新掛載修正（QSW01；2026-10-13）

- 獨立 GUI 已確認歷史來源／完整與圖表範圍／`UPSTREAM_CONNECTION_FAILED` 和舊資料保留提示，也驗到 2330 報價套用、手動改價停止跟隨及換股保留手動價格。
- 繼續檢查時發現換股後 `quoteDetails` DOM 被清空，但 `state.quoteDetailRows` 仍保留已脫離 DOM 的節點，後續 render 只改那些舊節點，行情摘要因此空白。
- 新增 `clearQuoteDetails()`，統一清除 DOM 與 keyed node map；`selectInstrument`、`clearSearchSelection` 都改用這個清除路徑。
- Node 回歸新增實際呼叫兩次換股、清空、再選股的流程，驗證價格／交易日期、每個 detail row 的 `parentNode`、舊節點 detached、重新選取建立且掛載新節點。

### 修正後檢查

| 命令／檢查 | 實際結果 |
|---|---|
| `node tests/frontend_regressions.cjs` | `frontend regression checks passed`；包括 2330→2409→2883→清空→2330 換股流程。 |
| `node --check market/static/market/js/app.js`；`node --check tests/frontend_regressions.cjs` | 均通過。 |
| `ops\p6-local.ps1 stop -Port 8128` | 回報 stopped；停止前記錄的 Python launcher PID 10364 與 netstat listener PID 9952 不同；停止後兩個程序均不存在、`127.0.0.1:8128` 無 LISTENING。runbook 實際釋放了 Windows venv 啟動的監聽程序。 |
| 獨立重驗 | 嚴格隔離188+10全通過、11表hash一致、測試schema/account清除；QSW01真實換股、清空、HUI01幾何及61.56秒收盤後觀察完成。觀察不等於盤中真實更新頻率實測。 |

此修正不修改行情／試算資料、資料庫 schema、migration 或 P5/XAMPP。8128 已停止供獨立 MySQL 全套使用；不開始 P7 或雲端發布。

## P6 行情期限提示修正與最新回歸（2026-10-13）

- 熱門股最後有效盤中行情到達 `expires_at` 後，前端以獨立計時器立即重畫並改標「最後有效即時行情／行情已過期」；不必等另一個請求成功。隱藏頁面取消計時器，切回頁面先重判並更新狀態。熱門列及按鈕沿用 keyed DOM，不移動焦點或重建整列。
- 新增 `ops/p6-local.ps1` 供 PowerShell 本機 start/status/restart/stop/check；只 bind loopback，檢查 healthz/readyz，PID 與啟動時間需相符才停止程序，不會自動 migrate。
- 私人 Fugle provider／MySQL cache 已有實際驗證：live history API HTTP 200，回傳 60 根日線（2026-07-16 至 2026-10-12）；quote API HTTP 200、`source=FugleRestProvider`、`data_mode=realtime`、交易日 2026-10-13。key 留在後端，不出現在 API／前端。獨立瀏覽器以 Fugle 模式重新載入及最後 UI／期限複驗仍待回覆。
- 官方 TWSE 同步寫入 P6 隔離 MySQL 8.4.11；資料筆數與最新交易日見本輪 REVIEW 記錄。XAMPP 3306 未觸碰。

### 最新檢查結果

| 命令／檢查 | 結果 |
|---|---|
| `node tests/frontend_regressions.cjs` | 通過；含即時行情期限到達、隱藏分頁恢復重判與 DOM 列／按鈕身分維持。 |
| `& '..\p5-venv\Scripts\python.exe' manage.py check` | System check identified no issues。 |
| `& '..\p5-venv\Scripts\python.exe' manage.py makemigrations --check --dry-run` | No changes detected。 |
| `& '..\p5-venv\Scripts\python.exe' work\run_p6_mysql_tests.py` | Python 3.12.14、Django 5.2.18、mysqlclient 2.3.0、pytest 9.1.1、MySQL 8.4.11：**188 passed, 11 warnings in 10.79s**；`test_stock_p6_intraday` 與暫時測試帳號測後均不存在。 |
| `ops\p6-local.ps1` 啟停／重啟 | 以 P6 Python 3.12 venv 在隔離測試 port 8127 啟動：`healthz=ok`、`readyz=ready`；`check` 無系統錯誤且 migration 無 drift；restart 後新 PID 重新 ready；stop 後 TCP 8127 不再監聽。另以測試 TCP listener 占用該 port，確認 start 拒絕且 listener 保持，stop 不停止未受管理 listener。 |

第一次直接以應用帳號建立測試 schema 時收到 MySQL 1044 權限錯誤；主庫未被刪除或清空。改用既有隔離測試 wrapper 建立一次性測試帳號／`test_` schema，完成後清除兩者，全套結果如上。`manage.py test` 不負責本專案 pytest 案例；該命令回報 0 tests，正式回歸入口為 pytest wrapper。Django 棄用與 staticfiles 警告共 11 項，未造成失敗。

## P6 版面穩定與介面精簡（2026-10-13；獨立檢驗待確認）

- 報價細節使用固定 keyed DOM，熱榜依 symbol 重用列與按鈕；背景輪詢更新文字不重建整區。過期、失敗、無成交及來源冷卻仍以可見文字呈現。
- 1440／768／390 CSS viewport 的新模板預覽均無水平溢位；390px 買價輸入框由錯誤的 192px 高修為 44.125px。焦點樣式、長中文換行及表單版型已檢查；reduced-motion CSS 存在，OS 偏好模式未能模擬。
- 新首頁將長操作說明集中到既有計算說明頁，價格套用／跟隨停止、搜尋、預算與股數限制、費率輸入、資料來源及錯誤／過期提示均保留。計算說明已改正盤後／盤中／示範來源範圍。
- 獨立檢驗端用新版短文模板於 1440×900／768×1024／390×844 完成正常→失敗→恢復，9 個 settled samples 的幾何、scroll 差異均為 0；焦點／輸入選取保持。另在 1280px fixture 量得熱榜列表最大差異 0.021px。其後發現 hot quote 過期標籤延遲，已修正並通過假時鐘 Node 回歸；後續HUI01／QSW01 GUI通過；盤中連續變價節奏另待實測。

### 實際檢查

| 命令／檢查 | 結果 |
|---|---|
| `node --check market/static/market/js/app.js` | exit 0 |
| `node --check tests/frontend_regressions.cjs`；`node tests/frontend_regressions.cjs` | exit 0；frontend regression checks passed |
| `& '../p5-venv/Scripts/python.exe' -B work/run_p6_mysql_tests.py` | Python 3.12.14、Django 5.2.18、MySQL 8.4.11；169 passed、8 warnings in 11.23s；test schema/account 測後均 absent |
| IAB 新模板正常畫面 | 1440x900 雙欄、768x1024 單欄、390x844 單欄；文件寬分別 1425／753／375px，均未水平溢位；熱門排名 5 檔 |
| IAB 1280x720 fixture 更新狀態 | 可讀到成功／過期／恢復狀態；高度變化最多 0.021px；scrollY、buy-price focus/value/selection 未變 |

### 目前驗證限制

- IAB 沒有提供切換 `prefers-reduced-motion` 作業系統偏好的能力；只確認 CSS 降低動態規則存在。
- 新文案模板尚未在失敗／恢復狀態下以三種 viewport 完整量測；舊 8125 服務的模板快取尚未更新。本機截圖於 IAB 直接檢視，未匯出 PNG。
- 這一子項只驗證 P6 UI 的正常視圖及局部 fixture 更新；不代表 live 行情或整體功能已驗證。

## 計畫收斂順序（2026-10-13）

依最新授權與既有 P6/P5 範圍，接續順序為：

1. 完成本節版面穩定與內容保留獨立驗收。
2. 私人本機驗證 Fugle 即時報價與真實歷史資料 provider/cache/圖表；key 只由後端從忽略的 `.env` 讀取。個人 key 及權限不作公開行情再散布依據。
3. 在目前選中股與 hot5 去重範圍，實測免費更新節奏及服務額度，再按結果選擇最小必要最佳化，不為使用 WebSocket 而新增 WebSocket。
4. 完成本機操作驗收、可重現啟動／停止／重啟、設定診斷及交付包。
5. 完成網站本機完整獨立驗收後，再處理既有 P5 免費雲端部署與驗收；公開版只使用授權盤後 TWSE 資料，發布置於最後。

檢驗端於 2026-10-13 回報 Fugle key 存於忽略 `.env`，且官方 quote/history 權限已核實。這項資訊解除 key／權限準備阻礙，但沒有替代真實 API、瀏覽器功能或整體網站驗收。發布仍最後執行；不得輸出 key、在公開版使用個人即時／歷史權限、接受新條款或產生費用。沒有新增 P7、會員、自選股、ETF、上櫃股或付費功能。

## P6 REST 缺陷修正、官方日資料與重新驗收（2026-10-13）

- RUF01：Retry-After 保留完整 deadline；quote 與排名計時器分段等待，單次不超過 2,147,000,000ms，到點後重算，不會提早送上游請求。隱藏分頁停止計時，恢復後仍尊重剩餘冷卻。
- RUF02：熱門股只保存新鮮有效的即時／正式收盤行情；no-trade、過期、失敗回覆不覆寫最後有效價格。畫面同列最後有效行情時間及刷新狀態，無有效即時價時才顯示清楚標示的官方日收盤價。
- RUF03：靜默輪詢成功／失敗仍更新可見狀態。一般即時報價到期時停用套用按鈕；台北當日、非延遲且日期相符的正式收盤報價不因 expires_at 被停用，排程回呼會核對報價物件是否已替換。延遲收盤、舊日期收盤仍遵守 TTL；點擊過期行情保留買價、更新提示並排入重查。
- RUF04：熱門排名每 90 秒重讀，切回可見分頁時立即重讀；伺服器 hot API 共用 P4 refresh_if_needed 租約、冷卻與當日完成狀態。失敗保留上次成功排名；成功空結果清空排名並停止已移除標的 polling。
- P6 官方日行情同步只連隔離 MySQL 8.4.11 的 stock_p6_intraday（127.0.0.1:33308）。讀回 1,083 筆 OpenDataProvider 日行情，最新日期 2026-10-12；hot API 回五檔，2330 history 回 1 筆。未造資料。
- 本機瀏覽器以 FixtureIntradayProvider 驗證：demo 價 123.50，TTL 到期後停用套用並顯示暫停，後續靜默更新回報恢復狀態；手動 125.00 保留，試算買進總支出 125,178.00、每股成本 125.1780、兩平價 126.00。
- 這次 RUF 驗收只涵蓋計算核心、P6 REST／MySQL 及本機 demo UI，沒有執行 live quote/history、公開行情展示、長期歷史回補、WebSocket 或雲端驗收。檢驗端後續確認個人 quote/history API 權限，但這不改變當時未呼叫 live API 的結果。沒有開始 P7。

### 實際檢查

詳見 REVIEW.md「P6 RUF01–RUF04 最終獨立複驗」。Python 3.12.14／Django 5.2.18／pytest 9.1.1／MySQL 8.4.11：最新來源 169 passed、8 warnings in 11.39s；Node.js v24.15.0 前端回歸及獨立 17 項 RUF runner 通過；嚴格隔離及 fixture GUI 通過。Django check 無問題、makemigrations 無變更；HTTP healthz／readyz、hot／history API 已核對。

## P6 RUF 驗收當時安排的下一子項（現已接續）

RUF 獨立複驗通過後，接續版面穩定工作；基準是正常→失敗時行情區 +109.26px、熱門區 +45.14px、頁面捲動 +45.33px。實作與本機 1440／768／390 正常畫面量測已完成，狀態更新量測、限制及獨立驗收狀態見本文件開頭與 `REVIEW.md`。無 P7 或 P5/XAMPP 變更。
## P6 後端反例修正（2026-10-13；獨立複驗通過）

- F01：`IntradayQuoteCache.last_attempt_at` 改為 nullable 且無自動時間預設，新增 `market.0004_intraday_cache_attempt_nullable`；未改寫歷史 `0003`，P5 `QuoteCache` 欄位不變。盤後只在 `is_close=true`、非延遲、provider 日期為當日時凍結；延遲／舊日期成功回應依設定 30 秒（允許 5–600 秒）重試，失敗依共享退避重試。
- F02：成功回應只清除不晚於該次請求的 provider 退避；多個在途失敗依最晚 deadline 更新全站冷卻，不讓短 timeout 覆蓋既有長 429。MySQL 測試覆蓋長後短與短後長兩種順序。
- F03：Fixture 日期改用 Asia/Taipei；示範價改為合法級距 `123.50`，新增 UTC 跨日及直接呼叫既有 calculator 的回歸案例。計算核心未修改。
- F04：相對 Retry-After 從收到失敗時起算；HTTP-date 保存並使用來源絕對期限。服務層保留可表示的 90 日值，並以失敗接收時間作 datetime 安全飽和基準。`last_attempt_at` 仍記錄請求開始時間。測試延遲 10 秒收到 600 秒退避、HTTP-date、極大數值及 MySQL 落庫結果。
- Provider REST 活躍標的上限與五檔產品自選／展示數量分開；預設 50、可設定 1–500。請求率預設 45／分鐘，上限 60；每次至少間隔 2 秒。這些是全站 REST 保護設定，不代表目前 P6 有輪詢 50 檔的前端。

### 實際檢查

環境：Python 3.12.14、Django 5.2.18、mysqlclient 2.3.0、pytest 9.1.1、隔離 MySQL 8.4.11；測試帳密未輸出。P5／XAMPP 資料庫未連線或修改。

| 命令／檢查 | 實際結果 |
|---|---|
| `& 'C:\Users\abcd2\Documents\ChatGPT\台股網站系統\work\p5-venv\Scripts\python.exe' -m pytest -q -p no:cacheprovider tests\test_intraday_provider.py` | **19 passed, 0 failed, 4 warnings**；驗 90 日／極大 Retry-After、HTTP-date、台北日期及 fixture 價格可送入 calculator。 |
| `& 'C:\Users\abcd2\Documents\ChatGPT\台股網站系統\work\p5-venv\Scripts\python.exe' manage.py check --database default` | `System check identified no issues (0 silenced).` |
| `& 'C:\Users\abcd2\Documents\ChatGPT\台股網站系統\work\p5-venv\Scripts\python.exe' manage.py makemigrations --check --dry-run` | `No changes detected`。 |
| `& 'C:\Users\abcd2\Documents\ChatGPT\台股網站系統\work\p5-venv\Scripts\python.exe' manage.py migrate --noinput` | 只對隔離 P6 MySQL 8.4.11 套用 `market.0004_intraday_cache_attempt_nullable`；`showmigrations market` 顯示 0001–0004 已套用。 |
| `& 'C:\Users\abcd2\Documents\ChatGPT\台股網站系統\work\p5-venv\Scripts\python.exe' work\run_p6_mysql_tests.py` | **163 passed, 0 failed, 8 warnings in 5.84s**；一次性 `test_stock_p6_intraday` schema 與 `stock_p6_test@127.0.0.1` 帳號均已清除。 |

修改檔案：`market/models.py`、`market/services/intraday.py`、`market/providers/intraday.py`、`market/migrations/0004_intraday_cache_attempt_nullable.py`、`config/settings.py`、兩個 `.env` 範本、`tests/test_intraday_provider.py`、`tests/test_mysql_integration.py`、`docs/p6_scope_and_contract.md`、`docs/api_contract.md`、`TASKS.md`、`REVIEW.md`。完整命令、結果及限制記於 `REVIEW.md`。

**歷史核准紀錄（P6 REST 首輪開始時）：** 當時尚未設定 Fugle key／未確認展示權限，沒有 live 行情請求。檢驗端於 2026-10-13 後續回報 key 已只存於忽略 `.env`，並核實個人 quote/history 權限；網站 live 功能、公眾展示與整體產品仍未因此自動驗收。沒有開始 WebSocket 或雲端發布。計算核心已驗證不等於整體網站已完整驗證。

### 2026-10-13 使用者需求更新（前端 REST 子項，已實作）

- 前端不含產品自選股、會員、ETF、上櫃；保留搜尋／行情／歷史圖表／試算。只追蹤目前選中的股票及常駐熱門五檔，symbol 去重；選中股票每 5 秒、其他熱門股每 18 秒，隱藏分頁暫停，恢復時逐一補取。不做全市場掃描、WebSocket 或付費 snapshot／actives／movers。五檔是日成交量排名，不是產品自選清單；`ProviderSymbolUse` 僅供後端 REST 活躍標的管理。
- 新增 `GET /api/v1/intraday/hot/`：只選最近可用交易日的 `OpenDataProvider` TWSE active 普通股 `DailyPrice`，依成交量取前五，回排名日期及依據。沒有符合資料時保持空結果，不造排名或假歷史。
- 保留真實累積歷史資料及日期／筆數，不造資料；Fixture 行情標為 demo，盤後資料保留既有路徑，live 日內／歷史來源待驗。移除 `apply-buy-quote` 重複入口與 JS 啟用邏輯，只保留行情區明確套用按鈕。
- 僅在使用者明確套用後跟隨該股票：有效、未過期、成功、符合價格級距且交易日期有效的新行情有變價時才更新買價／來源快照與既有 debounced 試算；手動改價或切股停止跟隨，切股保留原買價。空值、價格未變、過期／失敗／無成交、舊回應或其他 symbol 不改價。自動變價只 pulse 一次，尊重 reduced motion 且不搶焦點。
- P6 繼續使用隔離端口／DB，P5 8123 保持不動；P5／雲端發布不在本子項，不建立付費或外部帳號、不接受條款。

### P6 REST 前端首輪實作與檢查（2026-10-13；後續修正見本文件開頭）

- 修改：`market/views.py`、`market/urls.py`、`market/middleware.py`、`market/page_views.py`、`market/templates/market/home.html`、`market/static/market/js/app.js`、`market/static/market/css/app.css`、`config/settings.py`、`.env.example`、`.env.production.example`、`docs/p6_scope_and_contract.md`、`docs/api_contract.md`、`README.md`、`tests/test_mysql_integration.py`、`tests/test_pages.py`、`TASKS.md`、`REVIEW.md`。本機忽略的 P6 `.env` 僅改成 `INTRADAY_QUOTE_MODE=fixture`、快取 TTL 5 秒，以便本機 demo；不含或輸出密鑰。P5 `.env`／資料庫／服務未修改。
- 節奏：選中股 5 秒、其餘五檔 18 秒，最壞約 28.7 upstream quotes／分鐘；單一序列器保證任兩次行情請求至少間隔 2 秒，符合實際 30 次／分鐘的間隔上限並留少量餘裕。選中股最多 12 次變價試算／分鐘，輪詢及計算約 40.7 API 次／分鐘，仍低於 60 次／分鐘程式限制。收到 retry／共享冷卻時延後整批排程。
- `node --check market\static\market\js\app.js`：通過。`manage.py check --database default`：無問題。`manage.py makemigrations --check --dry-run`：No changes detected。
- `work\run_p6_mysql_tests.py`：**167 passed, 0 failed, 8 warnings in 5.60s**；一次性 test schema 與帳號均已清除。首次為舊首頁文案斷言造成 165 passed／1 failed，已將測試改為同時驗證 Fixture 標示與 disabled 盤後文案，修正後全套重跑通過。
- P6 8125 的 `/healthz`、`/readyz` 回 200；搜尋 API 找到 2330 demo instrument；intraday API 回 `123.50`、source `FixtureIntradayProvider`、`data_mode=demo`、日期及有效快取期限；熱門 API 在沒有官方 DailyPrice 時回空結果；歷史 API 回 count=0；首頁 HTML 有一個套用按鈕、熱門榜面板及 demo 標示。
- 實際 Windows 瀏覽器視覺檢查未完成：Computer Use 工具因無法可靠確認目前 Edge URL 而停止；依使用者先前指示，沒有以此當成產品錯誤，繼續以 MySQL、HTTP、API、HTML 與 JS 語法檢查驗證。檢驗 chat 獨立 GUI 驗收仍待回覆。P6 本機 fixture/空資料庫檢查不代表 live Fugle、歷史回補、全站或雲端驗證。

## P5 部署準備、UX 與 MySQL 8.4 本機整合（F01/F02 獨立複驗通過；2026-10-12）

- 沿用 P1 Decimal 計算核心、P2 JSON API／資料模型及 P4 OpenDataProvider；將 Django 固定為 5.2.18，加入 production security settings、WhiteNoise、Gunicorn、Python 3.12 Dockerfile、單一 instance entrypoint、環境範本、Render／Aiven 操作及備份／回退文件。entrypoint 只執行受控 migration 與 Gunicorn，不匯入 DemoProvider、不刪表。
- 完成 UX01–UX06：行情只由使用者明確套用；整股以張數輸入並轉股數送 API；整股／零股數量分開保存；預算只接受嚴格千分位；欄位錯誤顯示繁中、聚焦並展開必要設定；舊結果明確標示；費用捨入以一般用語顯示；保留 debounce、取消及舊回應保護。
- 測試專用 P3 browser fixture 修正為保留 `CalculationError` 的實際錯誤欄位；超過專案股數上限時 UI 顯示明確預算錯誤，不把上限值說成預算可買到的最大股數。無效股數提示亦不再顯示「將送出」。
- `docs/p5_acceptance_cases.md` 記錄 UX01–UX06 與 P5-D01–D09 實際結果；`docs/deployment.md` 更新 R01–R10 P5 狀態。計算核心已驗證與整體功能已驗證分開追蹤。

- 獨立審查 F01：Chart.js 唯一失效 sourceMappingURL 註記已移除，MIT 標頭／授權檔保留；collectstatic 與 DEBUG=False 首頁、manifest CSS/JS/Chart 資產實際檢查通過。
- 獨立審查 F02：補管理者工作站首次官方同步手冊及空資料庫 CSV fixture API 測試；測試明確驗證同步失敗和 cooldown 後重試。Render Free 不用 SSH，先以管理工作站連同一 Aiven DB；不把 sync 藏到 web worker。
- 初始同步測試讓 SQLite 暴露 bulk upsert conflict target 差異；market/services/market_data.py 依 backend capability 提供 SQLite target，MySQL/MariaDB 仍走不指定 target 的路徑。計畫與 calculator 未改，未新增 migration。
- F01/F02 修正已獲獨立複驗通過；後續本機 MySQL 8.4.11 整合、實際行情同步、備份／還原及服務重啟檢查亦通過。Aiven TLS、Docker、雲端維運仍待驗證；整體產品尚未完整驗證，P6 未開始。
- 後續 R07/R10 本機複驗使用官方 MySQL 8.4.11 ZIP（SHA-256 `a492371d687d2bab088b0062581144a0044b8964baefdf4faa579292b423d25c`），以 127.0.0.1:33306 隔離運行；XAMPP MariaDB 10.4.32 的 3306 未被修改或寫入。MySQL 整合回歸與資料庫／網站重啟後 HTTP/API 檢查通過。這項結果補上原獨立報告當時尚無 MySQL 8.4 的狀態，不代表 Aiven TLS 或雲端已驗證。

### P5 實際檢查

環境：Python 3.12.14、Django 5.2.18、mysqlclient 2.3.0、pytest 9.1.1；完整依賴版本與命令結果見 `REVIEW.md`。P5 UI fixture 測試使用 SQLite 記憶體資料庫及明確標示的 BrowserFixture；本次另用獨立 MySQL 8.4.11 驗證資料庫整合與真實 OpenDataProvider 同步，並以 IAB 完成正常網站 GUI 回歸。HTTP/API smoke、GUI 與雲端驗收分別記錄。

| 命令／檢查 | 實際結果 |
|---|---|
| `work\p5-venv\Scripts\python.exe -m pytest -q` | **105 passed, 22 skipped, 3 warnings in 1.81s**；22 個 skip 是未啟用的 MySQL 整合測試。 |
| 獨立複驗完整 pytest（reviewer report） | **105 passed, 22 skipped, 3 warnings in 2.13s**；22 個 MySQL 整合案例未執行，3 個 Django 6 棄用警告。 |
| `work\\p5-venv\\Scripts\\python.exe manage.py check` | System check identified no issues。 |
| 使用 `DJANGO_SETTINGS_MODULE=tests.p3_browser_settings` 執行 `makemigrations --check --dry-run` | `No changes detected`。 |
| 同一 SQLite 記憶體設定執行 `migrate --noinput` | contenttypes 0001／0002 與 market 0001／0002 migration 套用成功；不代表 MySQL 相容性。 |
| `work\\p5-venv\\Scripts\\python.exe -m pip check` | `No broken requirements found`。 |
| Node.js `--check market/static/market/js/app.js` | exit 0。 |
| collectstatic 與 DEBUG=False manifest smoke check | collectstatic 成功；首頁 200、manifest CSS／app JS／Chart.js 都 200，未知 Host 400。Docker image 尚未 build。 |
| 獨立複驗 production static | 使用 Docker 相同 storage 的 collectstatic 成功；新 Python 行程以 DEBUG=False 驗首頁 200、CSS 200／11,794 bytes、app JS 200／47,882 bytes、Chart.js 200／208,480 bytes、未知 Host 400、HTTP→HTTPS 301。未做真 TLS、DB 登入或 Docker build。 |
| 官方 MySQL 8.4.11 migration／檢查 | MySQL 8.4.11、Django 5.2.18；contenttypes 0001／0002、market 0001／0002 migration 已套用；`manage.py check --database default` 無問題；`makemigrations --check --dry-run` 為 `No changes detected`。 |
| MySQL 整合完整 pytest | 設定 `RUN_MYSQL_INTEGRATION=YES`、`MYSQL_TEST_DATABASE=test_p5_r07_20261012`、`MYSQL_TEST_ALLOW_DROP=YES` 後執行 `work\p5-venv\Scripts\python.exe -m pytest -q`：**127 passed, 0 failed, 6 warnings in 3.91s**。獨立 reviewer 在另一個一次性 test schema 同樣回報 **127 passed, 0 failed**；測試 schema 測後不存在，應用資料表測前／測後 hash 相同。 |
| MySQL 8.4 實際行情同步 | `manage.py sync_market_data` 成功取得 2026-10-12 OpenDataProvider 盤後資料：1,085 個 active 普通股、1,083 筆 DailyPrice、1,080 筆 QuoteCache、1 筆 RefreshState；2330 台積電為 2,540.00 元。新資料庫沒有 DemoProvider 行情。 |
| 官方 `mysqldump` 備份／還原演練 | 本機 MySQL 8.4.11 備份至一次性 `stock_p5_restore_20261012`；四張業務表筆數與逐列 SHA-256、4 筆 migration、日期範圍及唯讀 API payload 全部相符。備份 SQL（390,804 bytes，SHA-256 `5b33e4b95739f1f806e7045b54ee5dec1590726ff82d59aa6bafc78f6bd92cfb`）與連線設定留在私人工作目錄，未納入交付包。這是本機演練，不是 Aiven 備份。
| MySQL／Django 重啟持續性與 HTTP/API | 僅關閉並重啟本階段隔離 MySQL 8.4.11:33306 與本機 Django 服務；XAMPP 3306 保持原程序。重啟後首頁及 `/api/v1/instruments/?q=2330`、`/api/v1/quotes/2330/`、`/api/v1/history/2330/?limit=5` 均 HTTP 200，仍讀到 OpenDataProvider、2026-10-12、2,540.00 元資料。 |
| 正常網站 GUI 操作 | 修正後獨立複驗通過。以 IAB 操作正常 `config.settings`、MySQL 8.4.11、OpenDataProvider 網站：2330 搜尋／選股、兩個套用入口、交易日 2026-10-12、刷新保留日期、換股保留原快照、手動改價及 1／2 張試算。1 張／2 張各為 1,000／2,000 股，總支出 2,543,620.00／5,087,239.00 元；圖表與不足歷史提示正常。見 `docs/p5_local_independent_review_2026-10-12.txt` 及 `docs/p5_local_evidence/`。 |
| R08/R10 外部部署唯讀預檢 | 專案有 Dockerfile 與環境範本；但 PATH／常見位置無 Docker、Docker Compose 或 Podman，Aiven／Render CLI 不存在，專案 `.env` 與目前環境未配置 TLS CA、Aiven／Render endpoints／credentials，專案內無 CA 檔。未呼叫外部 API、未安裝、未建立帳號／服務；詳見 `docs/p5_external_preflight_2026-10-12.md`。 |
| `manage.py check --deploy`（虛構 production 值與 dummy CA） | 執行成功，只有 `security.W021`：未開啟 HSTS preload；沒有建立資料庫連線或 TLS handshake。 |
| secret scan／Docker 工具檢查 | 最終掃描 71 個來源／文件檔、0 項已知密鑰樣式命中；3 個 .env 命名檔只依檔名排除、未讀內容。Docker、mysql、mysqldump、mariadb-dump CLI 均不存在。 |
| 首次官方同步 fixture 測試 | 新 SQLite 資料庫空搜尋／quote not found／readyz 200；sync_market_data 首次失敗後可重試，匯入後搜尋 0123 與 1235.00 盤後報價通過；重複匯入不增加列。 |
| 本機瀏覽器 UX01–UX06 | 搜尋／明確套用、價格與費率保留、張數換算、零股上限、預算餘額／超限、非法輸入、錯誤焦點、過期結果與 390／768／1440px 均依 `docs/p5_acceptance_cases.md` 實測。 |

### P5 限制與尚未完成

- Django 5.2 要求 MySQL 8.0.11+ 或 MariaDB 10.5+；本輪已在隔離的官方 MySQL 8.4.11 驗證本機 migration、整合測試、資料同步、備份／還原與重啟後 API。使用者現有 XAMPP MariaDB 10.4.32 仍低於版本要求，未連線、未修改、未寫入。
- 未驗證 MySQL TLS／Aiven CA、Docker build、Render／Aiven 雲端資源、公開 URL、cold start、Health Check、quota 或 rollback。正常網站修正後 GUI 與 HTTP/API 已分別複驗通過。
- R08/R10 唯讀預檢未找到 Docker runtime、雲端 endpoints／credentials 或 CA 檔，故未進行 build、TLS、公開部署及雲端維運；取得 `docs/p5_external_preflight_2026-10-12.md` 所列的既有環境及授權後再接續。
- **計算核心已驗證**、**P5 本機介面／API／MySQL 整合已驗證**與**整體功能已完整驗證**是不同狀態；整體產品尚未完成。P5 交付後停止，不自動開始 P6。

## P5 Compose 與一次性 MySQL CI 可重現準備（2026-10-12）

- 依計畫第 2 節補齊根目錄 `compose.yaml`，以專案 Dockerfile 啟動 Django app 與 `mysql:8.4.11`；DB 使用 Compose 具名 volume、DB/app healthcheck、app 等 DB healthy 後啟動。host ports 僅 loopback：app `8124`、DB `33307`；容器內 app 連 `db:3306`。不使用 host network、XAMPP mount、DemoProvider 或啟動行情同步。
- 新增 `.env.compose.example`，加入 `.gitignore` 例外只追蹤範本，實際 `.env.compose` 仍被忽略。Compose 使用 `DJANGO_DEBUG=1`、無 TLS 本機 DB，明確限定本機開發驗證；migration 由既有 entrypoint 執行，行情只可由管理者明確執行 `sync_market_data`。
- 依計畫第 12 節新增 `.github/workflows/disposable-mysql84.yml`。僅 `workflow_dispatch` 手動觸發；預備在 GitHub-hosted Linux runner 進行 Docker build/Compose up、readiness、health、instrument search、CSRF calculator API smoke 與完整 MySQL pytest。使用一次性 Compose MySQL 8.4，不連正式 Aiven、不同步行情、不排程、不 push/publish/deploy。
- 文件新增 `docs/p5_compose_ci_preparation_2026-10-12.md`，列出差異、port/保護核對與未執行範圍；README、部署說明及本檔已記錄 Compose 指令、明確行情匯入與 volume 保留方式。

### 可驗證結果與限制

- `Get-Command docker,docker-compose` 未找到 runtime/CLI；未執行 `docker compose config`、build/up、容器 health、HTTP/API smoke 或 GitHub workflow。本次只完成檔案與靜態設定，CI 未推送/未觸發，Docker 與 workflow 結果仍未驗證。
- 16 項靜態設定斷言通過；本機沒有 Docker/YAML parser（PyYAML、Node yaml/js-yaml、actionlint、yq 均無），因此未宣稱 Compose schema 或 GitHub workflow parse 通過。
- `netstat -ano -p tcp | Select-String ':(3306|33306|33307|8123|8124)\s+.*LISTENING'`：3306 PID 8900、33306 PID 16276、8123 PID 32336；33307 與 8124 當時未監聽。Compose 不曾啟動，未變更或連接既有 XAMPP/網站/MySQL。
- 檢查 `.dockerignore`：排除 `.env`、`.env.*`、`tests/`、`work/`、`staticfiles/`、`.git/`；Dockerfile 仍只複製執行檔所需的 manage.py/config/market/requirements，沒有測試、實際環境檔、CA 或金鑰進 image 的設定。
- 既有 pytest suite 與金融計算邏輯未改動；本次沒有重跑 127 項 MySQL 測試，沿用先前 P5 本機已通過結果。**整體雲端產品仍未完整驗證，P6 未開始。**

## P4 真實盤後來源、共享快取與同步（2026-10-12）

- 新增 `market.providers.open_data.OpenDataProvider`：直接讀取 TWSE 個股日成交 CSV 與政府資料開放平臺上市公司主檔；固定解析 UTF-8/CSV/民國日期／檔名日期、欄位、數字、缺值與普通股白名單，無效或空資料整批拒絕。成交股數按「股」保存，代碼保留字串與前導零。
- 新增 `market.services.market_data`：`RefreshState(provider, scope)` 以 MariaDB/MySQL 唯一列共享 90 秒 lease 及隨機 token；claim 與落地各自使用短交易；網路下載與解析在交易外。lease 遺失或 token 過期的舊 worker 不得寫入。失敗保留最後成功報價／日期／擷取時間並標示 `update_failed`；429 至少冷卻 30 分鐘或遵守更長的 `Retry-After`。
- 新增 `manage.py sync_market_data`。命令允許手動同步；日行情以 `(instrument, trade_date)` 唯一鍵冪等 upsert。台北時間 15:00 前已手動更新後，若來源日落後本機日期，盤後 API 可以再嘗試一次以取得盤後資料；當日盤後成功後不再重複刷新。未加入啟動排程／背景 worker。API 不以 DemoProvider 回退；手動 `load_demo` fixture 保留。
- `GET quote` 僅讀取 OpenDataProvider 盤後快取。成功資料標示來源日期及實際擷取時間；未提供的成交時間欄保持 null。沒有可用報價時回 `QUOTE_UNAVAILABLE` 503；有舊值時回傳舊值並附失敗狀態／錯誤碼。
- P4 獨立複核 F01–F03 已最小修正：舊交易日成功後以 30 分鐘共享冷卻再試、只有取得當日來源日才停止同日刷新；CSV 每列嚴格檢查缺欄／多欄且保留合法空值；異常 Retry-After 受控退回專案 30 分鐘冷卻並釋放 lease，合法長秒數及 HTTP-date 照常尊重。
- 更新首頁與計算說明頁，顯示 TWSE 盤後資料、非即時性及資料來源／授權連結，並明確說明 DemoProvider 不是故障備援。保留 P3 的 UI01–UI14 歷史紀錄。
- P3 核准：指定「檢驗台股網站各階段完整性」對話已獨立通過 P3，並明確授權 P4；P4 僅依本階段範圍執行，沒有開始 P5。

### P4 實際檢查與結果

環境：Python 3.12.14、Django 4.2.30、mysqlclient 2.3.0、pytest 9.1.1、XAMPP MariaDB 10.4.32。Python 套件版本逐項記錄於 `REVIEW.md`；MySQL 8.4 與 Django 5.2 未在本環境驗證。

| 命令／檢查 | 實際結果 |
|---|---|
| `work\\p4-venv\\Scripts\\python.exe -m pytest -q` | **103 passed, 22 skipped**；skip 為 opt-in MariaDB 整合測試 |
| 設 `RUN_MYSQL_INTEGRATION=YES`、`MYSQL_TEST_DATABASE=test_stock_site_disposable`、`MYSQL_TEST_ALLOW_DROP=YES` 後執行同一 pytest | **125 passed, 0 skipped**；測試 schema 執行後不存在 |
| 2026-10-12 交付前重新執行同一套件 | 一般 **103 passed, 22 skipped in 1.26s**；MariaDB **125 passed in 3.84s** |
| MariaDB 測後唯讀檢查 | 應用表筆數仍為 Instrument 1,085、DailyPrice 1,082、QuoteCache 1,083、RefreshState 1；`test_stock_site_disposable` 不存在 |
| `manage.py check --database default` | 無系統問題 |
| `manage.py makemigrations --check --dry-run` | No changes detected |
| `python -m pip check` | No broken requirements found |
| `node --check market/static/market/js/app.js` | exit 0 |
| Python urllib live GET 官方盤後與公司主檔 CSV | 兩者 HTTP 200；CSV 欄位／授權及資料日見 `docs/data_sources.md`；取得日期為 2026-10-08，不補成查核當日 |
| `manage.py migrate --noinput` | `market.0002_refreshstate_lease_token` 已套用於現有 `stock_site`；未刪除表或既有 4 筆 Demo 快取 |
| `manage.py sync_market_data` | 成功匯入 1,082 筆 2026-10-08 OpenData 日行情、1,079 筆有價快取、1,085 個 active 普通股主檔；再次執行同日不重複更新 |
| XAMPP 唯讀資料核對與 API GET | DB 為 MariaDB 10.4.32；Quote 2330 回 200、來源 OpenDataProvider、資料日 2026-10-08；搜尋排除 ETF 0050／00400A 及 TDR 9105／9110 |
| XAMPP 併發整合測試 | 10 個同時請求只 claim 一個 lease／觸發一次來源抓取；網路在 transaction 外；舊 token 寫入遭拒 |
| F01 時間線整合案例 | Taipei 15:05 拉到 2026-10-08 時成功；15:10 回 shared cooldown、不抓；15:36 取得 2026-10-12；15:40 `up_to_date` 且不再抓 |
| F02 parser regression | 市場 CSV／公司主檔短列及多欄列拒絕；完整列中空字串與 `--` 仍保留為合法 NULL；格式失敗不改動既有日行情／快取 |
| F03 Retry-After regression | 超大秒數、NaN、Infinity、無效值均受控失敗、冷卻及釋放租約；90 日秒數及 HTTP-date 不縮短 |

「計算核心已驗證」及「P4 本機盤後資料元件已驗證」不等於「整體功能已驗證」。P4 沒有測量 MySQL 8.4、正式部署、啟動排程、重新啟動後持久性、向上游注入實際故障或即時行情。查核當日來源最新資料日比本機日期落後，網站照實顯示來源日期。

### P4 修改檔案

- 新增 `market/providers/open_data.py`、`market/services/market_data.py`、`market/management/commands/sync_market_data.py`、`market/migrations/0002_refreshstate_lease_token.py`、`tests/test_open_data.py`。
- 新增 fixture：`tests/fixtures/twse_daily_market.csv`、`tests/fixtures/twse_company_master.csv`。
- 修改 `market/models.py`、`market/views.py`、`config/settings.py`、`market/static/market/js/app.js`、首頁與計算說明 templates/CSS，以及 `tests/test_mysql_integration.py`、`tests/test_pages.py`、`tests/conftest.py`、`tests/p3_browser_settings.py`。
- 更新 `README.md`、`docs/data_sources.md`、`docs/data_model.md`、`docs/architecture.md`、`docs/api_contract.md`、`docs/acceptance_cases.md`、`docs/p3_acceptance_cases.md`（標註後續核准）、`TASKS.md`、`REVIEW.md`。

P4 紀錄當時修正已送交獨立複核並等待結果；後續已明確通過並核准 P5。P5 修正詳見本文件上方；P6 未開始。

## P3 Templates／JavaScript／CSS 前端（2026-10-11）

- 建立 `/` 試算首頁及 `/calculation-guide/` 說明頁；page view 只 render，不查 DB。加入本機 staticfiles 設定、響應式 CSS、原生 JavaScript、Chart.js 4.5.1 與 MIT 授權文件。
- 前端沿用既有 calculate API 與 P1 核心；維持十進位字串費率、CSRF、null／0 股、預算／零股狀態，未在前端重寫財務公式。
- 股票搜尋／行情／歷史／試算與費率、錯誤、慢回應、鍵盤、XSS 與 responsive UI01–UI14 均經瀏覽器實測。隔離 fixture 僅供本機 UI 驗收，不寫 `stock_site`。
- 實際 XAMPP MariaDB 10.4.32 頁面驗證 2330 DemoProvider／報價與帶入；買價 100 × 1,000、賣價 110 得買總支出 100,143、淨入 109,513、淨利 9,370、報酬 9.3566%、兩平 101。
- 完整回歸：**80 passed**；不啟用資料庫整合時 **76 passed, 4 skipped**。目前只驗證本機核心、API／DB 與 UI；整體產品仍未完成，P4 行情及 P5 部署未驗。
- 已封裝 `outputs\台股行情與交易成本網站_P3_前端交付_2026-10-11.zip`、逐檔 SHA-256 manifest 與 ZIP sidecar；Desktop 日期資料夾副本逐檔 hash 核對通過。
- 完整案例及命令見 `docs/p3_acceptance_cases.md` 與本次 P3 `REVIEW.md`。

## P3 獨立複驗修正追記（2026-10-12；歷史，後續已批准）

- F01：app.js 改為保存實際帶入之股票代碼、價格、來源、資料模式、擷取時間及報價版本。選股／刷新不改買進欄位；換股後提示仍指出原帶入股票；報價重新載入時同時列出原帶入值和新報價；手動改價轉為手動來源。
- F02：tests/conftest.py 在 Django 設定載入前只為 pytest 行程加入 testserver，並新增設定測試；正式 config.settings 與 .env.example 的 allowed hosts 不變。
- 更新 README、docs/p3_acceptance_cases.md、TASKS.md 與 REVIEW.md。實際修改檔案：market/static/market/js/app.js、tests/conftest.py、tests/test_pages.py、tests/p3_browser_fixtures.py、README.md、docs/p3_acceptance_cases.md、TASKS.md、REVIEW.md。
- 專案根目錄執行 .\.venv\Scripts\python.exe -m pytest -q → **77 passed, 4 skipped in 1.68s**；4 個 skip 是 opt-in MariaDB 整合測試。
- 啟用 RUN_MYSQL_INTEGRATION=YES、MYSQL_TEST_DATABASE=test_stock_site_disposable、MYSQL_TEST_ALLOW_DROP=YES 後執行同一 pytest 命令 → **81 passed in 3.42s**。執行前唯讀確認測試 schema 不存在，測後由 Django runner 移除。
- Codex In-app Browser、tests.p3_browser_settings 隔離 fixture：F01 五種狀態均通過；選股未帶入維持買價 100／手動範例；帶入後只有買價成為 600；切至 2317 仍標明買價來自 2330；報價更新 605 時買價保留 600；手動改成 590 後標明手動。
- manage.py check --database default、makemigrations --check --dry-run、pip check、Node --check market/static/market/js/app.js 均通過。一般 config.settings 的 ALLOWED_HOSTS 唯讀值為 127.0.0.1,localhost，沒有 testserver。
- 本輪環境使用 Python 3.10.11（依賴安裝成功）；專案指定 Python 3.12.14，3.10 的結果不取代 3.12 原驗收。當時修正已交驗收 CHAT 複驗；後續已收到 P3 通過並明確批准 P4。

## P2 修正與重新驗證追記（歷史紀錄；2026-10-11）

- 外部審查指出 F01：middleware 將未知股票的 `INSTRUMENT_NOT_FOUND` 蓋成 `NOT_FOUND`；F02：`manage.py test` 與 pytest fixture 未拒絕應用／測試資料庫同名設定。
- F01 已修正：middleware 保留既有 JSON `error` envelope 的 code、message 與 field_errors；僅將未處理路由 404 轉為 JSON `NOT_FOUND`。新增 quotes/history 未知股票與未知路由測試。
- F02 已修正：新增共用 `config.test_database_guard`，兩個入口均檢查實際 Django `NAME`／`TEST.NAME`、明確刪除旗標及 `test_` 名稱；名稱先去除首尾空白並以不區分大小寫方式比較，檢查在 runner 或連線前完成。
- 快速回歸：`work\p2-venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` → **72 passed, 4 skipped**；四個 skip 是未啟用資料庫整合時的 MariaDB 測試。
- 附件覆核腳本 `verify_p2_review.py` → **5/5 通過**，含未知股票兩路由、深層 JSON、manage.py 同名防護及 pytest fixture 同名防護。
- 現有 XAMPP MariaDB 10.4.32、`stock_site` 與獨立 `test_stock_site_disposable` 執行完整測試 → **76 passed, 0 skipped**；測試前該測試 schema 不存在，測後已清除；應用 schema 仍有 4 筆 Instrument、4 筆 DemoProvider/demo QuoteCache、0 筆 DailyPrice。
- `check --database default` 無問題；`makemigrations --check --dry-run` 無變更；三個 migration 均已套用、`migrate --plan` 無待執行項目；`pip check` 無依賴問題。API 正常／連線拒絕 smoke 均通過。
- 環境：Python 3.12.14、Django 4.2.30、mysqlclient 2.3.0、pytest 9.1.1、python-dotenv 1.2.4、MariaDB 10.4.32。未修改計算核心、CSRF、migration 或其他 schema。
- P2 當時狀態：計算核心與 API／MariaDB 範圍已驗證，修正包待外部複審；後續已收到 P2 審查核准並執行 P3，詳見本文件開頭與 P3 REVIEW。

## P2 本次結論（P2 階段時點）

- P1 計算核心及 P2 API／ORM／migration 在本機 XAMPP MariaDB 10.4.32 已驗證。
- 本機適配使用 Django 4.2.30 與 mysqlclient 2.3.0。Django 5.2 無法連接這個 MariaDB 版本；Django 4.2 已於 2026 年 4 月結束安全支援。這是本機相容設定，不是公開部署建議。
- 整體網站功能未驗證：P3 UI、P4 真實行情來源、P5 部署都未開始。
- manage.py 第一行是 # 主程式。未修改 P1 計算核心。

## P0 規格固定紀錄

| 任務 | 歷史狀態 | 交付／證據 |
|---|---|---|
| 複製並保留 PROJECT_PLAN.md | 已驗證 | 根目錄計畫文件及歷史 SHA-256 記錄 |
| 架構與資料流程 | 已驗證 | docs/architecture.md；本次已補上 P2 現況 |
| MySQL 資料模型規格 | 已驗證 | docs/data_model.md；本次補列 ORM 欄位與實際 MariaDB 驗收 |
| API 契約與 JSON 型別 | 已驗證 | docs/api_contract.md；本次記錄實際路由與錯誤狀態 |
| T01–T15 驗收案例 | 已驗證為規格 | docs/acceptance_cases.md；本次逐項更新實際狀態 |
| 資料來源查核條件 | 規格與 P4 live source 已驗證 | docs/data_sources.md；以實際查核日、來源格式及授權記錄為準 |
| P0 文件數值與 JSON 檢查 | 已驗證 | 歷史紀錄保留於 REVIEW.md |

## P1 純 Python 計算核心紀錄

| 任務 | 歷史狀態 | 交付／證據 |
|---|---|---|
| Decimal 費率、上限、價格級距、null 與搜尋規則 | 已驗證 | docs/calculation_rules.md |
| Python 3.12 測試環境與鎖定依賴 | 已驗證 | Python 3.12.14；requirements-test.txt |
| 無 Django／DB／網路依賴的計算核心 | 已驗證 | market/services/calculator.py；P2 沿用未修改 |
| T01–T09 及邊界／獨立枚舉 | 已驗證 | P1 審查修正版 57 passed；P2 全回歸再跑 69 passed |
| P1 外部審查 | 已批准 | P1_REVIEW_APPROVAL.md；原 P0／P1 紀錄保留於 REVIEW.md |

## P2 Django、XAMPP MariaDB、JSON API

| 任務 | 狀態 | 交付／實際證據 |
|---|---|---|
| Django app、設定、URL、入口與環境變數 | 已驗證 | manage.py、config/、.env.example；manage.py 標示 # 主程式 |
| Instrument、DailyPrice、QuoteCache、RefreshState 與 migration | 已驗證 | market/models.py、market/migrations/0001_initial.py；Django check 與真 MariaDB migration 通過 |
| 搜尋、報價、歷史、calculate、CSRF、healthz、readyz | 已驗證（P2 API 範圍） | market/views.py、market/urls.py、tests/test_api.py、review_checks/api_smoke.py |
| DemoProvider 與可重跑的明確載入命令 | 已驗證 | market/providers/demo.py、market/management/commands/load_demo.py；不自動灌入、不覆蓋其他來源 |
| ORM 唯一限制、前導零、NULL、歷史排序、資料保留 | 已驗證（MariaDB） | tests/test_mysql_integration.py；隔離測試資料庫 test_stock_site_disposable 執行後刪除 |
| CSRF、錯誤 JSON、64 KiB、限速和輸入驗證 | 已驗證（API 測試） | pytest；無 token 拒絕、有 token 試算成功、429 有 Retry-After |
| 正常／資料庫不可用的 API 冒煙檢查 | 已驗證 | review_checks/api_smoke.py；XAMPP 正常時 200；把測試連接埠改為 1 模擬連線拒絕時 healthz 200、readyz／搜尋 503、calculate 200 |
| Windows 說明、依賴與本次審查紀錄 | 已驗證 | README.md、requirements.txt、requirements-test.txt、TASKS.md、REVIEW.md |

本機實際 DB 為 MariaDB 10.4.32，不是 MySQL 8.4。Django 4.2.30 是依現有 XAMPP 相容的 P2 版本；正式對外部署前必須先升級資料庫與 Django 並重跑驗收。P2 只在新建專用 schema stock_site 建表；其他 schema 未修改。

## R01–R10 需求狀態

| 編號 | 需求摘要 | 計算核心 | API／DB | 整體功能 |
|---|---|---|---|---|
| R01 | 股票代碼／名稱搜尋 | 不適用 | OpenDataProvider 上市普通股白名單已載入並驗證 | UI 搜尋欄已驗；只涵蓋上市普通股，不含 ETF／TDR／上櫃 |
| R02 | 來源、日期、擷取時間及資料性質 | 不適用 | OpenDataProvider source/date/fetched_at/status 已驗證 | 首頁／說明頁明示盤後、非即時、資料來源及授權；整體產品仍未完整驗證 |
| R03 | 股數、買進費用、含費成本 | 已驗證 | calculate API／JSON 已驗證 | UI API 流程已驗；整體網站完整度未完成 |
| R04 | 預算反推及不超支 | 已驗證 | API 共用 P1 核心已驗證 | UI 預算、零股、餘額及上限提示已驗 |
| R05 | 賣出費用、稅、淨利及報酬率 | 已驗證 | API 樣例及 null 行為已驗證 | UI 標準、空賣價與零手續費呈現已驗 |
| R06 | 第一個不虧損合法賣價 | 已驗證 | API 樣例沿用核心結果 | UI 兩平結果呈現已驗；不表示可掛單或成交 |
| R07 | Python API 與 MySQL／MariaDB | 不適用 | P4 的 XAMPP MariaDB 10.4.32 整合歷史已驗；P5 另以官方 MySQL 8.4.11 驗證 migration、ORM、JSON API、sync 與整合測試 | 本機 MySQL 8.4.11 通過；Aiven TLS、Docker／正式部署仍未驗。XAMPP MariaDB 10.4.32 未連線或寫入 |
| R08 | HTTPS、手機版與部署 | 不適用 | 未開始 | 390／768／1440px 無溢位已驗；HTTPS／部署未驗 |
| R09 | 無行情時手動價格試算、Demo 明確標示 | 手動價格核心已驗證 | calculate API、明確 Demo fixture、OpenDataProvider 無 fallback 已驗證 | F01 複驗獲核准；P4 已驗手動試算與來源標示；全產品仍未完整驗證 |
| R10 | 安裝、遷移、測試、設定與限制可重現 | 核心測試環境已驗證 | README、migration、XAMPP API／整合測試及 sync_market_data 已驗證 | P4 命令與結果已記錄；正式部署／維運未驗 |

## P2 實際檢查命令與結果

環境：Python 3.12.14；Django 4.2.30；mysqlclient 2.3.0；MariaDB 10.4.32（XAMPP）；pytest 9.1.1。

| 命令／檢查 | 結果 |
|---|---|
| work/p2-venv/Scripts/python.exe -m pytest -q，並啟用 RUN_MYSQL_INTEGRATION=YES、MYSQL_TEST_DATABASE=test_stock_site_disposable、MYSQL_TEST_ALLOW_DROP=YES | 69 passed in 2.28s |
| 同一測試集未啟用 MySQL 整合開關 | 65 passed, 4 skipped |
| manage.py check --database default | System check identified no issues |
| manage.py makemigrations --check --dry-run | No changes detected |
| manage.py migrate --noinput／showmigrations | contenttypes 與 market migration 均已套用；最終無待套用 migration |
| pip check | No broken requirements found |
| review_checks/independent_audit.py | PASS：700 財務案例、100 預算枚舉、12 價格級距案例 |
| review_checks/api_smoke.py，XAMPP 正常連接埠 3306 | search、quote、history、healthz、readyz、CSRF calculate 成功 |
| 同一 smoke，MYSQL_PORT=1 | healthz 200、readyz 503、instruments 503、帶 CSRF 的 calculate 200 |
| 資料庫唯讀核對 | 僅見 stock_site；4 instruments、4 quote cache、0 daily prices；測試 schema 已刪除 |

完整套件版本、端點 JSON 與修改檔案清單見 REVIEW.md。XAMPP 的 root 空密碼只用於本機測試，未寫入交付檔；交付不含 .env、venv 或資料庫備份。

## P3 實際檢查命令與結果

環境：Python 3.12.14、Django 4.2.30、mysqlclient 2.3.0、pytest 9.1.1、python-dotenv 1.2.4、Node bundled runtime、XAMPP MariaDB 10.4.32。

| 實際命令／檢查 | 結果 |
|---|---|
| `work\p2-venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` | **76 passed, 4 skipped in 0.51s**；4 個 skip 是 opt-in MariaDB 整合案例 |
| `RUN_MYSQL_INTEGRATION=YES`、`MYSQL_TEST_DATABASE=test_stock_site_disposable`、`MYSQL_TEST_ALLOW_DROP=YES`，使用 XAMPP 執行同一 pytest 命令 | **80 passed in 1.41s** |
| `manage.py check --database default`、`makemigrations --check --dry-run`、`migrate --plan` | 無系統問題；No changes detected；No planned migration operations |
| `python -m pip check`；bundled Node `--check market\static\market\js\app.js` | 無壞依賴；JS syntax check exit 0 |
| `review_checks\api_smoke.py`，MySQL 3306／連線埠 1 | 正常：healthz／readyz／instruments／calculate 200；中斷：healthz 200、readyz／instruments 503、calculate 200 |
| Codex In-app Browser UI01–UI14；XAMPP 網頁與 `tests.p3_browser_settings` fixture | UI01–UI14 通過；細節見 `docs/p3_acceptance_cases.md` 與 REVIEW.md |
| pytest 前後唯讀查詢 | `stock_site` 4 Instruments／4 QuoteCache／0 DailyPrice；`test_stock_site_disposable` 已刪除；應用資料未改變 |

## P0–P6 階段狀態

| 階段 | 範圍 | 狀態 |
|---|---|---|
| P0 | 規格文件 | 已驗證為文件交付，非產品功能 |
| P1 | Decimal 計算核心與測試 | 已驗證，P1_REVIEW_APPROVAL.md 已批准 |
| P2 | Django、現有 XAMPP MariaDB、JSON API、DemoProvider | 本機驗收通過，已獲 P2 審查核准（MariaDB 10.4 相容例外） |
| P3 | Templates、原生 JS／CSS、響應式 UI | F01/F02 修正及本機複驗完成；已獲獨立通過與 P4 授權 |
| P4 | 真實盤後行情、共享刷新與管理同步 | F01–F03 修正及 XAMPP／live CSV 回歸完成；後續獨立審查通過並核准 P5；不代表 MySQL 8.4／部署驗收 |
| P5 | 部署準備、備份與持久性及操作防錯 | 本機獨立驗收通過：F01/F02、MySQL 8.4.11、正常網站修正後 GUI、備份還原及重啟持久性；Docker／Aiven／Render／TLS 仍未驗 |
| P6 | 受控即時行情後端及 REST 前端 | F01–F04 獨立反例及 RUF01–RUF04 17/17 通過；MySQL 8.4.11 全套 pytest 169 passed；版面修正、響應式正常畫面量測已完成，獨立 UI 複驗待回覆。檢驗端已確認個人 quote/history 權限，但 live API／網站功能、公開行情、WebSocket 與雲端尚未驗收；整體功能未完成 |

## 未解決事項及停止點

- T10 上游故障情境用 fixture/mock 驗證，未在真上游注入故障；T12 本機 10 請求共用 lease 已驗；T14 本機備份還原及 MySQL／網站重啟持久性已驗，雲端重新部署持久性仍未驗。
- 歷史待辦註記：P5 操作防錯補充曾在 P4 階段只寫入計畫；其後 P5 已完成 UX01–UX06、修正獨立審查 F01/F02，並通過本機獨立複驗。當前剩餘的是 P5 外部部署驗收。
- P2–P4 的 Django 4.2.30／XAMPP MariaDB 10.4.32 是歷史環境；P5 已升級 Django 5.2.18，並在隔離 MySQL 8.4.11 完成完整測試。原 XAMPP 保留未動；正式環境仍須驗證 Aiven TLS 與部署。
- API 限速器使用程序內記憶體，多 worker 不共用；若公開部署，需由後續階段設計共享限流。
- 歷史停止點：P4 與 P5 當時的停止點紀錄保留；P6 當前後端複驗／前端授權狀態見本文件開頭。

# V3 2026-11-20 程序歸屬修復增量

- [x] 原始副本重現未歸屬誤停，修正為不碰worker／listener／紀錄。
- [x] 核對PID、精確建立時間、執行檔、命令與父子樹，停止前重驗並防PID重用。
- [x] stop-plan只讀CLI、原worker去重、UTF8紀錄及Windows console／HasExited處理。
- [x] mock反例與隔離真實Windows程序啟停驗收；實際8125只讀歸屬核對。
- [ ] 完整模型發布／回退狀態、前瞻推論與四類背景作業持續實作，整體V3未完成。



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

## 2026-11-27｜V3 P4 新聞與同樣本對照

- [x] 用真實官方公告、加權報酬指數、月營收及 FinMind 法人資料測通 2330 的前瞻來源。
- [x] 接上原 19:55 本機研究作業，驗證非時窗為零請求，保留九項 Windows 排程與電源設定。
- [x] 以同一份時點與成本契約預檢 3／5 日 A／B／C／D，隔離驗證凍結切分及配對區間。
- [ ] 自然收集、20:00 預測及 20:07 結算待首次同批觀察。
- [ ] 真實 P4 配對樣本達固定門檻後再執行樣本外比較。現在 3／5 日均為 0，仍維持研究限定。

詳見 `docs/v3/V3_P4_REPORT.md` 及 `work/p4-news-20261127/`。

- [x] 11/27 真實富果分鐘已保存，11/25、11/26 暖機已補齊，11/30 前十日收據重驗通過。
- [x] 啟用單一 M1 10:29 工作並核對無喚醒、僅接市電及原電源未更動。
- [x] 確認 11/27 晚間同步失敗後安全補日 K，修復 P4 後續工作因 stderr 未執行的問題。
- [ ] 下一交易日驗收 M1 自然快照、研究分數及實際晚間同步。完整成熟結算仍需合格出場收據與股務、交易限制。
