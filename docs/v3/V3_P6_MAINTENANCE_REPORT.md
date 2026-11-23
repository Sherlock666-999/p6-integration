# P6 evaluate／retrain 獨立作業入口

## 2026-11-22 03:42 更新：Windows 工作已註冊及實跑

本節更新早先「尚未註冊」的階段狀態。新增 `ops/v3-maintenance-scheduler.ps1`，預設 plan，支援 register／run／status／start／disable／remove；限定既有專案、QA312 解譯器 SHA、股票 TWSE 2330／TPEX 6488、既有 exact target、來源 not_configured、成本 null。配置被改動時拒絕執行，不會暗自選擇費率或新來源；不新增發布權限。

新四工作已由 Windows Task Scheduler 手動 Start 執行，而非只呼叫 Python：

| 工作 | worker 真實開始時間（台北） | journal 結果 | 下次排程 |
|---|---|---|---|
| evaluate TWSE | 2026-11-22 03:34:26 | no_inputs | 11/22 21:00 |
| evaluate TPEX | 03:36:00 | no_inputs | 11/22 21:00 |
| retrain TWSE | 03:36:10 | blocked_data，fit 0 | 12/01 22:00 |
| retrain TPEX | 03:36:28 | blocked_data，fit 0 | 12/01 22:00 |

對應四份 `work/v3-maintenance-task-run-*.log` 與四筆新增 journal；連同原四筆共八筆，皆非正式 MySQL。四個新工作 state Ready／last result 0，已另核對 XML：evaluate 每日、retrain 每月 Day=1 且 12 個月份、StartWhenAvailable=true、IgnoreNew、15 分鐘時限、隱藏視窗、最小權限 InteractiveToken。原四個 official_daily／prediction 工作保留。

限制：這是排程器手動啟動與持久 journal 實證，**不是自然到點、休眠恢復、真實成熟結算或首次訓練通過**。需要使用者已登入 Windows；關閉瀏覽器不影響，登出／關機不能保證執行。當前來源及成本先決條件未通，不會因工作註冊而產生合格資料。新 absolute 核心亦未混入既有目標的排程。

操作（於專案根目錄，採現有 PowerShell 執行政策，不更改全機政策）：

```powershell
.\ops\v3-maintenance-scheduler.ps1 -Action status -JobKind evaluate -Exchange TWSE
.\ops\v3-maintenance-scheduler.ps1 -Action status -JobKind retrain -Exchange TPEX
# 回退先停用指定工作；remove 保留 config、journal 與研究結果。
.\ops\v3-maintenance-scheduler.ps1 -Action disable -JobKind evaluate -Exchange TWSE
.\ops\v3-maintenance-scheduler.ps1 -Action remove -JobKind retrain -Exchange TPEX -WhatIf
```

同一 schema／路徑的既有 config 可供核對後重新註冊，但不同來源／成本需另行版本化審查；不能修改本機 JSON 來繞過護欄。資料條件未滿時不宣稱 P6 整體 PASSED。

最終測試：QA312／QA310 各 **842 passed、52 skipped、10 warnings**，597.34／618.30s，見 `work/v3-absolute-full-py312-20261122.log`／py310。正式 MySQL readonly=1、29 表 count 未變；8125 Fugle 真實行情回歸通過。最新聚合證據：`work/v3-unlock-final-evidence-20261122.json`、`v3-unlock-maintenance-trigger-check-20261122.json`。

日期：2026-11-22，Asia/Taipei。承接既有資料同步與 20:00 研究訊號，不替換原專案或既有計算核心。

## 已實作

新增 research_maintenance.py、管理命令 run_research_maintenance、Windows ops/v3-maintenance.ps1，沿用：

- evaluate_results → build_realized_inputs → 原 observed labels／outcomes，未修改標籤、公司行動、成交或費稅規則。
- build_initial_cash_dataset → 原時間切分／purging／現金目標檢查 → 原 Logistic／Ridge 訓練器及 ResearchRegistry。
- ResearchPriceStore 的既有 lease、job run、checkpoint。evaluate／retrain／市場各有獨立 job key，共用新的研究作業 archive，不碰正式 MySQL。

預設乾跑不建立 archive。execute 只在獨立研究庫記錄作業；輸入及當日／當月作用範圍相同就回 unchanged_inputs。指紋包括來源檔案與 services／providers 程式 SHA，程式或資料改版才重新檢查。候選版本綁定資料集 SHA 與程式 SHA，不能同版本暗改權重。

retrain 明確指定固定股票池與市場，3／5 日分開建資料集，不降低原 100 筆訓練／20 個訓練日、30 筆校準／10 日與 purging 門檻。合格時才能 fit；不合格分別保留 missing。來源在建資料集或訓練過程變動則丟棄候選。已有相同輸入的不可變候選可直接重用，即使 job checkpoint 遺失也不重新 fit。

