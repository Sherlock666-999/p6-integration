# V3 公司／日曆版本與長期 PIT 特徵組裝

2026-11-20，Asia/Taipei。工程持續進行；真實長期訓練仍為 **BLOCKED_DATA**。本輪只讀原 MySQL、寫入獨立研究 SQLite；沒有 migration、排程註冊、正式模型替換或 8125 部署。原首頁、行情、新聞來源與已移除成本試算的狀態未修改。本報告不代表網站整體或長期預測已通過驗收。

## 本輪完成

- `research_companies.py`：公司市場／代號、名稱／別名、官方產業代碼、有效狀態、幣別／交易單位、來源日期、實際研究取得時間及不可覆寫修訂。第一次取得前查不到資料；同內容重試不倒填時間。`archive_research_company_cache` 僅 SELECT 現有 Instrument／CompanyProfile，A→B→A 保留修訂鏈，停用公司也保留。
- `research_calendar.py`：重用既有官方日曆解析器，保存年度版本與取得時間。限定各市場官方 HTTPS 網域，較晚更正不改早期查詢；相同內容重試保留第一次研究取得時間。年度行事曆不是臨時休市完整性保證。`archive_research_calendars` 預設只列計畫，顯式執行才讀來源，最多兩市場各三年。
- `research_fundamentals.py`：可一次讀取決策時間以前各來源的最新財報版本；SQL 按來源、期間、指標、期間口徑分組，避免把另一來源或未來更正覆蓋進舊結果。既有指定單一來源功能保留。
- `research_fundamental_features.py`：月營收 YoY 百分數轉比例；非金融業 TTM 利潤率須四個連續季。累計數先逐季差分，不把前三季直接乘四；單季與累計推導、不同來源若衝突則缺值。月營收超過 75 日、最近財季超過 185 日則標示過期。門檻是研究資料防護，未證明具有預測價值。金融業不使用製造業淨利率。
- `research_long_features.py`／`build_long_research_features`：從七種明確指定的本機研究庫組裝，不抓行情或新聞、不寫 MySQL。版本 **long-pit-components-v2-diagnostics**；保留先前 v1 試組裝快照。每筆保存輸入 SHA、所有來源截止時間與缺日明細。固定股票／時間／版本不可覆寫，重跑新增零。
- `research_total_return.shareholder_path`：標籤與動能共用股數／現金權益處理，避免各自實作而重複計股利或拆股。
- `research_corporate_actions.actions_as_of`：補列區間完整性版本的查詢依據；較晚局部撤回的時間也納入特徵截止及輸入 SHA，避免只追到舊完整證明而漏記撤回版本。
- `research_long_samples.long_sample_from_snapshot`：驗證特徵 checksum、輸入版本、公司與決策時間，再和成熟標籤接成 LongSample。金額／比例仍為 Decimal 文字，僅在既有 ML 的數值邊界轉成浮點特徵。只完成研究接合，未自動訓練或發布。

## 凍結的特徵口徑

向量順序沿用長期 Ridge 基準：

`[60日總報酬動能, 月營收YoY, TTM淨利率, 金融業旗標, 月營收缺值旗標, 利潤率缺值旗標]`

依截止時間以前已取得的官方年度日曆，選最近 **61 根已收完的交易日日 K**，計算 60 個交易日收盤到收盤動能：

`momentum = (期末股數 × 期末收盤 + 期間現金權益 − 初始1000股 × 期初收盤) / (初始1000股 × 期初收盤)`

使用 raw 價、現金不再投資；期初當日已生效的股利不再額外領取。須有區間公司行為完整證明；空事件表不能推定沒有除權息。缺價格、未知產業、公司不符普通股條件、缺已知日曆或行為完整性時 `model_vector=null`。不插值、不使用今日公司主檔倒填舊時點，也不把原始價跌幅當總報酬。原始來源的調整口徑仍須在正式適配器驗證。

月營收／利潤率可缺值，使用零 placeholder 加 mask，明列原因；零不代表實際財報為零。這只是目前小型基準的容錯口徑，未完成估值、產業特定財務特徵或完整長期模型。新聞 v3 特徵另存 `explanatory_news`；**不在此凍結基準的模型向量中**，未假稱完成「量價加新聞」消融。

## 真實取得及組裝結果

14:30:42 台北從原資料庫讀取 **1,987 筆快取普通股主檔**：TWSE 1,089、TPEX 898，含 1 筆停用。新增 1,987，14:32:59 重跑新增 0。這是目前快取覆蓋，不是重新下載並核實的當日官方公司總數。

成功讀取兩市場 2026 年度官方日曆，各新增 1 個版本，重跑新增 0；研究庫實際首次取得約 14:30:43，沒有回填成年初已知。來源沿用：

