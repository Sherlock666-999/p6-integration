"""Mature immutable entry-research scores on retained original price evidence.

Price-only scenarios, not observed broker fills or total-return cash labels.
No network, ORM, fit, publication, backdated score, or automatic selection.
"""
from collections import Counter,defaultdict
from contextlib import closing
from dataclasses import replace
from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal
import json,math,sqlite3
from statistics import mean

from market.services import research_2330_entry_runtime as runtime
from market.services import research_2330_entry_policy as policy
from market.services import research_2330_adaptive_price as adaptive
from market.services.research_2330_entry_training import (
    CALENDAR,ACTIONS,DAILY_ARCHIVE,private_path,daily_rows,
)
from market.services.research_2330_capital import Composite2330Actions,COMPOSITE_SOURCE
from market.services.research_calendar import ResearchCalendarStore,validate_calendar_supplements
from market.services.research_observed_labels import holding_schedule
from market.services.research_historical_minute_shadow import root_path
from market.services.research_historical_minute_backfill import complete_day
from market.services.research_intraday_lineage import original_minute_receipt_proofs
from market.services.research_forward_costs import validate_review
from market.services.research_2330_entry_cost_renewal import select_renewal,renewal_profiles
from market.services.fugle_minute_permission import SOURCE
from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI,ReturnBar
from market.services.intraday_entry_model import MinuteBar
from market.services.trading_costs import (
    FORWARD_TWSE_TICK_VERSION,compute_roundtrip_net_return,validate_cost_date,ordinary_stock_tick,
)

SCHEMA='2330-entry-forward-outcome-v1'
MINUTE_ARCHIVE='v3-cached-minute-observations.sqlite3'
COST_REVIEW='v3-forward-cost-review-20261123.json'
LIMIT_PER_SLOT=60
LEARNING_NEXT_SESSION_LIMIT=250
UTC_CLOCKS={'next_session':'12:00','10:30':'02:30','11:30':'03:30','12:30':'04:30'}
STATES={'pending_maturity','blocked_data','excluded_holder_action','observed_price_only_proxy'}
PRICE_STATES={'unknown','wait','assumed_not_filled','assumed_fill'}
SQL="""CREATE TABLE IF NOT EXISTS entry_outcome (
    id INTEGER PRIMARY KEY,score_digest TEXT NOT NULL,created_at TEXT NOT NULL,
    payload TEXT NOT NULL,digest TEXT NOT NULL UNIQUE)"""
INDEX="""CREATE INDEX IF NOT EXISTS ix_entry_outcome_score
         ON entry_outcome(score_digest,created_at,id)"""


def empty(status,reason,exit_date=None):
    return dict(status=status,missing=[reason],exit_date=exit_date,
        immediate=None,limit_scenario=dict(status='unknown',net_per_signal=None,assumed_fill=None),
        research_only=True,servable=False,broker_fills_verified=False,tradability_verified=False)


def _schedule(calendars,record,as_of,*,price_session=None):
    signal=datetime.fromisoformat(record['signal_at'])
    next_session=record['slot']=='next_session'
    schedule=holding_schedule(calendars,exchange='TWSE',signal_date=price_session or signal.astimezone(TAIPEI).date(),
        horizon=record['horizon'] if next_session else record['horizon']-1,as_of=as_of)
    if schedule['status']!='available':return None,schedule
    for source in schedule['sources']:validate_calendar_supplements(source,as_of=as_of)
    days=schedule['sessions'][1:] if next_session else schedule['sessions']
    return days,schedule


def _profiles(root,record,days):
    if not date(2026,11,23)<=days[0]<=days[-1]<=date(2026,12,31):
        renewal=select_renewal(root,signal=datetime.fromisoformat(record['signal_at']),
            first=days[0],last=days[-1],expected_sha=record['context']['cost_review_sha256'])
        if renewal is None:raise ValueError('Frozen renewal missing')
        sell,buy=renewal_profiles(renewal,policy.PROFILE)
        for day in days:validate_cost_date(day,sell);validate_cost_date(day,buy)
        return sell,buy,sha(renewal)
    path=private_path(root,COST_REVIEW)
    if not path.is_file() or path.stat().st_size>32000:raise ValueError('Cost review missing')
    review=validate_review(json.loads(path.read_text(encoding='utf-8-sig')))
    signal=datetime.fromisoformat(record['signal_at'])
    if (datetime.fromisoformat(review['reviewed_at'])>signal or
            sha(review)!=record['context']['cost_review_sha256']):
        raise ValueError('Score-time cost review mismatch')
    sell=replace(policy.PROFILE,version='entry-forward-fullfee-5bps-v1',
        valid_from=date(2026,11,23),valid_through=date(2026,12,31),
        tick_rule_version=FORWARD_TWSE_TICK_VERSION,
        source_reference='Reviewed forward TWSE/MOF cost scenario, no actual fill')
    buy=replace(sell,version='entry-forward-limit-zero-slip-v1',slippage_bps=Decimal(0))
    for day in days:validate_cost_date(day,sell);validate_cost_date(day,buy)
    return sell,buy,sha(review)


