# 2303 開盤與 3／5 日離線驗證（非產品預測）

只讀 **TWSE 2303**。不連資料庫、不連網、不重訓或發布正式模型，不產生下一日價格或勝率。用已獨立核准、有保留及分析權的資料包，從專案根目錄執行：

```sh
python -B -m market.services.pilot_2303_offline --reviewed-sha256 <approved-digest> --as-of <ISO-8601-with-offset> < reviewed.json
```

Python 亦可直接呼叫 `evaluate(raw_bytes, reviewed_sha256=approved_digest, as_of=aware_datetime)`。CLI 只在三項皆有完整且足量的離線評分時回傳 0，其他為 2。使用 UTF-8 原始位元組，最多 8 MB；不得先解析或改寫再核對雜湊。

## 信任邊界

外部審查者須先追溯原始收據、交易所日曆、逐日版本與資料使用權，按標的、用途、時點完成核准，另行提供**整包原始位元組**的 SHA-256。執行者不得將未審資料自己算出的雜湊當成核准。程式只查完整性、時序與欄位一致性，不能由雜湊證明資料真實、日曆無漏日、取得許可或歷史上確曾運算。找不到已獨立核准的包就停止。不得把風險通知當成已執行權息，不得把今日抓的歷史價回填成當時可得。

## 輸入契約（單一 JSON 物件）

- 根欄位：`schema=twse-2303-offline-v1`、`scope=offline_research_only`、`exchange=TWSE`、`symbol="2303"`、`calendar`、`rows`。只接受已完成的 2025–2026 一般交易日，價格為不含千分位的十進位字串，日期為 YYYY-MM-DD，時點含 UTC 偏移。
- 各證據共用欄位：`exchange`、`symbol` 同根；`source` 見下；`revision` 非空；`response_sha256` 為原始來源回應的 64 位小寫十六進位摘要；`received_at` 為實收時點，`committed_at` 為該版本可用時點（不得早於實收），兩者均不得晚於 as-of。除日曆外皆須 `trade_date` 對應同一交易日。
- `calendar`：共用證據，來源 `reviewed-TWSE-calendar-v1`，`sessions` 為完整且遞增的官方交易日陣列，首日 20:00 台北時間前已知。臨時休市導致需事後修訂者不適用本版。
- `rows`：依日曆逐日各一筆，不把缺價日移出日曆。共用證據，來源 `twse_daily_quotes`，當日 13:30 後實收；`price_basis=raw`、`open/high/low/close`、正整數 `volume_shares`、經審核的 `tradable=true`、`bounds`、`action_coverage`（首日不需權息覆蓋）。庫存稽核輸出的 OHLCV 只是部分欄位，**不可單獨餵入**。
- `bounds`：共用證據，來源 `TWSE-TWT84U-dated`，核對原始日期、個股、`lower/reference/upper` 三價；每個預估目標日的基準須於前一交易日 20:00 前可得。不得猜測或套用通用 ±10%。
- `action_coverage`：共用證據，來源 `reviewed-effective-actions-v1`，當日 13:30 後實收；`starts_on` 必為上個交易日翌日（含非交易日），截至本交易日；`complete` 布林值，`events` 為該區間所有已核實權息的陣列。空陣列必須有無事件覆蓋證據。缺證可用 null，對應報酬不計分。事件格式沿用 `research_corporate_actions.CorporateAction` 完整欄位，來源同覆蓋，時點字串，金額及倍率字串，限一個經審核版本；重複事件或時點矛盾均拒絕。來源識別為外部複核後的資料契約，並非可直接查詢的端點。

## 計算與解讀

首日提供前日資料，其餘依**未過濾交易日**切前三季、末一季。訓練側隔離最後 10 個進場日，所有標籤及權息必須在第一個測試進場日前一交易日 20:00 前成熟且可用。固定訓練集，不讀測試結果重新調參。測試末端尚無 3／5 日完整路徑者只列為未成熟，不算輸贏。任何缺證或遲到的應計樣本都會阻擋對應分數，不挑選剩餘好看的樣本。每項至少 80 個訓練日與 20 個測試日，這是輸出描述統計的下限，不是正式上線門檻。

- 開盤：沿用 `opening_forecast` 的歷史開盤缺口中位數與 P10–P90；對照官方基準及 `probabilistic_opening.estimate` 的前日 OHLC 近鄰法。MAE 為新臺幣元，覆蓋率為比例。沒有引用 2330 歷史或模型。
- 3／5 日：假設目標日開盤買進一張（第 1 日），第 3／5 交易日收盤賣出，沿用 `build_absolute_net_return_label`。試算費率每邊 0.1425%、最低 20 元，賣出稅 0.3%，每邊 5 bps 不利滑價及價格跳動取整；不是券商成交或私有正式費用設定。依持有期間權息調整，不領進場當日股息。淨報酬 > 0 才算勝；Brier 對照固定 50%，自然對數損失下限 1e-8，報酬 MAE 對照恆為零；報酬以比例計。
- 測試期間持有區間可能重疊，並非獨立樣本。單次歷史留出驗證不能證明實盤有效、提升準確度或可發布。所有輸出均為 `servable=false`。沒有盤中、新聞或跨股訓練。

純合成測試（非市場證據）：`python -B -m unittest discover -s tests -p test_pilot_2303_offline.py`。
