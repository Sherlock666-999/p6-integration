# V3.0 測試與驗收證據

## 2026-11-22 17:04 歷史日K真實小批回補與續傳驗收

完整最終QA：work/v3-history-final-full-py312-20261122.log為899 passed、52 skipped、10 warnings／135.46s；py310為899 passed、52 skipped、10 warnings／140.59s。目標33 passed。pytest使用獨立work basetemp、no:cacheprovider、public network guard；無正式MySQL測試／無外連marker。真實來源14日K+8年曆HTTP、十二項8125最終API、正式唯讀及29表、TEJ九SHA、續傳／重跑實際證據合併於 work/v3-history-final-evidence-20261122.json。初輪暫存權限6 errors、首輪共享冷卻503、H2零HTTP拒絕保留；沒有把失敗刪掉。仍未完成歷史PIT／首次精確訓練／OOS／新增排程自然觸發。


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


## 2026-11-22 每週報告與外網隔離

- 週報／狀態初輪 33 passed；增加 CLI 壞 archive 檢查及修復舊排程測試後，相關 `test_research_weekly_monitor.py`＋指定 `test_official_scheduler_executes_isolated_saved_feed_without_network` **8 passed、10 warnings、11.55s**，`work/v3-weekly-network-fixed-targeted-20261122.log`。
- 第一輪全套兩環境各 **1 failed、847 passed、52 skipped**（605.18／622.60s），log `work/v3-weekly-full-py312-20261122.log`／py310。失敗是舊固定冷卻過期而跨程序實際連外，不掩蓋；兩次回應只在臨時庫，不算真實研究資料。
- 最終：QA-only sitecustomize transport guard 透過 PYTHONPATH 繼承至 Python 子程序，禁非 loopback socket.connect／create_connection／getaddrinfo；保留本機功能測試。`work/v3-qa312-env/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp <unique-work-dir>`，**849 passed、52 skipped、10 warnings、587.59s**；QA310 同參數 **849 passed、52 skipped、10 warnings、608.92s**。log `work/v3-weekly-guarded-full-py312-20261122.log`／py310；兩個原生 session 均已確認 terminal exit 0。外網嘗試 marker 0，guard 載入及範圍記錄於 `work/v3-weekly-final-safety-20261122.json`。
- 兩 QA DB port=65534、Fugle key 空白、RUN_MYSQL_INTEGRATION=NO、MYSQL_TEST_ALLOW_DROP=NO，獨立 basetemp；52 個 MySQL opt-in 不冒稱本輪通過。OMP／OpenBLAS／MKL threads=1 為 QA 資源限制，未改模型參數／門檻。
- `node --check market/static/market/js/app.js` exit 0；`node tests/frontend_regressions.cjs` **13 suites passed**。Django check 無問題，makemigrations --check --dry-run 為 No changes detected，log `work/v3-weekly-django-check-20261122.log`／`v3-weekly-migration-check-20261122.log`。
- 原生 PowerShell Parser／plan／register -WhatIf 與實際週報註冊完成；相同 action 一次性工作 08:40 自動到點，1 報告／1 journal，正式 worker 重跑 existing_report、重算 0。臨時 task 已移除。自然週日時程／休眠／模型漂移統計仍未驗證。
- 正式 MySQL 唯讀=1、29 表 count 未變；來源 SHA 不變，十個存在的輸入 SQLite 均 delete journal。8125 五個 API 200，FugleRestProvider 保留；本輪沒有瀏覽器畫面新驗收或首次真實訓練。

## 2026-11-22 03:42 absolute 與真實 Windows 維護工作

- RED：新增 absolute 測試先因缺新模組無法收集，`work/v3-absolute-red-20261122.log`。
- 相關最終：`pytest tests/test_research_absolute_labels.py tests/test_research_settlement_inputs.py tests/test_research_short_labels.py tests/test_research_long_returns.py tests/test_research_cash_training.py tests/test_research_cash_dataset.py tests/test_research_maintenance.py -q -p no:cacheprovider --basetemp <unique-work-directory>`，**122 passed、10 warnings、164.93s**；log：`work/v3-absolute-adapter-targeted-20261122.log`。
- 全套：`work/v3-qa312-env/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp <unique-work-directory>`，**842 passed、52 skipped、10 warnings、597.34s**；`work/v3-absolute-full-py312-20261122.log`。
- 相同參數 QA310：**842 passed、52 skipped、10 warnings、618.30s**；`work/v3-absolute-full-py310-20261122.log`。兩程序均真實 exit 0。測試禁止 MySQL opt-in、DB port 65534、不允許 drop、Fugle key 空白，只用隔離 fixture／temp；52 個 MySQL 案例不冒稱本輪已過。
- `ops/v3-maintenance-scheduler.ps1`：原生 PowerShell Parser、register -WhatIf、真實 register／start／status、Export-ScheduledTask 的日／月 XML 核對；4 新工作真實產生 4 log／4 journal，fit 0。`work/v3-unlock-final-evidence-20261122.json` 及 `v3-unlock-maintenance-trigger-check-20261122.json`。
- 實際資料：`work/v3_absolute_retained_probe.py` 四真實窗口均 blocked、所有 SQLite SHA 不變，非 fixtures。正式 MySQL 唯讀與 29 表 count 比對一致，五個 8125 API 200，來源仍 FugleRestProvider。

