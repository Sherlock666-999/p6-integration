# DATA_AUDIT

Evidence class: `historical_reconstructed_development`. Local source snapshot; no new data was downloaded. MySQL was opened using the configured reader account with a read-only transaction.

## Daily and minute coverage

|代號|名稱|日線列|起日|迄日|CORE特徵日|成熟標籤日|分鐘列|分鐘日|完整266根日|不完整日|重複時間戳|
|---|---|---|---|---|---|---|---|---|---|---|---|
|2330|台積電|1207|2022-01-03|2026-12-24|1187|1182|43844|165|148|17|0|
|2303|聯電|1207|2022-01-03|2026-12-24|1187|1182|41740|165|142|23|0|
|5347|世界先進|1207|2022-01-03|2026-12-24|1145|1172|43240|165|96|69|0|
|6770|力積電|1207|2022-01-03|2026-12-24|1187|1182|41733|165|138|27|0|

- Four-stock common model rows: **4,676** after requiring mature H5 labels and the same feature contract.
- Complete minute forecast rows: **509**; a valid minute session must have 266 unique bars, first 09:00 and last 13:30.
- Official dividend action days retained in the daily panels: **34**; invalid source/company-action rows: **2**.
- 5347 has fewer CORE feature days because its institutional-flow warmup has gaps; daily rows remain available for targets where the common feature set exists.
- H3/H5 net labels use existing fees, sell tax and recorded cash dividends. The forecast feature cutoff is prior Taiwan close; future OHLCV and payout values are labels only.

## Time blocks

|測試年|訓練列|訓練標籤最後退出日|測試日期|測試日數|測試列|Purging|
|---|---|---|---|---|---|---|
|2024|1800|2023-12-15|2024-01-02–2024-12-31|242|916|10交易日|
|2025|2716|2024-12-17|2025-01-02–2025-12-31|243|972|10交易日|
|2026|3688|2025-12-16|2026-01-02–2026-12-18|233|932|10交易日|

No pretense of a new blind sample: these 2022–2026 periods were previously used in development. Minute records are local history, and strict-low penetration is only an assumed-fill proxy.

## Known audit limitations

Historical source publication/availability timestamps for news, revenue and financial statement revisions were not certified. Those features are excluded from this pass. Daily flow fields are historical reconstructed, not strict point-in-time proof. VWAP is approximate typical-price × volume; signed volume is only a price/volume proxy, not aggressor-side or order-book imbalance.
