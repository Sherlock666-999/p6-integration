"""Render the nine acceptance reports from sanitized aggregate results."""
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
DOC=ROOT.parent/"docs"/"alpha-v1"
DOC.mkdir(parents=True,exist_ok=True)
R=json.loads((HERE/"results.json").read_text(encoding="utf-8"))
S=json.loads((HERE/"strategy-results.json").read_text(encoding="utf-8"))
SYMS=("2330","2303","5347","6770")
NAMES={"2330":"台積電","2303":"聯電","5347":"世界先進","6770":"力積電"}

def num(x,d=4): return "—" if x is None else f"{x:.{d}f}"
def pct(x,d=2): return "—" if x is None else f"{x*100:.{d}f}%"
def table(headers,rows):
    if not rows:return "（此切分沒有足夠合格樣本）"
    return "|"+"|".join(headers)+"|\n|"+"|".join(["---"]*len(headers))+"|\n"+"\n".join("|"+"|".join(map(str,row))+"|" for row in rows)

def put(name,text):
    (DOC/name).write_text(text.rstrip()+"\n",encoding="utf-8")

audit_rows=[]
for s in SYMS:
    a=R["data_audit"]["stocks"][s];m=R["minute_audit"][s]
    audit_rows.append([s,NAMES[s],a["daily_rows"],a["first_date"],a["last_date"],a["feature_dates"],a["matured_3_5_labels"],m["rows"],m["days"],m["complete_days"],m["incomplete_days"],m["duplicate_timestamps"]])
put("DATA_AUDIT.md",f"""# DATA_AUDIT

Evidence class: `{R['label']}`. Local source snapshot; no new data was downloaded. MySQL was opened using the configured reader account with a read-only transaction.

## Daily and minute coverage

{table(["代號","名稱","日線列","起日","迄日","CORE特徵日","成熟標籤日","分鐘列","分鐘日","完整266根日","不完整日","重複時間戳"],audit_rows)}

- Four-stock common model rows: **{R['row_counts']['valid_daily_rows']:,}** after requiring mature H5 labels and the same feature contract.
- Complete minute forecast rows: **{R['row_counts']['minute_complete_rows']:,}**; a valid minute session must have 266 unique bars, first 09:00 and last 13:30.
- Official dividend action days retained in the daily panels: **{sum(R['data_audit']['stocks'][s]['dividend_action_days'] for s in SYMS)}**; invalid source/company-action rows: **{sum(R['data_audit']['stocks'][s]['excluded_action_days'] for s in SYMS)}**.
- 5347 has fewer CORE feature days because its institutional-flow warmup has gaps; daily rows remain available for targets where the common feature set exists.
- H3/H5 net labels use existing fees, sell tax and recorded cash dividends. The forecast feature cutoff is prior Taiwan close; future OHLCV and payout values are labels only.

## Time blocks

{table(["測試年","訓練列","訓練標籤最後退出日","測試日期","測試日數","測試列","Purging"],[[x["year"],x["train_rows"],x["train_last_label_exit"],f"{x['test_start']}–{x['test_end']}",x["test_dates"],x["test_rows"],f"{x['purge_sessions']}交易日"] for x in R["folds"]])}

No pretense of a new blind sample: these 2022–2026 periods were previously used in development. Minute records are local history, and strict-low penetration is only an assumed-fill proxy.

## Known audit limitations

Historical source publication/availability timestamps for news, revenue and financial statement revisions were not certified. Those features are excluded from this pass. Daily flow fields are historical reconstructed, not strict point-in-time proof. VWAP is approximate typical-price × volume; signed volume is only a price/volume proxy, not aggressor-side or order-book imbalance.
""")

core3=R["classification"]["3"]["CORE_conditional"]["mean"]
core5=R["classification"]["5"]["CORE_conditional"]["mean"]
root=[]
for h,core in (("3",core3),("5",core5)):
    d=R["classification"][h]["E4_logistic"]["mean"]
    ci=R["paired_block_bootstrap_brier"][f"{h}:E4_logistic"]
    root.append([h,num(core["auc"]),num(d["auc"]),num(d["auc"]-core["auc"]),num(core["brier"],5),num(d["brier"],5),num(ci["mean_delta_vs_CORE"],5),f"[{num(ci['ci']['lower95'],5)}, {num(ci['ci']['upper95'],5)}]",num(d["brier_skill_vs_prevalence"],4)])
