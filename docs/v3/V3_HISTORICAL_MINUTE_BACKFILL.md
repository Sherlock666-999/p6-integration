# 2330 歷史分鐘補齊與重新研究訓練

本增量只做TWSE2330歷史1分K：保留M1及日線既有資料、帳戶共用限流、真實到站時間與原始回應。富果公開文件 https://developer.fugle.tw/docs/data/http-api/historical/candles/ 說明分K始於2023-05-23，單次少於一年。實際採20日曆日小批次及最多40次/命令，優先重用完整的既有分鐘快取。當日及未來日期不抓；缺完整官方日曆停止；取得不完整或帳戶限流則保留已成功批次並停止，下一次從缺日重新規劃。這不是補造歷史事前PIT。

- 舊日內權限檔不自動等於歷史權限；經操作者明確核實歷史端點、原始資料保存及私人研究使用後，可用既有有效帳戶證據及本次操作者聲明登記分離歷史scope。此聲明不是獨立供應商證書，也不續期舊權限。僅存本機；不提交金鑰、資料或權限檔。
- 原始回應及時間存於 work/v3-historical-minute-receipts/；新SQLite為 work/v3-historical-minute-backfill.sqlite3，歷史回補不寫入M1來源、特徵、標籤或正式MySQL。
- 「coverage_ready」僅表示每個官方交易日有已觀測的09:00及13:30正量端點和至少20根正量K，不宣稱每分鐘完整或真實可成交。
- 模型採全日來源選擇，不跨來源拼接一個交易日，完整歷史回應優先、完整舊快取可重用，仍維持原價量特徵、成本代理目標、公司行動排除、暖機、purge及5交易日embargo。新研究版本可使用最多730日曆日。
- 原2026留置已曝光；新較長期留置也是探索性歷史診斷，不是新的獨立盲測，未校準、未發布、不自動替換舊模型。

## 操作（專案根目錄）

先執行不外連的預覽：

```powershell
$python = ".\work\v3-qa312-env\Scripts\python.exe"
$env:DJANGO_SETTINGS_MODULE = "config.readonly_acceptance_settings"
& $python manage.py sync_historical_minute_backfill --root .\work --since 2024-11-21 --until 2026-11-20
```

操作者已核實歷史權限、現有有效M1 permission文件及帳戶ledger存在時：

```powershell
& $python manage.py sync_historical_minute_backfill --root .\work --since 2024-11-21 --until 2026-11-20 --execute --confirm-reviewed-historical-use --max-requests 40
```

只需要第一次登記獨立歷史scope；重跑不加 confirm 旗標即可，且不覆寫已存在權限。可指定 --existing-minute-permission 與 --permission-file；兩份文件須同目錄。遇403/429/共用冷卻不得重置帳本或重建grant，依狀態與真實權限審查處理。

當 coverage_ready 後，先固定實際取得截止時間（第一次決定後記下，重跑沿用）：

```powershell
$cutoff = (Get-Date).ToString("o")
foreach ($h in 3,5) {
    & $python manage.py run_historical_minute_bootstrap --root .\work --since 2024-11-21 --until 2026-11-20 --as-of $cutoff --horizon $h --use-historical-backfill
}
```

僅當兩個期限預覽明示ready且研究使用已核實，才在同一截止時間命令加入 --execute --confirm-local-research-use。缺日曆／公司行動覆蓋或訓練不足明確阻塞，不放寬門檻。此功能不新增Windows任務、不接正式推薦、不等於有交易優勢。回退只停用新命令及revert程式；保留原收據、研究庫、原模型與帳戶共享ledger。
