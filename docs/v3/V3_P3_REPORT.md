# V3.0 P3 隔日買入區間研究報告

## 2026-11-20 後續：條件效用與等待

已補同股／波動區間的條件假設成交頻率、淨收益及下行界限，以凍結風險效用選價，並完成模型重現及登錄。1,859 列訓練、1,837 列較晚訊號全等待；沒有交易優勢可發布。詳見 V3_LIMIT_SELECTION_PROTOCOL.md／V3_LIMIT_SELECTION_REPORT.md。這補上先前列為未實作的研究選價工程，未補足 PIT、真實執行或封存 holdout。全套 385 passed。

## 2026-11-20 新增共同候選比較

已新增可執行 backtest_limit_order_model，保留舊 ATR，同成本、同 1,837 筆比較開盤、新 ATR、固定折價與訓練低價分位數。精確觸價不推定成交，限制資料不足時嚴格模式不產生全期收益。假設情境全部平均負報酬。完整結果與限制見 V3_LIMIT_ORDER_COMPARISON_REPORT.md；全套 373 passed、51 skipped、10 warnings。P3 尚缺條件成交模型、效用選價及實際執行證據，不宣稱最優買點。

更新日期：2026-11-19（Asia/Taipei）  
狀態：RESEARCH_ONLY；未升級產品預測

## 資料及規則

唯讀命令：python manage.py research_next_day_range

使用本機 MySQL 8.4.11 已保存 FugleHistoricalProvider 未調整日 K，25 檔普通股，267 個觀察交易日，資料日期 2025-10-14 至 2026-11-19。以觀察交易日序列 70% 位置 2026-07-23 作為全股票共同樣本外切點。訓練樣本的下一日標籤須在切點前成熟；切點前尚未成熟的隔日列留空。固定規則不調參。

沿用既有 next-session-zone-v1：14 日 ATR；區間上緣為前收、下緣為前收減半 ATR 並向下量化至合法 tick。次日開低於區間時，不視為成交；開在區間內以開盤價估算，開在上方後低點穿越上緣時以區間上緣估算。回報扣標準比例交易成本估計。觸及與 plausible fill 分開統計。

## 樣本外結果

| 指標 | 結果 |
|---|---:|
| OOS 計畫數 | 1,837 |
| 觸及區間 | 1,510（82.20%；10-session block 95%：78.22%–84.98%） |
| OHLC plausible fill | 1,427（每個計畫 77.68%；95%：73.31%–80.84%） |
| plausible fill / 觸及 | 94.50% |
| 成本後平均報酬（plausible fill） | -0.804%（95%：-0.969% 至 -0.486%） |
| 平均最大不利幅度 | -1.684%（95%：-1.844% 至 -1.309%） |
| 最差單筆最大不利幅度 | -10.00% |
| 有 OOS 列股票 | 25/25；每檔至少 30 列 |

各檔 OOS 期間起點為共同 2026-07-23；終點依各檔歷史列最後日期介於 2026-10-12 至 2026-11-18，部分股票資料較早結束。每檔細節見 work/v3_p3_research_20261119_r2.json。

信賴區間以 10 個連續 signal session 為移動區塊，日期內保留全部股票資料，500 次 bootstrap。這只反映此資料集內的抽樣變動，沒有涵蓋供應商修訂、全市場選樣偏差或交易執行不確定性。

## 解讀與界線

區間觸及頻率不代表獲利機率。OHLC 推得的 plausible fill 不是保證成交：未觀察委託簿排隊、同價成交量、漲跌停鎖單、訂單大小、價差及滑價。成本估計未含券商折扣/最低費與費用捨入；未調整日 K 可能含公司行動跳空，也沒有逐列 available_at。

此結果不支持將 next-session-zone-v1 描述為已驗證的獲利策略。現有產品 API/頁面沒有改成 V3 預測，也沒有把研究回放的 OOS 值顯示為使用者建議。

## 實作與測試

- 新增唯讀命令 market/management/commands/research_next_day_range.py。
- 抽出 market/services/next_day_range_model.py 的 build_range_samples，加入共用 OOS cutoff；預設舊有 70/30 行為保留。
- 新增加權彙總與 10-session moving block bootstrap：market/services/next_day_range_research.py。
- focused 測試 10 passed，涵蓋既有規則、觸及/成交區分、共用切點成熟標籤、統計彙總與區塊 bootstrap。
- 未呼叫供應商，未寫資料庫，未執行 migration。
