# P6 本機啟動、持久化與備份還原

日期：2026-10-14（Asia/Taipei）；持久化實測於 10-13 完成，啟動入口修正與複驗於 10-14 完成。

## 這台電腦的啟動入口

在專案根目錄雙擊「啟動台股網站.cmd」，或於 PowerShell 執行：

~~~powershell
& .\ops\p6.ps1 start -OpenBrowser
~~~

入口先確認固定 MySQL，再啟動 127.0.0.1:8125 的 Fugle 私人網站；網站 ready 後也會啟動隱藏的全球新聞背景 worker。每一步檢查退出碼，失敗即停止。已有 ready 網站時保留原 PID，沒有完整 runtime／Python／.env 時會明確失敗，不建立空資料假裝完成。關閉瀏覽器不會停止網站或新聞排程；`status` 會列出 `GLOBAL_NEWS_WORKER` 狀態。

Python 優先使用本專案 .venv；這台電腦的現有 fallback 為相鄰 p5-venv（Python 3.12.14）。可傳 -PythonPath 指定其他已安裝依賴的 Python。來源 ZIP 不包含 venv、.env 或密鑰；重新配置的副本需依 README 建立環境。Fugle key 僅留在既有工作專案的忽略 .env。

~~~powershell
& .\ops\p6.ps1 status
& .\ops\p6.ps1 restart
& .\ops\p6.ps1 stop
~~~

restart 會重啟 Django 網站與所屬新聞 worker，不重啟資料庫；stop 預設停止網站及該網站所啟動的 worker，資料庫仍運作。完整停止需先確定沒有其他網站使用這個 P6 DB，再執行：

~~~powershell
& .\ops\p6.ps1 stop -WithDatabase
~~~

## 固定 MySQL runtime

本機 MySQL 8.4.11 的 bin、lib、share、設定、管理憑證、data、logs、backups 位於：

    C:\Users\abcd2\Documents\Codex\work\p6-mysql84-runtime

它只監聽 127.0.0.1:33308，schema 為 stock_p6_intraday。原 Temp 資料与帶日期後綴的舊資料均保留，目前 server 的 datadir 已改成固定 runtime\data。含中文的初次 runtime 路徑實測啟動失敗，所以持久 runtime 使用上述英文路徑。

MySQL 可獨立管理；重啟 DB 前先停止使用它的 Django：

~~~powershell
& .\ops\p6-db.ps1 start
& .\ops\p6-db.ps1 status
& .\ops\p6-db.ps1 restart
& .\ops\p6-db.ps1 stop
~~~

資料庫腳本核對實際 VERSION、port 與 datadir，不匹配就拒絕；透過本機管理憑證執行正常 shutdown，不強制殺掉不明程序，也不初始化／覆寫 data。網站腳本以專案、PID、起始時間核對自己啟動的程序。ready 只表示本機 DB 可用，不表示行情上游刷新成功。

## 收盤行情重新確認時點

有效且來源日期／成交日期相符的正式 weekday close，會保留至下一個平日 09:00（Asia/Taipei）再向來源確認。跨午夜及週末時不改寫原日期、價格或擷取時間；期限到達後，前端標示等待更新並停用套用。失敗、延遲、試撮、無成交或日期不明會解除保留，依 TTL／provider 共享退避處理。

09:00 是專案排程檢查點，沒有 TWSE 休市日曆，不表示交易所當天一定開市。即時報價是否更新、最近來源資料日期及錯誤狀態仍以 API 的 provider 欄位為準；不要把保留的昨日價格稱為當日新行情。

## 備份與隔離還原

~~~powershell
& .\ops\p6-db.ps1 backup
~~~

SQL 保存到固定 runtime\backups，檔名含時間且拒絕覆寫；輸出大小与 SHA-256，不輸出密碼。備份應另存其他穩定儲存位置，不要只有同機一份副本。SQL、client.ini、runtime、data 和 .env 都不納入程式交付包。

還原驗證時，先建立名稱唯一的 p6_restore_check 暫存 schema，再以 mysql stdin 匯入備份；不要匯入正式 schema。MySQL 文字輸入重導可於 cmd.exe 使用，或以檔案串流送到 stdin，避免 PowerShell 文字管線改變編碼。建立與清除暫存 schema 需管理帳號權限。

ops/p6-db-snapshot.py 依主鍵排序讀取全部欄位，只輸出 row count、內容與欄位 SHA-256，不輸出 row 內容：

~~~powershell
$runtime = 'C:\Users\abcd2\Documents\Codex\work\p6-mysql84-runtime'
$python = '..\p5-venv\Scripts\python.exe'
& $python .\ops\p6-db-snapshot.py --mysql "$runtime\mysql\bin\mysql.exe" --client-file "$runtime\client.ini" --database stock_p6_intraday --output "$runtime\evidence\snapshot-NEW.json"
~~~

正式與暫存 schema 各建立 snapshot，逐表比較 tables 區塊的 rows、content_sha256、columns_sha256；全部一致後只清除剛建立的還原 schema，保留正式資料與備份。

## 實際結果與限制

275 個官方 runtime 檔案複製 SHA 相同；正常 shutdown 後 182 個資料檔離線複製 SHA 相同。原資料、邏輯備份還原、固定 runtime、DB restart 後的 11 表完整排序內容与欄位 SHA 全同；測試 schema 已清除。獨立檢驗端重新讀取指紋亦完全相同，8129 start／restart／stop 全 ready 且 port 確實釋放。XAMPP PID 34072 保持。

逐表指紋見 [p6_db_persistence_2026-10-13.json](p6_db_persistence_2026-10-13.json)。保留的私人備份與四份原始 snapshot 在固定 runtime；程式包只提供不含 rows／密鑰的核對結果。

history 上游最近一次連線失敗；舊日線保留與錯誤提示已驗，本輪不宣稱上游刷新成功。61.56 秒收盤後觀察證明 cache／控制計數未變，不能宣稱整部 localhost 無 HTTP，也不能當盤中多標的更新節奏實測。作業系統開機自動啟動、跨電腦資料搬移、雲端與整體網站仍須取得各自驗收證據。
