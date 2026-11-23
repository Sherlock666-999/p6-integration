# 給 LUNA MAX：P2 執行指令

P1 已完成審查，批准開始 P2。以下指令可直接交給 LUNA MAX。

```text
請先讀 PROJECT_PLAN.md、P1_REVIEW_APPROVAL.md、TASKS.md、REVIEW.md，
以及 docs/ 下的架構、資料模型、API 契約、計算規則與驗收案例。
以審查修正版為基準，只執行 P2：Django、MySQL、JSON API、DemoProvider。
不開始 P3、P4、P5，不開通付費服務或建立雲端資源。

一、接續既有程式
- 保留 Python 3.12、Django 5.2 LTS、MySQL 8.4、Django ORM、mysqlclient。
- 記錄實際安裝版本，依賴要可重現；使用與該版本相符的官方文件。
- market/ 已存在，補入必要 Django app 檔案，不清空或覆蓋 P1 目錄。
- 沿用 calculator.py；財務公式只能存在計算核心，View 不重寫算法。
- 建立 manage.py、config/、market app 與最小必要設定。
- manage.py 及新增的自有獨立 Python 啟動入口加入「# 主程式」。
- 若發現需要更改 P1 算法，先記錄原因與回歸案例，不能為了接 API 偷改規則。

二、先固定 P2 契約
- 買賣折數只使用 buy_discount、sell_discount 十進位字串，
  不恢復舊的 *_discount_tenths，也不在 HTTP 層改成 float。
- 進位與稅率依 P1 固定規則；請求不接受 fee_rounding 或 tax_rate。
- 明訂主檔初始化、搜尋排序、inactive 保留、volume 單位、
  字串長度、NULL、on_delete、QuoteCache status enum 與更新政策。
- 搜尋 q 缺省或空白回空 results；最多50字、最多20筆。
  定義股票代碼精確／前綴及名稱比對的排序，結果須可重現。
- 歷史 limit 預設60，允許1–500，回傳選取的最新N筆並按日期升冪；
  未知代碼404，已知但無歷史回空 results、start_date=null。
- JSON body 上限64 KiB；金額欄位為字串，JSON number 必須拒絕。
- 補齊 400、403（CSRF）、404、405、413、415、429、503 的行為，
  使用一致 JSON error envelope；不要把 traceback 或密鑰回傳。
- 明訂匿名限速的範圍、窗口、client key 與429／Retry-After。
  若使用程序內限速，明確標示不是跨 worker／全站共享，
  不可為了限速讓手動計算依賴 MySQL；共享上游刷新控制留待 P4。
- 將這些設定寫入文件，再按同一規格實作與測試。

三、MySQL 模型與 migration
- 建立 Instrument、DailyPrice、QuoteCache、RefreshState 四個模型。
- 價格用 DecimalField；代碼用字串保留前導0；缺失數值為NULL。
- 交易日期維持 DATE；帶時區時間採 UTC 存取。
- 真正在 DB 建立 exchange+symbol、instrument+trade_date、
  instrument+source+data_mode、provider+scope 的唯一約束及必要索引。
- 明確決定成交量是 shares／lots 或正規化 volume_shares，不能猜單位。
- 產生並檢查 migration，提供實際資料表名稱及本機啟動說明。
- 使用真 MySQL 8.4 的隔離測試庫；SQLite／PostgreSQL 不代替驗收。
- 不清除既有使用者資料；測試資料庫須明確為可丟棄資源。

四、API 與示範資料
- 實作搜尋、報價、歷史、calculate、healthz、readyz 六種端點。
- calculate 直接呼叫 P1 核心，將 CalculationError 映射為契約錯誤。
  不查行情、不查股票主檔、不保存試算，也不依賴登入／Session讀取。
  instrument_symbol 若提供只作受驗證標籤；計算明確限定普通股。
- 使用 DemoProvider 與固定 fixtures，來源與 data_mode=demo 必須明示。
- 提供顯式、可重跑的本機示範載入命令；不在啟動／migration 時自動灌資料，
  不覆蓋非示範行情，不假造真實日期或歷史，不把Demo當上游故障備援。
- 報價與歷史依主檔支援範圍處理；不讓ETF套普通股費率／級距。
- 舊價格與更新失敗狀態須按資料模型原子更新，保留最後成功值；
  舊回應不可覆蓋較新值。P2用固定fixtures驗證政策，真實抓取留待P4。
- healthz 只檢查程序；readyz 在受控timeout內檢查MySQL。
- 保留 CSRF，提供可取得 CSRF token 的最小方式，不能 csrf_exempt。
- 建立 .env.example、環境變數讀取與 .gitignore，不交付真密碼／金鑰。

五、必要驗證
- 先跑審查版原有57項測試，P2結束再跑完整回歸。
- 執行 Django check、migration檢查、真MySQL migrate、ORM／API整合測試。
- 測真DB讀寫、唯一約束、冪等示範載入、NULL、前導0、日期及保留策略。
- 測各端點成功／空結果／錯誤；POST method、Content-Type、非法JSON、
  超大body、非法股數／價格／折數、未知欄位與限速都要有實際驗證。
- CSRF測試必須使用真正啟用檢查的client：
  無token被拒絕，有效token成功；不能只用預設免檢查測試client。
- 驗證MySQL不可用時：healthz仍200、readyz503、DB端點受控503；
  手動calculate帶有效CSRF仍成功。不能僅驗證calculator純函數可呼叫。
- 驗證API文件的請求範例真的可送出，成功回應符合契約。
- T10–T14只標記本階段實際完成的元件驗證；
  真實上游故障、刷新併發、部署持久性等未完成部分繼續列未驗證。
  T15完整介面驗收留待P3。

六、完成交付
- 更新 TASKS.md，區分核心、API／DB與整體產品功能。
- 更新 REVIEW.md，保留P0、P1與本次審查歷史，寫實際命令及結果。
- 提供依賴、.env.example、migration、fixtures、測試與README。
- README須有Windows PowerShell可複製的環境建立、MySQL設定、
  migrate、載入Demo、runserver及測試命令；不得輸出密碼。
- 用繁體中文詳細說明：manage.py如何啟動、請求如何進入View、
  如何呼叫calculator與ORM、如何序列化回應、哪些路徑可不依賴DB。
- 若MySQL或環境確實無法使用，完成不依賴該設定的工作，
  記錄阻礙與未驗證項目，不宣稱P2完成，也不換資料庫冒充通過。
- 交付副本沿用日期資料夾偏好，逐檔比對SHA-256；
  不包含venv、快取、真.env、密碼或正式資料庫內容。
- 完成P2後停止，交付ZIP供審查，不自動開始P3。
```
