# 2021～2026 歷史日K實際回補報告

日期：2026-11-22（台北）。狀態：**IN_PROGRESS；小批真實資料已入庫，全市場尚未完成**。

## 固定研究窗口與禁止事項

本輪依使用者固定 2021-01-01～2026-11-20：2021 暖機、2022～2024 訓練、2025 校準、2026 截至 11/20 獨立 OOS。這是新研究協定，沒有改寫既有封存的負報酬結果、測試集合或模型 registry；不得將已看過的舊研究結果宣稱為從未觀察過的資料。未來 3／5 日精確淨現金報酬、原含息基準、公司行動、可交易性、成本與 purging 要求均保留。晚近訊號未走完持有期不得算成熟。

本輪沒有執行模型訓練，沒有產生新的勝率或 OOS 績效。保持 research_only、servable=false。正式 MySQL 沒有 migration、INSERT、UPDATE、DELETE 或 ProviderControl 寫入。

## 實際來源與最小查核

1. 優先檢查原 TWSE／TPEx 官方日行情、研究 SQLite、原始收據、FugleHistoricalProvider、既有 batch／cursor／job lease／共享冷卻。沒有新增第二套行情資料表。
2. 官方歷史頁確實存在，不能因 OpenAPI 只回近期就說沒有歷史。TWSE 使用條款第六條限制未獲允許的自動下載，第八條的開放資料例外仍須核對個別資源；本輪沒有對歷史網站發動全市場批量爬取。TPEx 使用條款頁本環境回 403，沒有繞過。
3. 使用原已整合並有憑證的 Fugle，14 次小範圍日K請求均實際 HTTP 200，涵蓋兩檔六年度（2024 拆半年）。不是以文件宣稱代替帳號實測；但全市場、歷史下市證券存取權及總使用額度仍未完整驗收，不能把 45/min 本機保守限制當作付費方案權利。
4. 原始日K adjusted=false；成交量為股、成交金額為元。Fugle 日K櫃買量可能包含鉅額交易，與排除此交易的官方量不可直接判成來源衝突。原值、來源及 SHA 分開保留；不覆寫其他來源。
5. 2021～2024 兩市場年曆共 8 次正常匿名 HTTP 200。修正 TWSE 僅結算不交易的句子解析，保留 2023 年最後交易日仍開市；parser 版本 official-calendar-v4-scoped-settlement-sentence。舊 as-of 版本保留。年度表並非臨時休市完整證明。

