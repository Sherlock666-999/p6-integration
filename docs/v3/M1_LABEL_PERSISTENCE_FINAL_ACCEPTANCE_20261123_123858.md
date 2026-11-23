# 2330 M1 標籤持久層最終驗收

實際彙整時間：2026-11-23T12:38:58.800486+08:00（台北）。本報告為最新檢查點，保留所有先前報告與失敗日誌。

**階段：M1_LABEL_PERSISTENCE_VERIFIED。不是 M1_MODEL_READY。**
所有模型維持 research_only、servable=false。本輪沒有啟動真實訓練、修改 Guard／allowlist 或 Windows 排程。

## A. 根因及已完成修復

1. 過去本機快取的行 SHA 不能證明原始 HTTP 來源或當時可得時間。新增離線原始收據驗證，核對 body SHA、來源 URL／版本、取得時間、完成 K 線與訊號截止；正式快照入口強制驗證。原 15,951 根舊分鐘資料在 11/23 10:30 合格 0 根，未倒填任何時間。
2. 全域內容去重曾使 A→撤回→相同 A 無法恢復。現在區分 evidence_key 與連鎖 observation_key，保留前一版本及恢復原因；恢復建立新版本，相同恢復 A 再跑新增 0、重算 0。
3. 快速重跑曾只驗證現金收據，未重新核對 PIT 原始收據。已修復為兩者皆驗證，缺失／SHA 不符立即阻擋；本機快取 SHA 不得替代認證。
4. 每日價格與交易限制來源原先缺少共同綁定，已將兩者 payload 納入版本依據。零成交的 09:00 K 線不得作為有效開盤錨點。
5. 新增獨立 M1 追加式標籤 archive、修訂／撤回與 as-of 查詢，明確區分「沒有真實訊號的稽核」與「觀測訊號的實際標籤」。

## B. 修改檔案與契約

新增：research_intraday_lineage.py、research_intraday_observations.py、research_intraday_dataset.py，皆位於 market/services；新增 build_intraday_cash_dataset 管理命令，以及 tests/intraday_receipt_helpers.py、tests/test_research_intraday_observations.py。
修改：research_intraday_inputs.py、research_intraday_labels.py、research_intraday_settlement.py、build_intraday_research_inputs 與 audit_intraday_cash_readiness 管理命令，以及對應 inputs／labels 測試。
本輪最後驗收只增補成熟獨立性與恢復冪等斷言，未再次修改金融計算規則。完整檔案 SHA 見機器證據。

M1 現金契約仍為 intraday-absolute-net-return-raw-cash-v1；入場部分日為 day1，3／5 日出場、13:30 終場收據、股數、最低費、日期有效費稅、價格級距與 shareholder_path 保留。未改日線 v2、C0/C1 產物或既有歷史結果。
bar_completed_at 對應已保存的 bar_end_at；first_seen_at、available_at、signal_at 與原始 source_id／版本／SHA 均需核對。實際回補時間不等於歷史可得時間。
持久層具 ready／pending／blocked／unfilled 及合併缺漏狀態、label_available_at、實際 computed_at、假設成交與未知狀態。沒有券商成交證據不宣稱實際成交。

## C. 驗收及實際結果

| 執行環境 | 完整 pytest | Django check | 命令退出碼 |
|---|---|---|---|
| Python 3.10.11／Django 5.2.18 | 1094 passed、52 skipped、10 warnings；202.93 秒 | 0 issues | pytest=0、check=0 |
| Python 3.12.14／Django 5.2.18 | 1094 passed、52 skipped、10 warnings；196.80 秒 | 0 issues | pytest=0、check=0 |

最終針對性測試 36 passed（23.59 秒）。原 35 項後新增成熟但缺收據的獨立阻塞案例。
52 skipped 均為必須顯式啟用的拋棄式 MySQL 整合測試；本輪未拿正式 MySQL 執行寫入測試。10 warnings 為既有 CheckConstraint.check 棄用提示。
完整記錄：work/v3-m1-label-verified-full-310.log、full-312.log（後者同一前綴）、check-310.log、check-312.log；針對性 work/v3-m1-final-acceptance-target.log。

實際使用既有 work/v3-qa-env/Scripts/python.exe 與 work/v3-qa312-env/Scripts/python.exe 執行完整 `-m pytest`，並以各環境 `manage.py check` 檢查。隔離 QA 封鎖外部資料連線、清除行情憑證、DB 指向不可用隔離埠，未啟用 MySQL 寫入整合測試；沒有放寬預期答案。

| 驗收情境 | 已執行斷言／結果 |
|---|---|
| 未成熟與缺資料獨立 | 日期轉 mature 後仍為 blocked_data；缺 entry／exit 原始收據、label_available_at=null、標籤 null、可用樣本 0 |
| A→撤回→A 的 as-of | 三版本；撤回前可用 1、撤回時 0、恢復後 1；恢復保留撤回 predecessor；後續同 A 新增 0、重算 0，總版本仍 3 |
| 原始收據缺失／SHA 不符 | 原始 body 被移除或修改即 fail closed；本機行 SHA 不能替代；訊號後取得的收據不可用 |
| 相同輸入重跑 | 實際 3／5 日皆新增 0、calculation_performed=false，原觀測時間及版本不變 |
| 隔離端到端 | 合成原始收據→PIT 快照→訊號→成熟 3／5 日現金標籤→追加保存→重建樣本→評估計算，全在 pytest 暫存路徑 |

