# M1盤中分鐘來源接線與實際驗收

驗收時間：2026-11-24T03:16:24.027315+08:00（台北）。**端點已真正連通；不宣告M1完全解鎖或MODEL_READY。**

## 實際結果

| 驗收項 | 結果 |
|---|---|
| 既有Fugle金鑰／分鐘端點 | 真實GET 1次，HTTP200，沒有重試 |
| 範圍 | TWSE2330／EQUITY／TSE／timeframe=1／sort=asc |
| 回應交易日 | 2026-11-23 |
| 真實到站時間 | 2026-11-24T01:59:57.218649+08:00（盤後，非盤中事前） |
| 記憶體中通過格式、身分、價格級距、時間與量單位檢查 | 266根完成K，形成中0根；不等於266根合格PIT |
| 原始body／新來源研究列實際留存 | 0／0，供應商留存條件未核實，不以使用者授權偽稱供應商授權 |
| 新增真實M1 PIT快照／可訓練樣本／成熟標籤 | 0／0／0 |
| 新增真實fit／模型版本 | 0／0；research_only=true，servable=false |
| 3／5日研究輸入 | 接線在隔離環境已驗證；真實輸入仍blocked |

原始回應SHA（僅摘要、未留body）：`5ade7d64b5168ec4b016800ce582c4193ee1ffcb450db0a4d4c0f2e2b758fac9`。實際HTTP為固定官方主機的 `/marketdata/v1.0/stock/intraday/candles/2330?timeframe=1&sort=asc`。不是Fixture、不是只通過本機Guard，更不是過去10:30已取得的資料。

## 權限核實與界線

已讀PR#4與PR#5（兩者未合併）；PR#5檔案位於遠端計畫分支，head d401519a609654afa0677ff3df591380e8c15942，未擅自cherry-pick／合併它。原規格以未知權限維持拒絕；本輪依使用者最新明確指令建立預設關閉的接線，並在使用者回覆「直接使用阿 我授權你用」後只做一次權限探針。

