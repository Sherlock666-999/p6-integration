"""The fixed, observed-only non-news controls for the 2330 P4 experiment."""
from datetime import datetime, timedelta
from decimal import Decimal
import math

from market.services.daily_forecast_research import FEATURE_NAMES
from market.services.research_features import ResearchFeatureStore
from market.services.research_fundamentals import ResearchFundamentalStore
from market.services.research_fundamental_features import financial_features
from market.services.research_p4_institutional import JOB as FINMIND_JOB, METRICS as FINMIND_METRICS, SOURCE as FINMIND_SOURCE
from market.services.research_price_store import _utc
from market.services.research_public_feeds import ResearchPublicFeedStore
from market.services.research_shadow_inputs import FEATURE_VERSION, validate_shadow_input
from market.services.research_shadow_models import sha


MARKET_SOURCE = "twse_total_return"
REVENUE_SOURCE = "twse_2330_monthly_revenue"
INSTITUTIONAL_SOURCE = "TEJ_PRO_XLSX_2330_INSTITUTIONAL_V1"
INSTITUTIONAL_METRICS = tuple(
    f"tej_reported.institutional.{name}買賣超(千股)" for name in ("外資", "投信", "自營")
)
FINMIND_START = "2026-11-27"
PRICE_FEATURES = ("stock_return_1d", "prior_market_total_return_1d")
TECHNICAL_FEATURES = FEATURE_NAMES[1:-1]
CONTROL_FEATURES = PRICE_FEATURES + TECHNICAL_FEATURES + (
    "prior_foreign_net_per_share_traded", "prior_trust_net_per_share_traded",
    "prior_dealer_net_per_share_traded", "monthly_revenue_yoy",
)


