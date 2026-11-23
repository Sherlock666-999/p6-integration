# P6版本綁定前瞻診斷與到期監控

更新：2026-11-23T04:24:41.695420+08:00；原Goal仍IN_PROGRESS。本輪不修改、重訓或覆寫模型，不重新評分2026。

## 實際缺口與工程變更
既有research_weekly_monitor固定把feature_drift/calibration_drift/paper_performance標為not_evaluated。保留這三個嚴格狀態，不以新增描述統計冒充已完成漂移檢定或投資組合回測；另接入version-matched-prospective-monitor-v1，讓已選凍結研究版本在真實結果成熟後能自動產生可核對的描述統計。

新增market/services/research_prospective_monitor.py，沿用既有registry、prospective shadow與append-only outcome，沒有另一套資料庫或排程。固定讀TWSE2330的C0/C1、3/5日已選模型，最多4版、每版最近100筆。資料量/結構/未知來源超限一律明示unreadable_or_inconsistent_evidence，不能靜默當成零績效。

每筆先檢查prediction SHA、原model artifact/manifest SHA、完整target、runtime有效窗、模型真實註冊及訓練時間不晚於訊號、事前訊號保存時間。再檢查最新outcome版本與模型/股票/期限/訊號身份相符、目標matched_absolute_cash_v1、eligible_for_target_matched_research_evaluation=true、絕對現金標籤版本、成熟時間與available_at均不晚於報告截點。歷史重播、pending、blocked、目標不符不計分；較晚withdrawal覆蓋舊ready的統計資格，舊資料不刪。

描述公式：Brier=mean((p-y)^2)，LogLoss=mean(-y*log(p)-(1-y)*log(1-p))，數值log裁切1e-15只防log(0)，另列mean(raw_probability)、observed_positive_fraction與Decimal mean(net_total_return)。沒有重新fit校準器、設買進閾值、計算勝率信賴區間或自稱獨立樣本。dependency_adjusted_interval=null、calibration_drift_verified=false、trading_advantage_verified=false。條件式現金標籤平均不是可執行投資組合報酬；B/C資格不因此改變。

runtime過期/尚未生效/7日內到期、目標或證據不符、結算blocked產生告警，不自動續期、發布、停用或替換模型。7日是操作提醒窗口，並非統計發布門檻。

## 週報版本與不可覆寫
既有report_research_weekly及Windows WeeklyMonitor任務直接沿用，新報告schema weekly-research-evidence-v2，保留所有v1檔案。輸入fingerprint補入既有owned選股/模型配置與台北observation_day：配置變更或跨日不再誤沿用舊判斷。相同日期相同來源重跑仍沿用原報告，job lock、原子hardlink、來源SHA競爭檢查不變。沒有變更Task Scheduler的定義、帳號、觸發器或系統執行政策。

## 真實執行證據
從既有ops/v3-weekly-monitor.ps1 -Action start經Windows Task Scheduler啟動，實查Running（result267009）後同一last_run轉Ready/result0。執行時間2026-11-23T04:21:01.0000000+08:00，下次原週日排程2026-11-29T04:00:00.0000000+08:00；這是排程器手動啟動，未宣稱已等到下一個週日自然觸發。

實際任務輸出：v3-weekly-task-run-6deea257077f4c8ba1f9f9e82e5499c3.log；封存報告2026-W48-394b8f3ec06e78e18da9a7df90f85fa4b9bd73b60ffc946b1606ccf913dd10a2.json，SHA256=60a376a0171ca9b9db7448121d4b21d7964150bb277ddb6f15150ce57f596a20。讀到4個effective版本，records_read全部0、metrics全部null、pending_mature_evidence，沒有製造任何新聞/預測/標籤。先前owned入口相同輸入重跑existing_report/changed=false。當日真實事前樣本仍須等20:00資料到站，不以本工作exit0當成自然預測或成熟驗收。

## 測試
新/相關16 passed，包含可手算p=.5時Brier=.25、LogLoss=ln2及負平均現金結果、未知/NaN/bool拒絕、撤回/未來結果/PIT截點/未成熟/回播/版本不符排除、runtime到期、時點和配置改變週報輸入。全為臨時SQLite隔離fixture，不是市場績效。初輪fixture漏initialize及註冊時鐘晚於測試as-of，正確被擋；已修正測試clock與初始化，生產規則未放寬，失敗log保留。

完整回歸：Python3.12 1026 passed、52 skipped、10 warnings（222.6秒）；Python3.10 1026 passed、52 skipped、10 warnings（227.93秒）。log為work/v3-monitor-full-312.log及310.log。52項MySQL opt-in本次未跑；10項既有CheckConstraint棄用警告保留。本次完整快照包含上一輪最後的觀測UI修復。

正式MySQL native readonly=1、29表聚合筆數與原基線一致；沒有migration、權限更改、正式寫入或news writer啟用。4個HTTP回歸200，8125既有Fugle服務未重啟/替換，這次沒有重做瀏覽器視覺驗收或額外行情請求。模型/原2026結果未改。

## 操作與回退
沿用ops/v3-weekly-monitor.ps1的plan/status/start/disable，run需owned work/v3-weekly-monitor-task.json；不要新增第二個監控任務。禁用只停止該任務，不刪任何報告。若撤回本增量，在research_weekly_monitor還原SCHEMA v1、INPUTS移除配置、context移除observation_day、_collect移除prospective_diagnostics接線；新純讀取模組可保留不用，不必刪研究資料。v2報告保留作歷史。

## 原Goal未完成部分
前瞻自然資料/成熟標籤仍PENDING_OBSERVATION。資料齊全後本模組可產生描述統計，但真正校準漂移、相依區間、資金/持倉紙上績效、含息超額目標及正式資格仍需各自證據，不在此宣稱完成。P3/P4/P5的資料/工程依賴仍按原報告繼續；尤其長期訓練核心已存在，但從合格歷史features/labels到固定長期研究作業的接線需另行核對，不可用短期成果代替。主目標保持active，正式推薦關閉。
