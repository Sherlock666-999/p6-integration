# 2330 每日自然研究鏈｜本機驗收檢查點

時間：2026-11-24T01:33:28.158564+08:00（台北）。**結論：尚未通過完整自然鏈驗收，PENDING_OBSERVATION。**

## 版本、分工與安全

起點工作區乾淨，分支為PR#4的 `pr4/2330-real-data-acceptance-20261123`，HEAD `d8a765664761f78f5c582668c8ca3ad93061046b`。GitHub唯讀核對PR#4仍open、未合併，head SHA相同。只新增本機分支 `codex/local-natural-acceptance-20261124`，沒有切換main、pull、reset、推送、合併或修改前端／CI。只驗收TWSE2330；讀到其他市場既有日誌不代表擴充模型或啟動其作業。

本輪未執行來源同步、手動預測、正式evaluate、fit或任何Windows任務start。來源外連0、排程變更0、MySQL寫入0。僅研究SQLite唯讀查詢、既有作業日誌、Windows任務資訊、localhost連線檢查及隔離QA。

## 自然排程是否觸發

| 環節 | 現場證據 | 判定 |
|---|---|---|
| 電源 | GetSystemPowerStatus ACLineStatus=1；Win32_Battery=2 | 本輪01:31接AC；不代表昨晚每個訊號時點都接AC |
| 官方TWSE同步 | 20:26後有既有入口日誌；21:41:48回報not_due、requests=0、inserted=0，保留19:31:30手動取得的來源SHA | 入口曾執行並尊重冷卻，不是新自然取得的行情 |
| 同步最後一次啟動 | Windows LastRun=11/23 22:33:41，LastResult=2147943467（0x8007052B） | Windows錯誤1323：目前密碼不正確；需帳戶擁有者檢查登入憑證，不等同API拒絕，不自行改帳密或任務 |
| 20:00研究預測 | LastRun=11/23 20:26:45；對應20:27日誌reused=true，新增快照0、預測0；回傳原手動20:00:51作業時間 | 補啟動／沿用不是新的自然事前預測；四筆原件仍為手動來源 |
| 21:00結算 | LastRun=11/23 21:00:01；本機maintenance journal及log皆21:00:03～04，outcomes_inserted=4、labels_inserted=0 | 實際執行與保存產物已核對，時點符合排程；觸發來源的獨立事件證據仍未取得 |
| 11/24自然鏈 | 18:00同步、20:00預測、21:00結算均尚未到觀察時點 | PENDING_OBSERVATION，不使用11/23或手動結果替代 |

TaskScheduler/Operational原本為disabled；本輪沒有啟用歷程，也無法事後補造107/100/200等觸發／啟動事件。既有任務定義SHA與PR#4的9份定義一致。LastRun、作業日誌、SQLite產物的關聯能證明實際執行，不能嚴格排除別的使用者在該秒手動啟動，故不宣告獨立自然觸發通過。也不把LastResult=0單獨當資料成功證據。

## PIT快照與四個研究身份

真實事前快照1份，signal=2026/11/23 20:00台北；真正建立20:00:51.629208，來源最晚可得19:31:30.579740（下表建立時間用原始UTC，換台北須+8）。已用原FeatureStore重驗內容SHA、validate_shadow_input、來源可得時間≤訊號≤推論時間及四個模型版本／input SHA綁定。

| 身份 | 期限 | 模型版本 | 預測建立UTC | 預測數 | 結算 | 預定出場日 |
|---|---|---|---|---:|---|---|
| C1 | 3日 | `7da9c9514288bf6287d7-3d-forward-v1` | 2026-11-23T12:00:51.730343+00:00 | 1 | pending | 2026-11-26 |
| C0 | 3日 | `v1-80b4da172970a50ace1d-raw-v1-forward-cost-v1` | 2026-11-23T12:00:51.823871+00:00 | 1 | pending | 2026-11-26 |
| C1 | 5日 | `7da9c9514288bf6287d7-5d-forward-v1` | 2026-11-23T12:00:51.915419+00:00 | 1 | pending | 2026-11-30 |
| C0 | 5日 | `v1-238098a793c004832d4f-raw-v1-forward-cost-v1` | 2026-11-23T12:00:52.006948+00:00 | 1 | pending | 2026-11-30 |