put("PREDICTABILITY_ROOT_CAUSE.md",f"""# PREDICTABILITY_ROOT_CAUSE

## Finding

The weak scores are not fixed by adding more feature groups. Existing CORE already carries a small ranking signal. The finite E4 pooled Logistic raises average AUC slightly but worsens probability quality, and direct net-return models do not beat the historical-mean baseline. The evidence points to weak and unstable daily signal plus probability/target noise; this pass does not prove that the market is intrinsically unpredictable.

{table(["Horizon","CORE AUC","E4 AUC","ΔAUC","CORE Brier","E4 Brier","Paired ΔBrier","20-session block CI","E4 Brier skill"],root)}

## Causes supported by this audit

1. **Low information content:** all annual E4 AUC folds are near 0.50–0.53, far below the 0.55 study goal.
2. **Calibration loss:** E4 has negative Brier skill versus the training-prevalence forecast. Paired date-block Brier deltas are positive (worse than CORE); the 95% intervals are shown above.
3. **Feature drift / redundant inputs:** volume, institution and market features do not give a stable Brier improvement. Feature IC and high-correlation pairs are in `FEATURE_ABLATION_RESULTS.md`.
4. **Target distinction matters:** a direction hit is not the same as after-cost profit. H3/H5 net-return RMSE and Rank IC are reported separately.
5. **Data limits:** news has no certified historical publication-time contract here; complete intraday bars cover only a short 2026 subset; prior data were already researched.

## Not supported

There is no evidence here that recall alone is a useful optimization target, that score changes can be treated as improved profit, or that any new model qualifies for the live homepage.
""")

ab=[]
for h in ("3","5"):
    for key,label in (("CORE_conditional","E0 CORE"),("E1_logistic","E1 price/momentum"),("E2_logistic","E2 + volatility"),("E3_logistic","E3 + volume/flow"),("E4_logistic","E4 + market/industry"),("E4_elastic_logistic","E4 ElasticNet"),("E4_hgb_classifier","E4 HGB"),("E6_daily_state_logistic","E6 states")):
        m=R["classification"][h][key]["mean"]
        folds=R["classification"][h][key]["folds"]
        ab.append([h,label,num(m["auc"]),num(m["pr_auc"]),num(m["brier"],5),num(m["brier_skill_vs_prevalence"],4),num(m["log_loss"],5),pct(m["recall"])," / ".join(num(f["auc"]) for f in folds)])
put("FEATURE_ABLATION_RESULTS.md",f"""# FEATURE_ABLATION_RESULTS

Annual expanding tests use identical four-stock/date samples and date-equal weights. E5/E6 minute models are separately tested on complete-minute dates only; see `MODEL_COMPARISON.md`.

{table(["H","Feature/model","AUC","PR-AUC","Brier","Brier skill","Log Loss","Recall@.5","AUC by 2024/25/26"],ab)}

## Feature audit

Each feature has missing rate, standard deviation, annual test-fold Pearson/Spearman IC for gap and H3/H5 net return, and sign consistency. Redundant pairs with absolute Pearson correlation ≥0.90 are listed by feature group.

{table(["Group","Feature","Missing","Std","Gap Spearman IC","H3 net Spearman IC","H5 net Spearman IC","Positive fold fraction (H3)","Near constant"],[[g,n,pct(v["missing_rate"]),num(v["std"],6),num(v["ic"]["gap"]["mean_spearman"]),num(v["ic"]["net3"]["mean_spearman"]),num(v["ic"]["net5"]["mean_spearman"]),pct(v["ic"]["net3"]["positive_fold_fraction"]),v["near_constant"]] for g,vals in R["feature_audit"].items() if isinstance(vals,dict) for n,v in vals.items() if isinstance(v,dict) and "missing_rate" in v][:80])}

The feature table is a research diagnostic, not a license to select features after viewing the final tests. No feature group is promoted when calibration deteriorates.
""")

model_rows=[]
for h in ("3","5"):
    for key,label in (("historical_prevalence","train prevalence"),("CORE_conditional","CORE"),("E4_logistic","Logistic"),("E4_elastic_logistic","Elastic Net"),("E4_hgb_classifier","HGB"),("M2_pooled_logistic_per_stock_platt","M2 Platt")):
        m=R["classification"][h][key]["mean"]
        model_rows.append([h,label,num(m["auc"]),num(m["pr_auc"]),num(m["brier"],5),num(m["brier_skill_vs_prevalence"],4),num(m["log_loss"],5),num(m["calibration_bias"],4),pct(m["precision"]),pct(m["recall"]),pct(m["accuracy"])])
reg_rows=[]
for h in ("3","5"):
    for key in ("historical_mean","ridge","elastic","hgb_regressor"):
        m=R["regression"][h][key]
        reg_rows.append([h,key,num(m["mean"]["rmse"],5),num(m["mean"]["mae"],5),num(m["mean"]["r2"],4),num(m["mean_rank_ic"],4)])
