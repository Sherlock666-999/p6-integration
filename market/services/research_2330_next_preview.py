"""Pre-open research preview, separate from the scheduled 20:00 signal archive."""
from contextlib import closing
from datetime import date, datetime, time, timedelta
import json
import math
import sqlite3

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
    expired_today = None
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
                    and data["source_cutoff"] <= data["created_at"] <= instant):
                if instant < data["expires_at"]:
                    return data
                if show_on_target_date and offset == 0:
                    expired_today = data
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            continue
    return expired_today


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


def read_scheduled_plan(root, *, as_of):
    """Project a verified, already-saved evening score pair; never infer or write.

    This is a separate display view, not a new frozen pre-open artifact. Use
    the actual score creation time, original model and calendar context.
    An ambiguous or incomplete pair is not a new actionable-looking plan.
    """
    from market.services import research_2330_entry_runtime as runtime

    try:
        root = root_path(root)
        path = private_path(root, runtime.ARCHIVE)
        if not path.is_file():
            return None, None
        instant = _utc(as_of)
        today = as_of.astimezone(TAIPEI).date()
        runs = runtime.model_runs(root, as_of)
        groups = {}
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as con:
            records = con.execute(
                runtime.SELECT + " WHERE signal_at>=? AND signal_at<=? AND created_at<=?"
                " AND horizon IN (3,5) ORDER BY signal_at DESC,horizon,version LIMIT 120",
                (_utc(as_of-timedelta(days=14)), instant, instant)).fetchall()
        for raw in records:
            slot, _, _ = runtime.slot_at(datetime.fromisoformat(raw[0]))
            if slot == "next_session":
                groups.setdefault(raw[0], []).append(raw)
        best_plan = None
        best_key = None
        for signal, pair in groups.items():
            if len(pair) != 2 or [row[1] for row in pair] != [3, 5]:
                continue
            try:
                a, b = (runtime.read_record(row, runs) for row in pair)
                if (a["input_sha256"] != b["input_sha256"]
                        or a["reference_price"] != b["reference_price"]):
                    continue
                targets = {r["context"]["entry_date"] for r in (a,b)
                           if r["context"].get("entry_date") is not None}
                # A missing calendar for one horizon cannot hide the other
                # valid plan. Two conflicting known targets are ambiguous.
                if len(targets)!=1:
                    continue
                target = date.fromisoformat(next(iter(targets)))
                price_session = datetime.fromisoformat(signal).astimezone(TAIPEI).date()
                if target < today or target <= price_session:
                    continue
                expiry = datetime.combine(target, time(9), TAIPEI)
                created = max(a["created_at"], b["created_at"])
                if not created < _utc(expiry):
                    continue
                key = (as_of >= expiry, target)
                if best_key is not None and key >= best_key:
                    continue
                rows = []
                references = []
                for record in (a, b):
                    ctx, output = record["context"], record["output"]
                    exit_day = date.fromisoformat(ctx["exit_date"]) if ctx.get("exit_date") else None
                    if ((exit_day is not None and exit_day < target)
                            or ctx["status"]=="ready" and
                            (ctx.get("entry_date")!=target.isoformat() or exit_day is None)
                            or ctx.get("entry_date") is None and exit_day is not None):
                        raise ValueError("Invalid holding window")
                    exit_text = exit_day.isoformat() if exit_day else None
                    choice = output["limit_scenario"]
                    selected = choice["candidate_price"] if ctx["status"] == "ready" and choice["status"] == "research_candidate" else None
                    exploratory = choice.get("exploratory_best") if ctx["status"] == "ready" and choice["status"] in {"wait", "research_candidate"} else None
                    # Selected and exploratory prices come from the validated
                    # saved score only; the formal gate remains unchanged.
                    research_price = selected or (exploratory["limit_price"] if exploratory else None)
                    if research_price is not None:
                        value = Decimal(research_price)
                        if not value.is_finite() or value <= 0 or value % ordinary_stock_tick(value):
                            raise ValueError("Invalid saved research price")
                    # The adaptive score is per signal, including the
                    # no-fill outcome; it is NOT a fill-conditioned return.
                    # Bind the number to the very candidate shown, if present.
                    net_score = None
                    candidate = None
                    if research_price is not None:
                        action = choice.get("action") if selected is not None else (exploratory or {}).get("action")
                        matches = [c for c in choice.get("candidates",[])
                                   if action is not None and c.get("action")==action
                                   and c.get("limit_price")==research_price]
                        if len(matches)==1:
                            candidate = matches[0]
                        if candidate is not None:
                            value = candidate.get("expected_net_per_signal_score")
                            if type(value) in (int,float) and math.isfinite(value):
                                net_score = value
                    rows.append(dict(horizon=record["horizon"], model_version=record["version"],
                                     exit_date=exit_text, candidate_price=selected,
                                     context_status=ctx["status"],
                                     limit_status=choice["status"], reason=choice.get("reason"),
                                     estimated_net_return=output["immediate_entry_scores"]["daily_next_open"]["net_return_score"]))
                    references.append(dict(horizon=record["horizon"], exit_date=exit_text,
                                           exploratory_price=research_price, fixed_discount_price=None,
                                           expected_net_per_signal_score=net_score,
                                           price_kind=("research_candidate" if selected is not None else
                                                       "exploratory" if research_price is not None else None),
                                           conditional_net_win_rate=None))
                preview = dict(schema=SCHEMA, status="saved_scheduled_research_scores",
                               source="scheduled_entry_scores", exchange="TWSE", symbol="2330",
                               created_at=created, signal_at=signal, source_cutoff=a["evidence"]["source_cutoff"],
                               input_sha256=a["input_sha256"], price_session=price_session.isoformat(),
                               target_date=target.isoformat(), reference_price=a["reference_price"],
                               expires_at=_utc(expiry), research_only=True, servable=False, rows=rows)
                best_plan = (preview, dict(research_only=True, servable=False, rows=references))
                best_key = key
            except (OSError, KeyError, ValueError, TypeError, AttributeError, ArithmeticError):
                continue
        return best_plan or (None, None)
    except (OSError, KeyError, ValueError, TypeError, AttributeError, ArithmeticError, sqlite3.Error):
        return None, None
