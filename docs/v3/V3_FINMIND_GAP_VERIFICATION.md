# 最小來源查核、歷史頁面與首次訓練缺口

更新：下文 absolute 段落保留 03:15 初始審查狀態；03:30 後已新增獨立版本的純核算與唯讀來源 adapter，四個真實窗口仍 blocked，沒有啟用新目標訓練或改寫原契約，詳見 [absolute 實作報告](V3_ABSOLUTE_TARGET_REPORT.md)。P6 新四工作亦已註冊及實跑，最新總狀態見 [十二項交付](V3_MINIMAL_UNLOCK_STATUS.md)。

日期：2026-11-22，Asia/Taipei。依使用者最新「達到需求即停止搜尋」指令，沒有展開 TEJ／FinLab／CMoney 等平台比較，沒有購買或註冊方案。

## FinMind：兩筆真正的免費查詢

已讀取官方資料清單、技術面／基本面欄位、方案、使用條款與資料授權。專案 .env／子程序環境沒有 FinMind 憑證（只查是否設定，未列值）。採免費匿名、本機非商業研究查核，沒有接入 8125 對外資料展示或鏡像 API。

| 實際資料集／條件 | HTTP／API status | 結果 | 可解除的缺口 |
|---|---|---|---|
| TaiwanStockDividendResult，2330，2025-03-01～03-31 | 200／200 | 1 列，2025-03-18，代碼／期間相符 | 提供一則真實歷史除息結果的原始收據，尚未認證完整公司行動 |
| 同資料集，6488，同期間 | 200／200 | 0 列 | 只表示該查詢回空，不認證沒有減資／分割／停牌或其他行動 |

兩次共用既有研究 lease／reserve／job journal 與冷卻；各一次、無重試、未用 token。保留 endpoint、查詢參數、requested_at／received_at／first_seen／available、body SHA、欄位與實際期間。dataset_version 與 source_published_at 未提供則為 null，沒有用事件日期充當取得時間。

查核時間為台北 03:08:47／03:08:50，原始 vendor body 只留私有 work，不隨審查副本散布。實際新增為 **1 列 2025 年事件收據**，不是新增股票日 K、已確認 action ledger 或訓練標籤。

