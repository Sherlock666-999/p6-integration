# V3.0 P1 階段報告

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


## 2026-11-22 03:42 實際來源與剩餘阻礙

最新研究日 K 8,250 根／1,969 檔、2025-03-03～2026-11-20。FinMind 兩次匿名小窗口實際 200，取得 1 列 2025 原始事件收據，未認證完整行動；付費限制／403／歷史 UI 工具缺件不繞過。absolute 核算與 adapter 已拆開基準依賴，四個真實窗口仍因行動／限制／原時點特徵受阻；合格首次訓練樣本 0。P6 新日結算／月候選工作已註冊及真實啟動，但不是資料鏈通過。完整最新缺口及停止搜尋判斷見 V3_MINIMAL_UNLOCK_STATUS.md；P1／P2 資料關卡仍 BLOCKED_DATA。

## 2026-11-22 最小歷史缺口查核

股票資料維持 8,250 根／1,969 檔，新增價 K 0、原訊號 PIT 特徵 0。兩個官方停復牌 OpenAPI 真查 200，但本次只涵蓋 2026；指定歷史頁面另檢查，不據此否定官方歷史存在。6488 真實原 CSV 下一日上下限已 provisional 對應 11/23，tradable=null，不當成交證明。FinMind 免費兩次 HTTP/API 200，2025-03-18 事件收據一列、另一股回空，付費資料集未繞過；完整行動與精度仍待核對。兩期間合格標籤及資料集各 0，未訓練；見 V3_FINMIND_GAP_VERIFICATION.md／V3_OFFICIAL_TRADING_CONSTRAINTS_REPORT.md。

## 2026-11-22 含息歷史端點真實接入

繼兩檔 42 根股票日 K 後，實際 Fugle IR0001 2025-03-04 歷史分鐘回 271 根／HTTP 200，已透過新 promoter 與既有 ResearchReturnEvidenceStore 保存 1 日開收盤證據，取得時間為 11/22 02:24，沒有回填 PIT。股利端點實際 403，遵守共享冷卻、停止後續；私有 DB 已清理關閉，正式 MySQL 未寫。來源基準開盤阻塞部分解除，P1 全體歷史資格仍 blocked_data。雙 QA 各 816 passed／52 skipped／10 warnings；資料與限制見 V3_FUGLE_TOTAL_RETURN_EVIDENCE_REPORT.md。

## 2026-11-20 官方公開研究feed

已新增四個特定開放資料適配與獨立feed研究版本、lease／run／冷卻及退避。實際119觀測、重跑0請求，452 passed；未寫正式MySQL或註冊排程。詳見 V3_OFFICIAL_FEED_INTEGRATION_REPORT.md。公司／日曆及PIT特徵先前已接合，見 V3_PIT_FEATURE_ASSEMBLY_REPORT.md；下方早期設計與測試數保留。

狀態：設計 PASSED。行情研究儲存層 IN_PROGRESS，已通過隔離測試。

## 不可變特徵快照

新增 research_features.py、research_feature_snapshot 及 build_research_features 命令。快照鍵為市場、代號、訊號時間與特徵版本，保存 input_sha256、source_cutoff、feature_json、feature_sha256 及 created_at。相同鍵內容相同時重用，內容改變時拒絕覆寫。來源截至時間晚於訊號時間時拒收，載入時重新驗證內容 SHA-256。儲存 JSON 禁止 NaN／Infinity。

命令目前讀取新聞研究特徵，保留無資料的 null 與 has_eligible_news=false，尚未組成完整價格、法人、基本面特徵表。每檔快照獨立交易提交，批次中途失敗時可用相同訊號時間重跑。資料來源版本與規則版本附於特徵 payload，後續模型訓練可固定引用。

2026-11-19 13:54:06 UTC，使用本機研究公告檔案為 2330／2882／2603／2618／1216 保存五筆快照，相同時間重跑新增零筆。首次用 .NET 七位秒數格式被 Python 3.10 參數解析拒絕，改用六位 microsecond ISO 格式後成功。全套 301 passed、51 skipped、10 warnings。

## 官方重大訊息接入

新增 research_announcements.py 與 archive_research_announcements。從本機 CompanyAnnouncement 以市場、代號及最近日期 SELECT，沿用既有 classify_claim、evidence_assessment、directional_signals、has_substantive_body。分析版本包含既有規則程式與詞庫 SHA-256。研究 archive 保存事件鍵、來源／內文雜湊及判讀 metadata，資料可用時間以本次研究取得時間起算。

