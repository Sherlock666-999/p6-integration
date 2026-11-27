"""Bounded 2330 long-label production from retained archives; never acquisition."""
from dataclasses import asdict
from datetime import date, datetime, time, timedelta, timezone
import sqlite3

from market.services.research_long_label_journal import producer_contract
from market.services.research_maintenance import _fingerprint, _implementation_hash
from market.services.research_price_store import _utc
from market.services.research_return_adapters import action_store_type, evidence_store_type
from market.services.research_settlement_inputs import settlement_price_source
from market.services.research_shadow_models import sha
from market.services.research_shadow_outcomes import _json_value
from market.services.research_total_return import LABEL_VERSION, ReturnBar, TotalReturnBenchmark, TAIPEI, build_total_return_label
from market.services.trading_costs import CostProfile


SCHEMA = "retained-long-label-producer-v1"
HORIZONS = (126, 252)
MAX_SIGNALS = 200
MAX_CALENDAR_DAYS = 550


def _base_label(signal_date, horizon, reason):
    return dict(exchange="TWSE", symbol="2330", signal_at=_utc(datetime.combine(signal_date,time(20),TAIPEI)),
        horizon_sessions=horizon, label_version=LABEL_VERSION, status="blocked_data", missing_reason=reason,
        net_total_return=None, net_excess_vs_frictionless_total_return_index=None, max_adverse_wealth_bound=None,
        available_at=None, research_only=True, servable=False)


def _schedule(calendars, signal_date, horizon, as_of):
    deadline=min(signal_date+timedelta(days=MAX_CALENDAR_DAYS),as_of.astimezone(TAIPEI).date())
    cursor=signal_date; sessions=[]; sources=[]
    while cursor<=deadline and len(sessions)<horizon+1:
        stop=min(date(cursor.year,12,31),deadline)
        part=calendars.sessions_as_of(exchange="TWSE",since=cursor,until=stop,prediction_at=as_of)
        sources.extend(part["sources"])
        if part["status"]!="available":
            return dict(status="blocked_data",missing_reason="official_calendar_not_observed_at_cutoff",sources=sources)
        if cursor==signal_date and signal_date not in part["sessions"]:
            return dict(status="blocked_data",missing_reason="signal_is_not_an_observed_trading_session",sources=sources)
        sessions.extend(part["sessions"])
        cursor=stop+timedelta(days=1)
    if len(sessions)<horizon+1:
        reason=("holding_period_not_matured_in_calendar" if deadline==as_of.astimezone(TAIPEI).date()
                and deadline<signal_date+timedelta(days=MAX_CALENDAR_DAYS)
                else "holding_period_exceeds_bounded_calendar_window")
        return dict(status="pending_maturity" if reason.startswith("holding_period_not_matured") else "blocked_data",
                    missing_reason=reason,sources=sources,sessions=sessions)
    return dict(status="available",sessions=sessions[:horizon+1],sources=sources,
                available_at=max(item["available_at"] for item in sources))


