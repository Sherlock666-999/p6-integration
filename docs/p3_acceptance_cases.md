# P3 歷史介面驗收紀錄（計算器已封存）

> 下列 UI03–UI10 驗收的是舊 P3 計算器介面，僅作歷史紀錄。v1.1 已移除計算頁/API；這些紀錄不表示目前產品能執行試算。現行功能狀態見 [`acceptance_cases.md`](acceptance_cases.md)。

P3 驗證本機 Templates／原生 JavaScript／CSS 對既有 API 的操作。計算核心、P2 API／MariaDB、P3 UI 與整體產品完成度分開記錄；DemoProvider 及手動價格都不代表真行情。2026-10-11 使用 Codex In-app Browser，在 `tests.p3_browser_settings` 隔離 fixture 及實際 XAMPP MariaDB 頁面執行 UI01–UI14。fixture 只攔截瀏覽器驗收 API，不寫入 `stock_site`，不屬於正式 `config.settings`。

## UI01–UI14

| 編號 | 操作／預期 | 驗證方式 | 實際狀態 |
|---|---|---|---|
| UI01 | 首頁與計算說明 200；本機 CSS、JS、Chart.js 成功載入並附 MIT 授權；無 JS 錯誤；首頁不查 DB | pytest 無 DB query 與本機瀏覽器資源／console 檢查 | 通過：兩頁 200；CSS、JS、Chart.js 本機載入；console error 0；page view 無 DB query 測試通過 |
| UI02 | 搜尋 2330／名稱，清楚顯示 DemoProvider／示範資料及 null 日期；未按帶入前不得稱買價引用行情；「帶入試算」只改買價並記錄來源 | 本機 XAMPP 瀏覽器及 2026-10-12 隔離 fixture 瀏覽器 | 初次 XAMPP 驗收：DemoProvider、示範資料、未提供交易日期正確；買價 90 帶入 600.00，股數 2,000 不變。F01 複驗補充見下節：未帶入時仍標手動／範例；帶入、換股、刷新及手動改價來源正確 |
| UI03 | 買 100 × 1,000、賣 110、預設費用：買總額 100143、賣淨入 109513、淨利 9370、報酬 9.3566%、兩平 101 | 瀏覽器實際 POST calculate API | 通過：XAMPP 頁面回買總支出 100,143、賣淨入 109,513、淨利 9,370、報酬 9.3566%、兩平 101 |
| UI04 | 零股 1 股，買 100、最低費 20：買總額 120、兩平 140 | 瀏覽器實際 POST calculate API | 通過：瀏覽器 fixture 回買總額 120.00、兩平 140.00 |
| UI05 | 零股預算 100000、買 100：998 股、支出 99942、餘額 58；999 股上限另有旗標提示 | 瀏覽器實際 POST calculate API | 通過：fixture 回 998 股、99,942.00、餘 58.00；預算 100,300 時回 999 股並顯示零股上限提示 |
| UI06 | 賣價留空時賣出／損益為 null；預算不足時 0 股、費用 0、預算保留、成本／兩平為 null | 瀏覽器表單與 API 回應 | 通過：空賣價的賣出／損益欄顯示 null 狀態；100 元預算回 0 股、買金額／費用／總支出 0、保留預算，成本與兩平為 null |
| UI07 | UI 費率 0.1425% 精確轉成 API `0.001425`；折數 2.8、10、0 正確；零手續費仍計稅 | 檢查 API 回應與明細；無 float 金融轉換 | 通過：預設費率回應 143／157 元費用；折數 2.8、10、0 均驗證；手續費設 0 時仍扣 330 元交易稅 |
| UI08 | 整股 999、零股 1,000、小數股數、非法 tick、科學記號等明確錯誤，不自行更正 | 表單驗證及 400 field_errors | 通過：整股 999、零股 1,000、小數 1.5、買價 100.1、科學記號 1e2 均拒絕；後端 400 買價錯誤標到欄位 |
| UI09 | 搜尋／報價／歷史／試算舊回應不得覆蓋新狀態；輸入變動立即使舊計算失效，含 debounce 等待期間 | 延遲第一請求、第二請求先完成的瀏覽器測試 | 通過：5 秒慢搜尋／報價／歷史及買價 100 試算都未覆蓋後來 FAST／價格 110 結果；等舊回應完成後狀態仍為較新值 |
| UI10 | DB／行情不可用時首頁仍載入；搜尋／報價回失敗狀態；含 CSRF 的手動 calculate 仍成功 | 正常 XAMPP 與 `MYSQL_PORT=1` 本機服務 | 通過：正常 XAMPP 搜尋／報價可用；DB 離線 WSGI 頁面首頁載入、搜尋顯示受控錯誤、帶 CSRF 手動計算 200 |
| UI11 | 無 token 拒絕；失效 token 最多重取／重送一次；429 顯示 Retry-After；非 JSON／網路錯誤有提示、不循環重送 | P2 CSRF 測試及瀏覽器控制回應 | 通過：P2 啟用 CSRF 的 client 驗無 token 拒絕；瀏覽器遇 CSRF_FAILED 後只重取並重送一次；429 顯示 9 秒；HTML 503 與斷線有明確提示、未自動重試 |
| UI12 | 0 筆顯示尚未累積；1 筆不宣稱完整日線；多筆按 API 日期順序；null close 為缺口；換股清除舊圖 | 隔離 fixture／瀏覽器回應 | 通過：0、1、3 筆分支；單筆顯示不足完整日線；多筆依日期排序、null 顯示無收盤資料；換至 2330 後清除舊表格／圖 |
| UI13 | 股票名稱與 API 錯誤中的 HTML 以純文字顯示；搜尋、選項、明細可鍵盤操作 | 本機瀏覽器文字及鍵盤操作 | 通過：惡意名稱與錯誤字串以原文顯示且未建立 img 元素；ArrowDown／Enter 選股、明細 disclosure 可操作 |
| UI14 | 390、768、1440px 無整頁橫向溢位；只有歷史表格可在容器內捲動；label、焦點、狀態與對比可辨識 | 瀏覽器 viewport 與 DOM／CSS 尺寸檢查 | 通過：390／768 單欄、1440 雙欄，scrollWidth=clientWidth；13 個 label、可見鍵盤焦點、12 組檢查色彩對比均至少 4.5:1 |