- TWSE `https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?response=json&date=20260101`
- TPEx `https://www.tpex.org.tw/storage/zh-tw/web/bulletin/trading_date/trading_date_115.htm`

固定組裝時點 **2026-11-20 14:33:21.659283 +08:00**，價格來源明確指定 `cached-daily:FugleHistoricalProvider`。結果如下；缺日是與這次已取得的年度日曆比對，**尚未排除臨時休市或來源缺漏的差異**。

| 市場／股票 | 分組 | 預期61日中缺價格日數 | 最近日 K | 月營收 YoY 比例 | 新聞可採方向事件 | 狀態 |
|---|---|---:|---|---|---:|---|
| TWSE 2330 | 非金融 | 2 | 2026-11-19 | 0.59709757600700904 | 0 | blocked_data |
| TWSE 2881 | 金融 | 3 | 2026-11-18 | 缺 | 0 | blocked_data |
| TWSE 2882 | 金融 | 61 | 此庫無資料 | -0.6140426826304281 | 0 | blocked_data |
| TWSE 2603 | 非金融 | 3 | 2026-11-18 | 缺 | 0 | blocked_data |
| TWSE 2618 | 非金融 | 3 | 2026-11-18 | 缺 | 0 | blocked_data |
| TWSE 1216 | 非金融 | 61 | 此庫無資料 | 缺 | 0 | blocked_data |
| TPEX 6488 | 非金融 | 3 | 2026-11-19 | 缺 | 0 | blocked_data |

2330 缺 10/23、11/20；2603／2618／2881 缺 10/23、11/19、11/20；6488 缺 10/23、10/26、11/20。1216／2882 在這份研究庫完全沒有日 K，不代表網站報價也沒有該股。兩個已知 YoY 是既有快照派生欄位，未補成可驗證的原申報歷史鏈。

七檔均缺公司行為完整性；非金融 TTM 均缺完整四季，金融則明列不適用；新聞方向全為 null，不以零當中性。`servable=false`。v2 首次 TWSE 新增 6、TPEX 新增 1，相同時點第二次各 0。真實公司行為 0、成熟長標籤 0、真實長期模型仍 0，沒有新增回測績效。

## 測試與限制

最終全套 **438 passed、51 skipped、10 warnings，19.28 秒**。Python 3.10.11／Django 5.2.18；本機隔離環境未安裝 Python 3.12，沒有宣稱 3.12 已測。51 個一次性 MySQL opt-in 測試未執行；10 個為既有 CheckConstraint 棄用警告。`manage.py check` 無問題、隔離 SQLite 設定下 `makemigrations --check --dry-run` 無變更。

新增 13 個測試覆蓋公司／日曆預設乾跑、重試與修訂、未來更正隔離、除息不產生假損失、缺值／金融 mask、累計轉單季、多來源財報衝突、缺日拒絕插值、局部完整性撤回的時間與 SHA、特徵持久化及完整特徵→標籤→LongSample 接合。端到端案例是隔離合成資料；沒有混入真實研究庫，不能當真實歷史績效。

首次實際命令使用 PowerShell `DateTimeOffset.ToString('o')` 產生七位小數秒，被 Python 3.10 的 ISO 解析拒絕，未新增快照；改用六位小數秒重跑成功。所有失敗／試組裝檔保留，不清理原資料。操作範例使用 Python 或六位格式，沒有偷偷把未來資料改成較早時間。

## 實際證據位置

- 最終完整測試：`work/pytest-pit-cutoff-final-ec478771fbcf4089b675065a70733e0c.log`；較早 437 項測試日誌亦保留。
- 公開欄位摘要：`work/v3-long-pit-summary-20261120-143442.json`；由 `work/v3_pit_summary.py` 唯讀產生。
- v2 首次及重跑：`work/v3-long-pit-final-{TWSE,TPEX}-{1,2}-5bcff9c7c0fb49d696f315da11adaed6.json`。
- 公司重跑：`work/v3-company-cache-repeat-e4ec60d77deb46649ebf2c0f6aa741cf.json`。
- 日曆重跑：`work/v3-calendar-repeat-af39b41a0c35439d929a4ebac5080081.json`。
- 新研究庫：`work/v3-company-observations.sqlite3`、`v3-calendar-observations.sqlite3`、`v3-long-feature-observations.sqlite3`。原 MySQL／研究新聞／財報／價格原輸入未覆寫。

## 後續工作

仍須核實並實作公司行為／總報酬基準適配器，釐清日曆與日 K 缺日，取得完整 PIT 財報／估值歷史，再串接成熟標籤、自動訓練／登錄及前瞻影子評估。P4 新聞來源完整性與公平消融、P6 發布治理／UI 狀態也未完成。本輪補上基準特徵接合，不能把 P5 或 V3 整體標記完成，更不能輸出可靠勝率。