只接受既有官方 mopsfin.twse.com.tw HTTPS feed。否認／傳聞／洽談中不給方向分數，正負同時命中時保留空值。標題三種改寫的測試確認相同內文方向與版本一致。相同 event_key 的內容更正採新版本鏈，重跑沿用先前觀測。不同公告時間的新 event_key 目前仍需原始更正關係才能跨事件關聯，同稿跨來源分組仍待完成。

2026-11-19 21:48 台北實際以 2330、2882、2603、2618、1216 查詢本機快取。取得五件公告，依既有規則均列 strong，方向分數全部 null。首次新增五件研究版本，第二次新增零件。MySQL 只有 SELECT，新增資料位於 work/v3-news-observations.sqlite3。這是當前公告觀測驗收，未重建更早日期的可用事件集。

本輪新增三項測試，完整回歸 287 passed、51 skipped、10 warnings。P4 歷史消融與來源保留政策的長期驗收仍待完成。

## 新聞研究版本儲存

新增 research_news.py 與 ResearchNewsStore，在獨立研究 SQLite 建立 research_news_event。保存市場、代號、event_id、story_id、來源、修訂、連結與證據 SHA-256、發布／取得／可用時間、個股關聯、主張狀態、證據級別、舊規則分數及分析版本。欄位限定結構化 metadata，原文不在此表保存。

news_as_of 固定市場與股票，依事件及來源選取訊號時點已可用的最後修訂。否認、撤回、傳聞、洽談中、關聯或證據不足時拒絕帶入方向分數。相同來源版本重試保留首次紀錄，內容衝突整批回滾。跨來源版本分別保留，後續需以可信 story_id 建立獨立事件彙總，避免轉載重複計數。

新增八項隔離測試，包含否認前後時間回放、來源與市場區分、未知可用時間、重試、衝突回滾及非法欄位。最新全套 284 passed、51 skipped、10 warnings。真實來源匯入、事件分組與特徵彙總仍待完成，新聞增量預測價值尚無有效歷史資料可驗證。

## 既有基本面快照接入與真實本機驗收

新增 research_snapshot_import.snapshot_releases 及 archive_fundamental_snapshots。命令只用 SELECT 讀取 Django ready 快照，將營收與損益指標保存至獨立研究 SQLite。識別民國／西元年月與季度期末，保留單期及累計口徑、單位與空值。來源 URL 須為既有官方 HTTPS 主機，缺來源或期間時列 missing。僅有日期而無精確公告時刻的欄位 announced_at 保持 null，可用時間採本次實際觀測。來源快照 fetched_at 參與版本雜湊並列於命令紀錄。

2026-11-19 21:42 台北實際查詢本機 MySQL 兩檔 ready 快照。2330 有六筆營收及損益指標，2882 有三筆營收指標。2882 的 profit 來源 URL 欄位實際為空，該部分列 source_url_unverified。首次寫入 work/v3-fundamental-observations.sqlite3 為九筆，第二次新增零筆，覆蓋查詢符合三個股票／來源組合。營收期末 2026-10-31，損益期末 2026-09-30，首次研究可用時間為本次 2026-11-19 13:42:27 UTC。這批觀測只能支援該取得時間起的研究。

新增六項快照轉換與命令測試。首輪測試有一項錯誤預期把不同來源的期數合在單列計算，已修正為來源分組核對。最終完整回歸 276 passed、51 skipped、10 warnings。正式 MySQL 本輪只讀，新增資料只在研究檔案。

## 財報研究版本儲存

新增 research_fundamentals.py 與 ResearchFundamentalStore，在同一類獨立 SQLite archive 中建立 research_fundamental_release。欄位包含市場、代號、來源、財務期末、指標、單位、單期／累計／時點口徑、Decimal 數值、公告時間、首次取得時間、可用時間與修訂識別。批次交易保證衝突整批回滾，相同來源版本保留第一次紀錄。缺值可保存為 null，負值與零值各自保留。

releases_as_of 依市場、代號、來源及訊號時間，分財務期與口徑選取當時可見修訂。available_at 不得早於系統觀測或已知公告時間，未知可用時間列排除於回放。日期型最新快照尚未轉成精確歷史公告時間，真實來源匯入仍待完成。

