# 2330前瞻研究接線與固定C1候選驗收

更新：2026-11-23T04:02:34.825181+08:00；沿用Goal Master及補充路線圖，原P0～P6仍IN_PROGRESS。此報告更新03:11檢查點，舊成本受阻及model-free記錄保留為歷史。
## 本輪完成與未完成
補充步驟1基準收尾已通過；步驟2歷史工程鏈及20:00/21:00既有任務接線已通過；步驟3固定C1研究比較、2025確認及並行shadow候選完成。首筆自然20:00預測及成熟結果仍PENDING_OBSERVATION，不能以手動入口exit0替代。未指定其他股票，沒有自行挑選3～4檔或批次全市場訓練。

原1183訊號、A=1110/1106、訓練695/693、驗證183/181、原校準40/38、已曝光2026歷史評估168/164保持原版本；B/C仍0。新C1保留原單股價格特徵、volume_ratio=0/volume_missing=1策略及精確現金標籤；無新增2026評分或調參。研究fit不等於可信交易回測或正式驗收。

## 成本與未來適用窗
原固定cost/tick版本止於11/20，是專案核驗窗口而非費稅法律到期。重用已留存的官方來源原件，核對TWSE公告高價普通股tick 5→1於2027/07/05生效及財政部一般股票證交稅3‰，新增11/23～12/31版本。新target保留commission .001425、discount10、minimum20、sell_tax .003、slippage0及1000股研究情境，不冒稱券商實扣或成交認證，不改舊target/SHA/結果。

- TWSE原始公告：https://www.twse.com.tw/staticFiles/news/news/tsecnews/8a8216d6a19afd9c01a1edd070c8053b.pdf
- MOF原始稅率：https://www.etax.nat.gov.tw/etwmain/tax-info/understanding/tax-knowledge/rwG2M1N
- 來源原件SHA及真實取得/審核時間：`work/v3-forward-cost-review-20261123.json`；validator固定body SHA，內容變更失敗關閉。

四個runtime皆實際註冊時起30天有限試行，並受12/31成本窗口限制；到期不能默默續期。基礎權重/原fit時間未改，register→shadow，servable=false。兩期限成本/未來日曆preflight missing=[]。

## 真實暖機來源與日曆
即時官方日線僅有最新一日，既有TWSE_MI_INDEX_ALLBUT0999已留存1182根2330日K。加入明確、限TWSE2330凍結runtime的same-market-official-raw-facts-v1，逐日保留來源、取得時間、可得時間與SHA；同日優先主來源，價差衝突直接阻擋，不將Fugle或回補來源冒稱即時官方。不重新下載日K。原始量仍保存，但凍結模型不使用未核實時序的全日量。

以一次受控匿名請求保存TWSA公開歷史表：https://www.twsa.org.tw/F01/F011.html 。其明文指出2026/07/10與10/23集中市場休市；10/23的公告列於10/28，故標示post-event market-association reconstruction，並非原始事前交易所公告。新日曆revision的available_at為2026/11/23實際取得時點，沒有回填歷史first_seen；舊2026 frozen cohort與績效不重算。`work/v3-2026-closure-review.json`保留原文支持句、來源SHA、發布日及真實取得時間。原官方事前公告規則未放寬，新增窄範圍事後補證類型。

純預覽而非預測：既有21日暖機檢查現在只缺尚未發生的2026/11/23當日日K。preview未保存為事前特徵或自然預測。資料若未在20:00前到站，排程應明示blocked/missed，不能隔天補抓後冒充前晚已取得。

## 固定C1完成，不增加搜尋
先前已凍結C0 L2=.5/1、C1=5/10，三個2023/2024內部fold合計36 fit。其配對10交易日區塊bootstrap（500次、seed20261123）ΔBrier：3日−.001255613，95%區間[−.002352455,−.000149153]；5日−.003141085，[−.005398561,−.001154057]。這是既有研究資料內比較，不證明可交易優勢。

本輪同一固定C1於原2022～24訓練成員fit Logistic、報酬Ridge及風險Ridge，兩期限共6 fit，0校準器。scaler均與原凍結訓練matrix完全一致；逐筆label_end purge與5官方交易日embargo保留。2025已曝光，僅作確認，不是盲測；原校準期只作diagnostic，沒有Platt重訓。2026新模型評分0筆，沒有挑選測試結果。

|期限|C0 Brier|C1 Brier|C0 LogLoss|C1 LogLoss|C0 Ridge RMSE|C1 Ridge RMSE|
|---|---:|---:|---:|---:|---:|---:|
|3日|0.249271012|0.249004879|0.691800717|0.691239542|0.028038947|0.028041827|
|5日|0.247259558|0.247035743|0.687575600|0.687128427|0.036639106|0.036640172|

分類損失略改善，Ridge連續報酬RMSE略變差，兩者均如實保留。沒有宣稱高勝率或整體優於所有基準。C2因無核准新增PIT特徵版本而BLOCKED_DATA，不臨時換特徵、抓新TEJ或加方法。所有新舊Ridge及原模型保留。

固定finalist：`work/v3-2330-final-challenger-7da9c9514288/`。pre_score_manifest在成績前封存；3d/5d報告分開、包含原始模型、2025逐筆衍生輸出、資料成員與來源指紋。有限候選不是正式模型。