## P3 複驗修正（2026-10-12）

### F01 價格來源提示

以 tests.p3_browser_settings 隔離 fixture 於 Codex In-app Browser 重測；fixture 將 2330 首次報價設為 600.00、後續刷新設為 605.00，2317 為 125.00，沒有連線或寫入應用資料庫。

| 操作 | 實際結果 |
|---|---|
| 首頁先搜尋並選取 2330，不按「帶入試算」 | 買價維持 100；提示仍標示手動／範例，並明說尚未帶入 2330 報價 600.00 |
| 按「帶入試算」 | 買價由 100 改為 600.00；提示記錄 2330、600.00、BrowserFixture、示範資料、台北時間 2026/10/11 10:30；股數維持 1,000 |
| 改選 2317，不按帶入 | 買價仍是 600.00；提示仍指出價格來自 2330，且 2317 尚未帶入，沒有冒稱來自 2317 的 125.00 |
| 重新選取／刷新 2330，取得 605.00 | 報價面板更新為 605.00；買價仍是 600.00，提示同時保留帶入來源／時間並指出新報價，要求明確重新帶入才更新 |
| 手動將買價改為 590 | 提示改標「手動輸入（590）」，不再引用行情來源 |

### F02 pytest testserver 主機

.env 的一般本機允許主機維持 127.0.0.1,localhost；tests/conftest.py 在 django.setup() 前只為 pytest 行程附加 testserver。一般 config.settings 唯讀檢查仍只得到 127.0.0.1,localhost。

| 實際命令／檢查 | 結果 |
|---|---|
| .\.venv\Scripts\python.exe -m pytest -q | 77 passed, 4 skipped in 1.68s；4 個 skip 是 opt-in MariaDB 整合測試 |
| 設定 RUN_MYSQL_INTEGRATION=YES、MYSQL_TEST_DATABASE=test_stock_site_disposable、MYSQL_TEST_ALLOW_DROP=YES 後執行同一 pytest 命令 | 81 passed in 3.42s；執行前確認測試 schema 不存在；測試後由 runner 移除 |
| .\.venv\Scripts\python.exe -c "from config.settings import ALLOWED_HOSTS; print(','.join(ALLOWED_HOSTS))" | 127.0.0.1,localhost；正式設定未加入 testserver |

