# 研究訓練來源的SQLiteWAL修復（2026-11-23）

## 已確認的問題

共用`research_maintenance._fingerprint()`原本只計算SQLite主檔的SHA。
在WAL模式下，另一個連線可以提交已生效的來源修訂，而主檔尚未checkpoint，因此主檔SHA仍相同。
原來的訓練前後比對會漏掉這種變動，讓基於不再相同來源的候選模型通過登錄檢查。
長期訓練及新長標籤producer也使用這個共用函式。

回歸使用真正的暫存SQLiteWAL與開啟中的writer，確認新連線已讀到提交結果、主檔SHA卻未變。
另以原cash訓練fixture實際完成fit後提交來源變動：舊版仍登錄候選，修補版會拒絕登錄。
這些都是隔離合成測試，沒有修改使用者的Windows資料或真實模型。

## 修復

指紋同時涵蓋主檔、非空`-wal`及非空`-journal`。三種檔案共用原有200MB上限，讀取途中增長也重新計入限制。
非一般檔案及sidecar符號連結拒絕讀取；主路徑仍沿用store建構時的canonical resolve。
`-shm`是讀取／鎖定索引狀態，不作為資料版本內容。

唯讀開啟WAL資料庫可能建立0byte的sidecar，所以「不存在」與「空WAL／journal」視為相同；空主檔與不存在主檔仍保持不同。
資料checkpoint或未提交journal使指紋改變時，工作可能保守停止一次，保留既有重試流程；不解除來源一致性檢查。

M1獨立訓練adapter另有包含原始HTTP收據的專用指紋，也採相同的空sidecar規則。
本修復不改模型數學、特徵、標籤或費稅定義。

## 驗證

- 新增6項測試：真正WAL提交、實際fit期間WAL變動、唯讀開啟不誤報、WAL內容變動、rollback journal內容變動、sidecar共用容量上限。
- 原版紅燈：5failed、1passed。最初一次測試fixture少匯入依賴的錯誤另保留；補齊fixture後才採上述紅燈結果。
- 新測試加既有maintenance／long training：21passed、10個既有Django棄用警告，19.21秒，exit0。
- 審查後補上「確實進入並完成fit」的斷言，該案例再次1passed，3.59秒。
- 審查者唯讀覆核無剩餘阻擋；上述隔離QA的非loopback網路嘗試均為0。

日誌：`qa-sqlite-fingerprint-red-final.log`、`qa-sqlite-fingerprint-green.log`、`qa-sqlite-fingerprint-fit-final.log`。
與新M1／長標籤流程整合後的完整回歸，另記錄在本次模型接線總驗收報告。