def control_evidence(root, signal, predictions):
    price = ResearchFeatureStore(root / "v3-daily-feature-observations.sqlite3")
    index = ResearchPublicFeedStore(root / "v3-public-official-feeds.sqlite3")
    funds = ResearchFundamentalStore(root / "v3-tej-2330-intake.sqlite3")
    company = ResearchFundamentalStore(root / "v3-fundamental-observations.sqlite3")
    identity = {"exchange": "TWSE", "symbol": "2330"}
    snapshot = (price.load_feature(**identity, prediction_at=signal, feature_version=FEATURE_VERSION)
                if price.path.is_file() else None)
    if snapshot is None:
        return {"missing": ["missing_immutable_daily_feature_snapshot"]}
    payload = snapshot["features"]
    captured = datetime.fromisoformat(snapshot["created_at"])
    deadline = min((datetime.fromisoformat(p["prediction_at"]) for p in predictions),
                   default=signal+timedelta(minutes=5))
    if (any(payload.get(k) != v for k, v in identity.items())
            or payload.get("source_cutoff") != snapshot["source_cutoff"]
            or payload.get("input_sha256") != snapshot["input_sha256"]
            or any(p["input_sha256"] != snapshot["input_sha256"]
                   or p["feature_sha256"] != snapshot["feature_sha256"] for p in predictions)
            or datetime.fromisoformat(payload["prediction_at"]) != signal
            or not signal <= captured <= deadline):
        raise ValueError("P4 daily snapshot does not match the prospective prediction")
    validate_shadow_input(payload)
    evidence = payload["provenance"]
    index_days = evidence["expected_sessions"][-3:-1]
    prior_day = index_days[-1]
    missing = []
    market_rows = (
        index.observations_for_events(source_key=MARKET_SOURCE, event_keys=index_days,
                                      prediction_at=signal, require_committed=True)
        if index.path.is_file() else []
    )
    market_usable = (len(market_rows) == 2 and all(
        row["trade_date"] == day and row["return_basis"] == "total_return_index"
        and row["reference_market"] == "TWSE" and row["currency"] == "TWD"
        and Decimal(row["close"]).is_finite() and Decimal(row["close"]) > 0
        and datetime.fromisoformat(row["committed_at"]) <= signal
        for row, day in zip(market_rows, index_days)
    ))
    if not market_usable:
        missing.append("missing_prior_point_in_time_market_closes")
    use_finmind = evidence["expected_sessions"][-1] >= FINMIND_START
    flow_store, flow_source, flow_metrics, unit, multiplier = (
        (company, FINMIND_SOURCE, FINMIND_METRICS, "shares", 1) if use_finmind else
        (funds, INSTITUTIONAL_SOURCE, INSTITUTIONAL_METRICS, "thousand_shares_reported", 1000)
    )
    institutional = (flow_store.releases_as_of(**identity, prediction_at=signal, period_end=prior_day,
                       source=flow_source) if flow_store.path.is_file() else [])
    chosen = {row.metric: row for row in institutional if row.metric in flow_metrics}
    volume = evidence["price_rows"][-2][13]
    if type(volume) is not int or volume <= 0 or payload["features"]["volume_missing"] != 0:
        missing.append("missing_observed_share_volume")
    flow_usable = all(metric in chosen and chosen[metric].unit == unit
                      and chosen[metric].period_basis == "instant" and chosen[metric].value is not None
                      for metric in flow_metrics)
    if flow_usable and use_finmind:
        clocks = {(row.revision, _utc(row.available_at)) for row in chosen.values()}
        if len(clocks) == 1:
            revision, available = next(iter(clocks))
            with flow_store._connect("ro") as connection:
                receipt = connection.execute("""SELECT 1 FROM research_job_run
                    WHERE job_key=? AND status='committed' AND finished_at=? AND finished_at<=?
                    AND json_extract(result_json,'$.response_sha256')=?
                    AND json_extract(result_json,'$.session')=?
                    AND json_extract(result_json,'$.http_status')=200""",
                    (FINMIND_JOB, available, _utc(signal), revision, prior_day)).fetchone()
            flow_usable = receipt is not None
        else:
            flow_usable = False
    if not flow_usable:
        missing.append("missing_prior_point_in_time_institutional_flows")
    releases = (company.releases_as_of(**identity, prediction_at=signal)
                if company.path.is_file() else [])
    fundamental, used = financial_features(releases, prediction_at=signal, sector_group="nonfinancial")
    revenue = fundamental["monthly_revenue_yoy"]
    revenue_evidence = [row.row() for row in used if row.metric == "monthly_revenue.year_over_year_pct"]
    revenue_missing = fundamental["revenue_missing_reason"]
    if use_finmind:
        signal_day = datetime.fromisoformat(evidence["expected_sessions"][-1]).date()
        period = signal_day.replace(day=1)-timedelta(days=1)
        keys = []
        for _ in range(3):
            keys.append("2330:"+period.isoformat())
            period = period.replace(day=1)-timedelta(days=1)
        official = (index.observations_for_events(source_key=REVENUE_SOURCE, event_keys=keys,
                    prediction_at=signal, require_committed=True) if index.path.is_file() else [])
        recent = [row for row in official if row["symbol"] == "2330" and row["unit"] == "percent"
                  and 0 < (signal_day-datetime.fromisoformat(row["period_end"]).date()).days <= 75]
        revenue_evidence = recent[-1:]
        revenue = str(Decimal(recent[-1]["month_yoy_pct"])/100) if recent else None
        revenue_missing = "missing_official_point_in_time_monthly_revenue"
    if revenue is None:
        missing.append(revenue_missing)
    result = {"missing": missing, "price_snapshot_sha256": snapshot["feature_sha256"],
              "market_session": prior_day, "ttm_margin_status": fundamental["margin_missing_reason"]}
    if missing:
        return result
    a = (payload["features"]["return_1d"],
         float(Decimal(market_rows[1]["close"]) / Decimal(market_rows[0]["close"]) - 1))
    flows = tuple(float(chosen[metric].value * multiplier / volume) for metric in flow_metrics)
    technical = tuple(payload["features"][name] for name in TECHNICAL_FEATURES)
    b = a + technical + flows + (float(revenue),)
    if not all(math.isfinite(value) for value in b):
        raise ValueError("P4 controls must be finite")
    manifest = dict(price_sha256=snapshot["feature_sha256"], market=market_rows,
                    flows=[chosen[m].row() for m in flow_metrics],
                    revenue=revenue_evidence)
    return dict(result, a=a, b=b, sha256=sha(manifest))
