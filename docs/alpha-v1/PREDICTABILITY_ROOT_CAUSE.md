# PREDICTABILITY_ROOT_CAUSE

## Finding

The weak scores are not fixed by adding more feature groups. Existing CORE already carries a small ranking signal. The finite E4 pooled Logistic raises average AUC slightly but worsens probability quality, and direct net-return models do not beat the historical-mean baseline. The evidence points to weak and unstable daily signal plus probability/target noise; this pass does not prove that the market is intrinsically unpredictable.

|Horizon|CORE AUC|E4 AUC|ΔAUC|CORE Brier|E4 Brier|Paired ΔBrier|20-session block CI|E4 Brier skill|
|---|---|---|---|---|---|---|---|---|
|3|0.5233|0.5315|0.0082|0.24460|0.25319|0.00850|[0.00190, 0.01520]|-0.0318|
|5|0.5178|0.5206|0.0028|0.25074|0.26414|0.01340|[0.00530, 0.02262]|-0.0567|

## Causes supported by this audit

1. **Low information content:** all annual E4 AUC folds are near 0.50–0.53, far below the 0.55 study goal.
2. **Calibration loss:** E4 has negative Brier skill versus the training-prevalence forecast. Paired date-block Brier deltas are positive (worse than CORE); the 95% intervals are shown above.
3. **Feature drift / redundant inputs:** volume, institution and market features do not give a stable Brier improvement. Feature IC and high-correlation pairs are in `FEATURE_ABLATION_RESULTS.md`.
4. **Target distinction matters:** a direction hit is not the same as after-cost profit. H3/H5 net-return RMSE and Rank IC are reported separately.
5. **Data limits:** news has no certified historical publication-time contract here; complete intraday bars cover only a short 2026 subset; prior data were already researched.

## Not supported

There is no evidence here that recall alone is a useful optimization target, that score changes can be treated as improved profit, or that any new model qualifies for the live homepage.
