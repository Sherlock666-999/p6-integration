"""Read-only typed cash-label inputs from retained, as-of source archives."""
from datetime import datetime, time, timedelta

from market.services.research_daily_quotes import DAILY_SOURCES
from market.services.research_observed_labels import holding_schedule
from market.services.research_price_store import _utc
from market.services.research_shadow_models import sha
from market.services.research_target_contracts import cash_target_contract
from market.services.research_total_return import ReturnBar, TotalReturnBenchmark, TAIPEI

TWSE_HISTORICAL_DAILY = 'TWSE_MI_INDEX_ALLBUT0999'


def settlement_price_source(exchange, source=None):
    """Select one reviewed raw source, never splice providers to fill a path."""
    official=next(value for market,value in DAILY_SOURCES.values() if market==exchange)
    selected=official if source is None else source
    reviewed={official,'FugleHistoricalProvider'}
    if exchange=='TWSE':
        # Offline adapter independently reconciles 2330 with the official raw
        # receipt and retains acquisition time; this is not the TEJ candidate.
        reviewed.add(TWSE_HISTORICAL_DAILY)
    if selected not in reviewed:
        raise ValueError('Explicit reviewed raw daily source required for this market')
    return selected


def _daily_path(prices, *, exchange, symbol, source, days, as_of):
    rows = prices.as_of(exchange=exchange, symbol=symbol, timeframe='D', source=source,
        start_at=datetime.combine(days[0], time.min, TAIPEI),
        end_at=datetime.combine(days[-1] + timedelta(days=1), time.min, TAIPEI), prediction_at=as_of)
    result = {}
    for row in rows:
        row.row()
        day = row.bar_start_at.astimezone(TAIPEI).date()
        if day not in days:
            continue
        if day in result or row.bar_end_at < datetime.combine(day, time(13, 30), TAIPEI):
            raise ValueError('Ambiguous or unfinished official daily bar')
        result[day] = row
    return result


def _ohlcv(row):
    return row.open, row.high, row.low, row.close, row.volume_shares


