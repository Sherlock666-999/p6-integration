# V3 真實資料解阻與 P6 本輪交付

日期：2026-11-22，Asia/Taipei。網站：<http://127.0.0.1:8125/>。整體仍為 **IN_PROGRESS／RESEARCH_ONLY**，首次精確現金目標訓練尚未完成。

## 1. 實際驗證來源

重用研究庫、Fugle 歷史快取與官方來源。當日已有兩次真實 Fugle 歷史日 K 請求、一次 IR0001 分鐘端點成功、一次股利 403；沒有繞過冷卻或再測同一付費限制。TWSE／TPEx 停復牌 OpenAPI 各一次 HTTP 200。最新依使用者指定優先順序，只追加 FinMind DividendResult 的兩檔小窗口查詢，並查核四個官方歷史頁面與授權文件。

來源、條件、收據與用途分級詳見 [最小來源查核](V3_FINMIND_GAP_VERIFICATION.md)、[官方交易限制](V3_OFFICIAL_TRADING_CONSTRAINTS_REPORT.md)、[Fugle 含息端點](V3_FUGLE_TOTAL_RETURN_EVIDENCE_REPORT.md)。沒有擴大測試 TEJ、FinLab、CMoney。

## 2. 成功及受限

- Fugle：2330／6488 各 21 根 2025 年 3 月日 K；IR0001 2025-03-04 共 271 根指數分鐘資料。股利權限實際回 403，資本變更端點沒有接著呼叫。
- TWSE／TPEx 停復牌 OpenAPI：成功，但本次回應不是完整 2025 年歷史證據。
- TPEx 6488 下一交易日上下限：1 筆 provisional，對應 2026-11-23，tradable=null，不是 2025 限制或保證可成交。
- FinMind：2330／6488，2025-03-01～03-31，兩次 HTTP/API 200，分別 1／0 列除息結果。原始本文只留私有 work。與發行公司公告顯示精度不同，待核對最終實發口徑，未自動匯成合格公司行動。
- FinMind PriceLimit／Suspended：官方方案要求額外權限，無憑證，未呼叫付費端點。免費私有研究查核不代表對外產品授權。
- TWSE 歷史表單可讀，起始年份涵蓋 2025，但指定股票／期間送出未完成；瀏覽器與原生 UI runtime 缺件。TPEx 兩歷史頁在查核環境回 403，沒有繞過。不能因此宣稱官方沒有歷史資料。

## 3. 搜尋停止判斷

**尚未達成資料充分的成功停止條件。** 已停止在付費、403、工具缺件上的無效重試，轉做可獨立完成的標籤依賴拆分與 P6。這不代表已窮盡所有合法來源；後續只針對尚缺證據查核，沒有理由擴大平台數量。

## 4. 2025 年實際增量

使用者起始參考 8,208 根，現庫 **8,250 根**；當日先前回補的 **42 根真實 2025 日 K** 已包含其中。最新 FinMind／absolute／P6 步驟新增日 K **0**，另取得 **1 列真實 2025 除息事件原始收據**，未認證為完整 action ledger。研究股價總範圍 **2025-03-03～2026-11-20，1,969 檔**，不是每檔完整連續覆蓋。

## 5. 合格 PIT 特徵

可供本次精確目標首次訓練的特徵為 **0**。2026 年收到的 2025 價格仍保留真實 receipt，不回填成原交易日已取得。事後歷史重建可以使用另有獨立發布／版本證據的 B 類資料，但目前尚無完整合格窗口。

現有嚴格 archive 的 available_at 與實際 receipt 有一致性約束；不能直接改成 2025。若未來取得 B 類證據，應另保存歷史發布依據、可用時點與取得時點，經版本化契約驗證後才進入重建特徵，不得偽裝成本系統當時事前觀測。

## 6. 3／5 日標籤數

| 期限 | 已保存 ready | 已保存 pending | 已保存 blocked | 首次精確訓練合格樣本 |
|---|---:|---:|---:|---:|
| 3 日 | 0 | 0 | 0 | 0 |
| 5 日 | 0 | 0 | 0 | 0 |

features／observed labels archive 尚未建立。另有兩檔各兩期限共 **4 個真實診斷窗口**，新 absolute adapter 均回 blocked_data；沒有冒稱已保存四筆標籤。

## 7. 首次真實訓練

**本次精確現金目標沒有執行訓練。** Logistic／Ridge 在隔離 fixtures 的接線測試不算真實研究樣本。既有 legacy P2 真實負報酬研究結果與 15 筆 registry 紀錄保留，沒有重寫或宣稱此前從未有任何研究訓練。

## 8. OOS 與成本後結果

本次無合格真實資料集，故沒有新的 OOS、勝率、Brier、LogLoss、淨報酬、回撤或校準數字。新維護工作產生的候選模型即使日後可訓練，也仍須獨立 OOS 與發布審查；訓練／校準本身不能取代獨立測試。

## 9. 最小剩餘阻礙