早期誤用不存在的 `test_research_total_return.py`、預設 Temp 權限錯誤及 cash 字串格式斷言已保留失敗 log；使用真實 `test_research_long_returns.py`、work basetemp、Decimal 比較後重驗。訓練／OOS 未執行、自然排程尚未觀察，未用上述通過數替代真實資料驗收。

## 2026-11-22 最小來源及 maintenance 最終來源

官方限制相關 46 passed；新 maintenance 與結算相關 15 passed，新 worker 最終 8 案通過。最終雙 QA Python 3.12.14／3.10.11、Django 5.2.18 全量各 **824 passed、52 skipped、10 warnings**（127.62／131.71 秒）；日誌 work/v3-maintenance-full-py312-20261122.log／py310。隔離候選 fit 僅 fixture 暫存庫，不是新真實績效，MySQL opt-in 52 案本輪未重跑。

實際 Windows 入口兩檢查點共四次 job 嘗試，evaluate=no_inputs、retrain=blocked_data，相同輸入重跑 unchanged_inputs；sourcebound 命令及 readback 在 work/v3-maintenance-sourcebound-execution-20261122.json。原 source 版 job 紀錄保留；來源／登記器 SHA 不變、features／labels 仍未建立，真實 fit 0。

來源真驗另列：TWSE／TPEx 停牌兩次 200（僅本批 2026）、FinMind 免費事件兩次 200（2025 收據 1 列）、6488 下一交易日限制以實際 CSV 獨立重解析相符。新 Windows 排程未註冊、自然時鐘與真實成熟結果未驗收，不以 exit 0／測試數替代。來源完整性、工具缺件與無訓練狀態見兩份最新來源／P6 報告。

## 2026-11-22 真實 Fugle 含息分鐘來源

先新增隔離測試，模組未建立時 collection error；實作後相關 32 passed、10 warnings。QA Python 3.12.14 與 3.10.11／Django 5.2.18 全量各 **816 passed、52 skipped、10 warnings**，104.49／107.29 秒。pytest 使用未連線測試資料庫設定（127.0.0.1:65534）、清空子程序 Fugle key、disabled quote mode、RUN_MYSQL_INTEGRATION=NO、每程序獨立 basetemp；沒有把正式 DB 用於測試。本輪未重跑 opt-in MySQL 52 案。

日誌 work/v3-benchmark-red-20261122.log、v3-benchmark-targeted-20261122.log、v3-benchmark-full-py312-20261122.log、v3-benchmark-full-py310-20261122.log。實際來源另驗：IR0001 271 根 HTTP 200、股利 HTTP 403／後續遵守冷卻停止；真正 promote 1 筆含息基準 evidence，非 fixture。來源、SHA、實際取得時間及結算缺項在 v3-real-benchmark-promotion-20261122.json。正式 readonly=1／29 表筆數一致，8125 Fugle 休市快取未變。未完成真實 ready label／首次精確訓練／獨立 OOS；沒有用測試數充當模型成效。

## 2026-11-21 前瞻研究核心最終來源

Python3.12.14：553 passed／51 skipped／10 warnings，44.53秒，exit0，`work/pytest-v3-shadow-final-reviewed-py312-da1dbe48353f4f1dacf1e7b2565c43b5.log`。Python3.10.11：同553／51／10，45.40秒，exit0，`work/pytest-v3-shadow-final-reviewed-py310-a9980e730714458a8ef90a2f06c8457b.log`。各自執行`python -m pytest -q -p no:cacheprovider --basetemp=<唯一work目錄>`，DJANGO_DEBUG=1／PYTHONUTF8=1／RUN_MYSQL_INTEGRATION=NO。51項MySQL opt-in未執行，10項既有棄用警告。

新增29項shadow測試與舊全部測試通過。隔離synthetic fixture驗證fit→register→research shadow→input→save→retry及錯誤；不當作真實前瞻、模型效果或成交樣本。三命令乾跑不推論／不fit、同版本不重訓、停用、防回填、時間與hash、兩期別均有測試。獨立算術驗證共用21日日K特徵。Django隔離check／migration dry-run正常，沒有新依賴或正式遷移。

實際七檔資料診斷ready0，前瞻模型／新fit／預測0，source hash不變；真實六檔CLI執行也inserted0、不建立假features檔。8125 healthz／readyz不可連線，本輪未實站驗收、未啟動服務或寫正式DB。原始證據`work/v3-shadow-real-readiness-20261121.json`、`v3-shadow-real-cli-inputs-20261121.json`、`v3-shadow-runtime-check-20261121.json`；詳見 V3_PROSPECTIVE_SHADOW_CORE_REPORT.md。

## 2026-11-20 首頁V3

3.12全479 passed、51 skipped、10 warnings，43.45秒，work/pytest-v3-ui-final-bff1968c10d3447db2ee802fe4841dfd.log；3.10同479／51／10，55.29秒，work/pytest-v3-ui-py310-final-3db37ccc98634d91823482e2cbc00c2f.log。新Node9組／舊11組，JS語法、Django與隔離migration檢查正常。

