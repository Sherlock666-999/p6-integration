"""Evaluate forward minute scores using their separate price-only proxy target."""
from contextlib import closing
from dataclasses import replace
from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal
import json
import sqlite3

from market.services.research_historical_minute_shadow import (
    ARCHIVE,checked_path,root_path,read_scores,
)
from market.services.research_historical_minute_bootstrap import PROFILE
from market.services.fugle_minute_permission import SOURCE
from market.services.research_intraday_lineage import original_minute_receipt_proofs
from market.services.research_calendar import ResearchCalendarStore,validate_calendar_supplements
from market.services.research_observed_labels import holding_schedule
from market.services.research_2330_capital import Composite2330Actions,COMPOSITE_SOURCE
from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_shadow_models import sha
from market.services.research_forward_costs import validate_review
from market.services.research_total_return import TAIPEI
from market.services.trading_costs import (
    FORWARD_TWSE_TICK_VERSION,compute_roundtrip_net_return,validate_cost_date,
)

SCHEMA='historical-minute-forward-proxy-outcome-v1'
SQL="""CREATE TABLE IF NOT EXISTS minute_forward_outcome(
    id INTEGER PRIMARY KEY,score_digest TEXT NOT NULL,created_at TEXT NOT NULL,
    payload TEXT NOT NULL,digest TEXT NOT NULL UNIQUE)"""
STATES={'pending_maturity','blocked_data','excluded_holder_action','settled_price_only_proxy'}


def evaluate(root,score,as_of):
    signal=datetime.fromisoformat(score['signal_at'])
    actual=datetime.fromisoformat(score['created_at'])
    first=signal.astimezone(TAIPEI).date()
    result=dict(status='blocked_data',exit_date=None,net_proxy_return=None,label_win=None,
                entry_at=None,exit_at=None,broker_fills_verified=False,research_only=True,servable=False)
    def blocked(reason):
        return dict(result,missing=[reason])
    calendar_path=checked_path(root,'v3-calendar-observations.sqlite3')
    if not calendar_path.is_file():
        return blocked('holding_calendar_missing')
    schedule=holding_schedule(ResearchCalendarStore(calendar_path),exchange='TWSE',signal_date=first,
                              horizon=score['horizon']-1,as_of=as_of)
    if schedule['status']!='available':
        return blocked(schedule['missing_reason'])
    for source in schedule['sources']:
        validate_calendar_supplements(source,as_of=as_of)
    days=schedule['sessions'];last=days[-1]
    result['exit_date']=last.isoformat()
    if as_of<datetime.combine(last,time(13,31),TAIPEI):
        return dict(result,status='pending_maturity',missing=['holding_period_not_mature'])
    # Extend the documented research cost window only using retained official
    # source evidence. Numeric assumptions, including the 5bps, never change.
    review_path=checked_path(root,'v3-forward-cost-review-20261123.json')
    if not review_path.is_file() or review_path.stat().st_size>32000:
        return blocked('forward_cost_review_missing')
    review=json.loads(review_path.read_text(encoding='utf-8-sig'))
    validate_review(review)
    if datetime.fromisoformat(review['reviewed_at'])>actual:
        return blocked('cost_review_not_available_before_score')
    profile=replace(PROFILE,version='minute-proxy-forward-fullfee-5bps-v1',
        valid_from=date(2026,11,23),valid_through=date(2026,12,31),
        tick_rule_version=FORWARD_TWSE_TICK_VERSION,
        source_reference='Reviewed TWSE/MOF facts, fixed historical scenario economics, no broker fill')
    try:
        validate_cost_date(first,profile);validate_cost_date(last,profile)
    except ValueError:
        return blocked('cost_window_not_applicable')
    actions_path=checked_path(root,'v3-corporate-actions.sqlite3')
    if not actions_path.is_file():
        return blocked('holder_action_archive_missing')
    actions=Composite2330Actions(actions_path).actions_as_of(exchange='TWSE',symbol='2330',
        source=COMPOSITE_SOURCE,starts_on=first,ends_on=last,prediction_at=as_of)
    if actions['coverage_status']!='complete':
        return blocked('holder_action_coverage_missing')
    if any(first<a.effective_date<=last and a.kind!='issuer_share_count_change' for a in actions['actions']):
        return dict(result,status='excluded_holder_action',missing=['price_only_target_excludes_holder_actions'])
    minute_path=checked_path(root,'v3-cached-minute-observations.sqlite3')
    if not minute_path.is_file():
        return blocked('original_minutes_missing')
    rows=ResearchPriceStore(minute_path).as_of(exchange='TWSE',symbol='2330',timeframe='1m',
        source=SOURCE,start_at=datetime.combine(first,time.min,TAIPEI),
        end_at=datetime.combine(last+timedelta(days=1),time.min,TAIPEI),prediction_at=as_of)
    if len(rows)>2000:
        raise ValueError('Forward proxy minute budget exceeded')
    groups={d:[] for d in days}
    for row in rows:
        row.row()
        day=row.bar_start_at.astimezone(TAIPEI).date()
        if day not in groups:
            raise ValueError('Unexpected holding session')
        if row.volume_shares is not None and row.volume_shares>0:
            groups[day].append(row)
    if any(not bars for bars in groups.values()):
        return blocked('original_holding_session_missing')
    # Original response bodies, receipt state and actual availability are
    # checked even though the outcome is a weaker price-only proxy.
    proof=original_minute_receipt_proofs(dict(prediction_at=_utc(as_of),
        provenance=dict(source=SOURCE,minute_rows=[list(row.row()) for row in rows])),root)
    eligible=signal+timedelta(seconds=1)
    entry=next((b for b in groups[first] if b.bar_start_at>=eligible),None)
    terminal=next((b for b in groups[last] if b.bar_start_at.astimezone(TAIPEI).time()==time(13,30)),None)
    if (entry is None or terminal is None or entry.bar_start_at>eligible+timedelta(minutes=2)
            or entry.bar_start_at<=actual+timedelta(seconds=1)):
        return blocked('post_score_entry_or_closing_auction_missing')
    cash=compute_roundtrip_net_return(entry.open,terminal.close,1000,entry_date=first,
        exit_date=last,unit='board',buy_profile=profile,sell_profile=profile)
    net=cash['net_return']
    return dict(result,status='settled_price_only_proxy',missing=[],net_proxy_return=str(net),
        label_win=int(net>0),entry_at=_utc(entry.bar_start_at),exit_at=_utc(terminal.bar_start_at),
        source_evidence_sha256=sha(dict(rows=[list(row.row()) for row in rows],proof=proof,
            calendar=schedule['sources'],action_coverage=actions['coverage_sha256'],
            action_rows=[list(a.row()) for a in actions['actions']],cost_review=review)),
        cost_profile_version=profile.version,probability_squared_error=(score['output']['raw_proxy_probability']-int(net>0))**2)


