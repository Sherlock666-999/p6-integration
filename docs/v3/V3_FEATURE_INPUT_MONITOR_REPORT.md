# P6 凍結參考特徵診斷驗收

時間：2026-11-23T11:15:51.080364+08:00。依 Goal Master P6.5 接續特徵分布監控；只做2330，既有觀察室使用問題已由使用者確認解決，不新增前端功能。

## 完成與適用限制

新增 market/services/research_feature_monitor.py，接入 research_prospective_monitor.py，再由原 research_weekly_monitor.py／Windows 作業入口寫不可覆寫週報。四個已選 C0/C1×3/5 runtime 各用自己已凍結 Logistic 訓練均值／尺度。沒有重新fit scaler、校準器或模型，沒有重新讀2026測試集調參；原Ridge、舊模型與歷史負結果保留。

每筆已保存事前預測連回 ResearchFeatureStore，核對 feature_sha256、input_sha256、source_cutoff、data_as_of、股票／訊號時間與快照實際建立時間（signal≤created≤inferred≤report_as_of）。validate_shadow_input 從保存的21日價格與日曆原件重算特徵，拒絕未來資料、裸向量與損壞SHA；缺快照／無法讀取／身份不合分開列 missing_snapshots／invalid_snapshots，不當作穩定分布或補0。此診斷只有輸入綁定成功才標 inference_binding_verified=true。既有結果評估與新聞分析不重跑。

規則 frozen-training-standardized-distance-v1：每個有用價量特徵計 z=(x-訓練均值)/訓練尺度，輸出平均z、最大|z|及|z|>4筆數。4個尺度只是固定公開的人工檢查門檻，不是p值、顯著性、獲利機率或經驗校準警報，未用2026選門檻。尺度可能包含原訓練常數特徵fallback，未冒稱已重建訓練分布。保留原 price_only_mask_volume 政策，volume_ratio與volume_missing不列分布偏移評分，不把被遮罩的輸入解讀為模型有效資訊。

少量且重疊的樣本不能證明統計漂移或穩定。本版固定 statistical_drift_verified=false、production_gate=false、servable=false；偏離僅產生 prospective_feature_distance_review_required；缺證據產生 prospective_feature_evidence_incomplete。原無正式可服務模型的護欄保持，未自動發布／停用／替換模型。

## 真實執行

既有ops/v3-weekly-monitor.ps1 -Action run成功；首次新報告、原輸入重跑 existing_report／changed=false，未覆寫舊週報。報告：work/v3-weekly-monitor/2026-W48-e129f1ecd3512ee933fe175928b585d28c7dd2bc0622b07ae51e68f5ce0834d6.json；SHA256=ac0dd8999c4329dc454439cc95fff2277d4d7e19524ef3da9356536c54cb35ea。這是人工呼叫正式作業入口，不稱週日自然觸發驗收。

四個runtime當前事前向量均0，狀態 pending_prospective_inputs，沒有把先前暴露的2026歷史樣本冒充前瞻資料。下次自然20:00預測成功後，同一既有週報流程即可讀已保存向量；若未取得合格訊號仍維持待觀察。無需新增付費來源或API請求。

正式MySQL原生 session read_only=1、29表筆數與基線一致；主要日K／calendar／model registry SHA與分鐘保存前基線一致。fit=0、供應商請求=0、正式寫入=0、migration=0。8125既有Fugle服務未重啟；監控是獨立背景讀取，不在HTTP／AppConfig.ready中執行。這輪沒有新增瀏覽器視覺驗收，不以週報證明查價功能重新驗收；最近HTTP實證仍work/v3-minute-live-20261123T030639.json。

## 測試

相關26 passed；完整Python3.12 1058 passed, 52 skipped, 10 warnings in 177.43s；Python3.10 1058 passed, 52 skipped, 10 warnings in 181.76s。52個隔離MySQL opt-in本輪未執行；10個既有Django CheckConstraint warnings保留。

新增測試獨立算出兩向量z=1與5、均值3、超閾值1筆；驗證遮罩量能不影響診斷，零尺度／NaN／bool／缺欄／溢位／超量拒絕，保存原價格來源重建向量、快照晚於推論排除、SHA損壞排除、缺archive不建立資料庫。原prospective成熟／更正撤回、週報冪等／版本保留一起通過。fixture僅測工程，不當成真實漂移統計。

證據：work/v3-feature-distance-acceptance.json、v3-feature-distance-formal-readonly.json、v3-feature-distance-weekly-native.log、v3-feature-distance-weekly-repeat.log、v3-feature-monitor-target.log、v3-feature-distance-full-312.log、v3-feature-distance-full-310.log。

## 尚未完成及回退

此輪只補P6特徵輸入診斷，不取代完整訓練分布檢定、校準漂移、可成交紙上策略資金回測或正式發布資格。真實前瞻樣本仍需等20:00後逐日累積與3/5日成熟；長期126/252標籤0的限制保持。短期已完成真實fit的結果不變，B/C仍未合格。

回退只需將週報feature_drift恢復not_evaluated、移除prospective_monitor的feature_diagnostics呼叫；新純函式模組可保留或不載入。週報為新增不可覆寫版本，回退不刪除舊證據、不動模型registry／正式MySQL。Goal IN_PROGRESS；繼續原P0～P6剩餘安全工程，不擴股、不追加2026調參。
