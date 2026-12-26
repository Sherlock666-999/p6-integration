# CROSS_STOCK_RESEARCH

M0 is per-stock frozen CORE. M1 is a pooled model with stock identity and common-date training. M2 is M1 with per-stock Platt calibration from purged, time-ordered training-only out-of-fold scores. All results use identical date blocks and equal total date weights.

|H|Model|AUC|Brier|Brier skill|Log Loss|Recall|
|---|---|---|---|---|---|---|
|3|CORE_conditional|0.5233|0.24460|0.0031|0.68272|4.68%|
|3|E4_logistic|0.5315|0.25319|-0.0318|0.70483|25.07%|
|3|M2_pooled_logistic_per_stock_platt|0.5109|0.24897|-0.0153|0.69492|22.69%|
|5|CORE_conditional|0.5178|0.25074|-0.0030|0.69532|11.17%|
|5|E4_logistic|0.5206|0.26414|-0.0567|0.72923|29.42%|
|5|M2_pooled_logistic_per_stock_platt|0.4766|0.26256|-0.0507|0.72158|36.18%|

M3 separates relative outcomes instead of absolute prices:

|Relative target|Model|RMSE|MAE|R²|Rank IC|
|---|---|---|---|---|---|
|relative_market3|historical_mean|0.04183|0.02825|-0.0059|—|
|relative_market3|ridge|0.04236|0.02921|-0.0330|0.0632|
|relative_market3|elastic|0.04202|0.02884|-0.0152|0.0642|
|relative_peer3|historical_mean|0.04500|0.03275|-0.0000|—|
|relative_peer3|ridge|0.04572|0.03332|-0.0306|0.0323|
|relative_peer3|elastic|0.04543|0.03308|-0.0173|0.0550|
|relative_market5|historical_mean|0.05418|0.03648|-0.0107|—|
|relative_market5|ridge|0.05502|0.03798|-0.0396|0.0454|
|relative_market5|elastic|0.05465|0.03761|-0.0251|0.0582|
|relative_peer5|historical_mean|0.05751|0.04221|-0.0000|—|
|relative_peer5|ridge|0.05902|0.04340|-0.0505|-0.0170|
|relative_peer5|elastic|0.05862|0.04307|-0.0349|0.0224|

This sample does not show pooled training or per-stock Platt calibration beating CORE across predictive ranking and calibration. Relative-return Rank IC is small and is not itself evidence of profitable trading.