## 真正接入的既有任務
- 20:00：`TWStock-V3-Research-204D813C5BD6-Prediction-TWSE`，同一工作選定C0/C1×3/5共4份凍結研究身份，只建一次當日features；不在HTTP或啟動流程fit。實跑owned入口為waiting/signal_not_reached，0 features/predictions、0 HTTP、0 MySQL。任務XML/觸發器未改；更動僅有經驗證且備份的owned配置。
- 21:00：既有Maintenance-evaluate-TWSE設定per_prediction_exact_cash_targets與2330已核對來源。修正合併來源讀取：Composite coverage不能冒充有事件；必須使用Composite2330Actions連回19筆股利/11筆資本原始ledger。當日交易限制仍按ReviewedCashEvidence，UNKNOWN不能變true。模型無關觀測缺cost不得假設費率。固定symbol SQL範圍先於limit，不讓其他股票佔用本次配額。實跑no_inputs、0新增標籤/結果，無fit/HTTP/MySQL。
- 既有data_sync、每週報告及monthly retrain保留。本輪未宣稱monthly retrain以本C1自動替換正式模型，也未將其他契約/市場改成absolute。

四版本model_id分別2330-raw-logistic-runtime-v1及2330-C1-logistic-runtime-v1，並行而非覆蓋。配置/原版本備份及激活證據在work/v3-*-activation-evidence.json。重新載入/重複查看API不fit。

## 實站與安全

8125重新載入當前原始碼，13項HTTP均200，查閱API每期限各有兩個selected runtime且cost_calendar_preflight_ready。最後2330報價來自FugleRestProvider，2000.00、成交日2026/11/20、最後成交13:30台北、market_state=closed；真實取得時間見live evidence。不是Fixture或偽造盤中價格。本輪沒有新瀏覽器視覺驗收。正式MySQL session readonly=1，29表聚合筆數與原基線相同；無migration、權限改動、正式寫入或新聞writer啟用。

## 測試與可重現命令
- Python 312: 1017 passed、52 skipped、10 warnings、240.9秒；work/v3-parallel-full-312.log。
- Python 310: 1017 passed、52 skipped、10 warnings、244.41秒；work/v3-parallel-full-310.log。

52項是本次沒有執行的opt-in隔離MySQL套件，不能冒充本次通過；10項既有CheckConstraint deprecation保留。並行/凍結wrapper專項38 passed；原source adapter修復專項29 passed。初輪測試fixture方法/欄位錯誤、成本原文3‰解析與PowerShell UTF8設定讀取失敗都有舊log保留，均未以更改研究答案處理。

```powershell
# 在專案根目錄；只選凍結候選，無fit
.\work\v3-qa312-env\Scripts\python.exe work\v3_2330_parallel_activation.py
# 既有owned任務入口，未到20:00會waiting；不是製造預測
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ops\v3-daily-prediction.ps1 -Action run -Exchange TWSE -ConfigPath "$PWD\work\v3-daily-prediction-twse.json"
```

查閱：http://127.0.0.1:8125/ ；研究觀測 `/api/v3/research-observations/2330/?horizon=3d`、`5d`；舊歷史研究 `/api/v3/experiments/2330/?horizon=3d&probability_method=raw_probability` 保留。歷史重播與自然觀測分欄，未把工程fixture或結果後重算混入prospective。

## 回退與限制
退回baseline2：從work/v3-daily-prediction-before-parallel-*.json核對project/scope後恢復owned配置；停止該既有任務則使用ops/v3-daily-prediction.ps1 -Action disable -Exchange TWSE。evaluate對應備份work/v3-maintenance-before-*.json及專用disable。不要刪registry、舊報告或研究archive，不修改正式DB。無人工審查不延長cost/runtime效期。

shared calendar加入新revision後，舊whole-file archive SHA自然不同。凍結cohort報告/成員仍以原不可變packet及manifest驗證；不要篡改舊summary SHA或強迫舊prepare重新產生相同答案。新cohort需新audit與版本。完成的bounded實驗重跑先核對completed/registry，fit=0。

## 接回原Goal的未完成工作
- 自然20:00事前預測、每日來源真正到站及首筆3/5成熟結算尚待實際時間；當前waiting/no_inputs不能當端到端自然通過。未來action/constraint覆蓋若不足仍須blocked，不強制absence/true。
- 原含息超額契約的基準端點與完整交易執行證據仍缺，absolute研究不代替其正式驗收。
- 盤中M1缺合格歷史/前瞻分鐘PIT樣本；不得拿盤後成果代替。M2已有日K研究情境，真實限價成交/持倉/資金證據仍缺；日低觸價不保證成交。
- 新聞P4保存/去重/更正核心已有工程，歷史PIT同樣本消融尚無足夠合法內容及時點；不重抓今日新聞冒充2025已知。
- 長期P5已有標籤/特徵/研究核心，完整歷史公告版本、成熟6/12月行動與含息產業基準仍待補證，未有合格長期fit。
- 補充步驟4待使用者固定其餘股票，不自選；其他安全獨立工程可繼續。完整P0～P6仍IN_PROGRESS、research_only、正式推薦關閉，沒有以本輪接線替代總目標。

