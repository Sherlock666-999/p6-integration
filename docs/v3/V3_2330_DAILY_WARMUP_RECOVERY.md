# 2330日線暖機缺日恢復（工程候選）

## 問題與證據
2026-11-26使用者回報本機main 5ebceb6、8125真實Fugle報價正常、11/25電腦休眠錯過日線預測，11/26的20:00作業因11/25日K缺失仍0筆。日線最新官方資料任務只取得最新日；既有promotion只處理最新批次成員，不能恢復曾收取但尚未promotion的舊日。原始資料若根本未收到，必須另取得合法官方來源，不能猜測價格或回填事前訊號。

## 實作與限制
- 新增 recover_2330_daily_warmup 命令，唯讀預檢為預設，明確execute及readonly設定才寫既有私有研究SQLite。範圍固定TWSE2330最近21個已完成的官方交易日；不對任意股票或日期全量掃描。
- 依官方交易曆、原兩個日線來源和完整OHLCV檢查缺日、重複與衝突。從既有官方feed按精確event key查詢較舊的保留觀測，保留來源/修訂/hash；如未保留觀測，可明確提供原MI_INDEX逐日gzip收據目錄，必須有完整wire bytes、原SHA、來源日期、HTTPS網址、2330列及實際取得時間。使用原既有解析器，保留收據來源，不將Fugle或展示價格混成官方資料。
- 公司資料需於收據取得時已有普通股身份；零量、缺價、衝突或無來源仍為blocked。不能證明真實成交、股務或交易限制。原收據first_seen保持，新增price available_at使用實際恢復時鐘，未來推論可用但較早事前時點不會看到修復。
- 原最新官方同步cursor與退避不動、無HTTP、無模型fit、無正式MySQL、無事前預測新增。利用既有price archive lease、append transaction及journal；重跑不新增；寫入後重新確認實際可用覆蓋而非只看寫入成功。
- 本輪沒有直接操作本機資料、排程或部署前端。當前資料是否有11/25官方收據須本機預檢。若不存在，依既有授權與下載工具取得該日原始wire收據，再執行恢復；不自動創建另一抓取器或繞過來源配額。

## 本機驗收
```powershell
$python = ".\work\v3-qa312-env\Scripts\python.exe"
$env:DJANGO_SETTINGS_MODULE = "config.readonly_acceptance_settings"
& $python manage.py recover_2330_daily_warmup --root .\work
& $python manage.py recover_2330_daily_warmup --root .\work --execute
```
如回報 official_source_receipt_missing，使用已確認真實來源的MI_INDEX收據所在目錄（不要捏造路徑），加上 `--raw-root <實際原始收據目錄>` 先預檢再execute。status recovered/already_complete僅表示最新21日暖機，不是已產生當天預測；歷史視窗錯過仍保留missed。原20:00推論時間未更改。尚待CI及Windows真實驗收。


## 既有排程接線
既有 `ops/v3-research.ps1` 只在已審閱TWSE官方日線任務、三個archive均為work標準路徑時加上 `--recover-2330-warmup`。使用同一個工作排程器任務、同一個最新feed請求與原冷卻，既有Windows任務定義不須重註冊。離線恢復即使當次HTTP失敗或not_due也可獨立執行；保留原HTTP狀態及退出碼，另回報warmup_recovery。無原始收據仍不能自動補造，外部日期指定資料取得需要另行按原授權流程確認。日線推論對2330新增missing_price_dates，原事前時鐘、blocked與missed保留。