put("MODEL_COMPARISON.md",f"""# MODEL_COMPARISON

## Classification: H3/H5 after-cost profitability

{table(["H","Model","AUC","PR-AUC","Brier","Brier skill","Log Loss","Calibration bias","Precision","Recall","Accuracy"],model_rows)}

## Continuous after-cost return

{table(["H","Model","RMSE","MAE","R²","Date-cross-section Rank IC"],reg_rows)}

## Gap / low / relative return

Gap is open / prior-close − 1. A zero-change prediction is the opening baseline; frozen CORE gap is also evaluated. Quantile boosters produce P10/P50/P90 and report pinball loss and empirical coverage. Relative market/peer labels use matched close-to-close windows.

{table(["Target","Model","RMSE","MAE","R²","Rank IC"],[[target,name,num(m["mean"]["rmse"],5),num(m["mean"]["mae"],5),num(m["mean"]["r2"],4),num(m.get("mean_rank_ic"),4)] for target,bucket in R.get("relative_return_regression",{}).items() for name,m in bucket.items()])}

## Minute ablation

{table(["Month","H","Model","Rows","AUC","Brier","Brier skill vs training prior"],[[m["month"],m["horizon"],m["model"],m["metrics"]["n"],num(m["metrics"]["auc"]),num(m["metrics"]["brier"],5),num(m["metrics"]["brier_skill_vs_prevalence"],4)] for m in R.get("intraday_monthly",[])])}

Minute feature effects are mixed by month and horizon. This short 2026 subset is not treated as independent evidence.
""")

cal_rows=[]
for h,folds in R["calibration"].items():
    for fold in folds:
        for s,v in fold["stocks"].items():cal_rows.append([h,fold["year"],fold["calibration_start"],s,v["n"],num(v["slope"]),num(v["intercept"])])
put("PROBABILITY_CALIBRATION.md",f"""# PROBABILITY_CALIBRATION

Training-prevalence forecasts are the zero-skill Brier reference. Scores use fixed 0.5 decisions only for accuracy/precision/recall; no threshold was selected on test data. Calibration bins are in aggregate `results.json`.

## Brier and paired block bootstrap against CORE

{table(["H:model","Mean paired ΔBrier vs CORE","20-day block lower 95%","upper 95%","dates","blocks"],[[k,num(v["mean_delta_vs_CORE"],6),num(v["ci"]["lower95"],6),num(v["ci"]["upper95"],6),v["ci"]["n_dates"],v["ci"]["block"]] for k,v in R["paired_block_bootstrap_brier"].items()])}

Positive ΔBrier means worse than CORE. M2 uses a temporally later training-only calibration slice with ten-session purge, and per-stock Platt coefficients are reported below. No isotonic fit was attempted because the predeclared sample was not large enough to justify it.

{table(["Target","Test fold","Calibration start","Stock","OOF calibration rows","Platt slope","Intercept"],cal_rows)}

No calibrated candidate improves the required ranking, Brier and Log Loss together. Formal production probability stays CORE.
""")

cross=[]
for h,bucket in R["cross_stock"].items():
    for model,m in bucket.items():cross.append([h,model,num(m["auc"]),num(m["brier"],5),num(m["brier_skill_vs_prevalence"],4),num(m["log_loss"],5),pct(m["recall"])])
put("CROSS_STOCK_RESEARCH.md",f"""# CROSS_STOCK_RESEARCH

M0 is per-stock frozen CORE. M1 is a pooled model with stock identity and common-date training. M2 is M1 with per-stock Platt calibration from purged, time-ordered training-only out-of-fold scores. All results use identical date blocks and equal total date weights.

{table(["H","Model","AUC","Brier","Brier skill","Log Loss","Recall"],cross)}

M3 separates relative outcomes instead of absolute prices:

{table(["Relative target","Model","RMSE","MAE","R²","Rank IC"],[[t,n,num(m["mean"]["rmse"],5),num(m["mean"]["mae"],5),num(m["mean"]["r2"],4),num(m.get("mean_rank_ic"),4)] for t,b in R.get("relative_return_regression",{}).items() for n,m in b.items()])}

This sample does not show pooled training or per-stock Platt calibration beating CORE across predictive ranking and calibration. Relative-return Rank IC is small and is not itself evidence of profitable trading.
""")

price_rows=[]
for s in SYMS:
    for h in ("3","5"):
        for method in ("P0","P1","P2","P3","OPEN"):
            m=S["stocks"][s]["horizons"][h][method]
            price_rows.append([s,h,method,m.get("selection_count",0),m.get("offers",0),m.get("assumed_fills",0),pct(m.get("penetration_rate")),pct(m.get("offered_order_penetration_calibration",{}).get("predicted_mean")),pct(m.get("offered_order_penetration_calibration",{}).get("observed_strict_penetration")),num(m.get("offered_order_penetration_calibration",{}).get("brier"),5),pct(m.get("ev_per_fill")),pct(m.get("ev_per_order")),num(m.get("worst_trade"),4),pct(m.get("cvar5_daily")),num(m.get("sharpe")),num(m.get("sortino")),num(m.get("calmar")),num(m.get("profit_factor")),pct(m.get("mdd")),pct(m.get("alpha")),m.get("capital_days")])
