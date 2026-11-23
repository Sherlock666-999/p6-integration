# V3.0 開發及操作手冊

## 2026-11-22 17:04 歷史日K真實小批回補與續傳驗收

新增命令 promote_research_history_receipts（預設dry-run、明確--execute、max-batches限制），只重放本機可信收據並用原batch/cursor；audit_research_history以readonly串流輸出逐股逐年來源覆蓋，新輸出採x模式避免覆蓋舊證據。8125及原MySQL資料夾恢復使用既有ops啟動腳本，禁止重新初始化。新Fugle增量／獨立觀測profile已測，但四任務尚未註冊。實際命令、收據保存方式、冷卻、已知阻礙與回退見 V3_HISTORICAL_OHLCV_BACKFILL_REPORT.md。


## 2026-11-22 10:44 唯讀共用配額與真實38根日K入庫

本輪已將唯讀網站與研究 Fugle transport 接到同一本持久控制檔：沿用既有配額／間距／活躍股設定、承接先前限制、完整60秒交接隔離及跨程序 request lease；缺檔或政策不符拒絕外連，不自動重建配額、不重試股利403。正式 ProviderControl 不寫入。兩個實際程序共3次出站（歷史2、報價1），8125十二項API最終全200／唯讀標頭，2330仍為FugleRestProvider，最後成交11/20，取得時間今天10:38:35。

兩檔2330／6488原10/23～11/20請求都HTTP200但缺10/23，父工作維持partial；將已取得、來源SHA／代號／市場驗明且完整的10/27～11/20十九日區段，各19根以原batch／游標離線入庫，額外HTTP0。沒有將子區段當成完整21日暖機。研究日K由8,250增至 **8,288筆、1,969檔、2025-03-03～2026-11-20**；本輪新增2025資料0、真實2026資料38，first_seen／available用今天實際處理時間，不回填歷史。直接Fugle來源各19根，仍缺10/23與尚未發生的11/23；其他價格來源分開，沒有拼接。

合格首次訓練特徵0、精確現金樣本0；3／5日已保存ready／pending／blocked各0／0／0，archive仍未建立。首次新契約真實訓練與獨立OOS未執行，舊負結果與15筆registry不變。完整公司行動、交易限制、成交成本與PIT證據仍欠缺；保持 **IN_PROGRESS／RESEARCH_ONLY／servable=false**。

Python3.12.14／3.10.11、Django5.2.18各 **870 passed、52 skipped、10 warnings**（596.47／622.68秒）；目標51 passed，公開網路guard marker0，MySQL opt-in本輪未跑。Django check通過、migration無差異；正式native readonly=1、29表筆數不變。保留初輪QA的301環境錯誤、交接期quote503、輔助程式誤讀日曆欄位而在HTTP前失敗的證據，沒有僅以exit0冒稱來源成功。

完整報告：`docs/v3/V3_SHARED_READONLY_CONTROL_REPORT.md`；機器證據：`work/v3-shared-control-final-evidence-20261122.json`。既有9個Windows工作保留，本輪未新註冊。**20:00工作仍選官方價格來源，未自動使用本輪Fugle資料；定時Fugle增量／明確來源接線仍未完成**。evaluate仍缺observed輸入、retrain仍blocked_data；不以手動38根入庫宣稱排程端到端通過。下一步優先完成同來源增量與20:00觀測接線、獨立標籤archive及必要結算證據，沒有擴大搜尋平台。

唯讀incremental需config.readonly_acceptance_settings及--readonly-control、--source-authorized；禁止--allow-control-writes。控制檔只能在所有舊程序停止且承接限制後建立一次，遺失檔案不能以刪除／重設恢復。操作範例與停用／回退限制見本輪報告。高階backfill的唯讀排程接線尚未完成。


## 2026-11-22 每週研究證據

每週日台北 04:00 的 `WeeklyMonitor` 工作只讀既有研究 archive，報告保留於 `work/v3-weekly-monitor/<ISO週>-<input SHA>.json`，journal 為 `work/v3-weekly-monitor-jobs.sqlite3`。預設 plan／乾跑不建檔；實作流程與 08:40 計時驗收證據見 V3_WEEKLY_MONITOR_REPORT.md。

```powershell
.\ops\v3-weekly-monitor.ps1 -Action plan
.\ops\v3-weekly-monitor.ps1 -Action status
# 需要人工檢查時才啟動，輸入未變就讀原報告。
.\ops\v3-weekly-monitor.ps1 -Action start
# 回退只停用未來觸發；不刪報告、config、研究資料。
.\ops\v3-weekly-monitor.ps1 -Action disable
.\ops\v3-weekly-monitor.ps1 -Action remove -WhatIf
```

目前原生設定為 InteractiveToken、StartWhenAvailable、IgnoreNew、15 分鐘；**需要使用者已登入且接電，轉電池會停止**。正常週日時程、電源切換／休眠恢復未驗收，不宣稱所有開機條件均會自動執行。沒有新增 Windows 密碼、改全機執行政策、對正式 MySQL 建表或開公開服務。腳本若受執行政策限制，可在單一 PowerShell 子程序依現行政策使用 `-ExecutionPolicy RemoteSigned -File`，不更改全機設定。