端到端評估使用明示 p=0.5 的測試替身驗證評估接線，並非 fit、真實預測或市場績效。負報酬案例保留。早期 `work/v3-m1-persistence-lineage.log` 的 1 failed／30 passed 為快取未核對 PIT 收據問題，修復後重跑通過，原失敗日誌未刪。

## D. 真實研究計數（2330，與 fixture 分開）

| 項目 | 3 日 | 5 日 |
|---|---:|---:|
| 稽核紀錄 | 1 | 1 |
| 真實合格 PIT 快照 | 0 | 0 |
| 真實觀測 M1 訊號 | 0 | 0 |
| 合格成熟標籤 | 0 | 0 |
| 可訓練樣本 | 0 | 0 |
| 本輪真實 fit 次數 | 0 | 0 |

兩個期限稽核共 2 筆，不是 2 筆真實預測。首次計算台北約 12:25:40，均為 pending_maturity_and_missing_inputs／readiness_audit_without_observed_signal。原始取得時間未回填。
研究檔：work/v3-intraday-cash-observations.sqlite3；實際首跑與重跑日誌 work/v3-m1-persistence-actual-first.log、actual-repeat.log（同一前綴）。兩期限 dataset 均 blocked_data，eligible_examples=0。
新 dataset 介面只提供驗證過的 M1 範例，不宣稱已完成 M1 訓練器、固定時間切分或模型發布。
日線 C0/C1 四個已選研究 runtime 保留；目前真實前瞻預測 0、成熟匹配 0、metrics=null。不得將過去已曝光的 2026 年資料當新盲測。

## E. 安全與實站確認

正式 MySQL 原生 session_transaction_read_only=1；29 張表筆數與既有基線一致。本輪只查詢唯讀狀態／聚合筆數，無 migration、回補或資料寫入。此證明不等於逐欄位／全資料庫位元比對。
25 個原有研究 SQLite archive SHA／大小完全一致（包括既有 registry）；新增 M1 稽核檔是本輪明確允許的新隔離研究檔，未覆寫舊檔。持續變動的共享配額 ledger 不納入 archive 位元一致性承諾，但其 policy／seed 保持原值。
報價／Guard／UI／ops 原始碼 SHA 相同；9 個既有 Windows 任務 XML SHA 相同、變更 0。沒有再次執行已通過的 Guard 探測，只重核其原始碼 SHA。
共享限制仍為 45/min、間隔 2 秒及既有租約／冷卻，不重設配額。

實站 http://127.0.0.1:8125/ 的 healthz、readyz、M1 API 與 2330 即時報價 API 均 HTTP 200。12:30:55 台北實測 FugleRestProvider／realtime／2330／2045.00，交易日期 2026-11-23，來源與回應一致；market_state=unknown，不推測。M1 仍 research_only、p_win=null。此為當時報價，非目前價格保證；本輪沒有宣稱新增視覺驗收。
證據：work/v3-intraday-label-live-20261123T043055.json。正常報價 GET 沿用原共享控制，不等於有權請求新分鐘端點。

## F. 阻塞與下一個最小步驟

仍為 BLOCKED_SOURCE_PERMISSION：`intraday/candles/2330` 不在既有允許範圍；Guard／allowlist 原封不動。既有 Guard 證據外連 0、配額預約 0；本輪沒有重試分鐘來源。
缺少訊號前真實取得的原始分鐘收據、合格暖機／快照、入出場收據、完整交易限制及公司行動證據；僅等待日期成熟不能解除。
最小來源變更提案已保存 work/v3-m1-source-permission-proposal-20261123.json（approved=false、executed=false）：只處理 2330，最多一次當日分鐘及一次前十官方交易日歷史暖機請求，共用原限流，不改帳號／配額／冷卻；需先確認帳號端點授權及研究保存用途。403 可能觸發共享冷卻並短暫影響報價，因此須另行批准，不能自行探測。
公開文件說明資料介面及計量，不等於本帳號已獲研究保存／公開分發權限：參考 [分鐘介面](https://developer.fugle.tw/docs/data/http-api/intraday/candles/)、[歷史介面](https://developer.fugle.tw/docs/data/http-api/historical/candles/)、[資料使用說明](https://developer.fugle.tw/docs/data/intro/)。分鐘普通交易量與每日股數單位分開驗證，未宣稱帳號已具備分鐘權限。
11/24 為下一個既定觀測日，尚未發生自然執行，標記 PENDING_OBSERVATION；未批准則 BLOCKED_SOURCE_PERMISSION，絕不用事後補抓偽裝。未註冊 M1 Windows 工作。
下一步只需先核准最小來源範圍並確認用途，之後在有效交易日於 10:30 前真實收集、完成快照，再等待標籤成熟。未獲批准前保持 blocked，不訓練、不發布正式推薦。

回退方式：停止使用新增 M1 研究命令即可；保留追加式稽核、原始證據及舊 registry，不需回復正式 DB 或網站。總 Goal 仍 IN_PROGRESS。

機器證據：work/v3-m1-label-persistence-verified-20261123_123858.json；各來源碼與日誌 SHA 皆列於其中。
