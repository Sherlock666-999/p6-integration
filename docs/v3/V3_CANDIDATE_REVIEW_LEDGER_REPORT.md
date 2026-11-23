# V3 候選審查台帳與安全停用增量

日期：2026-11-21（Asia/Taipei）。本輪完成候選審查／拒絕／停用的控制紀錄及唯讀狀態接合；**完整候選→前瞻影子→合格→正式服務→舊版恢復仍未完成**，不把安全拒絕路徑當成完整發布系統。V3-P6維持IN_PROGRESS，正式預測仍關閉。

## 程式與資料契約

- `market/services/research_governance.py::ResearchGovernance`：獨立SQLite控制台帳，不改既有模型登錄schema、模型權重或MySQL。事件包含市場無關的模型識別（model_id、version、horizon）、原產物／manifest SHA、原政策文件及SHA、審查結果、固定原因碼、操作者代稱、UTC紀錄時間、前後控制狀態、修訂號、請求ID與前一事件SHA。
- 每次寫入在BEGIN IMMEDIATE內重驗雜湊鏈與expected_revision，防止並行覆寫。32字元hex請求ID重試沿用同一事件；同ID不同意圖拒絕。即使重試，也先確認模型／manifest仍與原審查綁定。政策原文封存於事件，後續政策改版不抹去歷史。退役是終態，重審須明示重新建立候選或另用新模型版本。
- 支援的有效控制狀態為candidate、rejected、reviewed、disabled、retired。現有格式審查均有未滿足條件，實際沒有reviewed通過項。shadow／publish只提供明確受阻的計畫與拒絕，不以通用布林旗標、CLI參數或fixture解鎖。台帳事件一律servable=false。
- rollback表示**該研究控制紀錄回到disabled／不提供推薦**，不是恢復舊合格模型，也不改HTTP路由或正式模型。正式模型權重切換、前瞻runtime、完整審核包與正式批准均待後續實作。
- 檢查10,000事件／10MB內容上限，超限在寫入前拒絕。拒絕把治理schema加到其他已有資料表的SQLite；ledger與registry不得相同路徑。時間倒退、hash錯誤、缺行或不一致鏈結均拒絕，不刪掉證據。
- SHA鏈是本機一致性檢查，**不是數位簽章或對擁有整個檔案寫入權者的防篡改保證**。完整尾部截斷仍需比對已交付的外部chain head／SHA清單，不宣稱只靠鏈就能識別所有惡意重寫。

## 命令與API

`research_model_lifecycle`預設唯讀，接受`--registry`、`--ledger`、`--action`、模型識別及expected_revision。實際新增控制事件需`--execute --request-id <32hex>`；不等於批准發布。status只讀，回事件數／最新狀態／chain head。錯誤不回原始JSON、機密或內部trace。

```powershell
.\work\v3-qa312-env\Scripts\python.exe manage.py research_model_lifecycle `
  --registry work/v3-model-registry.sqlite3 `
  --ledger work/v3-model-governance.sqlite3 --action status
```

`ops/v3-rollback.ps1`預設計畫模式，支援-DryRun、-Execute及-WhatIf；使用既有manage.py命令，需明確模型、期別及修訂。-Execute不帶合法RequestId會拒絕。沒有停止網站、重啟DB、註冊排程、載入pickle或呼叫外網。

`market/services/v3_status.py::registry_status`接入唯讀`control_review`，只顯示截至as_of已存在且與模型hash相符的控制狀態、修訂、時間、原因碼及事件SHA。不公開操作者或檔案路徑。metadata審查不產生預測；原published_models=0、servable=false及null預測契約維持。台帳損壞或綁定不符時安全回503，不借用其他模型結果。

## 真實登錄產物審查

以 `work/v3_review_registered_candidates.py`（入口含「# 主程式」）實際讀取既有 `work/v3-model-registry.sqlite3`，只寫獨立 `work/v3-model-governance.sqlite3`：