官方參考：[TWSE 歷史行情](https://www.twse.com.tw/zh/trading/historical/mi-index.html)、[TWSE 使用條款](https://www.twse.com.tw/zh/terms/use.html)、[TPEx 歷史行情](https://www.tpex.org.tw/zh-tw/mainboard/trading/info/mi-pricing.html)、[TPEx 使用條款](https://www.tpex.org.tw/zh-tw/gtsm_disclaimer.html)、[Fugle 日K契約](https://developer.fugle.tw/docs/data/http-api/historical/candles/)。本報告的條款查核不代表取得新增服務或第三方資料再散布權。

## 真實下載與逐批保存

每列是 TWSE 2330／TPEx 6488 各自的結果。原始回應保留實際 requested_at、received_at、未調整參數、HTTP 狀態、SHA256；不保存請求標頭或 API Key。

| 請求窗口 | 各股收到根數 | 兩股合計 | 新增研究庫 | 本輪狀態 |
|---|---:|---:|---:|---|
| 2021 全年 | 244 | 488 | 488 | 年度預定交易日一致，入庫完成 |
| 2022 全年 | 246 | 492 | 492 | 年度預定交易日一致，入庫完成 |
| 2023 全年 | 239 | 478 | 0 | 缺年曆 08/03，原始收據保留，待補臨時休市證據 |
| 2024 上半年 | 117 | 234 | 234 | 入庫完成；閏年拆批，未放寬小於365日限制 |
| 2024 下半年 | 125 | 250 | 0 | 缺年曆 07/24、07/25、10/02、10/03、10/31，待獨立休市證據 |
| 2025 全年 | 243 | 486 | 444 | 各已有21根同來源，重用42根，不重複插入 |
| 2026 至11/20 | 213 | 426 | 0 | 缺年曆 07/10、10/23，原因未完整核實，暫不提升完整批次 |
| 合計 |  | **2,854** | **1,658** | 僅兩股試跑，不是全市場完成 |

2,854 為原始回應紀錄數，1,658 為研究價格庫新增數，兩者不可相加當作獨立資料。2024 下半年第一次在 HTTP 前被 SHARED_PROVIDER_COOLDOWN 拒絕，實際出站0；保留該失敗紀錄，等待原冷卻後用新紀錄重試成功。沒有刪除或重建共享控制檔。

2023/08/03 已找到 TWSE 2023/08/02 正式休市新聞稿；尚未取得可同等支持 TPEx 的獨立證據，也尚未將附加證據接入年曆版本契約，因此未擅自刪除日期。其他年份缺日亦不靠「兩股都沒有價格」推定休市。

收據在 work/v3-private-*-price-receipts-*，只留本機、不隨交付副本散布原始供應商資料。成交金額目前保存於原始 JSON，並由批次 plan 的 price_receipt 指向；**尚未新增型別化 turnover 欄位**，使用時須依交易日期讀取該收據。沒有以缺欄位補零。

## 回補前後實際研究庫與年度覆蓋

研究庫：work/v3-cached-price-observations.sqlite3。開始前 8,288 筆／1,969 檔，2025-03-03～2026-11-20；本輪後 **9,946 筆／1,969 檔，2021-01-04～2026-11-20**。先前報告的 8,208 是更早檢查點，沒有當成這次基線。

| 年度 | TWSE觀測筆數／股票數 | TPEx觀測筆數／股票數 | 說明 |
|---|---:|---:|---|
| 2021 | 244／1 | 244／1 | 兩檔完整年度預定日驗證 |
| 2022 | 246／1 | 246／1 | 兩檔完整年度預定日驗證 |
| 2023 | 0／0 | 0／0 | 478根在原始收據區，未提升 |
| 2024 | 117／1 | 117／1 | 僅上半年入研究庫 |
| 2025 | 955／21 | 386／5 | 含既有不同來源；獨立股日為927／357 |
| 2026 | 5,435／1,086 | 1,956／883 | 含既有不同來源；獨立股日為5,416／1,937 |

觀測筆數不是跨來源去重後的股日數。最新詳細報告 work/v3-history-coverage-final-20261122.json 逐市場、股票、年度、來源列出實際日期、額外版本、OHLC/量異常、零量、缺量、年曆候選空白與年曆外日期。實際價格／量異常0、同來源同日額外版本0。不同來源可能口徑不同，全庫跨來源衝突解決尚未完成；本輪提升批次逐筆比對同來源舊值，無衝突才入庫。

**全市場覆蓋率為 null，不能報100%。** 原因是歷史普通股生命週期分母尚未認證；當前可搜尋1,969檔不是2022～2026曾掛牌的全集。報告中的 unclassified_scheduled_absences 不等於真正來源缺漏，還需要 IPO、下市、轉市場、停牌、零成交及臨時休市證據。歷史下市／下櫃完整涵蓋尚未通過。

## TEJ 9份原始資料與存活者偏差

桌面「台股2021資料」實際有9份 UTF-8 BOM CSV，並非 xlsx。本輪只讀取檔頭、雜湊及必要生命週期欄位統計；沒有修改或重新蒐集。原始檔有電話、信箱等欄，未將其資料列複製進交付。

公司主檔3,588列的目前狀態全部為 Current，不能解讀為目前全數掛牌。TSE 1,067、OTC 898，另有未公開、公開、興櫃、創新板等；380列同時有TSE／OTC上市日期。主檔也含晚於本次11/20截止的上市／下市日期，必須按時間切片，而非直接套用今日狀態。尚需普通股種類、轉市場、歷史代號及下市身分驗證，才可擴為無存活者偏差的全市場批次。

## 可續傳、錯誤與實際驗收

- 新增 market.services.research_history_receipts：無HTTP、無ORM；驗完整來源URL／市場／代號／未調整／SHA／真實取得時間／OHLCV／完整年曆窗口，再重用 sync_daily_batch 原子寫入、job lease、cursor、版本。來源衝突不覆寫、不默默跳過。
- 新命令 promote_research_history_receipts：預設dry-run，明確 --execute 才寫隔離研究庫；--max-batches 1～10，逐批保存。它是**已收到收據的離線續傳**，不宣稱可自行下載所有股票。
- 2021先只提交2330的244根後停止，再執行同一清單：2330為already_complete、6488新增244。再次重跑新增0、額外HTTP0、研究檔案SHA不變。此為受控批次停止／續傳，未宣稱已測突然斷電。
- 新增 audit_research_history：SQLite mode=ro，游標依單股／單來源／年度串流；單組最多366個日期，不將全市場多年OHLCV一次載入記憶體。原始JSON每批限1MB。
- 原429／逾時／來源冷卻／共用lease機制繼續使用。403股利冷卻未繞過。本輪沒有重新設定quota；來源異常批次停止，不以格式錯誤無限重試。
- 最新雙環境完整測試結果及安全查核列於 work/v3-history-final-evidence-20261122.json（完成時更新），初輪缺省pytest暫存目錄權限錯誤保留；改用work內獨立basetemp並停用pytest快取，沒有改鬆資料規則。

實際命令範例（在專案根目錄，以具依賴的Python執行，不需Activate.ps1）：

```powershell
$env:DJANGO_SETTINGS_MODULE = 'config.readonly_acceptance_settings'
python manage.py promote_research_history_receipts --archive work/v3-cached-price-observations.sqlite3 --calendar-archive work/v3-calendar-observations.sqlite3 --receipt-manifest work/v3-2021-two-stock-acquisition-20261122.json --receipt-root <該次原始收據資料夾> --max-batches 1 --execute
python manage.py audit_research_history --archive work/v3-cached-price-observations.sqlite3 --calendar-archive work/v3-calendar-observations.sqlite3 --since 2021-01-01 --until 2026-11-20 --output <新的未存在報告路徑.json>
```

## PIT、標籤及第一次訓練的最小剩餘條件

所有本輪歷史回補 retrieved_at／first_seen_at／available_at 都為2026/11/22實際取得或處理時間，source_published_at 沒有證據則為null。分類為 **C：事後結果／待證歷史重建**，不是A類原時點封存或已認證B類歷史PIT。年曆今天取得也不冒充2021取得。新增合格歷史PIT特徵0。

3日／5日正式觀測標籤archive尚未建立，各ready／pending／blocked已保存紀錄為0／0／0，**不是零個資料阻礙**。首次新契約訓練樣本0，fit及獨立OOS未執行。日K不足以替代公司行動完整覆蓋、持有期可交易性、漲跌停／成交條件、費稅滑價及適用含息基準。TEJ檔案存在不等於已完成adapter與逐持有期核算。

依序下一步：

1. 用官方臨時休市與來源缺漏證據釐清已保存的2023／2024H2／2026批次，接入可追溯版本；可重用原始回應，毋須重下。
2. 完成歷史普通股生命週期對照與現有方案使用範圍／配額查核；再按實際缺口、來源允許頻率擴大股票池。現階段不開數千次無人HTTP。
3. 把TEJ既有行動／停復牌／基準資料經白名單欄位接到原ResearchReturnEvidenceStore，驗完整期間；不碰含個資欄位或原檔。
4. 認證歷史PIT重建，使用原ResearchObservedLabelStore／build_realized_inputs／build_initial_cash_dataset；原目標與獨立absolute版本不混合，不降低門檻湊樣本。
5. 2026前瞻觀測與P6資料／預測／成熟結算／候選訓練繼續維持既有安全隔離。新增明確Fugle來源排程腳本已完成測試，但4個新排程尚未註冊，不宣稱自動鏈已全通。

## 相容性與回退

8125網址仍為 http://127.0.0.1:8125/ 。本輪發現先前背景程序已不存在，使用既有ops/p6-db.ps1啟動原33308資料目錄，再用ops/p6-local.ps1以fugle／ReadOnlyAcceptance啟動；沒有初始化或替換資料庫。最終十二項HTTP回歸全200、唯讀標頭：首頁、health/ready、雙市場搜尋、熱門股、兩股歷史、V3覆蓋／總覽、新聞、2330報價。報價為FugleRestProvider，最後交易日11/20，今天16:59:24實際取得，非Fixture；今日為週日，不把收盤報價說成正在盤中。首輪受共享冷卻的503保留，後續恢復，沒有補造價格。本輪未重做視覺瀏覽器驗收。

正式native連線 transaction_read_only=1，恢復啟動後前後29表聚合筆數相同。價格只append隔離SQLite；TEJ九檔原SHA不變。回退生產碼使用work/v3-history-2021-before-20261122及work/v3-source-automation-before-20261122備份，不刪歷史研究資料、不回退重設共享配額、不覆蓋模型。新來源排程尚未啟用，無新增需移除的Windows任務。