此次修正與 F01/F02 複驗均使用 Python 3.10.11、Django 4.2.30、pytest 9.1.1、XAMPP MariaDB 10.4.32。專案 .python-version 指定 3.12.14；3.10 的結果不取代原先 3.12 驗收。當時 P3 修正已交付等待複驗；後續指定驗收 CHAT 已通過 P3 並核准 P4，最新狀態見 TASKS.md 與 REVIEW.md。

## 對應 T01–T15

| 原案例 | P3 UI 對應 | P3 可驗證範圍與邊界 |
|---|---|---|
| T01 | UI03 | 前端 API 送出與結果呈現；核心算法仍以 P1 測試為準 |
| T02 | UI04 | 一股零股最低費與兩平結果的前端呈現 |
| T03 | UI07 | 零費設定下仍呈現賣出交易稅 |
| T04 | UI08 | 表單不靜默更改值；最終驗證仍由後端負責 |
| T05 | UI06 | 0 股與預算剩餘呈現 |
| T06 | UI05 | 預算反推與 999 股零股上限提示 |
| T07 | UI08 | 非合法 tick 的前端錯誤回饋；價格級距算法由 P1 驗證 |
| T08 | UI06 | 賣價空值的 null 欄位呈現 |
| T09 | UI07 | 折數與百分比輸入契約 |
| T10 | — | P3 沒有真行情上游；上游 timeout、授權錯誤及恢復仍未驗證 |
| T11 | UI02、UI12 | 日期／代碼只顯示 API 值；DB 唯一性、日期與冪等沿用 P2 驗證 |
| T12 | UI09 | UI request race 已由瀏覽器驗證；不等同共享上游 lease 壓力測試，後者未驗證 |
| T13 | UI08、UI11、UI13 | API 錯誤、CSRF 與安全文字已由 P2／P3 測試；服務端政策仍沿用 P2 驗收 |
| T14 | UI10 | DB 中斷與手動試算已驗；重啟／重新部署持久性仍未驗證 |
| T15 | UI01–UI14 | 本機 P3 瀏覽器及可用性驗收已通過 |

## 對應 R01–R10

| 需求 | P3 UI 對應 | 完整需求狀態邊界 |
|---|---|---|
| R01 股票搜尋 | UI02、UI09 | 只含本機 DemoProvider 主檔，不代表正式完整市場清單 |
| R02 行情來源／日期 | UI02、UI10 | Demo 標籤及時間呈現；真實行情未接 |
| R03 買進成本 | UI03、UI04 | 前端顯示 API 結果；算法由 P1 驗證 |
| R04 預算反推 | UI05、UI06 | API／前端接線與 0 股狀態 |
| R05 賣出費用／損益 | UI03、UI06、UI07 | API／前端呈現及 null／零費邊界 |
| R06 損益兩平 | UI03、UI04、UI06 | API 結果呈現；實際成交能力不屬 P3 |
| R07 Python API／DB | UI01、UI10 | 本機 API／MariaDB 延用 P2；部署未驗 |
| R08 HTTPS／手機／部署 | UI14 | 只驗響應式尺寸；HTTPS 與部署留待 P5 |
| R09 手動價格／Demo 標示 | UI02、UI06、UI10 | 本機手動試算與示範標籤；不等同真行情產品驗收 |
| R10 安裝／測試／限制 | UI01、UI10 及 README | 本機啟動文件與測試；部署維運仍未驗 |

## 執行與限制

- 快速回歸：在專案根目錄使用已安裝的依賴環境執行 python -m pytest -q；本次實際命令為 .\.venv\Scripts\python.exe -m pytest -q。
- XAMPP 完整回歸使用 `stock_site` 作應用 schema、獨立 `test_stock_site_disposable` 作可丟棄測試 schema；測試結束須確認測試 schema 移除且應用資料未改變。
- UI fixture 不寫入 `stock_site`。圖表 1／多筆及 null 缺口以隔離 API fixture 和瀏覽器操作實測；正常 2330 搜尋、報價帶入及標準交易另以 XAMPP MariaDB 頁面驗證。
- UI01–UI14 均有瀏覽器實測；pytest 與靜態碼檢查只作補充證據，不替代瀏覽器結果。
# P3 歷史介面驗收紀錄（計算器已封存）

> 下列 UI03–UI10 驗收的是舊 P3 計算器介面，僅作歷史紀錄。v1.1 已移除計算頁/API；這些紀錄不表示目前產品能執行試算。現行功能狀態見 [`acceptance_cases.md`](acceptance_cases.md)。