QA 的 `work/v3-weekly-public-network-guard-20261122` 僅供測試子程序 PYTHONPATH，不可安裝至正式網站環境。重現 QA 使用無 Fugle key、DB port=65534、MySQL opt-in=NO、獨立 basetemp；不能以臨時 fixture／過期冷卻宣稱真實來源通過。

## 2026-11-22 本機維護日／月排程

`ops/v3-maintenance-scheduler.ps1` 管理本專案擁有的四個研究工作，已註冊：evaluate TWSE／TPEX 每日 21:00，retrain TWSE／TPEX 每月 1 日 22:00。原官方同步與 20:00 保存工作不變。來源／成本目前未配置，工作記錄缺項、不發布、不寫 MySQL、不抓網路。首次 absolute 版本尚未接入此排程。

```powershell
.\ops\v3-maintenance-scheduler.ps1 -Action plan -JobKind evaluate -Exchange TWSE
.\ops\v3-maintenance-scheduler.ps1 -Action status -JobKind retrain -Exchange TPEX
# 限需要人工觀察時啟動，不必每日手動輸入。
.\ops\v3-maintenance-scheduler.ps1 -Action start -JobKind evaluate -Exchange TWSE
# 安全回退只停指定擁有工作，保留研究 archive。
.\ops\v3-maintenance-scheduler.ps1 -Action disable -JobKind evaluate -Exchange TWSE
```

default plan／register -WhatIf 不啟動作業；remove 只移除指定 task，保留 config／journal／研究結果。配置需匹配固定 schema、專案、解譯器 SHA 與當前未配置來源，不能靠改 JSON 偷開訓練。InteractiveToken 需已登入；StartWhenAvailable 是補跑設定，尚未以真實休眠驗收。操作不改全機執行政策、時區或保存登入密碼。詳見 V3_P6_MAINTENANCE_REPORT.md，下一個真實資料驗收以 V3_MINIMAL_UNLOCK_STATUS.md 為準。

## 2026-11-21 前瞻研究影子操作

先以 `python -m work.v3_shadow_readiness_audit` 只讀檢查既有研究檔（實際請使用已安裝依賴的隔離venv）。目前七檔ready=0，不能據此fit或發出真預測。`manage.py help train_research_shadow`、`help build_daily_shadow_inputs`、`help run_research_shadow` 提供參數；三者預設乾跑。訓練需已有PIT列與成熟標籤JSON，未完成的自動join不可由每日手填或假造歷史available_at替代。

資料就緒後，順序為保留當時可得輸入／成熟訓練資料→以新版本fit與登錄shadow_model_json→research_model_lifecycle register／shadow（只研究）→當日20:00取得ready快照→五分鐘內run_research_shadow --execute。missed訊號只記缺漏，不倒填預測；duplicate保存與同版本train重跑沿用原資料。模型expires不延長，訓練變更需新版本。publish仍未開放，rollback／disable可停止後續研究影子，不等於恢復舊合格正式模型。完整範圍與現況見 V3_PROSPECTIVE_SHADOW_CORE_REPORT.md。

以上為已測介面順序，**不是已啟用Windows排程或已有可用真實模型**。目前來源不足、8125不可連線；沒有啟動服務／抓來源。後續四類作業、到期結算與完整發布仍待實作。

## 2026-11-21 候選審查操作

`python manage.py research_model_lifecycle --registry work/v3-model-registry.sqlite3 --ledger work/v3-model-governance.sqlite3 --action status` 唯讀查看候選控制紀錄。完整參數可用manage.py help；沒有--execute就不建立台帳。register／review／disable／retire／rollback執行需32hex request-id及最新expected-revision，重試沿用原request-id；status後續修訂須重新讀取。shadow／publish目前明確受阻，不能用CLI略過資格／批准。

`Get-Help .\ops\v3-rollback.ps1 -Detailed` 可查看Windows安全停用包裝器。預設只計畫，支援-DryRun、-Execute及-WhatIf；rollback只表示控制紀錄disabled／不推薦，**沒有恢復舊正式模型**。不要把正式資料庫或模型registry檔案當作ledger路徑。今天既有P6資料庫端點／8125不可連線，此命令與隔離測試均未啟動服務；沒有宣稱網頁已更新。詳見 V3_CANDIDATE_REVIEW_LEDGER_REPORT.md。

V3狀態與缺項：`http://127.0.0.1:8125/api/v3/model-status/`、`data-coverage/`及個股`predictions/<symbol>/?market=TWSE&horizon=3d`。股票端點預設TWSE，上櫃須明示TPEX；沒有核准模型就null，不在HTTP抓資料或訓練。契約見 V3_API_STATUS_CONTRACT.md。

新增3.12QA：`work/v3-qa312-env/Scripts/python.exe`，原requirements-test及freeze已實測476通過；隨附runtime可用，沒有更換系統Python。`manage.py audit_release_candidates --registry work/v3-model-registry.sqlite3`只讀重算報表門檻。網站仍用原ops入口；若要指定新環境，`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ops\p6-local.ps1 start -Port 8125 -PythonPath .\work\v3-qa312-env\Scripts\python.exe -IntradayMode inherit`。先status，不應重複啟動既有新聞worker；程序紀錄須依實際PID及建立時間，舊備份不能直接當仍存活的PID還原。詳見 V3_STATUS_API_ACCEPTANCE_REPORT.md。

