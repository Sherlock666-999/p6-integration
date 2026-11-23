
原始日期：2026-10-12；TLS 續作：2026-10-14（Asia/Taipei）

## 驗證範圍

- **計算核心已驗證**：P1 Decimal 核心及其測試沿用；本階段沒有改寫金融公式。
- **P5 本機介面已驗證**：以 `tests.p3_browser_settings`、SQLite 記憶體資料庫、P3 browser fixture 與本機瀏覽器檢查 UX01–UX06。行情資料由測試 fixture 產生並標為示範資料。
- **F01/F02 獨立複驗已通過；MySQL 8.4 本機整合後續通過**：另以隔離 MySQL 8.4.11 完成 migration、完整整合測試、OpenDataProvider 同步、備份還原及重啟後 HTTP/API 檢查。
- **本機 P5 驗收通過，整體功能尚未完整驗證**：正常網站套用價格後交易日提示遺失已修正，修正後真實 GUI、HTTP/API 與 JS 語法檢查均獨立複驗通過。Docker、Aiven／Render、TLS、公開 URL、雲端 health check／quota／rollback 未驗。
- **2026-10-14 TLS identity gate 準備完成、執行待驗**：production 設定改為只接受 `VERIFY_IDENTITY`，新增 Linux Compose probe 與四種正／負連線案例；Python 設定測試結果及 Docker／Linux 實測狀態見 `REVIEW.md`。Workflow 尚未推送或執行。

## UX01–UX06 本機瀏覽器結果

| 編號 | 操作與預期 | 實際結果 |
|---|---|---|
| UX01a | 搜尋並選取股票；行情有來源、日期／未提供日期及擷取時間；選股不改買價 | **通過**。選取 2330 後 fixture 顯示 600.00 元、`BrowserFixture`、示範資料、交易日未提供、擷取時間 2026-10-11 10:30。初始買價維持空白。行情卡與買價旁的套用按鈕均啟用。 |
| UX01b | 自訂買賣條件及費用後按買價旁套用；只改買價 | **通過**。套用前買價 590、賣價 610、2 張、買／賣費率 0.12%／0.13%、折數 8.5／9、最低費 30／40 元；按鈕只把買價更新成 fixture 行情 605.00，其他欄位維持原值。 |
| UX01c | 無行情時套用按鈕停用，手動買價仍可試算 | **通過**。新載入、未選股時兩個套用按鈕停用；手動輸入合法 600 元仍可取得完整計算結果。 |
| UX01d | 390、768、1440px 下兩個套用入口可見且不造成水平溢出 | **通過**。三種尺寸的兩按鈕均可見、行情載入後均啟用；`documentElement.scrollWidth` 分別與 `clientWidth` 相同（375、753、1425 CSS px，差異為瀏覽器垂直捲軸），無水平溢出。 |
| UX02a | 整股 1 張及 2 張換算為 1,000／2,000 股 | **通過**。輸入提示顯示 1 張＝1,000 股與 2 張＝2,000 股；API 回傳結果分別顯示 1 張（1,000 股）及 2 張（2,000 股）。前端只在 UI 將張數換成 API 股數。 |
| UX02b | 整股 0、負數、小數、科學記號及超過 10,000 張拒絕且不取整 | **通過**。0、-1、1.5、1e3、10,001 均保留原輸入並顯示對應錯誤；提示不再把無效股數說成「將送出」。按 0 股試算後本機伺服器沒有新增 calculate POST。 |
| UX02c | 預算不足回 0；預算最大數可買且下一單位不可買；超專案上限須明確錯誤 | **通過**。整股預算 100,000 元時顯示 0 張（0 股）、買進金額／費用／總支出 0.00 元、剩餘預算 100,000.00 元；零股預算 100 元時剩餘 100.00 元、買進費用為 0。零股預算 100,000 元買到 166 股，總支出 99,742 元、剩餘 258 元；下一股 167 股成本為 100,200 元、手續費 143 元、總額 100,343 元，超過預算。預算 10,000,000,000 元時顯示「預算可買股數超過本專案上限 10,000,000 股」錯誤，不回報 10,000,000 股為預算最大值。 |
| UX02d | 零股 1、999 接受；0、1,000 拒絕；到 999 顯示上限 | **通過**。1 股回傳 1 股結果；999 股可計算並顯示「已達零股模式 999 股上限」；0 與 1,000 顯示欄位錯誤。 |
| UX03 | 整股 2 張與零股 25 股分開保存 | **通過**。切到零股輸入 25，再回整股仍是 2 張；再切回零股仍是 25 股。 |
| UX04 | 價格級距錯誤清楚；折數 11 的欄位錯誤會展開並聚焦 | **通過**。買價 590.50 元被價格級距驗證拒絕並聚焦買價欄。將進階費率區收合後輸入買進折數 11 並按試算，費率區自動展開、焦點移到折數欄，顯示 0–10 折上限。 |
| UX05a | 嚴格接受 `100,000`，傳入一般十進位字串 | **通過**。`100,000` 可計算；在 590 元價格／零股模式回傳 169 股。程式只移除符合千分位格式的逗號，不經 JavaScript 浮點轉換。 |
| UX05b | 拒絕 `100,00`、`1e5`、`NaN`、`Infinity` 等格式 | **通過**。四種輸入均保留原值並顯示預算格式錯誤；操作時開發伺服器沒有相應 calculate POST。 |
| UX06a | 成功結果在編輯或錯誤後明確標為舊結果 | **通過**。編輯中顯示「上次試算／待更新」；不合法輸入顯示「上次試算／目前輸入有錯誤」或「目前輸入未成功更新」，不把舊數值標成新輸入結果。 |
| UX06b | 費用假設以使用者文字呈現捨入規則 | **通過**。結果顯示「手續費四捨五入至整元，交易稅捨去不足 1 元」，沒有顯示內部 enum。 |
| UX06c | 快速更新時取消舊請求，延遲舊回應不能覆蓋新結果 | **通過**。以 fixture 對 100 元買價延遲回應，再送出 105 元；最後結果維持 105 元買價、125.00 元總支出。伺服器記錄取消請求的 broken pipe；延遲回應完成後再次檢視，畫面仍是新結果。 |

