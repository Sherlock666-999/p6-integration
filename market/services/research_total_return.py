"""Explicit raw-price, non-reinvested cash-entitlement long-horizon labels."""

from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, localcontext
import hashlib
import json

from market.services.research_price_store import _utc
from market.services.research_corporate_actions import _action_from_record
from market.services.trading_costs import compute_buy_cash, compute_sell_cash, ordinary_stock_tick


TAIPEI = timezone(timedelta(hours=8))
LABEL_VERSION = "long-total-return-raw-cash-v2-revision-aware"
ABSOLUTE_SHORT_VERSION = "short-absolute-net-return-raw-cash-v1"


def shareholder_path(path,actions,initial_shares):
    """Shared entitlement accounting after callers validate prices and as-of coverage."""
    quantity=Decimal(initial_shares)
    cash=Decimal(0)
    positions=[]
    with localcontext() as context:
        context.prec=34
        for bar in path:
            action=actions.get(bar.trade_date)
            if action and bar.trade_date>path[0].trade_date:
                if action.kind=="unmodeled":
                    return {"status":"blocked_data","missing_reason":"rights_merger_delisting_or_unmodeled_action"}
                cash+=quantity*action.cash_per_old_share
                quantity*=action.share_factor
                if quantity!=quantity.to_integral_value():
                    return {"status":"blocked_data","missing_reason":"fractional_shares_cash_in_lieu_unmodeled"}
                if quantity>10_000_000:
                    return {"status":"blocked_data","missing_reason":"corporate_action_share_count_exceeds_project_limit"}
            positions.append((bar,quantity,cash))
    return {"status":"ready","positions":positions,"final_shares":quantity,"cash_entitlements":cash}


@dataclass(frozen=True)
class ReturnBar:
    exchange: str
    symbol: str
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume_shares: int | None
    available_at: datetime | None
    source: str
    revision: str
    price_basis: str = "raw"
    tradable: bool | None = None
    limit_down: Decimal | None = None
    limit_up: Decimal | None = None

    def validate(self):
        if self.exchange not in {"TWSE", "TPEX"} or any(not isinstance(value,str) or not value
            for value in (self.symbol,self.source,self.revision)) or type(self.trade_date) is not date:
            raise ValueError("raw return bar requires market, stock, source and date")
        if self.price_basis != "raw":
            raise ValueError("raw-price action accounting rejects adjusted or total-return stock bars")
        prices = (self.open,self.high,self.low,self.close)
        if any(not isinstance(value,Decimal) or not value.is_finite() or value<=0 for value in prices):
            raise ValueError("raw OHLC requires finite positive Decimal")
        with localcontext() as context:
            context.prec=34
            if any(value>Decimal("1000000") or value%ordinary_stock_tick(value) for value in prices):
                raise ValueError("raw stock prices require legal ordinary-stock ticks within project bounds")
        if not self.low<=min(self.open,self.close)<=max(self.open,self.close)<=self.high:
            raise ValueError("inconsistent return-bar OHLC")
        if self.volume_shares is not None and (type(self.volume_shares) is not int or self.volume_shares<0):
            raise ValueError("return-bar volume must use integer shares")
        if self.available_at is not None:
            _utc(self.available_at)
            if self.available_at < datetime.combine(self.trade_date,time(13,30),TAIPEI):
                raise ValueError("daily return bar available before completion")
        if self.tradable is not None and type(self.tradable) is not bool:
            raise ValueError("tradability must be bool or unknown")
        if (self.limit_down is None)!=(self.limit_up is None):
            raise ValueError("both session price bounds are required")
        if self.limit_down is not None:
            if any(not isinstance(value,Decimal) or not value.is_finite() or value<=0
                   for value in (self.limit_down,self.limit_up)) or not self.limit_down<=self.low<=self.high<=self.limit_up:
                raise ValueError("raw return bar contradicts session limits")


@dataclass(frozen=True)
class TotalReturnBenchmark:
    trade_date: date
    open: Decimal
    close: Decimal
    available_at: datetime | None
    source: str
    revision: str
    return_basis: str = "total_return_index"
    currency: str = "TWD"
    reference_market: str = "TAIWAN_BROAD"

    def validate(self):
        if self.return_basis != "total_return_index":
            raise ValueError("benchmark must explicitly include distributions, not a price-only index")
        if self.currency!="TWD" or self.reference_market not in {"TWSE","TPEX","TAIWAN_BROAD"}:
            raise ValueError("benchmark requires explicit comparable Taiwan market and TWD basis")
        if type(self.trade_date) is not date or any(not isinstance(value,str) or not value for value in (self.source,self.revision)):
            raise ValueError("benchmark requires date and source provenance")
        if any(not isinstance(value,Decimal) or not value.is_finite() or value<=0 for value in (self.open,self.close)):
            raise ValueError("benchmark levels require finite positive Decimal")
        if self.available_at is not None:
            _utc(self.available_at)
            if self.available_at < datetime.combine(self.trade_date,time(13,30),TAIPEI):
                raise ValueError("daily benchmark available before completion")


