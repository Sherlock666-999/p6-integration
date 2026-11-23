"""Completed PIT daily features; absent prices/calendar remain explicit gaps."""
from datetime import date,datetime,time,timedelta
from decimal import Decimal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
import re

from market.services.daily_forecast_research import DailyBar,FEATURE_NAMES,daily_price_features
from market.services.research_price_store import PriceObservation,_utc
from market.services.research_calendar import validate_calendar_supplements
from market.services.research_shadow_models import sha

FEATURE_VERSION='daily-shadow-input-v1'
OFFICIAL_RAW_BACKFILL='TWSE_MI_INDEX_ALLBUT0999'
TAIPEI=ZoneInfo('Asia/Taipei')


def build_shadow_input(prices,calendars,*,exchange,symbol,source,signal_at,supplemental_source=None):
    _utc(signal_at)
    local=signal_at.astimezone(TAIPEI)
    if (exchange not in {'TWSE','TPEX'} or not isinstance(symbol,str)
            or re.fullmatch('[A-Za-z0-9._-]{1,12}',symbol) is None
            or not isinstance(source,str) or not 1<=len(source)<=200 or local.time()!=time(20)):
        raise ValueError('Daily shadow signals require a market/stock/source and Taipei 20:00')
    calendar=calendars.sessions_as_of(exchange=exchange,since=local.date()-timedelta(days=65),
                                     until=local.date(),prediction_at=signal_at)
    missing=[]
    if supplemental_source is not None and (exchange!='TWSE' or source!='TWSEOfficialDailyOpenData' or supplemental_source!=OFFICIAL_RAW_BACKFILL):
        raise ValueError('Only explicitly reviewed same-market official raw backfill is supported')
    sessions=calendar.get('sessions',[])[-21:]
    if calendar['status']!='available':
        missing.append('official_calendar_unavailable_at_signal')
    if len(sessions)!=21:
        missing.append('fewer_than_21_scheduled_sessions')
    if not sessions or sessions[-1]!=local.date():
        missing.append('non_scheduled_signal_date')
    provenance={'identity':dict(exchange=exchange,symbol=symbol,feature_version=FEATURE_VERSION),
                'calendar':{key:value for key,value in calendar.items() if key!='sessions'},
                'expected_sessions':[day.isoformat() for day in sessions],'source':source}
    rows=[]
    if len(sessions)==21:
        rows=prices.as_of(exchange=exchange,symbol=symbol,timeframe='D',source=source,
                         start_at=datetime.combine(sessions[0],time(0),TAIPEI),prediction_at=signal_at)
    by_day={}
    for row in rows:
        row.row()
        day=row.bar_start_at.astimezone(TAIPEI).date()
        if day in by_day:
            raise ValueError('Ambiguous daily input rows for one scheduled session')
        if row.bar_end_at<datetime.combine(day,time(13,30),TAIPEI):
            raise ValueError('Daily bar ends before the ordinary stock session closes')
        by_day[day]=row
    if supplemental_source is not None and len(sessions)==21:
        backfill=prices.as_of(exchange=exchange,symbol=symbol,timeframe='D',source=supplemental_source,
            start_at=datetime.combine(sessions[0],time(0),TAIPEI),prediction_at=signal_at)
        fallback={}
        for row in backfill:
            day=row.bar_start_at.astimezone(TAIPEI).date()
            if day not in sessions:continue
            if day in fallback:raise ValueError('Ambiguous official backfill revision/date')
            if day in by_day and (row.open,row.high,row.low,row.close)!=(by_day[day].open,by_day[day].high,by_day[day].low,by_day[day].close):
                raise ValueError('Official source price conflict requires explicit review')
            fallback[day]=row
        for day,row in fallback.items():by_day.setdefault(day,row)
        provenance['supplemental_price_source']=supplemental_source
        provenance['source_policy_version']='same-market-official-raw-facts-v1'
        rows=list(by_day.values())
    if set(by_day)!=set(sessions):
        missing.append('observed_available_daily_price_window_incomplete')
    provenance['price_rows']=[list(row.row()) for day,row in sorted(by_day.items())]
    provenance['missing_price_dates']=[day.isoformat() for day in sessions if day not in by_day]
    vector=None
    if not missing:
        bars=[DailyBar(symbol,day,by_day[day].open,by_day[day].high,by_day[day].low,
                       by_day[day].close,by_day[day].volume_shares) for day in sessions]
        vector=dict(zip(FEATURE_NAMES,daily_price_features(bars)))
    cutoffs=[_utc(row.available_at) for row in rows]
    if calendar.get('available_at'):
        cutoffs.append(calendar['available_at'])
    return dict(schema=FEATURE_VERSION,feature_version=FEATURE_VERSION,exchange=exchange,symbol=symbol,
                prediction_at=_utc(signal_at),product='post_close_next_open',
                status='ready' if not missing else 'blocked_data',features=vector,
                input_sha256=sha(provenance),source_cutoff=max(cutoffs) if cutoffs else None,
                data_as_of=_utc(datetime.combine(sessions[-1],time(13,30),TAIPEI)) if sessions else None,
                missing_reasons=missing,provenance=provenance,servable=False)


