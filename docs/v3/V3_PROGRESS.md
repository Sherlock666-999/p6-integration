# V3.0 階段進度

## 2026-11-29 08:05｜8125 運行版完整回歸通過

現行程式 `eb885fc3431d` 的隔離完整回歸，Python 3.10 與 3.12 各 **1,476 通過、0 失敗、53 跳過**。各跳過 52 項需可拋棄 MySQL 測試庫的測試及 1 項 Windows 符號連結權限測試。證據為 `work/qaeb88/py310/`、`work/qaeb88/py312/` 的日誌與 JUnit XML。現行工作樹相對該版只有文件差異。8125 讀回尚無自然盤後報告，下一次觸發仍為 11/29 19:55，正式推薦停用。11/30 自然資料及 12/02、12/04 到期結算繼續等待實際時間。

## 2026-11-29｜八種候選選價與實際排程模型核對

讀取目前 Windows 日線任務使用的 3 日及 5 日模型版本，兩者都與 11/30 凍結盤前模型一致。以原封存時點的實際輸入唯讀重算，每個期限均列出原規格的八個候選，候選清單各自留有 SHA256。兩期限都未通過選價驗證，決策仍為等待。此次不產生新的事前預測、結算或訓練，市場請求 0。證據為 `work/2330-eight-candidate-pins-20261129-075104.json`。

## 2026-11-29｜M1 已保存收據與到期資格分開核對

使用既有 M1 費稅設定和 11/24 原始收據 manifest 執行唯讀稽核。11/24 的 3 日已到期，但原始市場證據顯示入場鎖漲停、排隊成交未知，且該訊號沒有事前 M1 快照及完整股務證據。5 日未到期，也有獨立缺項。11/27 雖留有盤後原始分鐘資料，兩期限同樣缺 10:30 當時的 M1 快照，沒有以盤後資料補作事前觀測。

此輪兩個訊號日皆未新增成熟 M1 標籤或訓練。保留 `work/2330-m1-readonly-2026-11-24-20261129-074954.json`、`work/2330-m1-readonly-2026-11-27-20261129-074956.json`。11/30 自然 M1 與盤後結算驗收仍待實際時點。

## 2026-11-29｜11/30 凍結研究唯讀重現

以原始建立時間回讀 11/30 凍結研究，使用現行程式、保存的 21 日日 K 和原模型完成唯讀重算。重算內容及輸入雜湊與原封存完全一致，原檔逐位元未變。兩期限的原策略皆維持等待，3 日另外保存的探索比較價為 2,110 元，5 日沒有探索價格。市場請求、研究封存寫入及新 fit 均為 0。機器證據為 `work/2330-preview-frozen-replay-20261129-074855.json`。未產生新的事前訊號或結算。

## 2026-11-29｜11/30 啟動驗收基準

固定快照 `6124dc7` 的 Python 3.10、3.12 完整回歸各 1,467 通過、0 失敗、53 跳過。運行版 `eb885fc` 的隔離完整回歸另已啟動。啟動矩陣已記錄實站、排程、授權、真實資料、目前訓練受阻及待市場驗收項目。[11/30 啟動驗收](V3_2330_MONDAY_PREOPEN_ACCEPTANCE_20261128.md)

## 2026-11-29｜8125 公告、法人、大盤及營收各自顯示

盤後當日報告列出公司公告、含息大盤、前一交易日法人及月營收各來源狀態。大盤在失敗後冷卻，或本週營收上一試失敗，畫面保留等待重試／受阻，避免當作正常的未到更新時間。來源預算及重試條件不變。

兩版 Python 各 66 項相關回歸及 2 項營收週期測試通過，20 套 JavaScript 通過。8125 已以 Fugle／唯讀模式重載，Edge 1440、390 像素檢查正式頁面並以隔離回應驗證四個來源可分別呈現。沒有寫入測試行情或來源結果。證據為 `work/2330-source-ui-20261129-074359.json`。

## 2026-11-29｜官方修訂的可得時間與 P4 真實收據

修正官方資料兩個版本的查詢順序。若較新的版本已到站但在訊號後才入庫，嚴格查詢仍應找到訊號當時已驗證入庫的舊版本。保留 HTTP 200、收據雜湊與成員校驗，沒有倒填或接受逾期版本。Python 3.10、3.12 各 39 項相關測試通過。

實際唯讀封存確認台北時間 11/27 的公告於 16:58 留存 1 件，含息大盤收盤資料 17:07、11/26 的三類法人資料 17:13、公司月營收 17:15 入庫或取得。有獨立來源收據，但沒有 11/27 的事前日線研究訊號可供配對。用既有 2026 審核費用版本重跑 P4 逐筆預檢，3 日、5 日配對樣本與 fit 均為 0，指標為 null。11/23 有訊號，但當時缺新聞與前期大盤等證據。機器結果在 `work/2330-news-reviewed-audit-20261129-073957.json`。未改凍結研究計畫、資料或市場排程。

## 2026-11-29｜公告擷取提前併行

19:55 啟動日 K 後，立即併行啟動已核可的 2330 公告、法人與大盤工作。整合入口適用 19:55～23:00 的既有工作時窗，沿用原預算與收據時鐘。20:00 先啟動隔日研究價格及日線預測，不等待新聞工作完成。晚登入時優先處理仍在時窗內的預測，之後再抓新聞。20:00 後到站的消息仍只供後續研究，P4 使用當時可得的收據。

Python 3.10、3.12 各 44 項通過。隔離案例驗證新聞未結束時仍啟動 20:00 預測，20:00:01 的公告不進入該次研究。用實際本機設定檢查已生成整合公告及原核准法人參數，本次沒有市場請求、模型訓練或 Windows 任務變更。自然市場資料仍待 11/30。

## 2026-11-29｜新聞、法人、大盤來源的故障隔離

新聞或大盤封存讀取失敗時，盤後流程各自保存故障，其餘可用的法人、營收及市場來源繼續。遇到可能已發送請求的本機證據錯誤，保留未知請求數並由各來源原日誌核對。當日已取得並保存的同一法人交易日資料可在重跑沿用，無法重現既有成功結果則維持受阻。沒有擴充授權或請求預算。

Python 3.10、3.12 各 63 項通過。實際唯讀 P4 貢獻預檢保留 11/23 一個訊號時點，兩期限配對樣本、訓練皆為 0，指標未產生。缺少 20:00 當時可得的當日新聞、先前大盤收盤及獨立成本資料，證據為 `work/2330-news-readiness-20261129-073723.json`。目前整合排程將新聞一律安排在預測後，這與既有 P4 要求當日新聞於 20:00 前可得不相容，須另驗證提前併行能保住預測優先權。未改研究學習門檻。

## 2026-11-29｜顯示 3 日與 5 日的訓練檢查

盤後報告保存現金報酬、自適應選價及月度現金報酬各自的 3 日／5 日狀態。若子報告有實際筆數，另保存 fit 次數或候選數。8125 研究成果的「盤後工作」可辨識同批次的一個期限已保存研究候選、另一個仍累積成熟樣本。候選結果不會改為正式推薦。

Python 3.10、3.12 各 37 項、JavaScript 20 套通過。8125 以原 Fugle／唯讀模式重載後，Edge 1440、390 像素均驗證正式頁面及隔離回應。隔離案例未寫入研究封存，實際頁面尚無盤後訓練報告。瀏覽器記錄為 `work/2330-training-ui-20261129-073504.json`。

## 2026-11-29｜月度檢查去重與可重試故障

修正 3 日及 5 日都缺成熟樣本時，月度檢查未留下完成紀錄而在後續盤後再啟動的問題。兩個期限已逐一檢查且只有已知的樣本缺口時，記錄本月檢查已執行，保留原本的受阻原因與每日資格檢查。讀取或驗證失敗不寫入「輸入未變」的訓練檢查點，待資料可讀後仍能重試。候選模型與既有門檻不變。

Python 3.10、3.12 各 45 項通過。原生 PowerShell 隔離演練確認同日重跑未重啟已完成月度檢查，故障案例確認可重試。實際 2330 月度唯讀預檢的兩個期限皆缺前瞻標籤庫，新增訓練、HTTP 請求與 MySQL 寫入均為 0。Windows 查回整合任務為 `Ready`，五個被接替的 TWSE 舊任務保持 `Disabled`。沒有實際啟動或變更任務。

## 2026-11-29｜自然排程的 Windows 查核

`ops/v3-evening-2330.ps1 -Action status` 新增 Windows 原生的最近執行、退出碼、下一次執行、錯過次數與事件記錄狀態。實際任務目前為 `Ready`，尚無執行時間或退出碼，下一次為 11/29 19:55（台北），錯過 0 次。事件記錄頻道停用，因此將以原生最近執行時間與專案唯讀驗證的當日作業、收據及封存交叉核對，不單靠退出碼驗收。未修改事件記錄或排程。原生 PowerShell 語法及實際狀態讀取通過，證據為 `work/2330-windows-evening-status-20261129-073030.json`。

## 2026-11-29｜封存完整性、正式唯讀及完整回歸複核

- 固定版 `44963fb` 在 Python 3.10、3.12 各 **1,459 通過、0 失敗、53 跳過**。跳過為 52 項獨立可拋棄 MySQL 整合測試及 1 項 Windows 符號連結權限測試。記錄位於 `work/qa4496/`。含其後更新的運行版 `6124dc7` 已在 `work/qa6124/` 啟動完整雙版本回歸。
- 現行正式 MySQL 連線 `@@SESSION.transaction_read_only=1`，8125 `/readyz` 回 200 且 `X-Data-Write-Policy` 為 `read-only-acceptance`。Django check 無問題，migration dry run 無差異。未對正式資料庫執行測試寫入。
- 以 `mode=ro` 對 12 份現有研究 SQLite 執行 `PRAGMA integrity_check(1)` 全部為 `ok`。隔日進場事前分數庫尚未建立，沒有生成空庫或假紀錄。機器證據為 `work/2330-archive-integrity-20261129-024953.json`。
- 富果帳戶及共享限流政策與持久帳本匹配，本次未見作用中的冷卻、租約、倒時鐘或分鐘 401／403 封鎖。M1、固定日期及每日分鐘授權各自通過離線驗證。請求及配額預約均為 0。機器證據為 `work/2330-account-guard-qa-20261129-025033.json`。

## 2026-11-29｜日 K 同步與 20:00 預測交接

整合報告現在分別記錄日 K 是否已入庫，以及該資料是否在 20:00 截點前可用。實際 Windows 子程序的隔離案例中，20:01 才可用的日 K 仍可回報同步完成，20:00 預測保持受阻，其他階段照常執行。8125 的研究成果會顯示「日 K 已入庫，20:00 後才可用」。

Python 3.10、3.12 各 36 項通過，JavaScript 20 套通過。8125 原 Fugle／唯讀模式重新啟動後，Edge 1440、390 像素以暫時回應驗證上述文案與結算分行，實際頁面仍未讀到今日作業結果。機器紀錄為 `work/2330-settlement-ui-20261129-024910.json`。

## 2026-11-29｜8125 顯示各持有期結算

2330 研究成果的「盤後工作」展開後，分行呈現 3 日及 5 日的情境數，按已結算、待到期、證據不足及股務排除顯示。靜態資產版號更新至 `0f1b627c7cb15ac1`，8125 已以原 Fugle／唯讀驗收模式重載。

Edge 於 1440、390 像素皆驗證實際頁面無水平溢出及 JavaScript 錯誤。另以瀏覽器暫時回應驗證 3 日已結算且 5 日待到期的顯示，沒有寫入排程、市場或研究資料。實際自然作業尚無當日報告，因此真實畫面沒有顯示結算或可關機結果。JavaScript 20 套回歸通過，瀏覽器記錄位於 `work/2330-settlement-ui-20261129-024649.json`。

## 2026-11-29｜3 日及 5 日結算結果分開保存

修正結算子工作回報 `partial` 時一律記成受阻的情況。對 11/30 凍結研究，若 12/02 的 3 日情境已有合格證據且 5 日只是在等到期，該次擷取及結算階段可完成，仍保留 5 日待到期。如果 3 日有證據缺漏或掛單結果未知，該階段仍標為受阻。盤後狀態與唯讀稽核保留各持有期的情境數。價格情境結果不代表券商實際成交或精確現金標籤。

真實封存預檢回報 3 日 3 個情境、5 日 2 個情境均待到期，富果請求 0。Python 3.10、3.12 各 56 項通過，涵蓋到期與未到期並存、缺證據仍受阻、狀態落盤及回讀。未產生任何新市場資料或績效。

## 2026-11-29｜11/23 成熟結算的官方價格來源修復

2330 的預設結算來源有缺日 K 時，驗證器可改採已留存的證交所 MI_INDEX 全段日 K。它要求同一來源覆蓋整段持有期，且與主來源重疊日期的 OHLCV 完全一致。明確指定的來源不會切換。結果記錄實際讀取的來源，原始資料、PIT 快照及模型不變。

