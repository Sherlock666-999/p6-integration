"""PIT minute-input snapshots, distinct from daily training and 30-bar outcomes."""
from datetime import date,datetime,time,timedelta
from decimal import Decimal,localcontext
from market.services.intraday_entry_model import MinuteBar,classify_completed_bars
from market.services.research_minute_cache import SOURCE
from market.services.fugle_minute_permission import SOURCE as ORIGINAL_SOURCE
from market.services.research_price_store import _utc,PriceObservation
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI
from market.services.trading_costs import ordinary_stock_tick

FEATURE_VERSION='intraday-observed-price-input-v1'
FEATURE_NAMES=('day_return','short_trend','volume_ratio','minute_volume_ratio','ohlc_vwap_proxy_gap','breakdown')


def build_intraday_input(prices,calendars,*,signal_at,exchange='TWSE',symbol='2330',receipt_root=None,
                         source=SOURCE,reviewed_warmup=False):
    """Fixed 10:30/11:30/12:30 cohort. Inputs never certify returns or fills."""
    _utc(signal_at);local=signal_at.astimezone(TAIPEI)
    if (source not in {SOURCE,ORIGINAL_SOURCE} or (exchange,symbol)!=('TWSE','2330') or local.time() not in (time(10,30),time(11,30),time(12,30))):
        raise ValueError('Reviewed TWSE2330 fixed intraday signal required')
    if type(reviewed_warmup) is not bool or reviewed_warmup and (source!=ORIGINAL_SOURCE or receipt_root is None):
        raise ValueError('Reviewed prior warmup requires an original live source and receipt root')
    base=dict(schema=FEATURE_VERSION,feature_version=FEATURE_VERSION,exchange=exchange,symbol=symbol,
        prediction_at=_utc(signal_at),product='intraday_observed_3d_5d',status='blocked_data',
        features=None,source_cutoff=None,data_as_of=None,missing_reasons=[],research_only=True,servable=False,
        MODEL_TRAINABLE=False,BACKTEST_ELIGIBLE=False,FULLY_VALIDATED=False,
        target_contract_status='separate_intraday_3d_5d_execution_and_cash_labels_required',
        source_receipt_status='not_linked',
        feature_definitions=dict(day_return='latest_completed_close / observed_0900_open - 1',
            short_trend='latest_completed_close / twentieth_last_observed_close - 1; 19 observed intervals',
            volume_ratio='observed_cumulative_lots / prior_same_clock_cumulative_lots_median',
            minute_volume_ratio='latest_observed_lots / prior_same_clock_lots_median',
            ohlc_vwap_proxy_gap='latest_completed_close / volume_weighted_OHLC4_proxy - 1'),
        limitations=['Observed-minute OHLC/volume proxies, not tick VWAP or verified broker fills.',
            'Missing minute slots are not filled with zero-volume bars or assumed no-trade evidence.',
            'Input readiness alone does not qualify a 3/5-day training sample.'])
    provenance=dict(identity=dict(exchange=exchange,symbol=symbol,feature_version=FEATURE_VERSION),
        signal_at=_utc(signal_at),source=source,volume_unit='shares_converted_exactly_to_board_lots',
        calendar=None,expected_sessions=[],minute_rows=[])
    def finish():
        base.update(provenance=provenance,input_sha256=sha(provenance))
        return base
    if not calendars.path.is_file():base['missing_reasons'].append('missing_calendar_archive');return finish()
    calendar=calendars.sessions_as_of(exchange=exchange,since=local.date()-timedelta(days=60),
        until=local.date(),prediction_at=signal_at)
    provenance['calendar']={k:v for k,v in calendar.items() if k!='sessions'}
    sessions=calendar.get('sessions',[])[-11:]
    provenance['expected_sessions']=[d.isoformat() for d in sessions]
    if calendar.get('status')!='available':base['missing_reasons'].append('calendar_not_available_at_signal')
    if len(sessions)!=11:base['missing_reasons'].append('fewer_than_10_prior_scheduled_sessions')
    if not sessions or sessions[-1]!=local.date():base['missing_reasons'].append('signal_not_in_observed_calendar')
    if base['missing_reasons']:return finish()
    if not prices.path.is_file():base['missing_reasons'].append('missing_minute_archive');return finish()
    if prices.path.stat().st_size>100_000_000:raise ValueError('Minute research read budget exceeded')
    rows=prices.as_of(exchange=exchange,symbol=symbol,timeframe='1m',source=source,
        start_at=datetime.combine(sessions[0],time(9),TAIPEI),prediction_at=signal_at)
    if reviewed_warmup:
        from market.services.research_historical_minute_backfill import SOURCE as HISTORICAL_SOURCE, complete_day, groups_at
        from market.services.research_intraday_lineage import WARMUP_POLICY
        existing={}
        for row in rows:
            when=row.bar_start_at.astimezone(TAIPEI)
            if when.time()<local.time():existing.setdefault(when.date(),[]).append(row)
        history=groups_at(receipt_root,sessions[0],sessions[-2],signal_at)
        replacements={}
        for day in sessions[:-1]:
            observed=existing.get(day,())
            complete=bool(len(observed)>=20 and observed[0].bar_start_at.astimezone(TAIPEI).time()==time(9)
                          and observed[0].volume_shares is not None and observed[0].volume_shares>0)
            candidates=history.get(day,())
            if not complete and complete_day(candidates) and all(row.source==HISTORICAL_SOURCE for row in candidates):
                replacements[day]=candidates
        warmup=[row for group in replacements.values() for row in group]
        if warmup:
            provenance['warmup_policy']=WARMUP_POLICY
            rows=[row for row in rows if row.bar_start_at.astimezone(TAIPEI).date() not in replacements]
            rows=sorted([*rows,*warmup],key=lambda row:row.bar_start_at)
    if len(rows)>10000:raise ValueError('Minute research row budget exceeded')
    groups={day:[] for day in sessions};cutoffs=[calendar['available_at']]
    for row in rows:
        row.row();when=row.bar_start_at.astimezone(TAIPEI)
        if when.date() not in groups:raise ValueError('Retained minute outside official scheduled window')
        if (when.second or when.microsecond or not time(9)<=when.time()<=time(13,30)
            or time(13,25)<=when.time()<time(13,30)
            or any(p>Decimal('1000000') or p%ordinary_stock_tick(p) for p in (row.open,row.high,row.low,row.close))):
            raise ValueError('Invalid ordinary-stock minute identity or tick')
        # Use the same clock cutoff for history as for the current session.
        if when.time()>=local.time():continue
        if row.volume_shares is None or row.volume_shares%1000:
            raise ValueError('Unknown or non-board-lot minute volume cannot be silently converted')
        groups[when.date()].append(MinuteBar(row.bar_start_at,row.open,row.high,row.low,row.close,row.volume_shares//1000))
        provenance['minute_rows'].append(list(row.row()));cutoffs.append(_utc(row.available_at))
    current=groups[sessions[-1]]
    prior=[groups[d] for d in sessions[:-1]]
    base['observed_minutes_by_session']={d.isoformat():len(groups[d]) for d in sessions}
    if len(current)<20:base['missing_reasons'].append('fewer_than_20_completed_current_minutes_available_at_signal')
    if any(len(items)<20 for items in prior):base['missing_reasons'].append('fewer_than_20_observed_minutes_in_prior_session')
    traded=[bar for bar in current if bar.volume_lots>0]
    if not traded or traded[-1].completed_at<signal_at-timedelta(minutes=2):
        base['missing_reasons'].append('current_completed_minute_missing_or_stale')
    # A first received bar after 09:00 cannot establish the day-open proxy.
    if any(not items or items[0].started_at.astimezone(TAIPEI).time()!=time(9) or items[0].volume_lots<=0 for items in [*prior,current]):
        base['missing_reasons'].append('opening_minute_not_observed_in_each_session')
    if base['missing_reasons']:return finish()
    with localcontext() as context:
        context.prec=34
        baseline=classify_completed_bars(current,prior)
    if not baseline['available']:
        base['missing_reasons'].append('legacy_rule_baseline_inputs_unavailable');return finish()
    if baseline['volume_ratio'] is None or baseline['minute_volume_ratio'] is None:
        base['missing_reasons'].append('same_time_volume_evidence_insufficient');return finish()
    base.update(status='ready_intraday_input',source_cutoff=max(cutoffs),data_as_of=_utc(traded[-1].completed_at),
        features={k:str(baseline[k]) for k in ('day_return','short_trend','volume_ratio','minute_volume_ratio')},
        legacy_rule_observation=dict(rules_version='minute-entry-v2',rating_code=baseline['rating_code'],
            continuation_risk=baseline['continuation_risk'],not_a_probability=True))
    with localcontext() as context:
        context.prec=34
        base['features']['ohlc_vwap_proxy_gap']=str(traded[-1].close/baseline['vwap']-1)
    base['features']['breakdown']=int(baseline['breakdown'])
    output=finish()
    if receipt_root is not None:
        from market.services.research_intraday_lineage import bind_original_minute_receipts
        return bind_original_minute_receipts(output,receipt_root)
    return output


def validate_intraday_input(payload,*,receipt_root=None):
    """Rebuild an immutable snapshot from its own retained PIT evidence."""
    from urllib.parse import urlsplit
    from market.services.research_calendar import validate_calendar_supplements
    signal=datetime.fromisoformat(payload['prediction_at']);_utc(signal);local=signal.astimezone(TAIPEI)
    if (payload.get('schema')!=FEATURE_VERSION or payload.get('feature_version')!=FEATURE_VERSION
        or payload.get('product')!='intraday_observed_3d_5d' or payload.get('status')!='ready_intraday_input'
        or payload.get('exchange')!='TWSE' or payload.get('symbol')!='2330' or payload.get('missing_reasons')!=[]
        or local.time() not in (time(10,30),time(11,30),time(12,30)) or payload.get('servable') is not False
        or any(payload.get(k) is not False for k in ('MODEL_TRAINABLE','BACKTEST_ELIGIBLE','FULLY_VALIDATED'))):
        raise ValueError('Invalid ready intraday snapshot identity')
    evidence=payload['provenance']
    policy=evidence.get('warmup_policy')
    if policy is not None:
        from market.services.research_intraday_lineage import WARMUP_POLICY
        from market.services.research_historical_minute_backfill import SOURCE as HISTORICAL_SOURCE
        if policy!=WARMUP_POLICY or evidence['source']!=ORIGINAL_SOURCE or receipt_root is None:
            raise ValueError('Historical warmup policy requires reviewed source receipts')
    if (evidence['identity']!=dict(exchange='TWSE',symbol='2330',feature_version=FEATURE_VERSION)
        or evidence['source'] not in {SOURCE,ORIGINAL_SOURCE} or evidence['signal_at']!=_utc(signal)
        or evidence['volume_unit']!='shares_converted_exactly_to_board_lots'
        or payload['input_sha256']!=sha(evidence)):
        raise ValueError('Intraday provenance hash or identity mismatch')
    sessions=[date.fromisoformat(day) for day in evidence['expected_sessions']]
    if len(sessions)!=11 or sessions!=sorted(set(sessions)) or sessions[-1]!=local.date() or (sessions[-1]-sessions[0]).days>60:raise ValueError('Invalid intraday session window')
    calendar=evidence['calendar'];closed=set();years=set();cutoffs=[]
    if calendar['status']!='available' or not 1<=len(calendar['sources'])<=2:raise ValueError('Missing intraday calendar sources')
    for source in calendar['sources']:
        validate_calendar_supplements(source,as_of=signal)
        url=urlsplit(source['source_url'])
        if (source['exchange']!='TWSE' or type(source['year']) is not int or url.scheme!='https'
            or url.hostname!='www.twse.com.tw' or url.username or url.password):raise ValueError('Invalid official intraday calendar origin')
        years.add(source['year']);closed.update(date.fromisoformat(day) for day in source['closed_dates'])
        received=datetime.fromisoformat(source['available_at'])
        if received>signal:raise ValueError('Future intraday calendar receipt')
        cutoffs.append(_utc(received))
    expected=[];cursor=sessions[0]
    while cursor<=local.date():
        if cursor.year not in years:raise ValueError('Intraday calendar missing annual source')
        if cursor.weekday()<5 and cursor not in closed:expected.append(cursor)
        cursor+=timedelta(days=1)
    if expected!=sessions or calendar['available_at']!=max(cutoffs):raise ValueError('Nonconsecutive intraday calendar evidence')
    raw_rows=evidence['minute_rows']
    if not isinstance(raw_rows,list) or not 1<=len(raw_rows)<=10000:raise ValueError('Intraday evidence row budget exceeded')
    groups={day:[] for day in sessions};seen=set();sources={}
    for raw in raw_rows:
        if len(raw)!=14 or any(type(value) is not str for value in raw[9:13]):raise ValueError('Intraday Decimal text evidence required')
        row=PriceObservation(*raw[:4],*map(datetime.fromisoformat,raw[4:8]),raw[8],*map(Decimal,raw[9:13]),raw[13]);row.row()
        when=row.bar_start_at.astimezone(TAIPEI)
        allowed={evidence['source']}
        if policy is not None and when.date()<local.date():allowed.add(HISTORICAL_SOURCE)
        if ((row.exchange,row.symbol,row.timeframe)!=('TWSE','2330','1m') or row.source not in allowed
            or sources.setdefault(when.date(),row.source)!=row.source
            or row.available_at is None or row.available_at>signal or row.bar_end_at>signal or row.bar_start_at in seen
            or when.date() not in groups or when.second or when.microsecond or not time(9)<=when.time()<local.time()
            or row.volume_shares is None or row.volume_shares%1000
            or any(p>Decimal('1000000') or p%ordinary_stock_tick(p) for p in (row.open,row.high,row.low,row.close))):
            raise ValueError('Future, duplicate, cross-stock or invalid intraday evidence')
        seen.add(row.bar_start_at);cutoffs.append(_utc(row.available_at))
        groups[when.date()].append(MinuteBar(row.bar_start_at,row.open,row.high,row.low,row.close,row.volume_shares//1000))
    for items in groups.values():
        if (len(items)<20 or items!=sorted(items,key=lambda b:b.started_at)
            or items[0].started_at.astimezone(TAIPEI).time()!=time(9) or items[0].volume_lots<=0):
            raise ValueError('Insufficient intraday session/opening evidence')
    current=groups[sessions[-1]];traded=[b for b in current if b.volume_lots>0]
    if not traded or traded[-1].completed_at<signal-timedelta(minutes=2):raise ValueError('Stale intraday minute input')
    with localcontext() as context:
        context.prec=34
        result=classify_completed_bars(current,[groups[d] for d in sessions[:-1]])
        if not result['available'] or result['volume_ratio'] is None or result['minute_volume_ratio'] is None:raise ValueError('Intraday rule inputs incomplete')
        vector={k:str(result[k]) for k in ('day_return','short_trend','volume_ratio','minute_volume_ratio')}
        vector.update(ohlc_vwap_proxy_gap=str(traded[-1].close/result['vwap']-1),breakdown=int(result['breakdown']))
    if (payload['features']!=vector or payload['source_cutoff']!=max(cutoffs)
        or payload['data_as_of']!=_utc(traded[-1].completed_at)):
        raise ValueError('Intraday features or timestamps differ from source evidence')
    if receipt_root is not None:
        from market.services.research_intraday_lineage import original_minute_receipt_proofs
        if (payload.get('source_receipt_status')!='original_receipts_verified'
            or payload['provenance'].get('source_receipts')!=original_minute_receipt_proofs(payload,receipt_root)):
            raise ValueError('Unverified original minute receipt lineage')
    return True
