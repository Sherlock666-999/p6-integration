# 補充路線圖2330步驟1～3執行驗收

時間：2026-11-23T03:11:06.168631+08:00（台北）；主目標仍active，原P0～P6未宣告全部完成。

## 狀態與原階段對照
|補充步驟|對應|狀態|證據|
|---|---|---|---|
|1 基準收尾|P0/P1/P2|DONE_VERIFIED、RESEARCH_ONLY|baseline acceptance及2366列資格CSV；無重新fit|
|2 最小研究觀測|P1/P6|歷史工程鏈通過；自然推論BLOCKED_DATA/PENDING_OBSERVATION|已凍結runtime、歷史predict/save/evaluate、冪等、實站查閱；未啟用raw模型排程|
|3 有限比較|P2|DONE_RESEARCH_ONLY；C2 BLOCKED_DATA|封存C0/C1單輪36次fit，兩期限均可保留研究挑戰者；未發布|

## 步驟1沿用與核對
2330共1183個訊號日期、3/5日共2366列。A合格1110/1106；實際訓練695/693、驗證183/181、校準40/38、已曝光2026歷史評估168/164。原fit與raw候選沿用，原API/報告/全量結果及label SHA一致。3/5兩份資格及排除原因各有原分母，已知2026兩個缺日窗口不在A。2023/12/08官方來源缺日不代表Fugle也缺：42個官方特徵窗口列排除，8筆完整Fugle持有期結算路徑保留獨立來源。各窗口計數跨期限、有交集，不可相加當獨立樣本。

`work/v3-2330-baseline-acceptance/qualification.csv`含feature_asof、entry_at、label_end_at、來源證據成熟時間、分割、使用/排除/purge原因及版本。`label_mature_at`沿用已驗證現金標籤的available_at，並非捏造券商款項交割時間。

## 步驟2實際接線
新增`daily-prospective-frozen-absolute-v1`，引用既有raw報告及SHA、原訓練時間與固定7日runtime效期，不重新fit。父報告、特徵順序、單股範圍、絕對現金目標均核驗；原full-cash契約不變。研究governance僅candidate→shadow，始終servable=false。直接copy報告改名或改SHA不會通過原guard。

既有daily_prediction、shadow、outcome、result_evaluation增加明確absolute版本派送；不將缺含息基準的absolute結果冒充full目標。即時影子特徵仍保存真實原始量，但此凍結模型推論前將volume_ratio=0/volume_missing=1以吻合其訓練政策，資料原件未改。

用原資格資料重算2026-01初第一個已留存訊號的真實raw Logistic機率及Ridge淨報酬，與凍結報告吻合，附加至既有`v3-prediction-replays.sqlite3`；再用原官方日價／資本行動／交易約束重算精確標籤，SHA與既有實現標籤完全相同，保存獨立outcome。兩期限均settled_research，所有重跑插入0。歷史replay有明確opt-in，沒有將其填入prospective_shadow或自然績效。

首次實跑一度把批次開始時間作為新建回放的as_of，造成回放尚未於該截點存在而被正確拒絕；改用真正保存後的結算截點，沒有倒填created_at。早期隔離重播檔仍留work，後續正式工程驗收沿用既有通用replay archive，不刪舊紀錄。

新API實站可讀歷史結果與自然觀測、成本受阻原因。第一次查閱時發現共用archive有早期`manifest-folds-v1`工程fixture，已加入明確model_id範圍過濾並驗證；原資料未刪，研究入口只顯示2330真實raw版本。

### 目前阻礙與自然觀測
原研究成本profile及明示tick適用窗止於2026-11-20。11/23的3/5日持有期超出此已核驗版本，兩期限preflight均為`holding_dates_outside_verified_cost_window`。這是目前專案契約的適用界線，**不是宣稱交易所費稅於11/20失效**。不能只改日期、保持舊target SHA或捏造到站時間。後續需核對已保存/官方現行規則，另存未來研究成本適用證據及runtime版本；本輪未默默延長。

現有TWSE Windows 20:00任務以status實查為Ready、上次result0；它仍是原model-free配置，不等於已開始產生raw預測。本輪未新建競爭scheduler、未覆寫其模型選擇配置。當前既有controller（真實時鐘）回waiting，等20:00；首筆自然事前預測與首筆成熟結果均PENDING_OBSERVATION，成本受阻需另列BLOCKED_DATA。工程鏈已驗收，故依補充文件繼續步驟3，沒有等待自然資料。完整自動化接線尚未宣告完成。

## 步驟3凍結的一輪比較
協議先於新成績封存：C0 Logistic L2=.5/Ridge L2=1；C1固定5/10，同一組既有價格特徵及量缺值旗標。這裡L2是懲罰係數，非反比C。未搜尋其他校準、樹模型、新聞權重或進場門檻。C2沒有另外已核准的歷史PIT特徵版本，記BLOCKED_DATA，不臨時重抓TEJ。

