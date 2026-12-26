# MODEL_COMPARISON

## Classification: H3/H5 after-cost profitability

|H|Model|AUC|PR-AUC|Brier|Brier skill|Log Loss|Calibration bias|Precision|Recall|Accuracy|
|---|---|---|---|---|---|---|---|---|---|---|
|3|train prevalence|0.5000|0.4206|0.24536|0.0000|0.68397|-0.0449|0.00%|0.00%|57.94%|
|3|CORE|0.5233|0.4531|0.24460|0.0031|0.68272|-0.0359|63.47%|4.68%|58.05%|
|3|Logistic|0.5315|0.4612|0.25319|-0.0318|0.70483|-0.0118|47.29%|25.07%|57.05%|
|3|Elastic Net|0.5323|0.4655|0.25142|-0.0245|0.70015|-0.0130|48.09%|24.01%|57.32%|
|3|HGB|0.5197|0.4524|0.25193|-0.0267|0.70012|-0.0231|47.53%|21.15%|56.84%|
|3|M2 Platt|0.5109|0.4486|0.24897|-0.0153|0.69492|-0.0188|49.89%|22.69%|57.76%|
|5|train prevalence|0.5000|0.4555|0.24999|0.0000|0.69321|-0.0476|0.00%|0.00%|54.45%|
|5|CORE|0.5178|0.4844|0.25074|-0.0030|0.69532|-0.0391|54.44%|11.17%|54.46%|
|5|Logistic|0.5206|0.4882|0.26414|-0.0567|0.72923|-0.0317|49.38%|29.42%|54.57%|
|5|Elastic Net|0.5209|0.4911|0.26203|-0.0482|0.72315|-0.0311|49.37%|28.52%|54.57%|
|5|HGB|0.5061|0.4834|0.26035|-0.0413|0.71670|-0.0378|47.83%|24.53%|53.46%|
|5|M2 Platt|0.4766|0.4573|0.26256|-0.0507|0.72158|-0.0001|41.33%|36.18%|50.42%|

## Continuous after-cost return

|H|Model|RMSE|MAE|R²|Date-cross-section Rank IC|
|---|---|---|---|---|---|
|3|historical_mean|0.04815|0.03500|-0.0047|—|
|3|ridge|0.04907|0.03604|-0.0532|0.0473|
|3|elastic|0.04869|0.03562|-0.0326|0.0744|
|3|hgb_regressor|0.04881|0.03555|-0.0374|0.0427|
|5|historical_mean|0.06447|0.04681|-0.0112|—|
|5|ridge|0.06564|0.04794|-0.0581|0.1902|
|5|elastic|0.06539|0.04765|-0.0472|0.1865|
|5|hgb_regressor|0.06510|0.04728|-0.0370|0.0394|

## Gap / low / relative return

Gap is open / prior-close − 1. A zero-change prediction is the opening baseline; frozen CORE gap is also evaluated. Quantile boosters produce P10/P50/P90 and report pinball loss and empirical coverage. Relative market/peer labels use matched close-to-close windows.

|Target|Model|RMSE|MAE|R²|Rank IC|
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

## Minute ablation

|Month|H|Model|Rows|AUC|Brier|Brier skill vs training prior|
|---|---|---|---|---|---|---|
|2026-08|3|E4_logistic|65|0.5757|0.29837|-0.1981|
|2026-08|3|E5_logistic|65|0.5654|0.28745|-0.1543|
|2026-08|3|E6_logistic|65|0.5554|0.29304|-0.1767|
|2026-08|5|E4_logistic|65|0.4719|0.31906|-0.2818|
|2026-08|5|E5_logistic|65|0.4986|0.31452|-0.2636|
|2026-08|5|E6_logistic|65|0.4942|0.31614|-0.2701|
|2026-09|3|E4_logistic|63|0.4752|0.27903|-0.1168|
|2026-09|3|E5_logistic|63|0.4940|0.28120|-0.1254|
|2026-09|3|E6_logistic|63|0.5384|0.27621|-0.1055|
|2026-09|5|E4_logistic|63|0.5265|0.26647|-0.1485|
|2026-09|5|E5_logistic|63|0.5152|0.25514|-0.0996|
|2026-09|5|E6_logistic|63|0.5191|0.26077|-0.1239|
|2026-10|3|E4_logistic|66|0.3497|0.37611|-0.5311|
|2026-10|3|E5_logistic|66|0.3859|0.37950|-0.5449|
|2026-10|3|E6_logistic|66|0.4403|0.37243|-0.5161|
|2026-10|5|E4_logistic|66|0.2768|0.51548|-0.7735|
|2026-10|5|E5_logistic|66|0.2557|0.54437|-0.8728|
|2026-10|5|E6_logistic|66|0.2791|0.55980|-0.9259|
|2026-11|3|E4_logistic|64|0.5897|0.30997|-0.2484|
|2026-11|3|E5_logistic|64|0.5619|0.32524|-0.3099|
|2026-11|3|E6_logistic|64|0.5646|0.33180|-0.3363|
|2026-11|5|E4_logistic|64|0.5185|0.31434|-0.2401|
|2026-11|5|E5_logistic|64|0.5137|0.35262|-0.3911|
|2026-11|5|E6_logistic|64|0.5057|0.34820|-0.3737|
|2026-12|3|E4_logistic|45|0.6615|0.23938|-0.0308|
|2026-12|3|E5_logistic|45|0.7267|0.23894|-0.0288|
|2026-12|3|E6_logistic|45|0.7138|0.23887|-0.0286|
|2026-12|5|E4_logistic|45|0.6477|0.26718|-0.0953|
|2026-12|5|E5_logistic|45|0.5281|0.27846|-0.1416|
|2026-12|5|E6_logistic|45|0.4914|0.27575|-0.1304|

Minute feature effects are mixed by month and horizon. This short 2026 subset is not treated as independent evidence.