最終瀏覽器work/v3-ui-browser-20261120-154300/acceptance.json及兩截圖：七股、晚回應、十次額外V3請求0、三寬度無溢出／鍵盤／無JS、兩頁64秒共2次讀取，page error0。舊v1刷新刻意157次隔離，不能當完整正式行情驗收；沒有新事件／模型，更新版本分支僅Node隔離fixture。首輪無JS定位失敗與修正如 V3_STATUS_UI_ACCEPTANCE_REPORT.md。

## 2026-11-20 V3狀態API／Python3.12

新增24執行案例，3.10全套476 passed、51 skipped、10 warnings（52.76秒），work/pytest-v3-status-final-116530d0d7fe4c8cb4ba8ff9e6a5c07a.log。隨附Python3.12.14另建QA，同為476／51／10（45.65秒），work/pytest-v3-status-py312-cad1b2ba28934337a9a48e33a0bade66.log。依賴實際freeze保存，更正先前「3.12未安裝」僅代表先前未找到／未建立隔離QA，不是整機事實。

8125實際七股14個狀態請求、原搜尋／首頁／metadata等23GET期待全部符合；証據work/v3-http-status-acceptance-20261120-151222.json。476測試包含既有前端回歸，node語法／3.12Django check／隔離migration檢查正常；未跑正式MySQL測試、未作新瀏覽器UI互動驗收。重載兩次失敗及恢復狀態如 V3_STATUS_API_ACCEPTANCE_REPORT.md，不隱藏成一次成功。

## 2026-11-20 官方公開研究feed

最終452 passed、51 skipped、10 warnings，47.99秒；日誌work/pytest-official-atomic-final-7e858584f4ce4242b0b35bde1bb5835e.log。14項新測試含解析／時點／float／欄位口徑／錯誤與429／冷卻／版本及checksum／租約過期／原子提交／readiness唯讀。實際4個匿名來源HTTP200，119新觀測，重跑4來源請求0；沒有十二小時後無人同步或8125新部署驗收。詳見 V3_OFFICIAL_FEED_INTEGRATION_REPORT.md。

## 2026-11-20 PIT 特徵接合

最終全套438 passed、51 skipped、10 warnings，19.28秒；日誌work/pytest-pit-cutoff-final-ec478771fbcf4089b675065a70733e0c.log。新增13項涵蓋公司／日曆修訂、未來資訊隔離、財報多來源與YTD差分、除息動能／缺值與價格缺日、局部完整性撤回、乾跑、重試及特徵→成熟標籤→LongSample隔離整合。實際1,987公司、兩日曆、七檔v2快照均已保存，重跑0；七檔blocked_data，沒有真實長模型／回測。Django check無問題，隔離SQLite設定的makemigrations --check --dry-run無變更；未執行正式MySQL測試或8125部署。詳見 V3_PIT_FEATURE_ASSEMBLY_REPORT.md。

## 2026-11-20 長期現金權益／模型核心

全套 work/v3-qa-env、DJANGO_DEBUG=1、RUN_MYSQL_INTEGRATION=NO，`python -m pytest -q -p no:cacheprovider --basetemp=<獨立路徑>`：425 passed、51 skipped、10 warnings，15.29秒。最終日誌 work/pytest-v3-long-complete-0e38a0fac29049f0ace815fe3d88ae97.log。新測試含股利／拆併／複合事件、調整價與價格指數拒絕、不可成交、期數成熟與版本、未來資料不影響既有標籤、Ridge時序／縮放／產業／成本、JSON及非有限誤差拒絕。Ridge訓練測試只用隔離合成資料，無真實績效可報告。

實際快取價格journal新增6,239根、重跑0，26檔。readiness查得126日名目1,277、PIT0／不重疊時間1，252日0。新行動／完整性／標籤schema均0。實際長期模型0、回測null；未寫MySQL或部署8125。產物與命令見 V3_LONG_RETURN_CORE_REPORT.md。

## 2026-11-20 多來源新聞及時間關聯

work/v3-qa-env，DJANGO_DEBUG=1、RUN_MYSQL_INTEGRATION=NO；`python -m pytest -q -p no:cacheprovider --basetemp=<獨立路徑>`：396 passed、51 skipped、10 warnings，14.17秒。日誌 work/pytest-v3-news-current-11a37d172e784df88207f537df630d3a.log。十稿合一只建10條連線，權重不因轉載增加；知悉時間、跨股、回滾、舊稿不能恢復否認及未知發布日更正皆驗證。

真實六檔上市197筆、上櫃6488另20筆，上市重跑新增0；v3快照新增6+1，固定as_of重跑新增0。最新217觀測、修訂419、身份224、實際關聯0、特徵快照19，沒有製造真實同稿案例。未寫MySQL或部署8125。來源與實際檔名見 V3_NEWS_CACHE_INTEGRATION_REPORT.md。

## 2026-11-20 條件選價與登錄