def build_total_return_label(*, exchange, symbol, sessions, signal_date, horizon_sessions,
                             stock_bars, benchmark_bars, action_state, profile, label_as_of,
                             initial_shares=1000, allow_unverified_execution=False):
    """Labels use future realized paths; none of these paths are signal features."""
    if type(horizon_sessions) is not int or horizon_sessions not in {126,252}:
        raise ValueError("long horizons require separate 126/252-session labels")
    return _build_return_label(exchange=exchange,symbol=symbol,sessions=sessions,signal_date=signal_date,
        horizon_sessions=horizon_sessions,stock_bars=stock_bars,benchmark_bars=benchmark_bars,
        action_state=action_state,profile=profile,label_as_of=label_as_of,initial_shares=initial_shares,
        allow_unverified_execution=allow_unverified_execution,label_version=LABEL_VERSION)


def _build_return_label(*, exchange, symbol, sessions, signal_date, horizon_sessions,
                        stock_bars, benchmark_bars, action_state, profile, label_as_of,
                        initial_shares, allow_unverified_execution, label_version, include_cashflows=False,
                        benchmark_policy='required_total_return'):
    """Shared realized cash path; public wrappers enforce distinct horizon contracts."""
    absolute=benchmark_policy=='not_used_absolute_target'
    if benchmark_policy not in {'required_total_return','not_used_absolute_target'} or (
            absolute and (label_version!=ABSOLUTE_SHORT_VERSION or type(horizon_sessions) is not int
                         or horizon_sessions not in {3,5} or benchmark_bars or allow_unverified_execution)):
        raise ValueError('Absolute labels require a separate strict short-target contract')
    cutoff = _utc(label_as_of)
    if type(initial_shares) is not int or not 1000<=initial_shares<=10_000_000 or initial_shares%1000:
        raise ValueError("initial long-label quantity requires positive board-lot shares")
    if list(sessions) != sorted(set(sessions)) or any(type(day) is not date for day in sessions):
        raise ValueError("session calendar must contain strictly ordered unique dates")
    if signal_date not in sessions:
        raise ValueError("signal date absent from supplied session calendar")
    base = {"label_version":label_version,"exchange":exchange,"symbol":symbol,
            "horizon_sessions":horizon_sessions,"horizon_calendar_months":None,
            "signal_at":datetime.combine(signal_date,time(20),TAIPEI).isoformat(),
            "status":"blocked_data","research_only":True,"servable":False,
            "net_total_return":None,"net_excess_vs_frictionless_total_return_index":None,
            "max_adverse_wealth_bound":None,"available_at":None}
    if absolute:
        base.update(target_kind='absolute_net_return',absolute_net_return=None,benchmark_total_return=None)
    def blocked(reason):
        return {**base,"missing_reason":reason}
    start = sessions.index(signal_date)+1
    finish = start+horizon_sessions-1
    if finish>=len(sessions):
        return blocked("holding_period_not_matured_in_calendar")
    expected = sessions[start:finish+1]
    entry_date,exit_date = expected[0],expected[-1]
    base.update(entry_date=entry_date.isoformat(),exit_date=exit_date.isoformat())
    if label_as_of < datetime.combine(exit_date,time(13,30),TAIPEI):
        return blocked("holding_period_not_matured_at_cutoff")
    bars = {}
    for bar in stock_bars:
        if (bar.exchange,bar.symbol)!=(exchange,symbol):
            raise ValueError("long-label inputs contain another stock or market")
        if bar.trade_date not in expected:
            continue
        if bar.trade_date in bars:
            raise ValueError("duplicate return bars require explicit as-of version selection")
        bar.validate()
        bars[bar.trade_date]=bar
    if any(day not in bars for day in expected):
        return blocked("missing_price_path_suspension_or_delisting_unresolved")
    path = [bars[day] for day in expected]
    if len({bar.source for bar in path})!=1:
        raise ValueError("long price paths cannot splice providers")
    if any(bar.available_at is None for bar in path):
        return blocked("price_availability_unknown")
    if any(_utc(bar.available_at)>cutoff for bar in path):
        return blocked("price_path_not_available_at_cutoff")
    if any(bar.volume_shares is None for bar in path):
        return blocked("volume_unit_or_liquidity_unknown")
    if any(bar.volume_shares<=0 for bar in path):
        return blocked("suspension_or_zero_volume_no_fabricated_execution")
    if path[0].volume_shares<initial_shares:
        return blocked("entry_volume_below_assumed_order_size")
    endpoints=(path[0],path[-1])
    if any(bar.tradable is False for bar in endpoints):
        return blocked("entry_or_exit_session_not_tradable")
    constraints_unknown=any(bar.tradable is None or bar.limit_down is None for bar in endpoints)
    if constraints_unknown and not allow_unverified_execution:
        return blocked("entry_or_exit_tradability_or_limits_unknown")
    if any(bar.limit_down is not None and bar.low==bar.high and bar.low in {bar.limit_down,bar.limit_up} for bar in endpoints):
        return blocked("locked_limit_entry_or_exit_queue_unknown")
    if profile.trade_type!="ordinary":
        raise ValueError("long holdings cannot use day-trade cost assumptions")
    if (action_state.get("exchange"),action_state.get("symbol"))!=(exchange,symbol):
        raise ValueError("corporate-action state belongs to another stock")
    if action_state.get("coverage_status")!="complete":
        return blocked("corporate_action_coverage_"+str(action_state.get("coverage_status","missing")))
    if (action_state["starts_on"]>entry_date or action_state["ends_on"]<exit_date or
        not action_state.get("coverage_available_at") or action_state["coverage_available_at"]>cutoff):
        return blocked("corporate_action_coverage_unavailable_or_wrong_interval")
    actions = {}
    issuer_events = []
    for action in action_state["actions"]:
        action.row()
        if (action.exchange,action.symbol)!=(exchange,symbol) or action.source!=action_state["source"]:
            raise ValueError("corporate-action identity or source mismatch")
        if _utc(action.available_at)>cutoff:
            return blocked("corporate_action_not_available_at_cutoff")
        if entry_date<action.effective_date<=exit_date:
            if action.kind=='issuer_share_count_change':
                # Issuance/cancellation for employees or treasury affects issuer
                # outstanding shares, not an existing holder's cash/quantity.
                # Registration on a Sunday is not an ex-rights stock-bar gap.
                issuer_events.append(action)
                continue
            if action.effective_date in actions:
                return blocked("same_day_actions_require_explicit_composite_accounting")
            if action.effective_date not in expected or action.kind=="unmodeled":
                return blocked("rights_merger_delisting_or_unmodeled_action")
            actions[action.effective_date]=action
    revision_inputs = []
    for proof in action_state.get("action_revision_inputs", []):
        latest = _action_from_record(proof)
        if (latest.exchange,latest.symbol,latest.source) != (exchange,symbol,action_state["source"]):
            raise ValueError("corporate-action revision identity or source mismatch")
        previous = proof.get("previous_revisions")
        if not isinstance(previous,list) or not previous:
            raise ValueError("corporate-action revision must retain displaced input evidence")
        prior_actions = [_action_from_record(item) for item in previous]
        for prior, item in zip(prior_actions, previous):
            if (prior.exchange,prior.symbol,prior.source,prior.event_id) != (
                    latest.exchange,latest.symbol,latest.source,latest.event_id) or (
                    item.get("original_source") != proof.get("original_source")):
                raise ValueError("corporate-action prior revision identity or source mismatch")
            if (prior.available_at>latest.available_at or prior.revision==latest.revision
                    or prior.effective_date==latest.effective_date
                    or not action_state["starts_on"]<=prior.effective_date<=action_state["ends_on"]):
                raise ValueError("corporate-action displaced revision chronology or interval mismatch")
        if _utc(latest.available_at)>cutoff:
            return blocked("corporate_action_revision_not_available_at_cutoff")
        if (action_state["starts_on"]<=latest.effective_date<=action_state["ends_on"]
                and not any(action.row()==latest.row() for action in action_state["actions"])):
            raise ValueError("corporate-action latest revision conflicts with selected inputs")
        if any(entry_date<action.effective_date<=exit_date for action in [latest,*prior_actions]):
            revision_inputs.append(proof)
    benchmark = {}
    for bar in benchmark_bars:
        if bar.trade_date not in {entry_date,exit_date}:
            continue
        if bar.trade_date in benchmark:
            raise ValueError("duplicate benchmark versions require as-of selection")
        bar.validate()
        benchmark[bar.trade_date]=bar
    if not absolute and any(day not in benchmark for day in (entry_date,exit_date)):
        return blocked("total_return_benchmark_missing")
    references = [] if absolute else [benchmark[entry_date],benchmark[exit_date]]
    if any(bar.available_at is None or _utc(bar.available_at)>cutoff for bar in references):
        return blocked("benchmark_availability_unknown_or_future")
    if references and references[0].source!=references[1].source:
        raise ValueError("benchmark providers cannot be spliced across the holding period")
    if references and (references[0].reference_market!=references[1].reference_market or
        references[0].reference_market not in {exchange,"TAIWAN_BROAD"}):
        raise ValueError("benchmark market coverage is not comparable to the stock")
    with localcontext() as context:
        context.prec=34
        buy=compute_buy_cash(path[0].open,initial_shares,trade_date=entry_date,unit="board",profile=profile)
        accounting=shareholder_path(path,actions,initial_shares)
        if accounting["status"]!="ready":
            return blocked(accounting["missing_reason"])
        quantity=accounting["final_shares"]
        distributions=accounting["cash_entitlements"]
        adverse=Decimal(0)
        for bar,held,received in accounting["positions"]:
            adverse=min(adverse,(held*bar.low+received-buy["cash"])/buy["cash"])
        final_shares=int(quantity)
        if final_shares%1000:
            return blocked("odd_lot_exit_requires_separate_execution_price_and_cost")
        if path[-1].volume_shares<final_shares:
            return blocked("exit_volume_below_assumed_order_size")
        sell=compute_sell_cash(path[-1].close,final_shares,trade_date=exit_date,unit="board",profile=profile)
        original_cash=Decimal(initial_shares)*path[0].open
        gross=(quantity*path[-1].close+distributions-original_cash)/original_cash
        net=(sell["cash"]+distributions-buy["cash"])/buy["cash"]
        benchmark_return=None if absolute else (references[-1].close-references[0].open)/references[0].open
        adverse=min(adverse,net)
        available=max([_utc(bar.available_at) for bar in path]+[action_state["coverage_available_at"]]+
                      [_utc(action.available_at) for action in [*actions.values(),*issuer_events]]+[_utc(bar.available_at) for bar in references]+
                      [_utc(datetime.fromisoformat(item["available_at"])) for item in revision_inputs])
        evidence={"stock":[asdict(bar) for bar in path],"actions":[asdict(action) for action in actions.values()],
                  "coverage":{"sha256":action_state["coverage_sha256"],"available_at":action_state["coverage_available_at"],
                              "revision":action_state.get("coverage_revision"),"source":action_state["source"]},
                  "benchmark":[asdict(bar) for bar in references],"horizon_sessions":horizon_sessions,
                  "initial_shares":initial_shares,"calendar_sessions":[day.isoformat() for day in [signal_date,*expected]],
                  "cost_profile":asdict(profile)}
        if issuer_events:
            evidence['non_entitlement_issuer_events']=[asdict(action) for action in issuer_events]
        if revision_inputs:
            evidence['action_revision_inputs']=revision_inputs
        if absolute:
            evidence.update(return_target='absolute_net_return',label_version=label_version)
        digest=hashlib.sha256(json.dumps(evidence,sort_keys=True,default=str,allow_nan=False).encode()).hexdigest()
        result={**base,"status":"ready_research_label","missing_reason":None,
                "initial_shares":initial_shares,"final_shares":final_shares,"gross_total_return":str(gross),
                "cash_entitlements":str(distributions),"net_total_return":str(net),
                "benchmark_total_return":None if absolute else str(benchmark_return),
                "net_excess_vs_frictionless_total_return_index":None if absolute else str(net-benchmark_return),
                "max_adverse_wealth_bound":str(adverse),"available_at":available,"input_sha256":digest,
                "cost_profile_version":profile.version,"source_price_basis":"raw",
                "distribution_policy":"gross_cash_entitlement_on_ex_date_not_reinvested_personal_tax_unmodeled",
                "execution_status":"opening_and_closing_board_prices_assumed_not_broker_fills",
                "execution_constraints":"assumed_unverified" if constraints_unknown else "supplied_source_constraints",
                "availability_basis":"last_input_observation_not_claimed_historical_computation"}
        if absolute:
            result['absolute_net_return']=str(net)
        if include_cashflows:
            result.update(label_start_at=datetime.combine(entry_date,time(9),TAIPEI).isoformat(),
                          label_end_at=datetime.combine(exit_date,time(13,30),TAIPEI).isoformat(),
                          execution_cashflows={side:{key:str(value) if isinstance(value,Decimal) else value
                              for key,value in flow.items()} for side,flow in (("buy",buy),("sell",sell))})
        return result
