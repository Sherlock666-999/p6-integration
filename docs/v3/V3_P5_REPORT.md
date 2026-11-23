# V3.0 P5 長期基本面分析報告

## 2026-11-20 官方來源更新

已接入四個官方開放研究feed與readiness：預告／參考105筆及上市TR收盤14筆。預告不能形成完整公司行為，TR開盤缺值不補，真實長模型仍0。全套452 passed；詳見 V3_OFFICIAL_FEED_INTEGRATION_REPORT.md。這補足資料接入的一部分，仍未完成P5回測。

## 2026-11-20 PIT 接合更新

公司／日曆版本、月營收／TTM、含現金權益動能及成熟LongSample接合已實作；實際公司1,987、日曆2版，七檔v2特徵全blocked_data。完整測試438 passed、51 skipped；詳細公式／缺日及限制見 V3_PIT_FEATURE_ASSEMBLY_REPORT.md。下方較早「尚待PIT特徵組裝」紀錄保留作歷史；目前尚缺正式行動／TR來源、完整產業財務、訓練作業與真實驗證，P5仍IN_PROGRESS。

## 2026-11-20 工程更新

已新增公司行動與完整性版本、長期含現金權益標籤、不可覆寫標籤保存、長期分產業Ridge及評估核心，425 passed。用新價格journal實際稽核26檔6,239根；126日名目路徑1,277，但PIT特徵窗口0、不重疊時間窗口1；252日0。公司行動、完整證明及真實標籤檔已建schema但資料0，真實模型0。尚待PIT特徵組裝、來源／基準與自動工作串接，不宣稱工程全部完成。詳見 V3_LONG_RETURN_CORE_REPORT.md、V3_LONG_MODEL_PROTOCOL.md。

更新日期：2026-11-20（Asia/Taipei）  
狀態：**工程 IN_PROGRESS；真實長期驗證 BLOCKED_DATA**

## 目標與驗收要求

P5 的目標是建立 6/12 個月持有分析，以訊號當時已公開且已取得的財務申報版本、估值、公司行動及可調整的總報酬資料產生特徵，並採時間向前樣本外驗證。現有快照不足以完成此驗收。

## 早期實際資料與程式檢查（2026-11-19，後續工程見上方）

- 本機 MySQL 8.4.11 的 `CompanyFundamentalSnapshot` 有 1,986 筆 ready 快照，fetched_at 集中在 2026-11-19 09:44 左右；沒有逐期申報的首次取得時間、修訂歷史或 PIT 特徵版本。此為只讀聚合查詢，沒有變更資料庫。
- `market/services/holding_analysis.py:135-192` 的 `_long_term()` 讀取單一最新 `CompanyFundamentalSnapshot`。它顯示月營收年增、最新申報損益、估值、股利及來源時間；缺最新營收、申報損益、至少四期可比較損益、估值或股利時列入 missing。即使快照完整，狀態仍明確是「基本面資料已保存；長期投資模型尚未驗證」，不提供 6–12 個月目標價。
- `market/services/holding_analysis.py:55-132` 的 `_short_term()` 是近 1–5 日描述規則：讀取最多 21 根日 K，計算近五日變化、最新量/前二十日中位數、放量跌破舊低點與簡單風險狀態；它不是長期報酬預測。
- `market/services/holding_analysis.py:195-253` 的 `_dip_buy()` 使用最近最多 60 根日 K 的回檔和止穩規則，並附估值與損益文字；「符合觀察條件」不等於低估、買進訊號或將反彈。
- `market/services/holding_analysis.py:256-268` 將上述三段合成持有 API payload；目前 API 是讀取已保存資料，不因請求呼叫外部來源。

## 主要風險／未驗證項目

1. 將當前財報或估值快照配到過去日期會引入前視偏誤；現有 fetched_at 無法支持 6/12 個月 PIT 重播。
2. 缺少同一財務期的初次發布、重編與更正版本，因此無法確定歷史訊號當時可見的數值。
3. 目前日 K 為未調整且覆蓋約 25 檔，不能充分計算含股利、除權息、下市與可交易限制的長期總報酬。
4. 尚無 6/12 月固定標籤、預先註冊的特徵、時間序列訓練/測試切分、存活偏差處理或成本後 OOS 報告。

## 解除阻塞條件

- 取得合法的歷史財報版本及正式發布時間／系統首次取得時間；保留重編版本，不以目前快照覆蓋舊值。
- 建立涵蓋下市公司與公司行動的 PIT 歷史證券母體、調整總報酬與不可成交標記。
- 預先固定 6/12 個月標籤、基準、成本、再平衡、缺值與存活偏差規則；按時間切分並與簡單基準比較。
- 只有樣本外結果、風險與穩定性通過事前門檻，才研究發佈長期建議；否則維持描述性資料摘要。

## 官方資料候選（尚未回補）

政府資料開放平臺列有上市及上櫃月營收彙總資料集，均有資料年月、公司代號與出表日期，metadata 顯示免費並採政府資料開放授權條款第 1 版：[上市月營收](https://data.gov.tw/dataset/18420)、[上櫃月營收](https://data.gov.tw/dataset/56510)、[授權條款](https://data.gov.tw/about/doc?chapter=14&doc=5)。這些欄位值得用於建立「公告已公開」日期；但資料集 metadata 未證明歷史資源保留原始申報版本與更正鏈，且上市資料集更新頻率標為每年、上櫃為每月。因此仍須先驗證歷史版本與資料期覆蓋，不能直接視為可用的 PIT 歷史財報。

本輪網頁讀取工具對 data.gov.tw 列出的上市月營收 CSV 只取得逾時結果，未取得可檢驗的資料列；這是工具出口的讀取結果，不足以判定資料來源故障或不可匿名下載。尚未在網站專案或資料庫中接入此來源。

## 修改與驗證

本階段沒有更動 `holding_analysis.py`、API/UI 或 MySQL。此報告根據現有程式與 2026-11-19 唯讀快照；未宣稱已完成長期回測或預測。


## 2026-11-23 10:31 P5長期研究作業接線

沿用既有long features/labels/Ridge，新增有界dry-run、train、evaluate分離管理命令；原門檻/126-252日契約、purging/embargo不變，manifest/索引身份/環境綁定及重跑不fit已驗證。Composite action adapter接入長期特徵與audit，避免coverage無事件。真實2330 v2候選1筆仍blocked，126/252成熟label0，四入口fit0/登錄0；來源及registry SHA未變。13HTTP200/Fugle保留，正式MySQL唯讀1/29表不變。最終雙Python各1033 passed、52 skipped、10 warnings。詳見docs/v3/V3_LONG_TRAINING_ORCHESTRATION_REPORT.md及work/v3-long-training-orchestration-evidence.json。使用者確認先只做2330、觀察室已找到；前端未再改，未擴股。P5真實資料BLOCKED_DATA/整體Goal IN_PROGRESS，並非短期fit退回0。