新增 audit_research_fundamentals 唯讀命令，彙總每檔財務期數、修訂列數及未知可用時間。儲存層加入後全套 269 passed、51 skipped、10 warnings，新增命令後財報專項 9 passed、10 warnings。沒有宣稱長期模型已取得可訓練歷史。

## 缺漏自動回補與排程整合

新增 backfill_research_data 命令，接受 archive、exchange、symbols、since、until、max-requests 與 execute／dry-run。依官方交易日計算缺口，再沿用 sync_research_incremental 的 provider、共享配額、租約及版本保存。整個命令共用最多 10 次請求，預算耗盡回傳非零退出碼。重新執行同一範圍會略過已補齊日期。來源批次失敗時保留已提交結果並停止，避免猜測剩餘請求額度。

refresh-sessions 可指定重抓最近 0 至 20 個官方交易日，重抓日期與缺漏日期分別列出。Windows 腳本改用回補命令，註冊時把起日保存於 history_start，往後持續從該日起核對缺口，並重抓最近兩個交易日。舊設定沒有 history_start 時沿用原 lookback 行為。既有來源晚於兩日的更正仍需人工指定擴大重抓期間。

三項回補命令測試包括多窗口計畫、真實隔離 archive 提交後續跑及授權檢查。另新增已覆蓋日期重抓規劃測試。完整回歸 261 passed、51 skipped、10 warnings。來源使用 fixture，正式行情下載與系統排程定時觸發仍待現場驗收。

## 長停機缺漏檢查

新增 research_gaps.daily_gap_plan，對照官方交易日與研究庫在指定 as_of 已可見的日 K。市場、股票與來源各自核對，未知可用時間列不計入已覆蓋。排除截止時間尚未收完的交易日，列出預期日數、已保存日數、缺日及回補日期窗。跨越已存在資料會切開缺口，連續長缺口會切成少於 365 日的來源支援範圍。

audit_research_coverage 增加 since、until、exchange、symbols、source。缺漏模式需完整日期與市場參數，最多稽核 3660 日，透過既有官方日曆確認日期，整個研究庫維持唯讀。此階段先交付明確回補計畫，後續需將日期窗與全域請求預算接入背景下載。

新增三項測試，包含來源與市場區分、未知可用時間、長缺口、未收交易日與命令唯讀性。最新全套 257 passed、51 skipped、10 warnings。

## Windows 排程入口

新增 ops/v3-research.ps1，提供 plan、run、register、status、disable、remove。任務名稱包含專案路徑雜湊，修改既有任務前核對 description 的專案擁有權。預設每日 Windows 本地時間 20:30，本機時區已查為 Taipei Standard Time。使用目前使用者的 Interactive／Limited 身分，StartWhenAvailable、IgnoreNew、執行上限 15 分鐘。登入狀態是此版本排程的執行前提，關機或睡眠會延後到可執行時點。關閉瀏覽器不影響已啟用的系統排程。

plan 回傳來源、代號、回看天數及請求預算。register 需來源與控制資料庫寫入核准旗標，支援 ShouldProcess／WhatIf。設定檔只含公開代號及路徑，密鑰由既有啟動流程取得。run 重驗設定並呼叫同步命令，stdout/stderr 寫入唯一 log。註冊失敗會清除本次建立的設定檔。移除任務時保留研究資料與設定供審查。

本機原先有效執行原則為 Restricted，直接啟動腳本受阻。後續採 powershell.exe 子行程的 RemoteSigned 執行本機腳本，永久設定保持 Restricted。已完成 parser 0 errors、plan、status 及 register -WhatIf。狀態為 not_registered，排程尚未啟用。全套 254 passed、51 skipped、10 warnings。

目前回看預設七個日曆日，上限三十日，更長停機缺口仍需明確日期批次回補。尚未完成以資料庫 cursor 自動探索任意長度缺漏、log 輪替及真實排程觸發驗收。

## 修復來源恢復舊值的回放錯誤

新增測試重現來源 A 改成 B 後恢復 A 的情境。原本僅用內容雜湊去重，恢復的 A 被丟棄，較晚訊號錯讀 B。修正後，無變化的重抓沿用當前版本，內容改變時將前一版本鏈入修訂識別碼，恢復 A 形成新的觀測版本。原始 A 的取得時間保留，A、B、新 A 可按各自時點回放。