全套 `python -m pytest -q -p no:cacheprovider --basetemp=<獨立路徑>`，work/v3-qa-env、DJANGO_DEBUG=1、RUN_MYSQL_INTEGRATION=NO：385 passed、51 skipped、10 warnings，13.07 秒。日誌 work/pytest-v3-selection-final-c49a4319ab934da98168177aba9bfcd4.log。新測試覆蓋三段時序、成熟標籤清除、未來結果不影響選擇、效用門檻、條件回退、候選時間／價位、JSON 重現與研究庫種類／不可覆寫。

本機25檔選擇器訓練1,859列、較晚1,837列全部等待。validate_limit_order_model --recompute 重訓／重播全部一致，最終結果 work/v3-selector-final-reload-d703e812b8e74657849516d880f0f63a.json。研究庫登錄新增1、重跑0，25檔重載各一筆一致；見 V3_LIMIT_SELECTION_REPORT.md。這不是新增 8125 網站功能驗收，也沒有正式 MySQL 寫入／migration。

## 2026-11-20 限價契約及比較

補充實際檢查：DJANGO_SETTINGS_MODULE=tests.p5_initial_sync_settings（:memory: SQLite），`manage.py check` 無問題、`makemigrations --check --dry-run` 無變更；`node --check market/static/market/js/app.js` 成功、`node tests/frontend_regressions.cjs` 為 11 suites passed。未啟動 MySQL migration，未重啟 8125。

work/v3-qa-env（Python 3.10.11／Django 5.2.18），DJANGO_DEBUG=1、RUN_MYSQL_INTEGRATION=NO；執行 `python -m pytest -q -p no:cacheprovider --basetemp=<獨立路徑>`，373 passed、51 skipped、10 warnings，12.64 秒。日誌 work/pytest-v3-limit-final-282d77dc0f994d90ab889a34e07320fd.log。新限價／比較測試 27 項通過，包含原規則與新規則在相同成本／訊號比較，沒有更改生產資料或模型。

實際唯讀執行 backtest_limit_order_model 嚴格與明確假設模式，25 檔、1,837 筆。結果 work/v3-limit-{strict,scenario}-ee08b1f44ffe4c3faf37351cd3402cfe.json。資料 manifest 與上一輪相同。嚴格模式全期績效為 null；假設模式五種方法平均淨報酬皆負。完整命令及解讀見 V3_LIMIT_ORDER_COMPARISON_REPORT.md。

## 2026-11-20 成本層回歸

命令：`python -m pytest -q -p no:cacheprovider --basetemp=<獨立工作路徑>`，使用 work/v3-qa-env，DJANGO_DEBUG=1、RUN_MYSQL_INTEGRATION=NO。實際 346 passed、51 skipped、10 warnings，12.33 秒。日誌：work/pytest-v3-cost-final-aecd01c0c47645e7aeb747121447816f.log。新測試涵蓋費用邊界、非法型別、日期、當沖隔夜、價格級距、滑價、context 隔離、配對排除與命令輸入。51 項為一次性 MySQL opt-in 整合測試，本輪未執行。

另實際執行 research_cost_sensitivity 3／5 日各一次：2,574／2,472 筆，排除零筆。兩份 result JSON 保存在 work/v3-cost-sensitivity-{3,5}d-result.json（PowerShell 重新導向產生 UTF-16）；不更動 MySQL 或舊研究產物。

更新日期：2026-11-19（Asia/Taipei）

## P0 隔離程式測試

環境：Python 3.12.14、Django 5.2.18、pytest 9.1.1；SQLite 測試設定；RUN_MYSQL_INTEGRATION=NO。

| 命令/範圍 | 結果 | 限制 |
|---|---|---|
| pytest tests/test_intraday_entry_model.py tests/test_next_day_range_model.py tests/test_entry_composite_model.py tests/test_intraday_provider.py | 46 passed、10 warnings | 隔離測試，不含 live data |
| pytest 全套 | 192 passed、51 skipped、10 warnings | 51 項需 MySQL opt-in；本輪未執行 |
| manage.py check --database default | 無系統檢查問題 | SQLite 設定 |
| manage.py makemigrations --check --dry-run | No changes detected | 不代表正式 DB schema 一致 |
| node --check；node tests/frontend_regressions.cjs | 11 suites passed | 前端迴歸與 P0 修改無直接績效關係 |

10 warnings 是 Django CheckConstraint.check 棄用提示。pytest 暫存路徑使用工作區 work 下的唯一目錄，避免 Windows Temp ACL 問題。先前錯誤的 HTTPS redirect 測試啟動設定已修正為 DJANGO_DEBUG=1，最終上述結果為最後通過結果。

## 網站與資料庫驗證

8125 /healthz、/readyz 曾回 HTTP 200；沒有重啟伺服器，無法證明新 P0/P2 程式已載入。P0 隔離測試期間未查 DB；P2 於 2026-11-19 另依設定只讀本機 MySQL 8.4.11 的 table/aggregate SELECT，沒有 migration 或資料寫入，coverage 見 DATA_COVERAGE_REPORT.md。MySQL 整合測試 51 項 skipped。

