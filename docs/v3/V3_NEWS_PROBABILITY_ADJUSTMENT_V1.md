# CORE NPA v1：新聞獲利機率修正（研究模組）

2026-12-05。只提供獨立研究演算法，沒有修改 CORE V1、網站、MySQL、資料庫、原排程、行情擷取或定價。基底 b9081d4 為 GitHub 已公開至本儲存庫的新聞 V1；使用者回報的 V2 本機工作尚未推送，故採獨立分支，不猜測 V2 實際欄位，不直接接入正式服務。

## 模型與輸出

原始條件淨獲利機率 p0 不變。每個具有確認時間、合法研究權限、已核對事件身份及新增資訊的故事只計一次。正負強度分開累計，以 log1p 壓縮，避免新聞數量無限放大。互相矛盾或撤回故事暫不納入。來源故障、無有效事件、資料不足或候選版本不符，都保留原機率。零與未知不同；不以新聞決定出價。

候選模型：logit(p_candidate) = logit(p0) + intercept + beta_plus * S_plus + beta_minus * S_minus。純機率校準基準只含 intercept；兩組在相同有有效新聞的訓練樣本擬合，沒有有效新聞的列兩組均原樣回傳 p0。候選 L2 logistic offset fit 使用標準函式庫，不需要新依賴或 GPU。正負係數不強迫方向。

候選假設固定：直接關聯 1、供應鏈 0.5；重大性 low/medium/high/major = 0.25/0.5/0.75/1；開盤半衰期 24 小時、盤中 60 分鐘，最多七日。這些是待驗證特徵設定，不是股價影響係數。L2 penalty 0.05、300 步。不得以這些假設宣稱市場效力。

## V2 接線契約

market/services/news_probability_adjustment.py 為純函式研究模組。V2 接線前請重查本機實際欄位，建立最小只讀 adapter；不可直接把 V1 PIT 輸出當成新證據或捏造確認時間。

- news_signal(record, snapshot)：snapshot.schema = npa-evidence-v1，coverage = usable 代表 adapter 已按實際來源健康、時效及權利政策檢查，market/symbol/as_of 必須符合原預測 cutoff。events 每筆必須含 market、symbol、source_key、event_id、story_id、received_at、available_at、confirmed_at、published_at、research_eligible、identity_verified、novel_information、evidence_strength、relation、materiality、claim_status、direction_score。published_at 為新增實質資訊原始發布時間，不是重刊時間；story_id 必須有可核對跨來源身份。confirmed_at 為真實提交後確認時間。方向未知保留 null；來源不足不得用假資料補。adapter 須在預測截止前取得已確認快照，並以獨立研究帳本保存 forecast_id、輸入雜湊、取得及實際生成時間；不得將事後重建冒充當時預測。撤回及更正須由 adapter 提供完整相關故事版本。
- matched_pair(record, snapshot, horizon, as_of=...)：僅原始前瞻 CORE 紀錄與成熟結算，同一進場價格、3/5 日標籤與既有扣費口徑。盤中要求嚴格穿價，不代表實際成交。開盤採實際開盤價。调用端必須先驗證原帳本、交易日曆、來源雜湊及快照完整性，不能信任任意外部 dict。
- evaluate(pairs, validation_start=..., as_of=...)：每個市場、股票、預測種類、publication_mode、持有期、模型及校準版本獨立；每交易日等權，訓練標籤須在驗證截止前成熟且持有期不跨界，剔除跨訓練/驗證重疊故事。比較 CORE、單純校準及新聞候選的 Brier 和 Log Loss，並分報全部驗證列和有效新聞列。初始 readiness 下限為訓練 60 日、驗證 30 日、有效新聞 20/10 日、兩側有效新聞樣本皆有正負標籤。這是保守研究啟動條件，不是自動發布標準。無樣本時係數為 null。
- research_preview(record, snapshot, horizon, report=...)：win_probability 永遠保留 CORE；只在同 scope、較早研究報告及有效新聞下另回 candidate_win_probability，status=research_only 不代表通過實盤驗證。無有效報告時不產生修正值。報告應保存於本機隔離帳本，不上傳私人資料。任何網頁正式發布需後續前瞻驗證、版本批准及相容的 joint-win probability/收益統計處理；目前不發布。

## 驗收及未完成

隔離 Python pytest：10 passed（測試只依賴標準函式庫及 pytest）。涵蓋重複故事、混合方向、撤回、PIT 未來/缺失確認、跨股票、無新聞 0/1 機率精確不變、原價格不改、嚴格穿價及成熟標籤、零樣本阻擋、合成資料的訓練/驗證分割與候選時鐘/版本守門。合成資料僅測試數學程式，不是 2330 回測。

尚未有真實新聞配對或已估計係數；V2 本機 adapter、完整專案回歸、實際運算成本、前瞻樣本與 UI 整合皆待本機核對。沒有設定人工勝率加減幅度，沒有新增新聞請求。正式價格及原機率均不受此研究提交影響。