**候選 fit 不是獨立 OOS 或發布。** 所有產物仍 research_only／servable=false，標示 independent_oos_performed=false；不能因此替換正式模型。沒有自動選出 holdout 最佳模型、改最終測試期或發布動作。

## 當前真實輸入實跑

用 Windows PowerShell 實際呼叫七個命令：evaluate／retrain 乾跑、兩類 run、兩次相同輸入重跑與 status。原版與加入程式指紋後各驗一次；原紀錄保留，不清理游標來製造通過。

| 真實作業 | 第一次 execute | 同輸入重跑 | 真實 label／fit |
|---|---|---|---|
| evaluate，TWSE | no_inputs | unchanged_inputs | 0／0 |
| retrain，固定 2330 | blocked_data，3／5 日皆缺合格 features／labels archive | unchanged_inputs | 0／0 |

目前研究作業庫留有 **4 次真實嘗試**（兩個實作檢查點各 2 次），不是 4 次模型訓練；checkpoint、run 結束狀態與作用範圍可查。來源價格、公司行動、標籤、模型登記器等既存 archive SHA 與執行前相同，未建立空 features／labels 來消除 no_inputs。無 HTTP、正式 MySQL 寫入、真實 fit、獨立驗證或推薦。

這證明實際 Windows **命令入口與研究作業狀態寫入**，不是以 exit 0 證明有市場新資料或模型績效。

## Windows 自動化狀態

| 類別 | 當前狀態 | 未完成驗收 |
|---|---|---|
| data_sync | 既有 TWSE／TPEx 兩任務保留 | 本輪沒有自然時鐘的新交易日來源驗收 |
| predict | 既有兩個 20:00 任務保留，無合格模型仍可保存合格輸入 | 本輪未到晚間，不冒稱新增合格訊號 |
| evaluate | 獨立命令已實跑並寫研究 job run | **新 Windows 任務尚未註冊／啟用**；仍待來源／成本設定及自然排程驗收 |
| retrain | 獨立命令已實跑並安全跳過 | **新 Windows 任務尚未註冊／啟用**；未有真實合格樣本或候選 OOS |

不能宣稱 P6 四類排程全部完成；目前腳本只提供 plan／run／status／WhatIf，不負責悄悄註冊。後續須建立明確來源設定、每日結算／每月候選觸發、所有權與停用／回退，再驗自然觸發及真正的資料／候選寫入。既有正式保護與四個 Windows 任務未改。

## 測試與安全

新增 8 個隔離案例：乾跑／CLI 不寫檔、空輸入實跑、重跑不重算、競爭 lease、失敗通用錯誤與恢復、具資格 fixture 可真的 fit 一個研究候選、checkpoint 遺失重用、訓練中來源改變丟棄。**fixture fit 只在測試暫存庫，未寫真實模型庫，不列績效。**

相關 15 passed／10 warnings；最終雙 QA Python 3.12.14／3.10.11、Django 5.2.18 全量各 **824 passed、52 skipped、10 warnings**，127.62／131.71 秒。MySQL opt-in 52 案本輪未重跑；最初模組尚未建立的 collection error 保留。

pytest 子程序使用未連線測試 DB 127.0.0.1:65534、清空 key、disabled provider、獨立 basetemp；真實命令入口則強制 config.readonly_acceptance_settings，不依環境默默改用 fixture。沒有新 migration 或依賴。正式資料庫／8125 最終安全檢查另見本輪進度與證據。

## 操作與回復

```powershell
# 預設只檢查，不註冊排程。
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ops/v3-maintenance.ps1 -Action plan -JobKind evaluate -Exchange TWSE
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ops/v3-maintenance.ps1 -Action plan -JobKind retrain -Exchange TWSE -Symbols 2330
# 明確執行僅寫研究 job 狀態／合格研究產物；沒有 publish。
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ops/v3-maintenance.ps1 -Action run -JobKind evaluate -Exchange TWSE
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ops/v3-maintenance.ps1 -Action status
```

evaluate 若要結算已有特徵，需明確指定 CostProfile、公司行動、交易限制、價格與含息基準來源；未配置不使用默認假數值。正式 Windows 啟用前需先完成這些設定。回復時停止呼叫新入口，保留 v3-maintenance-jobs.sqlite3 作審計；既有四個任務與模型不受影響，不需刪資料庫。

證據：work/v3-maintenance-sourcebound-execution-20261122.json、v3-maintenance-sourcebound-command-1～7-20261122.log、v3-maintenance-full-py312-20261122.log／py310 日誌。原 v3-maintenance-actual-execution-20261122.json 為加入程式指紋前的獨立歷史檢查點，沒有覆寫。
