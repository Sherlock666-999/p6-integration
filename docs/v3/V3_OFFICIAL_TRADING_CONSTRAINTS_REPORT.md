# 官方停復牌覆蓋與次交易日限制證據

日期：2026-11-22，Asia/Taipei。承接真實資料優先工作；沒有重建專案、放寬歷史可得性或修改正式資料庫。

## 真實來源結果

先讀取專案已保存的 TWSE／TPEx Swagger，確認路徑、欄位與無歷史日期參數，沒有重複下載規格。之後各做一次實際匿名請求：

| 來源 | HTTP／來源列數 | 實際日期覆蓋 | 對固定 2025-03 窗口的判斷 |
|---|---|---|---|
| TWSE /v1/exchangeReport/TWTAWU | 200／1 列 | 暫停 2026-11-10、恢復 11-11 | 不涵蓋 2025 年；不是歷史完整交易狀態帳 |
| TPEx /openapi/v1/tpex_spendi_history | 200／366 列 | Date=民國 115；暫停 2026-01-09～11-13、恢復 01-12～11-16 | 雖名 history，實際回應只有 2026 年，不能拿來認證 2025 年 |

兩者對測試代碼 2330／6488 的來源列配對均為 0，**不等於這兩檔歷史每個時點均可交易**。列數不是獨立股票數或獨立事件數。沒有加入未在規格中的 year/date 參數，沒有把忽略參數的最新回應冒充歷史。

本輪擷取時間為台北 02:39 左右，原始回應 SHA 與欄位／日期範圍已保存，原始 body 只留私有 work。沒有將這些覆蓋不足的資料寫成 tradable=true 或 ready label。