def build_realized_inputs(prices, calendars, actions, evidence, *, exchange, symbol,
                          action_source, constraint_source, benchmark_exchange, benchmark_symbol, benchmark_source,
                          profile, signal_at, horizon, as_of, initial_shares=1000, price_source=None,
                          return_target='total_return_excess'):
    """Do not infer constraints, forward-fill a benchmark open or certify no actions.

    Sources have distinct clocks: inputs for realized outcomes can arrive after
    the signal, but their availability is retained and never becomes a feature.
    Missing input archives are only read as missing, never created here.
    """
    _utc(signal_at); _utc(as_of)
    absolute=return_target=='absolute_net_return'
    if return_target not in {'total_return_excess','absolute_net_return'} or (
            absolute and (benchmark_exchange!=exchange or benchmark_symbol!='not_used' or benchmark_source!='not_used')):
        raise ValueError('Distinct absolute target cannot silently discard a supplied benchmark')
    local=signal_at.astimezone(TAIPEI)
    if (exchange not in {'TWSE','TPEX'} or benchmark_exchange not in {'TWSE','TPEX'}
            or local.time()!=time(20) or type(horizon) is not int or horizon not in {3,5}
            or as_of<signal_at or len({store.path for store in (prices,calendars,actions,evidence)})!=4
            or any(not isinstance(value,str) or not 1<=len(value)<=200
                   for value in (symbol,action_source,constraint_source,benchmark_symbol,benchmark_source))):
        raise ValueError('Bounded explicit settlement identity, time and separate archives required')
    source=settlement_price_source(exchange,price_source)
    target=cash_target_contract(profile,initial_shares)
    if absolute:
        from market.services.research_absolute_labels import absolute_cash_target_contract
        target=absolute_cash_target_contract(profile,initial_shares)
    result=dict(version='retained-cash-inputs-v1',exchange=exchange,symbol=symbol,horizon=horizon,
        signal_at=_utc(signal_at),as_of=_utc(as_of),status='blocked_data',missing=[],
        label_options=None,target_contract=target,provenance={'price_source':source},requests=0,mysql_writes=0,servable=False)
    if absolute:result['version']='retained-absolute-cash-inputs-v1'
    if not calendars.path.is_file():
        result['missing'].append('missing_calendar_archive');return result
    schedule=holding_schedule(calendars,exchange=exchange,signal_date=local.date(),horizon=horizon,as_of=as_of)
    result['provenance']['holding_calendar']=schedule
    if schedule['status']!='available':
        result['missing'].append(schedule['missing_reason']);return result
    days=schedule['sessions'][1:];entry,exit_day=days[0],days[-1]
    action_state=dict(exchange=exchange,symbol=symbol,source=action_source,starts_on=entry,ends_on=exit_day,
        coverage_status='missing',coverage_sha256=None,coverage_available_at=None,coverage_revision=None,actions=[])
    options=dict(exchange=exchange,symbol=symbol,signal_date=local.date(),sessions=schedule['sessions'],
        horizon_sessions=horizon,profile=profile,initial_shares=initial_shares,stock_bars=[],benchmark_bars=[],
        action_state=action_state,allow_unverified_execution=False)
    result['label_options']=options
    if absolute:
        del options['benchmark_bars']
        del options['allow_unverified_execution']
    if as_of<datetime.combine(exit_day,time(13,30),TAIPEI):
        result.update(status='pending_maturity',missing=['holding_period_not_matured_at_cutoff']);return result
    constraints=[];benchmarks=[]
    if evidence.path.is_file():
        constraints=evidence.as_of(kind='session_constraint',exchange=exchange,symbol=symbol,source=constraint_source,
            starts_on=entry,ends_on=exit_day,as_of=as_of)
        if not absolute:
            benchmarks=evidence.as_of(kind='total_return_benchmark',exchange=benchmark_exchange,
                symbol=benchmark_symbol,source=benchmark_source,starts_on=entry,ends_on=exit_day,as_of=as_of)
    else:result['missing'].append('missing_settlement_evidence_archive')
    by_day={item.trade_date:item for item in constraints}
    result['provenance']['constraints']=[item.payload() for item in constraints]
    result['provenance']['benchmarks']=[item.payload() for item in benchmarks]
    if prices.path.is_file():
        scope = dict(exchange=exchange, symbol=symbol, days=days, as_of=as_of)
        rows = _daily_path(prices, source=source, **scope)
        if price_source is None and (exchange, symbol) == ('TWSE', '2330') and len(rows) < len(days):
            alternate = _daily_path(prices, source=TWSE_HISTORICAL_DAILY, **scope)
            if len(alternate) == len(days):
                if any(_ohlcv(row) != _ohlcv(alternate[day]) for day, row in rows.items()):
                    result['missing'].append('official_settlement_price_sources_disagree')
                else:
                    rows, source = alternate, TWSE_HISTORICAL_DAILY
                    result['provenance']['price_source'] = source
        stock={}
        for day,row in rows.items():
            constraint=by_day.get(day)
            available=max(row.available_at,constraint.available_at) if constraint else row.available_at
            revision=sha(dict(price=list(row.row()),constraint=constraint.payload() if constraint else None))
            bar=ReturnBar(exchange,symbol,day,row.open,row.high,row.low,row.close,row.volume_shares,
                available,source,revision,tradable=constraint.tradable if constraint else None,
                limit_down=constraint.limit_down if constraint else None,limit_up=constraint.limit_up if constraint else None)
            bar.validate();stock[day]=bar
        options['stock_bars']=[stock[day] for day in days if day in stock]
        missing=[day.isoformat() for day in days if day not in stock]
        if missing:result['missing'].append('missing_price_dates:'+','.join(missing))
        if entry in stock and stock[entry].low == stock[entry].high == stock[entry].limit_up:
            result['missing'].append('entry_session_locked_at_limit_up:'+entry.isoformat())
        if exit_day in stock and stock[exit_day].low == stock[exit_day].high == stock[exit_day].limit_down:
            result['missing'].append('exit_session_locked_at_limit_down:'+exit_day.isoformat())
    else:result['missing'].append('missing_price_archive')
    for day in {entry,exit_day}:
        constraint=by_day.get(day)
        if constraint is None or constraint.tradable is None or constraint.limit_down is None:
            result['missing'].append('missing_execution_constraints:'+day.isoformat())
        elif constraint.tradable is False:
            result['missing'].append('session_not_tradable:'+day.isoformat())
    if actions.path.is_file():
        action_state=actions.actions_as_of(exchange=exchange,symbol=symbol,source=action_source,
            starts_on=entry,ends_on=exit_day,prediction_at=as_of)
        options['action_state']=action_state
    else:result['missing'].append('missing_corporate_action_archive')
    if action_state['coverage_status']!='complete':
        result['missing'].append('corporate_action_coverage_'+action_state['coverage_status'])
    endpoints={entry,exit_day};complete=set()
    for item in benchmarks:
        if item.trade_date not in endpoints:continue
        if item.open is None or item.close is None:
            result['missing'].append('benchmark_open_or_close_unknown:'+item.trade_date.isoformat());continue
        if item.reference_market not in {exchange,'TAIWAN_BROAD'}:
            result['missing'].append('benchmark_market_incomparable');continue
        options['benchmark_bars'].append(TotalReturnBenchmark(item.trade_date,item.open,item.close,
            item.available_at,item.source,sha(item.payload()),reference_market=item.reference_market))
        complete.add(item.trade_date)
    if not absolute and complete!=endpoints:result['missing'].append('total_return_benchmark_endpoints_incomplete')
    result['status']='ready_inputs' if not result['missing'] else 'blocked_data'
    return result
