"""Read-only adapters for the independent intraday cash-label contract."""
from datetime import datetime,time,timedelta
from market.services.research_intraday_inputs import build_intraday_input,FEATURE_VERSION
from market.services.research_intraday_labels import build_intraday_absolute_cash_label,LABEL_VERSION
from market.services.research_features import ResearchFeatureStore
from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_observed_labels import holding_schedule
from market.services.research_return_adapters import action_store_type,evidence_store_type
from market.services.research_2330_capital import COMPOSITE_SOURCE
from market.services.research_2330_tradability import SOURCE as CONSTRAINT_SOURCE
from market.services.research_settlement_inputs import settlement_price_source
from market.services.research_total_return import ReturnBar,TAIPEI
from market.services.research_shadow_models import sha
from market.services.trading_costs import validate_cost_date


def assemble_intraday_cash_inputs(root,*,signal_at,horizon,as_of,profile,entry_receipt=None,exit_receipt=None,
                                 price_source='TWSE_MI_INDEX_ALLBUT0999'):
    """Inspect every input category; never create archives, predictions or labels."""
    _utc(signal_at);_utc(as_of)
    if as_of<signal_at or type(horizon) is not int or horizon not in (3,5):raise ValueError('Explicit observed short horizon required')
    minutes=ResearchPriceStore(root/'v3-cached-minute-observations.sqlite3')
    calendars=ResearchCalendarStore(root/'v3-calendar-observations.sqlite3')
    features=ResearchFeatureStore(root/'v3-intraday-feature-observations.sqlite3')
    prices=ResearchPriceStore(root/'v3-cached-price-observations.sqlite3')
    actions=action_store_type(COMPOSITE_SOURCE)(root/'v3-corporate-actions.sqlite3')
    evidence=evidence_store_type(CONSTRAINT_SOURCE)(root/'v3-return-evidence.sqlite3')
    source=settlement_price_source('TWSE',price_source)
    snapshot=None
    if features.path.is_file():snapshot=features.load_feature(exchange='TWSE',symbol='2330',prediction_at=signal_at,feature_version=FEATURE_VERSION)
    from market.services.research_minute_cache import SOURCE as CACHE_SOURCE
    from market.services.research_intraday_lineage import WARMUP_POLICY
    provenance=snapshot['features'].get('provenance',{}) if snapshot else {}
    rebuilt=build_intraday_input(minutes,calendars,signal_at=signal_at,receipt_root=root,
        source=provenance.get('source',CACHE_SOURCE),reviewed_warmup=provenance.get('warmup_policy')==WARMUP_POLICY)
    missing=['input:'+reason for reason in rebuilt['missing_reasons']]
    if snapshot is None:missing.append('observed_intraday_feature_snapshot_missing')
    elif (snapshot['features']!=rebuilt or snapshot['input_sha256']!=rebuilt['input_sha256']
          or snapshot['source_cutoff']!=rebuilt['source_cutoff']):raise ValueError('Stored intraday source provenance differs from reconstruction')
    actual_signal=None
    if snapshot is not None:
        actual_signal=datetime.fromisoformat(snapshot['created_at'])
        if not signal_at<=actual_signal<=min(as_of,signal_at+timedelta(minutes=5)):
            missing.append('snapshot_not_prospectively_created_within_signal_window')
    if entry_receipt is None:missing.append('original_entry_minute_receipt_missing')
    if exit_receipt is None:missing.append('original_exit_minute_receipt_missing')
    if profile is None:missing.append('explicit_cost_profile_missing')
    result=dict(schema='retained-intraday-cash-inputs-v1',label_version=LABEL_VERSION,signal_at=_utc(signal_at),
        as_of=_utc(as_of),horizon_sessions=horizon,status='blocked_data',missing=missing,label=None,
        input_status=rebuilt['status'],feature_input_sha256=rebuilt['input_sha256'],price_source=source,
        requests=0,mysql_writes=0,fit_calls=0,servable=False)
    if not calendars.path.is_file():return result
    # The common calendar helper includes the signal day; M1 counts that day1.
    schedule=holding_schedule(calendars,exchange='TWSE',signal_date=signal_at.astimezone(TAIPEI).date(),horizon=horizon-1,as_of=as_of)
    from market.services.research_shadow_outcomes import _json_value
    result['holding_calendar']=_json_value(schedule)
    result['holding_calendar_status']=schedule['status']
    if schedule['status']!='available':missing.append(schedule['missing_reason']);return result
    days=schedule['sessions'];entry,exit_day=days[0],days[-1]
    result.update(entry_date=entry.isoformat(),exit_date=exit_day.isoformat(),
        holding_period_mature=as_of>=datetime.combine(exit_day,time(13,31),TAIPEI))
    if not result['holding_period_mature']:missing.append('holding_period_not_matured')
    if profile is not None:
        try:validate_cost_date(entry,profile);validate_cost_date(exit_day,profile)
        except ValueError:missing.append('cost_profile_or_tick_window_not_applicable')
    constraints=evidence.as_of(kind='session_constraint',exchange='TWSE',symbol='2330',source=CONSTRAINT_SOURCE,
        starts_on=entry,ends_on=exit_day,as_of=as_of) if evidence.path.is_file() else []
    by_day={row.trade_date:row for row in constraints}
    result['execution_constraint_evidence']=[item.payload() for item in constraints]
    for day in days:
        item=by_day.get(day)
        if item is None or item.tradable is not True or item.limit_down is None:
            prefix='future_session_constraints_not_yet_due:' if datetime.combine(day,time(9),TAIPEI)>as_of else 'tradability_or_limits_unproven:'
            missing.append(prefix+day.isoformat())
    raw=prices.as_of(exchange='TWSE',symbol='2330',timeframe='D',source=source,
        start_at=datetime.combine(entry,time(0),TAIPEI),end_at=datetime.combine(exit_day+timedelta(days=1),time(0),TAIPEI),
        prediction_at=as_of) if prices.path.is_file() else []
    bars=[]
    result['price_observation_evidence']=[]
    for row in raw:
        day=row.bar_start_at.astimezone(TAIPEI).date()
        if day not in days:continue
        if row.bar_end_at<datetime.combine(day,time(13,30),TAIPEI):raise ValueError('M1 holding daily bar is not complete')
        constraint=by_day.get(day)
        if constraint is not None and row.low==row.high and row.low in (constraint.limit_down,constraint.limit_up):
            if day==entry:
                missing.append('entry_session_locked_at_price_limit_queue_unknown:'+day.isoformat())
            if day==exit_day:
                missing.append('exit_session_locked_at_price_limit_queue_unknown:'+day.isoformat())
        result['price_observation_evidence'].append(list(row.row()))
        available=max(row.available_at,constraint.available_at) if constraint else row.available_at
        bars.append(ReturnBar('TWSE','2330',day,row.open,row.high,row.low,row.close,row.volume_shares,available,
            source,sha(dict(price=list(row.row()),constraint=constraint.payload() if constraint else None)),tradable=constraint.tradable if constraint else None,
            limit_down=constraint.limit_down if constraint else None,limit_up=constraint.limit_up if constraint else None))
    for day in days:
        if day not in {bar.trade_date for bar in bars}:
            prefix='daily_price_not_yet_due:' if datetime.combine(day,time(13,30),TAIPEI)>as_of else 'daily_holding_price_missing:'
            missing.append(prefix+day.isoformat())
    state=actions.actions_as_of(exchange='TWSE',symbol='2330',source=COMPOSITE_SOURCE,starts_on=entry,ends_on=exit_day,
        prediction_at=as_of) if actions.path.is_file() else {'coverage_status':'missing'}
    if state.get('coverage_status')!='complete':missing.append('complete_corporate_action_coverage_missing')
    if not missing:
        label=build_intraday_absolute_cash_label(signal_at=signal_at,actual_signal_at=actual_signal,sessions=days,
            horizon_sessions=horizon,entry_receipt=entry_receipt,exit_receipt=exit_receipt,
            stock_bars=bars,action_state=state,profile=profile,label_as_of=as_of)
        result.update(label=label,status=label['status'])
        if label.get('missing_reason'):missing.append('label:'+label['missing_reason'])
    elif not result['holding_period_mature']:result['status']='pending_maturity_and_missing_inputs'
    return result