授權與範圍：[TWSE 政府資料集 11677](https://data.gov.tw/dataset/11677) 為免費 OGDL 資源，並連結官方 OpenAPI；[TPEx 官方 OpenAPI](https://www.tpex.org.tw/openapi/) 歡迎介接並列該歷史端點，使用規範另需遵守。本次只做有限量來源覆蓋查核，不宣稱取得所有歷史資料的完整模型使用權。[官方股利分派資料集 31612](https://data.gov.tw/dataset/31612) 的欄位是提議／決議與分派資訊，沒有足以替代完整除權息交易日與資本變動帳的欄位；未因此直接下載並認證無公司行動。

## 保存真正存在的次交易日漲跌停價

既有 TPEx 日行情原始 CSV 已有「次日漲停價／次日跌停價」，不能套回 CSV 所屬當日。本輪用已保存的真實 6488 列進行零 HTTP 的證據保存：

- 原行情日期 **2026-11-20**；按當時已取得的官方年度日曆，下個預定交易日為 **2026-11-23**。
- 先核對該列取得當時的普通股主檔（TPEX、6488、active、TWD、1000 股），再比對實際 CSV SHA；另獨立重新解析原 CSV，比較代碼、來源、交易日、次日上下限及 limit_scope，全部一致。
- 寫入既有 ResearchReturnEvidenceStore 一筆 SessionConstraint，來源 **TPEXProvisionalNextSessionLimits-v1**。first_seen／available 為本輪實際計算時間 **11/22 02:43:35 台北**，不是原行情日期。
- **tradable=null，日期對應 provisional**。沒有用當日成交量、查無停牌或 ±10% 推定可交易；沒有對 11/20 寫入 11/23 限制。
- 修訂 SHA 保存原行情修訂、原始 HTTP 文件 SHA、主檔修訂、官方日曆來源／版本與對應日期。若臨時休市或後續更正，須以新證據重新確認，不可自動把這筆限制搬到其他日期。

這是一筆真實的**部分限制證據**，不是確認的未來可成交性，也不是成熟標籤。既有結算規則仍要求明確可交易與其他必要資料；預設尚未配置此 provisional 來源為結算來源，沒有啟用自動寫入背景作業。

## 本輪狀態與不變項目

| 指標 | 實際結果 |
|---|---|
| 股票日 K／股票數／日期範圍 | 8,250／1,969／2025-03-03～2026-11-20，非逐股連續 |
| 本輪新增股票日 K／原訊號 PIT 特徵 | 0／0 |
| 本輪新增結算 evidence | 1 筆 provisional 次交易日限制；連前輪含息基準共 2 筆 |
| 官方停復牌來源觀察 | 兩次 HTTP 200、1＋366 列，未認證成完整限制或寫入模型輸入 |
| 3 日已保存 ready／pending／blocked | 0／0／0，合格特徵與 labels archive 尚缺 |
| 5 日已保存 ready／pending／blocked | 0／0／0 |
| 首次精確目標資料集真實合格樣本 | 3 日 0、5 日 0；重新呼叫 build_initial_cash_dataset 仍 blocked_data |
| 首次精確目標真實訓練／獨立 OOS | 未執行，沒有新增績效或機率主張 |

原有標籤／費稅／時間切分、負報酬研究及模型狀態沒有修改。仍欠可證明歷史可得的特徵、2025 年交易限制、公司行動完整覆蓋與其餘可比含息端點；不可把增加的原始列數解讀成訓練樣本。

## 作業鎖、檢查與安全

兩次官方探測重用 ResearchPublicFeedStore／既有 claim_job、reserve、start_run、finish_run、failure、release_job，採獨立的 coverage-probe key。結果標 source_probe_received，**不是成功完成正式資料 ingestion**。成功保留既有 12 小時冷卻；不重試或重設來源鎖。對官方 keyless 來源的查核沒有使用 Fugle key；前輪 Fugle 股利 403 與 03:24:16 冷卻完整保留。

只新增 work/v3_official_halt_coverage_probe.py、v3_preserve_real_next_session_limits.py 及驗收文件／metadata；自有 Python 入口有 # 主程式。本輪未修改 production Python、模型、前端、migration 或依賴，沒有新增排程。來源 body 與現有證據比對，以及寫入後讀回、舊日查無誤寫、其他既存 archive SHA 不變均實際執行。

相關既有測試：**46 passed、10 warnings，6.58 秒**（QA Python 3.12.14）。初次命令錯用不存在的 tests/test_research_calendar.py，exit 4；核對實際檔案後改為 test_research_company_calendar_commands.py，失敗與修正日誌皆保留。沒有在未改 production 程式的本輪重跑全套；前輪雙 QA 816 passed／52 skipped 是前輪證據，不冒稱本輪新結果。

正式 MySQL native transaction_read_only=1、29 表筆數與前輪相同。8125 /api/v3/data-coverage/ 回 200／partial，/api/v3/overview/6488/?market=TPEX 回 200／servable=false，2330 報價仍為原真實 Fugle 休市快取、來源／日期／取得時間未變。初次用錯 exchange 查詢參數回 400，核對 v3_views.py 的 market 契約後重驗，沒有改 API。未宣稱本輪完成瀏覽器操作驗收。

實際命令：

```powershell
.\work\v3-qa312-env\Scripts\python.exe work/v3_official_halt_coverage_probe.py
.\work\v3-qa312-env\Scripts\python.exe work/v3_preserve_real_next_session_limits.py
# pytest 使用未連線測試 DB、清空子程序 key、disabled provider，與正式 .env 分開。
$testDir='work/pytest-official-limits-fixed-'+[guid]::NewGuid().ToString('N')
.\work\v3-qa312-env\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_research_settlement_inputs.py tests/test_research_daily_quotes.py tests/test_research_company_calendar_commands.py --basetemp $testDir
```

關鍵證據：work/v3-official-halt-coverage-20261122.json、v3-real-next-session-limits-20261122.json、v3-next-limits-source-value-check-20261122.json、v3-official-limits-chain-status-20261122.json、v3-official-limits-api-corrected-20261122.json、v3-official-limits-targeted-fixed-20261122.log。

下一步優先查找可核實的歷史版本、完整交易限制與公司行動來源；已向使用者詢問是否有既存合法資料／授權及本機路徑。來源不存在時不靠刪除 PIT 或費稅規則製造首次訓練。原官方同步與 20:00 任務保留，evaluate／retrain 正式啟用仍依賴完整真實資料鏈。
