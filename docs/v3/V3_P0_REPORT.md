# V3.0 P0 階段報告

## 2026-11-22 10:14 補查完成：2025 櫃買日曆

有限查核官方114年度原始表成功（1次匿名HTTP 200），確認01-23／01-24僅結算不交易。新增2025研究日曆revision 1筆，實收10:13:28、實際入庫可得10:14:14台北時間；年度預定交易日245→243，舊as-of保留，沒有照抄TWSE或認證臨時休市完整性。連同2026，本輪共2次來源請求、2個研究日曆新版本。已達此項缺口的停止搜尋條件，不再擴大找來源。

生產碼自855 passed／52 skipped雙環境QA後未再修改；補查後正式MySQL仍readonly=1、29表筆數相同。新日K／合格特徵／精確現金訓練樣本仍0，首次訓練及獨立OOS未執行，既有負結果保留。8125的09:51真實Fugle驗收證據保留，未為本次補查重打行情。下一步：安全共享配額與同來源暖機，繼續解除公司行動／限制／PIT核算缺口；維持IN_PROGRESS／RESEARCH_ONLY。詳見 `docs/v3/V3_CALENDAR_CORRECTION_REPORT.md`、`work/v3-calendar-two-year-final-evidence-20261122.json`；下方舊檢查點的2025待核對已由本節解除。


## 2026-11-22 交易日曆實際修正與 8125 回歸

櫃買年度表的 rowspan／股票結算附註原未正確解析，已修正 `market/providers/trading_calendar.py` 並版本化快取。單次匿名官方 HTTP 200，2026 年增辨識 8 個休市日期，其中平日 4 日（02-12、02-13、04-06、10-26），年度預定交易日 247→243；不是完整實際可交易性認證。研究日曆只 append 1 個 revision，實際 available_at=11/22 09:34:41 台北時間，舊 as-of 不變。

2025 只讀跨市場比對仍差 01-23／01-24，未查核原始來源、未修改；不能照抄另一市場。兩股未來規劃窗口的 Fugle 快取各 18 日，過去缺 10/23、11/20，未來 11/23 未發生；不建立未來特徵、不混合價格來源。

研究日 K 8,250／1,969 檔、2025-03-03～2026-11-20，本輪新日 K 0、合格首次訓練特徵 0、精確現金樣本 0。3／5 日已保存 ready／pending／blocked 各 0／0／0（archive 尚未建立）；首次新目標訓練、獨立 OOS 未執行，舊負結果及 registry 保留。PIT、暖機、公司行動、交易限制、成本與結算證據仍未齊。

目標測試 39 passed；Python 3.12.14／3.10.11、Django 5.2.18 各 **855 passed、52 skipped、10 warnings**（596.32／619.14 秒），QA-only guard 公開網路 marker 0。52 MySQL opt-in 本輪未跑。保留錯誤測試路徑 exit 4 等原始失敗 log。

8125 受控重啟載入修正，五個實際 API 均 200／唯讀標頭；2330 為 FugleRestProvider，成交日 11/20、取得時間今天 09:51:34，未換 Fixture。正式 MySQL native readonly=1、29 表筆數不變；沒有 migration／發布。相對週報基線只改研究日曆及公開來源 journal，其他 archive 不變。完整 [本輪報告](V3_CALENDAR_CORRECTION_REPORT.md)；根目錄引用 `docs/v3/V3_CALENDAR_CORRECTION_REPORT.md`。整體維持 **IN_PROGRESS／RESEARCH_ONLY**。


2026-11-20 成交補強：research_limit_orders 已區分 touched／fillable_under_assumption／unfilled／cancelled／blocked_data，嚴格模式不補造官方交易限制。共同 OOS 以同成本保留原 ATR 與新觸價排除規則作比較。詳見 V3_LIMIT_ORDER_COMPARISON_REPORT.md；全套 373 passed、51 skipped、10 warnings。未解 PIT 與真實成交證據，不表示 P0 整體通過。

2026-11-20：已補版本化 Decimal 成本、有效日期與折扣／最低費／稅額取整／滑價；固定 OOS 成本情境完成，不含真實券商契約或成交證明。全套 346 passed、51 skipped、10 warnings。細節見 V3_COST_SENSITIVITY_REPORT.md。下文為早期狀態，P0 整體仍未通過。

狀態：RESEARCH_ONLY

程式修改、隔離測試與限制完整說明見專案根目錄 P0_COMPLETION_REPORT.md；分鐘 K 可得性稽核見 P0_TIME_AUDIT.md。

未以真實歷史資料重跑新舊策略，未連正式 DB，未發布勝率或績效主張。尚缺逐列 point-in-time available_at、完整券商成本、可執行舊策略 comparator 及歷史重播。


## 2026-11-23 11:39 M1盤中3/5日獨立現金結算核心

新增research_intraday_labels／research_intraday_settlement／audit_intraday_cash_readiness，沿用費稅與shareholder_path，不改日線v2標籤／模型。明訂entry部分日算day1，訊號後首根分鐘開盤／exit13:30僅條件式情境，入場前低點不算後續風險；原始receipt／當日限制／action缺漏不造交易。實際11/23 10:30候選兩期限未成熟且缺輸入；3日11/25、5日11/27，M1已存標籤0／fit0，不假報ready。正式MySQL唯讀1／29表與主要archive SHA不變。8125四項HTTP200，Fugle真實報價2040.00／研究API仍null機率。相關63 passed，雙Python 1081 passed, 52 skipped, 10 warnings in 152.26s／1081 passed, 52 skipped, 10 warnings in 156.55s。詳見V3_INTRADAY_CASH_LABEL_ENGINE_REPORT.md及work/v3-intraday-label-acceptance.json。Goal IN_PROGRESS；僅2330，尚需M1標籤持久層／訓練與真實資料／成熟，原日線fit保留。