官方研究feed：`sync_research_official_feeds --archive work/v3-public-official-feeds.sqlite3 --sources twse_total_return twse_exright_forecast tpex_exright_forecast tpex_exright_reference`。預設乾跑；`--fetch-execute`才請求，最多4次，成功冷卻12小時、失敗退避及Retry-After、租約／run保存，不寫MySQL。命令不代表已註冊排程。`audit_long_horizon_data`新增可選`--public-feed-archive`，唯讀列出資料數與不可作標籤的原因。預告／參考不得手動當完整行動證明，TR close不能補open。來源顯名、實際命令與119筆資料證據見 V3_OFFICIAL_FEED_INTEGRATION_REPORT.md。

公司主檔研究版本：`archive_research_company_cache --archive work/v3-company-observations.sqlite3 --execute`；預設乾跑，只SELECT現有公司，新增及修訂寫獨立SQLite，不抓官方公司數。日曆：`archive_research_calendars --archive work/v3-calendar-observations.sqlite3 --exchanges TWSE TPEX --years 2026 --fetch-execute`；不加執行旗標不HTTP／不建檔，最多6個年度來源請求。

長期特徵：`build_long_research_features` 必填七份 `--company-archive/--calendar-archive/--price-archive/--action-archive/--fundamental-archive/--news-archive/--feature-archive`、`--exchange`、`--symbols`、`--price-source`、`--action-source`。預設只讀；`--execute`才保存，已有研究庫不自行初始化成假資料。`--as-of`省略採當下；固定同一時點可驗重跑0。PowerShell時間可用 `[DateTimeOffset]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ss.ffffffzzz')`，避免Python3.10不接受七位小數秒。缺資料照實保存blocked_data，不發起補抓，不訓練或發布。見 V3_PIT_FEATURE_ASSEMBLY_REPORT.md。

價格快取研究journal：archive_research_daily_cache --archive <新研究SQLite> --all-cached --execute，預設乾跑，限50組／100,000根。只讀現有日K，source前綴cached-daily:，first_seen及available是實際匯入時間，不倒填；不可用它證明舊訊號PIT。

長期稽核：audit_long_horizon_data --price-archive <價格庫> --fundamental-archive <財報庫>，可另給action archive/source。它只讀、只報缺項與名目價格路徑，不擬合模型。完整範例見 V3_LONG_RETURN_CORE_REPORT.md。公司行動無列不能推定完整，總報酬基準不能用price index替代；126／252為交易日代理，不是精確曆月。

多來源研究：`archive_research_cached_news --archive <研究SQLite> --exchange TWSE --symbols 2330 2881 2882 2603 2618 1216 --execute`；TPEX另批。預設乾跑、不建立檔案，每批最多50檔／10,000觀測。只讀現有快取，無HTTP或正式寫入；未知分析權限留metadata。政策見 V3_NEWS_SOURCE_POLICY.md。build_research_features保存v3；關聯的source_cutoff／input SHA會更新，舊快照保留。未知發布日的已核實否認仍撤回舊分數，無可採方向時news_score=null。

條件效用：backtest_limit_order_model 以較早 --cutoff 訓練分位數，另指定較晚 --selection-cutoff 訓練／驗證選擇器。保存 --include-samples 後，可用 validate_limit_order_model --report <完整JSON> --recompute 重現全部模型／決策；沒有完整樣本只可查 artifact integrity，不能聲稱已重播。register_limit_selector --archive <獨立研究SQLite> --report <完整JSON> --model-id <名稱> --run-version <版本> 預設乾跑，--execute 才不可覆寫登錄，兩種模式都先重現。限價模型使用 load_limit_selector，不能用日線 fold 的 load_model。實際命令、固定門檻與限制見 V3_LIMIT_SELECTION_REPORT.md／V3_LIMIT_SELECTION_PROTOCOL.md。不可自行將登錄等同發布。

限價研究用 `backtest_limit_order_model`；需明列 cutoff、成本有效日期／版本／費率／折數／最低費／稅率／滑價／來源。預設嚴格阻擋未知交易限制，明確的 `--allow-unverified-constraints` 僅用於假設回放；`--include-samples` 包含逐筆候選及結果。命令不抓資料、不寫 MySQL，來源重複需 --source。可重現完整命令與實際結果見 V3_LIMIT_ORDER_COMPARISON_REPORT.md。不要將這些假設成交或經驗分位數當成實際成交率／獲利機率。

成本比較：`python manage.py research_cost_sensitivity --input <JSON>`。輸入 profiles 明列日期、費率、折數、最低費、稅率、滑價與來源，trades 明列合法價格字串、股數、單位、買賣日期。命令不連 DB／網路，輸出 input SHA 及配對摘要。不同情境任一無效，該筆全部排除並列原因，確保相同樣本比較。不得把輸出當真實成交或回測發布資格。實際本機結果與公式見 V3_COST_SENSITIVITY_REPORT.md。

歷史研究重播可用 `python manage.py replay_research_prediction --registry <模型研究庫> --archive <重播紀錄庫> --exchange TWSE --symbol 2330 --model-id daily-fold-2026-06-04 --run-version manifest-folds-v1 --horizon 3 --signal-date 2026-06-04 --features <七項特徵JSON> --dry-run`。execute 保存不可覆寫紀錄。特徵 JSON 需完整符合原模型的 schema。研究模型只接受原凍結分段日期，輸出固定 historical_replay 與資料可用性未驗證。