def validate_shadow_input(payload):
    """Recompute the vector from retained price evidence, not a caller's score."""
    signal=datetime.fromisoformat(payload['prediction_at'])
    _utc(signal)
    local=signal.astimezone(TAIPEI)
    if (payload.get('schema')!=FEATURE_VERSION or payload.get('feature_version')!=FEATURE_VERSION
            or payload.get('status')!='ready' or payload.get('missing_reasons')!=[]
            or payload.get('servable') is not False or local.time()!=time(20)):
        raise ValueError('Shadow input is not ready for the daily signal')
    evidence=payload['provenance']
    allowed_sources={evidence['source']}
    if 'supplemental_price_source' in evidence:
        if (payload['exchange']!='TWSE' or evidence['source']!='TWSEOfficialDailyOpenData'
                or evidence['supplemental_price_source']!=OFFICIAL_RAW_BACKFILL
                or evidence.get('source_policy_version')!='same-market-official-raw-facts-v1'):
            raise ValueError('Unreviewed source splice or policy')
        allowed_sources.add(OFFICIAL_RAW_BACKFILL)
    if evidence['identity']!=dict(exchange=payload['exchange'],symbol=payload['symbol'],feature_version=FEATURE_VERSION):
        raise ValueError('Shadow retained input identity mismatch')
    calendar=evidence['calendar']
    sessions=[date.fromisoformat(day) for day in evidence['expected_sessions']]
    if (len(sessions)!=21 or sessions!=sorted(set(sessions)) or sessions[-1]!=local.date()
            or calendar['status']!='available' or not calendar.get('sources')):
        raise ValueError('Shadow input calendar evidence is incomplete')
    closures=set()
    years=set()
    times=[]
    for source in calendar['sources']:
        validate_calendar_supplements(source,as_of=signal)
        parsed=urlsplit(source['source_url'])
        expected='www.twse.com.tw' if payload['exchange']=='TWSE' else 'www.tpex.org.tw'
        if (parsed.scheme!='https' or parsed.hostname!=expected or parsed.username or parsed.password
                or source['exchange']!=payload['exchange']):
            raise ValueError('Shadow calendar origin does not match its market')
        years.add(source['year'])
        closures.update(date.fromisoformat(day) for day in source['closed_dates'])
        when=datetime.fromisoformat(source['available_at'])
        if when>signal:
            raise ValueError('Shadow calendar was observed after the signal')
        times.append(_utc(when))
    expected=[]
    day=sessions[0]
    while day<=sessions[-1]:
        if day.year not in years:
            raise ValueError('Shadow input calendar is missing an annual schedule')
        if day.weekday()<5 and day not in closures:
            expected.append(day)
        day+=timedelta(days=1)
    if expected!=sessions or calendar['available_at']!=max(times):
        raise ValueError('Shadow scheduled window is not consecutive or has inconsistent receipt time')
    bars=[]
    observed=[]
    for raw in evidence['price_rows']:
        if len(raw)!=14 or any(type(value) is not str for value in raw[9:13]):
            raise ValueError('Shadow price evidence requires Decimal text')
        row=PriceObservation(*raw[:4],*map(datetime.fromisoformat,raw[4:8]),raw[8],
                             *map(Decimal,raw[9:13]),raw[13])
        row.row()
        day=row.bar_start_at.astimezone(TAIPEI).date()
        if (row.exchange!=payload['exchange'] or row.symbol!=payload['symbol'] or row.timeframe!='D'
                or row.source not in allowed_sources or row.available_at>signal or row.bar_end_at>signal
                or row.bar_end_at<datetime.combine(day,time(13,30),TAIPEI)):
            raise ValueError('Shadow price evidence has wrong identity or future availability')
        times.append(_utc(row.available_at))
        observed.append(day)
        bars.append(DailyBar(row.symbol,day,row.open,row.high,row.low,row.close,row.volume_shares))
    if observed!=sessions:
        raise ValueError('Shadow price rows do not match its scheduled window')
    vector=dict(zip(FEATURE_NAMES,daily_price_features(bars)))
    if (not isinstance(payload.get('features'),dict) or set(payload['features'])!=set(FEATURE_NAMES)
            or any(type(value) not in {int,float} for value in payload['features'].values())
            or vector!=payload['features'] or payload['source_cutoff']!=max(times)
            or payload['data_as_of']!=_utc(datetime.combine(sessions[-1],time(13,30),TAIPEI))
            or payload['input_sha256']!=sha(evidence)):
        raise ValueError('Shadow features do not match retained input evidence')