P2 的唯讀模型研究命令為 python manage.py research_daily_forecast --horizons 3 5，最終輸出 work/v3_p2_research_20261119_r5.json。研究結果明確標示 RESEARCH_ONLY，未接入產品頁面/API。

## V3 P2/P3、P4/P5/P6 檢查

P2/P3 實際研究數值與限制分別記於 V3_P2_REPORT.md、V3_P3_REPORT.md，原始聚合 JSON 位於專案 work/v3_p2_research_20261119_r5.json、work/v3_p3_research_20261119_r2.json。P4/P5 是資料可得性阻塞報告，P6 是不發布決策；沒有把缺資料狀態算成模型測試通過。

### 本輪實際執行

執行環境為專案 `requirements-test.txt` 隔離 venv：Python 3.10.11、Django 5.2.18、pytest 9.1.1、mysqlclient 2.3.0、python-dotenv 1.2.4、WhiteNoise 6.12.0。此電腦目前未安裝 Python 3.12，因此本輪沒有宣稱以 3.12 驗收。

| 命令 | 結果 | 限制 |
|---|---|---|
| `work/v3-qa-env/Scripts/python.exe -m pytest -p no:cacheprovider --basetemp=work/pytest-tmp-v3-20261119-b` | **201 passed、51 skipped、10 warnings** | 51 項 `test_mysql_integration.py` 因未設定 `RUN_MYSQL_INTEGRATION=YES` 而跳過；沒有對本機正式 MySQL 執行整合測試。 |
| `work/v3-qa-env/Scripts/python.exe manage.py check` | 無系統檢查問題 | 未執行資料同步或寫入。 |
| `work/v3-qa-env/Scripts/python.exe manage.py makemigrations --check --dry-run` | `No changes detected` | 僅檢查模型與 migration 檔案差異；沒有套用 migration，也不表示正式資料庫 schema 完全一致。 |

全域 Python 3.10.11 原先載入 Django 4.2.30 且缺少 WhiteNoise，導致多項環境不相容失敗；因此改用隔離 venv 重跑。隔離環境首輪剩一項 Fugle TLS 測試失敗，已在 `market/providers/fugle_http.py` 明確設定 `ssl.create_default_context()` 並保留禁止重新導向，最終全套結果為上表。10 項 warning 為 Django 6.0 將淘汰 `CheckConstraint.check` 的提示，尚未改動模型/migrations。

本輪 MySQL 仍只有先前已記錄的聚合 SELECT；測試中 51 項 MySQL 整合項目保持 opt-in 跳過。沒有 migration、資料回補、外部同步、網站重啟或正式 API/UI 部署驗收。

## 回測結果邊界

沒有在真實歷史資料上重跑新舊策略，因此沒有回測前後比較。49 列 legacy 摘要不能支持勝率。當前 P0 狀態為 RESEARCH_ONLY。

## P1 行情研究儲存層

歷史研究推論紀錄加入後，全套隔離 pytest 324 passed、51 skipped、10 warnings，退出碼 0。輸出 `work/pytest-v3-replay-aa6d703ffbf84fd09c658e57dc9142ee.log`。三項新增測試含不可覆寫、重跑、內容損毀校驗及管理命令實際路徑。

真實本機 `work/verify_v3_prediction_records.py` 透過 manage.py shell 執行，退出碼 0。2330 的 2026-06-04 三日訊號與 2026-06-08 五日訊號各新增一筆，重跑均 false。輸出 `work/v3-prediction-replays-6ffb2a2e29d145049ddcb9202df9f366.log`。模式 historical_replay、servable=false，尚無前瞻觀測驗收。

2026-11-20 模型參數登錄後全套 pytest 320 passed、51 skipped、10 warnings，退出碼 0，輸出 `work/pytest-v3-foldregistry-a4610db8c1a54f7791e51ccc929a75e3.log`。補充乾跑驗證前置檢查後，登錄專項 12 passed，輸出 `work/pytest-v3-foldregistry-focused-4891b56769364c98a35328952275108d.log`。

真實登錄命令為 `register_fold_models --archive work/v3-model-registry.sqlite3 --report work/v3-daily-manifest-artifacts-2f4f21c60536465cb5a77db7cbc83f2b.json --run-version manifest-folds-v1 --execute`。首次新增十二份、重跑零，load_model 與原 JSON 的十二份參數比對一致。輸出 `work/v3-foldregistry-900e9446fca54ee09d05083a51caf118.log`，各退出碼 0。正式網站預測未啟用。

2026-11-20 manifest 工程全套初輪 1 failed、315 passed、51 skipped。失敗為前端 fixture 使用真實時鐘與固定日期斷言。將 Clock 固定於 fixture 的 2026-11-19T04:20:00Z 後，全套 316 passed、51 skipped、10 warnings，退出碼 0。輸出 `work/pytest-v3-manifest-final-9cd57ec5a7dc4a2c9774b2cbee862890.log`。補充來源衝突及 source 選項後，相關專項 8 passed，輸出 `work/pytest-v3-manifest-command-7a3752167c6e4e64a9dad8875f1a1b71.log`。

