# 2330 歷史分鐘初始模型（獨立研究，不取代M1）

以既有本機 `work/v3-cached-minute-observations.sqlite3` 的歷史快取重建三個固定盤中訊號，先取得可檢驗的初始Logistic及Ridge模型。舊快取實際取得時間仍保留；不寫M1 PIT、原始收據、現金標籤或日線模型，不把今日取得資料冒稱歷史當時可得。只有本機持有合法來源資料、官方日曆及完整公司行動覆蓋才可執行。無額外外連、API請求、正式MySQL寫入或Windows任務變更。

目標是**成本情境價格報酬代理**，不是M1精確現金標籤：以訊號後首個有成交分鐘的開盤、持有第3/5日13:30收盤價估算；1000股、標準手續費、20元最低費、0.3%賣稅、5bps不利滑價。排除持有期除息或其他持有人事件；不證明實際成交、完整盤中路徑或可交易性。固定日期切分：前10個官方交易日暖機；餘下可成熟訊號的前三分之四作訓練候選、後四分之一留置，訓練出場與留置首日間保留至少5個官方交易日。探索性工程下限45列/20訊號日訓練、15列/7訊號日留置，訓練需正負兩類；不降低任何M1正式門檻，不校準機率、不自動選模型。相同明確資料截點及證據指紋重跑重用模型。

## 本機預檢（不fit、不寫庫）

在專案根目錄，使用已安裝相依套件的Python。以下範例使用已報告的歷史快取日期2026-08-21～11-20及事後取得截點2026-11-24 11:30台北；須確認本機資料確實存在且取得時間早於指定截點。使用實際核准的資料截點，固定後不要看績效再改切分。

```powershell
$python = '.\work\v3-qa312-env\Scripts\python.exe'
foreach ($h in 3,5) {
    & $python manage.py run_historical_minute_bootstrap --root .\work --since 2026-08-21 --until 2026-11-20 --as-of 2026-11-24T11:30:00+08:00 --horizon $h
    if ($LASTEXITCODE -ne 0) { break }
}
```

只有結果為 `ready_historical_research_only` 且本機操作者確認來源條款允許私有研究使用，才在同參數加 `--execute --confirm-local-research-use`。結果 `historical_model_registered` 表示獨立研究模型及留置診斷已保存在 `work/v3-historical-minute-bootstrap-registry.sqlite3`；重跑 `existing_historical_model` 不fit。 `blocked_data` 的 missing 與 roles 說明具體不足。不得看到已曝光留置結果後改門檻、切分或費用再稱新盲測。不可把61個日期或15951根直接當成足量成熟樣本，完整交易日、特徵及出場仍需驗收。

此入口不提供正式即時推薦、不註冊M1自主訓練、不載入日線運行中模型。真實M1快照及成熟結算仍並行；初始研究模型需另建事前影子推論與評估接線才可進一步驗證。PR CI使用合成資料，不能代替真實本機資料fit或上線驗收。
