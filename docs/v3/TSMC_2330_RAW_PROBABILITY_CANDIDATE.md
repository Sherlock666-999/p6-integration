# 2330原始Logistic機率研究候選驗收

2026-11-23T01:30:21.690979+08:00（台北）

依使用者選定方向建立，不重新探索校準方法、不fit。原始score僅套一次sigmoid；predict_proba輸入直接保留。明確區分raw_probability、calibrated_probability、probability_method。Ridge連續報酬與原Platt候選皆保留。

## 數值驗證
從專案原始逐筆資格證據重新重建既有特徵與精確現金標籤，以已凍結權重產生分數，與包內所有合格日期逐筆score、原校準機率、淨報酬及標籤核對。2025三折原始機率／固定基準、2026原始／舊Platt／固定基準的Brier及LogLoss皆在1e-10相對容差內重現。沒有改報告、測試標籤或參數以迎合結果。

|期限|候選版本|2025原始 Brier/LogLoss|2025頻率基準 Brier/LogLoss|
|---|---|---|---|
|3日|v1-80b4da172970a50ace1d-raw-v1|0.251141044/0.695607957|0.252334210/0.697971309|
|5日|v1-238098a793c004832d4f-raw-v1|0.251351591/0.695773917|0.257012786/0.707235120|

2025為此研究方向的選擇資料，不能再稱為未見樣本。未重跑任何其他校準方法，包內候選排名只作既有研究參考。原Platt負斜率會反轉排序，未發現可證明的套用公式程式錯誤；小校準樣本及方法適合度與程式bug不同。新增的原始機率路徑不宣稱修復可證明的校準器bug。

## 精確purge與embargo
重用原chronological_partition、官方交易日曆及逐筆真正出場日；校準／訓練的label_end必須在邊界前第五交易日之前。重現訓練/驗證/校準/測試筆數3日695/183/40/168、5日693/181/38/164。持有期結束13:30明確匯出，標籤成熟與資料資格由原現金結算器重新核驗；2026-11-20之後未成熟資料沒有進入候選。

包內Q2/Q3的horizon+5合格列間隔不是交易日曆規則。以下列出精確可用的歷史校準fit集合與探索集合差異；原始機率沒有校準fit，所以集合差異不會改變該候選的數值。未藉此重fit包內其他校準器，也不把其探索數值宣稱為專案精確規則驗證。

|期限|fold|探索fit n|精確fit n|精確label_end上限|5日embargo界線|增/減日期|
|---|---|---:|---:|---|---|---|
|3|2025Q2|46|47|2025-03-24|2025-03-25|+['2025-03-19'] / -[]|
|3|2025Q3|104|104|2025-06-23|2025-06-24|+[] / -[]|
|3|late2025|183|183|2025-10-15|2025-10-16|+[] / -[]|
|5|2025Q2|44|47|2025-03-26|2025-03-27|+['2025-03-17', '2025-03-18', '2025-03-19'] / -[]|
|5|2025Q3|102|102|2025-06-23|2025-06-24|+[] / -[]|
|5|late2025|181|181|2025-10-15|2025-10-16|+[] / -[]|

逐筆used_for_fit、used_for_validation、used_for_calibration、used_for_exposed_evaluation、排除原因、signal_at、label_end_at、來源版本見兩份membership.csv及validation.json。布林旗標對應原基礎模型與原校準器的歷史成員資格；新候選沒有新增fit。

## 2026已曝光診斷
|期限|方法|Brier|LogLoss|
|---|---|---:|---:|
|3|raw|0.258556071|0.710851637|
|3|original|0.282921203|0.763326481|
|3|base|0.259691419|0.712857782|
|5|raw|0.263185425|0.719854462|
|5|original|0.295186478|0.791504810|
|5|base|0.257897182|0.709010478|

3日原始機率比舊Platt誤差小，5日仍輸給頻率基準。2025探索性改善篩選未通過，候選evidence_screen_passed=false；沒有交易勝率改善證明，也沒有正式推薦。2026已曝光，不作選方法、方向、參數或門檻用途。沒有挑選進場門檻。

## 程式、API與回歸
- market/services/research_probability.py：可供其他股票重用的顯式輸入／映射契約；拒絕Ridge淨報酬冒充logit、非有限值與隱式二次sigmoid。
- work/v3_2330_raw_candidate.py：只重建、驗證、引用原權重，再附加2份evaluation_report；registry原有17筆artifact SHA保留。
- market/services/research_2330_results.py、market/v3_views.py：原預設platt不變；顯式probability_method=raw_probability讀新研究候選。
- tests/test_research_probability.py：原始機率、負斜率舊版、非法輸入、唯讀API與錯誤查詢回歸。
- 相關pytest：72 passed、10個既存Django棄用警告，無新增依賴。含既有資格、API、2330研究回歸。紀錄work/v3-raw-probability-tests.log。

實站新舊兩期限API皆HTTP200；原版仍回舊版本，新路徑raw_probability回新版。FugleRestProvider報價正常。MySQL session read_only=1，29表筆數與前次驗收完全相同；未migration或改正式模型。沒有執行全市場批次、P6重構或正式買入啟用。

候選讀取：
- http://127.0.0.1:8125/api/v3/experiments/2330/?horizon=3d&probability_method=raw_probability
- http://127.0.0.1:8125/api/v3/experiments/2330/?horizon=5d&probability_method=raw_probability

回退方式：不指定probability_method即讀原Platt報告；新候選只為隔離研究registry附加報告，不能作正式shadow_model或正式推薦模型使用。
