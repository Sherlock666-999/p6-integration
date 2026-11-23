# V3 本機程序所有權修復與隔離驗收

日期：2026-11-20，Asia/Taipei。屬V3-P1／P6運維安全工程；沒有資料庫或模型更動，沒有將整體V3標為完成。

## 已確認問題與修復

原 `ops/p6-local.ps1::Stop-OwnedService` 在網站PID歸屬檢查失敗時仍先停止新聞worker，並按埠號終止任意Python listener，最後卻輸出「no process was stopped」。正常歸屬分支也沒有證明listener屬於已記錄的網站。修正前副本 `work/v3-ops-before-20261120-155209/p6-local.ps1` 可重現；更新測試mock介面後，對原始副本執行unowned案例明確失敗，理由為Unrelated site or worker was stopped，exit 1，紀錄 `work/v3-ops-original-reproduction.log`。最初整批red run含mock參數錯誤，不把所有10次失敗都當成缺陷重現。

修正內容：

- `Get-OwnedProcess` 同時核對專案、埠、PID、精確建立時間、Python程序名稱、執行檔路徑及非已退出狀態；紀錄明確用UTF8讀取。
- `Get-OwnedProcessTree` 以Windows CIM再查執行檔、建立時間與確切manage.py命令，只接受已驗證launcher及同命令的直接Python子程序。Windows合法console host僅略過，不終止；非預期子程序或孫程序拒絕操作。
- CIM建立時間精度為微秒，與Get-Process的100ns時間最多容許9ticks差異；持久化record對Get-Process仍要求精確ticks，未放寬PID重用判定。
- `Get-ServiceStopPlan` 在任何停止前完整核對網站樹、listener及新聞樹。網站未歸屬時完全不操作worker、listener或紀錄。其他Python占埠、CIM不足、命令／子程序不符時拒絕，不刪掉證據。
- `Stop-VerifiedProcessTree` 先重驗全部快照，再逐個重驗；以已核對Process物件停止，子程序先於launcher，沒有按埠號強殺。程序已退出但.NET Handle仍在時，以HasExited識別終止狀態，避免誤報停止失敗。
- `Start-NewsWorker` 對已運行worker再驗命令樹；未歸屬且仍有活程序的紀錄不得刪除後另開worker，避免重複新聞工作。

新增只讀命令：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ops\p6-local.ps1 stop-plan
```

Bypass僅作用於該次PowerShell程序，沒有改系統執行原則。stop-plan不停止程序、不刪紀錄、不啟動Django或來源同步；若驗證不明則拒絕。

## 實際驗收範圍

### 隔離mock與真實Windows程序

`tests/test_p6_process_ownership.py`／`p6_process_ownership.ps1` 只抽取實際來源的函式AST，替換程序、CIM、停止與刪除介面，絕不執行腳本入口。覆蓋未歸屬、錯路徑、其他listener、錯命令、錯子程序、CIM缺失、worker不符、正常／無listener、停止前PID重用、微秒精度、合法／偽console host、共用既有worker及重用worker PID。另測無紀錄的stop-plan真實CLI無副作用。

`tests/test_p6_process_lifecycle.py`／`p6_process_lifecycle.ps1` 在pytest專用目錄與隨機本機埠建立標記隔離環境，以同一Python venv實際啟動dummy HTTP網站與等待worker。使用真實Get-Process、CIM及Stop-Process核對並停止子程序／launcher，驗證全部退出、listener消失、僅隔離紀錄被移除。dummy不是Django、新聞或模型，不碰正式DB或8125。暫存Python入口保留「# 主程式」。結果JSON保存在各次pytest tmp目錄的 `lifecycle-result.json`。

第一輪真實程序測試發現.NET持有已退出程序Handle時Get-Process仍可回傳物件，導致錯判停止失敗；已修正HasExited處理並重跑。初輪 `work/v3-ops-isolated.log` 為15通過、1失敗；修正後 `work/v3-ops-isolated-final.log` 為16通過。後續新增stop-plan測試後，最終完整回歸結果見 `V3_TEST_EVIDENCE.md`，不使用初輪通過數冒充最終結果。

### 目前8125：只讀核對，未停止

實際 `stop-plan` 證據 `work/v3-ops-live-readonly-plan.json`：status=verified、dry_run=true、changed=false；網站PID28724／28508，新聞PID24232／12128。只讀核對確實識別目前venv launcher／base interpreter，不拿mock通過代替實際程序識別。

`ops/p6.ps1 status` 確認MySQL8.4.11／33308、網站HEALTH=ok／READY=ready、原新聞worker=running。本輪沒有真正停止或重啟8125、沒有重建新聞worker，也未修改.env、正式DB、研究模型或網站功能。沒有新增Windows系統排程、公開Tunnel或外部部署。

## 最終完整回歸

固定最終來源後，以 `DJANGO_DEBUG=1`、`PYTHONUTF8=1`、`RUN_MYSQL_INTEGRATION=NO`，分別執行各venv的 `python -m pytest -q -p no:cacheprovider --basetemp=<唯一work目錄>`，兩者exit 0：

| 環境 | 實際結果 | 日誌 |
|---|---|---|
| Python3.12.14 | 496 passed、51 skipped、10 warnings，80.44秒 | `work/pytest-v3-ops-final-py312-ea2b80f394d24997a56ce4f3d99e0594.log` |
| Python3.10.11 | 496 passed、51 skipped、10 warnings，81.72秒 | `work/pytest-v3-ops-final-py310-af4dd0cbb42340c99135e9fcdd328dd5.log` |

新增17項測試：15種mock情境、1項只讀CLI、1項真實隔離生命周期。51項MySQL opt-in未對正式庫執行；10個為既有棄用警告。3.12實際隔離埠60867、3.10埠50174，各有網站2程序／worker2程序，全部停止；最終結果JSON位於各全套basetemp的 `test_real_isolated_site_and_wo0/lifecycle-result.json`。兩個測試埠均非8125，不將dummy啟停當作真實Django重啟或市場績效。

## 回復與剩餘工作

修正前副本保留，可逐檔比對。若回復舊腳本，原誤停風險也會回來；回復不需要動資料庫。新增測試檔可保留，不使用刪除資料作回退。

本次通過的是程序歸屬與安全停止工程；並不代表全面模型治理／Windows排程已完成。完整candidate→shadow→qualified→serving→retire／rollback、可用的前瞻推論、四類背景工作整合及P4／P5資料缺口仍須繼續。正式模型仍為0，首頁不顯示虛構勝率。
