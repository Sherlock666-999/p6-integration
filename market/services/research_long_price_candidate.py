"""TWSE 2330 price-only challenger. Historical inputs, present-day fit, future validation."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal, localcontext
from hashlib import sha256
from statistics import mean, pstdev

from market.services.research_calendar import ResearchCalendarStore
from market.services.research_long_cohort_audit import IDENTITY, FROZEN_COHORT_SHA256, _read_json
from market.services.research_long_horizon import (
    MINIMUM_NONOVERLAPPING_WINDOWS, MINIMUM_SAMPLES, MINIMUM_SIGNAL_DATES, _hash,
)
from market.services.research_long_labels import ResearchLongLabelStore
from market.services.research_public_price_reconstruction import review_public_price_rule
from market.services.research_total_return import LABEL_VERSION, TAIPEI
from market.services.research_twse_csv import _raw_day


VERSION = "twse2330-126-raw-close-momentum-ridge-v1"


def _ridge(x, y):
    """One standardized predictor, unpenalized intercept, fixed L2=1."""
    p = mean(y)
    return dict(intercept=p, coefficient=sum(a * (b - p) for a, b in zip(x, y)) /
                (1 + sum(a * a for a in x)))


def _feature(day, sessions, price):
    if len(sessions) != 61 or sorted(set(sessions)) != sessions or sessions[-1] != day:
        raise ValueError("Expected 61 distinct ordered trading dates ending at signal")
    path = [price(d) for d in sessions]
    with localcontext() as context:
        context.prec = 34
        momentum = path[-1]["close"] / path[0]["close"] - 1
    return dict(signal_date=day.isoformat(), close_momentum_60=str(momentum),
                source_window_sha256=_hash(path), first_session=sessions[0].isoformat())


def build_price_candidate(root, evidence, raw_root, supplement, *, now, execute=False):
    """Only the preselected 50 windows participate. All clocks remain explicit."""
    if now.utcoffset() is None:
        raise ValueError("Aware actual run time required")
    cohort, digest = _read_json(evidence / "frozen-50-result-cohort.json")
    if digest != FROZEN_COHORT_SHA256:
        raise ValueError("Cohort differs from its preselected manifest")
    rule = review_public_price_rule(root / "v3-2330-disclosure-2021-receipt.json")
    if datetime.fromisoformat(rule["actual_retrieved_at"]) > now:
        raise ValueError("Disclosure-rule receipt was not yet collected")
    cal = ResearchCalendarStore(root / "v3-calendar-observations.sqlite3")
    all_labels = ResearchLongLabelStore(root / "v3-long-labels.sqlite3").labels_as_of(
        **IDENTITY, horizon_sessions=126, label_version=LABEL_VERSION, prediction_at=now)
    labels = {datetime.fromisoformat(x["signal_at"]).astimezone(TAIPEI).date().isoformat(): x for x in all_labels}
    scope = dict(exchange="TWSE", since=date(2023, 1, 1), until=date(2024, 12, 31), prediction_at=now)
    calendar = cal.sessions_as_of(**scope)
    sessions = calendar["sessions"]
    indices = {d: i for i, d in enumerate(sessions)}
    close_rows = {}

    def price(day):
        if day in close_rows:
            return close_rows[day]
        if day < date.fromisoformat(rule["conservative_rule_known_from"]):
            raise ValueError("Trading date precedes reviewed disclosure rule")
        receipt_root = raw_root / str(day.year)
        if day == date(2023, 12, 8):
            receipt_root = supplement
        raw, receipt = _raw_day(receipt_root, day, now)
        if not receipt["wire_sha_independently_recomputed"]:
            raise ValueError("Original official wire required")
        op, hi, lo, close = (Decimal(raw["2330"][key]) for key in ("open", "high", "low", "close"))
        if not all(x.is_finite() for x in (op, hi, lo, close)) or not 0 < lo <= min(op, close) <= max(op, close) <= hi:
            raise ValueError("Invalid ordinary-stock OHLC")
        close_rows[day] = dict(day=str(day), close=close, receipt_sha256=receipt["supplied_wire_sha256"],
                               retrieved_at=receipt["retrieved_at"])
        return close_rows[day]

    selected, exclusions = [], []
    for item in cohort["signal_dates"]:
        day, entry, exit_day = (date.fromisoformat(item[k]) for k in ("signal", "entry", "exit"))
        label = labels.get(item["signal"])
        try:
            i = indices[day]
            if indices[entry] != i + 1 or indices[exit_day] != i + 126:
                raise ValueError("Holding dates do not match 126 trading sessions")
            if (label is None or [label["entry_date"], label["exit_date"]] != [item["entry"], item["exit"]]
                    or label["status"] != "ready_research_label" or label["execution_constraints"] != "supplied_source_constraints"
                    or not datetime.combine(exit_day, time(13, 30), TAIPEI)
                    <= datetime.fromisoformat(label["available_at"]) < now):
                raise ValueError("No matching matured exact settlement at actual training time")
            feature = _feature(day, sessions[max(0, i - 60):i + 1], price)
            selected.append(dict(**feature, entry=item["entry"], exit=item["exit"],
                                 label_input_sha256=label["input_sha256"], label_available_at=label["available_at"],
                                 cost_profile_version=label["cost_profile_version"],
                                 net_excess=label["net_excess_vs_frictionless_total_return_index"],
                                 adverse=label["max_adverse_wealth_bound"]))
        except (OSError, KeyError, ValueError, ArithmeticError) as error:
            exclusions.append(dict(signal=item["signal"], reason=str(error)))
    windows, end = 0, None
    for row in sorted(selected, key=lambda x: x["exit"]):
        if end is None or row["signal_date"] > end:
            windows += 1
            end = row["exit"]
    days = len({row["signal_date"] for row in selected})
    qualified = (len(selected) >= MINIMUM_SAMPLES and days >= MINIMUM_SIGNAL_DATES
                 and windows >= MINIMUM_NONOVERLAPPING_WINDOWS
                 and len({row["cost_profile_version"] for row in selected}) == 1)
    report = dict(schema=VERSION, **IDENTITY, horizon_sessions=126, label_version=LABEL_VERSION,
                  feature_names=["close_momentum_60"], feature_policy="public_regular_session_raw_close_reconstruction",
                  retrospective_price_inputs=True, historical_observation_claimed=False,
                  original_timestamps_modified=False, training_as_of=now.isoformat(),
                  prospective_validation_from=(now + timedelta(days=7)).isoformat(),
                  research_only=True, servable=False, metrics=None, fit_calls=0, cohort_sha256=digest,
                  selected=len(selected), signal_dates=days, nonoverlapping_windows=windows,
                  verified_original_price_receipts=len(close_rows),
                  price_disclosure_rule=rule, calendar_revisions=[x["revision"] for x in calendar["sources"]],
                  sample_sha256=_hash(selected), selected_rows=selected, exclusions=exclusions,
                  status="ready_research_fit" if qualified else "blocked_data")
    if qualified and execute:
        raw_x = [float(row["close_momentum_60"]) for row in selected]
        center, scale = mean(raw_x), pstdev(raw_x)
        if scale <= 1e-12:
            return dict(report, status="blocked_data", reason="constant_close_momentum")
        x = [(a - center) / scale for a in raw_x]
        model = dict(schema=VERSION, **IDENTITY, horizon_sessions=126, training_as_of=report["training_as_of"],
                     prospective_validation_from=report["prospective_validation_from"], research_only=True,
                     servable=False, sample_sha256=report["sample_sha256"], label_version=LABEL_VERSION,
                     cost_profile_version=selected[0]["cost_profile_version"], feature_mean=center, feature_scale=scale,
                     ridge_l2=1, net_excess=_ridge(x, [float(row["net_excess"]) for row in selected]),
                     adverse_bound=_ridge(x, [float(row["adverse"]) for row in selected]))
        report.update(status="fitted_research_candidate", fit_calls=2, model=model, model_sha256=_hash(model))
    return report
