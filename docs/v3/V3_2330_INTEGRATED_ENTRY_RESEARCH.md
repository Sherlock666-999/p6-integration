# 2330日線／分鐘整合與限價研究（暫不部署）

以PR #15盤中暖機為基礎，原正式推薦、日線模型、M1及前端畫面不改。
- 日線：20:00已完成21根官方日K，下一交易日開盤進場，第3／5個交易日收盤。
- 盤中：10:30、11:30、12:30原始當日分鐘資料及前10個交易日暖機，搭配前21個已完成交易日日線特徵。同一盤中樣本、成本及出場目標比較日線、分鐘、融合13特徵模型。
- 選價：以前收／最後完成分鐘收盤價折價0、25、50、100基點，向下合法跳動單位取整。隔日限價至13:25；盤中限價從下一分鐘起30分鐘。嚴格穿價、有正成交量才計假設成交，碰價不算。限價買入零滑價、賣出5bps、完整手續費與普通股稅、1000股。持有期日低價僅為保守下行代理。未驗證實際券商成交及可交易性。
- 依時點及方向估計，至少30日、10次假設成交、95%完整進場窗；10觀測日區塊、300次bootstrap，效用（淨報酬－0.5×下行代理）區間下限大於零才選價，否則等待。未知窗口不當作零。
- 75/25日曆分割、完整持有期及5交易日隔離；已暴露歷史期，非盲測或校準勝率。獨立登錄庫、版本pin。盤中45秒、日線5分鐘內實際推論，不回填事前訊號。成本審查至2026-12-31，不自動續期。已知公司行動阻擋價格代理。
- 唯讀API新增 entry_research，不修改頁面、不在查詢時訓練或連網。真實資料與本機結果仍需驗收。

## 本機候選驗收（不重抓兩年資料）
```powershell
$python = ".\work\v3-qa312-env\Scripts\python.exe"
$env:DJANGO_SETTINGS_MODULE = "config.readonly_acceptance_settings"
$cutoff = (Get-Date).ToString("o")
foreach ($h in 3,5) {
  & $python manage.py train_2330_entry_research --root .\work --since 2024-11-21 --until 2026-11-20 --as-of $cutoff --horizon $h
}
```
預檢ready才加 `--execute --confirm-local-research-use`。保存各horizon版本；新訓練為價格與融合目標，原兩個分鐘模型無須重訓。
```powershell
& $python manage.py run_2330_entry_research --root .\work --version-3 $entry3 --version-5 $entry5
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ops\v3-entry-research.ps1 -Action plan
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ops\v3-entry-research.ps1 -Action register -Version3 $entry3 -Version5 $entry5
```
新任務只讀取保存行情，須與#15盤中取樣任務並行。Windows登入與連網是收集行情必要條件。前端部署須待隔離CI與真實資料驗收。
