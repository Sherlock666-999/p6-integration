# V3 獨立 MySQL 整合驗收與新聞更正修復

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


## 修改與回退

新增 config/disposable_mysql_scope.py、config/audit_redaction.py、對應兩個 test 模組；修改 stock_evaluations.py、test_stock_evaluations.py、test_mysql_integration.py 及 docs/api_contract.md。運行與鑑識 helper 留 work，所有自有 Python 入口有 # 主程式。未新增依賴。已有程式改動前副本位於 work/v3-mysql-fixes-before-*；回退需先核對後續差異，只還原該次來源，不刪研究 archive／模型或正式資料。全新私有 MySQL 資料目錄已停止但保留，不在交付檔案內。

## 官方依據（2026-11-21 查核）

- [MySQL Windows 多實例](https://dev.mysql.com/doc/refman/8.4/en/multiple-windows-command-line-servers.html)：不同 datadir／port 可分別啟動，未建立 Windows 系統服務。
- [初始化資料目錄](https://dev.mysql.com/doc/refman/8.4/en/data-directory-initialization.html)：僅新目錄初始化，初始化之後另設運行選項。
- [InnoDB 啟動目錄](https://dev.mysql.com/doc/refman/8.4/en/innodb-parameters.html)：資料與 undo 路徑均會加入掃描；本次沒有透過停用 path validation 來繞過失敗。

這是工程／遷移／資料安全驗收，不是策略勝率驗證。所有 provider 測試資料為隔離合成資料；真實 Fugle HTTP 驗收另列，新聞更正亦未混入正式資料。