另外在價格與游標提交的資料庫交易內核對預期前一版本。重疊日期窗的其他 worker 若已改變該價格，舊批次會整批失敗並需重新讀取，避免以過時版本建立修訂鏈。此變更只影響研究同步建立的新修訂，既有已遺失的恢復事件仍需來源證據才能重建。

先以新回歸測試觀察到 1 failed，修正及加入競爭保護後全套 252 passed、51 skipped、10 warnings。Windows 排程入口仍待完成。

## 過期工作恢復與日曆證據

claim_job 成功接手租約時，同一交易將相同 job_key 遺留的 running 紀錄標為 interrupted，並保存 LEASE_RECLAIMED。有效租約仍會阻擋接手。舊 token 無法在接手後建立新 run 或提交資料。interrupted 表示該工作已失去有效租約，程序是否仍存在需另查。既有游標不因接手改變。

research_sessions 現在保留官方日曆的休市日期清單與 schedule_sha256，雜湊輸入為市場、年度及排序後休市日期。同步命令將日曆證據連同來源 URL、取得時間寫入 run plan，重新抓取日曆不會改變相同日期窗的 job_key。日曆來源自身的臨時休市更新能力仍需來源驗收。

新增過期接手及日曆證據保存測試。最新全套 250 passed、51 skipped、10 warnings，退出碼 0。正式資料抓取與 Windows 排程尚待驗收。

## 執行紀錄與版本 manifest

研究 SQLite 新增 research_job_run，保存 run_id、job_key、起迄 UTC 時間、running／committed／partial／failed 狀態、日期計畫及結構結果。日 K 同步成功時於同一筆交易提交行情、游標與 run 結果。若 run 不存在或已結束，整批交易回滾。部分資料與來源失敗保存狀態及缺日清單，非預期例外保存固定 BATCH_PROCESSING_FAILED 碼，避免寫入例外訊息中的來源內容或機密。

成功紀錄保存 input_versions，逐列記錄行情時間與來源內容版本，並以 job_key 與版本清單產生 input_sha256。等值十進位內容重抓維持同一內容雜湊，取得時間和 run_id 各自保存。可用 `research_job_status --archive <檔案> --runs` 查詢最近 20 次執行。來源原始回應、公司行動與日曆版本的完整快照尚待補足。

本輪全套 248 passed、51 skipped、10 warnings。補充命令查詢斷言後，儲存與批次相關測試 36 passed。完整程式範圍的持續排程與其他研究資料類型仍待實作。行程被強制終止時可能保留 running 紀錄，後續狀態查詢需結合租約與新工作判斷中斷，這項恢復標記待實作。

## 可執行同步命令與股票數限制

新增 `sync_research_incremental` 命令。必填 archive、exchange、symbols、since、until，預設乾跑。最大請求預算 1 至 10，跨股票共用。乾跑查詢既有官方日曆後回傳日期、來源及最少行情請求量。execute 模式先驗證 source-authorized 與 allow-control-writes，再讀取本機股票主檔核對活躍普通股。來源批次不完整時輸出結構結果及非零退出碼，已提交游標保留。重跑相同日期窗能去重或保存來源修訂。

共享預約現已沿用 historical._touch_active_symbol，在 ProviderControl 列鎖內核對活躍股票數，再取帳戶請求額度。隔離資料庫測試驗證達上限阻擋新代號、既有代號可續用、期限屆滿後釋出名額。命令測試驗證多股票請求預算耗盡時停止後續來源呼叫。

已實際執行一筆匿名官方日曆乾跑，TWSE 2330、2026-11-18 至 19，請求預算 1。退出碼 0，官方日曆返回兩個交易日，取得時間 2026-11-19 21:20:17 台北。行情 API 與正式 ProviderControl 尚未執行。全套測試 246 passed、51 skipped、10 warnings。正式批次抓取仍需來源使用權與正式 ProviderControl 寫入的人工核准。持續排程、完整工作日誌、歷史修訂 manifest 及其他資料類型仍待完成。

## 工作租約與共享冷卻驗收