完整分段模型可用 `python manage.py register_fold_models --archive <模型研究庫> --report <含manifest的模型匯出JSON> --run-version <版本> --dry-run` 驗證，execute 保存參數。load_model 必須指定 model_id、version、horizon，回傳經雜湊檢查的 JSON。model_id 形式為 daily-fold-加原測試起日。所有模型仍為 research_only，servable=false，正式啟用流程尚待驗證。

research_daily_forecast 現在輸出 data_manifest 與 series_provenance。include-artifacts 另含各分段訓練、校準及測試樣本雜湊。多來源股票必須以 source 指定 provider，否則命令拒絕默默覆蓋資料序列。相同資料的精確內容可透過 input_sha256 核對。

使用 `python manage.py research_daily_forecast --horizons 3 5 --include-artifacts` 可在原始研究報告附上各分段標準化、模型權重及校準器。產物為 JSON，可用 research_model_artifacts.predict_fold_artifact 於原凍結測試期重現研究輸出。訊號日期超出原期間會拒絕。資料與統計門檻未通過，這些產物目前維持研究資格。

研究評估報告可用 `python manage.py register_research_report --archive <登錄檔案> --report <既有日模型評估JSON> --run-version <版本> --dry-run` 檢查，execute 時保存報告與資料 manifest。使用 `python manage.py model_registry_status --archive <登錄檔案>` 核對雜湊及狀態。include-reports 可讀完整評估與 manifest。此版本登錄 evaluation_report，後續可執行模型產物與發布流程仍待完成。

使用 `python manage.py build_research_features --archive <新聞研究檔案> --exchange TWSE --symbols 2330 2882 --as-of 2026-11-19T13:54:06.340030+00:00 --dry-run` 檢查新聞特徵快照。execute 保存同鍵不可覆寫的快照。重現時固定 as-of，時間使用最多六位秒小數。命令目前建立新聞 baseline 特徵，價格、法人及基本面整併仍待完成。

可用 `python manage.py research_news_features --archive <新聞研究檔案> --exchange TWSE --symbols 2330 2882` 讀取目前研究特徵，as-of 可指定帶時區時間。結果含獨立事件、多空、撤回、矛盾、缺漏旗標、規則版本與輸入雜湊。既有規則分數縮放及固定半衰期只用於研究特徵，尚待歷史消融驗證。story_id 的跨來源對照須有可信事件依據。

官方重大訊息研究保存可用 `python manage.py archive_research_announcements --archive <研究檔案> --exchange TWSE --symbols 2330 2882 --dry-run`。檢查後使用 execute，僅寫研究 SQLite，既有 Django 重大訊息表保持唯讀。days 可選 1 至 30，預設七日。研究可用時間從此次觀測起算。原文仍由既有網站來源連結查閱，研究表保存內容雜湊與規則判讀。

可用 `python manage.py archive_fundamental_snapshots --archive <研究檔案> --exchange TWSE --symbols 2330 2882 --dry-run` 檢查已保存快照。改用 execute 後只寫入指定研究 SQLite，Django 資料庫只讀。指標保留為此次取得的觀測，公布時刻未知時列 unknown，缺少來源連結的組別會列 missing。命令目前接入營收及申報損益，估值、股利及公司行動另待研究接線。

財報研究 archive 可由 ResearchFundamentalStore.initialize 建立，append_releases 保存具來源版本與時間證據的財務指標。使用 `python manage.py audit_research_fundamentals --archive <研究檔案>` 檢查各檔財務期與修訂覆蓋。releases_as_of 依訊號時點讀取可見歷史版本。來源匯入與公告時間辨識尚在實作中。

自動分窗回補可執行 `python manage.py backfill_research_data --archive <研究檔案> --exchange TWSE --symbols 2330 --since 2024-01-01 --until 2026-11-19 --max-requests 3 --dry-run`。確認來源權利與控制資料庫寫入核准後，改用 execute 並附 source-authorized、allow-control-writes。預算耗盡後以相同範圍重跑，會先重新核對尚缺日期。refresh-sessions 2 可重抓最新兩個交易日保存修訂。

新的排程設定保存固定 history_start，run 從該日起呼叫回補命令，並加上 refresh-sessions 2。舊設定沿用 lookback-days。長時間停機後已保存日期會略過，剩餘缺口受單次請求預算限制，可能需多次執行補齊。

長停機可使用 `python manage.py audit_research_coverage --archive <研究檔案> --exchange TWSE --symbols 2330 --since 2024-01-01 --until 2026-11-19 --source FugleHistoricalProvider` 檢查官方交易日缺漏。結果提供 missing_sessions 與 backfill_windows，可逐窗交給同步命令。研究檔案唯讀，日曆會經既有官方介面取得。每個來源回補窗少於 365 個日曆日，實際下載仍受請求預算與來源權利限制。

Windows 排程操作入口為 ops/v3-research.ps1。計畫查閱可執行 `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ops/v3-research.ps1 -Action plan -PythonPath <python.exe>`。RemoteSigned 只設定於這個子行程。status、disable、remove 使用同一入口及 Action。register 搭配 SourceAuthorized、AllowControlWrites 需先完成來源與正式控制資料庫寫入核准，可先加 WhatIf 乾跑。