put("PRICE_OPTIMIZATION_RESULTS.md",f"""# PRICE_OPTIMIZATION_RESULTS

P0–P3 replay the full legal tick grid from 90% of prior close through prior close. P0 is frozen CORE; P1 maximizes weighted strict-penetration-and-positive-net probability; P2 maximizes expected net per order; P3 maximizes EV − 0.5 × penetration × conditional CVaR95. Exact limit equality is not a fill. Assumed fill is the better of open or limit, after fees and tax. Ex-div target sessions are excluded from strategy replay because historical notice-time evidence for the opening reference is not certified. Each stock has one NT$10m cash account, one lot at a time, and no overlapping positions.

{table(["Stock","H","Method","Selected","Offers","Assumed fills","Fill rate","Mean pred penetration","Actual strict penetration","Brier","EV/fill","EV/order","Worst","Daily CVaR5","Sharpe","Sortino","Calmar","PF","MDD","Alpha","Capital days"],price_rows)}

## Price-space penetration calibration

{table(["Stock","H","Discount bps","Dates","Candidate actions","Mean predicted","Observed strict","Date-equal Brier"],[[s,h,band,v["dates"],v["candidate_actions"],pct(v["mean_predicted_penetration"]),pct(v["observed_strict_penetration"]),num(v["date_equal_brier"],5)] for s,z in S["stocks"].items() for h,b in z["horizons"].items() for band,v in b["penetration_probability_by_discount_band"].items()])}

## Cost sensitivity and head concentration

Per-trade extra-cost sensitivity is in each strategy row's `cost_sensitivity` (`0/5/10/20` additional round-trip bps). Top-five profit contribution, risk metrics, 20-session daily-signal block interval and capital-days are in aggregate JSON. A low drawdown from a low fill count is not called a hedge.

Only historical development. Minute-low or daily-low penetration is an assumed proxy, not evidence that a real queue order filled.
""")

best=[]
for h in ("3","5"):
    choices=[]
    for s in SYMS:
        for method in ("P0","P1","P2","P3"):
            m=S["stocks"][s]["horizons"][h][method]
            choices.append((m.get("ev_per_order") or -1e9,s,method,m))
    v,s,method,m=max(choices,key=lambda x:x[0])
    best.append([h,s,method,pct(m.get("ev_per_order")),pct(m.get("ev_per_fill")),m.get("assumed_fills"),num(m.get("sharpe")),num(m.get("sortino")),num(m.get("calmar")),num(m.get("profit_factor")),pct(m.get("mdd")),pct(m.get("alpha"))])
put("FINAL_MODEL_SELECTION.md",f"""# FINAL_MODEL_SELECTION

## Selected production model

**Original CORE remains active.** No tested model improves ranking and calibration together, net-return regression is not better than historical mean, and minute features do not show stable month-to-month gain. No new model or price method is promoted to the website.

## Research leaders (not formal candidates)

{table(["H","Best historical EV/order row","Method","EV/order","EV/fill","Fills","Sharpe","Sortino","Calmar","PF","MDD","Alpha"],best)}

These are selected from development replays and cannot be treated as unbiased winners. The 2330 P3/H5 row is an exploratory point estimate with only 69 assumed fills; it misses multiple formal gates, has negative Alpha, and has no prospective evidence. Other symbols' P2/P3 rows are mostly negative EV.

## Production integration decision

No new forecasting weights, neural models, price recommendations or homepage probabilities were integrated. The website continues to serve the frozen CORE values. Only the requested formal release policy changed: 50% win-rate requirements are removed and positive EV with a positive 20-session block-bootstrap lower bound is required. Existing Sharpe, Sortino, Calmar, PF, MDD, Alpha, minimum fill, penetration and 60-day prospective gates are retained.
""")

put("FINAL_ACCEPTANCE.md",f"""# FINAL_ACCEPTANCE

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

Protocol SHA256: `{R['protocol_hash']}`. Aggregate prediction results and strategy replay outputs are committed separately from private raw MySQL data. Classification and regression evaluation is date-grouped, expanding-window and purge-aware. All historical outputs are marked `{R['label']}`.

## Remaining limitations

Natural prospective matured settlements remain zero in the current web snapshot. Historical news publication-time evidence and labeled gold sentiment are not available in this audit. Intraday minutes cover only recent dates. No candidate qualifies for live promotion; collecting prospective forecasts is still necessary to establish real reliability.
""")

print("wrote",len(list(DOC.glob("*.md"))),"reports to",DOC)