公開[日內K線文件](https://developer.fugle.tw/docs/data/http-api/intraday/candles/)確認1分K與整股成交張數；[方案頁](https://developer.fugle.tw/pricing/)顯示基本方案有日內行情，不能單憑它推定此金鑰可用。這次HTTP200才證實此帳號於本次查詢可取得該精確端點，沒有讀取／聲稱其訂閱套餐名稱。

[使用規範](https://developer.fugle.tw/docs/data/intro/)保留來源交易資訊使用與第三人傳輸限制；服務條款頁為動態內容，未取得足以確認長期原始body保存／後續研究使用的明確條文。本輪沒有假造客服證明、沒有填raw_retention_confirmed=true，沒有購買或借帳號。操作者授權只解開單次診斷，不自動升級為持續收集或供應商留存許可。

私有權限檔分離api_access_confirmed、operator_probe_authorized及raw_retention_confirmed；探針前帳號可用性仍False，操作者探針為True。探針只在記憶體驗證，正常保存入口要求已確認的API與留存權限。各旗標都預設拒絕，權限證據綁定既有金鑰雜湊、固定端點、到期時間及證明檔SHA；私有證明與帳號雜湊不提交Git。

## 修復內容與來源契約

1. 先用紅測試重現原Guard在HTTP前拒絕分鐘路徑。新增精確2330分鐘路徑與minute scope：HTTPS、api.fugle.tw、GET、無body、無fragment、timeframe=1及sort=asc且不能重複／多餘query；拒絕其他股票、主機、端口、方法、週期與重導向。歷史timeframe=1不再誤記daily，而是保持未授權拒絕；沒有擴張歷史分鐘來源。
2. quote／daily／minute沿同一持久帳戶計數器、租約與冷卻；45/min、2秒間隔、60秒lease不變。沒有新增帳戶預算或重設seed。真實request_run只有1筆minute、狀態received；seed維持2026-11-22，原handoff SHA不變。401／403的分鐘拒絕會保留且須更新權限審核才可再進入；429保留Retry-After。探針在既有ledger另檢查同一次授權是否已使用，重啟也不能重送。
3. Provider新增保留原始bytes與真實received_at的介面，不改既有quote或日K來源。獲准留存時，先寫本機私有原始body，再解析；錯誤body沒有active身分、不能成為特徵。現有分鐘研究SQLite擴充receipt manifest與append-only狀態表，不新增Django模型或正式migration。
4. 每版本保存body SHA、無憑證URL與params、市場、代號、週期、交易日、收到／first_seen／available時間、單位、來源版本與權限證據SHA；原始檔exclusive寫入，差異拒絕。量由張精確乘1000為股；只將start+1分鐘不晚於真正收到時間的根寫入價格研究表。
5. 相同body版本保留第一次實際到站時間，重跑新增0；首次形成中的根不能因本機時間經過就被補認完成，必須有新來源完成觀測。此為保守策略，不製造缺分鐘或零量根。更正以新原始SHA追加，撤回／恢復追加帶時間與理由的狀態，as-of可查；SHA／身分／狀態欄位不符會失去資格，不以快取SHA替代原始證據。
6. 新來源標記FugleMinuteCandleProvider，與cached-minute:FugleMinuteCandleProvider分開。既有M1輸入、重建驗證器與結算adapter可使用新來源；沿用10個先前交易日暖機、官方日曆、固定10:30／11:30／12:30、原始收據重驗、特徵與3／5日標籤契約。日線C0/C1模型未更動。

## 隔離測試、失敗與修復

測試包含：預設無權限0 HTTP／0 reserve／0研究檔案、核准路徑、錯股／週期／主機／fragment／額外query拒絕、minute不冒充daily、三scope並發／共用預算、重啟限流、403與429／Retry-After、TLS與redirect、原始SHA／身分／日期／量單位、形成中K、不可倒填PIT、撤回恢復as-of／重跑0、來源狀態欄位與其SHA紀錄一致、直接來源到原M1特徵及3／5日結算入口。隔離資料不計真實樣本或fit。

初輪新增工程測試遇到測試用的未來撤回時鐘、非標準calendar檔名，以及應區分pending_maturity_and_missing_inputs的狀態；按既有契約修正隔離fixture與明確斷言，未改成熟門檻。完整回歸另重現：新來源分派對舊最小mock缺provenance會KeyError、舊長期archive fixture以現在時間建立卻用固定11/23截止，使跨日後合成fit被正確拒絕。前者以legacy來源fallback後仍完整重建比對；後者只固定fixture時鐘，沒有調整真實FeatureStore時間或預期fit數。兩舊案例單獨紅→綠，既有金融斷言保留。

只停止已逐PID／完整命令核對、帶本輪專屬basetemp的舊隔離QA（未停止網站），保留失敗及中斷日誌。後續 R4 完整回歸為 Python 3.10 通過、3.12 一項失敗：舊狀態 API 測試假設資料提交會在一秒內完成，負載下實際超過一秒。改為在提交後取得測試查詢時間，保留提交前不可見、提交後可見及未來截止拒絕等斷言；沒有改正式時間驗證。最後雙環境各82項針對性通過，並從頭完成 R5 回歸；不把中斷或失敗輪次稱完整通過。

| 環境 | 針對性 | 完整pytest | 時間 | Django check |
|---|---|---|---|---|
| Python 3.10 | 82 passed | 1265 passed／53 skipped／10 warnings | 1862.41秒 | 0 issues |
| Python 3.12 | 82 passed | 1265 passed／53 skipped／10 warnings | 1531.01秒 | 0 issues |

53 skip與原PR#4相同：52項未啟用的拋棄式MySQL測試、1項Windows symlink權限缺失。本輪沒有新增skip、刪除測試或放寬金融資格；10項既有Django棄用警告保留。完整QA採空金鑰、公開網路阻擋、DB127.0.0.1:65534、唯一work basetemp。實際命令及失敗日誌在work/m1-unblock-*；原測試fit均為合成，不計真實fit。

## 真實研究狀態與限制

原研究分鐘資料來源／列數：[["cached-minute:FugleMinuteCandleProvider", 15951]]。原M1逐期限稽核狀態／紀錄數：[[3, "pending_maturity_and_missing_inputs", 1], [5, "pending_maturity_and_missing_inputs", 1]]；這是稽核紀錄，不等於ready標籤。
BLOCKED_SOURCE_PERMISSION剩餘的是供應商留存／後續使用條件，不再宣稱API本身被Guard或Fugle403拒絕。BLOCKED_RECEIPT：本次沒留body，因此SHA摘要不能認證持久PIT；BLOCKED_PIT：凌晨收到的前一日行情不能倒填；BLOCKED_WARMUP：仍缺真實原始收據的10個先前交易日。日曆依原官方archive核對，不因沒有新分鐘就捏造日曆失敗。
訓練另需凍結plan與合格精確現金標籤、股務／交易限制／成本；原engineering最低門檻train100筆／40日、calibration／validation／test各30筆／10日不變，五交易日embargo不變。這些最低門檻也不是有效獨立樣本或統計優勢證明。未呼叫真實fit，不發布推薦。

## 本機安全與交付

本輪重新檢查8125：healthz、readyz及2330 quote HTTP200，FugleRestProvider、交易日11/23、closed／cached，非fixture；沒有重啟網站。正式MySQL探針session transaction_read_only=1，表聚合筆數前後一致=True，本輪程式不經ORM寫入。9項Windows定義SHA不變；registry與4個日線runtime SHA／格式可載入檢查通過；原15,951根分鐘快取及受保護研究archive SHA未變。共享ledger預期新增1次請求，不能宣稱帳本位元不變，但沒有重設seed、舊配額或冷卻。

本機分支feat/m1-2330-fugle-minute-unblock，起點8eb55fa（含PR#4與上輪本機報告）；只提供本輪提交及相對8eb55fa差異供ChatGPT選擇整合，不合併PR#4／#5、不推送、不碰前端／CI。程式變更：

目前 Git 有其他等待編輯器完成的提交，真實暫存區保留不動；本輪使用獨立 GIT_INDEX_FILE 與 commit-tree 建立 codex/review-m1-2330-source-20261124 本機審查分支，不切換 HEAD、不改原暫存區、不推送或合併。提交 SHA 另見 LOCAL_REVIEW_COMMITS.json。

- `config/settings.py`
- `market/management/commands/build_intraday_research_inputs.py`
- `market/management/commands/sync_m1_minute_source.py`
- `market/providers/fugle_http.py`
- `market/providers/minute_candles.py`
- `market/services/fugle_minute_permission.py`
- `market/services/fugle_readonly_control.py`
- `market/services/research_intraday_inputs.py`
- `market/services/research_intraday_lineage.py`
- `market/services/research_intraday_observations.py`
- `market/services/research_intraday_settlement.py`
- `market/services/research_minute_source.py`
- `tests/test_m1_minute_source.py`
- `tests/test_research_long_training.py`
- `tests/test_v3_status_api.py`
- `docs/v3/examples/fugle-m1-minute-permission.example.json`

另交付本報告及聚合機器證據；私有金鑰、帳號雜湊權限檔、API原始資料、研究SQLite、模型與私有日誌不提交。完成時提供commit與乾淨diff patch；回退只revert程式提交，研究資料／共享ledger與原archive保留，不刪除或reseeding。

## 下一個最小步驟

核實並保存供應商私人研究原始留存／後續使用的證據；不能只把owner probe授權改成供應商許可。通過後才在既有權限檔登錄留存範圍，以同一命令收集未來真實分鐘。不一定需要再等十個新交易日：若另行核准的歷史分鐘來源能在未來訊號前取得十個先前交易日的原始證據，也可供該未來訊號暖機；仍保留實際取得時間，不能倒填過去PIT。目前沒有擴張歷史分鐘授權或發出該類請求。不改Windows任務。新入口預設dry-run；完整參數已用--help查驗。正常留存範例（只有證據確認後才執行）：

```powershell
$env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
.\work\v3-qa312-env\Scripts\python.exe manage.py sync_m1_minute_source --root work --permission-file work\v3-m1-minute-permission.reviewed.json
# 確認權限後才加 --execute；不傳API Key於命令列。
```

應先於固定訊號截止前取得並保存來源，再於訊號時用既有 `build_intraday_research_inputs --source FugleMinuteCandleProvider` 離線建立快照。訊號截止後才發出的新 HTTP 不會成為該截止時點已知的輸入；`--signal-at` 不會繞過這項時間檢查。

本次one-shot權限已用，不再發第二次分鐘請求。完成來源保存驗收、真實PIT及成熟樣本前，保持fit=0與servable=false；不把本輪HTTP成功擴大宣稱M1已有預測能力。
