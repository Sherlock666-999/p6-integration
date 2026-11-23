"""PIT long-model inputs from independent archives; never fetch or infer missing facts."""

from datetime import datetime, time, timedelta
from decimal import Decimal, localcontext
import hashlib
import json

from market.services.research_fundamental_features import financial_features
from market.services.research_long_horizon import FEATURE_NAMES
from market.services.research_news_features import news_features
from market.services.research_price_store import _utc
from market.services.research_total_return import ReturnBar, TAIPEI, shareholder_path


FEATURE_VERSION = "long-pit-components-v3-verified-evidence"


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def build_long_features(*, exchange, symbol, prediction_at, price_source, action_source,
                        companies, calendars, prices, actions, fundamentals, news):
    """Company/60-session gross shareholder momentum/fiscal/news, all known by cutoff.

    News is explanatory only in the frozen long-sector-ridge-v1 baseline. Optional
    financial values use explicit missing masks; missing momentum blocks its vector.
    """
    cutoff = _utc(prediction_at)
    local = prediction_at.astimezone(TAIPEI)
    if exchange not in {"TWSE", "TPEX"} or not symbol or not price_source or not action_source:
        raise ValueError("long feature identity and declared sources are required")
    missing = []
    provenance = {"feature_version": FEATURE_VERSION, "price_source": price_source, "action_source": action_source}
    times = []
    company = companies.company_as_of(exchange=exchange, symbol=symbol, prediction_at=prediction_at)
    sector = None
    if company is None:
        missing.append("company_not_observed_at_cutoff")
    else:
        provenance["company"] = company
        times.append(company["available_at"])
        if not company["active"] or company["currency"] != "TWD" or company["lot_size"] != 1000:
            missing.append("company_not_eligible_ordinary_stock")
        elif not company["industry_code"].isdigit():
            missing.append("official_industry_unknown")
        else:
            sector = "financial" if company["industry_code"] == "17" else "nonfinancial"

    calendar = calendars.sessions_as_of(exchange=exchange, since=local.date()-timedelta(days=200),
                                       until=local.date(), prediction_at=prediction_at)
    provenance["calendar"] = {key: value for key, value in calendar.items() if key != "sessions"}
    sessions = []
    if calendar["status"] != "available":
        missing.append("official_calendar_not_observed_at_cutoff")
    else:
        times.append(calendar["available_at"])
        sessions = [day for day in calendar["sessions"]
                    if datetime.combine(day, time(13, 30), TAIPEI) <= prediction_at][-61:]
        if len(sessions) != 61:
            missing.append("fewer_than_61_completed_scheduled_sessions")
    momentum = None
    if len(sessions) == 61:
        rows = prices.as_of(exchange=exchange, symbol=symbol, timeframe="D", source=price_source,
                            start_at=datetime.combine(sessions[0], time(0), TAIPEI), prediction_at=prediction_at)
        by_day = {}
        for row in rows:
            start = row.bar_start_at.astimezone(TAIPEI)
            end = row.bar_end_at.astimezone(TAIPEI)
            day = start.date()
            if day > sessions[-1]:
                continue
            row.row()
            # Retained D rows may predate this consumer's stricter contract.
            # Both midnight and market-open origins must cover the full session
            # on one Taipei date before ReturnBar discards their timestamps.
            if end.date() != day or start.time() > time(9) or end.time() < time(13, 30):
                raise ValueError("Long features require a complete same-day daily bar")
            if day in by_day:
                raise ValueError("multiple daily bar starts for the same session")
            by_day[day] = row
        provenance["price_rows"] = [list(row.row()) for _, row in sorted(by_day.items())]
        provenance["price_window"] = {"expected_sessions": [day.isoformat() for day in sessions],
            "missing_price_dates": [day.isoformat() for day in sessions if day not in by_day],
            "unexpected_price_dates": [day.isoformat() for day in sorted(set(by_day)-set(sessions))],
            "latest_observed_price_date": max(by_day).isoformat() if by_day else None,
            "momentum_policy": "60_session_gross_cash_not_reinvested_from_close_to_close"}
        times.extend(_utc(row.available_at) for row in by_day.values())
        state = actions.actions_as_of(exchange=exchange, symbol=symbol, source=action_source,
                                      starts_on=sessions[0], ends_on=sessions[-1], prediction_at=prediction_at)
        provenance["actions"] = {**state, "starts_on": state["starts_on"].isoformat(),
                                 "ends_on": state["ends_on"].isoformat(),
                                 "actions": [list(action.row()) for action in state["actions"]]}
        if state.get("coverage_available_at"):
            times.append(state["coverage_available_at"])
        times.extend(row["available_at"] for row in state.get("coverage_inputs", []))
        times.extend(row["available_at"] for row in state.get("action_revision_inputs", []))
        times.extend(_utc(action.available_at) for action in state["actions"])
        if state["coverage_status"] != "complete":
            missing.append("corporate_action_coverage_not_complete")
        if set(by_day) != set(sessions):
            missing.append("price_calendar_gap_or_unexpected_session")
        else:
            path = [ReturnBar(exchange, symbol, day, row.open, row.high, row.low, row.close,
                              row.volume_shares, row.available_at, row.source, row.revision)
                    for day in sessions for row in [by_day[day]]]
            for bar in path:
                bar.validate()
            if state["coverage_status"] == "complete":
                # The position begins at the first close; issuer-only changes
                # do not alter its shares/cash, but remain in the provenance.
                holding_actions = [action for action in state["actions"]
                    if sessions[0] < action.effective_date <= sessions[-1]
                    and action.kind != "issuer_share_count_change"]
                if any(action.effective_date not in sessions or action.kind == "unmodeled"
                       for action in holding_actions):
                    missing.append("rights_merger_delisting_or_unmodeled_action")
                else:
                    by_date = {}
                    for action in holding_actions:
                        if action.effective_date in by_date:
                            raise ValueError("ambiguous multiple corporate actions on one date")
                        by_date[action.effective_date] = action
                    accounting = shareholder_path(path, by_date, 1000)
                    if accounting["status"] != "ready":
                        missing.append(accounting["missing_reason"])
                    else:
                        with localcontext() as context:
                            context.prec = 34
                            initial = Decimal(1000)*path[0].close
                            momentum = str((accounting["final_shares"]*path[-1].close
                                            + accounting["cash_entitlements"]-initial)/initial)

    releases = fundamentals.releases_as_of(exchange=exchange, symbol=symbol, prediction_at=prediction_at)
    fiscal, used = financial_features(releases, prediction_at=prediction_at,
                                     sector_group=sector or "nonfinancial")
    provenance["fundamentals"] = [list(row.row()) for row in used]
    times.extend(_utc(row.available_at) for row in used)
    explanatory = news_features(news, exchange=exchange, symbol=symbol, prediction_at=prediction_at)
    provenance["news_input_sha256"] = explanatory["input_sha256"]
    if explanatory["source_cutoff"]:
        times.append(explanatory["source_cutoff"])
    values = {"total_return_momentum_60": momentum, **fiscal}
    vector = None
    if not missing and sector is not None and momentum is not None:
        vector = [momentum, fiscal["monthly_revenue_yoy"] or "0", fiscal["net_margin_ttm"] or "0",
                  int(sector == "financial"), int(fiscal["monthly_revenue_yoy"] is None),
                  int(fiscal["net_margin_ttm"] is None)]
    source_cutoff = max(times, default=None)
    if source_cutoff is not None and source_cutoff > cutoff:
        raise ValueError("long feature input exceeds decision cutoff")
    return {"feature_version": FEATURE_VERSION, "exchange": exchange, "symbol": symbol,
            "as_of": cutoff, "status": "ready_research_features" if vector is not None else "blocked_data",
            "research_only": True, "servable": False, "sector_group": sector,
            "features": values, "feature_names": list(FEATURE_NAMES), "model_vector": vector,
            "missing_reasons": missing, "explanatory_news": explanatory,
            "news_used_by_baseline_model": False, "source_cutoff": source_cutoff,
            "input_sha256": _digest(provenance), "provenance": provenance}