2023下半年、2024上半年、2024下半年各fold只以更早且已成熟的2022起資料fit，按真正exit_date及5個官方交易日embargo purge；scaler只fit訓練段。C0/C1日期與精確現金標籤相同。無2025/2026新模型成績讀取與調參；2025原配置保留，2026原評估未更動。新fit合計36：每期限3fold×2設定×Logistic/Ridge淨報酬/Ridge風險。原Logistic/Ridge產物保留；函式新增keyword-only penalty，舊預設.5/1完全保留並回歸核對。

|期限|內部區段|train/test|C0 Brier/LogLoss|C1 Brier/LogLoss|C0/C1 Ridge RMSE|
|---|---|---|---|---|---|
|3日|2023-07-01～2023-12-31|348/110|0.220753/0.633581|0.220550/0.632939|0.018392/0.018333|
|3日|2024-01-01～2024-06-30|466/109|0.265089/0.725982|0.264649/0.724727|0.031380/0.031368|
|3日|2024-07-01～2024-12-31|570/122|0.272026/0.739610|0.269091/0.733151|0.032629/0.032541|
|5日|2023-07-01～2023-12-31|346/110|0.251342/0.700826|0.246811/0.690034|0.025527/0.025299|
|5日|2024-01-01～2024-06-30|466/107|0.302086/0.803354|0.300391/0.798999|0.042255/0.042143|
|5日|2024-07-01～2024-12-31|568/120|0.272877/0.741211|0.269720/0.734058|0.042208/0.041936|

配對誤差差值=C1−C0；500次、每fold內10訊號日移動區塊bootstrap，seed20261123，不跨fold抽單筆視為獨立。

|期限|ΔBrier與95%區間|ΔLogLoss與95%區間|改善fold|
|---|---|---|---|
|3|-0.0012556 [-0.002352454526084534, -0.00014915332432524606]|-0.0029188 [-0.005402806161777441, -0.0004036287205205023]|3/3|
|5|-0.0031411 [-0.005398560529332295, -0.0011540574124035343]|-0.0074525 [-0.012732479093728044, -0.003004531049803545]|3/3|

依預先固定判準兩期限均可保留研究挑戰者，沒有自動替換舊版或重新宣稱獲利優勢。這是已曝光開發期間內部前推；區塊法仍有單股、重疊標籤、小樣本依賴限制，未做全新盲測或多輪尋優。配對的是機率誤差，不是勝率增加多少%。Ridge保留連續淨報酬與低點財富風險proxy，各fold另保存MAE、RMSE、風險MAE、AUC、可靠度bins、頻率/動能基準及全量預測。

未建立有成交/資金證據的交易決策；故研究預測涵蓋100%合格fold樣本、正式推薦交易覆蓋0、不提供推薦率1，不能誤讀為策略成交率。不提供虛構投資組合複利、策略最大回撤或交易勝率。C1目前保存為三fold研究報告，尚未將任何fold模型冒充可供未來全期推論的final runtime。

## 實際測試與安全
- 初次相關runtime/結算91 passed；整合103 passed；新增觀測入口相關72 passed。
- 完整Python312：1004 passed、52 skipped、10個既存棄用警告，123.47秒。work/v3-roadmap-final-312.log。
- 完整Python310：1004 passed、52 skipped、10個既存棄用警告，127.57秒。work/v3-roadmap-final-310.log。
- 完整回歸後的最後查閱範圍過濾/成本preflight摘要改動，兩Python各再跑相關33 passed，見v3-observation-final-guard(.log/310.log)。這是最後小改的針對性回歸，不冒稱又重跑全套。52 skipped是需明確啟用的可拋棄MySQL整合，不接正式庫。
- 同一bounded實驗重跑fit=0、使用已封存產物；同一replay/outcome重跑insert=0。
- MySQL session read_only=1，29表筆數與原基線完全相同；無正式SQL寫入、migration、付費來源、API擷取或正式發布。Fugle實站仍真實來源，最後成交如實沿用休市資料。
- 新舊模型與歷史報告不覆寫，research_only/servable=false、published_models=0。

## 查閱、重現與下一步
- http://127.0.0.1:8125/api/v3/research-observations/2330/?horizon=3d
- http://127.0.0.1:8125/api/v3/research-observations/2330/?horizon=5d
- 原raw研究API仍為/api/v3/experiments/2330/?horizon=3d&probability_method=raw_probability（5d分開）。

命令：`work/v3-qa312-env/Scripts/python.exe work/v3_2330_minimal_observation.py`；`work/v3-qa312-env/Scripts/python.exe work/v3_2330_bounded_experiment.py`；既有owned任務狀態用`powershell.exe -NoProfile -ExecutionPolicy Bypass -File ops/v3-daily-prediction.ps1 -Action status -Exchange TWSE`。本輪不新增Windows任務。

下一步：有限比較不再加設定；先處理未來研究成本版本與raw模型/既有20:00任務的安全選擇接線，再作2025既有時序確認及合格final C1影子候選；各自保留明確版本。未指定其他3～4檔，不自選股票；該限制不阻擋其他原V3可獨立工程。原含息、盤中、限價、新聞、長期與正式驗證仍各依原Goal繼續，未宣告全部完成。