TWSE官方當日來源response SHA：`bcb1628a44da67ab8e9cc53c83c2697f7c15fcb612a753e63af943ae055d252a`。研究public feed內相同來源收據索引與members內容SHA驗證通過；快照與四筆預測SHA均與PR#4保存證據一致。沒有偽造歷史first_seen_at或重新取得時間。

## 標籤、成熟及阻塞分離

- 結果稽核紀錄4筆，皆pending_maturity；**成熟結算0、可供新一輪訓練的成熟前瞻樣本0、新增fit0、模型版本0**。不是4筆ready標籤。
- 日線契約為T+1（11/24）入場；3日預定11/26出場、5日11/30出場，仍需真正的行情與結算證據，不是日期到就自動ready。
- 已保存outcome亦明列未來持有窗action_coverage_status=missing，未來開收盤資料尚未取得。到期後仍須逐一通過公司行動、交易限制、成交假設、費稅、股數與日期有效性；不能把空白當無事件。當前pending的第一原因不代表其他缺項已解除。
- 21:00日誌另有兩項獨立model-free觀測blocked_data，原因observed_cost_profile_not_configured；這是作業日誌計數，不冒稱已保存兩筆合格標籤。逐模型預測另有各自凍結的成本profile，兩者不可混用。
- 所有模型維持research_only=true、servable=false；M1 Guard／allowlist未改，未探測未授權端點。原訓練、校準與曝光2026測試資料未變，未重新選參或重算歷史績效。

## 即時服務及MySQL限制

本輪3306無listener／連線失敗，8125的healthz、readyz與研究觀測API亦無法連線。本輪不啟停未知程序、不改資料庫帳密、不啟動服務或開公開端口；無法重做當下MySQL native transaction_read_only=1與表筆數驗收，也不能宣稱目前8125報價正常。PR#4的唯讀成功與Fugle真實報價是前次檢查點，不能冒充本次在線證據。

只讀稽核前後七個研究archive檔案SHA一致，包括價格、官方來源、feature、prediction、outcome、maintenance及registry；registry亦與PR#4基準相同。前端與正式設定的Git差異為0。沒有migration、正式資料寫入、資料刪除、來源Guard或電池限制變動。

## 本輪實際測試

Python3.10：46 passed、10 warnings，13.97秒；Python3.12：46 passed、10 warnings，14.93秒；Django check皆0 issues。四組針對性測試為daily_prediction、maintenance、prospective_monitor、observation_status，隔離網路、空行情憑證、DB127.0.0.1:65534及獨立work basetemp，沒有連正式DB或產生真實fit。10項既有棄用警告未隱藏。

本輪未改產品程式，故不重跑15分鐘完整回歸；PR#4完整雙環境1224 passed／53 skipped是11/23既有證據，非本輪重跑。最初3.10命令誤用不存在的環境目錄，未執行測試；確認既有v3-qa-env後更正，上述46 passed為更正後結果，未將錯誤視為通過。

## 下一個最小步驟

1. 由Windows帳戶擁有者先確認0x8007052B的登入憑證問題；本輪不變更任務、帳密或電池限制。正式MySQL與8125服務須恢復可連線後，才可補做在線唯讀／Fugle驗收。
2. 11/24保持AC、開機且登入／既有排程可運作至21:00後。用既有任務、帶時間戳作業日誌與新archive產物觀察18:00→20:00→21:00，遇晚於20:05只能skip／沿用，不倒填新事前預測。
3. 若需將「觸發來源」升級為獨立已驗證，先明確核准Windows事件歷程／治理證據方案；本輪不啟用事件紀錄或改Windows設定。成熟後沿既有target核算，資料合格且輸入確有變動才評估重訓。

本輪交付僅本報告及聚合JSON；詳細證據 `natural-2330-acceptance-20261124T013139.json`、兩環境QA／check日誌留於work。沒有推送或修改main，供ChatGPT審查／版本整合，前端完全不動。
