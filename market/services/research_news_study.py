"""Frozen prospective A/B/C/D evaluation. Fits are local to the report."""
from dataclasses import replace
from datetime import date, datetime, time
from statistics import mean

from market.services.daily_forecast_research import (
    _fit_logistic, _fit_ridge, _logit, _sigmoid, _standardizer,
)
from market.services.research_bounded_comparison import metrics, paired_intervals
from market.services.research_news_cash_inputs import P4_TERMS
from market.services.research_news_controls import CONTROL_FEATURES, PRICE_FEATURES
from market.services.research_total_return import TAIPEI


START = date(2026, 11, 30)
TRAIN_END = date(2027, 6, 30)
TEST_START = date(2027, 7, 12)
TEST_END = date(2027, 10, 29)
TRAIN_LOCK = datetime.combine(TEST_START, time(20), TAIPEI)
EVALUATION_LOCK = datetime(2027, 11, 16, 20, tzinfo=TAIPEI)
WINDOWS = ("1", "3", "7")
C_FIELDS = ("score", "independent_events", "score_missing")
TOPICS = ("資本支出與擴產", "合約與訂單", "財報與績效", "供需與成本", "不利事件及解除")
D_FIELDS = ("positive_weighted_score", "negative_weighted_score", "eligible_events",
            "unconfirmed_events", "withdrawn_events", "conflicted_events", "source_count")
FEATURES = {
    "A": PRICE_FEATURES, "B": CONTROL_FEATURES,
    "C": CONTROL_FEATURES + tuple(f"{n}d_{f}" for n in WINDOWS for f in C_FIELDS),
    "D": CONTROL_FEATURES + tuple(f"{n}d_{f}" for n in WINDOWS for f in (*D_FIELDS, *TOPICS)),
}


def vectors(control, windows):
    legacy, structured = [], []
    for days in WINDOWS:
        window = windows[days]
        score = window["news_score"]
        legacy.extend((float(score) if score is not None else 0.0,
                       float(window["independent_events"]), float(score is None)))
        structured.extend(float(window[key]) for key in D_FIELDS)
        structured.extend(float(window["event_topic_counts"].get(topic, 0)) for topic in TOPICS)
    return {"A": control["a"], "B": control["b"],
            "C": control["b"] + tuple(legacy), "D": control["b"] + tuple(structured)}


def study_plan():
    return dict(schema="p4-2330-prospective-ablation-v1", first_session=START.isoformat(),
                train_until=TRAIN_END.isoformat(), test_from=TEST_START.isoformat(),
                test_until=TEST_END.isoformat(), evaluation_as_of=EVALUATION_LOCK.isoformat(),
                min_train=100, min_test=30, min_structured_each_split=10,
                min_official_embargo_sessions=5, feature_names=FEATURES,
                logistic_penalty=0.5, ridge_penalty=1.0, calibrator=None,
                predeclared_signal="probability_ge_0_5_and_expected_net_return_gt_0",
                policy_net_return="conditional_cash_label_at_signal_otherwise_zero_per_opportunity",
                control_inputs="official_previous_market_close_and_monthly_yoy_finmind_prior_session",
                paired_bootstrap=dict(draws=500, block=10, seed=20261123),
                target="model_independent_exact_absolute_cash_v1",
                cash_terms={key: str(value) for key, value in P4_TERMS.items()},
                cash_shares=1000)


def evaluate(records, sessions):
    """Use one fixed holdout; its outcomes only affect reporting and coverage gates."""
    plan = study_plan()
    embargo = [day for day in sessions if TRAIN_END < day < TEST_START]
    train = [row for row in records if START <= row["sample"].signal_date <= TRAIN_END
             and row["sample"].exit_date < TRAIN_END and row["label_known_at"] < TRAIN_LOCK]
    test = [row for row in records if TEST_START <= row["sample"].signal_date <= TEST_END
            and row["label_known_at"] <= EVALUATION_LOCK]
    expected_test_days = sum(TEST_START <= day <= TEST_END for day in sessions)
    sizes = dict(train=len(train), test=len(test), embargo_sessions=len(embargo),
                 expected_test_sessions=expected_test_days,
                 structured_train=sum(r["structured"] for r in train),
                 structured_test=sum(r["structured"] for r in test))
    if (len(embargo) < plan["min_official_embargo_sessions"]
            or len(train) < plan["min_train"] or len(test) < plan["min_test"]
            or min(sizes["structured_train"], sizes["structured_test"]) < plan["min_structured_each_split"]
            or len({r["sample"].net_return > 0 for r in train}) < 2):
        return dict(status="blocked_frozen_fold_coverage", split=sizes, metrics=None, fit_calls=0)
    if (any(r["sample"].signal_date not in sessions for r in (*train, *test))
            or len({r["sample"].signal_date for r in (*train, *test)}) != len(train)+len(test)):
        raise ValueError("P4 fold requires one matched sample per official session")
    train.sort(key=lambda row: row["sample"].signal_date)
    test.sort(key=lambda row: row["sample"].signal_date)
    scored, results = {}, {}
    for arm, names in FEATURES.items():
        training = [replace(row["sample"], features=row["vectors"][arm]) for row in train]
        means, scales = _standardizer(training, feature_count=len(names))
        logistic = _fit_logistic(training, means, scales, penalty=plan["logistic_penalty"])
        returns = _fit_ridge(training, means, scales, "net_return", penalty=plan["ridge_penalty"])
        risk = _fit_ridge(training, means, scales, "max_adverse", penalty=plan["ridge_penalty"])
        if any(model is None for model in (logistic, returns, risk)):
            raise ValueError("Frozen P4 estimator could not fit")
        rows = []
        for row in test:
            sample = replace(row["sample"], features=row["vectors"][arm])
            probability = _sigmoid(_logit(logistic, sample))
            expected_return = _logit(returns, sample)
            signal = probability >= 0.5 and expected_return > 0
            rows.append(dict(date=sample.signal_date.isoformat(), exit_date=sample.exit_date.isoformat(),
                win=int(sample.net_return > 0), net_return=float(sample.net_return),
                risk=float(sample.max_adverse), probability=probability,
                expected_return=expected_return, expected_risk=_logit(risk, sample),
                policy_signal=signal, policy_net_return=float(sample.net_return) if signal else 0.0))
        scored[arm] = rows
        passing = [r for r in rows if r["policy_signal"]]
        results[arm] = dict(metrics(rows), matched_inference_coverage=len(rows)/expected_test_days,
                            conditional_signal=dict(count=len(passing), coverage=len(passing)/len(rows),
                                net_return_per_matched_opportunity=mean(r["policy_net_return"] for r in rows),
                                mean_net_return=mean(r["net_return"] for r in passing) if passing else None,
                                mean_adverse_wealth_bound=mean(r["risk"] for r in passing) if passing else None))
    paired = {f"D-{control}": paired_intervals([(scored[control], scored["D"])],
              include_policy_net_return=True, **plan["paired_bootstrap"]) for control in ("B", "C")}
    return dict(status="evaluated_frozen_research", split=sizes, metrics=results,
                paired=paired, fit_calls=3*len(FEATURES))
