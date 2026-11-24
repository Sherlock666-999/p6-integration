"""Historical-minute proxy input; current session always uses actual pre-signal receipts.

Prior sessions can use previously acquired archival observations. This is not
an M1 input or certification of the historical point-in-time data vintage.
"""
from datetime import datetime,time,timedelta
from decimal import Decimal

from market.services.fugle_minute_permission import SOURCE as ORIGINAL_SOURCE
from market.services.intraday_entry_model import MinuteBar
from market.services.research_calendar import ResearchCalendarStore,validate_calendar_supplements
from market.services.research_historical_minute_backfill import groups_at,complete_day,LEGACY_ARCHIVE,checked_path
from market.services.research_historical_minute_bootstrap import CLOCKS,_features
from market.services.research_intraday_lineage import original_minute_receipt_proofs
from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI
from market.services.trading_costs import ordinary_stock_tick

SCHEMA='historical-minute-proxy-input-v1'


def schedule(root,day,as_of):
    path=checked_path(root,'v3-calendar-observations.sqlite3')
    if not path.is_file():
        return None,None
    calendar=ResearchCalendarStore(path).sessions_as_of(exchange='TWSE',
        since=day-timedelta(days=60),until=day,prediction_at=as_of)
    if calendar['status']!='available':
        return None,None
    for source in calendar['sources']:
        validate_calendar_supplements(source,as_of=as_of)
    days=calendar['sessions'][-11:]
    if len(days)!=11 or days[-1]!=day:
        return None,None
    return days,calendar


def original_rows(root,first,last,as_of):
    path=checked_path(root,LEGACY_ARCHIVE)
    if not path.is_file():
        return []
    return ResearchPriceStore(path).as_of(exchange='TWSE',symbol='2330',timeframe='1m',
        source=ORIGINAL_SOURCE,start_at=datetime.combine(first,time.min,TAIPEI),
        end_at=datetime.combine(last+timedelta(days=1),time.min,TAIPEI),prediction_at=as_of)


def proof(root,rows,as_of):
    return original_minute_receipt_proofs(dict(prediction_at=_utc(as_of),
        provenance=dict(source=ORIGINAL_SOURCE,minute_rows=[list(row.row()) for row in rows])),root)


def prior_rows(root,days,as_of):
    # Whole-day selection, never mix a partial response with other sources.
    # A historical cache's availability is its actual archival arrival time.
    archive=groups_at(root,days[0],days[-1],as_of)
    orig={}
    for row in original_rows(root,days[0],days[-1],as_of):
        orig.setdefault(row.bar_start_at.astimezone(TAIPEI).date(),[]).append(row)
    if set(archive)-set(days) or set(orig)-set(days):
        raise ValueError('Unexpected warmup session')
    selected={}
    for day in days:
        rows=orig.get(day,[])
        if complete_day(rows):
            # The direct source is preferred only if its raw evidence survives.
            try:
                proof(root,rows,as_of)
            except (OSError,ValueError,KeyError,TypeError):
                rows=[]
        if not complete_day(rows):
            rows=archive.get(day,[])
        selected[day]=rows
    return selected


def warmup_status(root,*,day,as_of):
    days,calendar=schedule(root,day,as_of)
    if days is None:
        return dict(status='blocked_calendar',missing_dates=[],prior_dates=[])
    prior=prior_rows(root,days[:-1],as_of)
    missing=[d.isoformat() for d in days[:-1] if not complete_day(prior[d])]
    return dict(status='warmup_missing' if missing else 'warmup_ready',missing_dates=missing,
        prior_dates=[d.isoformat() for d in days[:-1]],as_of=_utc(as_of))


def validated_bars(rows,*,day,as_of,fixed):
    bars=[];selected=[];seen=set()
    for row in rows:
        row.row()
        start=row.bar_start_at.astimezone(TAIPEI)
        if ((row.exchange,row.symbol,row.timeframe)!=('TWSE','2330','1m')
            or start.date()!=day or start.second or start.microsecond
            or not (time(9)<=start.time()<=time(13,24) or start.time()==time(13,30))
            or row.available_at is None or row.available_at>as_of or row.bar_end_at>as_of
            or row.bar_start_at in seen or row.volume_shares is None or row.volume_shares%1000
            or any(p>Decimal('1000000') or p%ordinary_stock_tick(p) for p in
                   (row.open,row.high,row.low,row.close))):
            raise ValueError('Invalid or future proxy minute input')
        seen.add(row.bar_start_at)
        if row.volume_shares>0 and row.bar_end_at<=datetime.combine(day,fixed,TAIPEI):
            bars.append(MinuteBar(row.bar_start_at,row.open,row.high,row.low,row.close,row.volume_shares//1000))
            selected.append(row)
    if bars!=sorted(bars,key=lambda b:b.started_at):
        raise ValueError('Unordered proxy minute input')
    return bars,selected


def build_proxy_input(root,signal_at):
    _utc(signal_at);local=signal_at.astimezone(TAIPEI)
    if local.time() not in CLOCKS:
        raise ValueError('Fixed historical proxy signal required')
    base=dict(schema=SCHEMA,status='blocked_data',missing=[],features=None,
        research_only=True,servable=False,historical_pit_certified=False)
    days,calendar=schedule(root,local.date(),signal_at)
    if days is None:
        return dict(base,missing=['proxy_calendar_missing'])
    prior=prior_rows(root,days[:-1],signal_at)
    absent=[d.isoformat() for d in days[:-1] if not complete_day(prior[d])]
    if absent:
        return dict(base,missing=['prior_warmup_sessions_missing'],missing_dates=absent)
    current=original_rows(root,days[-1],days[-1],signal_at)
    if not current or any(r.source!=ORIGINAL_SOURCE for r in current):
        return dict(base,missing=['current_original_minute_missing'])
    groups={};summary=[];cutoffs=[calendar['available_at']]
    for day in days:
        rows=prior[day] if day!=days[-1] else current
        bars,selected=validated_bars(rows,day=day,as_of=signal_at,fixed=local.time())
        groups[day]=bars
        if not selected:
            return dict(base,missing=['proxy_same_clock_minutes_missing'])
        if len({r.source for r in selected})!=1:
            raise ValueError('Mixed source within a proxy session')
        summary.append(dict(date=day.isoformat(),source=selected[0].source,
            rows=len(selected),rows_sha256=sha([list(r.row()) for r in selected]),
            last_available_at=max(_utc(r.available_at) for r in selected)))
        cutoffs.append(summary[-1]['last_available_at'])
        if day==days[-1]:
            try:
                current_proofs=proof(root,selected,signal_at)
            except (OSError,ValueError,KeyError,TypeError):
                return dict(base,missing=['current_original_receipt_unverified'])
    features=_features(groups,days,10,local)
    if features is None:
        return dict(base,missing=['proxy_features_incomplete_or_stale'])
    evidence=dict(schema=SCHEMA,signal_at=_utc(signal_at),
        calendar_sha256=sha([calendar['sources'],[d.isoformat() for d in days]]),
        current_receipts_sha256=sha(current_proofs),sessions=summary,
        source_cutoff=max(cutoffs),historical_pit_certified=False,
        current_source_original=True,reference_price=str(groups[days[-1]][-1].close))
    return dict(base,status='ready_proxy_input',features=features,provenance=evidence,
        input_sha256=sha(evidence),feature_sha256=sha(features),source_cutoff=evidence['source_cutoff'])
