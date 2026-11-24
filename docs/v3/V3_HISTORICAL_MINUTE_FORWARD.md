# 2330 歷史分鐘代理模型｜事前影子推論、結算與UI

本增量只接既有歷史分鐘Logistic/Ridge模型，不發布正式推薦、不以M1精確現金標籤冒充價格報酬代理，也不自動選出最佳模型。原日線及M1研究庫不被覆蓋。

- 固定10:30、11:30、12:30訊號；最多45秒內完成事前分數。當日較早取得的已保存原始分鐘收據是必要條件；新增的獨立歷史暖機路徑見下節。錯過窗口或電腦關機時不補造預測。
- 明確指定模型版本，訓練/登錄均需早於訊號。使用歷史價格報酬情境的未校準代理分數，不是可信勝率。
- 代理結算獨立保存：成熟3/5交易日、事前可得的已核對成本資料（延續5bps情境）、完整持有人事件範圍、實際原始分鐘收據、假設進出場。缺證據、窗口過期或持有期間有排除事件均明示blocked/excluded，不填零或宣稱實際成交。
- 研究觀測API新增intraday_bootstrap；沿用現有日線查詢，不加HTTP行情請求。前端分開顯示最近登錄歷史測試及最新事前分數，正式推薦維持空白。來源損毀不影響既有日線讀取。
- 新SQLite：work/v3-historical-minute-forward-scores.sqlite3。模型和分數/結算可追溯，重跑同證據不增寫。沒有MySQL migration。

## 本機使用

先同步已合併程式並在根目錄執行。以你的真實歷史訓練輸出的version分別填入兩個變數；若兩年回補後有新候選，先讀它的結果再明確選pin，未超越基準者仍只作研究。不可自動改寫配置。

```powershell
$python = ".\work\v3-qa312-env\Scripts\python.exe"
$env:DJANGO_SETTINGS_MODULE = "config.readonly_acceptance_settings"
$v3 = "填入3日模型完整64字元版本"
$v5 = "填入5日模型完整64字元版本"
& $python manage.py run_historical_minute_shadow_cycle --root .\work --version-3 $v3 --version-5 $v5 --permission-file .\work\v3-m1-minute-permission.reviewed.json
```

預設dry-run，不連網、不寫資料。確認當前slot與既有permission、模型版本後，可加 --execute。盤前50秒內才允許一次既有M1受控收據請求；訊號後只使用事前已保存資料。13:32後若今日收盤收據已在，不重抓，並離線評估過去分數。非交易日的close可離線結算。此機制不保證關機期間可取得盤中訊號或收據。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ops\v3-intraday-proxy.ps1 -Action plan
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ops\v3-intraday-proxy.ps1 -Action register -Version3 $v3 -Version5 $v5
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ops\v3-intraday-proxy.ps1 -Action status
```

這是新獨立研究工作，需本機明確register；使用InteractiveToken，Windows登入和網路是收集的必要條件。原九項任務不修改。任務允許電池執行，IgnoreNew與共用帳戶節流防重疊。若實際時鐘觸發太晚只跳過，不宣稱自然排程通過。回退使用同腳本disable/remove，不刪配置或研究資料。

實際M1嚴格成熟標籤、經校準模型、M2訓練計畫及統計資格仍獨立，不能從本研究代理輸出推導正式交易優勢。CI隔離fixture不是真實本機API/Windows/模型績效驗收。

## 歷史暖機與本機啟用補充

盤中代理模型使用與歷史訓練相同的六項特徵轉換：前十個已結束的官方交易日可由事前已存在的歷史回補或原快取暖機，優先經原始收據核實的完整日。當日必須由固定訊號前取得的真實原始日內收據重建。來源按整日選擇，不倒填取得時間，不建立或降低M1訓練樣本資格。早上08:45或早上登入會檢查暖機缺日，最多一筆既有歷史授權下的補缺；不在訊號窗口補歷史。若缺日或當日收據不合格，明確標示blocked。原Windows九任務不改。

先使用真實本機訓練輸出的兩個完整version。若先前已核實日內存取及私有留存，明確記錄獨立的operator attestation，不以歷史端點成功冒稱日內授權。記錄當下的獨立聲明時間，只沿用既有有效歷史grant的到期日，不自動續期、不覆寫既有日內grant、不解除帳戶拒絕、無HTTP請求：

```powershell
& $python manage.py prepare_historical_minute_proxy --root .\work --version-3 $v3 --version-5 $v5 --confirm-intraday-access-and-private-retention
```

如warmup尚缺當日之前的歷史日，早上08:45任務補抓；亦可使用獨立歷史回補命令針對已結束日期補抓後重跑此預檢（不加confirm）。請勿使用測試資料或修改取得時間。盤中代理、歷史模型與正式日線/M1之間仍保持隔離。
