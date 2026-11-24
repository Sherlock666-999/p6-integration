# M1：TWSE 2330 分鐘資料最小解鎖方案（2026-11-24）

> **狀態：PLAN / NOT AUTHORIZED / NO NETWORK CALLS / NO MODEL FIT。**
> 本文件是 PR 審查契約，**不授權立即呼叫任何新端點**，也不修改現有共用配額帳本、Guard、正式 MySQL、排程或模型發布旗標。

## 要解決的問題

- 已有 `market/providers/minute_candles.py::FugleMinuteCandleProvider`，實作 `GET /marketdata/v1.0/stock/intraday/candles/2330?timeframe=1&sort=asc` 和歷史 `/historical/candles/2330?timeframe=1`。
- 現行 `market/providers/fugle_http.py::_controlled_open` 只容許 `intraday/quote` 和 `historical/candles` 路徑；`intraday/candles` 在HTTP前會遭 `SHARED_CONTROL_ENDPOINT_NOT_ALLOWED` 拒絕。**此事不能當成Fugle帳號的403權限證據。**
- `market/services/fugle_readonly_control.py::reserve` 僅接受 `quote`／`daily`；不能在未有分離的授權與計量證據時，將1分鐘K線請求靜默記成daily scope。
- 先前2330的15,951根歷史分鐘快取，在2026-11-23約10:37才取得；缺原始綁定收據，不能倒填為10:30的PIT資料，也不能納入M1真實訓練。

## 官方文件／授權核對（人工核准閘）

- 股票盤中分鐘K：<https://developer.fugle.tw/docs/data/http-api/intraday/candles/>
- 股票歷史分鐘K：<https://developer.fugle.tw/docs/data/http-api/historical/candles/>
- 行情方案權限：<https://developer.fugle.tw/docs/pricing/>
- 接線前由操作者**在Fugle帳號的官方方案／權限頁或客服核實**：該API金鑰確實可用之精確路徑、1分K週期、查詢頻率、私人研究保存原始回應及後續使用條件。**不把另一個已成功端點或股利403推定成分鐘端點的許可／拒絕。**
- 若授權未知：紀錄 `BLOCKED_SOURCE_PERMISSION`；**0新分鐘網路請求、0配額預約、0Guard變更**。
- 若需付費或額外授權：向使用者提供費用／方案差異，不自行購買、不更換帳號或繞過403。

## 最小技術改動（待授權後才做；本PR不實作）

1. **來源範圍**：先限TWSE 2330普通股、`timeframe=1`、核准的固定Fugle HTTPS主機與端點；沒有任意URL、批量代碼或付費端點擴張。
2. **共用Guard與配額**：在明確版本化的核准策略中區分 `minute` 和 `quote/daily` 的意圖；完整沿用持久跨程序lease、既有backoff、429 Retry-After、原配額窗口與不可自動重設帳本的規則。先寫阻擋／quota／併發測試，再審核政策變更。
3. **原始收據先於解析**：永久保留授權許可的原始HTTP body位元內容（僅限本機私有研究庫）及SHA-256、原URL與參數、status、`received_at`、`first_seen_at`、`available_at`、交易日期、股票市場及來源版本。**未核准留存的內容不得保存**；若保存不允許，須重新設計來源契約，不可偽造收據。私有原件及API key不得提交GitHub。
4. **PIT與K線完成**：以實際可得時間為準，僅接受`bar_start+1分鐘<=received_at`且已完成的1分K，校驗TWSE／2330、交易日、排序、價量及價格級距；收盤13:30等特殊根另按來源契約審核，不能以訊號前未完成K造特徵。
5. **研究快照**：先驗證`original_minute_receipt_proofs`並持久化一份真實當日M1特徵、訊號時間及相應原始SHA。收到較晚資料不得倒填。重跑新增0；來源撤回／修訂使資格失效，保留稽核版本。
6. **訓練**：先只做`PIT_SNAPSHOT_VERIFIED`；成熟的3/5日exact-cash標籤未足量、費稅契約與凍結plan未完成前，`fit_calls=0`、`servable=false`、無正式推薦。M1和既有日線C0/C1分開。

## 本機Codex交付的首輪「0外連」預檢

- 核對現有分鐘來源Guard允許集合、整個request query及scope計量路徑、資料保存條款與私有receipt contract，不用任何正式憑證。
- 在隔離fixture證明：未授權 `intraday/candles/2330` 請求，網路0、reserve0、source archive0；隨意symbol／`timeframe`／host／重導向皆被拒。
- 產生端點×套餐×保存權限矩陣、最小程式差異清單、必要本機配置項（**預設拒絕**），先提PR再由使用者核准任何真實請求。
- 以隔離回應模擬原始收據SHA、完成1分鐘K、跨股票／跨來源拒絕、撤回恢復、重跑冪等、429與403不重試；不可使用測試fixture冒充真實合格資料。
- 只讀檢查8125與正式MySQL，勿改Windows任務、read-only模式或正式模型。

## 真實驗收門檻（核准、低配額、小窗口）

1. **授權可查**：核准端點、方案及研究留存方式有書面／官方證據；若真實API回401／403立即停止，保留非機密診斷，不重試或換路。
2. **單次限定查核**：在操作者確認後，僅2330單次最小合法請求；有共用ledger配額，回應有原始收據、正確market/symbol/timeframe與日期；若429遵守Retry-After。
3. **PIT正確**：只有完成、實際訊號前可得的分鐘K進入特徵；舊快取不冒充當時已知。
4. **可重現**：相同來源與訊號時間重跑寫入0；修訂／撤回必須更新可用資格，舊證據不可繼續當新證據。
5. **財務與模型隔離**：正式MySQL唯讀、原C0/C1版本不變、M1真實fit0直到合法成熟標籤達門檻，正式API維持`research_only=true`／`servable=false`。
6. **無本機權限也能安全回退**：未知條款／錯誤來源／不相符SHA時保持`BLOCKED_SOURCE_PERMISSION`或`BLOCKED_RECEIPT`，並保存可讀的阻塞原因。

## 分工及Git規則

- ChatGPT：GitHub契約、差異與PR安全審查，保留既有UI與發布閘門。
- 本機Codex：官方授權／完整帳戶權限查核（只看範圍，不匯出金鑰）、本機隔離測試、核准後的小窗口取得及原始收據實測。
- 禁止同時更動相同分支；不改main、不Force push、不重置共享配額帳本。此規格PR不包含任何操作中的憑證、資料或已授權聲明。

> 註：單次可取到分鐘K **不代表M1已可學習**；完整的1分鐘事前輸入、成熟3/5日標籤、已凍結計畫及前瞻比較是不同驗收關卡。
