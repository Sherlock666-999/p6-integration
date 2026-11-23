# V3 上市官方日線接線與實際資料驗收



## 2026-11-21 上市官方日線與明確市場排程

新增 TWSE 官方 CSV，沿用既有網址與檔名日期驗證；政府資料集 11549 為每日、免費、OGDL 1.0，保留 attribution。實際一次 HTTP 200 取得 1393 列，日期／檔名均 11/20；匯入 1086 根普通股日 K，排除主檔外 306、不完整／零量 1。TWSE 主檔 1089／active 1088，本批含 active 1087，1808 缺席待查。原 7122 根逐列 SHA 不變，現在 8208；與上櫃合計新增兩市場普通股日 K 1969 根，並非多年歷史或可用訓練樣本數。重跑 0 請求、0 新增，可得時間為 11/21 20:56，不回填為 11/20 已知。

上市工作使用獨立 source-key／OfficialSource 與 TWSE 任務名稱；上櫃既有任務、設定與授權範圍不擴張。兩者共用原 provider／journal／退避及 ordinary promotion，來源不混入 Fugle。上市任務已註冊且排程服務手動啟動退出 0，下次 11/22 20:30；上市自然時鐘觸發尚未觀察。新增 9 案，相關 53 passed；完整雙 Python 各 727 passed、51 skipped、10 warnings，268 檔 SHA 穩定。

已按唯讀流程部署 8125，來源 metadata 共 6 類，價格 8208、模型 15／發布 0，2330 Fugle 真實休市價 2000.00、21:15 重新取得。正式 MySQL session readonly=1、29 表聚合筆數相同。未改模型、舊績效、前端或正式 schema；整體 V3／P6 IN_PROGRESS，歷史深度、主檔定期更新、公司行動／執行限制、其餘作業與統計驗證仍待完成。詳見 V3_TWSE_DAILY_INTEGRATION_REPORT.md。

## 來源與實作

[官方資料集 11549](https://data.gov.tw/dataset/11549) 指定每日免費 CSV，採[政府資料開放授權](https://data.gov.tw/license)，應標示出處。來源為既有 OpenDataProvider.market_url；未呼叫其無界讀取／重試及正式快取流程。改由原 OfficialResearchProvider 單次、2 MB 上限及 journal 接線，重用 open_data._parse_filename_date；共享 _parse_daily_csv 的有限數字、缺值、單一日期、代號去重與收盤完成檢查。TWSE 沒有提供當日或次日限價欄位，明示不提供，不猜 10%。

promote_daily_quotes／run_public_daily_data 增加明確 source_key，預設仍為 tpex_daily_quotes；CLI source-key 有 allow-list。market／price source 由固定映射選擇，以取得當時公司主檔檢查普通股、active、TWD、1000 股與 OHLCV。不同來源分開保存，不直接拼接均量或量比；日量交易範圍與盤中量能比較仍需另外核實。

TWSEOfficialDailyOpenData 與 TPEXOfficialDailyOpenData 都拒絕交易日期倒退；同代號不同市場不混淆。新排程 OfficialSource=twse_daily_quotes，任務 TWStock-V3-Research-204D813C5BD6-OfficialDaily-TWSE；舊 TPEX action 無新參數也保持預設。設定源不符時拒絕，不默默切換。

## 真實資料核對

2330=2000.00、2881=136.50、2882=96.90、2603=233.00、2618=44.65、1216=75.00；均為 2026-11-20 日收盤，實際取得 2026-11-21 20:56:25 台北。可得時間之前此來源查詢為空。完整來源／時間／股數與 SHA 核對在 work/v3-twse-real-verification-20261121.json。價格不是本輪模型預測。

兩市場 saved master active 共 1986（上市 1088、上櫃 898）；有效當日日 K 共 1969。差額包含本批無有效 OHLCV 的 13 檔，以及未出現在本批的 1808／4804／8084／8291 四檔；原因待驗證，不能推定停牌或下市。主檔是已保留快照，尚非完整歷史成分證明或最新官方主檔重新蒐集。

## 命令與回退

`manage.py run_public_daily_data --official-archive <official.sqlite3> --company-archive <companies.sqlite3> --price-archive <prices.sqlite3> --source-key twse_daily_quotes` 預設 dry-run；execute 另需 source-authorized。`ops/v3-research.ps1 -Action status -JobKind official_daily -OfficialSource twse_daily_quotes` 檢查上市任務，disable／remove 用相同旗標；不影響既有上櫃任務。

原程式在 work/v3-twse-daily-before-20261121-205339/，桌面當日亦有修改前副本。研究庫取得前副本僅留私人 work，不匯出。回退前先停用該上市任務，核對之後新增資料，不直接覆寫活躍 archive；正式 MySQL 無需回退。

## 驗證與限制

- `work\pytest-v3-twse-daily-py312-23d36c33454343c7a4b1d874a01b6378.log`
- `work\pytest-v3-twse-daily-py310-27c46c1e4a79402ba3ecaafcd2e74353.log`

Python 3.12.14／3.10.11 各 727 passed，51 個 MySQL opt-in 未執行，10 個既有 CheckConstraint.check 警告。未新增依賴。真實 8125 API 已讀 6 類來源與 8208 列，Fugle 重新取得成功；本輪沒有改版或重新截取畫面，前輪桌機／手機驗收保留。上市排程是服務手動觸發驗證，自然日排程尚待明日，不捏造第二次同步。