排程預設每日 Windows 本地時間 20:30，使用者需保持登入。回看七個日曆日、單次請求預算三，均可在註冊參數調整。run 由已註冊任務讀取 work/v3-research-task.json，產生唯一執行 log。停用任務可保留所有研究資料。若停機超過回看範圍，應用同步命令指定日期補抓缺口。此版本尚未啟用排程或完成真實定時觸發。

過期工作再次執行時，claim_job 會於取得租約的交易中將遺留 running 紀錄標為 interrupted，原因碼 LEASE_RECLAIMED。先前成功游標保留。此標記表示租約已失效，可配合程序狀態判斷前次工作是否被中斷。每次成功建立的 run plan 保存官方日曆的來源與休市清單雜湊。

使用 `python manage.py research_job_status --archive <研究檔案> --runs` 可查看最近 20 次工作紀錄，包含日期計畫、輸入版本與 SHA-256、請求數及缺漏。committed 紀錄與資料、游標一起提交。被強制終止的行程可能留下 running 紀錄，需確認執行程序與租約後再判斷是否中斷。

可使用 `python manage.py sync_research_incremental --archive work/v3-research.sqlite3 --exchange TWSE --symbols 2330 --since 2026-11-18 --until 2026-11-19 --max-requests 1 --dry-run` 檢查日期與官方日曆。預設模式同樣是乾跑。日期請換成待同步範圍，單批少於 365 個日曆日。執行模式另加 `--execute --source-authorized --allow-control-writes`，需先完成來源使用權確認及 ProviderControl 寫入核准。執行會在研究 SQLite 保存行情版本與游標，並在設定中的 Django 資料庫更新既有配額、活躍股票與冷卻控制。來源失敗後以相同日期窗重跑，內容去重並保留新修訂。請求上限是整個命令跨股票的總額。

研究儲存層的唯讀指令為 `python manage.py audit_research_coverage --archive <SQLite 檔案>` 及 `python manage.py research_job_status --archive <SQLite 檔案>`。前者顯示行情覆蓋，後者顯示已提交批次及游標。缺少檔案會回傳錯誤。使用 `ResearchPriceStore.initialize()` 建立專用檔案，再透過 `append(..., job_key=..., expected_checkpoint=..., checkpoint=...)` 提交批次。外部同步接線仍在實作中。

更新日期：2026-11-19（Asia/Taipei）

## 開發檢查

在專案根目錄使用既有 Python 3.12 環境：

~~~powershell
python -m pytest -q -p no:cacheprovider --basetemp .\work\pytest-v3
python manage.py check --database default
python manage.py makemigrations --check --dry-run
~~~

MySQL 整合測試需隔離測試資料庫及顯式 RUN_MYSQL_INTEGRATION=YES；不得將正式資料庫當測試庫。

## P1 實作原則

1. 每個來源都有授權/頻率設定、timeout、backoff、冪等鍵及同步狀態。
2. 首次回補先輸出 dry-run 範圍、來源筆數與預估請求量；得到批准後才抓取。
3. 每次工作記錄 started_at、finished_at、狀態、來源版本、取得/新增/更新/失敗筆數與錯誤分類。
4. API 與網站報價路徑不得等待新聞、回補或訓練工作。
5. Windows 工作排程只在明確批准後安裝；設定 missed-run catch-up、重試與單一實例鎖。

## 模型研究准入

P2–P5 使用的每個樣本要能重建決策當時可見的資料快照。只有無法證明 PIT 可得時間的歷史資料，可用於描述性分析，不能用來發布勝率或模型信心。

## 回滾

程式採小型可逆提交/快照；schema 採新增版本化表，不刪除既有表或資料。正式 migration 前需資料庫備份、migration reverse plan、隔離測試與明確確認。正式環境發生錯誤時先停止 worker，再按批准流程回退程式/資料庫。
# 2026-11-20 首頁狀態補充

本機 http://127.0.0.1:8125/ 已加入V3研究狀態四區塊。選股後讀取 `/api/v3/overview/{symbol}/?market=TWSE|TPEX`；60秒狀態輪詢不代表重新預測。沒有合格正式模型時保持待驗證，不以舊規則分數當作勝率。完整驗收及隔離範圍見 `V3_STATUS_UI_ACCEPTANCE_REPORT.md`。

既有 `ops/p6-local.ps1` 的 Stop-OwnedService 未歸屬分支會錯停同埠Python程序，已確認待修。修正前不要以該分支執行重啟；必須先核對既有launcher、建立時間、listener父程序、專案CWD及完整參數，且保留原新聞worker。本輪沒有使用該不安全分支。

# 2026-11-20 安全停止補充

