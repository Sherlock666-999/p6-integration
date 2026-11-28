# 2330 前瞻模型治理（候選審查，不啟用正式推薦）

依主控規格P2.4與P6.3，保持原正式 research_governance 狀態機、既有C0/C1、M1與price-policy V1/V2不變。本輪只對隔離entry registry中明確pin的3/5日版本做研究家族審查，並保存可追溯的建議及撤回紀錄。不是正式模型晉升或自動替換。

## 固定規格
- 每期限/時點（隔日、10:30、11:30、12:30）獨立，從該版本第一筆真實保存訊號日起算前60個官方交易日，等待完整持有期成熟才檢驗；不以最新表現較好的區間替代。先前審查已固定的起日不允許因原分數遺失而漂移。成熟後缺分數、缺結算、撤回、重算不一致皆未知，至少90%完整同樣本且正負各10日。
- 重新核對當前原始收據與成熟結算證據；機率與報酬分開比較，每個候選對自己的訓練固定基準與同版本其他候選。Brier改善區間下限須正、LogLoss平均不劣；報酬以配對平方誤差差異比較。移動10交易日區塊bootstrap（10000次、固定seed、95%區間、預先固定112個單側比較的0.05/112下限），保留日曆缺口，不把重疊持有期當獨立。只有6個名義區塊，區間仍屬近似研究診斷；無校準、真正獲利、獨立盲測或正式資格聲稱。
- 不滿足門檻時為無偏好/等待/blocked；即使通過也只給 research_preference_review。各endpoint新增append-only建議、保留、撤回或變更紀錄；sha與前事件hash，原模型/預測/排程pin不動。證據失效時新審查撤回相應偏好；不將審查歷史當成當前正式推薦。
- 現有成本審查只至2026-12-31，從2026-11的開始訊號不足60個成熟訊號日；本版會明示 current_cost_review_cannot_cover_fixed_cohort。後續須用新取得官方證據與獨立版本契約審閱延長成本/標籤窗，再凍結前瞻審查規則。不能自動延長、事後調低門檻或以已曝光歷史資料補60日。
- 既有21:00 TWSE 2330維護命令在entry結算後審查已註冊的明確pin設定；獨立唯讀預檢/execute命令可手動驗收。新增私有SQLite ledger，不改正式MySQL、不HTTP、不fit、不更新頁面、不自動換版。新版本之間的競爭還需要並行、同時點、事前凍結的候選預測；本輪僅比較同一版本內的模型家族，價格策略治理及月度候選重訓接線留後續。

## 本機驗收（CI通過後）
```powershell
$python = ".\work\v3-qa312-env\Scripts\python.exe"
$env:DJANGO_SETTINGS_MODULE = "config.readonly_acceptance_settings"
& $python manage.py audit_2330_entry_governance --root .\work
& $python manage.py audit_2330_entry_governance --root .\work --execute
```
無已註冊pin設定時not_configured；可明確提供--version-3及--version-5作獨立審查。無模型或事前分數不建空ledger。首次真實審查結果及自然排程仍待本機證據。
