# M2：固定審閱計畫的無人值守M1研究訓練（第一階段）

新增獨立入口 `run_m2_intraday_training_cycle`，只處理TWSE 2330、3日或5日的獨立M1研究模型。既有M1來源、PIT、成熟現金標籤、樣本門檻、5個官方交易日隔離、凍結切分、資料指紋、工作租約與不可變登錄全部沿用，未改動。無網路請求、正式MySQL寫入、正式發布或自動挑選贏家。

## 使用方式

在本機選定既有的隔離研究root及專案Python。先完成有真實成本契約的**人工審閱、日期凍結**之3日／5日計畫。不可直接使用日期佔位、成本null的模板，不可從已看到的測試表現回頭選計畫。M1輸入與成熟結算仍需各自完成；本入口不抓資料、不補造標籤、不修改既有9個Windows任務。

例如，已審閱的3日計畫儲存為 `work/m1-split-plan-3.json`：

```powershell
$python = (Resolve-Path '.\work\v3-qa312-env\Scripts\python.exe').Path
$plan = (Resolve-Path '.\work\m1-split-plan-3.json').Path
$root = (Resolve-Path '.\work').Path
& $python manage.py run_m2_intraday_training_cycle --root $root --horizon 3 --split-plan $plan
```

預設僅解析計畫、顯示截止日期是否已過、計畫與執行環境指紋；**不讀訓練或測試資料**，不宣告資料ready，不建立模型。確認計畫、程式版本及Python環境後，保存輸出中的 `plan_sha256`、`runtime_sha256`，才可在命令增加 `--execute --expected-plan-sha256 <核准SHA> --expected-runtime-sha256 <核准SHA>`。任一指紋不一致即停止；程式或環境更新須再次審閱，不能把每次取得的新指紋直接當核准。

執行狀態：

- `waiting_training_calibration_cutoff`：訓練及校準窗口未關閉；沒有fit。
- `blocked_training`：M1資料、成本、官方日曆或最低門檻不齊；查看training.missing及roles。
- `busy`：既有M1租約未釋放，這次不重複啟動。
- `waiting_evaluation_cutoff`：研究模型已登錄或重用；等待後段窗口關閉。
- `blocked_evaluation`：模型存在，但獨立驗證或測試證據不足。
- `research_cycle_complete`：固定研究計畫的評估登錄／重用完成，**不是正式模型驗收、真實勝率或上線批准**。

訓練階段只讀training/calibration。到期後才另外交給既有evaluate模式；不以test調參。相同訓練意圖由原M1 adapter防止重複fit。截止之後發現原計畫資料不足，須人工審閱新的未曝光計畫；不自動移動日期或偷看未來資料。既有資料上限與收據指紋預算仍適用。

## Windows獨立排程（尚未在使用者電腦註冊）

驗收後可使用新增 `ops/v3-m2-training.ps1` 的 `plan`、`run`、`register -WhatIf`，確認前次核准的兩個指紋。最後明確執行register才建立專屬3日／5日任務，不覆蓋既有任務。排程在每週六晚間進行檢查（3日22:30、5日23:00），使用指定的Python而非Codex；電腦需開機及使用者登入。相同固定計畫不等於持續生成新模型。

```powershell
# 確認實際路徑與兩個已審閱SHA後使用；以下變數由操作者提供。
.\ops\v3-m2-training.ps1 plan -Horizon 3 -PythonPath $python -PlanPath $plan
.\ops\v3-m2-training.ps1 register -Horizon 3 -PythonPath $python -PlanPath $plan -ExpectedPlanSha256 $approvedPlan -ExpectedRuntimeSha256 $approvedRuntime -WhatIf
```

移除WhatIf前必須確認本機真實資料、來源留存許可、成本及既有排程不受影響。任務使用有限權限與IgnoreNew；底層M1 jobs資料庫記錄執行階段，Windows Task Scheduler記錄程序退出碼。退出0不代表訓練完成或資料合格。

## 尚未完成

本PR僅提供固定計畫執行接線、獨立排程入口和隔離測試。自動生成滾動新計畫、M1自然訊號採集及結算排程的本機端整合、跨模型比較、前端儀表板及發布治理尚未驗收。不得宣稱可以自動發布正式模型或已達50%勝率。新增測試使用mock驗證控制流程；真實M1完整fit、Windows任務註冊及11:30事前快照均不在本PR驗收範圍。
