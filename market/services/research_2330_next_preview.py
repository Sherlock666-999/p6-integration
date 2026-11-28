"""Pre-open research preview, separate from the scheduled 20:00 signal archive."""
from datetime import datetime, time, timedelta
import json

from market.services.research_2330_entry_runtime import context_for_horizon, live_input, model_runs, score
from market.services.research_2330_entry_training import CALENDAR, private_path
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_historical_minute_shadow import root_path
from market.services.research_price_store import _utc
from market.services.research_shadow_models import sha
from market.services.trading_costs import ordinary_stock_tick
from market.services.research_total_return import TAIPEI
from decimal import Decimal, InvalidOperation

SCHEMA = "2330-next-session-preopen-preview-v1"


def build_preview(root, *, now):
    root = root_path(root)
    day = now.astimezone(TAIPEI).date()
    cal = ResearchCalendarStore(private_path(root, CALENDAR)).sessions_as_of(
        exchange="TWSE", since=day-timedelta(days=10), until=day+timedelta(days=7), prediction_at=now)
    sessions = cal["sessions"]
    completed = [d for d in sessions if datetime.combine(d, time(13, 30), TAIPEI) < now]
    if not completed or cal["status"] != "available":
        return {"status": "blocked_calendar"}
    last = completed[-1]
    later = [d for d in sessions if d > last]
    if not later or now >= datetime.combine(later[0], time(9), TAIPEI):
        return {"status": "outside_pre_open_window"}
    target = later[0]
    payload = live_input(root, "next_session", now, price_session=last)
    if payload["status"] != "ready":
        return dict(status="blocked_input", missing=payload["missing"])
    runs = model_runs(root, now)
    rows = []
    for h in (3, 5):
        choices = [run for (horizon, _), run in runs.items() if horizon == h and "price_policy_v2" in run["report"]]
        if not choices:
            return dict(status="blocked_models", missing_horizon=h)
        run = max(choices, key=lambda row: (row["created_at"], row["version"]))
        context = context_for_horizon(root, "next_session", now, h, price_session=last)
        output = score(run, payload, "next_session", context)
        limit = output["limit_scenario"]
        candidate = limit["candidate_price"] if context["entry_date"] == target.isoformat() else None
        rows.append(dict(horizon=h, model_version=run["version"], exit_date=context["exit_date"],
                         candidate_price=candidate, limit_status=limit["status"], reason=limit["reason"],
                         estimated_net_return=output["immediate_entry_scores"]["daily_next_open"]["net_return_score"]))
    document = dict(schema=SCHEMA, status="saved_research_preview", exchange="TWSE", symbol="2330",
                    created_at=_utc(now), source_cutoff=payload["evidence"]["source_cutoff"], input_sha256=payload["input_sha256"],
                    price_session=last.isoformat(), target_date=target.isoformat(), reference_price=payload["reference_price"],
                    expires_at=_utc(datetime.combine(target, time(9), TAIPEI)), research_only=True, servable=False, rows=rows)
    return dict(document, document_sha256=sha(document))


def read_preview(root, *, as_of, show_on_target_date=False):
    day = as_of.astimezone(TAIPEI).date()
    instant = _utc(as_of)
    for offset in range(8):
        target = (day+timedelta(days=offset)).isoformat()
        path = root / f"v3-next-session-preview-{target}.json"
        try:
            with path.open("rb") as stream:
                data = json.loads(stream.read(32_001))
            digest = data.pop("document_sha256")
            if (sha(data) == digest and data["schema"] == SCHEMA and data["target_date"] == target
                    and (data["exchange"], data["symbol"]) == ("TWSE", "2330")
                    and data["research_only"] is True and data["servable"] is False
                    and data["source_cutoff"] <= data["created_at"] <= instant
                    and (instant < data["expires_at"] or (show_on_target_date and offset == 0))):
                return data
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            continue
    return None


def read_reference_prices(root, preview, *, as_of):
    """Expose comparisons bound to the original pre-open research preview."""
    path = root / f"v3-next-session-gate-audit-{preview['target_date']}.json"
    try:
        with path.open("rb") as stream:
            report = json.loads(stream.read(32_001))
        digest = report.pop("document_sha256")
        instant = datetime.fromisoformat(report["created_at"])
        if (sha(report) != digest or report["schema"] != "2330-next-session-shadow-gate-audit-v1"
                or report["source_preview_sha256"] != sha(preview)
                or report["target_date"] != preview["target_date"]
                or report["research_only"] is not True or report["servable"] is not False
                or not datetime.fromisoformat(preview["created_at"]) <= instant <= as_of):
            return None

        def price(scenario):
            if scenario is None:
                return None
            value = Decimal(scenario["limit_price"])
            if not value.is_finite() or value <= 0 or value % ordinary_stock_tick(value):
                raise ValueError("Invalid archived reference price")
            return str(value)

        plans = {row["horizon"]: row for row in preview["rows"]}
        records = report["rows"]
        if [row["horizon"] for row in records] != [3, 5] or any(
                row["version"] != plans[row["horizon"]]["model_version"]
                or row["exit_date"] != plans[row["horizon"]]["exit_date"] for row in records):
            return None
        return {
            "research_only": True, "servable": False,
            "rows": [{"horizon": row["horizon"], "exit_date": row["exit_date"],
                      "conditional_net_win_rate": None, "exploratory_price": price(row["exploratory_best"]),
                      "fixed_discount_price": price(row["baseline_fixed_50"])} for row in records],
        }
    except (OSError, KeyError, ValueError, TypeError, AttributeError, InvalidOperation):
        return None
