# 2330歷史驗證接線與首次真實研究 fit 驗收

產出時間：2026-11-23T00:32:11.854481+08:00（台北）。

## 結論
三項接線已完成至A級研究用途；Logistic、Ridge已真正fit，3日／5日各有1,110／1,106筆合格研究樣本。B可信策略回測、C完整正式驗收均為0。正式推薦維持關閉。這不是已驗證的投資勝率。

## 三項修復與來源界線
1. 歷史PIT：載入並核驗TWSE 2021-12-07歷史營業細則原文、歷史版本標示與SHA，依第3、11、58條的公開成交價格事實，建立獨立版本的T日20:00價格特徵重建。2026實際取得、first_seen_at保持原值；精確逐日公布時間仍為null，沒有把20:00上界冒充實際公布時刻。原始歷史修訂版本未獲證明；僅適用重建研究。全日成交量發布範圍未證明，特徵volume_ratio=0、volume_missing=1，原始成交量不修改。
2. 公司行動：11筆TEJ資本形成與1,427日日股數路徑的11次變動逐項核對，含週日登記、RSU發行、庫藏／限制員工股註銷；兩筆有1千股報表精度差異，保留旗標。這些改變公司總股本，未改變既有持有人股數或現金，factor=1、cash=0；不宣稱沒有稀釋。未知類型與缺欄不視為0。再獨立重解析原台積電普通股股利頁，與19筆現金股利核對，建立版本化、限定來源範圍的合併coverage。沒有以「11筆」直接證明完整。原有19筆股利、未知初版與修訂都保留。
3. 交易狀態：保留TEJ原始下一交易日漲跌停證據的tradable=None；新建可追溯的「條件式開收盤現金標籤」證據，加入官方股票指定期間無停牌紀錄查詢、正向控制查詢、實際未鎖死成交印價與足額日量，生成1,179筆研究約束。不是直接None改True；未標示處置／全額交割不等於證明不存在，也不證明排隊成交或券商資金可用，所以不升B。2025-04-07、04-10鎖死價仍UNKNOWN。