舊Stop-OwnedService誤停缺陷已修復，見 V3_PROCESS_OWNERSHIP_REPORT.md。可先執行 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ops\p6-local.ps1 stop-plan` 核對dry_run=true／changed=false及已驗證程序；不明歸屬拒絕停止且保留紀錄，不可按埠號另行強殺。隔離Windows生命周期已驗，正式8125未做實際停止。以下較早「待修」文字為歷史狀態，已由本次增量取代。



## Fugle 唯讀驗收啟動

8125 目前使用 `config.readonly_acceptance_settings`，真實 Fugle、資料庫 session 唯讀，其他同步暫停。先以 `ops/p6-local.ps1 status` 與 `stop-plan` 核對程序歸屬；已運作的唯讀網站由 `ops/p6.ps1 start` 保留，不啟動 news worker。重新啟動需設定 `DJANGO_SETTINGS_MODULE=config.readonly_acceptance_settings`、`DJANGO_DEBUG=1`、`INTRADAY_QUOTE_MODE=fugle`，使用本機受控 Python 執行 `manage.py runserver 127.0.0.1:8125 --noreload --nothreading`，並記錄正確 PID／開始時間。不得對正式網站使用 fixture 或 tests.* settings。正常 MySQL 快取與排程寫入尚待使用者確認；勿擅自退出唯讀模式。詳見 V3_FUGLE_SOURCE_ACCEPTANCE_REPORT.md。
# 前瞻結果結算核心（2026-11-21；尚未接排程）

開發介面為 `ResearchShadowOutcomeStore.settle(shadow_store, prediction_sha256=..., label_options=..., as_of=None, execute=False)`。預設只計劃，不建立 archive；明確 `execute=True` 才寫入專用 SQLite。label_options 須由未來的保留資料 adapter 建立，股票／市場／週期／訊號日期須與原預測相同；不是要求使用者每天手動輸入行情。不要把結果 archive 指向原預測、模型或正式資料庫檔。

`history(as_of=..., limit=...)` 依實際 computed_at 篩選，最多 1000 筆；包含未成熟、缺資料及各修訂，使用者不得直接平均所有修訂形成勝率。當前無自動批次結算命令，不能宣稱 evaluate 排程已啟動。完整限制見 `V3_SHADOW_OUTCOME_REPORT.md`。



## 2026-11-21 前瞻到期結算核心與短標籤 v2

PASSED（隔離工程）：新增獨立、冪等、可追溯的影子到期結算；未成熟／缺資料不列勝負，成本修訂保留舊版，23 項新測試。短標籤 v2 補現金流與假設進出場時間；原長期版本保留。最終 Python 3.12／3.10 各 628 passed、51 skipped、10 warnings。真實七檔 ready_inputs=0、prospective model=0，本輪預測／訓練／真實結算均未執行，來源 archive SHA 未變。目標成本契約尚未對齊，結果 eligible_for_model_calibration=false；自動輸入 adapter／evaluate 批次尚未完成。正式 MySQL 未寫入，8125 唯讀 Fugle 模式不變。詳見 docs/v3/V3_SHADOW_OUTCOME_REPORT.md。整體 V3／P6 仍 IN_PROGRESS。


## 2026-11-21 精確成本模型目標與訓練接線

原 `train_research_shadow` 自動辨識 `observed-shadow-training-cash-v1`：資料列由 `encode_cash_row` 產生，含 feature_evidence、label_inputs、holding_calendar、label_computed_at。預設 dry_run 不 fit／不建立 registry；明確 execute 才 fit 並登記研究模型，不 publish。相同 dataset SHA／版本／有效期重跑不 fit；有更改須新版本。原 observed-shadow-training-v1 不變。新精確模型仍要求完整未來交易日曆／成本效期 preflight；自動 archive→dataset adapter 尚未完成，勿宣稱批次或 Windows 排程已啟用。詳見 V3_CASH_TARGET_TRAINING_REPORT.md。


## 2026-11-21 前瞻結果自動組建重訓資料

使用 `manage.py build_cash_training_dataset --features <feature.sqlite3> --calendars <calendar.sqlite3> --shadows <prediction.sqlite3> --outcomes <outcome.sqlite3> --horizon 3 --dry-run`。可預先加 since／symbols／target-contract 固定研究範圍與成本，不得按結果挑樣本。來源完整且檢查通過後，明確 execute 與 output 才建立不可覆寫 JSON；命令本身不 fit、不 publish、不呼叫行情 API。原 `train_research_shadow` 可接此 JSON，預設仍 dry_run。超筆數或 byte 上限會停止，不截斷。首次初始化不能依賴先有預測結果，該獨立標籤路徑尚待實作。真實預檢見 V3_CASH_DATASET_ASSEMBLY_REPORT.md。


## 2026-11-21 無模型標籤累積與首次資料集

資料工作可呼叫 `ResearchObservedLabelStore.observe(features, calendars, exchange=..., symbol=..., signal_at=..., horizon=3或5, label_options=typed_source_inputs, execute=False)`；預設不建檔，完整來源才明確 execute 累積。這不是要求使用者每日手填行情，自動 source adapter 尚待接線。

首次組建：`manage.py build_initial_cash_dataset --features <feature.sqlite3> --labels <observed-label.sqlite3> --horizon 3 --dry-run`，支援 since／symbols／target-contract。預設不訓練、不產出；完整且足夠時 execute 加 output 才建立不可覆寫 JSON，再由原 train_research_shadow 接收。缺來源不建立空庫。此命令不需要模型、預測或治理 archive。不得在目前唯讀正式 MySQL 範圍啟動會寫共享限流表的 Fugle 回補。


## 2026-11-21 櫃買官方日線接線與格式重試

先用 sync_research_official_feeds --archive <official.sqlite3> --sources tpex_daily_quotes 預檢，明確 --fetch-execute 才透過既有 journal 取一次來源；promote_research_daily_quotes --official-archive <official.sqlite3> --company-archive <companies.sqlite3> --price-archive <prices.sqlite3> 預設不寫入，明確 --execute 才增寫研究價格。正式 MySQL 不參與；格式錯誤遵守 next_attempt_at，不清狀態或繞過預算。尚未註冊正式 Windows 日線工作。


## 2026-11-21 官方日線真實匯入與研究資料排程

現在可用 run_public_daily_data --official-archive work/v3-public-official-feeds.sqlite3 --company-archive work/v3-company-observations.sqlite3 --price-archive work/v3-cached-price-observations.sqlite3 --dry-run 檢查，execute 還需 source-authorized。Windows 任務已存在：powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File ops/v3-research.ps1 -Action status -JobKind official_daily。disable／remove 使用同一 JobKind，只處理所有權相符的該資料任務；remove 保留設定檔供審查，不可未核對就覆寫。需要已登入且主機可執行排程，任務使用 work/v3-qa312-env/Scripts/python.exe；勿刪除此環境或研究 archive。20:30 自然觸發尚待觀察。8125 的唯讀網站目前勿直接用正常 p6-local restart：它尚無保留唯讀啟動流程，需先修復再部署新來源 metadata。


## 2026-11-21 唯讀重啟修復、來源部署與時鐘排程驗收

現在可先執行 `powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File ops/p6-local.ps1 stop-plan -Port 8125` 核對，再用 `restart -Port 8125 -ReadOnlyAcceptance -IntradayMode fugle`。重啟會沿用同專案紀錄的 Python，不需要根目錄 .venv，且在停止網站前驗證執行檔／env。既有唯讀紀錄會保留政策；readonly 下拒絕 fixture／disabled 及新聞 writer。status 應顯示 HEALTH=ok READY=ready READ_ONLY_ACCEPTANCE=1；缺少新聞 writer 是本模式的預期限制。研究 OfficialDaily 排程獨立運作，不修改正式 MySQL。舊的「勿用正常 restart」為修復前紀錄，現已由上述明確政策取代。


## 2026-11-21 上市官方日線與明確市場排程

上市命令需 --source-key twse_daily_quotes；排程需 -JobKind official_daily -OfficialSource twse_daily_quotes。兩者均已實測，上櫃預設不變；上市每日 20:30，下次 11/22。來源為每日最新批次，不能以此補造休眠期間遺失的逐日歷史。全市場主檔仍需定期官方更新。


## 2026-11-21 資料先於訊號與有限重試窗口

`ops/v3-research.ps1 -Action plan -JobKind official_daily -OfficialSource twse_daily_quotes -PythonPath <python.exe>` 顯示窗口與實際 CIM trigger；上櫃用 tpex_daily_quotes。既有任務可用同 source 執行 `-Action reschedule -WhatIf` 審查、去 WhatIf 才改觸發器；status 現列出實際 start／interval／duration。來源與 MySQL 授權維持原狀。新任務預設 18:00–19:45 檢查、19:59 結束；舊 Fugle history 20:30 不改。私有 XML 可能含登入者 SID，不匯出。若回退只還原已驗證歸屬任務的 Triggers，勿用整份舊 XML 覆寫後續 action／settings；保留新舊採集時間，不倒填晚到資料。


## 2026-11-21 每日研究作業與真實排程執行

`powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File ops/v3-daily-prediction.ps1 -Action status -Exchange TWSE` 查看任務；上櫃使用 TPEX。`plan` 不執行資料工作；`disable` 可停用，`remove -WhatIf` 先預覽移除，兩者均核對 Description 所有權，不動研究資料。回復需先核對任務已存在／設定來源，不能覆寫已註冊項目。排程使用 work 的 QA3.12 Python，不可移除該環境後仍宣稱正常。

管理命令 `run_daily_research_prediction --help` 顯示八個獨立 archive 參數，預設乾跑；`--execute` 僅寫專用研究輸出。沒有 backdated signal／clock 旗標，真正執行只處理當日。手動模型身份可由 `--models-json` 傳入受驗證的列表（建議程式化 call_command 以避免 shell quoting），現行 Windows 設定拒絕未審查的非空模型清單。建立合格新模型後仍需完成版本化模型選用／排程串接；不要直接解除此護欄。


## 2026-11-21 真實來源到期結果接合與撤回

使用隔離 Python 執行 `manage.py evaluate_research_results --help`。需指定八個獨立研究 archive（prices／calendars／actions／evidence／features／predictions／labels／outcomes）及 exchange、action-source、constraint-source、benchmark-exchange／symbol／source。預設乾跑；--execute 僅可寫專用 labels／outcomes，不做網路或 MySQL 寫入。模型結果從預測自身讀取精確成本；無模型觀測資料需要 --cost-profile 的版本化 Decimal 文字 JSON，未配置會列缺項，不替你假設費用。--since 限 60 日內、預設近十日；--max-records 上限一萬，超限先縮日期，不能刪舊資料。

正式來源 receipt 接入尚未完成，不要手工把 source 設成已驗證或宣告 action coverage complete。新 evidence 初始化／寫入只對獨立研究檔，在原始文件與使用權可核對時才接入；真實缺項維持 blocked。当前命令實測 no_inputs，不是有模型已到期。回退程式前保留新研究檔，不刪舊 outcome 或績效；PriceStore 可從 work/v3-settlement-before-* 的程式副本還原（先核對其他後續變更）。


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


重現時先確認 33309 無 listener，執行 work/v3_start_private_mysql.ps1，只在全新 ASCII work 子目錄初始化；核對 CIM 程序／埠／datadir 再執行 work/v3_run_disposable_mysql.py --private-instance <私有 instance.json>。命令列不能放密碼，不能印 instance.json 全文；runner 讀私有憑證、驗證 @@datadir、遮蔽輸出並清理其唯一測試庫。可使用 QA312／QA310 Python 各跑一次。測試完用 work/v3_shutdown_private_mysql.py，核對 33309 關閉與 33308 未變。不要重用或手工清空任意舊資料目錄；私有檔含憑證，不能打包。若異常初始化，先觀察原程序終態，不能因輪詢逾時重啟。重新註冊背景 evaluate／retrain 不屬於本次 DB 測試命令。
# 2026-11-22 evaluate／retrain 操作補充

沿用既有初始化／同步與 20:00 任務；新入口沒有註冊 Windows 任務，也不自動發布候選。先用 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ops/v3-maintenance.ps1 -Action plan -JobKind evaluate -Exchange TWSE` 乾跑；retrain 另需 `-JobKind retrain -Symbols 2330` 明確固定股票池。`-Action run` 才寫獨立研究 job／合格產物，`-Action status` 查看紀錄，`-WhatIf` 不執行。腳本強制 readonly acceptance 設定，沒有網路擷取或 ORM 工作。