| 項目 | 實際結果 |
|---|---:|
| 登錄研究產物 | 15 |
| evaluation_report | 2 |
| fold_model_json | 12 |
| limit_selector_json | 1 |
| 首次新增治理事件 | 30（每產物候選＋審查） |
| 重跑新增事件 | 0 |
| 最新rejected控制紀錄 | 15 |
| 允許前瞻影子／正式發布 | 0 |
| 新推論紀錄／新模型訓練 | 0／0 |

兩份P2評估報表沿用原樣本外結果，未重調參或重跑封存測試；十二份fold限定歷史測試區間，不能直接用於今日；限價selector仍缺完整發布與執行證據。15是**研究產物數，不是股票數**；rejected是模型發布資格不足，不是對15檔股票的偏空評價。

首次與重跑均驗證模型registry檔案SHA前後完全相同。證據：`work/v3-governance-real-first-20261121.json`、`v3-governance-real-repeat-20261121.json`。實際唯讀status服務讀出15筆產物、30事件、15rejected、發布0，保存 `v3-governance-real-status-20261121.json`。真實Windows rollback乾跑允許回到disabled，但changed=false、台帳SHA不變，證據 `v3-governance-real-rollback-plan-20261121.json`。未對這些真實紀錄執行rollback。

## 測試與環境區分

治理專項及API整合先跑52 passed、10個既有警告；涵蓋並行CAS、冪等、hash／缺行、政策保留、超限、其他archive保護、重試模型綁定、退役、發布拒絕、as_of及錯誤不洩露。Windows wrapper的DryRun／WhatIf與實際控制事件寫入在隔離fixture驗證，與真實產物乾跑分開。

完整雙Python回歸各 **524 passed、51 skipped、10 warnings，exit0**：3.12.14耗時75.07秒，日誌 `work/pytest-v3-governance-final-py312-d61e8fc10eb04c2f9263d2946e160bde.log`；3.10.11耗時74.36秒，日誌 `work/pytest-v3-governance-final-py310-23c7ffa37f114a16a8ec85a99c59d2e2.log`。兩者採獨立basetemp，環境DJANGO_DEBUG=1、PYTHONUTF8=1、RUN_MYSQL_INTEGRATION=NO，以`python -m pytest -q -p no:cacheprovider --basetemp=<唯一work目錄>`執行。51項需獨立MySQL的opt-in未執行；10個既有棄用警告。隔離設定Django check無問題、makemigrations --check --dry-run無變更；沒有Django migration或新依賴。

**今日未完成8125實站驗收。** 2026-11-21 12:57台北，p6.ps1 status exit1，MySQL既有named pipe不存在；8125 healthz／readyz均不可連線，p6-local狀態為not_running_or_not_owned。本輪未自動啟動、重啟或變更資料庫。原始證據 `work/v3-governance-runtime-status-20261121.log`、`v3-governance-runtime-check-20261121.json`。昨天UI驗收保留為2026-11-20歷史證據，不冒充今天網站通過。

本輪API測試是隔離Django test client；真實資料status是直接唯讀服務呼叫，不是8125 HTTP或瀏覽器測試。除上述既有controller連線探測失敗外，沒有正式DB資料查詢或寫入，沒有抓新聞、行情或製造模型預測。

## 回復與下一步

原API／測試副本：`work/v3-governance-api-before-20261121-125506/`。新增台帳不覆寫registry；回復來源時保留既有台帳及審查證據，不需刪除資料。新API只加metadata，原JS／CSS與行情／新聞服務沒有修改。

下一個安全工程：先實作可用於前瞻的獨立模型／輸入合約及不可覆寫預測紀錄，再完成隔離shadow、完整審核包與核准／舊版回退；不能解除凍結fold的日期限制來假裝已支援前瞻。四類作業、初始化與排程整合仍待實作。真實PIT、長期公司行為／TR／財務、新聞公平消融資料缺口與正式發布批准仍保留。不得因此將整體Goal標完成。