本機 research_daily_forecast --horizons 3 5 --include-artifacts 退出碼 0，產生 `work/v3-daily-manifest-artifacts-2f4f21c60536465cb5a77db7cbc83f2b.json`。包含 25 檔內容 manifest，3／5 日各六份分段樣本 manifest。正式資料庫僅 SELECT，研究輸出寫至工作目錄。

分段模型 JSON 參數與重載功能加入後，全套隔離 pytest 314 passed、51 skipped、10 warnings，退出碼 0。輸出 `work/pytest-v3-modelartifact-b93e83b51ca545e5912991259972c20d.log`。測試含標準化與線性輸出的已知答案、JSON 往返一致性、未來標籤、零尺度、NaN 權重與特徵順序拒絕。

真實本機 research_daily_forecast --horizons 3 5 --include-artifacts 退出碼 0，產物 `work/v3-daily-fold-artifacts-7dbd07fbb60c4f5c9bbb02b671c7272c.json`，各六份成功模型。work/verify_v3_model_reload.py 比對 2330 兩個日期的原計算及重載結果，退出碼 0，兩個 reload_matches=true。輸出 `work/v3-model-reload-820fd92a92f547cb8a162706a23098b8.log`。模型維持 research_only。

研究評估登錄層加入後全套隔離 pytest 308 passed、51 skipped、10 warnings，退出碼 0。輸出 `work/pytest-v3-registry-c87fa618b97e41afaf72e82f84695f12.log`。實際命令解析發現 --version 衝突，改為 --run-version 並新增命令路徑回歸後，登錄專項 8 passed、10 warnings，輸出 `work/pytest-v3-registry-focused-b4d1c3ff421e474d973bf9d7341a3003.log`。

真實操作為 `python manage.py register_research_report --archive work/v3-model-registry.sqlite3 --report work/v3_p2_research_20261119_r5.json --run-version p2-20261119-r5 --execute` 執行兩次，新增兩筆及零筆。model_registry_status 回傳兩筆 report、research_only、servable=false。退出碼均 0。輸出 `work/v3-registry-observation-46eabf1de3e042ea83787daf2d3b0831.log`。此流程只寫獨立研究 SQLite。

特徵快照加入後，全套隔離 pytest 301 passed、51 skipped、10 warnings，退出碼 0。原始輸出 `work/pytest-v3-featuresnapshot-23f6c5282f6f4ae79d2bc08f8f68e132.log`。四項新增測試驗證不可覆寫、未知來源狀態、未來輸入、非有限值、損毀內容校驗及命令重跑。

真實研究檔案執行 `build_research_features --archive work/v3-news-observations.sqlite3 --exchange TWSE --symbols 2330 2882 2603 2618 1216 --as-of 2026-11-19T13:54:06.340030+00:00 --execute`，兩次退出碼 0，新增五筆及零筆。輸出 `work/v3-feature-snapshot-442f043a12cc45fdb38074eee6e9b4c2.log`。這是已保存研究公告的特徵快照，尚無投資預測驗證結果。

新聞特徵工程全套 296 passed、51 skipped、10 warnings，退出碼 0，輸出 `work/pytest-v3-newsfeatures-7b3b37966e3a4fee9279c4731847f605.log`。補充可核實零分與版本／輸入雜湊後，新聞特徵專項 10 passed、10 warnings，輸出 `work/pytest-v3-newsfeatures-focused-e37edaa243554aec988395b318cdcaa9.log`。測試含十份同稿、否認撤回、矛盾來源、過期及缺值、固定半衰期公式與零分中性。

真實命令 `python manage.py research_news_features --archive work/v3-news-observations.sqlite3 --exchange TWSE --symbols 2330 2882 2603 2618 1216` 退出碼 0。輸出 `work/v3-newsfeature-observation-8df42b953fa24f6db7e7d21edda37064.log`。五檔均無可採方向，news_score=null，來源為先前已匯入的本機公告。

官方重大訊息接入後全套隔離 pytest 287 passed、51 skipped、10 warnings，退出碼 0，輸出 `work/pytest-v3-annarchive-89ae6d71ab754a28bde0d1b0f9866326.log`。三項新增測試驗證標題改寫、否認分數及命令重跑。

真實本機執行 `python manage.py archive_research_announcements --archive work/v3-news-observations.sqlite3 --exchange TWSE --symbols 2330 2882 2603 2618 1216`，先 dry-run，再 execute 兩次。各退出碼 0，事件五件，新增五件及零件。輸出 `work/v3-official-annarchive-169dd64f3fef4730a847d599dd587fcf.log`。五件 strong、零件具方向分數，首次研究觀測時間為 2026-11-19 13:48:05 UTC。本輪沒有外部抓取，正式 MySQL 僅 SELECT。