以 11/23 的四筆真實日線研究預測重跑唯讀預檢，未指定替代來源。驗證器確實採用 `TWSE_MI_INDEX_ALLBUT0999` 全段資料，11/25 缺價已排除。兩筆 3 日仍受阻。本機原始 TWT84U 收據顯示 11/24 官方漲停價為 2,230 元，對應日 K 的最高與最低同為 2,230 元，新增明確原因 `entry_session_locked_at_limit_up:2026-11-24`。11/24～11/26 的官方停牌查詢無登載紀錄，無法證明漲停排隊成交。11/24、11/26 的可成交性仍為未知，且公司行動完整性審核只到 11/20。兩筆 5 日維持未成熟。本輪沒有新增結算、訓練或市場請求。證據為 `work/2330-maintenance-whole-source-20261129-024217.json`、`work/m1-same-source-20261128/official-price-bands-original.json`、`work/recovery-20261126/halt-source-check.json`。[證交所升降幅度資料](https://openapi.twse.com.tw/) · [證交所暫停交易查詢](https://www.twse.com.tw/zh/trading/historical/twtawu.html)

Python 3.10、3.12 各 43 項結算、來源與維護相關測試通過，含單一來源覆蓋、重疊日期衝突拒絕、已指定來源維持原路徑、未成熟不得使用事後證據。

## 2026-11-29｜週一實際環境與結算缺口預檢

- M1 Windows 任務為 `Ready`，下次 11/30 10:29:20。已核對任務釘選的 Python SHA、兩個研究模型、富果盤中授權與 11/16～11/27 的十個前置交易日，缺少暖機日期 0，市場請求 0。正式時點的分鐘收據與快照仍待自然觸發。
- 官方交易日曆涵蓋 11/30～12/04 五個交易日。日線選價讀到截至 11/27 的完整 21 日暖機，3 日及 5 日的自適應價模型均可載入。暖機的最晚證據於 11/27 23:50 台北時間取得；較晚補齊的資料沒有補進當日已錯過的預測。8125 首頁、健康、資料庫就緒及 2330 綜覽均回 HTTP 200。
- 結算 dry-run 實讀 11/23 的 1 個特徵時點和 4 筆日線預測，2 筆尚未成熟，2 筆受阻。日線 `TWSEOfficialDailyOpenData` 缺 11/25，另一個已核准的官方 `TWSE_MI_INDEX_ALLBUT0999` 在 11/24～11/27 有全段日 K。用同一來源重新逐筆預檢後，11/25 價格缺口消失；11/24 與 11/26 的交易限制及公司行動完整性證據仍缺。這次沒有替換自然排程的結算來源。兩份報告為 `work/2330-maintenance-preflight-20261129-023811.json` 和 `work/2330-maintenance-mi-index-preflight-20261129-023933.json`。
- 自主學習預檢確認精確現金訓練仍缺前瞻觀測標籤 archive，模型無關觀測未配置獨立成本契約。自適應選價仍在累積合格成熟日期。兩個持有期的新增 fit、標籤、正式資料庫寫入及 HTTP 請求皆為 0。Windows PowerShell 5.1 的 `-WhatIf` 會傳遞至程式雜湊讀取而誤報設定差異；改用 `plan` 的實際輸出與兩份既有設定比較，各 13 欄均一致。未啟動或修改排程。

## 2026-11-29｜盤後分鐘補抓入口的時間防護

原 Windows 補抓任務與整合作業都等到 20:10，但直接執行子命令可於 19:55 開始送出富果請求。現由補抓入口、盤後協調器及稽核使用同一個 20:10 台北時點。補抓函式在取得原始封存或預約配額前，先拒絕錯誤日期或過早請求。每日模式在 20:10 前僅允許使用已留存資料結算。

Python 3.10、3.12 各 55 項相關測試通過。隔離案例涵蓋 20:09:59 的固定日期及每日入口不送 HTTP、不建立請求標記，以及既有 20:10 有效捕獲與共享配額退避行為。此次未改授權、Windows 任務、電源設定、正式資料庫或任何市場結果。

## 2026-11-29｜錯過啟動及子報告異常隔離

Windows 已登錄 19:55 固定觸發及登入觸發，允許錯過後補執行，失敗一分鐘後最多重試一次，禁止在電池上啟動，不喚醒。登錄狀態顯示尚未首次觸發。隔離模擬 20:12 恢復時，已確認仍依序啟動日 K、新聞市場、分鐘結算、每日學習及當期月度檢查，20:00 預測記為 `missed_20_05_no_backfill`。此次未更動任何 Windows 任務或電源設定。

子工作回傳可解析但結構異常的 JSON 時，原盤後協調器可能抛出 `AttributeError` 並中止。在原生 Windows 子工作注入 `entry_research_settlement: null`，修補後只把該階段記為失敗，月度檢查及其他階段仍執行並落盤，網站不顯示可關機。Python 3.10、3.12 各 33 項專項通過，包含上述兩案及時點驗收。11/29 與 11/30 的自然觸發仍待觀察。

## 2026-11-29｜雙版本完整回歸結案（遠端基線）

在 `8dfaa0dcb44d7193918e103fd1fdb770af2197eb` 的固定封存上，Python 3.10 及 3.12 各 **1,452 通過、0 失敗、53 跳過**。各有 52 項需另備可拋棄的 MySQL 測試庫，1 項因 Windows 符號連結權限不足跳過。原先由封存缺少空 `work/` 造成的官方排程測試失敗已在完整重跑中排除。保存結果於 `work/g310/`、`work/g312/`。本機最新程式 `44963fb` 的固定封存完整回歸已啟動，結果保存於 `work/qa4496/py310/`、`work/qa4496/py312/`。

## 2026-11-29｜11/30 凍結研究的結算預檢

以真實的 11/30 凍結研究與參考價文件執行 `manage.py run_2330_preview_followup --root work --inspect-retained`。該入口與盤後工作共用日曆、成本和市場資料的結算邏輯，不發送 HTTP、不預約額度，也不寫入研究封存。實際回報 3 日三個情境（等待、2,110 元探索價、固定折價）於 12/02 到期，5 日兩個情境（等待、固定折價）於 12/04 到期。五個情境目前全為 `pending_maturity`，沒有新增結算或績效。到期後仍須核對官方日 K、公司行動及原始分鐘收據。

本機機器證據保存於 `work/frozen-followup-preflight-20261129-023200.json`。Python 3.10、3.12 的結算、盤後協調及 Windows 後續作業測試各 57 項通過，兩環境 Django check 均無問題。整合任務仍未首次觸發，下一個登錄的觸發時間是 11/29 19:55，當日休市判斷待實際觀察。

## 2026-11-29｜日 K 截點與原始分鐘收據複核

唯讀指令 `manage.py verify_2330_session_evidence --date YYYY-MM-DD` 新增 20:00 截點前的官方日 K、20:10 後的富果原始一分 K 收據，以及整合作業狀態查核。11/23 有 1 根截止前可得的日 K、4 筆日線研究紀錄、266 根通過收據查核的一分 K。11/27 有 266 根通過收據查核的一分 K，未找到截止前可得的日 K 或同時段研究紀錄。11/30 仍回報 `future_session`。此次讀取沒有發出市場請求，8125 首頁回應 HTTP 200。

Python 3.10、3.12 的證據指令及盤後協調器測試各 32 項通過。隔離案例確認 20:01 才可得的日 K 不會進入 20:00 截點。11/30 盤中與盤後自然觸發，以及 12/02、12/04 成熟結算均維持 `PENDING_OBSERVATION`。

## 2026-11-29｜11/30 啟動前切換複核

19:55 整合任務已啟用，五個被接替的 TWSE 任務已停用，10:29:20 的 M1 與其他市場不變。三種分鐘來源本機授權預檢均通過，預檢無市場請求。8125 提供最新唯讀前端，仍顯示 11/30 凍結的 2,110 元研究價。固定版本專項測試兩環境各 48 項通過，完整回歸正在執行。週一的自然市場作業與後續結算仍需實際證據。[切換與驗收紀錄](V3_2330_MONDAY_PREOPEN_ACCEPTANCE_20261128.md)

## 2026-11-28｜11/30 開盤畫面與週一排程預檢

8125 的「研究成果」主欄已實測顯示週一 2,110 元／股、3 日研究、等待驗證。5 日無研究價。現有 10:29:20、19:55、20:00、20:07 及固定三日 20:10 工作保留。11/27 日線 21 日暖機已恢復，官方來源 11/28 連線回 200。整合盤後工作已登錄為停用，日常分鐘留存權限仍待獨立證據。週一自然觸發及 12/02、12/04 到期結算依實際收據驗收。詳見 [11/30 開盤與排程預檢](V3_2330_MONDAY_PREOPEN_ACCEPTANCE_20261128.md)。

## 2026-11-28｜V3.0 總進度，研究範圍 TWSE 2330

| 階段 | 已有執行證據 | 下一道驗收 |
| --- | --- | --- |
| P0 回測與結算 | 時點、費稅與條件成交防護已運作。11/24 漲停價排隊狀態以真實資料重驗，成交保留未知。 | 累積完整可交易性與股務證據。跨年結算依指示暫停。 |
| P1 資料 | 官方日 K、交易日曆、富果收據已實際留存。11/27 近 21 日暖機及 M1 下一交易日前 10 日暖機已齊。 | 下一交易日確認 19:55→20:00 時序與 10:29:20 盤中取樣。 |
| P2 短期模型 | 日線 3／5 日 C0／C1 已有真實研究訓練與歷史結果。M1 已保存 1 份真實事前快照，兩期限合格標籤及 fit 均 0。 | 取得獨立前瞻預測及成熟標籤，比較凍結基準。 |
| P3 隔日選價 | 自適應選價 V2 接入晚間研究工作。11/27 的官方日 K 遲到，20:00 無輸出。11/28 另以實際時鐘保存 11/30 的盤前研究，3／5 日估計 −1.42%／−0.43%，兩者均等待，8125 API 已回讀。 | 等待 11/30 交易日的自然紀錄與後續結算。週六盤前研究獨立保存，11/30 09:00 到期。 |
| P4 新聞 | 官方公告已實得 1 則。四組比較及非新聞對照已接入，3／5 日同時點完整配對各 0。 | 完成自然同步後的同時點配對，才能評估增益。 |
| P5 長期模型 | 2330 的 126 日單一價格動能研究版以實際凍結時間完成首次 Ridge 訓練。50 筆、3 段不重疊持有期，擬合 2 次。 | 一筆後段歷史留出診斷表現落後兩個基準。獨立前瞻配對 0，原多因子歷史截點仍缺證，252 日暫停。詳見 [P5 首次真實訓練](V3_P5_2330_PRICE_CHALLENGER_FIRST_FIT_20261128.md)。 |
| P6 排程與治理 | 既有晚間工作有自然觸發紀錄。新增的單一 M1 工作正等待 11/30 10:29:20 首次自然執行。 | 實證自然產出與到期結算。所有新模型維持研究與不可發布狀態。 |

詳細證據見 [M1 與 P4 實際運作驗收](V3_M1_P4_LIVE_ACCEPTANCE_20261127.md)。

## 2026-11-22 19:26 2330官方19筆股利整合

本輪只處理TWSE2330普通股TWD、除息日2022-01-01～2026-11-20。19筆對實際下載公司PER COMMON SHARE表五欄完全一致，排除ADR及2026/12/10、2027/03/11未來除息。匯入前CorporateAction0筆，另有1筆2025/03/18 FinMind候選；本輪新增19筆來源可追溯CorporateAction（18件以前未見、1件補齊候選精度），重跑新增0、archive SHA不變。FinMind4.50002保留，公司最終4.50002042另建官方事件，沒有重複入帳。

沿用既有研究SQLite／CorporateAction／lease／cursor／journal，季度、除息日、基準日、發放日分開；Decimal原始精度、URL／body SHA／真實取得時間／revision完整。未修改short-total-return-raw-cash-v2，不把發放日與除息權益加兩次，不用還原價再加現金。只認證現金股利表，通用ActionCoverage仍missing，未假定沒有其他公司行動。

原始董事會可讀頁取得9筆日期證據，另10筆日期待補；全部19筆首次公開精確時間／最終小數金額歷史PIT未認證，announced_at=null、available_at為今天真實入庫。兩頁403未繞過；MOPS舊歷史入口200但65-byte JS導頁；公告datePublished1970等錯誤metadata未採用。仍先補官方已找到原頁／MOPS現行查詢，尚未判定TEJ必要，沒有要求重下載9份TEJ。

完整雙Python各924 passed、52 skipped、10 warnings（132.74／135.45秒）；相關30 passed，含10新案。正式native readonly=1、29表前後筆數相同；TEJ9檔、FinMind原收據、模型registry SHA不變；無migration、訓練／發布或新排程。下一資料優先2330歷史可交易性與非股利行動完整coverage。報告docs/v3/TSMC_2330_DIVIDEND_INTEGRATION_REPORT.md；機器證據work/v3-tsmc-dividend-final-evidence-20261122.json。


## 2026-11-22 18:00 TWSE2021暖機驗收，正式訓練保持關閉

已按本次新範圍只驗TWSE。CSV276,705筆／244日與封存payload逐欄對回，年度市場缺日0、重複0、有值OHLCV異常0。歷史TSE上市／下市／轉市場與證券編碼重建後，獨立研究庫新增231,168筆／963檔（2021-01-04～12-30），保留25檔後來下市股票；568筆普通股缺價不補造。非普通股排除44,969筆。原CSV及TEJ9檔雜湊不變，HTTP新增0。

續傳先943筆／1日，再230,225筆／243日，重跑新增0、archive SHA不變。既有ResearchPriceStore／lease／cursor／batch重用。數學暖機MA200／RSI14／MACD各941／960／957檔；再檢查2022/01/03身分、末日與無未解釋缺日，嚴格為834／849／846。113檔缺日待停牌／零成交證據核對。2330對既有Fugle244日OHLC與量差異0，來源未混合。

這是C類事後重建，合格PIT特徵0，2022 as-of實際0筆。原觀測標籤archive缺失，首次精確現金樣本0；2022～2024、2025校準、2026 OOS行情及行動／限制／基準／成本／PIT缺口已逐項盤點。沒有正式訓練／校準／OOS，不用不完整資料宣稱勝率。舊registry15筆與負結果保留，新排程未註冊。此任務不是恢復TPEx／全市場抓取或P2訓練。

完整雙Python各914 passed、52 skipped、10 warnings（173.14／172.54秒）；CSV／指標新測試6 passed，Django check通過、migration無差異。正式native readonly=1、29表聚合筆數一致；52項MySQL opt-in未執行。完整報告 docs/v3/TWSE_2021_WARMUP_VALIDATION_REPORT.md、V3_TRAINING_READINESS_REPORT.md；機器證據 work/v3-warmup-final-evidence-20261122.json。上一暫停回合的TWSE2023日曆補證與239根提升已完成並納入本次回歸，但本次新庫僅TWSE2021。


## 2026-11-22 17:04 歷史日K真實小批回補與續傳驗收

本輪實際使用既有Fugle下載2330／6488的2021～2026年小批資料：14次HTTP200、原始回應2,854根。已通過完整窗口檢查的2021、2022、2024上半年、2025批次新增 **1,658根**（另重用同來源42根），研究庫 **9,946根／1,969檔／2021-01-04～2026-11-20**。2023、2024下半年、2026共1,154根仍保留原始收據，年曆缺日未核實前不提升，不補造行情。年曆兩市場四年度共8次HTTP200、8個append版本；非全市場臨時休市完整認證。2025新增444根，不沿用舊報告的新增0。

2021受控停止後續傳新增244根，再次執行新增0／HTTP0／archive SHA不變。共享限流確實阻擋一個2024H2批次於HTTP前，原冷卻後重試；沒有重設配額。新增離線收據驗證／提升與串流覆蓋命令，沿用原價格庫、batch、lease、cursor，未重建行情系統。逐股逐年來源明細在 work/v3-history-coverage-final-20261122.json；歷史普通股全集／下市與轉市場身分尚未認證，全市場覆蓋率=null，不能把今天的1,969檔當歷史全集。

桌面TEJ9份實際為CSV；原始SHA全數不變，只讀必要欄位／彙總，不匯出個資或原始資料。新增日K均為今天實際取得的C類事後研究資料，**合格PIT特徵0、首次精確現金樣本0**。3／5日各ready／pending／blocked已保存筆數0／0／0（archive未建立，並非沒有資料阻礙）；首次此契約訓練與獨立OOS未執行。仍需歷史PIT、完整公司行動、可交易性與漲跌停、成交成本及適用含息基準。保留舊負結果／registry、research_only／servable=false。

完整Python3.12／3.10分別 **899 passed、52 skipped、10 warnings（135.46／140.59秒）**；新增收據／覆蓋／年曆／provider相關33 passed。52項MySQL opt-in未執行，公開網路guard marker0。初輪pytest暫存目錄權限錯誤保留，改用work獨立basetemp；不是修改測試答案。正式native readonly=1、29表筆數與本輪前一致，無migration；TEJ原檔、其他研究archive與舊結果不變。

8125最終十二項HTTP回歸全200／read-only-acceptance，查價仍FugleRestProvider，2330最後交易日11/20，實際取得11/22 16:59:24。首頁／搜尋／熱門股／雙股歷史／新聞／V3讀取可用；本輪未重做視覺驗收。首輪共享冷卻quote503保留，後續已正常，沒有Fixture備援。原本背景程序消失後，僅使用既有啟動腳本恢復原MySQL33308與8125，沒有初始化或替換庫。

此前未交付的明確Fugle來源接線也已包含本輪完整QA：20:00模型無關觀測可明確指定來源／單股範圍，官方預設與舊job key不變；research/backfill可使用已留存年曆與readonly control。ops腳本新增兩市場Fugle增量與獨立觀測profile，**4個新Windows任務尚未註冊**，不可宣稱自然排程端到端通過；原9個任務保留。當前優先歷史缺口，不以增加排程數取代回補。

狀態維持 **IN_PROGRESS**。下一步先核對既有收據缺日的獨立官方證據與歷史普通股生命週期／來源配額，通過後再擴大批次；不再盲目找其他平台，不大量請求授權未明的官方歷史頁。詳細規則、年度表、檔案、限制與操作見 docs/v3/V3_HISTORICAL_OHLCV_BACKFILL_REPORT.md；機器驗收 work/v3-history-final-evidence-20261122.json。不得將這次兩股工程驗收當作全市場、模型或P6全部完成。


## 2026-11-22 10:44 唯讀共用配額與真實38根日K入庫

本輪已將唯讀網站與研究 Fugle transport 接到同一本持久控制檔：沿用既有配額／間距／活躍股設定、承接先前限制、完整60秒交接隔離及跨程序 request lease；缺檔或政策不符拒絕外連，不自動重建配額、不重試股利403。正式 ProviderControl 不寫入。兩個實際程序共3次出站（歷史2、報價1），8125十二項API最終全200／唯讀標頭，2330仍為FugleRestProvider，最後成交11/20，取得時間今天10:38:35。

兩檔2330／6488原10/23～11/20請求都HTTP200但缺10/23，父工作維持partial；將已取得、來源SHA／代號／市場驗明且完整的10/27～11/20十九日區段，各19根以原batch／游標離線入庫，額外HTTP0。沒有將子區段當成完整21日暖機。研究日K由8,250增至 **8,288筆、1,969檔、2025-03-03～2026-11-20**；本輪新增2025資料0、真實2026資料38，first_seen／available用今天實際處理時間，不回填歷史。直接Fugle來源各19根，仍缺10/23與尚未發生的11/23；其他價格來源分開，沒有拼接。

合格首次訓練特徵0、精確現金樣本0；3／5日已保存ready／pending／blocked各0／0／0，archive仍未建立。首次新契約真實訓練與獨立OOS未執行，舊負結果與15筆registry不變。完整公司行動、交易限制、成交成本與PIT證據仍欠缺；保持 **IN_PROGRESS／RESEARCH_ONLY／servable=false**。

Python3.12.14／3.10.11、Django5.2.18各 **870 passed、52 skipped、10 warnings**（596.47／622.68秒）；目標51 passed，公開網路guard marker0，MySQL opt-in本輪未跑。Django check通過、migration無差異；正式native readonly=1、29表筆數不變。保留初輪QA的301環境錯誤、交接期quote503、輔助程式誤讀日曆欄位而在HTTP前失敗的證據，沒有僅以exit0冒稱來源成功。

完整報告：`docs/v3/V3_SHARED_READONLY_CONTROL_REPORT.md`；機器證據：`work/v3-shared-control-final-evidence-20261122.json`。既有9個Windows工作保留，本輪未新註冊。**20:00工作仍選官方價格來源，未自動使用本輪Fugle資料；定時Fugle增量／明確來源接線仍未完成**。evaluate仍缺observed輸入、retrain仍blocked_data；不以手動38根入庫宣稱排程端到端通過。下一步優先完成同來源增量與20:00觀測接線、獨立標籤archive及必要結算證據，沒有擴大搜尋平台。


## 2026-11-22 10:14 補查完成：2025 櫃買日曆

有限查核官方114年度原始表成功（1次匿名HTTP 200），確認01-23／01-24僅結算不交易。新增2025研究日曆revision 1筆，實收10:13:28、實際入庫可得10:14:14台北時間；年度預定交易日245→243，舊as-of保留，沒有照抄TWSE或認證臨時休市完整性。連同2026，本輪共2次來源請求、2個研究日曆新版本。已達此項缺口的停止搜尋條件，不再擴大找來源。

生產碼自855 passed／52 skipped雙環境QA後未再修改；補查後正式MySQL仍readonly=1、29表筆數相同。新日K／合格特徵／精確現金訓練樣本仍0，首次訓練及獨立OOS未執行，既有負結果保留。8125的09:51真實Fugle驗收證據保留，未為本次補查重打行情。下一步：安全共享配額與同來源暖機，繼續解除公司行動／限制／PIT核算缺口；維持IN_PROGRESS／RESEARCH_ONLY。詳見 `docs/v3/V3_CALENDAR_CORRECTION_REPORT.md`、`work/v3-calendar-two-year-final-evidence-20261122.json`；下方舊檢查點的2025待核對已由本節解除。


## 2026-11-22 交易日曆實際修正與 8125 回歸

櫃買年度表的 rowspan／股票結算附註原未正確解析，已修正 `market/providers/trading_calendar.py` 並版本化快取。單次匿名官方 HTTP 200，2026 年增辨識 8 個休市日期，其中平日 4 日（02-12、02-13、04-06、10-26），年度預定交易日 247→243；不是完整實際可交易性認證。研究日曆只 append 1 個 revision，實際 available_at=11/22 09:34:41 台北時間，舊 as-of 不變。

2025 只讀跨市場比對仍差 01-23／01-24，未查核原始來源、未修改；不能照抄另一市場。兩股未來規劃窗口的 Fugle 快取各 18 日，過去缺 10/23、11/20，未來 11/23 未發生；不建立未來特徵、不混合價格來源。

研究日 K 8,250／1,969 檔、2025-03-03～2026-11-20，本輪新日 K 0、合格首次訓練特徵 0、精確現金樣本 0。3／5 日已保存 ready／pending／blocked 各 0／0／0（archive 尚未建立）；首次新目標訓練、獨立 OOS 未執行，舊負結果及 registry 保留。PIT、暖機、公司行動、交易限制、成本與結算證據仍未齊。

目標測試 39 passed；Python 3.12.14／3.10.11、Django 5.2.18 各 **855 passed、52 skipped、10 warnings**（596.32／619.14 秒），QA-only guard 公開網路 marker 0。52 MySQL opt-in 本輪未跑。保留錯誤測試路徑 exit 4 等原始失敗 log。

8125 受控重啟載入修正，五個實際 API 均 200／唯讀標頭；2330 為 FugleRestProvider，成交日 11/20、取得時間今天 09:51:34，未換 Fixture。正式 MySQL native readonly=1、29 表筆數不變；沒有 migration／發布。相對週報基線只改研究日曆及公開來源 journal，其他 archive 不變。完整 [本輪報告](V3_CALENDAR_CORRECTION_REPORT.md)；根目錄引用 `docs/v3/V3_CALENDAR_CORRECTION_REPORT.md`。整體維持 **IN_PROGRESS／RESEARCH_ONLY**。


## 2026-11-22 每週證據排程與跨程序測試隔離

本輪完成 Goal P6.4 每週報告入口與 Windows 排程。詳見 [週報與測試隔離修復](V3_WEEKLY_MONITOR_REPORT.md)。仍 **IN_PROGRESS／RESEARCH_ONLY**，不是首次真實訓練完成。

1. 研究日 K 實際範圍／股票數維持 **2025-03-03～2026-11-20、1,969 檔、8,250 根**；本輪真實研究日 K 增量 **0**，合格首次訓練 PIT 特徵 **0**。
2. 3／5 日已保存 ready／pending／blocked 各 **0／0／0**，features／observed labels archive 仍未建立；週報以 missing_archive／counts=null 描述缺來源，不冒稱已審查的零績效。
3. 真實首次精確訓練樣本各 **0**；首次訓練與獨立 OOS 未執行，既有 15 筆 registry 及負報酬結果不變。
4. 新 `research_weekly_monitor.py`／`report_research_weekly`／`ops/v3-weekly-monitor.ps1` 已實作；每週日 04:00 正式工作已註冊。08:40 相同動作的一次性工作自然到點，真正寫入 **1 份週報、1 筆 journal**；08:43 正式工作手動重跑沿用，**額外重算 0**。正式週日時程自然觸發、休眠仍待驗，電源／登入條件有明示；一次性工作已移除。
5. 第一輪雙 QA 各 **1 failed、847 passed、52 skipped**：舊測試固定 11/21 冷卻隔天失效，兩個子程序各發出一次官方 TPEx 請求，只進臨時庫、不計研究增量。已修復測試 lease／實際冷卻與子程序網路阻擋，不改價格、PIT 日期或標籤；原始失敗保留。
6. 最終加上 QA 專用外網阻擋：Python 3.12.14／3.10.11、Django 5.2.18 各 **849 passed、52 skipped、10 warnings**（587.59／608.92 秒），外網嘗試 marker **0**；相關 8 項通過，Node 13 suites 通過、Django check 正常、migration 乾跑無變更。52 項 MySQL opt-in 本輪未執行。
7. 正式 MySQL 唯讀連線=1、29 表 count 與前輪一致；真正來源庫 SHA 全相同。8125 五個 API 皆 200、2330 仍為 FugleRestProvider；無 migration、Fixture 誤切、模型發布或新來源擷取。

剩餘 blocked_data 未變：原時點證據／21 日暖機、完整公司行動、成交限制及合格成本；原超額目標另缺含息端點。特徵漂移、校準漂移及紙上績效沒有合格參考／成熟資料，週報明示 not_evaluated。下一步核對既有 Fugle 快取的來源身分、缺漏與未來訊號暖機接線；目前 20:00 工作固定官方來源，不能偷偷混接或倒填歷史。

證據：`work/v3-weekly-real-execution-20261122.json`、`v3-weekly-final-safety-20261122.json`、`v3-weekly-unexpected-unit-requests-20261122.json`、`v3-weekly-guarded-full-py312-20261122.log`／py310。Goal 保持 active，未產生結案宣告。

## 2026-11-22 03:42 absolute 獨立核算、Windows 維護排程實跑

最新交付：[十二項進度與缺口](V3_MINIMAL_UNLOCK_STATUS.md)、[absolute 契約與真實窗口](V3_ABSOLUTE_TARGET_REPORT.md)。本節更新下列 03:15「尚未實作 absolute／尚未註冊新工作」狀態，保留原紀錄。

1. 研究日 K **8,250 根／1,969 檔／2025-03-03～2026-11-20**；當日先前回補 42 根已包含，最新 FinMind／absolute／P6 步驟日 K 增量 0，FinMind 2025 事件原始收據 1 列。原時點合格 PIT 特徵 **0**。
2. 3 日已保存 ready／pending／blocked **0／0／0**，5 日同為 **0／0／0**；真實首次精確訓練樣本各 **0**。四個真實窗口診斷 blocked 不冒稱已保存標籤。
3. 新增 `research_absolute_labels.py`，重用 `research_total_return.py`／`research_settlement_inputs.py`，只讓獨立 absolute 版本不要求基準。原目標及完整舊結果雜湊不變。四個真實窗口仍欠限制／完整行動／原時點特徵；新目標未混入舊 archive／dataset／model。
4. **首次精確現金訓練及獨立 OOS 仍未執行**，沒有新績效或勝率。既有負報酬研究結果／15 筆 registry 保留；research_only、servable=false。
5. 新增 `ops/v3-maintenance-scheduler.ps1`；上市／上櫃各自每日 21:00 evaluate、每月 1 日 22:00 retrain，四工作已註冊並由 Windows Task Scheduler 手動 Start 實跑。新增 4 筆 journal／4 份 log：evaluate=no_inputs，retrain=blocked_data，fit 0；連同先前手動入口紀錄共 8 筆。原 data_sync／20:00 prediction 四工作保留。自然到點、休眠補跑及真實成熟資料寫入尚未驗收；InteractiveToken 需要使用者已登入。
6. 相關測試 **122 passed**。最終 QA Python 3.12.14／3.10.11、Django 5.2.18 各 **842 passed、52 skipped、10 warnings**（597.34／618.30 秒）。本輪 MySQL opt-in 未執行；測試失敗與修正過程保留原 log。新增 PS 入口另有語法、WhatIf、實際註冊／啟動、XML 月觸發及 journal 驗證。
7. 正式 MySQL native readonly=1、29 表筆數與本輪前相同；未新增 migration。8125 五個實際 API 皆 200，2330 source=FugleRestProvider、provider_date=2026-11-20。沒有切成 Fixture、沒有啟動正式 news writer 或研究發布。

資料限制仍為：原時點特徵／21 日暖機證據、完整公司行動、可交易性／漲跌停、合格成本情境與時間跨度；原超額目標另缺含息端點。FinMind 付費權限、TPEx 403、歷史 UI 工具缺件均不繞過，停止同限制的無效重試。下一優先觀察有效交易日的前瞻同步／20:00 保存／成熟核算；若取得歷史 B 類發布證據，另以版本化契約保留真實取得時間。整體 V3／P6 **IN_PROGRESS**，不得宣告資料解鎖或正式模型驗收通過。

證據：`work/v3-unlock-final-evidence-20261122.json`、`v3-unlock-task-inventory-20261122.json`、`v3-unlock-maintenance-trigger-check-20261122.json`、`v3-absolute-retained-probe-20261122.json`、`v3-absolute-full-py312-20261122.log`／py310 同名紀錄。

## 2026-11-22 03:15 最小歷史來源查核與 P6 作業接線

納入使用者最新「歷史資料解鎖、首次真實訓練與 P6」計畫：先補精確缺口，達標即停搜；不得因 OpenAPI 近期回應就推論官方無歷史資料。未展開其他資料平台清單，正式唯讀／真實 Fugle／research_only 不變。詳細來源判斷見 [FinMind 與歷史頁面查核](V3_FINMIND_GAP_VERIFICATION.md)，P6 執行證據見 [獨立作業入口](V3_P6_MAINTENANCE_REPORT.md)。

1. 股票日 K 現為 **8,250 根、1,969 檔，2025-03-03～2026-11-20**（非逐股連續）。本輪新增日 K **0**、原訊號 PIT 合格特徵 **0**。FinMind 新增的是 **1 列 2025 年除息結果原始收據**，未升為完整 CorporateAction 或標籤。
2. 匿名 FinMind TaiwanStockDividendResult 實際兩次 HTTP/API 200，2330 的 2025-03-01～03-31 回 1 列（03-18）、6488 回 0 列。來源／期間／body SHA／實際 receipt 保留；source_published_at／dataset_version 未提供則 null，未倒填。原始小數口徑與台積電原公告顯示精度不同，可能為實發調整，**待核對而非直接判錯**，未擅自四捨五入或建立完整 action coverage。
3. FinMind PriceLimit／Suspended 官方文件要求額外會員，本專案無 FinMind 憑證，沒有呼叫付費端點、購買或換帳號。免費私有查核不代表可用於將來商業／公開網站；未將原始資料接進 8125 展示。
4. 官方停復牌實測：TWSE 200／1 列，暫停 2026-11-10、恢復 11-11；TPEx history 200／366 列，只有 2026 年，不能認證 2025。使用者指定歷史網頁另查：TWSE 表單宣稱起點早於 2025，但送出未完成；TPEx 兩頁本工具 403。browser/native runtime 分別缺 @oai/cua/tinyskyAlt、@oai/sky，屬工具缺件，不能宣稱官方無歷史資料；沒有繞過 403 或未授權批量下載。
5. 零 HTTP 從既有 TPEx 真實 CSV 保存 **6488／2026-11-23 預定次交易日上下限 1 筆**，原日 11-20、當前 receipt／日曆／主檔／SHA 均核對，另獨立重解析相符。**tradable=null、日期映射 provisional**，沒有套回 11-20 或當作成交保證。研究 evidence 現有 1 日 IR0001 基準＋1 筆 provisional 限制；其他研究 archive SHA 未變（來源探測 journal 另有明確新增）。
6. 3 日已保存 ready／pending／blocked = **0／0／0**，5 日同樣；features／labels archive 仍缺，真實合格資料集各 **0**。首次精確目標訓練與獨立 OOS **未執行**，無新勝率／報酬。歷史 PIT、完整交易限制、公司行動及基準仍缺；含息基準為所有短標籤必要輸入的依賴已確認，可另增版本化 absolute 契約，但本輪未改舊契約或跳過成本／行動。
7. P6 新增 research_maintenance.py、run_research_maintenance、ops/v3-maintenance.ps1 及 8 案測試。重用既有結算／資料集／Logistic／Ridge／Registry／lease／checkpoint；資料＋程式指紋防重跑，來源改動不提交舊候選，無 publish。實際 Windows 兩檢查點共 **4 次 job 嘗試**：evaluate=no_inputs、retrain=blocked_data，重跑均 unchanged_inputs，**真實 fit 0**；來源／模型庫不變，只有獨立 maintenance job archive 寫入。新 Windows 排程 **未註冊**，不以入口 exit 0 代替自然觸發或真實資料寫入驗收。

測試：本輪官方限制相關 **46 passed**；P6 相關 **15 passed**，最終雙 QA Python 3.12.14／3.10.11、Django 5.2.18 全量各 **824 passed、52 skipped、10 warnings**（127.62／131.71 秒）。MySQL opt-in 本輪未重跑，fixture 的候選 fit 僅在測試暫存，不列真實模型績效。初次引用不存在的 test_research_calendar.py、錯用 exchange 參數及新增模組前 collection error 均保留，核對實際檔案／market 契約後重驗。

安全：所有新增市場／研究資料僅在獨立 SQLite，正式 MySQL 仍 native readonly=1、29 表筆數與前輪相同。8125 data-coverage=200／partial、6488?market=TPEX 總覽=200／servable=false、2330 真實 Fugle 休市快取來源／日期／取得時間未變。本輪沒有新的瀏覽器網站驗收。原四個同步／20:00 任務保留，沒有啟動正常 MySQL news writer、正式 migration、發布、付費或 public tunnel。

搜尋狀態：尚未達資料充分的成功停止條件；對會員／403／工具缺件停止無效重試，未廣泛擴充網站，已轉接 P6 獨立工程。下一步優先落實獨立 absolute label 契約及其與舊契約的現金流一致性檢查；它不能消除 PIT／交易限制／公司行動缺口。再依最小剩餘缺口查合法來源、持續保留 2026 年真正到站的資料，待有合格樣本就立即訓練／封存獨立測試，而非繼續找網站。

證據：work/v3-official-halt-coverage-20261122.json、v3-real-next-session-limits-20261122.json、v3-next-limits-source-value-check-20261122.json、v3-finmind-minimal-probe-20261122.json、v3-maintenance-sourcebound-execution-20261122.json、v3-maintenance-full-py312-20261122.log／py310 日誌。原始授權回應／憑證不匯出。整體 V3／P6 仍 IN_PROGRESS，未宣告首次訓練或四類排程全部通過。

## 2026-11-22 02:31 真實含息基準部分接通／股利權限實測

承接前輪，這輪有新的真實來源證據：Fugle IR0001 歷史分鐘 HTTP 200，2025-03-04 共 **271 根、09:00～13:30、缺分鐘 0**；已核對 TWSE／TSE／INDEX 身分與原始收據 SHA，將一個真實日的含息開、收盤端點寫入 ResearchReturnEvidenceStore。這使「完全沒有含息開盤來源」部分解除，但不是完整標籤或訓練成功。詳見 [來源驗收](V3_FUGLE_TOTAL_RETURN_EVIDENCE_REPORT.md)。

1. 股票日 K 維持 **8,250 根、1,969 檔，2025-03-03～2026-11-20**。本輪新增股票日 K **0**；新增為獨立基準 evidence **1 日**（來源分鐘 271 根），不能加進股票日 K 或訓練樣本總數。
2. 本輪原歷史訊號合格 PIT 特徵新增 **0**。指數實際 first_seen／available 是 **2026-11-22 02:24:14 台北**，沒有倒填成 2025 年可得，也沒有用於過去訊號特徵。
3. 實際已保存 3 日 ready／pending／blocked = **0／0／0**；5 日同樣 **0／0／0**，缺 features／labels archive。兩期間資料集實際真實合格樣本仍 **0**，本輪重新呼叫 build_initial_cash_dataset 留有結果。
4. 真實 2330／2025-03-03 訊號，3／5 日股價持有期路徑完整，基準進場日 03-04 已可讀；3 日期末 03-06、5 日期末 03-10 尚缺。交易限制、公司行動完整覆蓋及歷史 PIT 特徵仍阻塞；6488 尚缺可比較的 TPEx 含息基準。
5. 首次精確現金目標訓練與獨立樣本外測試 **未執行**，無新 Brier／LogLoss／績效。既有負研究、標籤版本、成本、時間切分及 purging 未改；research_only／servable=false 維持。
6. 股利端點實際 **403／UPSTREAM_PERMISSION_DENIED**，不再只標「方案未知」。遵守既有 account backoff 到 **2026-11-22 03:24:16 台北**，未繞過再查資本變動／換帳號／購買方案。原 14 日官方 close-only 來源保留，不能冒充含息開盤；新授權 Fugle 指數來源與它分開。
7. 修改 research_return_evidence.py，只增加固定來源 ID、TWSE IR0001、精確單日網址與 TWSE 參考市場的例外；新增 research_fugle_benchmark.py 與隔離測試。禁止當股票限制、TAIWAN_BROAD、TPEx 或價格指數使用。相關 **32 passed**；雙 QA 全量各 **816 passed、52 skipped、10 warnings**（py312 104.49 秒、py310 107.29 秒）。52 個 MySQL opt-in 案本輪未重跑；沒有新 migration 或依賴。

安全：先驗證並恢復既有私有 33309 實例，沒有重新初始化帳號；合併前輪私有 quota／冷卻／活動股票後沿用共享限流程式。計畫最多 3 次、實際 2 次 Fugle HTTP（200／403），後續停止；owned schema 已 DROP，確認無殘留後私有實例再次 SQL SHUTDOWN。正式 MySQL native readonly=1、29 表筆數與前輪相同；價格及其他既存 research archive SHA 不變，僅新增 evidence archive。8125 仍為同一個真實 Fugle 休市快取／2330／2026-11-20，未改正式資料、憑證或來源；本輪未重新做瀏覽器畫面驗收。

證據：work/v3-settlement-source-real-probe-20261122.json、v3-real-benchmark-promotion-20261122.json、v3-benchmark-chain-status-20261122.json、v3-benchmark-safety-summary-20261122.json、v3-private-mysql-settlement-shutdown-20261122.json、v3-benchmark-full-py312-20261122.log／py310 日誌。私有原始行情／密鑰／quota／MySQL 目錄不匯出。

下一步是在原冷卻及安全配額協調允許後補齊固定窗口其餘含息端點；股利／公司行動改循可驗證授權的官方歷史來源或現有帳號適當權限。歷史 PIT 特徵及交易限制仍須獨立解除。官方同步與 20:00 任務保留，資料鏈未完全通前不啟用 evaluate／retrain，也未宣告 V3 或首次訓練里程碑完成。

## 2026-11-22 最高優先：真實資料 → 成熟標籤 → 首次訓練 → 獨立驗證

本輪實際推進到真實歷史來源回補及結算價格接線；**尚未完成成熟標籤、首次精確現金目標訓練或獨立 OOS**。V3-P1／P2 資料資格仍 BLOCKED_DATA，原有 P3～P6 模組保留，整體 IN_PROGRESS。詳見 [真實資料鏈解阻紀錄](V3_REAL_DATA_CHAIN_UNBLOCK_REPORT.md)。

1. 歷史實際範圍現在為 **2025-03-03～2026-11-20，1,969 支股票**；不是每股全期間都有資料。逐股／逐來源 1,997 群組明細已產生。既有 2330 快取 240 根、6488 快取 241 根，對官方年度日曆分別有 2／6 個缺漏候選，臨時休市或停牌尚待核對。
2. 新增 **42 根真實 Fugle 日 K**：TWSE 2330 與 TPEx 6488 各 21 根，2025-03-03～03-31，兩次實際 HTTP 200；8,208 → **8,250**。來源、回應 SHA、實際取得時間均保留，未用 fixture。新舊資料在各自原交易日 20:00 前已實際取得的 PIT 數均 **0**，沒有倒填時間；不代表其不能作為未來訊號的已知歷史。
3. 3 日已保存標籤 ready／pending／blocked = **0／0／0**；5 日也是 **0／0／0**。另有兩檔 × 兩期間共 4 個真實成熟窗口診斷 blocked，這不是 4 筆已保存標籤。各持有期價格完整，不再缺 missing_price_dates；仍缺合格特徵、交易限制、完整公司行動、含息基準開盤及可用 archive。
4. 3 日／5 日首次精確現金目標資料集的真實合格樣本均 **0**，仍 missing_features_archive／missing_labels_archive。兩市場 evaluate_results 再實跑仍 **no_inputs**：它讀特徵／預測紀錄，不直接把 OHLC 當訓練樣本。沒有用建立空表來消除狀態。
5. 首次此目標真實模型訓練與獨立樣本外測試 **未執行**；Brier／LogLoss／校準／淨報酬／下檔無新結果。原 legacy P2 負報酬研究保留，未改測試集或成本，所有新模型仍 research_only／servable=false。
6. 歷史深度可以從已授權 Fugle 取得，但 OHLC 可查不等於歷史 PIT 可用。現有官方含息資料僅 14 個收盤值、沒有開盤；預告／參考價亦非完整公司行動帳。既定 exact target 不允許用前收、價格指數或查無紀錄替代。這些是資料與契約的實質阻塞，不靠增加測試數解除。
7. 本輪修正 research_gaps 的午夜日 K 首日邊界，並將明示單一 Fugle 原始價來源接入 settlement／evaluate／CLI；禁止錯市場、還原價或未審來源，也不從官方來源補拼。相關三測試檔、work 實際來源／全量覆蓋／結算診斷腳本及本輪報告已保存。針對性 **30 passed**；QA Python 3.12.14／3.10.11、Django 5.2.18 完整各 **809 passed、52 skipped、10 warnings**（103.58／110.32 秒）。誤用全域 Django 4.2.30 的失敗及修正命令紀錄保留，未修改全域安裝。

安全：正式 MySQL native transaction_read_only=1，29 表筆數與上個檢查點一致；研究用 ProviderControl 只寫全新私有 33309 schema，沿用既有共享限流程式，一次性總上限 2 次 HTTP。私有 quota 結束狀態保留，schema CREATE／DROP 各 1，確認清理後私有服務已 SQL SHUTDOWN；沒有修改正式 ProviderControl、唯讀政策或 migrations。此驗證**不是**可反覆重設額度的背景配額替代品。

8125 真實 HTTP：healthz／readyz／2330 搜尋／60 根歷史／Fugle 報價均 200，來源與股票／交易日相符；休市報價來自既存真實快取，未補造價格。本輪未重跑瀏覽器畫面或快速換股競態。兩個官方同步與 20:00 研究任務保留；資料鏈尚未通，不提前啟用 evaluate／retrain 排程。

證據：work/v3-priority-fugle-real-probe-20261122.json、v3-priority-data-audit-20261122.json、v3-priority-data-audit-after-probe-20261122.json、v3-priority-real-chain-audit-20261122.json、v3-priority-formal-readonly-after-20261122.json、v3-priority-8125-routes-verified-20261122.json。下一步先取得兩檔窗口對應的合法交易限制、公司行動與含息開盤證據，同時保留今後合格訊號，然後產生真正 ready label；不以擴大無 PIT 的 OHLC 數量宣稱完成訓練。



## 2026-11-21 獨立 MySQL 真實整合與更正追蹤修復

原本被略過的 MySQL 整合案例現已實跑。正式帳號建立新 test_v3_ 庫回 1044；scope 證據 created=false／writes=0，沒有提升正式權限或改用正式庫。改用既有 MySQL 8.4.11 執行檔、全新 ASCII 私有 work 資料目錄、獨立 127.0.0.1:33309 與隨機臨時帳號，沒有複製原資料。兩次 Unicode 路徑啟動遇 InnoDB 重複 tablespace 掃描，均中止並保留，沒有刪舊檔或停用檢查；採 ASCII 目錄後啟動成功，根因仍不擴大推斷為已確認的 MySQL bug。另處理本機 root host 與私有 CA 不相符的初始化設定，所有調整只在新測試實例；正式 my.ini、帳號／授權、TLS、datadir 及 33308 服務未改。

新增 DisposableMySQLScope 限制新 test_v3_audit_ 隨機庫：先證明不存在，只有 CREATE 成功才取得清理權；阻擋跨庫寫入、全域設定、OUTFILE 與未知操作，其他測試客戶端僅寫該庫。DB fixture 真正執行 Django setup_databases／現有 migration，測試結束由 Django DROP；失敗遷移的補清理也只能刪本次成功建立的庫。原正式資料庫從未作為測試 NAME，外部 DNS／HTTP 在該測試程序禁用；兩版本各使用不同新庫。實際私有 TLS 使用自身生成 CA 的 VERIFY_CA（僅 DEBUG 測試），記錄 cipher，不能當作正式 VERIFY_IDENTITY 驗收。兩次最後執行各建立／刪除 1 庫，denied=0、remaining=false，SQL/參數不寫入 scope 日誌，來源 hash 與當前一致。

測試過程曾意外在 traceback 顯示臨時測試帳號密碼，這是可避免的操作錯誤。已立即 ALTER USER 撤換，遮蔽工作區日誌；未遮蔽鑑識原件只留私有測試目錄，不交付。新增逐行緩衝 RedactingStream，連跨多次 write／flush 的憑證也遮蔽，5 項隔離測試通過。正式 DB／Fugle 憑證未變或顯示。當前臨時帳號只屬於已關閉的私有實例；instance.json、private-account.sql、憑證 PEM、資料目錄與敏感原始錯誤 log 均不匯出。

真正的產品缺陷：Yahoo 同網址更正改變事件內容簽章後，舊 _snapshot 只以故事簽章追蹤，導致 change_reason 錯標 new_evidence。新增獨立原文 URL 身份 digest 和 news-source-identity-v2；跨簽章仍能辨識 evidence_correction。舊快照格式第一次升級標 source_identity_updated，不冒稱新市場事實。URL marker 僅是輸入來源追蹤，不是額外計分事件；story grouping、新聞情緒規則 news-evidence-v6、獨立事件計分、模型權重與績效均未改。原整合更正案例由失敗到通過，新增兩項單元回歸。

其他失敗屬測試契約／隔離問題，未放寬網站：runner 必須在 Django setup 前允許 testserver；各獨立案例清除其自身程序的 rate limiter 計數，案例內仍使用真實限流。缺大盤／法人／新聞時 composite rating 依既有保護為 null，只能有 preliminary 暫估；更新過時測試，沒有讓缺項產生推薦。歷史 OHLCV 原 API 已輸出兩位小數，修正舊四位字串預期並補明文件。共享額度測試改用一致的合成時鐘，同分鐘確實累積 2、跨分鐘正確重設為 1；不修改真實配額、租約時限或回測資料。保留各輪 31/20、47/4、49/2、50/1 等失敗紀錄，沒有重試後隱藏它們。

最後雙版本獨立 MySQL 各 52 passed／0 skipped／3 migration deprecation warnings；一般完整回歸各 803 passed／52 skipped／10 warnings。52 項 skip 只代表一般純測試命令不連 MySQL，它們已在上述獨立實例另外通過，不能把兩種環境寫成同一命令零略過。完整純測試使用不存在的 unit DB 名與未監聽 65534 埠、空測試密碼／空 Fugle Key，不能意外接入正式庫。新增 30 項 SQL scope／遮蔽測試，加兩項更正單元及一項分鐘邊界參數；不是新策略回測。

私有實例於驗證無 test_v3_audit_ 庫後以 SQL SHUTDOWN 正常關閉，33309 已不監聽；正式 33308 listener 仍原 PID 16656。正式 native readonly=1，29 表聚合筆數在重啟前後及基線一致。8125 依 stop-plan 驗證原 PID 歸屬後以 fugle／ReadOnlyAcceptance 重啟，root PID 7980（listener 20088）、health/ready 正常、無 news writer。六個實際 HTTP 均 200：首頁／2330 搜尋／報價／60 根歷史／30 則已保存新聞／V3 狀態。23:13:34 台北真實 Fugle 重新取得 2330=2000.00，最後成交仍 11/20 13:30、market_state=closed，沒有 fixture fallback 或補造盤中價格；歷史 60 根至 11/19、明示 stale。新更正機制部署，但沒有在正式庫製造更正事件；更正案例僅隔離實例通過，沒有新瀏覽器畫面驗收。

本輪沒有 migration 新檔、正式 schema／資料寫入、模型／績效覆寫、真實訓練或預測。V3／P6 整體 IN_PROGRESS：evaluate／retrain 排程與模型資格接合仍待做，歷史深度、當日限制、完整公司行動與含息基準開盤等缺項仍存在。不能把 MySQL 整合通過當成統計模型已驗證；正常新聞 writer 仍因正式資料零寫入要求而暫停。

實際結果：

- py312：803 passed, 52 skipped, 10 warnings in 105.24s (0:01:45)；獨立 MySQL 52 passed、3 warnings。
- py310：803 passed, 52 skipped, 10 warnings in 108.22s (0:01:48)；獨立 MySQL 52 passed、3 warnings。

- `work\pytest-mysql-safety-py312-6648f64cde0342898529413dd16afced.log`
- `work\v3-disposable-mysql-clock-final-py312.log`
- `work\v3-disposable-mysql-result-ca1091c159cc.json`
- `work\pytest-mysql-safety-py310-2bb37baacd764158be0b871a130a591f.log`
- `work\v3-disposable-mysql-clock-final-py310.log`
- `work\v3-disposable-mysql-result-ff7f2198cea1.json`



## 2026-11-21 真實來源到期結果接合與撤回



新增研究專用 `ResearchReturnEvidenceStore`（當日交易限制與含息基準版本），保存市場／代號／有效交易日／來源／原始網址／文件 SHA／attribution／首次觀測與可得時間。Decimal、bool／未知狀態、修訂衝突、checksum、HTTPS 原始交易所及獨立 archive 有驗證。新修訂的未知值會撤回舊限制，不會回退到較早 true；只有指數收盤的證據可保存，但絕不補造開盤。這是保存與型別驗證，不等於自動確認每個網址的使用權或已取得原始文件；來源接入仍須通過取得／授權／receipt 驗證。



`build_realized_inputs` 從官方日曆選 T+1～T+3／T+5，以明確來源取得原始日線、當日有效限制、公司行動完整性及含息基準，輸出既有精確現金標籤所需型別。晚到交易限制的 available_at 與來源 hash 納入 ReturnBar；禁止套用別日限制、補造 tradable、把預告當完整公司行動或使用前收冒充基準開盤。PriceStore 新增相容的 exclusive end_at，事件區間與觀測截至時間分離，故不會為了限制持有日期而倒填取得時間。既有呼叫不傳 end_at 時保持原結果，來源不跨 Fugle／官方拼接。



新增批次 `evaluate_results`／`evaluate_research_results` 命令，預設乾跑、近十日／最多一萬筆明確 cohort，超限要求縮小日期，不靜默截斷。對每個已保存特徵分別觀測 3／5 日標籤；對每個事前預測使用該預測自己綁定的成本與股數，寫入既有不可覆寫 outcome。缺費用設定不假設費率，未成熟不算零盈虧；真實更正／撤回新增版本，重跑相同結果新增 0。各股錯誤與缺項隔離，報告區分 no_inputs、pending、blocked 和 ready／settled，最多展示 20 筆細節的限制有標明，總數不截斷。沒有 HTTP、ORM、模型訓練或正式發布。



工程隔離測試通過：完整合成價格／限制／含息基準／公司行動→PIT 特徵→標籤；手續費及稅後現金獨立核對為買進 100143、賣出 100553，僅合成案例，不是真實績效。事前註冊及 shadow 啟用的合成精確成本模型也能結算，target matched 但 eligible_for_model_calibration=false／servable=false；同結果重跑不重複寫入。撤回限制後原 ready 結果保留，新結果 blocked／label_win=null。期間邊界先紅再綠；一次測試因把 Decimal 的 100143.0 與顯示字串比較失敗，改為精確 Decimal 數值核對；另一輪假時鐘破壞 isinstance／UTC 正規化，已修正隔離時鐘，未改財務核心來配合測試。原始失敗 log 保留。



實際兩市場命令皆 exit 0、no_inputs（尚無每日合格特徵與前瞻預測），沒有新增研究標籤、outcome、模型或資料表。另七股（2330／2881／2882／2603／2618／1216、TPEX 6488）×3／5日，以 11/16 20:00 為診斷訊號，共 14 窗口為 blocked_data／pending_maturity。這不是事後生成預測；只檢查來源是否足以結算，使用明示且未驗證的標準成本診斷情境，未計算績效。當前缺官方持有期間價格、當日限制與完整公司行動；twse_total_return 真實 feed 仍只有收盤，尚無可核實開盤。action／constraint source 尚未配置，typed evidence archive 沒有建立。八個實際研究 archive SHA（含不存在狀態）前後一致，真實新增標籤 0，研究日線仍 8208。



8125 四個 HTTP 回應 200；2330 仍 FugleRestProvider／realtime，休市最後成交價 2000.00，最後成交 11/20 13:30 台北；取得時間沿用 11/21 21:15，不冒稱本次新抓取。沒有新瀏覽器畫面驗收。正式 MySQL native readonly=1、29 表聚合筆數與基線一致。未新增依賴、migration、正式資料寫入、模型或回測績效；short-total-return-raw-cash-v2 的含息基準依賴也未偷改。絕對報酬對 benchmark 的過度依賴是既有版本限制，若日後分離需新標籤／target 版本，不能混合訓練。



整體 V3／P6 仍 IN_PROGRESS。到期評估核心與 CLI 已完成，尚未註冊 evaluate／retrain 背景任務，不能宣稱四類自動化完成。下一步安全工程為版本化評估排程、來源原始 receipt 到 typed evidence 的合法接入與完整公司行動／限制／基準覆蓋，接著初始資料集與重訓作業；未具資料資格的模型持續 research_only。既有兩市場 data_sync 與 daily prediction 任務未改動，真實行情與研究資格分離。



本輪完整回歸（280 檔來源 SHA 與測試前一致）：



- py312: 771 passed, 51 skipped, 10 warnings in 444.15s (0:07:24)；`work\pytest-realized-inputs-py312-5d9fc4d16e564cdfa380dab6043d1206.log`

- py310: 771 passed, 51 skipped, 10 warnings in 466.64s (0:07:46)；`work\pytest-realized-inputs-py310-3558392fd7d24e2ca38d12290c554539.log`



針對測試 `work/v3-evaluate-targeted-final.log`：45 passed。Django check 無問題。51 個 MySQL opt-in 未執行，10 個既有 CheckConstraint 警告保留。






## 2026-11-21 每日研究作業與真實排程執行





完成 `research_daily_prediction.py` 與預設乾跑命令 `run_daily_research_prediction`：以台北當日 20:00／20:05 窗口、官方交易日曆、事前公司主檔及單一市場官方日線建立特徵。每市場最多 2,000 檔，超限明確拒絕；21 個完整交易日不足則列缺項。八個來源／輸出 archive 必須分離。獨立 job lease、同日／設定結果共用、當日錯過不回填、逐股錯誤隔離與批次期限均已測試。模型由明確身份指定，不能用 holdout 選最佳模型；精確現金成本契約及未來持有交易日／費用有效期先檢查，再沿用 registry／governance／shadow 既有控制。沒有模型時僅保留合格輸入，不能生成機率或宣稱已預測。





新增兩個 Windows owned prediction 任務，分別 TWSE／TPEX，每日台北 20:00、Interactive／Limited、IgnoreNew、StartWhenAvailable、最長 6 分鐘，不需瀏覽器。實際排程服務人工啟動在 22:01，皆 exit 0；今天週六，journal 分別記錄 22:02:02／22:02:05 `closed`，新特徵／預測／HTTP／MySQL 寫入均 0。自然 20:00 觸發尚未觀察，下次 11/22 20:00；開機但未登入、關機與主機休眠仍有限制，晚恢復不能補造過去預測。目前模型清單為空，排程首版只啟用合格輸入保存／缺項紀錄；自動模型選用、evaluate、retrain 仍待串接，不宣稱四類自動化完成。





首次真實啟動 exit 1 暴露 PowerShell `@('--'+$name,$path)` 被解析成單一參數，尚未進入 Python 計算。已改成 `@("--$name",$path)`；新回歸在含空白目錄真正呼叫 Python argparse，先紅再綠。另兩次新增整合測試曾因測試使用錯誤的 append 方法／history wrapper 欄位失敗，已修正測試並保留紀錄；沒有藉此更改研究規則。最終 19 項針對測試通過，涵蓋 real SQLite／完整合成訓練→事前登錄啟用→精確成本推論／重跑 0 次／未啟用拒絕；所有合成樣本僅工程測試，非真實績效。





完整雙 Python 回歸結果見下方 log。全套收集後新增了上述一項參數測試，並只修正 scheduler；`source_delta_during_full_suite` 保留這兩檔差異及最終 274 檔 SHA。其餘來源一致，差異由最終 19 案重驗覆蓋；不能把全套數字寫成包含尚未收集的新案例。51 個正式 MySQL opt-in 明確未執行；10 個舊版 CheckConstraint 警告未消失。





8125 首頁、V3 model-status 與 data-coverage 三個實際 HTTP 回應皆 200。未改前端、Fugle／fixture 選擇或正式模型；本輪沒有新瀏覽器畫面驗收。正式 MySQL 使用 native readonly=1，29 表聚合筆數與來源驗收基線相同；僅新增獨立研究 job archive，真實研究日線仍 8208、沒有新真實訓練或預測。整體 V3／P6 IN_PROGRESS。下一步：來源到精確成熟標籤的型別 adapter、到期 evaluate、初始資料集與定期 retrain／治理；主檔更新、資料深度、公司行動／交易限制及其他模型驗證仍缺，不能以排程成功當成預測有效。





實際完整結果：





- py312: 750 passed, 51 skipped, 10 warnings in 451.51s (0:07:31)；`work\pytest-daily-job-py312-091e5cc627274e75a07f985719221233.log`


- py310: 750 passed, 51 skipped, 10 warnings in 470.83s (0:07:50)；`work\pytest-daily-job-py310-7ed551de136f44d59ca4b08e6151dda8.log`





兩版本針對測試各 19 passed；`work/v3-daily-controller-native-fixed.log`（3.12）及 `work/v3-daily-controller-native-py310.log`（3.10）。Django check 無問題，命令完整 help exit 0。








## 2026-11-21 最新前瞻影子工程





PASSED（M3研究核心／隔離工程）：獨立前瞻artifact、時序train/cal、共享七價格特徵、可得性／來源重算、研究控制shadow及事前不可覆寫紀錄，三命令乾跑／冪等通過。雙Python553 passed。真實七檔ready0，新前瞻模型／訓練／預測0，不假造當時可得資料。8125不可連線，無本輪實站驗收。詳見 V3_PROSPECTIVE_SHADOW_CORE_REPORT.md。正式發布／恢復、到期監控與四類作業等仍IN_PROGRESS，不標整體完成。





## 2026-11-21 最新候選審查增量





PASSED（候選台帳／安全停用工程）：獨立控制事件、CAS、冪等、版本hash及政策保留、Windows乾跑與API as_of接合。真實15產物30事件，重跑0，全15未通過發布，模型registry不變；無新預測。完整shadow／qualification／publish／舊版恢復及四類作業仍IN_PROGRESS。今日DB／8125不可連線，沒有冒充實站通過或自動重啟。詳見 V3_CANDIDATE_REVIEW_LEDGER_REPORT.md、V3_TEST_EVIDENCE.md。





## 2026-11-20 首頁狀態區塊





V3四區塊與聚合API已在8125以實際V3／只讀搜尋及隔離舊v1刷新驗收；雙Python479 passed。快取／防串股、鍵盤、無JS及三寬度通過，兩頁真實64秒自動狀態讀取，沒有新模型事件。詳見 V3_STATUS_UI_ACCEPTANCE_REPORT.md。確認舊運維未歸屬停止分支有安全缺陷，尚待P6修復；整體目標仍進行中。





## 2026-11-20 最新：PIT接合、官方feed及V3狀態API





公司1,987／兩官方年度日曆、基準PIT特徵與LongSample接合已完成工程測試，七檔v2均blocked_data。另四個官方開放feed取得119觀測，冷卻重跑0請求，預告不當完整公司行為、TR收盤不補開盤。七個V3唯讀API已在8125七股實測，15 artifact／發布0，無機率或推薦；HTTP時間非瀏覽器顯示驗收。3.10與新3.12.14QA各476 passed、51 skipped、10 warnings，網站及既有新聞worker正常。





詳見 V3_PIT_FEATURE_ASSEMBLY_REPORT.md、V3_OFFICIAL_FEED_INTEGRATION_REPORT.md、V3_STATUS_API_ACCEPTANCE_REPORT.md及根目錄V3_PROGRESS.md。P4公平歷史消融、P5完整資料／訓練、新UI、完整發布／回退、前瞻與排程仍未完成；下方歷次紀錄保留。





## 2026-11-20 長期研究基礎





已補公司行動／完整性版本、126／252日含息權益標籤及儲存、分產業長期Ridge與較晚驗證核心。實際26檔6,239日K新journal重跑0；126日1,277名目路徑但PIT窗口0、獨立時間窗口1，252日0。公司行動／完整證明／真實標籤及長期模型均0，特徵與來源工作串接尚未完成。425 passed、51 skipped、10 warnings。見 V3_LONG_RETURN_CORE_REPORT.md／V3_LONG_MODEL_PROTOCOL.md。





## 2026-11-20 多來源新聞研究保存





六檔上市197筆、上櫃6488另20筆已接入，上市重跑新增0。帶可得時間的跨來源關聯及v3特徵已完成，權限未明只留metadata，七檔方向皆null。真實關聯對0；十稿合一／否認等以隔離資料驗證。全套396 passed、51 skipped、10 warnings。見 V3_NEWS_CACHE_INTEGRATION_REPORT.md、V3_NEWS_SOURCE_POLICY.md。





## 2026-11-20 條件效用選價





已固定較早分位數訓練、較中段條件效用、較晚驗證的三段時序；1,859 訓練列、1,837 驗證列全等待。完整 JSON 重訓／重播與獨立研究庫登錄驗收成功，25 檔重載一致。全套 385 passed、51 skipped、10 warnings。見 V3_LIMIT_SELECTION_REPORT.md。沒有實際成交、PIT、封存測試或生產資格。





## 2026-11-20 成交模擬與限價基準





P0/P3 新增明確限價契約、觸價／假設成交／取消／缺資料、嚴格防護及單一成本估值。共同 1,837 筆完成開盤／舊 ATR／新 ATR／固定折價／訓練分位數回放及配對區塊區間；全部平均負報酬，嚴格模式因交易限制缺漏不提供整體績效。全套 373 passed、51 skipped、10 warnings。見 V3_LIMIT_ORDER_COMPARISON_REPORT.md。條件效用選價與 PIT／可成交性仍未完成。





## 2026-11-20 交易成本補強





Decimal 版本化成本與成對敏感度命令已完成。25 檔固定 OOS 訊號的 3 日 2,574 筆／5 日 2,472 筆，三種費用情境均負平均淨報酬。全套 346 passed、51 skipped、10 warnings。見 V3_COST_SENSITIVITY_REPORT.md。未改既有訓練標籤、模型、正式 DB 或 8125；P0 整體及後續發布關卡未宣稱完成。





更新日期：2026-11-20（Asia/Taipei）





本文件記錄 V3.0 P0–P6，不取代舊 TASKS.md 中的歷史階段。





| 階段 | 狀態 | 驗收邊界 |


|---|---|---|


| P0 回測基礎修正 | RESEARCH_ONLY | 時間／成本／成交防護與共同基準回放完成；歷史 PIT、實際契約與成交證據仍不足。 |


| P1 資料自動化 | IN_PROGRESS | 版本保存、增量／回補、租約游標重試、來源控制接線、財報／新聞研究保存與排程腳本已測試；正式批次及註冊未啟用，跨資料融合未完成。 |


| P2 3/5 日預測 | RESEARCH_ONLY | 離線 Logistic/Ridge walk-forward 已在既有 25 檔未調整日 K 上執行；樣本外未勝過訓練基準率/校準門檻，point-in-time 可得時間與成本亦不完整。 |


| P3 隔日買入區間 | RESEARCH_ONLY | 共同候選比較、條件效用與等待已驗證工程；真實較晚 1,837 列全等待，仍缺實際執行及新封存資料。 |


| P4 新聞增量驗證 | IN_PROGRESS（歷史驗證受阻） | 官方／Yahoo／四海外快取與時點關聯已接線，七檔217觀測、方向皆null。仍缺來源完整性、跨網址更正引用及價量融合；早期OOS缺PIT新聞。 |


| P5 長期分析 | IN_PROGRESS（歷史驗證受阻） | 行動／完整性與長標籤schema、總報酬標籤及分產業Ridge核心已測試。PIT特徵、正式來源／基準及自動訓練串接未完成，真實長期模型0。 |


| P6 產品化治理 | IN_PROGRESS（發布受阻） | 報告／日線模型／限價模型登錄、歷史紀錄及重現已完成；前瞻影子、治理與產品狀態尚待完成，未允許正式預測。 |





P0 詳細證據見 ../P0_COMPLETION_REPORT.md 及 P0_TIME_AUDIT.md。P1 設計見 ../P1_AUTOMATION_DESIGN.md、V3_DATA_SOURCES.md、V3_DATA_CONTRACT.md。P2/P3 結果見 V3_P2_REPORT.md、V3_P3_REPORT.md；P4/P5/P6 限制見各階段報告。不得以目前資料宣稱預測勝率或穩定度已驗證。





## 後續執行規則





歷史研究推論紀錄已完成，兩筆本機真實訊號保存成功，保持 historical_replay、research_only。全套 324 passed、51 skipped、10 warnings。





模型 JSON 登錄及載入已完成真實產物驗收，十二份參數保持研究資格。全套 320 passed，補充後專項 12 passed。





2026-11-20 已完成資料 manifest 與來源衝突防護。本機 25 檔資料完成內容識別，模型仍為研究資格。全套 316 passed，補充後相關專項 8 passed。





P2 分段參數輸出與研究推論重載已完成，本機實測兩個訊號計算一致。全套 314 passed、51 skipped、10 warnings。模型仍無正式發布資格。





研究報告登錄與狀態查詢已驗收，P2 3／5 日報告保持 research_only、servable=false。可執行模型產物與發布流程仍待完成。





FeatureSnapshot 研究表與新聞特徵建立命令已完成，真實本機五檔保存及去重驗收成功。最新全套 301 passed、51 skipped、10 warnings。





新聞特徵工程已通過同稿去重、否認撤回、缺值及半衰期公式測試。全套 296 passed，補充後專項 10 passed。P4 歷史消融與跨來源映射尚待資料及工程工作。





官方重大訊息研究保存已用本機真實五件公告驗收。最新全套 287 passed、51 skipped、10 warnings。跨來源同案分組與歷史新聞增量驗證仍待完成。





新聞研究版本層已實作，最新全套 284 passed、51 skipped、10 warnings。真實來源 metadata 接線、同案分組與特徵仍待完成，P4 統計驗證限制持續存在。





營收及損益快照接入已用真實本機資料驗收，2330／2882 共九筆，重跑新增零。最新全套 276 passed、51 skipped、10 warnings。歷史公告時刻與較長期可用資料仍不足。





研究財報版本儲存與 audit_research_fundamentals 已完成隔離驗收。真實歷史財報來源與 6／12 月研究資料仍受阻，P1 整體繼續實作。





自動回補與排程接線已完成隔離驗收，最新全套 261 passed、51 skipped、10 warnings。真實來源、長期基本面與新聞研究保存仍待完成。





長期缺漏稽核已通過測試，最新全套 257 passed、51 skipped、10 warnings。回補計畫與排程下載的整合仍待完成。





ops/v3-research.ps1 已完成語法與乾跑驗收，尚未註冊。最新全套 254 passed、51 skipped、10 warnings。正式來源批次與任務觸發仍待授權及驗收。





來源恢復舊值的修訂鏈與重疊批次版本保護已通過回歸，最新全套 252 passed、51 skipped、10 warnings。





過期工作接手與日曆版本證據已完成測試。最新全套 250 passed、51 skipped、10 warnings。Windows 排程腳本與更多資料類型仍待實作。





run log、版本 manifest 與 research_job_status --runs 已完成隔離驗收。最新全套 248 passed、51 skipped、10 warnings。強制中斷恢復標記、來源證據及 Windows 排程仍待完成。





同步命令與 active-symbol 保護已完成，真實官方日曆乾跑成功。最新全套 246 passed、51 skipped、10 warnings。正式行情抓取、工作日誌、manifest 與排程驗收仍待完成。





工作租約及共享冷卻已接入研究同步，完整回歸 242 passed、51 skipped、10 warnings。active-symbol 與同步命令尚在實作中。





research_sources 已接入既有官方年度日曆及 Fugle 配額預約，最新全套測試 238 passed、51 skipped、10 warnings。真實同步仍需補齊共享冷卻、active-symbol 與工作鎖，並遵守正式資料庫寫入核准要求。





P1 新增 research_daily_sync 批次匯入，驗證日期、內容及重試預算，完整才提交游標。最新全套測試 233 passed、51 skipped、10 warnings。來源共享配額與正式日期介面接線仍在進行。





P1 已加入行情及游標原子提交、競爭寫入檢查與 research_job_status 命令。完整回歸 222 passed、51 skipped、10 warnings。下一步接入既有同步服務、缺漏判定與重試。





使用者已要求 P0/P1 後繼續 V3。依序推進，不跨階段宣稱完成。正式 DB migration、正式資料回補、外部排程安裝及有授權疑義的大量擷取，仍須先提出方案並取得確認。P2/P3 原始聚合 JSON 證據分別位於專案 work/v3_p2_research_20261119_r5.json 與 work/v3_p3_research_20261119_r2.json。2026-11-19 另以唯讀查詢記錄新聞／基本面首次取得時間；新聞發布時間較早不代表當時可用。


# 2026-11-20 程序歸屬安全修復





PASSED（限定程序安全工程）：舊未歸屬誤停已重現並修復；新增完整預檢與stop-plan、PID重用及worker去重護欄，隔離實際Windows父子程序啟停通過。8125僅作只讀plan／健康確認，未重啟或停止。見 V3_PROCESS_OWNERSHIP_REPORT.md。P6整體仍IN_PROGRESS，發布／回退狀態機、前瞻與四類作業待完成。













## 2026-11-21 P6 Fugle 真實行情補充驗收







8125 已恢復 Fugle 真實來源，明確標示 MySQL 唯讀驗收；未發布 V3 模型。雙 Python 各 585 passed / 51 skipped / 10 warnings；真實瀏覽器 API 錯誤 0，1440/390/320 無水平溢出。休市日取得 2330 上個交易日 13:30 收盤價 2000 TWD。歷史／新聞保留舊時間，不假稱重新同步。正式背景寫入範圍待確認，整體 P6 尚未完成。詳見 [docs/v3/V3_FUGLE_SOURCE_ACCEPTANCE_REPORT.md](docs/v3/V3_FUGLE_SOURCE_ACCEPTANCE_REPORT.md)。











## 2026-11-21 3／5 日精確成本標籤增量







沿用共同股東權益與精確費稅路徑，新版短期標籤與原比例費用模型分開版本；未成熟、缺資料或無法確認成交均不列績效。新增 20 案；Python 3.12／3.10 完整測試各 605 passed、51 skipped、10 warnings。未修改正式 MySQL、未訓練或發布模型。真實完整公司行動／基準資料與前瞻到期結算仍未完成，整體 V3／P6 繼續 IN_PROGRESS。規格：V3_SHORT_LABEL_CONTRACT.md（docs/v3/）。











## 2026-11-21 前瞻到期結算核心與短標籤 v2







PASSED（隔離工程）：新增獨立、冪等、可追溯的影子到期結算；未成熟／缺資料不列勝負，成本修訂保留舊版，23 項新測試。短標籤 v2 補現金流與假設進出場時間；原長期版本保留。最終 Python 3.12／3.10 各 628 passed、51 skipped、10 warnings。真實七檔 ready_inputs=0、prospective model=0，本輪預測／訓練／真實結算均未執行，來源 archive SHA 未變。目標成本契約尚未對齊，結果 eligible_for_model_calibration=false；自動輸入 adapter／evaluate 批次尚未完成。正式 MySQL 未寫入，8125 唯讀 Fugle 模式不變。詳見 docs/v3/V3_SHADOW_OUTCOME_REPORT.md。整體 V3／P6 仍 IN_PROGRESS。











## 2026-11-21 精確成本模型目標與訓練接線







PASSED（隔離工程）：新增精確成本目標契約、來源證據重建資料列、JSON 訓練接線與影子／結算目標綁定。舊比例費用模型保留；不同成本或股數不混訓。新增 22 案，相關 74 passed；Python 3.12／3.10 完整回歸各 650 passed、51 skipped、10 warnings。真實七檔 ready_inputs=0、prospective model=0，本輪沒有真實訓練／新預測；來源 archive SHA 未變。目標相符只允許同定義研究比較，不是已校準或已通過 OOS。持有期成本／官方日曆 preflight 及自動資料 adapter 仍未接線。正式 MySQL 不寫入，8125 唯讀 Fugle 保留。詳見 docs/v3/V3_CASH_TARGET_TRAINING_REPORT.md，整體 V3／P6 仍 IN_PROGRESS。











## 2026-11-21 前瞻結果自動組建重訓資料







PASSED（隔離工程）：唯讀連結原預測、特徵、到期結果與日曆，自動形成精確成本訓練／校準 JSON。最新知識優先、同股同日去重、衝突不挑高收益、真實出場日期 purging；相同內容重跑不改檔，禁止覆寫不同版本。17 項新測試；Python 3.12／3.10 各 667 passed、51 skipped、10 warnings。真實 3／5 日預檢均因缺前瞻來源 archive 而 blocked_data，12 份既有研究檔 SHA 未變，未建空庫／訓練／發布。此路徑服務後續重訓，首次初始化仍需獨立於模型的標籤累積；整體 V3／P6 仍 IN_PROGRESS。詳見 docs/v3/V3_CASH_DATASET_ASSEMBLY_REPORT.md。











## 2026-11-21 無模型標籤累積與首次資料集







PASSED（隔離工程）：新增獨立觀測標籤，沒有模型／預測庫也可構建首次資料；區分當時觀測與事後重建，UTC 輸入先正規化再核算；未成熟／缺資料不計勝負，來源與股數目標須一致。16 項新測試；雙 Python 最終各 683 passed、51 skipped、10 warnings。真實 3／5 日預檢均 blocked_data，缺特徵／觀測標籤 archive；12 份既有研究檔 SHA 未變，未建立空庫／真實標籤／模型。自動來源 adapter 與作業排程仍待完成；Fugle 研究回補現行預算會寫 MySQL，不能繞過共享限流。8125 唯讀行情不變，整體 V3／P6 IN_PROGRESS。詳見 docs/v3/V3_MODEL_FREE_LABEL_REPORT.md。











## 2026-11-21 櫃買官方日線接線與格式重試







隔離工程：新增官方 CSV 解析、取得當時普通股主檔篩選、研究價格匯入與 dry-run 命令，來源不冒稱 Fugle，次日限價不當作當日限制。12 項新測試；最後 Python 3.12／3.10 各 695 passed、51 skipped、10 warnings，相關 26 passed。實際匿名試探 200／1020 列，但正式同步一次格式檢查失敗，journal 保留舊資料並退避至 19:37:08；立即重跑 requests=0。已修正 CSV 誤送 JSON Accept 標頭，真實原因仍待到期重試；未宣稱匯入成功。真實 promotion 預檢 0 列／blocked_data，研究價格庫 SHA 未變；正式 MySQL 唯讀與 29 表聚合筆數相同。8125 保留既有唯讀 Fugle，模型未發布；一次診斷重試等待中，不等同常駐排程驗收。整體 V3／P6 IN_PROGRESS，詳見 docs/v3/V3_TPEX_DAILY_DATA_INTEGRATION_REPORT.md。











## 2026-11-21 官方日線真實匯入與研究資料排程







真實資料：1020 列官方回應因 18 列「----」缺值標記曾整批失敗；保留兩次失敗、遵守退避，以同 SHA 回應離線重處理，requests=0／http_status=null，不冒稱新 HTTP 成功。實際匯入 883 檔上櫃普通股各一根 11/20 日 K，排除非主檔 125 列及不完整／零量 12 列；主檔 898 active，4804／8084／8291 本批缺席原因待查。原 6239 根逐列 SHA 一致，總 7122；重跑 0 新增、0 請求。







資料工作與 Windows 排程已接線；OfficialDaily 任務啟用，20:00 由排程服務手動觸發成功，退出碼 0，下一次自然時鐘 20:30 尚待觀察。本次只完成一類資料工作，其他特徵／推論／結算／重訓作業與完整歷史、公司行動、基準、新聞授權及統計資格仍待完成。16 個新增測試，相關 44 passed；安裝任務後修復 WhatIf 測試對實際專案未註冊的假設，改用臨時專案，未刪停真正任務。最後雙 Python 各 711 passed、51 skipped、10 warnings，266 檔來源 SHA 與最後測試版本一致。







正式 MySQL session 唯讀、29 表聚合筆數與基線一致；8125 API 顯示研究價格 7122、15 份模型產物／發布 0，2330 Fugle 休市快取 2000.00（最後成交 11/20 13:30、取得 11/21 14:00）。未宣稱本輪重新驗證上游憑證。noreload 程序尚未載入新日線來源 metadata；既有 p6-local restart 會走正常 worker 啟動，下一步須先補安全唯讀重啟再部署，不能用可能寫 MySQL 的流程。整體 V3／P6 IN_PROGRESS，模型 research_only。詳見 V3_PUBLIC_DAILY_JOB_REPORT.md 與 V3_TPEX_DAILY_DATA_INTEGRATION_REPORT.md。











## 2026-11-21 唯讀重啟修復、來源部署與時鐘排程驗收







已修復 p6-local restart 遺失唯讀政策並啟動正常寫入 worker 的缺口；增加明示 ReadOnlyAcceptance、沿用已保存 Python、啟動前驗證 Python／env、拒絕 provider 降級及已存在寫入 worker。正常模式保留原行為。7 項新增測試，相關 56 passed；最後雙 Python 各 718 passed、51 skipped、10 warnings，267 檔來源 SHA 與測試前一致。







實際停啟僅處理已驗證的網站程序，8125 重啟後 readonly=true、Fugle=true、新聞 writer 未啟動，正式 MySQL native readonly=1、29 表聚合筆數與基線一致。來源 metadata 已載入（5 類，新增上櫃日線 1020 列），研究價格 7122、模型產物 15／發布 0。2330 真實 Fugle 2000.00，最後成交 11/20 13:30 台北，11/21 20:28:53 重新取得；休市不是盤中新價。瀏覽器 1440／390／320 無溢出、0 頁面／API 錯誤，歷史 60 與既存新聞可讀但更新仍暫停。







20:30 未再手動啟動，依既定每日觸發、Task LastRunTime、退出碼 0 與對應日誌觀察到排程；下一次 11/22 20:30。Operational Event Log 原為停用，未啟用，非依 event 107 作證。兩次背景作業分為 20:00 服務手動觸發驗證與 20:30 自然時點；20:30 requests=0／inserted=0，不能冒稱第二次上游 HTTP 成功。新解析器下次正常 HTTP 取得仍待冷卻到期，模型及其餘作業／歷史覆蓋／統計門檻尚未完成。整體 V3／P6 IN_PROGRESS。詳見 V3_READONLY_RESTART_REPORT.md。











## 2026-11-21 上市官方日線與明確市場排程







新增 TWSE 官方 CSV，沿用既有網址與檔名日期驗證；政府資料集 11549 為每日、免費、OGDL 1.0，保留 attribution。實際一次 HTTP 200 取得 1393 列，日期／檔名均 11/20；匯入 1086 根普通股日 K，排除主檔外 306、不完整／零量 1。TWSE 主檔 1089／active 1088，本批含 active 1087，1808 缺席待查。原 7122 根逐列 SHA 不變，現在 8208；與上櫃合計新增兩市場普通股日 K 1969 根，並非多年歷史或可用訓練樣本數。重跑 0 請求、0 新增，可得時間為 11/21 20:56，不回填為 11/20 已知。







上市工作使用獨立 source-key／OfficialSource 與 TWSE 任務名稱；上櫃既有任務、設定與授權範圍不擴張。兩者共用原 provider／journal／退避及 ordinary promotion，來源不混入 Fugle。上市任務已註冊且排程服務手動啟動退出 0，下次 11/22 20:30；上市自然時鐘觸發尚未觀察。新增 9 案，相關 53 passed；完整雙 Python 各 727 passed、51 skipped、10 warnings，268 檔 SHA 穩定。







已按唯讀流程部署 8125，來源 metadata 共 6 類，價格 8208、模型 15／發布 0，2330 Fugle 真實休市價 2000.00、21:15 重新取得。正式 MySQL session readonly=1、29 表聚合筆數相同。未改模型、舊績效、前端或正式 schema；整體 V3／P6 IN_PROGRESS，歷史深度、主檔定期更新、公司行動／執行限制、其餘作業與統計驗證仍待完成。詳見 V3_TWSE_DAILY_INTEGRATION_REPORT.md。









## 2026-11-21 模型作業啟用前的排程時序差異





已核對 research_shadow.py 固定 20:00 訊號／五分鐘推論窗口，而 official_daily 現為 20:30；模型作業啟用前須先安排資料與有限重試窗口在訊號之前。不得回填可得時間或以成功退出碼宣稱完整作業鏈通過。詳見 docs/v3/V3_AUTOMATION_TIMING_FINDING.md。此項下一輪優先實作，整體 goal 保持 active。














## 2026-11-21 資料先於訊號與有限重試窗口







已實際調整兩個 owned official_daily 任務：每日 18:00 起每 15 分鐘檢查、最後 19:45，19:59 停止，預留 20:00 訊號。Windows 重複期間可能含終點，改用 119 分鐘避免 20:00 新啟動；原 20:00／五分鐘推論契約未改。新 reschedule 僅接受既有相符 action／設定／授權／來源與所有權，拒絕活動中任務，支援 WhatIf，私人 XML 留在 work。完整 Actions／Principals／Settings 節點與設定檔 SHA 前後相同；未改帳號、動作、來源範圍或 MySQL。







8 次是執行機會而非 8 次 HTTP；隔離測試中斷線僅 18:00／18:30／19:30 三次請求，Retry-After 三小時只有第一次，成功後同窗口也僅一次。既有 journal 決定請求與冷卻，未重設 quota。新窗口自然觸發尚待 11/22 18:00；晚恢復時 StartWhenAvailable 可能補抓，晚到資料仍不得回填進 20:00 訊號。







新增 5 案、相關 10 passed；完整雙 Python 各 732 passed、51 skipped、10 warnings，269 檔來源 SHA 穩定。正式 MySQL native readonly=1、29 表聚合筆數一致，8125 health／ready 正常；Fugle、模型及前端未變。此為 data_sync 的時序修正，不是 predict／evaluate／retrain 全部上線。後續先串接交易日、當日資料到站與錯過訊號的明確跳過，再接特徵／模型作業。整體 V3／P6 IN_PROGRESS。詳見 V3_DATA_WINDOW_REPORT.md。





## 2026-11-22 21:47 2330 真實資料接入與首次訓練入口驗收

新增官方 CSV 2330 1,182 筆，2022～26 各 246／238／242／243／213；TEJ 15 份 XLSX 全找到，隔離寫入 1,427 筆日K及 56,703 個原單位指標值（不是獨立樣本）。月營收70期、法人／融資融券各1427期；財報23期與資本形成11事件日期保留證據，未冒稱語義／完整性已通過。重跑新增0。2023/12/08 官方下載有DNS缺日，另有Fugle，不混冒來源。

實跑 1,183 個歷史訊號，合格 PIT feature=0；3／5 日首次資料集 blocked_data、合格樣本各0、fit/OOS皆未執行。另抽核兩日兩週期缺交易限制、完整ActionCoverage與含息基準端點；11/20訊號兩週期pending_maturity。未初始化空label archive，已持久化ready/pending/blocked各0；診斷結果與archive筆數分開。保留原成本、目標、切分及research_only。

下一優先是帶證據的歷史as-of重建契約接線，並非再下載相同資料。正式MySQL readonly=1／29表總數一致；8125 Fugle實價HTTP200，原始15 XLSX與9 TEJ CSV SHA未變。未操作使用者下載程序，未訓練／發布新模型。完整證據與限制：`docs/v3/TSMC_2330_FIRST_TRAINING_ACCEPTANCE.md`、`work/v3-2330-actual-training-preflight-20261122.json`。


最終驗證：Python 3.12.14 全套 941 passed、52 skipped、10 warnings（203.23 秒）；Python 3.10.11 上一快照全套940 passed、52 skipped，最後接線相關35 passed（不是最終全套941）。QA公開網路阻擋標記0，manage.py check=0 issues。正式MySQL仍readonly，fit/OOS=0；完整紀錄見 TSMC_2330_FIRST_TRAINING_ACCEPTANCE.md。


## 2026-11-23 00:32 2330三項接線完成與首次真實研究fit

A研究合格樣本3日0→1110、5日0→1106；B/C仍各0。已實際Logistic/Ridge fit；purge及5交易日embargo後訓練695/693、驗證183/181、校準40/38，2026歷史評估168/164。2026先前已曝光，非新盲測。價格歷史公開事實重建與2026真實取得時間分開，成交量時序未核實先排除；11筆資本變動及19筆股利經來源範圍審查，1179筆條件式成交狀態獨立衍生，原None證據未改寫。

兩模型Brier/LogLoss劣於頻率基準，沒有已證實預測優勢；research_only、servable=false，正式推薦關閉。332筆歷史結果已由8125 `/api/v3/experiments/2330/?horizon=3d` 或 `5d` HTTP200提供，未聲稱已製作圖形實驗室。Fugle行情HTTP200，MySQL session唯讀1、29表筆數不變，無migration。重跑fit=0／新增features與labels=0。Python3.12／3.10完整QA各982/982 passed、52 skipped（未跑正式MySQL寫入測試）。

詳見 `docs/v3/TSMC_2330_FIRST_REAL_FIT_VALIDATION.md`；逐筆2366列在 `work/v3-2330-qualification-after-20261122T161417/`；實際驗收 `work/v3-2330-firstfit-final-validation.json`。剩餘：2026-07-10／10-23日曆與缺價不一致、原始修訂vintage／完整執行證據／含息基準／獨立前瞻統計。既有0樣本與未fit記錄保留為歷史狀態，以上為目前最新結果。


## 2026-11-23 01:30 原始Logistic機率研究候選

已依校準交接建立2330 3日/5日raw_probability候選，基礎模型及校準器fit=0。包內原始機率與基準的2025、2026誤差數值重現，精確標籤end及5交易日embargo成員核對完成，與探索列間隔差異保留。相關72 passed。研究限定、servable=false、篩選未通過，不宣稱勝率提升。原17筆registry報告保留，新增2筆研究候選；Ridge連續目標及原報告不變。MySQL唯讀1且29表筆數不變，Fugle及新舊API實站HTTP200。詳見docs/v3/TSMC_2330_RAW_PROBABILITY_CANDIDATE.md，證據work\v3-2330-raw-candidate-20261123T012815。


## 2026-11-23 02:52 補充路線圖步驟1有限基準收尾

已完整逐節讀取補充路線圖2026-11-23.1（SHA b1e99f35763514052b134cc6a8def2d44112793d4759ab084056df3200b74261）。本輪實際執行 `work/v3_2330_baseline_acceptance.py` 兩次，最後exit=0；未fit、未修改模型或資料來源。第一次新驗收器曾把所有已知缺口一律排除，以及以未正規化UTC字串接成員資料；查明來源後修正驗收器，沒有改原結果迎合檢查。

**步驟1：DONE_VERIFIED，統計RESEARCH_ONLY。** 既有2366筆訊號／期限列唯一；合格A=1110/1106，訓練695/693、驗證183/181、真正校準40/38、已曝光2026歷史評估168/164。各層資格仍分開，B/C=0，predictive_edge_verified/servable=false。使用原逐筆資格、raw候選validation.json與registry，原API/新API全量結果逐筆與所指版本一致，原registry檔SHA前後不變。沒有再fit或開校準搜尋。

新增 `work/v3-2330-baseline-acceptance/qualification.csv`：symbol、signal、feature_asof、entry、label_end、label_mature_at（沿用現金標籤available_at，未證明券商款項交割）、分割成員、使用旗標、排除、purge原因、來源/特徵/標籤/模型版本與資格。比較表與資料manifest在同目錄acceptance.json，原模型/raw/訓練頻率/訓練動能同日期同標籤。

**差異處理：** 2023-12-08有42個特徵窗口列受官方收據缺日影響，這些未進A；8個持有窗口列使用完整Fugle來源結算路徑，保留來源與回補時間，不混接官方路徑，故可保留。2026-07-10涉及40個特徵窗口、8個持有窗口；10-23涉及38個特徵窗口、8個持有窗口，納入A皆0。上述窗口計數跨3/5期限且可重疊，不能相加當獨立股票日；原各1183分母保留。不猜休市、不補價。精確成員既有證據 `work/v3-2330-raw-candidate-20261123T012815/validation.json` 已覆核，未重跑校準比較。

**步驟2：IN_PROGRESS。** 已有研究結果API查閱；讀碼確認既有daily_prediction/shadow/governance/evaluate仍只允許先前prospective full-cash artifact。raw候選為evaluation_report，且absolute契約、價格限定的量缺值策略與full-cash/全量日量特徵不同，不能直接將其改名shadow或繞過guard。固定成本profile及tick版本目前僅核實至2026-11-20，不能默默套進未來持有期。下一項為最小版本化runtime/target接合及明確blocked/skip、歷史重播、既有job依賴接線；不解除原contract或正式發布門檻。自然20:00預測與首筆成熟結果仍PENDING_OBSERVATION。

**步驟3：尚未執行新fit。** 已先凍結有限實驗協議 `work/v3-2330-bounded-improvement-protocol.json`；C0原L2 .5/1、C1固定5/10，2023下半年/2024上下半年內部前推，真正label_end+5交易日embargo；C2無核准新增歷史特徵版本而BLOCKED_DATA，不新增抓取。判準、資料角色、相依區塊區間及最大組數已先記錄，2026不作選擇。待步驟2工程驗收即執行，不等待自然觀測成熟。

正式MySQL無寫入、migration、授權更動或新worker啟用；本輪僅本機研究只讀盤點、逐筆派生報告、API GET及協議封存。最近相關72 passed仍引用其原log，本輪沒有冒稱新全套回歸。主目標及補充步驟1→2→3持續執行中，不宣告P6或全部目標完成。


## 2026-11-23 03:11 補充路線圖步驟1～3實跑

步驟1基準收尾DONE_VERIFIED/RESEARCH_ONLY，2366列明細與API一致。步驟2真實資料歷史predict→save→evaluate、重跑0通過，已接既有shadow/absolute結算/查閱；自然推論仍因成本contract只涵蓋至11/20而BLOCKED_DATA、自然預測/成熟PENDING_OBSERVATION。既有20:00任務仍model-free，未暗中啟用raw配置。步驟3已執行預凍結C0/C1共36fit，3/5日三fold皆小幅改善，配對Brier/LogLoss區塊95%上界<0，可保留研究挑戰者；C2無新增合格PIT版本而BLOCKED_DATA。未新評2026、未發布、未覆寫模型。

完整QA兩Python各1004 passed/52 skipped，最後查閱guard改動各33相關passed；正式MySQL唯讀1、29表筆數不變，Fugle/研究API HTTP200。所有研究局限及真實命令在docs/v3/V3_ROADMAP_2330_BATCH_REPORT.md；證據work/v3-2330-minimal-observation與work/v3-2330-bounded-experiment-3ad8687c9bb8。整體Goal仍IN_PROGRESS，不以補充小批次取代原P0～P6。下一步未來成本版本與既有任務選擇接線，不再開新搜尋輪。


## 2026-11-23 04:02 未來成本、官方暖機與C0/C1並行研究接線

已核對留存TWSE/MOF原件，新增11/23～12/31研究成本/tick版本，原經濟參數與歷史target不變；兩期限preflight已無成本缺項。官方最新日線明確連接既有官方批次暖機，價差衝突拒絕；新取得TWSA事後休市證據只append真實取得時間，未重算舊2026。21日預覽現在只缺尚未發生的11/23日K。

固定C1 5/10在原訓練成員共6fit、0校準器，2025分類損失略改善但Ridge RMSE略變差；未新評2026。C0/C1×3/5共4研究runtime接入既有20:00配置，30天有限shadow、不發布。21:00接入原Composite action/conditional session證據，修正不能只讀coverage漏事件的adapter。任務定義未改、配置有備份；實跑waiting/no_inputs、0自然預測與結果，不能宣稱自然端到端完成。

兩Python完整各1017/1017 passed、52 skipped、10 warnings；正式MySQL唯讀1、29表筆數不變。8125十三項HTTP200，真實Fugle/搜尋/熱門/歷史/新聞/研究API保留，無新視覺驗收。詳見docs/v3/V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md、work/v3-parallel-live-evidence.json及v3-parallel-activation-evidence.json。原Goal IN_PROGRESS；下一步原P6自然資料到站/成熟證據與其他P3～P5獨立缺口，不追加校準或2026調參。


## 2026-11-23 04:12 P6近期研究觀測介面

首頁模型可信度新增可展開的3/5日自然觀測/歷史重播/C0-C1版本，沿用黑灰樣式與既有60秒讀取；換股清空、晚回拒絕、重複選不重讀。實站發現中斷後切回的快取缺口已修復。8125 Edge真實API、1440/390/320零水平溢出、鍵盤/無JS/延遲換股及切回皆通過，page errors0；PNG已查看。最後UI相關雙Python各40 passed，Node11套；完整1017快照在UI之前，未混算。正式MySQL唯讀1/29表不變，無fit/2026新評估。詳見docs/v3/V3_RESEARCH_OBSERVATION_UI_REPORT.md與work/v3-observation-ui-20261123T041103/acceptance.json。Goal仍IN_PROGRESS，正式推薦關閉。


## 2026-11-23 04:24 P6版本綁定前瞻診斷

新增純讀取prospective monitor，接既有weekly v2：原始機率/實際現金標籤描述統計、註冊/模型/target/成熟時間核對、撤回優先、runtime到期提醒。未成熟/回播/版本不符不計分，不做fit/發布/2026新評估。真實Windows任務Running→Ready/result0，4個effective版本自然樣本皆0、metrics=null；同輸入重跑沿用原報告。不是自然週日觸發或成熟驗收。完整雙Python各1026/1026 passed、52 skipped、10 warnings；正式MySQL唯讀1/29表不變。詳見docs/v3/V3_P6_PROSPECTIVE_MONITOR_REPORT.md、work/v3-prospective-monitor-acceptance.json。Goal仍IN_PROGRESS；不把此工作替代校準漂移、紙上策略/資金回測或長期模型工程。


## 2026-11-23 10:31 P5長期研究作業接線

沿用既有long features/labels/Ridge，新增有界dry-run、train、evaluate分離管理命令；原門檻/126-252日契約、purging/embargo不變，manifest/索引身份/環境綁定及重跑不fit已驗證。Composite action adapter接入長期特徵與audit，避免coverage無事件。真實2330 v2候選1筆仍blocked，126/252成熟label0，四入口fit0/登錄0；來源及registry SHA未變。13HTTP200/Fugle保留，正式MySQL唯讀1/29表不變。最終雙Python各1033 passed、52 skipped、10 warnings。詳見docs/v3/V3_LONG_TRAINING_ORCHESTRATION_REPORT.md及work/v3-long-training-orchestration-evidence.json。使用者確認先只做2330、觀察室已找到；前端未再改，未擴股。P5真實資料BLOCKED_DATA/整體Goal IN_PROGRESS，並非短期fit退回0。


## 2026-11-23 11:09 2330分鐘保存與覆蓋監控驗收

新增15,951根既有分鐘快取／61日（8/21～11/20），真實取得11/23 10:37，逐批及整批重跑新增0；無原始逐根收據，historical_pit_certified=false，不啟動M1訓練。補分鐘coverage API、週報指紋，並修正fundamental/news/long兩庫未納入輸入指紋問題。正式MySQL唯讀1／29表不變，日K/calendar/registry SHA不變；8125九個GET HTTP200且Fugle即時來源保持。雙環境1049 passed, 52 skipped, 10 warnings in 152.41s／1049 passed, 52 skipped, 10 warnings in 173.98s。本輪fit0、無新標籤／發布／migration／前端變動；週報人工呼叫真實入口成功、重跑沿用，不稱自然觸發。完整證據見 V3_MINUTE_CACHE_PRESERVATION_REPORT.md。Goal IN_PROGRESS；僅2330，觀察室已解決，20:00自然觀測／長期PIT等限制仍保留。


## 2026-11-23 11:15 P6凍結參考特徵診斷

新增research_feature_monitor，接原prospective／weekly背景流程；依凍結訓練standardizer檢查事前快照SHA與原21日來源，輸出標準化距離／缺證據，不fit、不校準、不發布。四個2330 C0/C1×3/5真實前瞻向量目前0、pending_prospective_inputs；人工Windows入口成功、重跑沿用，不能宣稱統計漂移驗證或自然觸發。正式MySQL唯讀1／29表、主要archive／registry SHA不變。雙Python 1058 passed, 52 skipped, 10 warnings in 177.43s／1058 passed, 52 skipped, 10 warnings in 181.76s；相關26 passed。完整紀錄 V3_FEATURE_INPUT_MONITOR_REPORT.md、work/v3-feature-distance-acceptance.json。Goal IN_PROGRESS；研究觀察室已解決、只2330、長期與自然成熟等資料限制保留。


## 2026-11-23 11:24 M1盤中PIT研究快照

新增獨立intraday-observed-price-input-v1／管理命令，沿用既有價格／日曆／FeatureStore／minute-entry-v2數學，與日線模型分離。完成K、實際到站、歷史同鐘點、10先前交易日及股張單位核對，ready輸入亦不冒充3/5日label。真實11/23 10:30與11/20 10:30均blocked、inserted0；前者分鐘實際取得晚於訊號、後者日曆當時未留存；未建立假快照、fit0。Fugle盤中端點未在共享唯讀allowlist啟用，未繞過或冒險重試403。正式MySQL唯讀1／29表、主要archive／registry SHA不變。雙Python 1063 passed, 52 skipped, 10 warnings in 156.81s／1063 passed, 52 skipped, 10 warnings in 158.51s，相關42 passed。詳見V3_INTRADAY_INPUT_READINESS_REPORT.md及work/v3-intraday-input-acceptance.json。僅2330、觀察室不再修改；Goal IN_PROGRESS，下一步獨立盤中成交與現金標籤工程／合法新分鐘觀測。


## 2026-11-23 11:39 M1盤中3/5日獨立現金結算核心

新增research_intraday_labels／research_intraday_settlement／audit_intraday_cash_readiness，沿用費稅與shareholder_path，不改日線v2標籤／模型。明訂entry部分日算day1，訊號後首根分鐘開盤／exit13:30僅條件式情境，入場前低點不算後續風險；原始receipt／當日限制／action缺漏不造交易。實際11/23 10:30候選兩期限未成熟且缺輸入；3日11/25、5日11/27，M1已存標籤0／fit0，不假報ready。正式MySQL唯讀1／29表與主要archive SHA不變。8125四項HTTP200，Fugle真實報價2040.00／研究API仍null機率。相關63 passed，雙Python 1081 passed, 52 skipped, 10 warnings in 152.26s／1081 passed, 52 skipped, 10 warnings in 156.55s。詳見V3_INTRADAY_CASH_LABEL_ENGINE_REPORT.md及work/v3-intraday-label-acceptance.json。Goal IN_PROGRESS；僅2330，尚需M1標籤持久層／訓練與真實資料／成熟，原日線fit保留。


## 2026-11-23 12:38:58 台北｜M1 持久層最終驗收（最新檢查點）

狀態 **M1_LABEL_PERSISTENCE_VERIFIED**，**不是 M1_MODEL_READY**。本段為最新狀態，先前數字保留作歷史檢查點。
Python 3.10／3.12 完整回歸各 1094 passed、52 skipped、10 warnings；兩邊 Django check 0 issues、退出碼皆 0；針對性 36 passed。
3／5 日各 1 筆稽核、真實 PIT 快照 0、合格標籤 0、可訓練樣本 0、本輪 fit 0；重跑新增 0／重算 0。
成熟與缺證據獨立、A→撤回→A 恢復及冪等、原始 HTTP SHA 不可由快取 SHA 替代均已通過隔離測試；不代表真實交易績效。
正式 MySQL session read_only=1、29 表筆數不變；25 原 archive／registry SHA 不變，9 任務 XML 不變；Guard／allowlist／配額政策未改。
8125 Fugle 真實報價 HTTP200；M1 仍 research_only、servable=false。來源權限 BLOCKED_SOURCE_PERMISSION；下一自然觀測 PENDING_OBSERVATION，不訓練、不註冊排程。
完整驗收：docs/v3/M1_LABEL_PERSISTENCE_FINAL_ACCEPTANCE_20261123_123858.md；機器證據：work/v3-m1-label-persistence-verified-20261123_123858.json。總 Goal 維持 IN_PROGRESS。


## 2026-11-23 14:53 台北｜重大修復與M1／長期模型資料接線整合驗收

本輪依使用者要求持續處理重大問題並推進資料到訓練。基於main@e82c40c，修復前瞻時間／治理並發、公司行動日期修訂知識時間、完整日K／持有人事件及SQLite WAL來源指紋。長特徵升為long-pit-components-v3-verified-evidence、長標籤升為long-total-return-raw-cash-v2-revision-aware；舊資料保留，不能只改版本文字。

新增M1獨立六維訓練／固定評估入口run_intraday_research_training；training→calibration→validation→test、官方5交易日embargo、實際觀測cutoff、獨立registry與重跑0fit均有回歸。另補長期build_long_research_labels，固定2330／126-252日，成熟label與pending／blocked／恢復journal原子追加，ready精確綁immutable SHA，保留合法歷史source-PIT。預設皆唯讀預檢，顯式訓練與評估分離。

合成端到端：M1由288個PIT快照／576筆成熟觀測真正走到雙期限fit與評估；長期由現版builder的111個特徵產生222個labels，4個Ridge fit／2個期限模型，evaluate與重跑0fit。這些是隔離合成工程證據，沒有操作使用者Windows或以真實行情資料重新訓練。

最終同一快照完整QA：1173 passed、103 skipped、10 warnings，513.14秒，exit0；新增103個永久案例。103個skip為52項MySQL opt-in與51項Windows PowerShell，未列為通過。Node前端13＋12套、Django check 0 issues；413個受驗證專案檔案SHA256穩定，外網attempt0。本輪只驗Linux／Python3.12.14，不冒稱Windows或Python3.10已重新驗收。

本輪列明工程範圍ENGINEERING_VERIFIED，整體Goal仍IN_PROGRESS。既有日線真實fit及C0/C1研究結果保留；上一份真實M1檢查點仍為PIT／label／trainable各0，長期真實資料仍需Windows重新資格盤點。沒有新增來源權限、自然排程、真實2026重評或正式發布；research_only、servable=false。下一步為Windows更新後的唯讀資料／registry驗收，再依真實證據完成研究plan與訓練／評估，不以程式通過取代資料合格。

總報告：docs/v3/V3_MODEL_TRAINING_INTEGRATION_REPORT_20261123.md；機器驗收：docs/v3/evidence/model-training-integration-20261123.json。變更交付修復分支／PR，尚未自行合併或更新使用者的Windows checkout。


## 2026-11-23 20:37:33 台北｜PR#4 Windows真實資料驗收

main已含PR#3 merge 2816490；獨立分支不合併。修正第一方資產LF、合成時鐘／並發測試可攜性及只讀API／UI將手動事前紀錄錯稱自然的問題；金融演算法未改，原失敗日誌保留。
2330新逐筆A資格1148／1146、實際訓練695／693，驗證183／181、校準40／38，六段特徵與淨標籤逐筆語義SHA完全重現原模型；四C0/C1可載入。本輪真實fit0／新增模型0，不重評或擴增原2026測試集。
實際20:00之後由既有入口執行：新增1筆真實日線PIT快照、4筆C0/C1×3/5事前研究預測；模式=manual_existing_approved_job。來源截至2026-11-23T11:31:30.579740+00:00，快照建立2026-11-23T12:00:51.629208+00:00；四筆推論皆在真實20:00～20:05視窗。同參數重跑沿用原結果、快照及預測新增皆0；本輪fit仍0、模型新增0。原始SHA與model/target綁定已核對，metrics=null、成熟結果0。這是新前瞻觀測，與已曝光2026歷史評估分開；不是新盲測績效或正式買進建議。機器證據work/pr4-2000-acceptance.json。Windows自然任務仍因電池條件未獲驗證，不把手動執行稱自然觸發。
官方日線一次HTTP200，19:31:30台北真實取得11/23日K、2330收2030.00，既有普通股作業合法追加1087列；當前21官方日線21/21、衝突0。此為手動既有作業，非自然觸發，未提前保存20:00快照。
M1兩期限合格0、plan未凍結、來源權限未解除；長期v3特徵／成熟label／樣本0，TR及行動／PIT仍缺。電池放電與任務禁止電池啟動設定阻擋自然作業，未變更任務。
資料接線針對性56 passed；最終修正雙環境各32 passed／1 skipped；完整雙Python各1224/1224 passed、53 skipped、10 warnings；Django check皆0 issues，Node13+12套通過。53 skip為52 MySQL opt-in及1缺symlink權限，未當通過。正式MySQL read_only=1／29表不變、registry SHA不變、任務9定義不變；歸屬確認後唯讀重啟8125，Fugle真實收盤資料及4筆事前紀錄保留、錯誤自然標示已修。
詳見 docs/v3/V3_PR4_REAL_DATA_TRAINING_ACCEPTANCE_20261123.md；機器聚合 docs/v3/evidence/pr4-windows-real-data-20261123.json。research_only／servable=false，原Goal IN_PROGRESS。


## 2026-11-24 03:16｜M1分鐘來源接線檢查點

本輪真實HTTP200一次，TWSE2330一分K266根，01:59:57台北取得11/23盤後資料。共用minute scope成功、45/min原帳本seed不變；不記成daily。供應商原始留存條件尚未核實，所以只做已授權one-shot記憶體驗證、沒有留body／新來源研究列。真實PIT／成熟標籤／訓練樣本／fit／新模型皆0，不宣稱M1_MODEL_READY。新Guard預設拒絕，quote與日K、C0/C1、前端、MySQL唯讀與Windows定義保留。
雙Python各82針對性；完整1265／1265 passed、各53 skipped、10 warnings，Django check皆0 issues；原失敗日誌保留，無新增skip。詳見V3_M1_MINUTE_SOURCE_IMPLEMENTATION_ACCEPTANCE_20261124.md及evidence/m1-minute-source-unblock-20261124.json。原Goal IN_PROGRESS，剩留存證據、真實前瞻暖機／PIT、成熟label與凍結plan。


## 2026-11-26｜2330日線缺日恢復（候選PR，IN_PROGRESS）

本機使用者回報11/25休眠錯過20:00、11/26缺11/25日K，兩日自然預測0；最新真實11/23四C0/C1；3日結算缺交易限制／股務，5日尚待成熟。485→484完整分鐘日差異為2025/05/08缺09:00及09:01。PR#17已合併，雙Python各1264 passed/103 skipped，JS通過（run 45812176500），V2真實訓練待本機。新PR固定最近21完成交易日、保留舊官方feed與原MI_INDEX收據離線恢復、實際可用時間、既有TWSE日線任務接線及精確缺日明細；無額外HTTP、正式MySQL或fit。詳見 V3_2330_DAILY_WARMUP_RECOVERY.md。新PR測試尚待CI，真實收據與Windows自然作業尚待驗證；不能將11/25或26錯過的訊號補寫為事前預測，前端不部署。整體Goal仍IN_PROGRESS。


## 2026-11-26｜2330整合選價前瞻結算（候選，IN_PROGRESS）
PR#18已合併至317c7e9，CI run 45832551928的Python 3.10/3.12/JS均成功；本機暖機修復仍待驗收。新增獨立entry_outcome revision、原始分鐘收據與日K/股務/成本審查、嚴格成熟時鐘、V1/V2價格假設結果、同樣本前瞻比較及既有21:00評估接線。研究限定、無正式發布、自動選擇或真實成交認證。詳見V3_2330_ENTRY_FORWARD_SETTLEMENT.md；CI與本機實際分數／結算待驗證。整體Goal仍IN_PROGRESS。


## 2026-11-26｜2330固定前瞻家族治理（候選，IN_PROGRESS）
PR#19已合併至577c1aa，run 45835639992之JS通過、Python完整CI尚待確認。本輪新增固定60日成熟樣本、同版本配對模型/基準與10日區塊bootstrap、獨立機率與報酬偏好、append-only撤回/變更審查及21:00既有維護接線；原正式治理、模型、pin、前端不動。成本審查有效至12/31，不能達成60成熟日，需新成本證據與版本契約。無自動換版、正式晉升或fit，跨版本影子競爭與月度自主重訓待後續。詳見V3_2330_FORWARD_GOVERNANCE.md。新PR及本機驗收仍IN_PROGRESS。

## 2026-11-27｜P3 優先，2330 隔日選價接入晚間作業

本機由 PR #19 的 `577c1aa` 開獨立分支。19:55 上市櫃日K、20:00 事前預測、20:07 結算已由 Windows 登記。電源設定前後雜湊一致，任務的喚醒、電池及登入條件一致。P3 的兩個既有 V2 版本已指定至同一個 20:00 TWSE 任務，僅允許隔日訊號時窗。保留原門檻及等待結果，無模型訓練或正式推薦。P3 真實前瞻分數與結算仍為 0，首輪待自然觸發。

11/27 晚間同步前，2330 近 21 日完整 20 日，僅缺當日資料。11/23 日線持有期補入 11/24、11/26 的同來源官方原始日K，共新增 2 筆，重跑 0。同來源試算的價格缺項解除，兩筆 3 日仍缺漲跌停／可交易性與股務覆蓋，兩筆 5 日待 11/30 到期。證據在 `work/evening-schedule-20261127-164504/`。

兩套 Python 相關迴歸各 23 passed，Django check 0 issues。當時 8125 和正式 MySQL 連線未開，晚間研究入口依現有獨立 SQLite 作業。整體仍 IN_PROGRESS，詳見 V3_2330_ENTRY_FORWARD_SETTLEMENT.md。

## 2026-11-27｜P4 優先，2330 官方新聞開始前瞻累積

上市公司重大訊息接入既有 TWSE 19:55 作業，只在交易日的晚間時窗處理。官方真實 HTTP 請求 1 次，市場 99 列中核對到 2330 一筆，台北 16:58:41 首見，方向 null。重跑新增與請求皆 0。來源快照、原發布、建檔時間及回應 SHA 保留，無法據此推定當日或全部來源完整覆蓋。原電源及 Windows 觸發時刻維持。

新增 1／3／7 日主題與正負加權特徵、3／5 日實際配對稽核。11/23 每期限兩模型共用一個訊號日，與時點新聞和成熟現金標籤交集為零，完整非新聞 A／B 對照仍缺，未取得可比較四組樣本，fit=0、metrics=null。P4 工程 IN_PROGRESS，實證 BLOCKED_DATA。Python 3.10／3.12 相關各 78 項通過、Django check 0 issues。晚間設定已通過預檢，首輪自然觸發待觀察。詳見 V3_P4_REPORT.md 與本機 `work/p4-news-20261127/`。

## 2026-11-27｜P4 四組比較與真實資料來源驗收

接上官方指數、官方月營收及 FinMind 個人研究法人資料。三次獨立 HTTP 200 取得指數新列 5 筆、10 月月營收年增率 1 筆及 11/26 法人淨股數 3 筆，另有本日已驗收的官方公告 1 筆。FinMind 限 2330 與前一交易日，逐日不重複，來源及 SHA 已入研究庫。公告的來源範圍與方向缺值維持原樣。19:55 既有 TWSE 工作納入必要對照，20:00 之後阻止額外收集，首輪自然觸發待觀察。9 項 Windows 定義及電源查詢結果前後 SHA 一致。正式 MySQL 未存取，模型 registry、日線特徵、前瞻預測與結算 archive 在本機接線前後 SHA 一致。

時間序列 A／B／C／D 共用成本、交易約束、成熟標籤與持有期限。固定切分、同組配對區塊區間、條件式扣費收益與缺資料閘門已有隔離驗證。真實預檢 11/23 只有一個訊號日，3／5 日各配對 0、fit 0、指標 null。上述工程可運作，P4 的真實增益仍是 BLOCKED_DATA。詳細來源、凍結日期、評估門檻與機器證據見 [P4 報告](V3_P4_REPORT.md)。

| 階段 | 本檢查點的狀態 |
|---|---|
| P0 時點與成本 | 核心檢查與修復已有驗收 |
| P1 歷史及增量資料 | 晚間自動化已登記，部分交易限制及股務覆蓋仍缺 |
| P2 3／5 日 | 日線 C0／C1 保持研究限定，新的獨立前瞻驗證待累積 |
| P3 隔日買入區間 | 本機接上現有 20:00 工作，首次自然分數及成熟結算待觀察 |
| P4 新聞 | 2330 的資料鏈與四組比較已接上，真實增益受資料限制 |
| P5 長期 | 126／252 日資料與合格成熟標籤仍缺 |
| P6 產品化 | 設定維持研究限定，真實前瞻門檻與自然作業持續驗收 |

## 2026-11-27｜M1 真實分鐘與 P4 晚間作業

11/27 富果正式來源保存 266 根，依新核准單次取得 11/25、11/26 暖機共 532 根。11/30 暖機 10／10，原始收據逐筆重驗，另有 11/24 11:30 真實事前快照 1 份。本輪追加 3／5 日各一個實況結算稽核版本，重跑 0。3 日仍缺出場收據、股務覆蓋及交易限制，5 日待到期並缺證，本輪成熟合格標籤、可訓練樣本與 fit 均 0。

已註冊單一 10:29:20 M1 工作，下一次 11/30，接市電及電腦已開機才執行，無喚醒或補跑。舊九項工作與電源比對一致。舊日 K 19:55 任務確有觸發但連線失敗，20:00 無快照或預測。已驗證並修正 Windows 子程序錯誤處理，23:50 恢復 11/27 官方日 K，21 日暖機完整。新聞來源和四組比較已接線，時間一致的真實成熟配對仍為 0。跨年計算保留。兩版 Python 各 102 項及補充 24 項通過，完整套件未取得終局結果。詳見 [實際運作驗收](V3_M1_P4_LIVE_ACCEPTANCE_20261127.md)。

## 2026-11-28｜首筆 M1 的出場及日 K 證據

11/24 11:30 真實事前訊號的三日出場收據通過驗證。提取 11/26 交易日並保留 11/25～11/26 整份富果回應 SHA，未重抓。11/27 官方 MI_INDEX 日 K 以 1 次請求取得並與另一官方日 K 核對一致，五日結算所缺日 K 縮到尚未到期的 11/30。3 日仍缺 11/24～26 的具體交易限制和股務證據，5 日等待到期並保留其餘證據缺項。最終重跑各新增 0、重算 0，合格真實標籤及 fit 仍為 0。兩版各 49 個相關測試通過。詳見 [實際運作驗收](V3_M1_P4_LIVE_ACCEPTANCE_20261127.md)。

11/24～26 的證交所正式每日漲跌停價已補入 3 筆，重跑新增 0。11/24 開高低收均為當日漲停 2,230 元，兩期限改列入場排隊成交未知。3 日已到期且維持阻塞，5 日待 11/30 收盤且保留缺證。新版稽核各新增 1、同證據重跑各新增 0、重算 0。股務與整體可交易性仍需獨立證據。新資料實際於 11/28 00:04 取得，未進入 11/24 訊號特徵。詳見 [漲跌停及成交複驗](V3_M1_P4_LIVE_ACCEPTANCE_20261127.md)。
