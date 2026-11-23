# V3 官方交易日曆修正與實站回歸報告

更新日期：2026-11-22（Asia/Taipei）。整體狀態：**IN_PROGRESS／RESEARCH_ONLY**。本報告為既有 P0、P1、P6 的增量證據，不代表首次精確現金模型訓練完成。

## 10:14 最新補查：2025 原始日曆也已核對

初輪只讀比對留下的 2025 差異，後續透過 [TPEx 民國 114 年市場開休市日期表](https://www.tpex.org.tw/storage/zh-tw/web/bulletin/trading_date/trading_date_114.htm) 再作 **1 次有限匿名 GET、HTTP 200**，確認股票最後交易日 01-22 後，01-23、01-24 僅辦理結算、沒有交易。沒有照抄 TWSE，沒有擴大其他網站搜尋。

實收／first_seen：**2026-11-22 10:13:28.174170 台北時間**；SHA256 `549196c37f5545a9aac80c51e9993a4932981a92c82d0f157c0f0d9abf6acc6f`，原發布時間仍未知。離線重解析增辨識這兩日，研究庫 **10:14:14.351061** 再 append **1 個 2025 revision**，舊 as-of 查詢及所有其他 archive 保留。2025 TPEx 年度預定交易日 **245→243**，與 TWSE 年度日程一致；不等於臨時休市或個股交易限制完整認證。

本輪兩年度合計 **2 次公開來源請求、2 個研究日曆新版本**；沒有新增行情、特徵、標籤或模型訓練。生產碼自雙環境 855 passed 後未再修改，因此未重跑全套。補查後再次讀取正式 MySQL，原生唯讀 1、29 表筆數不變。2026 年實站及測試證據如下；下文「2025 待核對」是較早檢查點紀錄，已由本節的原始來源查核解除該項日曆差異，其他資料阻礙不變。

## 已確認的錯誤與最小修正

暖機缺口盤點發現，既存 2026 年 TPEx 日曆比 TWSE 多列四個平日交易日。逐一核對櫃買原始表格後確認：舊 `_TableParser` 未處理 HTML rowspan／colspan，且 `_tpex_schedule` 未讀取股票最後交易日後「市場無交易、僅辦理給付結算」的附註。這會錯算交易日、21 日暖機與 3／5 日持有窗口，屬已確認錯誤。

修改 `market/providers/trading_calendar.py`：

- `_TableParser` 有上限地展開跨列／跨欄，處理換行、重疊及格式錯誤。
- `_tpex_schedule` 區分股票與國際債券日程；債券附註不能停掉現股交易。2026-02-11 仍為股票交易日。
- 股票結算附註只接受可明確識別的完整日期；模糊縮寫、日期範圍、混合交易敘述回傳可辨識錯誤，不猜日期。
- `_tpex_date` 將無效日期轉為結構化錯誤。
- 新增 `PARSER_VERSION=official-calendar-v2-rowspan-stock-settlement`，寫入輸出及快取鍵，避免沿用舊解析快取。TWSE 解析規則不變。

2026 TPEx 新辨識休市日期共 **8 日**，其中新增平日休市 **4 日**：02-12、02-13、04-06、10-26；另 02-28、04-04、04-05、10-10 原已是週末。年度日程推算交易日由 **247 改為 243**，與目前 TWSE 年度日程一致。這是年度預定日程，不是已證明無颱風、臨時休市、個股停牌的完整實際可交易性資料。

## 實際來源與可得時間

2026 年核對的新增公開請求為 [TPEx 民國 115 年市場開休市日期表](https://www.tpex.org.tw/storage/zh-tw/web/bulletin/trading_date/trading_date_115.htm)。既有公開來源 lease、reserve、journal 下匿名 GET **1 次、HTTP 200**；沒有新增會員、金鑰、付費來源或批次抓取。網頁工具曾回內部無法存取，並非此資源 HTTP 403；其後使用既有原生 Provider 的有限請求，沒有繞過其他已受限的歷史停牌／除息頁。

- 原始回應實收時間：2026-11-22 **09:17:46.397123** 台北時間。
- SHA256：`b7c0ae6990f4e14aff19decf1932243a0d867f1abbad51d5ebc28eb7c05d7432`。
- 未取得可獨立證明的原發布時間，`source_published_at` 不倒填。
- 原始 HTML 收據僅留本機私有工作目錄，不在審查匯出包散布；本輪不擴張新聞或資料服務的對外授權主張。
- 以該收據離線重解析 **0 次 HTTP**；新增研究日曆 revision **1 筆**，實際 `available_at`／first_seen 為 **09:34:41.453073**，不是年度表所屬日期。
- 先前版本及原有資料列完整保留，修正前 as-of 查詢仍返回舊版本；不改寫過去預測輸入。

相對前輪週報基線，只有 `v3-calendar-observations.sqlite3` 與 `v3-public-official-feeds.sqlite3` 改變；其餘來源、日 K、模型及結果 archive 不變。當前修正不產生新的股價、特徵或標籤。

## 暖機與 2025 年仍待核對之處

對 2330（TWSE）、6488（TPEx）以 **11/23 20:00 作未來規劃**、以本輪實際時間查已取得資料；不建立未來特徵或預測。修正後兩股 21 日窗口一致，Fugle 快取來源各有 18 個已取得日期，過去缺 **10/23、11/20**，未來 **11/23** 尚未發生。官方日資料來源各只有 1 日，直接 Fugle 回補來源在此窗口為 0 日；來源分開檢查，沒有拼接或重新命名來冒充完整來源。10/23 為資料缺口或臨時休市仍待驗證，不能補價或自行認定是假日。

只讀跨市場比對另發現 **2025 TPEx 245 日、TWSE 243 日**，差在 01-23、01-24。本輪 **未重新驗證 2025 原始來源、未修改 2025 研究日曆**；標記 `requires_source_verification`。不能用 2026 的成功解析或另一市場日曆代替該年的原始證據。兩年度的臨時休市完整性均未認證。

研究日 K 維持 **8,250 筆、1,969 檔、2025-03-03～2026-11-20**（全庫範圍，不是每檔連續覆蓋）。本輪新增日 K **0**、合格首次訓練 PIT 特徵 **0**、精確現金訓練樣本 **0**。3／5 日已保存 ready／pending／blocked 標籤各 **0／0／0**，原因是相應 archive 仍未建立，不能解讀成全部合格。首次新目標真實訓練及獨立 OOS **未執行**；舊負報酬研究結果及 15 筆 registry 未更動。

最小剩餘資料阻礙仍是：原時點特徵與暖機、完整公司行動／可交易性／漲跌停與成交證據、可認證費稅滑價；原超額契約另缺完整適用含息基準。獨立 absolute 契約工程已存在，但尚未接通獨立 archive／資料集／模型，不能藉此跳過前述證據。

## 實際測試與 8125 部署

`tests/test_trading_calendar.py` 新增跨列／結算附註、股票與債券區分、模糊日期拒絕、快取版號及非法日期測試，原有 TPEx 測試仍保留。

```powershell
# 隔離 QA 環境；正式 MySQL 不作測試資料庫；QA-only guard 禁止公開網路
python -m pytest -q -p no:cacheprovider tests/test_trading_calendar.py tests/test_research_company_calendar_commands.py tests/test_research_shadow.py
python -m pytest -q -p no:cacheprovider --basetemp <各環境獨立工作目錄>
```

- 目標測試：**39 passed、10 warnings、10.37 秒**。
- Python 3.12.14／Django 5.2.18：**855 passed、52 skipped、10 warnings、596.32 秒**，exit 0。
- Python 3.10.11／Django 5.2.18：**855 passed、52 skipped、10 warnings、619.14 秒**，exit 0。
- QA 公開網路嘗試 marker **0**；52 個 MySQL opt-in 本輪未執行，不記為本輪通過。
- 早期一次目標命令引用不存在測試檔，exit 4，已保留 log；修正實際檔名後通過。離線修正計畫曾將「總新增日期」誤預期為「平日新增日期」，獨立核對週末後修正檢查範圍；未為迎合預期修改解析結果或績效。

經現有 `ops/p6-local.ps1 -Action restart -Port 8125 -IntradayMode fugle -ReadOnlyAcceptance` 受控重啟，已核對新管理 PID 載入檔案修正後的版本。保留服務運行；launcher 所屬 exec handle 未觀察到 terminal exit，因此不宣稱啟動命令 exit 0，使用實際 ready log、PID、HTTP 回應驗收。

可操作網址：**http://127.0.0.1:8125/**。下列實際 API 均 **HTTP 200**，且帶 `X-Data-Write-Policy: read-only-acceptance`：

- `/healthz`、`/readyz`、`/api/v3/data-coverage/`
- `/api/v3/overview/6488/?market=TPEX`
- `/api/v1/intraday/quotes/2330/`

2330 實際報價 source **FugleRestProvider**，最後成交日 **2026-11-20**，重新取得時間 **2026-11-22 09:51:34.307991 台北時間**；休市價格與重啟前一致。未改為 Fixture，未補造週末成交或價格。本輪未做新瀏覽器畫面驗收，且不存在四個歷史休市日期的公開 HTTP 驗收端點；不能把 API 回歸宣稱為畫面逐項驗收。

正式 MySQL 原生唯讀檢查 **1**，**29 表筆數與本輪前一致**；沒有 migration、正式寫入、模型發布或帳戶憑證輸出。正式新聞 writer 繼續在唯讀驗收模式暫停，不假稱新聞已正常寫入。

## 安全回退與下一步

生產碼與原測試修改前副本：`work/v3-calendar-parser-before-20261122/`。同目錄私有研究 DB 備份及 runtime 日誌不匯出；既有研究 revision 保留歷史，不刪改以回退。恢復舊 parser 會重新引入已確認錯誤，不建議採用；必要停用使用既有本機服務操作，不觸及正式 DB。

2025 原始日曆已完成本報告頂端的針對性補查，停止繼續搜尋該項。下一步優先處理 2026 暖機日期缺口。Fugle 研究回補預設共享 ProviderControl 會寫正式 MySQL，不能直接使用；目前 8125 唯讀行情節流在單程序記憶體，尚非研究與網站共用的持久配額協調。必須先處理可安全共用之協調與來源接線，再增量回補；不得建立總是成功的 reserve 回呼、重置冷卻或以獨立配額繞過既有 403。每日20:00、evaluate／retrain 工作保留；排程已接線不等於首次成熟標籤／訓練／穩定前瞻收集已驗收。

## 原始證據索引（專案 work/）

- `v3-tpex-calendar-notes-source-summary-20261122.json`：可匯出的單次來源摘要。
- `v3-tpex-calendar-reparse-plan-20261122.json`、`v3-tpex-calendar-correction-committed-20261122.json`：離線解析與實際 append 證據。
- `v3-next-session-warmup-audit-20261122.json`／`v3-next-session-warmup-audit-corrected-20261122.json`：修正前後只讀暖機盤點。
- `v3-calendar-cross-market-audit-20261122.json`：2025 差異未掩蓋。
- `v3-calendar-final-evidence-20261122.json`、`v3-calendar-final-formal-readonly-20261122.json`：正式安全與實站匯總。
- `v3-calendar-notes-targeted-final-20261122.log`、`v3-calendar-notes-full-py312-20261122.log`、`v3-calendar-notes-full-py310-20261122.log`：實際測試。
- `v3-calendar-fix-site-restart-20261122.log`：本機 ready 證據；完整私有啟動狀態／報價／收據不散布。
- `v3-tpex-calendar-2025-source-summary-20261122.json`、`v3-tpex-calendar-2025-reparse-plan-20261122.json`、`v3-tpex-calendar-2025-correction-committed-20261122.json`：後續 2025 原始來源與版本證據。
- `v3-calendar-two-year-final-evidence-20261122.json`：兩年度最新彙總，包含原有 API 檢查時間，沒有冒充重新呼叫上游。
