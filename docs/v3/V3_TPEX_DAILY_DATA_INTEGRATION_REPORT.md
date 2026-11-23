# V3 櫃買官方日線接線紀錄（2026-11-21）

## 19:45 最新進度：真實回應已入庫

後續已完成排除格式問題並匯入真實資料：18 列 OHLC 使用 `----` 缺值標記，現在轉為 null，不補零。19:37 到期 HTTP 重試仍失敗的紀錄保留；以其相同 SHA 的私人回應離線重處理，19:43:48 台北時間寫入 1020 列來源觀測，`acquisition_kind=offline_reparse / requests=0 / http_status=null`。**沒有把離線處理冒稱新的 HTTP 成功同步**。

19:44 資料工作成功匯入 883 檔普通股各一根 2026-11-20 日 K；排除非主檔證券 125 列、OHLC 不全或零成交量普通股 12 列。125 列中沒有四碼數字的未配對候選，仍不以代碼長度直接認定證券種類。TPEX 公司主檔本次實讀 898 檔、active 898 檔；本批涵蓋 895 檔，4804／8084／8291 缺席原因待查，不推定停牌或下市。

原 6239 根研究價格逐列 SHA 一致，總數現在 7122。6488 的 OHLCV 與原始試探完全一致，資料時間 11/20 13:30 台北、研究可得時間 11/21 19:43:48；該可得時間前查不到此來源的價格，沒有回填成昨天已知。資料工作重跑 requests=0／inserted=0。

最新證據：`work/v3-tpex-receipt-format-diagnostic-20261121.json`、`work/v3-tpex-actual-reparse-commit-20261121.json`、`work/v3-public-daily-real-execution-20261121.json`、`work/v3-public-daily-real-repeat-20261121.json`、`work/v3-tpex-real-ingestion-verification-20261121.json`。私人 CSV 不匯出。新的離線重處理與舊版本防覆蓋測試另列於 V3_PUBLIC_DAILY_JOB_REPORT.md。正常來源下一次到期後的「HTTP 取得＋新解析器整批成功」仍待觀察；未據此宣告全市場回補或整體 P6 完成。

## 19:23 歷史檢查紀錄（保留）

已建立免費、免 Key 的櫃買官方日線解析、普通股篩選及獨立研究價格庫匯入介面，隔離測試通過。**真實批次尚未匯入成功**：匿名入口試探成功，但正式同步回報 `OFFICIAL_SOURCE_FORMAT_CHANGED`，依既有 journal 退避至 2026-11-21 19:37:08 台北時間。沒有調短退避或另起請求繞過限流。8125 真實 Fugle 報價設定與 research_only 模型政策不變；本工作不是正式行情替代品。

## 來源與實測

