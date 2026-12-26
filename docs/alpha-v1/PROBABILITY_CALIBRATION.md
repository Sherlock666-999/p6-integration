# PROBABILITY_CALIBRATION

Training-prevalence forecasts are the zero-skill Brier reference. Scores use fixed 0.5 decisions only for accuracy/precision/recall; no threshold was selected on test data. Calibration bins are in aggregate `results.json`.

## Brier and paired block bootstrap against CORE

|H:model|Mean paired ΔBrier vs CORE|20-day block lower 95%|upper 95%|dates|blocks|
|---|---|---|---|---|---|
|3:historical_prevalence|0.000748|-0.001920|0.003646|718|20|
|3:E1_logistic|0.001576|-0.002796|0.006361|718|20|
|3:E2_logistic|0.006980|0.000870|0.013220|718|20|
|3:E3_logistic|0.007575|0.001358|0.014105|718|20|
|3:E4_logistic|0.008505|0.001896|0.015199|718|20|
|3:E4_elastic_logistic|0.006731|0.000635|0.012964|718|20|
|3:E4_hgb_classifier|0.007355|0.002533|0.013387|718|20|
|3:E6_daily_state_logistic|0.010562|0.003350|0.017342|718|20|
|3:M2_pooled_logistic_per_stock_platt|0.004428|-0.000514|0.009072|718|20|
|5:historical_prevalence|-0.000738|-0.004337|0.003050|718|20|
|5:E1_logistic|0.003054|-0.001700|0.008707|718|20|
|5:E2_logistic|0.006843|0.000445|0.013331|718|20|
|5:E3_logistic|0.007602|0.001142|0.014982|718|20|
|5:E4_logistic|0.013397|0.005296|0.022620|718|20|
|5:E4_elastic_logistic|0.011267|0.003665|0.019629|718|20|
|5:E4_hgb_classifier|0.009586|0.003667|0.015324|718|20|
|5:E6_daily_state_logistic|0.014054|0.005722|0.023231|718|20|
|5:M2_pooled_logistic_per_stock_platt|0.011971|0.004851|0.018467|718|20|

Positive ΔBrier means worse than CORE. M2 uses a temporally later training-only calibration slice with ten-session purge, and per-stock Platt coefficients are reported below. No isotonic fit was attempted because the predeclared sample was not large enough to justify it.

|Target|Test fold|Calibration start|Stock|OOF calibration rows|Platt slope|Intercept|
|---|---|---|---|---|---|---|
|profit3|2024|2023-08-02|2330|90|-0.2562|-0.9154|
|profit3|2024|2023-08-02|2303|90|-0.2171|-0.5639|
|profit3|2024|2023-08-02|5347|90|-1.2286|-1.9063|
|profit3|2024|2023-08-02|6770|90|0.1071|-0.3913|
|profit3|2025|2024-05-21|2330|139|0.3938|0.2451|
|profit3|2025|2024-05-21|2303|139|0.3820|-0.3787|
|profit3|2025|2024-05-21|5347|87|0.4147|-0.6627|
|profit3|2025|2024-05-21|6770|139|0.9069|-0.3585|
|profit3|2026|2025-03-13|2330|187|0.6009|0.0914|
|profit3|2026|2025-03-13|2303|187|0.4263|-0.1305|
|profit3|2026|2025-03-13|5347|187|0.5810|-0.2441|
|profit3|2026|2025-03-13|6770|187|0.3883|-0.0171|
|profit5|2024|2023-08-02|2330|90|-0.3926|-0.8025|
|profit5|2024|2023-08-02|2303|90|0.3327|0.0115|
|profit5|2024|2023-08-02|5347|90|-0.1930|-0.3693|
|profit5|2024|2023-08-02|6770|90|0.9375|0.6175|
|profit5|2025|2024-05-21|2330|139|0.3866|0.3662|
|profit5|2025|2024-05-21|2303|139|-0.2918|-0.9379|
|profit5|2025|2024-05-21|5347|87|0.5601|-0.0067|
|profit5|2025|2024-05-21|6770|139|0.6948|-0.6990|
|profit5|2026|2025-03-13|2330|187|0.0834|0.1093|
|profit5|2026|2025-03-13|2303|187|0.3645|0.0795|
|profit5|2026|2025-03-13|5347|187|0.7106|-0.1474|
|profit5|2026|2025-03-13|6770|187|0.2043|-0.0182|

No calibrated candidate improves the required ranking, Brier and Log Loss together. Formal production probability stays CORE.