## 部署與資料庫驗收

| 編號 | 檢查 | 實際結果 |
|---|---|---|
| P5-D01 | Python 3.12 與固定依賴版本 | **通過**。Python 3.12.14；Django 5.2.18、Gunicorn 26.2.0、mysqlclient 2.3.0、python-dotenv 1.2.4、WhiteNoise 6.12.0、pytest 9.1.1。完整 `pip freeze` 與 pytest 結果記於 `REVIEW.md`。 |
| P5-D02 | `manage.py check --deploy` | **設定檢查完成，1 項警告**。使用非真實 secret／DB 設定及僅供設定檢查的 dummy CA 檔，沒有連線資料庫或驗證 TLS；Django 回 `security.W021`，因刻意未開啟 HSTS preload。 |
| P5-D03 | pytest 與 Django 5.2 相容性 | **通過**。SQLite／UI 預設執行 105 passed、22 skipped；啟用 MySQL 8.4.11 後完整 suite **127 passed, 0 failed, 6 warnings in 3.91s**。獨立 reviewer 也回報 127 passed、0 failed；測試 DB 測後不存在。 |
| P5-D04 | MySQL 8.4 migration／CRUD／API／TLS CA | **本機 MySQL 整合通過；TLS runtime 待驗**。官方 MySQL 8.4.11、Django 5.2.18 執行 migrations、CRUD／lease／API 整合測試通過；production 設定只接受 `VERIFY_IDENTITY`，其 unit tests 結果見最新 REVIEW 追記。實際 Linux client TLS handshake、hostname 驗證與 Aiven CA 未驗；XAMPP MariaDB 10.4.32 未連線或寫入。 |
| P5-D05 | collectstatic／DEBUG=False manifest／Docker build | **collectstatic 與資產 smoke check 通過；Docker 未驗證**。首頁 200，manifest CSS／app JS／Chart.js 皆 200；未知 Host 400。本機沒有 Docker CLI，沒有 build image 或啟動容器。Dockerfile 靜態檢查無 COPY . .。 |
| P5-D06 | .env／secret scan／Docker build context | **通過靜態檢查**。最終掃描 71 個來源／文件檔、0 項已知密鑰樣式命中；3 個 .env 命名檔只依檔名排除、未讀取內容。.dockerignore 排除 .env、虛擬環境與工作檔，Dockerfile 未複製整個 context。 |
| P5-D07 | `mysqldump`／暫存 DB 還原 | **本機演練通過；Aiven 未執行**。官方 MySQL 8.4.11 備份 `stock_p5_local` 並還原到隔離 `stock_p5_restore_20261012`；四張業務表筆數與逐列 SHA-256、migration、日期範圍及唯讀 API payload 全相同。SQL 備份不隨程式交付。 |
| P5-D08 | Render 冷啟動、Health Check、配額、rollback | **外部唯讀預檢完成；雲端未執行**。Docker／Podman、Aiven／Render CLI 與 endpoint／憑證、Aiven CA 均未配置；沒有遠端資源可查。缺件及最小必要設定見 `docs/p5_external_preflight_2026-10-12.md`。 |
| P5-D09 | 空資料庫首次同步與重試 | **fixture 與真實行情均通過**。SQLite fixture 的空庫／失敗重試案例通過；另以 MySQL 8.4.11 實際執行 `sync_market_data`，同步 2026-10-12 OpenDataProvider 行情與主檔，2330 為 2,540.00 元，資料列數及 API 回傳詳見 `TASKS.md`、`REVIEW.md`。 |
| P5-D10 | Docker Linux MySQL TLS identity | **尚未執行**。已新增 production settings 的 positive/negative runtime probe 及 disposable Compose workflow；正確 CA＋hostname 要成功，錯誤 CA／hostname 預期 MySQL client error 2026、停用 TLS 預期 server error 3159；一般連線／auth／database errors 不計通過。每個 negative 前後重試正確 TLS 連線，並記錄實際 Connector/C 動態連結。沒有 Docker／專案 repository runner，因此不能標為 TLS 通過。 |