def _day_minutes(root,day,as_of):
    path=private_path(root,MINUTE_ARCHIVE)
    if not path.is_file():return [],[],None
    rows=ResearchPriceStore(path).as_of(exchange='TWSE',symbol='2330',timeframe='1m',
        source=SOURCE,start_at=datetime.combine(day,time.min,TAIPEI),
        end_at=datetime.combine(day+timedelta(days=1),time.min,TAIPEI),prediction_at=as_of)
    if len(rows)>266:raise ValueError('Entry session exceeds ordinary minute budget')
    if not complete_day(rows):return rows,[],None
    bars=[];seen=set()
    for row in rows:
        row.row();local=row.bar_start_at.astimezone(TAIPEI)
        if (local.date()!=day or local.second or local.microsecond or row.bar_start_at in seen
            or not (time(9)<=local.time()<=time(13,24) or local.time()==time(13,30))
            or row.volume_shares is None or row.volume_shares%1000
            or any(p>Decimal('1000000') or p%ordinary_stock_tick(p) for p in
                   (row.open,row.high,row.low,row.close))):
            raise ValueError('Invalid original completed minute evidence')
        seen.add(row.bar_start_at)
        bars.append(MinuteBar(row.bar_start_at,row.open,row.high,row.low,row.close,row.volume_shares//1000))
    proofs=original_minute_receipt_proofs(dict(prediction_at=_utc(as_of),
        provenance=dict(source=SOURCE,minute_rows=[list(row.row()) for row in rows])),root)
    return rows,bars,sha(proofs)


def _entry_window(record,day):
    if record['slot']=='next_session':
        return datetime.combine(day,time(9),TAIPEI),datetime.combine(day,time(13,25),TAIPEI)
    start=datetime.fromisoformat(record['signal_at'])+timedelta(minutes=1)
    return start,start+timedelta(minutes=30)


def _immediate(record,bars,terminal,start,sell,days):
    # Same entry rule as training, but require actual retained evidence for
    # both possible intraday minutes up to the first positive-volume bar.
    width=1 if record['slot']=='next_session' else 2
    by_time={b.started_at:b for b in bars}
    entry=None
    for offset in range(width):
        bar=by_time.get(start+timedelta(minutes=offset))
        if bar is None:return None
        if bar.volume_lots>0:entry=bar;break
    if entry is None:return None
    if entry.started_at<=datetime.fromisoformat(record['created_at']):
        raise ValueError('Outcome entry must follow actual score creation')
    net=compute_roundtrip_net_return(entry.open,terminal.close,1000,
        entry_date=days[0],exit_date=days[-1],unit='board',
        buy_profile=sell,sell_profile=sell)['net_return']
    return dict(entry_at=_utc(entry.started_at),exit_at=_utc(terminal.started_at),
        entry_price=str(entry.open),exit_price=str(terminal.close),net_proxy_return=str(net),label_win=int(net>0))


def _limit(record,bars,terminal,start,end,daily,days,sell,buy):
    choice=record['output']['limit_scenario']
    unknown=dict(status='unknown',net_per_signal=None,assumed_fill=None)
    if choice['status'] not in {'wait','research_candidate'}:return unknown
    window=policy.window_bars(bars,start,end)
    if window is None:return unknown
    zero=dict(net_per_signal='0',assumed_fill=False,downside_proxy='0',utility='0')
    if choice['status']=='wait':
        if choice['candidate_price'] is not None:raise ValueError('Wait cannot have a selected limit')
        return dict(zero,status='wait')
    limit=Decimal(choice['candidate_price'])
    policy.legal_limit(limit,0)
    filled=next((b for b in window if b.volume_lots>0 and b.low<limit),None)
    if filled is None:return dict(zero,status='assumed_not_filled',limit_price=str(limit))
    if filled.started_at<=datetime.fromisoformat(record['created_at']):
        raise ValueError('Limit penetration precedes actual score')
    net=compute_roundtrip_net_return(limit,terminal.close,1000,
        entry_date=days[0],exit_date=days[-1],unit='board',buy_profile=buy,sell_profile=sell)['net_return']
    v2=choice.get('strategy')=='2330-adaptive-price-policy-v2'
    fallback=False
    if v2:
        post=policy.window_bars(bars,filled.started_at,datetime.combine(days[0],time(13,25),TAIPEI))
        auction=next((b for b in bars if b.started_at.astimezone(TAIPEI).time()==time(13,30)
                      and b.volume_lots>0),None)
        fallback=post is None or auction is None
        low=daily[days[0]].low if fallback else min([b.low for b in post if b.volume_lots>0]+[auction.low])
        low=min([low]+[daily[d].low for d in days[1:]])
    else:low=min(daily[d].low for d in days)
    downside=max(Decimal(0),Decimal(1)-low/limit)
    return dict(status='assumed_fill',assumed_fill=True,limit_price=str(limit),
        penetration_at=_utc(filled.started_at),net_per_signal=str(net),downside_proxy=str(downside),
        utility=str(net-Decimal(str(policy.PENALTY))*downside),whole_day_risk_fallback=fallback)


def _exploratory_record(record):
    """A comparison of the exact saved displayed price, not a changed decision."""
    choice=record['output']['limit_scenario']
    best=choice.get('exploratory_best')
    if (record['slot']!='next_session' or record['context']['status']!='ready'
            or choice['status'] not in {'wait','research_candidate'}
            or choice.get('strategy')!='2330-adaptive-price-policy-v2' or not best):
        return None
    price=str(best['limit_price'])
    policy.legal_limit(Decimal(price),0)
    return dict(record,output=dict(record['output'],limit_scenario=dict(
        choice,status='research_candidate',candidate_price=price)))


def _adaptive_candidate_records(record):
    """Recover all pre-entry prices from one immutable evening score.

    The separately frozen preview and older v1 scores have no candidate
    matrix. Never generate candidate prices retrospectively for those scores.
    """
    choice=record['output']['limit_scenario']
    if (record['slot']!='next_session' or record['context']['status']!='ready'
            or choice.get('strategy')!=adaptive.SCHEMA
            or choice['status'] not in {'wait','research_candidate'}
            or 'candidates' not in choice):
        return {}
    candidates=choice['candidates']
    if not isinstance(candidates,list) or [c['action'] for c in candidates]!=list(adaptive.ACTIONS):
        raise ValueError('Saved adaptive candidate identity mismatch')
    records={}
    for candidate in candidates:
        action=candidate['action']
        price=Decimal(candidate['limit_price'])
        if price!=adaptive.candidate_price(Decimal(record['reference_price']),record['features'],action):
            raise ValueError('Saved adaptive candidate price mismatch')
        records[action]=dict(record,output=dict(record['output'],limit_scenario=dict(
            choice,status='research_candidate',candidate_price=str(price))))
    return records


def evaluate(root,record,as_of,cache=None,*,price_session=None):
    signal=datetime.fromisoformat(record['signal_at'])
    actual=datetime.fromisoformat(record['created_at'])
    if not signal<=actual<=as_of:raise ValueError('Outcome cutoff precedes score')
    planned_exit=record['context'].get('exit_date')
    if record['context']['status']!='ready' or not planned_exit:
        return empty('blocked_data','score_time_context_not_ready',planned_exit)
    if as_of<datetime.combine(date.fromisoformat(planned_exit),time(13,31),TAIPEI):
        return empty('pending_maturity','holding_period_not_mature',planned_exit)
    cal_path=private_path(root,CALENDAR)
    if not cal_path.is_file():return empty('blocked_data','holding_calendar_missing',planned_exit)
    cal=ResearchCalendarStore(cal_path)
    days,original=_schedule(cal,record,signal,price_session=price_session)
    if days is None or days[0].isoformat()!=record['context']['entry_date'] or days[-1].isoformat()!=planned_exit:
        return empty('blocked_data','score_calendar_not_reproducible',planned_exit)
    if sha([original['sources'],[d.isoformat() for d in days]])!=record['context']['calendar_sha256']:
        return empty('blocked_data','score_calendar_hash_mismatch',planned_exit)
    current,schedule=_schedule(cal,record,as_of,price_session=price_session)
    if current!=days:return empty('blocked_data','holding_calendar_changed_requires_review',planned_exit)
    try:sell,buy,cost_hash=_profiles(root,record,days)
    except (OSError,ValueError,KeyError,TypeError):
        return empty('blocked_data','score_cost_review_unavailable_or_changed',planned_exit)
    action_path=private_path(root,ACTIONS)
    if not action_path.is_file():return empty('blocked_data','holder_action_archive_missing',planned_exit)
    actions=Composite2330Actions(action_path).actions_as_of(exchange='TWSE',symbol='2330',
        source=COMPOSITE_SOURCE,starts_on=days[0],ends_on=days[-1],prediction_at=as_of)
    if actions['coverage_status']!='complete':
        return empty('blocked_data','holding_action_coverage_missing',planned_exit)
    if any(a.kind!='issuer_share_count_change' for a in actions['actions']):
        return empty('excluded_holder_action','price_only_target_excludes_holder_actions',planned_exit)
    # Reproduce the input using its original cutoff. Revoked original receipts
    # or changed source provenance cannot support an accepted outcome.
    cache={} if cache is None else cache
    key=('input',record['signal_at'],price_session)
    if key not in cache:
        cache[key]=runtime.live_input(root,record['slot'],signal,price_session=price_session) if price_session else runtime.live_input(root,record['slot'],signal)
    payload=cache[key]
    if payload['status']!='ready' or payload['input_sha256']!=record['input_sha256']:
        return empty('blocked_data','score_input_no_longer_verifiable',planned_exit)
    daily_key=('daily',tuple(days))
    if daily_key not in cache:cache[daily_key]=daily_rows(root,days,as_of)
    daily=cache[daily_key]
    if set(daily)!=set(days):
        return empty('blocked_data','holding_official_daily_missing',planned_exit)
    for day,row in daily.items():
        if row.volume_shares is None or row.volume_shares<=0:
            return empty('blocked_data','holding_official_daily_volume_missing',planned_exit)
        ReturnBar('TWSE','2330',day,row.open,row.high,row.low,row.close,row.volume_shares,
            row.available_at,row.source,row.revision).validate()
    endpoints={}
    for day in (days[0],days[-1]):
        key=('minute',day)
        if key not in cache:
            try:cache[key]=_day_minutes(root,day,as_of)
            except (OSError,ValueError,KeyError,TypeError):cache[key]=([],[],None)
        endpoints[day]=cache[key]
        if not endpoints[day][1]:
            return empty('blocked_data','original_completed_minute_receipts_missing_or_invalid',planned_exit)
    entry_bars=endpoints[days[0]][1];exit_bars=endpoints[days[-1]][1]
    for day,bars in ((days[0],entry_bars),(days[-1],exit_bars)):
        first=next(b for b in bars if b.volume_lots>0)
        last=next(b for b in reversed(bars) if b.volume_lots>0)
        if first.open!=daily[day].open or last.close!=daily[day].close:
            return empty('blocked_data','minute_daily_endpoint_conflict',planned_exit)
    terminal=next(b for b in exit_bars if b.started_at.astimezone(TAIPEI).time()==time(13,30) and b.volume_lots>0)
    start,end=_entry_window(record,days[0])
    immediate=_immediate(record,entry_bars,terminal,start,sell,days)
    if immediate is None:return empty('blocked_data','immediate_entry_minute_missing',planned_exit)
    limit=_limit(record,entry_bars,terminal,start,end,daily,days,sell,buy)
    evidence=dict(score_input_sha256=record['input_sha256'],calendar_sha256=sha(schedule['sources']),
        holding_dates=[d.isoformat() for d in days],daily_rows_sha256=sha([list(daily[d].row()) for d in days]),
        endpoint_minutes=[dict(date=d.isoformat(),rows_sha256=sha([list(r.row()) for r in endpoints[d][0]]),
                               original_receipts_sha256=endpoints[d][2]) for d in (days[0],days[-1])],
        action_coverage_sha256=actions['coverage_sha256'],action_rows_sha256=sha([list(a.row()) for a in actions['actions']]),
        cost_review_sha256=cost_hash,cost_profile=sell.version,limit_buy_profile=buy.version)
    result=dict(status='observed_price_only_proxy',missing=[] if limit['status']!='unknown' else ['limit_entry_window_incomplete'],
        exit_date=planned_exit,immediate=immediate,limit_scenario=limit,
        evidence=evidence,evidence_sha256=sha(evidence),
        research_only=True,servable=False,broker_fills_verified=False,tradability_verified=False)
    exploratory=_exploratory_record(record)
    if exploratory is not None:
        result['exploratory_limit_scenario']=_limit(exploratory,entry_bars,terminal,start,end,daily,days,sell,buy)
    candidates=_adaptive_candidate_records(record)
    if candidates:
        result['adaptive_candidate_outcomes']={
            action:_limit(candidate,entry_bars,terminal,start,end,daily,days,sell,buy)
            for action,candidate in candidates.items()}
    return result


def _validate_result(result,score):
    if (result['status'] not in STATES or result['research_only'] is not True
        or any(result[k] is not False for k in ('servable','broker_fills_verified','tradability_verified'))):
        raise ValueError('Invalid entry outcome state')
    if result['exit_date']!=score['context'].get('exit_date'):
        raise ValueError('Outcome changed the original holding target')
    immediate=result['immediate'];limit=result['limit_scenario']
    if limit['status'] not in PRICE_STATES:raise ValueError('Invalid limit scenario state')
    if result['status']!='observed_price_only_proxy':
        if immediate is not None or limit['status']!='unknown':raise ValueError('Blocked outcome has realized values')
    else:
        if sha(result['evidence'])!=result['evidence_sha256'] or result['evidence']['score_input_sha256']!=score['input_sha256']:
            raise ValueError('Entry outcome source binding mismatch')
        net=Decimal(immediate['net_proxy_return'])
        entry=datetime.fromisoformat(immediate['entry_at']);exit=datetime.fromisoformat(immediate['exit_at'])
        day=date.fromisoformat(score['context']['entry_date'])
        start,end=_entry_window(score,day)
        entry_end=start+timedelta(minutes=1 if score['slot']=='next_session' else 2)
        if (not net.is_finite() or immediate['label_win']!=int(net>0)
            or not datetime.fromisoformat(score['created_at'])<entry<exit
            or not start<=entry<entry_end or entry.astimezone(TAIPEI).date()!=day
            or exit.astimezone(TAIPEI).date().isoformat()!=result['exit_date']
            or exit.astimezone(TAIPEI).time()!=time(13,30)):
            raise ValueError('Immediate outcome inconsistent')
        for key in ('entry_price','exit_price'):policy.legal_limit(Decimal(immediate[key]),0)
    if limit['status']=='unknown':
        if limit['net_per_signal'] is not None or limit['assumed_fill'] is not None:
            raise ValueError('Unknown is not an unfilled order')
    else:
        net=Decimal(limit['net_per_signal'])
        if not net.is_finite() or limit['assumed_fill'] is not (limit['status']=='assumed_fill'):
            raise ValueError('Invalid limit result')
        if limit['status']!='assumed_fill' and net!=0:raise ValueError('Nontrade has nonzero return')
        choice=score['output']['limit_scenario']
        if (limit['status']=='wait' and choice['status']!='wait'
            or limit['status']!='wait' and (choice['status']!='research_candidate'
                or Decimal(limit['limit_price'])!=Decimal(choice['candidate_price']))):
            raise ValueError('Outcome does not match the frozen price decision')
        if limit['status']=='assumed_fill':
            penetration=datetime.fromisoformat(limit['penetration_at'])
            start,end=_entry_window(score,date.fromisoformat(score['context']['entry_date']))
            if not start<=penetration<end or penetration<=datetime.fromisoformat(score['created_at']):
                raise ValueError('Invalid assumed fill timing')
    # Older immutable outcomes need no migration. Every new research
    # comparison binds to its own frozen candidate and holding window.
    extra=('exploratory_limit_scenario','adaptive_candidate_outcomes')
    def validate_scenario(value, candidate):
        scenario={k:v for k,v in result.items() if k not in extra}
        scenario['limit_scenario']=value
        _validate_result(scenario,candidate)
    if 'exploratory_limit_scenario' in result:
        exploratory=_exploratory_record(score)
        if exploratory is None or result['status']!='observed_price_only_proxy':
            raise ValueError('Unexpected exploratory outcome')
        validate_scenario(result['exploratory_limit_scenario'],exploratory)
    if 'adaptive_candidate_outcomes' in result:
        matrix=result['adaptive_candidate_outcomes']
        candidates=_adaptive_candidate_records(score)
        if (result['status']!='observed_price_only_proxy' or not candidates
                or not isinstance(matrix,dict) or set(matrix)!=set(candidates)):
            raise ValueError('Unexpected adaptive candidate outcome matrix')
        for action,candidate in candidates.items():
            validate_scenario(matrix[action],candidate)
    return result


def latest_outcome(con,score,digest,as_of):
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='entry_outcome'").fetchone():
        return None
    row=con.execute("""SELECT SUBSTR(payload,1,30001),digest,created_at FROM entry_outcome
        WHERE score_digest=? AND created_at<=? ORDER BY created_at DESC,id DESC LIMIT 1""",
        (digest,_utc(as_of))).fetchone()
    if row is None:return None
    raw,checksum,created=row
    if len(raw)>30000:raise ValueError('Entry outcome exceeds payload budget')
    item=json.loads(raw)
    if (sha(item)!=checksum or item['schema']!=SCHEMA or item['score_digest']!=digest
        or item['created_at']!=created or not datetime.fromisoformat(score['created_at'])<=datetime.fromisoformat(item['as_of'])<=datetime.fromisoformat(created)<=as_of):
        raise ValueError('Entry outcome identity mismatch')
    result=_validate_result(item['result'],score)
    if result['immediate'] is not None and datetime.fromisoformat(result['immediate']['exit_at'])+timedelta(minutes=1)>datetime.fromisoformat(item['as_of']):
        raise ValueError('Outcome cannot precede closing auction completion')
    return dict(item,record_sha256=checksum)


def next_session_learning_scores(con, *, horizon, as_of):
    """Same bounded chronological window for learning and reconciliation.

    Keep older scores untouched and report their omission. Never silently
    split two versions of the same signal at the rolling window boundary.
    """
    cutoff=_utc(as_of)
    rows=con.execute(runtime.SELECT+" WHERE horizon=? AND created_at<=? AND SUBSTR(signal_at,12,5)='12:00'"
        " ORDER BY signal_at DESC,version LIMIT ?",(horizon,cutoff,LEARNING_NEXT_SESSION_LIMIT+1)).fetchall()
    if len(rows)>LEARNING_NEXT_SESSION_LIMIT and rows[-1][0]==rows[-2][0]:
        raise ValueError('Multiple versions at learning cohort boundary require review')
    count=con.execute("SELECT COUNT(*) FROM entry_score WHERE horizon=? AND created_at<=? AND SUBSTR(signal_at,12,5)='12:00'",
        (horizon,cutoff)).fetchone()[0]
    return rows[:LEARNING_NEXT_SESSION_LIMIT],max(0,count-LEARNING_NEXT_SESSION_LIMIT)


def bounded_scores(con,runs,*,horizon,as_of,reconcile_learning=False):
    # Independent slot budgets allow 30+ distinct dates even when all four
    # slots run every day. The public display may still show only 100 scores.
    items=[]
    cutoff=_utc(as_of)
    count=con.execute('SELECT COUNT(*) FROM entry_score WHERE horizon=? AND created_at<=?',
        (horizon,cutoff)).fetchone()[0]
    for slot,clock_text in UTC_CLOCKS.items():
        if reconcile_learning and slot=='next_session':
            rows,_=next_session_learning_scores(con,horizon=horizon,as_of=as_of)
        else:
            rows=con.execute(runtime.SELECT+" WHERE horizon=? AND created_at<=? AND SUBSTR(signal_at,12,5)=? "
                "ORDER BY signal_at DESC,version LIMIT ?",(horizon,cutoff,clock_text,LIMIT_PER_SLOT)).fetchall()
        for row in rows:
            record=runtime.read_record(row,runs)
            if record['slot']!=slot:raise ValueError('Entry score slot index mismatch')
            items.append((record,row[-1]))
    items.sort(key=lambda item:(item[0]['signal_at'],item[0]['version']),reverse=True)
    return items,max(0,count-len(items))


def effective_outcome_state(result):
    """An unknown limit scenario leaves a matured price outcome incomplete."""
    if result['status']=='observed_price_only_proxy' and (
            result['limit_scenario']['status']=='unknown'
            or result.get('exploratory_limit_scenario',{}).get('status')=='unknown'
            or any(value['status']=='unknown' for value in result.get('adaptive_candidate_outcomes',{}).values())):
        return 'blocked_data'
    return result['status']


def run_settlement(root,*,execute=False,reconcile_learning=False,clock=lambda:datetime.now(timezone.utc)):
    root=root_path(root);now=clock();_utc(now)
    if type(execute) is not bool or type(reconcile_learning) is not bool or now>datetime.now(timezone.utc):raise ValueError('Actual settlement clock required')
    report=dict(schema=SCHEMA,scope='TWSE2330',mode='execute' if execute else 'dry_run',
        status='no_forward_scores',inspected=0,inserted=0,states={},limit_states={},outcome_states_by_horizon={},
        business_status='no_forward_scores',settlement_complete=False,
        omitted_older_scores=0,limit_per_slot=LIMIT_PER_SLOT,
        next_session_limit=LEARNING_NEXT_SESSION_LIMIT if reconcile_learning else LIMIT_PER_SLOT,
        learning_reconciliation=reconcile_learning,requests=0,mysql_writes=0,fit_calls=0,
        research_only=True,servable=False,automatic_selection=False)
    path=private_path(root,runtime.ARCHIVE)
    if not path.is_file():return report
    runs=runtime.model_runs(root,now);items=[]
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as con:
        for h in (3,5):
            rows,omitted=bounded_scores(con,runs,horizon=h,as_of=now,reconcile_learning=reconcile_learning)
            items.extend(rows);report['omitted_older_scores']+=omitted
    if not items:return report
    calculated=[];cache={}
    for record,digest in items:
        try:result=evaluate(root,record,now,cache)
        except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,ArithmeticError):
            result=empty('blocked_data','invalid_or_unavailable_entry_outcome_evidence',record['context'].get('exit_date'))
        _validate_result(result,record)
        calculated.append((record,digest,result))
    report.update(status='evaluated_research_only',inspected=len(items),
        states=dict(Counter(result['status'] for _,_,result in calculated)),
        limit_states=dict(Counter(result['limit_scenario']['status'] for _,_,result in calculated)))
    # A completed evaluation can contain pending or blocked outcomes. Do not
    # conflate the worker's exit status with a fully settled research batch.
    effective=Counter()
    by_horizon=defaultdict(Counter)
    for record,_,result in calculated:
        state=effective_outcome_state(result)
        effective[state]+=1
        by_horizon[str(record['horizon'])][state]+=1
    report['outcome_states_by_horizon']={h:dict(counts) for h,counts in by_horizon.items()}
    report['settlement_complete']=set(effective)<={'observed_price_only_proxy','excluded_holder_action'} and not report['omitted_older_scores']
    report['business_status']=next(iter(effective)) if len(effective)==1 else 'partial'
    if report['omitted_older_scores']:report['business_status']='partial_bounded_coverage'
    if not execute:return report
    with closing(sqlite3.connect(path,timeout=2)) as con,con:
        tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables-{'entry_score','entry_outcome'} or 'entry_score' not in tables:
            raise ValueError('Dedicated entry archive required')
        con.execute(SQL);con.execute(INDEX);con.execute('BEGIN IMMEDIATE')
        for record,digest,result in calculated:
            actual=clock();_utc(actual)
            if not now<=actual<=datetime.now(timezone.utc):raise ValueError('Invalid settlement commit clock')
            previous=latest_outcome(con,record,digest,actual)
            # A slower earlier-cutoff evaluator must not supersede a newer one.
            if previous and (datetime.fromisoformat(previous['as_of'])>now or previous['result']==result):
                continue
            item=dict(schema=SCHEMA,score_digest=digest,as_of=_utc(now),created_at=_utc(actual),
                previous_digest=previous['record_sha256'] if previous else None,result=result)
            raw=json.dumps(item,sort_keys=True,separators=(',',':'),allow_nan=False)
            con.execute('INSERT INTO entry_outcome(score_digest,created_at,payload,digest) VALUES(?,?,?,?)',
                (digest,_utc(actual),raw,sha(item)))
            report['inserted']+=1
    return report


def comparison(records,runs):
    """Matched observation-only diagnostics, no winner publication.

    Each version/horizon/slot has one possible signal per trading day. Do not
    mix horizons, price-only targets, historical rows or dependent intraday slots.
    """
    groups=defaultdict(list)
    for record,outcome in records:groups[(record['horizon'],record['version'],record['slot'])].append((record,outcome))
    reports=[]
    for (h,version,slot),items in sorted(groups.items()):
        mature=[(r,o['result']) for r,o in items if o and o['result']['status']=='observed_price_only_proxy']
        run=runs[(h,version)]['report']
        models={'daily_next_open':run['next_session_model']} if slot=='next_session' else run['intraday_models']
        metrics={}
        for family,model in models.items():
            values=[(r['output']['immediate_entry_scores'][family],o['immediate']) for r,o in mature]
            if not values:continue
            y=[v['label_win'] for _,v in values];actual=[float(v['net_proxy_return']) for _,v in values]
            p=[v['raw_probability'] for v,_ in values];net=[v['net_return_score'] for v,_ in values]
            def brier(probs):return mean((a-b)**2 for a,b in zip(probs,y))
            def logloss(probs):return -mean(b*math.log(max(a,1e-12))+(1-b)*math.log(max(1-a,1e-12)) for a,b in zip(probs,y))
            def rmse(predicted):return math.sqrt(mean((a-b)**2 for a,b in zip(predicted,actual)))
            prior=[model['baseline_probability']]*len(values)
            baseline=[model['baseline_return']]*len(values)
            metrics[family]=dict(rows=len(values),brier=brier(p),baseline_brier=brier(prior),
                logloss=logloss(p),baseline_logloss=logloss(prior),
                rmse=rmse(net),baseline_rmse=rmse(baseline),
                accuracy=mean(int((a>=.5)==bool(b)) for a,b in zip(p,y)))
        dates=len({datetime.fromisoformat(r['signal_at']).astimezone(TAIPEI).date() for r,_ in mature})
        labels={o['immediate']['label_win'] for _,o in mature}
        adequate=dates>=30 and len(labels)==2
        rank=sorted(metrics,key=lambda f:(metrics[f]['brier'],metrics[f]['logloss'],f)) if adequate else []
        price=[o['limit_scenario'] for _,o in mature if o['limit_scenario']['status']!='unknown']
        fills=[o for o in price if o['status']=='assumed_fill']
        exploratory=[o['exploratory_limit_scenario'] for _,o in mature
                     if 'exploratory_limit_scenario' in o and o['exploratory_limit_scenario']['status']!='unknown']
        exploratory_fills=[o for o in exploratory if o['status']=='assumed_fill']
        matrices=[o['adaptive_candidate_outcomes'] for _,o in mature
                  if 'adaptive_candidate_outcomes' in o]
        complete=[m for m in matrices if set(m)==set(adaptive.ACTIONS)
                  and all(v['status'] in {'assumed_fill','assumed_not_filled'} for v in m.values())]
        learning=dict(candidate_outcome_dates=len(complete),matrix_dates=len(matrices),
            minimum_training_dates=adaptive.MIN_DATES,minimum_candidate_fills=adaptive.MIN_FILLS,
            candidate_assumed_fills={a:sum(m[a]['status']=='assumed_fill' for m in complete)
                                     for a in adaptive.ACTIONS},
            status='minimum_count_met_split_validation_required' if len(complete)>=adaptive.MIN_DATES
                   else 'accumulating_mature_candidate_outcomes',
            fit_calls=0,automatic_selection=False)
        reports.append(dict(horizon=h,version=version,slot=slot,signals=len(items),observed_dates=dates,
            outcome_states=dict(Counter(o['result']['status'] if o else 'not_evaluated' for _,o in items)),
            matched_families=metrics,descriptive_probability_ranking=rank,
            minimum_comparison_dates=30,comparison_ready=adequate,
            price_policy=dict(complete_signals=len(price),unknown_or_pending=len(items)-len(price),
                waits=sum(o['status']=='wait' for o in price),assumed_fills=len(fills),
                mean_net_per_signal=mean(float(o['net_per_signal']) for o in price) if price else None,
                positive_if_assumed_filled=mean(float(o['net_per_signal'])>0 for o in fills) if fills else None),
            exploratory_price_policy=dict(complete_signals=len(exploratory),
                candidate_signals=sum(_exploratory_record(r) is not None for r,_ in items),
                assumed_fills=len(exploratory_fills),
                mean_net_per_candidate=mean(float(o['net_per_signal']) for o in exploratory) if exploratory else None,
                positive_if_assumed_filled=mean(float(o['net_per_signal'])>0 for o in exploratory_fills) if exploratory_fills else None,
                probability_calibrated=False),
            adaptive_learning_inputs=learning,
            automatic_selection=False,predictive_edge_verified=False,broker_fills_verified=False,
            research_only=True,servable=False))
    return reports