新聞研究版本層加入後，全套隔離 pytest 284 passed、51 skipped、10 warnings，退出碼 0。原始輸出 `work/pytest-v3-newsarchive-511e21ef47524037b06e4addf3cb0132.log`。命令沿用 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一工作目錄>`。八項新增測試涵蓋否認修訂、可用時間、跨股票／市場、衝突、重試及欄位驗證。本輪未接入真實來源，研究儲存測試採 fixture。

本機快照接入最終全套 276 passed、51 skipped、10 warnings，退出碼 0。輸出 `work/pytest-v3-snapshot-final-b2d74f429b3646d29c700b0bd7dc6505.log`。命令沿用隔離 venv pytest。

真實本機資料以 `python manage.py archive_fundamental_snapshots --archive work/v3-fundamental-observations.sqlite3 --exchange TWSE --symbols 2330 2882 --execute` 執行兩次，各退出碼 0，新增九筆及零筆。接續 audit_research_fundamentals 成功。輸出 `work/v3-fundamental-archive-63a30a193a6a411b9363928c10eab0bc.log`。MySQL 僅 SELECT，寫入獨立研究 SQLite。本機來源資料為目前快照，公告時間仍 unknown，無法用於更早日期的 PIT 回測。

財報研究儲存加入後完整回歸 269 passed、51 skipped、10 warnings，退出碼 0，原始輸出 `work/pytest-v3-fundamental-37bf33ea7cba4ab898b7cc461d311758.log`。增加唯讀 coverage 命令後，`python -m pytest tests/test_research_fundamentals.py -q -p no:cacheprovider --basetemp=<唯一工作目錄>` 為 9 passed、10 warnings，退出碼 0，輸出 `work/pytest-v3-fundamental-focused-2a5c95a0a3b9422aa6b4a87de9bdda79.log`。測試使用隔離 SQLite，涵蓋公布／取得／可用時間、單期與累計、修訂、衝突回滾、負值／零值／缺值及命令唯讀性。

自動回補與排程整合後，全套 pytest 261 passed、51 skipped、10 warnings，退出碼 0，輸出 `work/pytest-v3-backfill-final-2dfcab2fc914492f92e0a195aadd5dde.log`。命令沿用隔離 venv 的 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一工作目錄>`。測試以兩個相隔逾 365 日的 fixture 交易日，驗證第一輪一個請求預算提交一窗，第二輪只補剩下窗口，第三輪零來源呼叫。排程 plan／WhatIf 回歸亦通過。

缺漏稽核新增三項測試，全套隔離 pytest 257 passed、51 skipped、10 warnings，退出碼 0。輸出 `work/pytest-v3-gaps-2355ca73d4334581be708a588479dd98.log`，使用 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一工作目錄>`。命令測試在執行前後比對 SQLite 檔案 bytes 相同，官方日曆使用明確 fixture，實際來源長期缺漏尚待現場驗收。

Windows 排程腳本解析 0 errors，已實際用子行程 RemoteSigned 執行 plan 與 status，回傳 not_registered。register -WhatIf 測試確認設定檔未建立或改變。永久執行原則保持 Restricted。完整隔離 pytest 254 passed、51 skipped、10 warnings，退出碼 0，輸出 `work/pytest-v3-scheduler-71912cc63d2d4b56aafdef28184e6030.log`。正式任務註冊與定時觸發尚待驗收。

來源恢復舊值回歸測試在修改前重現 revisions 只有 2 筆而預期 3 筆。修復修訂鏈並加入交易內預期版本檢查後，全套隔離測試 252 passed、51 skipped、10 warnings，退出碼 0。命令 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一工作目錄>`，原始輸出 `work/pytest-v3-revert-c1da264a63b74716b7405e5ecfdb88aa.log`。驗證 A、B、A 時點回放、等值重抓及重疊批次舊版提交失敗。

過期租約恢復及日曆證據保存後，隔離 venv 全套 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一工作目錄>` 退出碼 0，250 passed、51 skipped、10 warnings。輸出 `work/pytest-v3-recovery-69fe0f7e7cda4879881db85724b35f0d.log`。新增測試驗證有效租約阻擋接手、過期後標記中斷、游標保留、舊 token 建立 run 失敗及日曆證據保留。

run log 與 manifest 的全套 pytest 退出碼 0，248 passed、51 skipped、10 warnings，原始輸出 `work/pytest-v3-runlog-b643b2d544c045fc9f84acc2476c4d78.log`。補充 `research_job_status --runs` 查詢斷言後，執行 `python -m pytest tests/test_research_daily_sync.py tests/test_research_price_store.py -q -p no:cacheprovider --basetemp=<唯一工作目錄>` 得到 36 passed、10 warnings，退出碼 0。輸出 `work/pytest-v3-runlog-focused-93bb0855a3eb457182d050776ff645af.log`。測試含 manifest 重算、重抓一致性、機密樣式字串未入紀錄、partial 記錄及 run 結果失敗導致交易整批回滾。

同步命令及股票數限制驗收最新全套 246 passed、51 skipped、10 warnings，退出碼 0。原始輸出 `work/pytest-v3-command-9b1c4485fa654edf889c2a6c4aab53b9.log`。使用既有隔離 venv，命令 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一工作目錄>`。

真實日曆乾跑命令為 `python manage.py sync_research_incremental --archive work/v3-research.sqlite3 --exchange TWSE --symbols 2330 --since 2026-11-18 --until 2026-11-19 --max-requests 1 --dry-run`。退出碼 0，回傳官方日曆的兩個交易日。原始輸出 `work/v3-sync-dryrun-df93b01969c949b3a29c66aa7cf30d8e.log`。此命令只查官方日曆，沒有執行行情抓取或研究檔案建立。

