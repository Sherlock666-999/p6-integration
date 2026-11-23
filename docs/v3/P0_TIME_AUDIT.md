# P0 時間與可得性稽核

更新日期：2026-11-19（Asia/Taipei）

| 項目 | 原實作風險 | 修正/證據 | 未解限制 |
|---|---|---|---|
| 分鐘 K 完成時間 | 若以 bar start/日期識別，訊號可能讀到形成中的 K | MinuteBar.completed_at = started_at + 1 minute；minute_bar_completed_by 要求 bar 已完成且 fetched_at 不早於完成時刻；回測 cutoff 排除 signal_at 之後才完成的 K | 舊 MinuteCandle 無逐列 first_seen_at；歷史來源可能回補修訂 |
| 訊號與成交 | 同根 K 可能同時作訊號和成交 | signal_at 固定；進場為 signal 後第一根正成交量 K，且 K 的開始時間晚於 signal | 仍需明確盤中成交價/漲跌停/不可成交處理 |
| 零成交量 | 無成交資料可能被當有效樣本 | classifier 與回測排除 volume <= 0 | provider 對成交量單位/修訂的完整歷史尚待驗證 |
| 日期/標的對齊 | 混入非交易日或未來 session | 驗證單一台北交易日、歷史 session 順序及唯一性 | MinuteBar 計算介面未有 instrument id；需維持上層依標的逐組呼叫 |
| 交易成本 | 舊回測 gross return | 新增 Decimal 比例估算，版本 tw-stock-standard-rate-v1 | 不含券商折扣/最低費、捨入、滑價、spread、impact |
| 舊策略對照 | v1 摘要曾被當有效保留段 | 保留舊紀錄與 ZIP 靜態程式基線 | 無獨立可執行 v1 對照器；無同資料前後重播 |

P0 狀態：RESEARCH_ONLY。程式修正與隔離測試通過不等於策略績效成立。詳見 ../P0_COMPLETION_REPORT.md。


## 2026-11-23 12:38:58 台北｜M1 持久層最終驗收（最新檢查點）

狀態 **M1_LABEL_PERSISTENCE_VERIFIED**，**不是 M1_MODEL_READY**。本段為最新狀態，先前數字保留作歷史檢查點。
Python 3.10／3.12 完整回歸各 1094 passed、52 skipped、10 warnings；兩邊 Django check 0 issues、退出碼皆 0；針對性 36 passed。
3／5 日各 1 筆稽核、真實 PIT 快照 0、合格標籤 0、可訓練樣本 0、本輪 fit 0；重跑新增 0／重算 0。
成熟與缺證據獨立、A→撤回→A 恢復及冪等、原始 HTTP SHA 不可由快取 SHA 替代均已通過隔離測試；不代表真實交易績效。
正式 MySQL session read_only=1、29 表筆數不變；25 原 archive／registry SHA 不變，9 任務 XML 不變；Guard／allowlist／配額政策未改。
8125 Fugle 真實報價 HTTP200；M1 仍 research_only、servable=false。來源權限 BLOCKED_SOURCE_PERMISSION；下一自然觀測 PENDING_OBSERVATION，不訓練、不註冊排程。
完整驗收：docs/v3/M1_LABEL_PERSISTENCE_FINAL_ACCEPTANCE_20261123_123858.md；機器證據：work/v3-m1-label-persistence-verified-20261123_123858.json。總 Goal 維持 IN_PROGRESS。