1. 原訊號時點 21 日特徵暖機、日曆及價格可得／版本證據。
2. 指定持有期間完整公司行動 coverage，包含最終現金與股份變動口徑。
3. 進出場可交易性、當日上下限及不可成交情境證據。
4. 可供訓練的明確歷史成本／滑價情境及足夠時間跨度；不是用診斷零滑價直接冒充實際成交。
5. 原超額目標另欠可比市場含息端點。新增 absolute 核心與唯讀 adapter 已可獨立核算股票現金流，仍不跳過前四項。新目標尚未啟用獨立 label archive／dataset／model 分派，舊排程不會混用。

解除方案依序是：核實能證明歷史時點的官方原始證據；能取得才補小窗口；無法證實則保留 BLOCKED，同時累積真正事前資料。不能靠多下載 OHLC、放寬樣本門檻或倒填時間解決。

## 10. P6 四類排程的真實驗收

| 工作 | Windows 實際配置／執行 | 真實資料與限制 |
|---|---|---|
| data_sync | 原 TWSE／TPEx 兩工作保留，18:00～19:45 檢查，次次請求仍受 journal 限流 | 既有官方研究資料及實際 receipt 保留；本輪未強制重抓。下一個自然時段未觀察 |
| predict | 原兩工作保留，20:00 與既有截止規則 | 無合格模型時不發布；歷史晚到不能冒充 20:00。下一個有效交易日的自然特徵寫入尚未驗收 |
| evaluate | 新兩工作每日 21:00，已透過工作排程器手動 Start 實跑 | TWSE 03:34:26、TPEx 03:36:00，journal 寫 no_inputs，沒有假結算 |
| retrain | 新兩工作每月 1 日 22:00，已透過排程器手動 Start 實跑 | TWSE 03:36:10、TPEx 03:36:28，journal 寫 blocked_data，實際 fit 0 |

新四工作均 Ready、LastTaskResult=0，且對得上 **4 份實際 worker log 與 4 筆新增 journal**，不是只看 exit code。原有 4 筆手動維護紀錄保留，現在 journal 共 8 筆。月工作 XML 已核對 12 個月份、每月第 1 日；下次 2026-12-01 22:00。日工作下次 2026-11-22 21:00。

**尚未觀察自然時間觸發、實際休眠補跑或新成熟標籤寫入。** StartWhenAvailable=true 是配置證據，不能冒稱休眠驗收。採使用者登入的 InteractiveToken，關閉瀏覽器可執行，登出／未登入／關機不能保證執行；沒有新增密碼、服務帳戶或更改系統時區。

新排程的來源／成本狀態明示 not_configured／null，只做受保護的先決條件檢查，不憑空選來源或費率；真實資料與來源契約未通時不自動訓練。正式來源接線與獨立 OOS 資格仍待資料關卡，不宣稱 P6 全部完成。

## 11. 原 Goal 未完成項目

首次合格精確現金訓練與獨立 OOS、已驗證的發布模型、完整長期樣本、新聞增益實證、隔日成交機率校準，以及四類排程在有效交易日自然寫入成熟證據的全鏈驗收仍未完成。現有 P3～P6 模組保留；模型維持 research_only、servable=false。

網站實際 healthz／readyz／資料覆蓋／6488 總覽／2330 行情 API 均 200。行情來源 **FugleRestProvider**、代碼 2330、provider_date=2026-11-20；週末顯示保留的真實行情，不是新成交或 Fixture。正式 MySQL native readonly=1、29 表筆數與本輪前一致，沒有 migration。

## 12. 下一優先工作與交付證據

下一個有效交易日觀察官方同步、20:00 原時點特徵／模型無關觀測訊號保存，再追蹤 3／5 日成熟核算。歷史補缺只處理原時點證據、完整行動及交易限制；工具／授權未解除前不重複打相同端點。absolute 若要接入訓練，使用獨立 archive／dataset／model 契約，不能混入舊模型。

程式及核算比較：[absolute 報告](V3_ABSOLUTE_TARGET_REPORT.md)。排程與回退操作：[P6 維護工作報告](V3_P6_MAINTENANCE_REPORT.md)。聚合實證：`work/v3-unlock-final-evidence-20261122.json`、`v3-unlock-task-inventory-20261122.json`、`v3-unlock-maintenance-trigger-check-20261122.json`、`v3-absolute-retained-probe-20261122.json`。授權限制的原始資料與憑證不隨交付副本匯出。

本輪修改主檔：`research_maintenance.py`、`run_research_maintenance.py`、`ops/v3-maintenance.ps1`、`ops/v3-maintenance-scheduler.ps1`、`research_absolute_labels.py`、`research_total_return.py`、`research_settlement_inputs.py`；新增 `test_research_maintenance.py`／`test_research_absolute_labels.py` 與來源查核、進度、契約、審查文件。沒有 UI、行情 Provider、正式模型或資料庫 migration 變更。

最終雙環境各 **842 passed、52 skipped、10 warnings**（QA312 597.34s／QA310 618.30s）；相關 122 passed。52 個 MySQL opt-in 本輪未執行。原始失敗與修正 log 保留，詳見 V3_TEST_EVIDENCE.md；不以測試數取代真實訓練里程碑。
