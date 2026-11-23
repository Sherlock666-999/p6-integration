# 前瞻推論時間與停用競態修復（2026-11-23）

## 範圍與基準

基準為`main@e82c40cbe2f51e0a3ba4a625c4249c770c8abbc8`，已包含PR#2。
這一批修復前瞻研究紀錄的時間與治理一致性；研究狀態仍為`research_only`、`servable=false`。
以下驗證屬於此批程式快照，不代表後續整個專案或真實模型績效已驗收。

## 已重現的缺陷

`ResearchShadowStore._context()`原本在讀取模型與特徵之前固定`inferred`，後續驗證、等待SQLite寫鎖、模型推論及保存都沿用該時間。

使用真實store與合成臨時資料重現：

- 開始讀取為台北20:00:10，特徵返回時已20:06；舊程式仍保存新預測，且`prediction_at`宣稱20:00:10。
- 讀取期間於20:00:11完成`disable`事件；舊程式因事件晚於舊`inferred`而將它排除，仍新增預測。

這會讓未及時或停用後的結果，被後續查閱誤認成合格事前研究紀錄。

## 修復後的保存規則

1. 先以唯讀方式檢查既有不可變紀錄。同一證據的重試原樣讀回，不觸發新推論。
2. 新紀錄按固定順序取得治理ledger的`BEGIN IMMEDIATE`，再取得預測archive的`BEGIN EXCLUSIVE`，並再次查重。
3. 等待完成後，以當下時間驗證五分鐘窗口及指定模型最新的已提交控制事件。未來時間的控制事件直接拒絕，不略過。
4. 推論完成後重新檢查，將完成時刻記為`prediction_at`與`created_at`。
5. 序列化完成及INSERT後、提交前再次檢查期限與時間不得倒退。失敗時回滾新增紀錄。
6. 預測先完成提交或回滾，再釋放治理鎖。已完成的停用會阻擋新推論；較晚開始的治理寫入需等待這筆預測結束。

治理鎖只保留writer reservation，不新增事件、不建立缺失ledger。預設`plan()`仍只讀、不推論。
模型有效期仍依原`signal_at`契約核對，沒有更動特徵、費稅、估計器或輸出目標。

SQLite的WAL模式允許reader與writer並行，因此只讀transaction無法提供本修復需要的停用序列保證。
官方依據：[Transaction](https://www.sqlite.org/lang_transaction.html)、[Write-Ahead Logging](https://www.sqlite.org/wal.html)。

## 測試證據

新增`tests/test_research_shadow_timing.py`，共19個案例，涵蓋資料讀取延遲、真實reader／writer鎖等待、推論與INSERT後逾期、停用、未來控制時間、時鐘倒退、真正完成時間、DELETE／WAL下治理提交順序、原紀錄重讀及唯讀plan。

| 驗證 | 實際結果 |
|---|---|
| 未改production的初始17個回歸案例 | 15 failed、2 passed；兩個pass為應保留的既有紀錄重讀 |
| 修補後相關shadow／governance／daily prediction／runtime | 100 passed、3 skipped、10 warnings |
| 最後新增19個案例 | 19 passed、10 warnings；獨立審查重跑亦通過 |
| 完整Python回歸 | 1089 passed、103 skipped、10 warnings，85.04秒，exit0 |
| 完整回歸來源穩定性 | 395個來源／測試／既有文件檔的SHA256前後一致 |
| QA網路防護 | 各輪非loopback網路嘗試0 |

103個skip分為52項MySQL opt-in及51項Windows PowerShell；未執行項目不算通過。
10個warnings為既有Django CheckConstraint棄用警告。
環境為Linux、Python3.12.14、Django5.2.18、pytest9.1.1及專案固定依賴；MySQL指向隔離測試用的未運行連接埠，沒有使用正式資料庫。
原始日誌：`qa-next-shadow-red.log`、`qa-next-shadow-green.log`、`qa-next-shadow-timing-final.log`、`qa-next-shadow-full.log`。

## 套用界線

這項修復防止新增錯誤紀錄，保留既有紀錄與SHA。沒有重寫歷史推論時間、真實模型fit、來源請求、正式MySQL寫入或Windows排程變更。
時間保證是應用程式在推論前、完成後與提交前的檢查；不是對作業系統排程或fsync完成時刻的硬即時保證。
此環境沒有驗收使用者Windows上的部署與自然市場資料。整體資料接線、訓練及驗證工作繼續進行，不因這批測試通過就標示專案完成。
