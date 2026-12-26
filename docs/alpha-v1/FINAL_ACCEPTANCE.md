# FINAL_ACCEPTANCE

## Answers

- **Why was AUC near 0.5?** The paired test does not isolate one single cause, but E4's new volume, institution and market features do not add stable ranking or calibration information. The historical prevalence and target noise remain high, and calibration gets worse when extra features are added.
- **Any useful feature group?** E1 price/momentum can raise H3 recall and occasionally AUC, but its Brier skill is negative. E2/E3 do not add stable value. E4 raises AUC modestly while making Brier worse. F4 minute results change sign across months.
- **Can one model predict H3/H5 profit?** CORE has the best joint calibration/ranking compromise in this fixed study; none reaches the predeclared research goal across blocks.
- **Does cross-stock learning help?** No stable pooled or Platt improvement; M3 relative return signals are small.
- **Do P0–P3 establish positive edge?** No. A few point estimates are positive, but fill counts, alpha and risk gates fail. The 0-fill cases are not hedges.
- **Should a new model go live?** No. The web app keeps CORE and no historical predictions are written to the natural prospective ledger.

## Gate policy

Decision policy is `decision-policy-v2-alpha`. It removes only the fixed win-probability >50% and win-rate lower-bound >50% requirements. It requires the lower 95% bound of the non-overlapping prospective 20-session-block EV to exceed zero, alongside existing risk conditions, ≥50 mature fills and ≥60 prospective trading days. No historical replay counts toward prospective gates. Missing EV confidence evidence fails closed.

## System protection and validation

- Research reads local cached data and MySQL with the reader account and a read-only transaction; no source records or credentials are included in reports.
- CORE model weights, prediction history, scheduler, production MySQL rows and news weighting were not changed.
- Existing Flask routes and UI continue to use original CORE because no candidate passed.
- Automated tests: 18 repository tests plus 4 alpha contract tests passed. The contract checks future-window exclusion, 10-session purge, strict low `<` limit and train-only state thresholds.
- Local 8126 readiness and data APIs are checked separately. Historical study data are not future forecasts.

## Reproducibility

Protocol SHA256: `807f4a85453b4c5843b8684d27885aafea49f0020b12610fe1b813efcbed83bc`. Aggregate prediction results and strategy replay outputs are committed separately from private raw MySQL data. Classification and regression evaluation is date-grouped, expanding-window and purge-aware. All historical outputs are marked `historical_reconstructed_development`.

## Remaining limitations

Natural prospective matured settlements remain zero in the current web snapshot. Historical news publication-time evidence and labeled gold sentiment are not available in this audit. Intraday minutes cover only recent dates. No candidate qualifies for live promotion; collecting prospective forecasts is still necessary to establish real reliability.