研究 SQLite 新增 research_job_lease，於抓取前以 job_key 取得具期限的隨機 token。占用時回傳 busy。提交資料及游標時在同一交易內檢查 token 與期限，逾期工作無法寫入。釋放只匹配原 token，舊 worker 無法釋放接手者的鎖。等待預算另加 300 秒作為租約期限，超時工作須重新取得租約。仍需在正式下載器設定有上限的網路 timeout。

shared_daily_fetch 現在於 provider 錯誤時將錯誤碼、失敗次數及冷卻期限寫至共用 ProviderControl，沿用 historical._retry_until 解析 Retry-After。以資料庫交易與列鎖更新，較短冷卻不覆蓋較長冷卻。配額預約端已檢查共用 backoff_until。

新增四項測試，包含占用工作禁止抓取、例外釋放、過期 token 隔離，以及共享冷卻持久化。持久化測試在子行程使用記憶體 SQLite 與獨立 Django settings，驗證累加失敗數與單調冷卻期限。全套 242 passed、51 skipped、10 warnings。active-symbol 保護、同步命令、完整 run 日誌及正式來源驗收仍待完成。

## 官方日曆及共享配額接線

新增 `market/services/research_sources.py`。research_sessions 沿用 market/providers/trading_calendar.py 的官方年度日曆與 session_dates，按市場及年度取得休市資訊後裁切日期，保留來源 URL 與取得時間。範圍限制少於 365 日，官方日曆不可得時回報錯誤。現有年度日曆對臨時休市及特殊週末開市的覆蓋仍須另驗。

shared_daily_fetch 沿用 build_historical_provider 與 minute_candles._reserve_vendor_request，後者共用既有帳戶級 ProviderControl。每次發送前先預約額度，預約失敗會回傳限流錯誤供批次重試處理。建立介面本身不預約。實際預約會寫入設定中的 ProviderControl，因此本輪只在隔離測試中注入預約介面驗證。

本輪新增五項測試，包含跨年假日、日曆失敗、每次請求預約、缺金鑰與日曆至 provider 至 SQLite 的完整 fixture 串接。全套結果為 238 passed、51 skipped、10 warnings。共享冷卻狀態回寫、active-symbol 限制、持續工作鎖、真實資料回補與 Windows 排程仍需完成。

## 批次游標驗收

### 日 K 批次匯入與重試

新增 `market/services/research_daily_sync.py::sync_daily_batch`，接受既有 provider 回傳的 DailyCandle、官方交易日清單及受限流保護的 fetch callback。dry_run 回傳穩定批次識別與日期計畫，實際執行按日期核對 OHLC 完整性、重複日期與範圍。資料完整才原子提交價格及游標。缺漏回傳 partial 與缺日清單，舊游標可供重跑。

每批最多 1 至 10 次請求，等待預算最高 3600 秒。逾時、連線失敗與限流可重試，等待採指數退避加抖動，並遵守來源提供的相對及絕對 Retry-After。授權失敗即返回錯誤碼。日線時間使用台北 09:00 至 13:30，回補資料的可用時間記為實際觀測時間。來源內容以規範化十進位文字建立雜湊，等值小數位表示共用版本。

新增 11 項隔離測試，最新完整結果為 233 passed、51 skipped、10 warnings。真實來源下載、共享配額 wrapper 接線、停牌與特殊交易時段辨識、部分資料暫存、完整同步日誌仍待完成。當前函式要求呼叫者提供可驗證的官方日期清單及來源限流介面。

行情版本與游標以同一 SQLite 交易提交。呼叫者提供 job_key、預期舊游標及下一游標，BEGIN IMMEDIATE 序列化競爭寫入，交易內檢查預期游標。另一 worker 已前進時拒絕舊批次。驗證失敗、版本衝突或資料串流中斷會整批回滾。相同內容重抓保留首次取得時間。呼叫者需將來源、股票、時間窗及解析版本組成穩定 job_key。

新增唯讀命令 `python manage.py research_job_status --archive <SQLite 檔案>`，輸出已提交批次數與游標。來源下載、交易日缺漏判定與重試接線仍在實作中。

本輪新增七項測試，涵蓋兩執行緒競爭、串流中斷、游標續跑及參數錯誤。最新全套結果為 222 passed、51 skipped、10 warnings，退出碼 0。下方 215 項紀錄保留為前一輪驗收結果。

完整設計見專案根目錄 P1_AUTOMATION_DESIGN.md。配套資料契約與來源盤點見 V3_DATA_CONTRACT.md、V3_DATA_SOURCES.md。