def latest_outcome(con,digest,as_of):
    exists=con.execute("SELECT 1 FROM sqlite_master WHERE name='minute_forward_outcome'").fetchone()
    if not exists:
        return None
    row=con.execute("""SELECT SUBSTR(payload,1,20001),digest,created_at FROM minute_forward_outcome
        WHERE score_digest=? AND created_at<=? ORDER BY created_at DESC,id DESC LIMIT 1""",
        (digest,_utc(as_of))).fetchone()
    if row is None:
        return None
    raw,checksum,created=row
    if len(raw)>20000:
        raise ValueError('Outcome exceeds read budget')
    record=json.loads(raw)
    if (sha(record)!=checksum or record['score_digest']!=digest or record['schema']!=SCHEMA
            or record['created_at']!=created or record['result']['status'] not in STATES
            or record['result']['servable'] is not False or record['result']['research_only'] is not True
            or record['result']['broker_fills_verified'] is not False):
        raise ValueError('Forward outcome integrity mismatch')
    result=record['result']
    if result['status']=='settled_price_only_proxy':
        net=Decimal(result['net_proxy_return'])
        if not net.is_finite() or result['label_win']!=int(net>0):
            raise ValueError('Forward outcome return mismatch')
    elif result['net_proxy_return'] is not None or result['label_win'] is not None:
        raise ValueError('Blocked outcome cannot have return')
    return dict(record,record_sha256=checksum)


def run_settlement(root,*,execute=False,clock=lambda:datetime.now(timezone.utc)):
    root=root_path(root);now=clock();_utc(now)
    if type(execute) is not bool or now>datetime.now(timezone.utc):
        raise ValueError('Actual observation time required')
    scores=[r for h in (3,5) for r in read_scores(root,horizon=h,as_of=now)]
    report=dict(scope='TWSE2330',mode='execute' if execute else 'dry_run',
        inspected=len(scores),inserted=0,states={},requests=0,mysql_writes=0,fit_calls=0,servable=False)
    calculated=[]
    for score in scores:
        try:
            result=evaluate(root,score,now)
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
            result=dict(status='blocked_data',missing=['invalid_or_unavailable_forward_evidence'],
                net_proxy_return=None,label_win=None,broker_fills_verified=False,research_only=True,servable=False)
        calculated.append((score,result))
        state=result['status']
        report['states'][state]=report['states'].get(state,0)+1
    if not execute or not scores:
        return report
    with closing(sqlite3.connect(checked_path(root,ARCHIVE),timeout=2)) as con,con:
        tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables-{'minute_forward_score','minute_forward_outcome'}:
            raise ValueError('Forward archive is not dedicated')
        con.execute(SQL);con.execute('BEGIN IMMEDIATE')
        for score,result in calculated:
            actual=clock()
            if not now<=actual<=datetime.now(timezone.utc):
                raise ValueError('Settlement clock moved or future time')
            digest=score['record_sha256']
            previous=latest_outcome(con,digest,actual)
            if previous and previous['result']==result:
                continue
            record=dict(schema=SCHEMA,score_digest=digest,created_at=_utc(actual),as_of=_utc(now),
                        previous_digest=previous['record_sha256'] if previous else None,result=result)
            raw=json.dumps(record,sort_keys=True,separators=(',',':'),allow_nan=False)
            con.execute('INSERT INTO minute_forward_outcome(score_digest,created_at,payload,digest) VALUES(?,?,?,?)',
                        (digest,_utc(actual),raw,sha(record)))
            report['inserted']+=1
    return report