來源：
- [TWSE歷史規則](https://twse-regulation.twse.com.tw/TW/law/DAT06.aspx?FLCODE=FL007304&FLDATE=20211207&LSER=001)，原文SHA `6d2d4f4caf7e387051dccf2f16bffce13dadc84c300203c93a6beb2d5af40ace`。
- [TWSE歷史暫停交易入口](https://www.twse.com.tw/zh/trading/historical/twtawu.html)。指定2330、2022-01-01～2026-11-20回應HTTP200無登錄事件，SHA `8552d598025ea080221662781120365fb435870e246dafd869d31740de72be2b`；全市場2026-11正向控制有1筆，SHA `a6c8e3f894d2bea4435fae02bfb104948c8588c3056d27523725b2008938cfd8`。僅2次有鎖、有12小時冷卻的原始查詢；無繞過限流。
- [台積電普通股股利](https://investor.tsmc.com/chinese/dividends)，沿用先前封存原文，SHA `9a13c66c71910134ae71c5ebdea48ba72e42d433d99fd3b241460082fe0ce23e`。沒有重試原先403，也沒重新下載日K。
- TEJ資本形成／日資料原始XLSX留原路徑，查詢範圍標題與各檔SHA記於本機來源審查；本交付不複製授權原始資料。

## 逐筆資格與修復前後
原始1,183筆訊號，每個期限全量審查，共2,366筆，沒有先跳過不利結果。

|項目|3日|5日|
|---|---:|---:|
|修復前A/B/C|0/0/0|0/0/0|
|合格價格特徵|1,120|1,120|
|已成熟且現金標籤可核驗（未必有合格特徵）|1,170|1,164|
|修復後A MODEL_TRAINABLE|1,110|1,106|
|B BACKTEST_ELIGIBLE|0|0|
|C FULLY_VALIDATED|0|0|
|未成熟診斷|3|5|
|2022–2024 A候選|703|703|
|2025 A候選|239|239|
|2026 A候選|168|164|

下表是多重阻擋原因，不能相加當作排除總數。BENCHMARK只阻擋C，不再阻擋A。ACTION的3／5筆屬截止日後未成熟路徑，不是所有股利仍缺漏。

|原因|修復前3日/5日|修復後3日/5日|
|---|---:|---:|
|PIT|1183/1183|63/63|
|交易狀態|1183/1183|13/15|
|公司行動|1183/1183|3/5|
|歷史成本日期|726/726|0/0|
|含息基準（C）|1183/1183|1183/1183|
|其他日曆路徑|15/25|6/10|

逐筆JSONL與精簡CSV：`work/v3-2330-qualification-after-20261122T161417/`。原始前狀態：`work/v3-2330-qualification-before-20261122T141049/`。各階段capital→pit→full皆有獨立重跑summary/log；第一阻擋與交集在summary。仍未處理2026-07-10、10-23的官方日曆／全來源缺價不一致，未擅判休市；相關窗口排除並保留原因。價格原文缺2023-12-08的窗口未混接來源，歷史規則可得性之前的窗口也不合格。

## 真實研究訓練
沿用原Logistic、Ridge估計器，訓練2022–2024，2025依時序切驗證與最後20%校準；邊界按實際標籤出場日purge，再留5交易日embargo。2026僅凍結後歷史評估；因先前已接觸2026資料，不稱新盲測。2025校準期間的結果是樣本內校準診斷，不是OOS。

精確目標沿用原raw-cash結算核心，獨立版本`short-absolute-net-return-raw-cash-v1`只使用個股絕對現金總報酬，不冒充原`short-total-return-raw-cash-v2`的含息超額目標；原v2保持不變。模型同時學習淨報酬正值機率與連續淨報酬／下檔，不以簡化漲跌價格替代成本後標籤。固定研究成本：1000股、買賣佣金0.001425、10折、最低20元、賣出稅0.003、滑價0；這是券商情境而非實際帳戶費率，也不是已驗證的零滑價成交。除息權益及發放日期分開，不重複計價。

|期限|實際fit訓練|驗證|校準|2026歷史評估|模型版本|
|---|---:|---:|---:|---:|---|
|3日|695|183|40|168|v1-80b4da172970a50ace1d|
|5日|693|181|38|164|v1-238098a793c004832d4f|

每期限實際fit：Logistic 1、Ridge淨報酬1、Ridge下檔1、機率校準器2。首次3日模型已凍結後，ML浮點指標誤用嚴格現金序列化器而停止；修正為限定研究指標的有限浮點序列化，不放寬現金精度。重跑3日凍結權重逐項相同比對，保留原檔與首次失敗紀錄；沒有用2026結果改參。完成後再執行同版本，全數沿用，fit=0、feature新增0、label新增0。

## 2026歷史評估（不是可信策略績效）
Brier與LogLoss越低越好。模型均不優於簡單訓練頻率基準，沒有證明預測優勢。

|期限|模型|Brier|LogLoss|ECE|
|---|---|---:|---:|---:|
|3日|logistic|0.282921|0.763326|0.181178|
|3日|ridge_calibrated_score|0.282727|0.762880|0.180991|
|3日|training_frequency|0.259691|0.712858|0.098625|
|3日|training_momentum_frequency|0.258239|0.709870|0.101595|
|5日|logistic|0.295186|0.791505|0.193873|
|5日|ridge_calibrated_score|0.280130|0.755281|0.180268|
|5日|training_frequency|0.257897|0.709010|0.101374|
|5日|training_momentum_frequency|0.257901|0.709017|0.101200|

|期限|條件式標籤正報酬比例／區塊95%區間|平均淨報酬／區塊95%區間|平均持有期最大不利幅度|最差單筆不利幅度|
|---|---|---|---:|---:|
|3日|50.60%／[42.86%,58.33%]|0.0231%／[-0.3841%,0.5087%]|-1.86%|-8.89%|
|5日|54.88%／[43.90%,65.85%]|0.5325%／[-0.1970%,1.4932%]|-2.31%|-10.28%|

上述正報酬比例是同一批條件式標籤的市場事後比例，各模型共用，不能說成模型選股勝率或機率可靠度。區間依既有10個訊號日區塊、500次bootstrap，單一股票與重疊持有期仍有依賴／小樣本限制；均值區間含0。未進行獨立測試集調參。沒有B級成交證據，策略勝率、成交率、策略最大回撤均未宣稱；逐筆低點財富下界不是投資組合回撤，不能把重疊樣本複利。未具含息基準，沒有超額報酬或正式發布驗收。

## API與實站
網站 http://127.0.0.1:8125/ 。新唯讀結果API：
- http://127.0.0.1:8125/api/v3/experiments/2330/?horizon=3d
- http://127.0.0.1:8125/api/v3/experiments/2330/?horizon=5d

實站兩者HTTP200，總332筆，含歷史訊號時間、當前實際計算時間、版本、預測機率、連續淨報酬估計與實現條件式標籤；`not_original_live_prediction=true`、`servable=false`。API只讀已存registry，不呼叫行情、不fit、不建資料庫，limit 1–200。沒有新增或宣稱AI模型實驗室圖形介面。既有model-status的published_models=0、site_recommendation_enabled=false。原服務無自動重載，透過既有ops管理腳本以ReadOnlyAcceptance、fugle模式重啟後才完成實站驗收。Fugle回2330、2000.00、交易日2026-11-20、收盤時間05:30Z、closed；不是當下有成交的即時盤中價，也不是Fixture。

## 測試與安全
- Python 312: 982 passed、52 skipped，147.74秒。紀錄 `work/v3-2330-firstfit-full-312.log`。
- Python 310: 982 passed、52 skipped，152.37秒。紀錄 `work/v3-2330-firstfit-full-310.log`。
- 52項需明確授權的可拋棄MySQL整合測試未執行；10個既存Django CheckConstraint棄用警告。新增測試覆蓋歷史版本查核、回補與可得時鐘分離、未來K／錯來源／缺日拒絕、週日issuer事件不改持有人權益、精確現金序列化不鬆綁、purging與embargo、唯讀API與參數上限。
- 首輪新增測試曾缺少pytest-django的client fixture；改為專案既有Django Client/override_settings方式，非新增依賴。週日測試資料的coverage時鐘未轉UTC，修正隔離測試輸入。保留失敗log，不冒充一次全過。
- 正式MySQL驗證session transaction_read_only=1，29張表筆數與修復前完全相同；未執行migration、DELETE、正式模型發布、調整正式唯讀政策。正式新聞寫入worker維持驗收模式暫停，研究archive可附加。
- 原15筆registry保留，新增2筆不可發布evaluation_report，不覆寫舊模型。原始Excel、日K檔不改寫；沒有新增付費服務、繞過403或限流。
- 實際證據：`work/v3-2330-firstfit-acceptance.json`、`work/v3-2330-firstfit-final-validation.json`、`work/v3-2330-firstfit-formal-readonly.json`、`work/v3-2330-real-fit-idempotent.log`。

## 主要修改與重現
- `market/services/research_public_price_reconstruction.py`
- `market/services/research_2330_capital.py`
- `market/services/research_2330_tradability.py`
- `market/services/research_2330_training.py`
- `market/services/research_2330_results.py`
- `market/services/research_qualification.py`
- `market/services/research_historical_asof.py`
- `market/services/research_corporate_actions.py`
- `market/services/research_total_return.py`
- `market/services/research_return_evidence.py`
- `market/services/research_calendar.py`
- `market/services/trading_costs.py`
- `market/services/research_tej_xlsx.py`
- `market/v3_views.py`
- `market/v3_urls.py`
- `tests/test_research_2330_unlock.py`
- `tests/test_research_historical_qualification.py`
- `tests/test_research_tej_bounds.py`

研究命令（於專案根目錄，使用現有Python）：
```powershell
work\v3-qa312-env\Scripts\python.exe work\v3_2330_qualification_audit.py after --stage full
work\v3-qa312-env\Scripts\python.exe work\v3_2330_train_real.py --execute
work\v3-qa312-env\Scripts\python.exe work\v3_2330_firstfit_acceptance.py
```

首次執行來源接線的專用CLI與原始收據保留在work；不要將上游來源重抓當作必要步驟。訓練器只接受完整實際審計、逐筆SHA、重新可重現的現金結算與特徵，拒絕fixture。回退可停用新增實驗API並忽略新model_id／新研究SQLite，保留全部append-only證據，不需要正式MySQL回滾。

## 剩餘最小工作
首次A研究fit已不再BLOCKED。下一步不是繼續要求下載2330日K，而是釐清2026兩個日曆缺日、來源修訂vintage、處置與全額交割／資金條件、實際可成交假設與滑價，再完成B；取得含息基準、預先凍結的前瞻測試與足夠獨立樣本後才可考慮C。現有結果落後簡單基準，不可發布買進推薦；持續原前瞻證據累積，不能為改善結果重調2026測試集。


## 2026-11-23 02:52 補充路線圖步驟1有限基準收尾

已完整逐節讀取補充路線圖2026-11-23.1（SHA b1e99f35763514052b134cc6a8def2d44112793d4759ab084056df3200b74261）。本輪實際執行 `work/v3_2330_baseline_acceptance.py` 兩次，最後exit=0；未fit、未修改模型或資料來源。第一次新驗收器曾把所有已知缺口一律排除，以及以未正規化UTC字串接成員資料；查明來源後修正驗收器，沒有改原結果迎合檢查。

**步驟1：DONE_VERIFIED，統計RESEARCH_ONLY。** 既有2366筆訊號／期限列唯一；合格A=1110/1106，訓練695/693、驗證183/181、真正校準40/38、已曝光2026歷史評估168/164。各層資格仍分開，B/C=0，predictive_edge_verified/servable=false。使用原逐筆資格、raw候選validation.json與registry，原API/新API全量結果逐筆與所指版本一致，原registry檔SHA前後不變。沒有再fit或開校準搜尋。

新增 `work/v3-2330-baseline-acceptance/qualification.csv`：symbol、signal、feature_asof、entry、label_end、label_mature_at（沿用現金標籤available_at，未證明券商款項交割）、分割成員、使用旗標、排除、purge原因、來源/特徵/標籤/模型版本與資格。比較表與資料manifest在同目錄acceptance.json，原模型/raw/訓練頻率/訓練動能同日期同標籤。

**差異處理：** 2023-12-08有42個特徵窗口列受官方收據缺日影響，這些未進A；8個持有窗口列使用完整Fugle來源結算路徑，保留來源與回補時間，不混接官方路徑，故可保留。2026-07-10涉及40個特徵窗口、8個持有窗口；10-23涉及38個特徵窗口、8個持有窗口，納入A皆0。上述窗口計數跨3/5期限且可重疊，不能相加當獨立股票日；原各1183分母保留。不猜休市、不補價。精確成員既有證據 `work/v3-2330-raw-candidate-20261123T012815/validation.json` 已覆核，未重跑校準比較。

**步驟2：IN_PROGRESS。** 已有研究結果API查閱；讀碼確認既有daily_prediction/shadow/governance/evaluate仍只允許先前prospective full-cash artifact。raw候選為evaluation_report，且absolute契約、價格限定的量缺值策略與full-cash/全量日量特徵不同，不能直接將其改名shadow或繞過guard。固定成本profile及tick版本目前僅核實至2026-11-20，不能默默套進未來持有期。下一項為最小版本化runtime/target接合及明確blocked/skip、歷史重播、既有job依賴接線；不解除原contract或正式發布門檻。自然20:00預測與首筆成熟結果仍PENDING_OBSERVATION。

**步驟3：尚未執行新fit。** 已先凍結有限實驗協議 `work/v3-2330-bounded-improvement-protocol.json`；C0原L2 .5/1、C1固定5/10，2023下半年/2024上下半年內部前推，真正label_end+5交易日embargo；C2無核准新增歷史特徵版本而BLOCKED_DATA，不新增抓取。判準、資料角色、相依區塊區間及最大組數已先記錄，2026不作選擇。待步驟2工程驗收即執行，不等待自然觀測成熟。

正式MySQL無寫入、migration、授權更動或新worker啟用；本輪僅本機研究只讀盤點、逐筆派生報告、API GET及協議封存。最近相關72 passed仍引用其原log，本輪沒有冒稱新全套回歸。主目標及補充步驟1→2→3持續執行中，不宣告P6或全部目標完成。
