"""Read-only model-independent 2330 P4 snapshot and cash-label adapter."""
from datetime import datetime, timedelta
from decimal import Decimal

from market.services.research_2330_capital import COMPOSITE_SOURCE, Composite2330Actions
from market.services.research_2330_tradability import SOURCE as CONSTRAINT_SOURCE, ReviewedCashEvidence
from market.services.research_absolute_labels import build_absolute_net_return_label, build_absolute_realized_inputs
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_features import ResearchFeatureStore
from market.services.research_observed_labels import holding_schedule
from market.services.research_price_store import ResearchPriceStore, _utc
from market.services.research_shadow_inputs import FEATURE_VERSION, TAIPEI
from market.services.trading_costs import validate_cost_date


P4_TERMS = {
    "commission_rate": Decimal("0.001425"), "discount_tenths": Decimal("10"),
    "minimum_fee": Decimal("20"), "sell_tax_rate": Decimal("0.003"),
    "slippage_bps": Decimal("0"), "trade_type": "ordinary",
}


def observed_signals(root, cutoff):
    store = ResearchFeatureStore(root / "v3-daily-feature-observations.sqlite3")
    if not store.path.is_file():
        return []
    with store._connect("ro") as connection:
        rows = connection.execute("""SELECT prediction_at,created_at FROM research_feature_snapshot
            WHERE exchange='TWSE' AND symbol='2330' AND feature_version=?
            AND prediction_at<=? AND created_at<=? ORDER BY prediction_at LIMIT 1001""",
            (FEATURE_VERSION, _utc(cutoff), _utc(cutoff))).fetchall()
    if len(rows) > 1000:
        raise ValueError("P4 prospective feature bound reached")
    return [text for text, created in rows
            if datetime.fromisoformat(text) <= datetime.fromisoformat(created)
               <= datetime.fromisoformat(text)+timedelta(minutes=5)]


def validate_profiles(profiles):
    if len(profiles) > 3:
        raise ValueError("At most three independently reviewed P4 cost periods")
    for profile in profiles:
        if any(getattr(profile, field) != value for field, value in P4_TERMS.items()):
            raise ValueError("P4 fee assumptions are frozen to the existing 2330 scenario")
        validate_cost_date(profile.valid_from, profile)
        validate_cost_date(profile.valid_through, profile)
    for previous, following in zip(profiles, profiles[1:]):
        if previous.valid_through >= following.valid_from:
            raise ValueError("P4 cost periods must be disjoint and sorted")


def realized_cash(root, signal, horizon, cutoff, profiles):
    if not profiles:
        return None, ["p4_reviewed_cost_periods_not_configured"]
    calendars = ResearchCalendarStore(root / "v3-calendar-observations.sqlite3")
    if not calendars.path.is_file():
        return None, ["missing_calendar_archive"]
    schedule = holding_schedule(calendars, exchange="TWSE", signal_date=signal.astimezone(TAIPEI).date(),
                                horizon=horizon, as_of=cutoff)
    if schedule["status"] != "available":
        return None, [schedule["missing_reason"]]
    entry, exit_day = schedule["sessions"][1], schedule["sessions"][-1]
    selected = [p for p in profiles if p.valid_from <= entry <= exit_day <= p.valid_through]
    if not selected:
        return None, ["p4_no_single_reviewed_cost_period_covers_holding"]
    result = build_absolute_realized_inputs(
        ResearchPriceStore(root/"v3-cached-price-observations.sqlite3"), calendars,
        Composite2330Actions(root/"v3-corporate-actions.sqlite3"),
        ReviewedCashEvidence(root/"v3-return-evidence.sqlite3"),
        exchange="TWSE", symbol="2330", action_source=COMPOSITE_SOURCE,
        constraint_source=CONSTRAINT_SOURCE, profile=selected[0], signal_at=signal,
        horizon=horizon, as_of=cutoff, price_source="TWSEOfficialDailyOpenData",
    )
    if result["status"] != "ready_inputs":
        return None, result["missing"]
    label = build_absolute_net_return_label(**result["label_options"], label_as_of=cutoff)
    if label["status"] != "ready_research_label":
        return None, [label["missing_reason"]]
    label["available_at"] = max(label["available_at"], schedule["available_at"])
    return label, []