[官方方案](https://finmind.github.io/Pricing/) 與 [技術面文件](https://finmind.github.io/tutor/TaiwanMarket/Technical/) 將 TaiwanStockPriceLimit、TaiwanStockSuspended 列為 Backer／Sponsor 權限；本專案無該憑證，**沒有呼叫付費端點**，狀態為 BLOCKED_ENTITLEMENT，而非捏造一次 403 驗收。Price／TotalReturnIndex 已有既存來源，這次未重複下載；沒有為湊來源數量而測全部清單。

[FinMind 授權說明](https://finmind.github.io/Disclaimer/) 與 [商業用途說明](https://finmind.github.io/CommercialUse/) 限制資料再散布及產品使用；本次免費私有查核不能當作將來公開／商業網站的授權。資料留存只限本次私人研究證據，沒有宣稱可無限制再提供第三方原始資料。

## 精度與發布時間：不急於改成可訓練資料

另查 [台積電原始董事會公告](https://pr.tsmc.com/english/news/3186)，頁面列 2024-11-12 發布，預定 2025-03-18 除息。它能支持「當時公司已公布該計畫」的日期線索，但不是本系統當時已收到的紀錄，也沒有提供本次下載版本在當時完全相同的獨立保全證明。

公告顯示的每股金額與 vendor 結果小數精度不同。可能涉及最終實發調整、顯示精度或修訂，**目前待驗證，不直接判成來源錯誤，也不將兩者擅自四捨五入成相同。** 需核對最終除息計算／實發口徑，未把該列匯成合格 CorporateAction 或完整 coverage。

| 類別 | 當前證據 |
|---|---|
| A：當時真正觀測保存 | 新的 2026 年官方同步／研究證據沿用實際 receipt；沒有 2025 年本系統事前觀測 |
| B：事後取得但歷史發布可證明 | 上述原始公告有日期線索；內容版本／時間精度與重建資料契約仍待審查，未放入特徵 |
| C：事後結果核算資料 | Fugle 原始歷史股價／含息端點、FinMind 除息結果收據可作候選；完整核算仍欠來源與一致性條件 |
| D：歷史可得時間不明 | 新取得的歷史價格不能因此成為原交易日 PIT 特徵；不回填 first_seen／available |

## 使用者指定的四個官方歷史頁面

| 頁面 | 實際檢查結果 | 不能宣稱的內容 |
|---|---|---|
| [TWSE 歷史暫停交易](https://www.twse.com.tw/zh/trading/historical/twtawu.html) | 正常可讀，含日期期間／代碼表單，標示自 2011-10-03 提供 | 表單送出未完成，不宣稱已查到 2025 年指定股票的結果 |
| [TWSE 歷史除權息](https://www.twse.com.tw/zh/announcement/ex-right/twt49u.html) | 正常可讀，含起訖日期，標示自 2003-05-05 提供 | 沒有因此推定特定歷史查詢／完整行動／自動下載授權均已通過 |
| [TPEx 歷史停復牌](https://www.tpex.org.tw/zh-tw/announce/market/halt/historical.html) | 本輪 web 查核環境回 403 | 不是官方沒有 2025 年資料的證據；沒有更換客戶端繞過 |
| [TPEx 除權息](https://www.tpex.org.tw/zh-tw/announce/market/ex/cal.html) | 同環境回 403 | 沒有解 CAPTCHA、切換路徑或重複打站 |

TWSE 的 UI 起始年份早於 2025，與本輪 OpenAPI 僅近期回應是兩回事。已讀 [TWSE 條款](https://www.twse.com.tw/zh/terms/use.html)：自動下載及政府開放資料例外須另核對，沒有把可讀歷史表單當無限自動採集授權。

嘗試正常瀏覽器查核時，browser tool 缺 @oai/cua/tinyskyAlt、computer-use runtime 缺 @oai/sky，均屬工具執行環境問題，**不是網站查詢失敗、無資料或授權否定**。沒有安裝替代工具或使用未授權後端批次抓取。具體指定股票／期間表單查詢狀態為 BLOCKED_TOOLING，整合與訓練用途授權為待核實。

## 精確缺口與停止搜尋判斷

股票研究庫仍為 8,250 根、1,969 檔、2025-03-03～2026-11-20，不能將起訖當連續逐股覆蓋。兩檔 2025-03-03～03-31 各 21 根可供部分事後計算；其原訊號 PIT 合格數仍 0。

| 項目 | 分類與現況 |
|---|---|
| 歷史 OHLC／21 日暖機 | 有部分實際資料；每個訊號須逐窗核對，未有合格原時點特徵 archive |
| 3／5 日成熟結果 | 固定小窗口價格成熟，但缺完整核算資料，不產生標籤 |
| 公司行動 | 新增一列 FinMind 原始事件收據；完整 coverage、減資／分割等及最終現金精度未通 |
| 停復牌／處置 | OpenAPI 實際範圍不補 2025；歷史 UI 未完成，FinMind 相應端點需額外權限 |
| 當日漲跌停／成交條件 | 僅有 6488 11/23 的 provisional 下一日上下限，tradable=null；2025 必要證據仍缺 |
| 費稅／滑價 | 現有版本化 Decimal 核心保留；未將 coverage 診斷零滑價情境冒稱真實成交成本 |
| 市場基準 | 真實 IR0001 03/04 開收盤 1 日，期末及 TPEx 可比基準仍缺 |
| 來源時鐘／版本 | 新收據真實 2026 年取得；缺 2025 特徵可得證據，不倒填 |

3 日與 5 日 ready／pending／blocked 已保存標籤均 0／0／0，首次精確目標真實合格樣本各 0；沒有首次訓練或獨立 OOS。這些是缺 archive 的 0，並非宣稱所有待核窗口都沒有阻塞。若只用兩股、每日各一筆，原 100 筆訓練至少需 50 個訓練日，30 筆校準至少需 15 日，再另留 purge 與獨立 OOS；單一月份也不會自動滿足樣本門檻。

目前**未達成功停止搜尋條件**，但已達幾個來源的受阻停止條件：付費權限、403／工具缺件、尚無可證實原時點的資料。不在同一限制上無效重試，也沒有擴大平台名單；先完成不依賴此缺口的 P6 作業入口，實際結果見 V3_P6_MAINTENANCE_REPORT.md。

## absolute_net_return 契約審查

確認 research_total_return.py 的共同路徑要求含息基準端點，故現有 short-total-return-raw-cash-v2 的絕對淨報酬也被基準缺漏阻擋。可新增獨立 absolute 契約，讓完整股票現金流不依賴市場基準，超額報酬則維持原目標；兩者應有不同 label／target／dataset／model 版本，不能混訓。

新契約仍須完整股票價格、交易限制、公司行動與費稅，且講清楚股息採除息日權益、實付日期與個人稅未建模等口徑。**只拆除基準依賴，並不能解除目前 PIT／成交／公司行動缺口。** 本輪完成依賴審查，尚未實作新版本或改寫舊目標；下一步可在測試比較下新增純 absolute 版本，不宣稱首次訓練已因此完成。