def _one_label(prices, calendars, actions, evidence, *, signal_date, horizon, as_of, contract, profile):
    manifest={"scope":dict(signal_date=signal_date.isoformat(),horizon=horizon),"source_contract_sha256":sha(contract)}
    def blocked(reason, status="blocked_data"):
        return dict(status=status,label=_base_label(signal_date,horizon,reason),input_manifest=manifest)
    missing=[name for name,store in (("price",prices),("calendar",calendars),("action",actions),("return_evidence",evidence))
             if not store.path.is_file()]
    if missing:
        manifest["missing_archives"]=missing
        return blocked("missing_retained_"+"_and_".join(missing)+"_archive")
    try:
        schedule=_schedule(calendars,signal_date,horizon,as_of)
        manifest["holding_calendar"]=_json_value(schedule)
        if schedule["status"]!="available":
            return blocked(schedule["missing_reason"],schedule["status"])
        sessions=schedule["sessions"]; days=sessions[1:]; entry,exit_day=days[0],days[-1]
        if as_of<datetime.combine(exit_day,time(13,30),TAIPEI):
            return blocked("holding_period_not_matured_at_cutoff","pending_maturity")
        constraints=[]; benchmarks=[]
        # Reuse the reviewed evidence store's bounded single-day reads. The
        # long producer does not relax its existing sixty-day query contract.
        for day in (entry,exit_day):
            constraints.extend(evidence.as_of(kind="session_constraint",exchange="TWSE",symbol="2330",
                source=contract["constraint_source"],starts_on=day,ends_on=day,as_of=as_of))
            benchmarks.extend(evidence.as_of(kind="total_return_benchmark",exchange=contract["benchmark_exchange"],
                symbol=contract["benchmark_symbol"],source=contract["benchmark_source"],starts_on=day,ends_on=day,as_of=as_of))
        manifest["constraints"]=[item.payload() for item in constraints]
        manifest["benchmarks"]=[item.payload() for item in benchmarks]
        by_constraint={item.trade_date:item for item in constraints}
        rows=prices.as_of(exchange="TWSE",symbol="2330",timeframe="D",source=contract["price_source"],
            start_at=datetime.combine(entry,time(0),TAIPEI),end_at=datetime.combine(exit_day+timedelta(days=1),time(0),TAIPEI),
            prediction_at=as_of)
        manifest["price_rows"]=[dict(day=row.bar_start_at.astimezone(TAIPEI).date().isoformat(),source=row.source,
            revision=row.revision,available_at=_utc(row.available_at),row_sha256=sha(list(row.row()))) for row in rows]
        by_day={}
        for row in rows:
            start,end=row.bar_start_at.astimezone(TAIPEI),row.bar_end_at.astimezone(TAIPEI)
            if end.date()!=start.date() or start.time()>time(9) or end.time()<time(13,30):
                return blocked("incomplete_or_cross_date_daily_price_path")
            if start.date() in by_day:
                return blocked("ambiguous_multiple_daily_bars_for_session")
            by_day[start.date()]=row
        if set(by_day)!=set(days):
            manifest["missing_price_dates"]=[day.isoformat() for day in days if day not in by_day]
            manifest["unexpected_price_dates"]=[day.isoformat() for day in sorted(set(by_day)-set(days))]
            return blocked("price_calendar_gap_or_unexpected_session")
        stock=[]
        for day in days:
            row=by_day[day]; constraint=by_constraint.get(day)
            available=max(row.available_at,constraint.available_at) if constraint else row.available_at
            stock.append(ReturnBar("TWSE","2330",day,row.open,row.high,row.low,row.close,row.volume_shares,
                available,row.source,sha(dict(price=list(row.row()),constraint=constraint.payload() if constraint else None)),
                tradable=constraint.tradable if constraint else None,
                limit_down=constraint.limit_down if constraint else None,limit_up=constraint.limit_up if constraint else None))
        state=actions.actions_as_of(exchange="TWSE",symbol="2330",source=contract["action_source"],
            starts_on=entry,ends_on=exit_day,prediction_at=as_of)
        manifest["action_state"]=_json_value(state)
        references=[TotalReturnBenchmark(item.trade_date,item.open,item.close,item.available_at,item.source,
            sha(item.payload()),reference_market=item.reference_market) for item in benchmarks
            if item.open is not None and item.close is not None]
        options=dict(exchange="TWSE",symbol="2330",sessions=sessions,signal_date=signal_date,horizon_sessions=horizon,
            stock_bars=stock,benchmark_bars=references,action_state=state,profile=profile,initial_shares=1000,
            allow_unverified_execution=False)
        manifest["label_options_sha256"]=sha(_json_value(options))
        label=build_total_return_label(**options,label_as_of=as_of)
        if label["status"]=="ready_research_label":
            # The supplied-calendar kernel has no calendar receipt argument.
            # Bind the producer's retained calendar and all selected revision
            # evidence, including their observation times, before persistence.
            times=[label["available_at"],schedule["available_at"]]
            times.extend(item["available_at"] for item in state.get("coverage_inputs",[]))
            times.extend(item["available_at"] for item in state.get("action_revision_inputs",[]))
            times.extend(_utc(item.available_at) for item in state["actions"])
            source_cutoff=max(times)
            if source_cutoff>_utc(as_of):
                return blocked("retained_evidence_not_available_at_cutoff")
            label=dict(label,available_at=source_cutoff,source_label_input_sha256=label["input_sha256"],
                input_sha256=sha(dict(kernel_input_sha256=label["input_sha256"],input_manifest=manifest)),
                producer_schema=SCHEMA)
        status="pending_maturity" if str(label.get("missing_reason","")).startswith("holding_period_not_matured") else label["status"]
        return dict(status=status,label=label,input_manifest=manifest)
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,ArithmeticError) as error:
        manifest["source_error_type"]=type(error).__name__
        return blocked("retained_source_evidence_unreadable_or_inconsistent")


