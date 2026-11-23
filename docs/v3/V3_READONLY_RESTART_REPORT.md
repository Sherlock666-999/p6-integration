# V3 唯讀重啟與真實來源部署驗收

日期：2026-11-21（Asia/Taipei）



## 2026-11-21 唯讀重啟修復、來源部署與時鐘排程驗收

已修復 p6-local restart 遺失唯讀政策並啟動正常寫入 worker 的缺口；增加明示 ReadOnlyAcceptance、沿用已保存 Python、啟動前驗證 Python／env、拒絕 provider 降級及已存在寫入 worker。正常模式保留原行為。7 項新增測試，相關 56 passed；最後雙 Python 各 718 passed、51 skipped、10 warnings，267 檔來源 SHA 與測試前一致。

實際停啟僅處理已驗證的網站程序，8125 重啟後 readonly=true、Fugle=true、新聞 writer 未啟動，正式 MySQL native readonly=1、29 表聚合筆數與基線一致。來源 metadata 已載入（5 類，新增上櫃日線 1020 列），研究價格 7122、模型產物 15／發布 0。2330 真實 Fugle 2000.00，最後成交 11/20 13:30 台北，11/21 20:28:53 重新取得；休市不是盤中新價。瀏覽器 1440／390／320 無溢出、0 頁面／API 錯誤，歷史 60 與既存新聞可讀但更新仍暫停。

20:30 未再手動啟動，依既定每日觸發、Task LastRunTime、退出碼 0 與對應日誌觀察到排程；下一次 11/22 20:30。Operational Event Log 原為停用，未啟用，非依 event 107 作證。兩次背景作業分為 20:00 服務手動觸發驗證與 20:30 自然時點；20:30 requests=0／inserted=0，不能冒稱第二次上游 HTTP 成功。新解析器下次正常 HTTP 取得仍待冷卻到期，模型及其餘作業／歷史覆蓋／統計門檻尚未完成。整體 V3／P6 IN_PROGRESS。詳見 V3_READONLY_RESTART_REPORT.md。

## 修改與實際檢查

`ops/p6-local.ps1` 的 Resolve-ServiceLaunchPolicy、Get-LocalPython、Start-ConfiguredNewsWorker 與啟動分支均已核對實際存在。tests/p6_readonly_launch.ps1 只載入函式，以隔離替身測試 7 種政策，不操作實際程序；另保留程序歸屬／生命週期測試，相關共 56 passed。初輪 red 4 failed／2 passed，拒絕分支在函式缺席時也捕獲錯誤，後補函式存在檢查避免此假陽性，加入 Python 復用案例。

實際 restart 未指定 PythonPath，仍沿用 work/v3-qa312-env，根目錄 .venv 不存在也能啟動。Stop-plan 僅列舊網站 20108／20520，無新聞程序，真正啟動後主程序 6684。沒有停止 MySQL 或研究排程。實際服務長期運行；驗收以受控 PID／健康 API／原始回應／瀏覽器與唯讀資料庫證據為準。

啟動來源備份：work/v3-readonly-launch-before-20261121-202048/ops 原檔以 p6-local.ps1 留存，桌面當日亦有「唯讀啟動_修改前」。不應把舊 PID JSON 當成仍存活程序還原。還原程式前先 stop-plan／stop 核對歸屬；舊啟動器不具新政策，不能以舊一般 restart 代替明確 readonly 啟動。研究 archive、模型與正式 schema 無需回退。

## 最後版本完整測試

- `work\pytest-v3-readonly-launch-py312-93d74c28afe94ff08fc9b7b64c517524.log`
- `work\pytest-v3-readonly-launch-py310-c559676d25f1426faa06702108954dd1.log`

兩版 Python 為 3.12.14／3.10.11；51 個 MySQL opt-in 刻意不執行，10 個 CheckConstraint.check 棄用警告原已存在。沒有新增依賴。

## 證據與剩餘限制

work/v3-readonly-deployment-verification-20261121.json 匯總已驗證的 API、瀏覽器、資料庫、來源及排程；work/v3-public-clock-events-20261121.json 說明事件歷程停用的限制。實際驗收瀏覽器在 20:31 才啟動，排程工作已於 20:30 執行；不宣稱關閉了使用者所有瀏覽器。

仍是本機 DEBUG／單程序唯讀行情驗收，不是公開展示授權或多程序永久配額方案。網站新聞與歷史快取未啟動寫入／補抓，研究資料排程另行運作。模型持續 research_only；更多資料來源、首次完整標籤／四類作業及足夠樣本外統計仍需後續工作。本階段不是整個 V3 結案。