evaluate 有特徵時須另外配置 CostProfile、價格／行動／限制／基準來源，不使用缺省假費率。retrain 只沿用現有合格精確目標資料，3／5 日各自檢查；candidate fit 不代表獨立 OOS。未通過時仍 research_only、servable=false。相同資料／程式指紋重跑為 unchanged_inputs；程式改版重新檢查但不暗改舊候選。

每日／每月 Windows 觸發、所有權、停用及自然資料寫入仍待設定與驗收，不把手動命令 exit 0 當排程成功。回復時停止呼叫新入口、保留 maintenance jobs archive，既有四個任務與模型不需要刪除。詳見 V3_P6_MAINTENANCE_REPORT.md。



## 2026-11-23 03:11 補充路線圖步驟1～3實跑

步驟1基準收尾DONE_VERIFIED/RESEARCH_ONLY，2366列明細與API一致。步驟2真實資料歷史predict→save→evaluate、重跑0通過，已接既有shadow/absolute結算/查閱；自然推論仍因成本contract只涵蓋至11/20而BLOCKED_DATA、自然預測/成熟PENDING_OBSERVATION。既有20:00任務仍model-free，未暗中啟用raw配置。步驟3已執行預凍結C0/C1共36fit，3/5日三fold皆小幅改善，配對Brier/LogLoss區塊95%上界<0，可保留研究挑戰者；C2無新增合格PIT版本而BLOCKED_DATA。未新評2026、未發布、未覆寫模型。