- [政府資料集 11371](https://data.gov.tw/dataset/11371) 列示每日上櫃收盤行情、OHLC、成交股數與次日漲跌停價，涵蓋的證券不只有普通股。
- [政府資料開放授權條款](https://data.gov.tw/license) 允許依條款使用，保留出處標示。本接線保存來源、資料集、授權網址及 attribution；不推定免費多年歷史或盤中行情也在同一資源提供。
- 官方 CSV：`https://www.tpex.org.tw/web/stock/aftertrading/otc_quotes_no1430/stk_wn1430_result.php?l=zh-tw&o=data&se=EW`。
- 18:52 台北時間本機匿名單次 CSV 試探：HTTP 200、141744 bytes、1020 列。Swagger 單次亦 200。早前網頁工具 403 不代表本機必然無權存取。
- 試探中的 6488：2026-11-20 開 450、最高 461.50、最低 441、收 441.50，成交 7605000 **股**。這是原始回應核對例，不是已通過研究庫匯入的宣稱。
- 正式同步一次請求格式檢查失敗；舊四個來源資料保留。隨後 journal 重跑實測 `not_due / requests=0`。
- 真實 promotion dry-run：source_rows=0、price_bars_planned=0、inserted=0、blocked_data。未建立假價格、未訓練或發布模型。

證據：`work/v3-tpex-daily-probe-20261121.json`、`work/v3-tpex-actual-acquisition-20261121.json`、`work/v3-tpex-actual-not-due-20261121.json`、`work/v3-tpex-actual-promotion-plan-20261121.json`。PowerShell 產生的 JSON 部分為 UTF-16 BOM，讀取時須辨識編碼。

## 實作與不變條件

1. `market/providers/research_daily_quotes.py::parse_tpex_daily_csv`：2 MB／10000 列上限、唯一欄位及事件、單一日期、收盤完成時間、十進位文字與整數股數。未知或不合法數字拒絕，不截斷或補零。
2. `market/providers/research_official.py::OfficialResearchProvider.fetch`：沿用單次請求、原來源 allow-list、原 journal 冷卻及失敗重試。原四個來源順序保留；每次命令仍最多四個來源。
3. `market/services/research_companies.py::universe_as_of`：每代號先取當時最新版本，再判斷 active，避免把停用公司舊的 active 版本重新選入。
4. `market/services/research_daily_quotes.py::promote_daily_quotes`：依**實際取得時**已保存的公司主檔選普通股，不以今天主檔冒充歷史成分。排除未知證券、停用公司、幣別／單位不符、缺 OHLC 或零成交量。主檔仍非完整歷史成分證明。
5. 匯入來源固定 `TPEXOfficialDailyOpenData`，不拼接或冒稱 Fugle；first_seen／available_at 是實際取得時間，不能回填成交易日。相同價格內容重跑不增列。
6. 次日漲跌停價只保留於官方來源觀測，`limit_scope=next_trading_session_date_not_assumed`，不當作當日上下限，也不猜下一交易日。未證實的可成交性仍為缺項。
7. 預設 dry-run，不發請求、不寫正式 MySQL；明確 execute 只增寫獨立研究 SQLite。未更改模型、舊績效、正式 schema 或網站。

## 操作與還原

```powershell
python manage.py sync_research_official_feeds --archive work/v3-public-official-feeds.sqlite3 --sources tpex_daily_quotes
python manage.py sync_research_official_feeds --archive work/v3-public-official-feeds.sqlite3 --sources tpex_daily_quotes --fetch-execute
python manage.py promote_research_daily_quotes --official-archive work/v3-public-official-feeds.sqlite3 --company-archive work/v3-company-observations.sqlite3 --price-archive work/v3-cached-price-observations.sqlite3
```

最後一項明確加 `--execute` 才匯入。同步必須遵守 journal next_attempt_at；不重設失敗狀態。`work/v3_tpex_retry_diagnostic.py` 也沿用同一 journal，只有允許重試時才請求，將公開回應暫存在私人 work 供離線定位，原始 CSV 不交付或公開。

原來源備份在 `work/v3-daily-quotes-before-20261121-190019/` 及桌面當日「官方日線接線_修改前」資料夾。研究 SQLite 修改前副本只留私人 work，**未匯出**。本次研究庫只新增一次失敗同步／退避紀錄，價格庫不應改變；還原前先核對後續是否已有新增工作，不直接覆寫正在使用的檔案。

## 驗證與限制

相關測試初輪 25 passed；後新增 Accept 標頭 red test，確認 CSV 曾錯用 application/json，修正為 text/csv 後 26 passed。這是請求設定的確定錯誤，尚未證明是本次真實格式失敗的唯一原因。測試涵蓋 CSV 數字與完成時間、去重、公司版本、普通股過濾、取得時間、未來截點拒絕、archive 分離、命令預設不寫入及 execute 冪等。最初完整雙 Python 各 694 passed；標頭修正與新增測試後的最後版本以 `work/pytest-v3-tpex-daily-final-py312-*.log`／py310 同名日誌記錄，完成後補入進度。

Django check 無錯誤；makemigrations --check --dry-run 無差異，未執行 migration。正式資料庫觀測 session_transaction_read_only=1，只有聚合表筆數。PowerShell 直接執行既有 status 腳本受本機 ExecutionPolicy 阻擋，未修改政策；這不等於網站故障，也不作為啟停成功證明。

19:20:45 台北時間直接 GET 實際 8125 `/healthz`／`readyz` 回應 ok／ready，監聽者 PID 20520。這是存活與 SELECT 1 就緒檢查，沒有重新測量報價或瀏覽器換股；前次完整 Fugle 來源證據仍在 V3_FUGLE_SOURCE_ACCEPTANCE_REPORT.md。本次 GET 證據為 `work/v3-tpex-site-health-20261121.json`。

真實格式差異尚待定位，日線接入整體仍 **IN_PROGRESS**。即使取得一天日線，也不能產生足夠歷史樣本或自動補全公司行動、當日交易限制、總報酬基準開盤與正式成本持有日曆。模型維持 research_only，未新增勝率主張。

已啟動一次 `v3_tpex_retry_diagnostic.py --wait-until-due`，等候 journal 原訂 19:37:08 台北時間後，經同一 reserve／lease 流程再嘗試一次；外層等待最多一小時，不循環請求。它是本輪臨時診斷工作，不是已註冊的 Windows 常駐排程；本報告不把其尚未完成的結果視為成功。

後續需將 3／5 日「絕對淨報酬」與長期「超額總報酬」所需基準分開設計：目前短標籤 v2 依舊要求基準開收盤，不能悄悄放寬既有契約；若新增不依賴基準的絕對報酬標籤，必須另立版本且缺失超額報酬維持 null。此設計尚未實作。


## 最後版本完整回歸

Python 3.12.14／3.10.11 各 695 passed、51 skipped、10 warnings。51 個 MySQL opt-in 未執行；10 個既有 CheckConstraint.check 棄用警告。

- `work\pytest-v3-tpex-daily-final-py312-2de54dc1789040a0abf3b4b3cb7c9591.log`
- `work\pytest-v3-tpex-daily-final-py310-da133902622f4986bb69312a4d9e543d.log`
