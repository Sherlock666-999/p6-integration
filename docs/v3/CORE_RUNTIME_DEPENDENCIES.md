# 2330 CORE 執行邊界

網站依賴仍是 requirements.txt。離線研究另裝 requirements-research.txt；
requirements-test.txt 已包含兩者。NumPy 只供研究及測試，並非網站啟動的必要條件。

在專案根目錄用研究環境執行下列指令。缺直接相依檔時回報
blocked_runtime_dependencies 並以 2 結束，不得當作有預測或完成結算。

    python work/run_probabilistic_core_cycle.py --phase opening --preflight
    python work/run_probabilistic_core_cycle.py --phase intraday --preflight
    python work/run_probabilistic_core_cycle.py --phase settle --preflight

- 預測與結算依賴原專案的 prospective_v5_shadow_capture、walkforward_event_strategy_v5；
  結算另需 prospective_v5_shadow_settlement。請核對 work/2330-t1-event-risk-20261202/
  或 work/ 既有來源。盤中費用及完整歷史回放另需 work/run_predictability_audit_v1.py。
- 預測需要 work/probabilistic-core-v1/ 的 2330-empirical-v1.json、2330-validation-v1.json、
  2330-validation-v1-mapped-ticks.json。開盤鄰近樣本比較是選用研究，不替代主模型。
- 檔案存在不等於已驗證。結算預檢只看直接相依檔，不執行結算。完整環境仍須逐項驗證
  授權、相依套件、實際日曆、官方日線、分鐘收據、公司行動覆蓋、成本和已凍結版本。
  不以替代模組或模擬資料補齊正式流程；勿把私人證據、資料庫或憑證提交到 Git。

遮蔽重放仍是已曝光歷史的流程驗證。晚於截止才公告的股利不可改變較早報價；
進場日調整若在截止時不可驗證，標為 missing_evidence，不計績效。
沒有已成熟配對時不填零報酬；未滿 20 個交易日不估 20 日區塊區間。
子群指標在子群內按日期重新等權。original 是全原始期間的非配對摘要，
不能據此聲稱改善。新報告與既有結果應分開保存，不改正式價格、權重或帳本。

## 獨立盤中對照

    python work/run_probabilistic_core_cycle.py --phase intraday --preflight --compare-exact-q65

只做唯讀比較，不修改正式價格、已凍結的權重或校準紀錄。候選 q65 用原始低價與現價的
精確比例排序，另列合法報價、觸價、嚴格穿價。不能用這些欄位推論實際成交。

原 touch 保留 data_cutoff_v1 的定義。新 V1 盤中預測在首次寫入提交後另記可觀測時間，
這不代表使用者已看到畫面。只有時間可信才另算 post_publication_full_minutes；
舊資料或缺收據時留空，post_generation_full_minutes 只按產生時間估算，不回填收據。
兩者都從時點之後完整的正量分鐘判斷，缺可用分鐘時保留未知，不計為未觸及。