完整QA兩Python各1004 passed/52 skipped，最後查閱guard改動各33相關passed；正式MySQL唯讀1、29表筆數不變，Fugle/研究API HTTP200。所有研究局限及真實命令在docs/v3/V3_ROADMAP_2330_BATCH_REPORT.md；證據work/v3-2330-minimal-observation與work/v3-2330-bounded-experiment-3ad8687c9bb8。整體Goal仍IN_PROGRESS，不以補充小批次取代原P0～P6。下一步未來成本版本與既有任務選擇接線，不再開新搜尋輪。


## 2026-11-23T04:02:34.825181+08:00 凍結研究前瞻接線

已核對留存TWSE/MOF原件，新增11/23～12/31研究成本/tick版本，原經濟參數與歷史target不變；兩期限preflight已無成本缺項。官方最新日線明確連接既有官方批次暖機，價差衝突拒絕；新取得TWSA事後休市證據只append真實取得時間，未重算舊2026。21日預覽現在只缺尚未發生的11/23日K。

固定C1 5/10在原訓練成員共6fit、0校準器，2025分類損失略改善但Ridge RMSE略變差；未新評2026。C0/C1×3/5共4研究runtime接入既有20:00配置，30天有限shadow、不發布。21:00接入原Composite action/conditional session證據，修正不能只讀coverage漏事件的adapter。任務定義未改、配置有備份；實跑waiting/no_inputs、0自然預測與結果，不能宣稱自然端到端完成。

兩Python完整各1017/1017 passed、52 skipped、10 warnings；正式MySQL唯讀1、29表筆數不變。8125十三項HTTP200，真實Fugle/搜尋/熱門/歷史/新聞/研究API保留，無新視覺驗收。詳見docs/v3/V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md、work/v3-parallel-live-evidence.json及v3-parallel-activation-evidence.json。原Goal IN_PROGRESS；下一步原P6自然資料到站/成熟證據與其他P3～P5獨立缺口，不追加校準或2026調參。

詳細契約、來源、命令與回退：V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md。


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
