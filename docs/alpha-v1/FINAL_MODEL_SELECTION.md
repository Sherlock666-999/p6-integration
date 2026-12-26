# FINAL_MODEL_SELECTION

## Selected production model

**Original CORE remains active.** No tested model improves ranking and calibration together, net-return regression is not better than historical mean, and minute features do not show stable month-to-month gain. No new model or price method is promoted to the website.

## Research leaders (not formal candidates)

|H|Best historical EV/order row|Method|EV/order|EV/fill|Fills|Sharpe|Sortino|Calmar|PF|MDD|Alpha|
|---|---|---|---|---|---|---|---|---|---|---|---|
|3|2303|P0|4.26%|12.77%|1|1.0096|—|—|—|0.00%|0.04%|
|5|6770|P0|1.07%|1.76%|11|0.1522|0.2438|0.1304|1.5872|0.16%|-0.01%|

These are selected from development replays and cannot be treated as unbiased winners. The 2330 P3/H5 row is an exploratory point estimate with only 69 assumed fills; it misses multiple formal gates, has negative Alpha, and has no prospective evidence. Other symbols' P2/P3 rows are mostly negative EV.

## Production integration decision

No new forecasting weights, neural models, price recommendations or homepage probabilities were integrated. The website continues to serve the frozen CORE values. Only the requested formal release policy changed: 50% win-rate requirements are removed and positive EV with a positive 20-session block-bootstrap lower bound is required. Existing Sharpe, Sortino, Calmar, PF, MDD, Alpha, minimum fill, penetration and 60-day prospective gates are retained.