工作租約與共享冷卻最新全套結果為 242 passed、51 skipped、10 warnings，退出碼 0。原始輸出 `work/pytest-v3-lease-74dbf64415c34d04a60ba8c988b447d8.log`，使用隔離 venv 的 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一工作目錄>`。新增記憶體 SQLite 子行程驗證 ProviderControl 冷卻持久化。正式 MySQL 與 Windows 排程本輪未變更。

官方日曆與配額接線的最新全套驗收使用相同隔離 venv，命令 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一工作目錄>`，退出碼 0，238 passed、51 skipped、10 warnings。原始輸出 `work/pytest-v3-sources-d29c6f71f9f84231b250c03bddd3dcfa.log`。新增五項 fixture 測試涵蓋日曆、共享請求預約與研究資料提交。正式 ProviderControl、來源 API 與 Windows 排程本輪未執行。

日 K 同步函式驗收的最新全套結果為 233 passed、51 skipped、10 warnings，退出碼 0。命令使用隔離 venv 的 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一工作目錄>`。原始輸出位於 `work/pytest-v3-sync-238b91dc99b9417287cad28b3d346515.log`。新增測試透過 provider 形狀的 fixture 及注入時鐘驗證日期缺漏、錯誤資料、限流重試、等待預算與真實觀測時間。來源 API 的實際批次下載仍待驗收。

後續批次游標驗收使用同一隔離環境，新增串流中斷、原子游標提交及兩執行緒競爭測試。最終全套命令為 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一工作目錄>`，退出碼 0，222 passed、51 skipped、10 warnings。原始輸出為 `work/pytest-v3-cursor-45c62166dc014d7682dbe10e7d2e660c.log`。job status 命令已由 fixture 驗證批次數和游標。本輪外部擷取與正式資料庫寫入均未執行。

在 Python 3.10.11、Django 5.2.18 隔離環境以 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一工作目錄>` 執行全套測試。退出碼 0，215 項通過、51 項 MySQL 整合跳過、10 項既有警告。新增 14 項以測試專用 SQLite 檔案驗證行情可見性、資料驗證、冪等、重複版本衝突整批回滾與唯讀稽核。原始輸出位於 `work/pytest-v3-price-49ad8612e103471d8adbb9ac6a4c72c9.log`。真實資料回補與背景執行尚待驗收。
# 2026-11-20 程序歸屬最終完整回歸

最終來源固定後，Python3.12.14：496 passed／51 skipped／10 warnings，80.44秒，exit0；日誌 `work/pytest-v3-ops-final-py312-ea2b80f394d24997a56ce4f3d99e0594.log`。Python3.10.11：同496／51／10，81.72秒，exit0；日誌 `work/pytest-v3-ops-final-py310-af4dd0cbb42340c99135e9fcdd328dd5.log`。命令為各隔離venv的 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一work目錄>`，環境DJANGO_DEBUG=1、PYTHONUTF8=1、RUN_MYSQL_INTEGRATION=NO。51項需獨立MySQL的opt-in未執行；10個既有棄用警告。原UI／前端測試保留通過，沒有因運維修復改模型。

新增17項程序安全測試，包含兩環境各一次真實隔離Windows父子程序啟停；實際網站／worker各2程序，全部退出。8125只讀stop-plan=verified／changed=false，原網站與新聞worker保持運行。失敗重現、初輪HasExited錯判及修正證據見 `V3_PROCESS_OWNERSHIP_REPORT.md`。未執行正式停止／重啟或任何DB migration。

# 2026-11-21 候選治理完整回歸

固定最終來源，3.12.14：524 passed／51 skipped／10 warnings，75.07秒，exit0，`work/pytest-v3-governance-final-py312-d61e8fc10eb04c2f9263d2946e160bde.log`；3.10.11：同524／51／10，74.36秒，exit0，`work/pytest-v3-governance-final-py310-23c7ffa37f114a16a8ec85a99c59d2e2.log`。命令各隔離venv的`python -m pytest -q -p no:cacheprovider --basetemp=<唯一work目錄>`，DJANGO_DEBUG=1／PYTHONUTF8=1／RUN_MYSQL_INTEGRATION=NO。51項MySQL opt-in沒有執行；10個為既有棄用警告。新增25項治理（含3種Windows wrapper）及3項API測試；先前治理／API專項52通過。隔離Django check、migration dry-run無變更。

真實15產物30控制事件、重跑0，原registry hash不變；Windows真實產物rollback只乾跑，ledger hash不變。API實讀研究檔服務取得15rejected／發布0，沒有模型推論或正式DB資料操作。今日8125與既有P6 DB端點不可用，健康／就緒不可連線；**沒有今日8125實站驗收或服務重啟**。隔離API結果與昨日瀏覽器結果分開。見 V3_CANDIDATE_REVIEW_LEDGER_REPORT.md 及 work/v3-governance-runtime-check-20261121.json。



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