新增 `market/services/research_price_store.py`，實作行情版本保存、以訊號時間篩選可見版本、交易回滾與彙總。進一步透過 `python manage.py audit_research_coverage --archive <SQLite 檔案>` 唯讀列出各序列的行情及修訂數、已知可用時間的行情數和起訖。空檔案庫回傳 `empty`，路徑不存在時回傳命令錯誤。

已用測試專用 SQLite 檔案驗證重跑、修訂、時區、未知可用時間、原子回滾及稽核輸出。全套測試 215 項通過，51 項 MySQL 整合跳過，10 項既有警告。正式回補、來源同步接線、游標、其餘資料類型與 Windows 排程仍待實作。正式資料庫與排程的核准條件沿用原規格。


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


## 2026-11-23 04:02 未來成本、官方暖機與C0/C1並行研究接線

已核對留存TWSE/MOF原件，新增11/23～12/31研究成本/tick版本，原經濟參數與歷史target不變；兩期限preflight已無成本缺項。官方最新日線明確連接既有官方批次暖機，價差衝突拒絕；新取得TWSA事後休市證據只append真實取得時間，未重算舊2026。21日預覽現在只缺尚未發生的11/23日K。

固定C1 5/10在原訓練成員共6fit、0校準器，2025分類損失略改善但Ridge RMSE略變差；未新評2026。C0/C1×3/5共4研究runtime接入既有20:00配置，30天有限shadow、不發布。21:00接入原Composite action/conditional session證據，修正不能只讀coverage漏事件的adapter。任務定義未改、配置有備份；實跑waiting/no_inputs、0自然預測與結果，不能宣稱自然端到端完成。

兩Python完整各1017/1017 passed、52 skipped、10 warnings；正式MySQL唯讀1、29表筆數不變。8125十三項HTTP200，真實Fugle/搜尋/熱門/歷史/新聞/研究API保留，無新視覺驗收。詳見docs/v3/V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md、work/v3-parallel-live-evidence.json及v3-parallel-activation-evidence.json。原Goal IN_PROGRESS；下一步原P6自然資料到站/成熟證據與其他P3～P5獨立缺口，不追加校準或2026調參。


## 2026-11-23 11:09 2330分鐘保存與覆蓋監控驗收

新增15,951根既有分鐘快取／61日（8/21～11/20），真實取得11/23 10:37，逐批及整批重跑新增0；無原始逐根收據，historical_pit_certified=false，不啟動M1訓練。補分鐘coverage API、週報指紋，並修正fundamental/news/long兩庫未納入輸入指紋問題。正式MySQL唯讀1／29表不變，日K/calendar/registry SHA不變；8125九個GET HTTP200且Fugle即時來源保持。雙環境1049 passed, 52 skipped, 10 warnings in 152.41s／1049 passed, 52 skipped, 10 warnings in 173.98s。本輪fit0、無新標籤／發布／migration／前端變動；週報人工呼叫真實入口成功、重跑沿用，不稱自然觸發。完整證據見 V3_MINUTE_CACHE_PRESERVATION_REPORT.md。Goal IN_PROGRESS；僅2330，觀察室已解決，20:00自然觀測／長期PIT等限制仍保留。


## 2026-11-23 11:24 M1盤中PIT研究快照

新增獨立intraday-observed-price-input-v1／管理命令，沿用既有價格／日曆／FeatureStore／minute-entry-v2數學，與日線模型分離。完成K、實際到站、歷史同鐘點、10先前交易日及股張單位核對，ready輸入亦不冒充3/5日label。真實11/23 10:30與11/20 10:30均blocked、inserted0；前者分鐘實際取得晚於訊號、後者日曆當時未留存；未建立假快照、fit0。Fugle盤中端點未在共享唯讀allowlist啟用，未繞過或冒險重試403。正式MySQL唯讀1／29表、主要archive／registry SHA不變。雙Python 1063 passed, 52 skipped, 10 warnings in 156.81s／1063 passed, 52 skipped, 10 warnings in 158.51s，相關42 passed。詳見V3_INTRADAY_INPUT_READINESS_REPORT.md及work/v3-intraday-input-acceptance.json。僅2330、觀察室不再修改；Goal IN_PROGRESS，下一步獨立盤中成交與現金標籤工程／合法新分鐘觀測。