def run_long_label_producer(prices, calendars, actions, evidence, labels, *, signal_dates, as_of,
        price_source, action_source, constraint_source, benchmark_exchange, benchmark_symbol, benchmark_source,
        profile, horizon_sessions=None, execute=False, clock=lambda:datetime.now(timezone.utc)):
    now=clock(); cutoff=_utc(as_of); _utc(now)
    sources=(prices,calendars,actions,evidence)
    if (horizon_sessions is not None and (type(horizon_sessions) is not int or horizon_sessions not in HORIZONS)):
        raise ValueError("Long label horizon must be 126 or 252 sessions")
    selected_horizons=HORIZONS if horizon_sessions is None else (horizon_sessions,)
    if (type(execute) is not bool or as_of>now or not isinstance(signal_dates,(list,tuple))
            or not 1<=len(signal_dates)<=MAX_SIGNALS or any(type(day) is not date for day in signal_dates)
            or len(set(signal_dates))!=len(signal_dates)
            or any(datetime.combine(day,time(20),TAIPEI)>as_of for day in signal_dates)
            or len({store.path for store in (*sources,labels)})!=5
            or benchmark_exchange not in {"TWSE","TPEX"} or not isinstance(profile,CostProfile) or profile.trade_type!="ordinary"
            or any(not isinstance(value,str) or not 1<=len(value)<=200
                   for value in (price_source,action_source,constraint_source,benchmark_symbol,benchmark_source))):
        raise ValueError("Explicit bounded 2330 signals, ordered cutoff, source/profile contract and five separate archives required")
    selected=settlement_price_source("TWSE",price_source)
    if not isinstance(actions,action_store_type(action_source)) or not isinstance(evidence,evidence_store_type(constraint_source)):
        raise ValueError("Use the configured reviewed action and evidence archive adapters")
    contract=dict(schema=SCHEMA,exchange="TWSE",symbol="2330",horizons=list(HORIZONS),initial_shares=1000,
        label_version=LABEL_VERSION,price_source=selected,action_source=action_source,constraint_source=constraint_source,
        benchmark_exchange=benchmark_exchange,benchmark_symbol=benchmark_symbol,benchmark_source=benchmark_source,
        cost_profile=_json_value(asdict(profile)),execution_policy="supplied_endpoint_constraints_no_unverified_execution")
    if labels.path.is_file():
        with labels._connect("ro") as connection:
            saved=producer_contract(connection)
            if saved is None and connection.execute(
                    "SELECT 1 FROM research_long_label WHERE label_version=? LIMIT 1",(LABEL_VERSION,)).fetchone():
                raise ValueError("Existing unbound current-version labels require a separate producer archive; no records were moved")
        if saved is not None and saved!=contract:
            raise ValueError("Long-label archive source/profile/benchmark contract is frozen; use a separate archive")
    context=dict(contract=contract,signal_dates=[day.isoformat() for day in sorted(signal_dates)],
                 selected_horizons=list(selected_horizons),as_of=cutoff,
                 source_code_sha256=_implementation_hash())
    before=_fingerprint(sources,context)
    observations=[_one_label(*sources,signal_date=day,horizon=horizon,as_of=as_of,contract=contract,profile=profile)
                  for day in sorted(signal_dates) for horizon in selected_horizons]
    def unchanged():
        if _fingerprint(sources,context)!=before or _implementation_hash()!=context["source_code_sha256"]:
            raise ValueError("Long-label source evidence changed during computation; the batch was not committed")
    unchanged()
    inserted=dict(labels_inserted=0,observations_inserted=0)
    if execute:
        labels.initialize()
        inserted=labels.observe_batch(observations,contract=contract,as_of=as_of,computed_at=clock(),verify_sources=unchanged)
    counts={status:sum(item["status"]==status for item in observations)
            for status in ("ready_research_label","pending_maturity","blocked_data")}
    return dict(schema=SCHEMA,mode="execute" if execute else "dry_run",exchange="TWSE",symbol="2330",
        as_of=cutoff,status="ready_research_labels" if counts["ready_research_label"] else "blocked_data",
        source_contract=contract,selected_horizons=list(selected_horizons),input_sha256=before,counts=counts,**inserted,
        records=[dict(status=item["status"],label=item["label"]) for item in observations],
        requests=0,mysql_writes=0,fit_calls=0,research_only=True,servable=False)