## MySQL 8.4 本機整合、備份還原及重啟後檢查

- 官方 MySQL 8.4.11 Windows ZIP SHA-256：`a492371d687d2bab088b0062581144a0044b8964baefdf4faa579292b423d25c`。隔離 server 綁定 `127.0.0.1:33306`；使用者現有 XAMPP MariaDB 10.4.32 的 `3306` 未修改、未連線。
- 依 `RUN_MYSQL_INTEGRATION=YES`、`MYSQL_TEST_DATABASE=test_p5_r07_20261012`、`MYSQL_TEST_ALLOW_DROP=YES` 啟用完整 MySQL 測試；127 passed、0 failed。測試資料庫測後不存在，應用資料在測試前後 hash 相同。兩個使用固定歷史時間的 lease 測試改用 `timezone.now()` 後通過，產品 lease／計算邏輯未改。
- 以 `mysqldump` 備份並還原至 `stock_p5_restore_20261012`。4 張業務表的列數與逐列 SHA-256、4 筆 Django migration、行情日期範圍及 instruments／quote／history API JSON 完全相同；來源與還原的三個 API 均回 HTTP 200。SQL 檔及連線設定留在私人工作目錄，沒有放入 ZIP。
- 安全重啟隔離 MySQL 與本機 Django server 後，首頁與搜尋、quote、history API 仍全回 HTTP 200，2330 仍顯示 OpenDataProvider、2026-10-12、2,540.00 元。此為 HTTP/API 驗收，並非瀏覽器視覺或點擊測試。
- 正常網站修正後由檢驗 chat 使用 IAB 完成搜尋 2330、選股、兩個套用入口、刷新、換股、手動改價與 1／2 張試算。`applyQuotePrice()` 保存 `trade_date` 後，來源提示正確保留交易日 2026-10-12；切換 2317 不改寫 2330 買價，手動改 2500 正確改標手動。1／2 張結果為 1,000／2,000 股、總支出 2,543,620.00／5,087,239.00 元，兩平價均為 2,555.00 元；日收盤圖表、文字表格及只有一筆的提示正常。DOM 紀錄與截圖見 `p5_local_evidence/`。

## 已知限制

- `BrowserFixture` 與測試用 SQLite 的 UX fixture 路徑，及正常網站 OpenDataProvider／MySQL 8.4 的修正後 GUI 均已分別驗證。HTTP/API 與實際點擊／畫面證據分開保存，詳見 `p5_local_independent_review_2026-10-12.txt`。
- `check --deploy` 使用 dummy 設定，只驗證 Django deployment checks；沒有真實憑證、CA handshake、資料庫登入或 TLS 主機身分驗證。
- 2026-10-14 新增的 TLS probe 使用 ephemeral test CA 與 disposable MySQL，只有一次性 Linux workflow 執行後才能證明確切 Docker runtime 的 CA／hostname 行為；本機 Windows settings tests 不替代該結果。即使 CI probe 通過，實際 Aiven endpoint／CA 仍須另驗。
- Aiven／Render TLS、Docker build、公開 URL、雲端冷啟動、health check、quota 與 rollback 尚待外部環境驗證；本機 MySQL 備份還原不代表 Aiven 備份流程已驗。
- **計算核心已驗證**與**整體功能已完整驗證**為不同狀態。整體產品尚未完整驗證；P5 完成後停止，未開始 P6。

首次空資料庫需要由管理者工作站執行 sync_market_data；可執行流程與重試方式見 docs/deployment.md。
