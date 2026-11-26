"""Fixed-cohort prospective family review for the isolated 2330 entry models.

No publication, automatic serving switch, fitting, or price-policy promotion.
Research preferences are audit decisions only, not an executable signal.
"""
from contextlib import closing
from datetime import date,datetime,time,timedelta,timezone
import json,math,os,random,sqlite3
from statistics import mean
from pathlib import Path

from market.services import research_2330_entry_runtime as runtime
from market.services import research_2330_entry_policy as policy
from market.services import research_2330_entry_settlement as settlement
from market.services.research_2330_entry_training import CALENDAR,private_path
from market.services.research_calendar import ResearchCalendarStore,validate_calendar_supplements
from market.services.research_historical_minute_shadow import root_path
from market.services.research_price_store import _utc
from market.services.research_shadow_models import sha,check_sha
from market.services.research_total_return import TAIPEI

SCHEMA='2330-entry-fixed-forward-governance-v1'
LEDGER='v3-2330-entry-governance.sqlite3'
CONFIG='v3-entry-research-task.json'
N=60
MIN_COVERAGE=.90
MIN_CLASS=10
BLOCK=10
DRAWS=10000
# 2 horizons x [daily (2 comparisons) + 3 intraday slots x
# 3 families x (baseline + two rivals) x 2 endpoints]. Fixed in advance.
TESTS=112
TAIL=.05/TESTS
COST_END=date(2026,12,31)
ZERO='0'*64
STATES={'awaiting_observations','awaiting_maturity','blocked_evidence',
        'research_preference_review','no_research_preference','review_window_expired'}
SQL="""CREATE TABLE IF NOT EXISTS entry_review (
    id INTEGER PRIMARY KEY,horizon INTEGER NOT NULL,version TEXT NOT NULL,slot TEXT NOT NULL,
    created_at TEXT NOT NULL,payload TEXT NOT NULL,digest TEXT NOT NULL UNIQUE)"""
INDEX="""CREATE INDEX IF NOT EXISTS ix_entry_review
         ON entry_review(horizon,version,slot,id)"""


def recipe():
    return dict(schema=SCHEMA,cohort_dates=N,minimum_coverage=MIN_COVERAGE,
        minimum_positive_and_negative=MIN_CLASS,block_sessions=BLOCK,draws=DRAWS,
        fixed_comparison_count=TESTS,one_sided_tail=TAIL,seed=20261126,
        cohort_policy='first_60_official_signal_sessions_from_first_saved_signal',
        cost_review_through=COST_END.isoformat(),automatic_selection=False)


def _path(root,name):
    path=private_path(root,name)
    if path.is_file() and path.stat().st_size>100_000_000:
        raise ValueError('Research review archive exceeds size budget')
    return path


def configured_versions(root):
    path=_path(root,CONFIG)
    if not path.is_file():return None
    if path.stat().st_size>4096:raise ValueError('Pin config exceeds size budget')
    cfg=json.loads(path.read_text(encoding='utf-8-sig'))
    if (set(cfg)!={'schema','project','python','python_sha256','version3','version5','servable'}
        or cfg['schema']!='2330-entry-research-task-v1' or cfg['servable'] is not False
        or Path(cfg['project']).resolve()!=root.parent
        or not isinstance(cfg['python'],str) or not cfg['python']):
        raise ValueError('Invalid isolated entry pin configuration')
    check_sha(cfg['python_sha256'].lower())
    versions={3:cfg['version3'],5:cfg['version5']}
    for v in versions.values():check_sha(v)
    return versions


def block_interval(values):
    """Paired error benefit on fixed calendar positions; missing stays missing.

    Moving blocks retain adjacent-session dependence. Only complete paired
    dates count in each sampled mean. This is approximate with few blocks.
    """
    if len(values)!=N or sum(v is not None for v in values)<math.ceil(N*MIN_COVERAGE):
        raise ValueError('Insufficient fixed-cohort paired values')
    valid=[v for v in values if v is not None]
    if any(not math.isfinite(v) for v in valid):raise ValueError('Nonfinite paired benefit')
    blocks=[]
    for i in range(N-BLOCK+1):
        sample=[v for v in values[i:i+BLOCK] if v is not None]
        blocks.append((sum(sample),len(sample)))
    rng=random.Random(20261126);draws=[]
    for _ in range(DRAWS):
        total=count=0
        for _ in range(N//BLOCK):
            subtotal,n=blocks[rng.randrange(len(blocks))]
            total+=subtotal;count+=n
        if count:draws.append(total/count)
    if len(draws)<DRAWS*.99:raise ValueError('Insufficient bootstrap draws')
    draws.sort()
    def q(p):return draws[int(p*(len(draws)-1))]
    return dict(paired_dates=len(valid),mean_benefit=mean(valid),
        interval_95=[q(.025),q(.975)],familywise_lower_bound=q(TAIL),
        approximate_blocks=N//BLOCK,positive_lower_bound=q(TAIL)>0)


def _loss(p,y):
    if not 0<=p<=1 or not math.isfinite(p) or y not in (0,1):
        raise ValueError('Invalid prospective prediction')
    return -(y*math.log(max(p,1e-12))+(1-y)*math.log(max(1-p,1e-12)))


def review_complete(cohort,models):
    """One fixed cohort, two endpoints. Never optimize using its outcomes."""
    if len(cohort)!=N or len(models) not in (1,3):
        raise ValueError('Fixed complete governance cohort required')
    labels=[v['label_win'] for v in cohort if v is not None]
    n=len(labels);pos=sum(labels);neg=n-pos
    result=dict(observed_dates=n,coverage=n/N,positive_labels=pos,negative_labels=neg,
        probability_preference=None,return_preference=None,metrics={},paired={},reasons=[])
    if n<math.ceil(N*MIN_COVERAGE):result['reasons'].append('fixed_cohort_coverage_below_90pct')
    if min(pos,neg)<MIN_CLASS:result['reasons'].append('fewer_than_10_labels_in_a_class')
    if result['reasons']:return result
    losses={};baselines={}
    for family,model in models.items():
        losses[family]=[];baselines[family]=[]
        for row in cohort:
            if row is None:
                losses[family].append(None);baselines[family].append(None);continue
            y=row['label_win'];net=row['net'];prediction=row['scores'][family]
            p=prediction['raw_probability'];estimate=prediction['net_return_score']
            prior=model['baseline_probability'];base=model['baseline_return']
            if any(not math.isfinite(v) for v in (net,estimate,base)):
                raise ValueError('Nonfinite prospective return')
            losses[family].append(((p-y)**2,_loss(p,y),(estimate-net)**2))
            baselines[family].append(((prior-y)**2,_loss(prior,y),(base-net)**2))
        a=[v for v in losses[family] if v is not None]
        b=[v for v in baselines[family] if v is not None]
        result['metrics'][family]=dict(brier=mean(v[0] for v in a),baseline_brier=mean(v[0] for v in b),
            logloss=mean(v[1] for v in a),baseline_logloss=mean(v[1] for v in b),
            rmse=math.sqrt(mean(v[2] for v in a)),baseline_rmse=math.sqrt(mean(v[2] for v in b)))
    for family in models:
        rivals={'training_baseline':baselines[family],**{k:v for k,v in losses.items() if k!=family}}
        comparisons={}
        for rival,values in rivals.items():
            own=losses[family]
            def diff(i):
                return [None if v is None else w[i]-v[i] for v,w in zip(own,values)]
            comparisons[rival]=dict(brier=block_interval(diff(0)),squared_return_error=block_interval(diff(2)),
                mean_logloss_benefit=mean(v for v in diff(1) if v is not None))
        result['paired'][family]=comparisons
        if all(v['brier']['positive_lower_bound'] and v['mean_logloss_benefit']>=0 for v in comparisons.values()):
            if result['probability_preference'] is not None:raise ValueError('Ambiguous probability preference')
            result['probability_preference']=family
        if all(v['squared_return_error']['positive_lower_bound'] for v in comparisons.values()):
            if result['return_preference'] is not None:raise ValueError('Ambiguous return preference')
            result['return_preference']=family
    if result['probability_preference'] is None:result['reasons'].append('no_robust_probability_benefit')
    if result['return_preference'] is None:result['reasons'].append('no_robust_return_benefit')
    return result


def _rows(con,runs,*,horizon,version,slot,as_of,first,last):
    rows=con.execute(runtime.SELECT+" WHERE horizon=? AND version=? AND created_at<=? "
        "AND SUBSTR(signal_at,12,5)=? AND signal_at>=? AND signal_at<=? ORDER BY signal_at LIMIT 61",
        (horizon,version,_utc(as_of),settlement.UTC_CLOCKS[slot],_utc(first),_utc(last))).fetchall()
    if len(rows)>N:raise ValueError('Unexpected duplicate cohort observations')
    result={}
    for raw in rows:
        score=runtime.read_record(raw,runs)
        day=datetime.fromisoformat(score['signal_at']).astimezone(TAIPEI).date()
        if day in result or score['slot']!=slot:raise ValueError('Duplicate signal day or invalid slot')
        result[day]=(score,raw[-1])
    return result


def _first(con,runs,horizon,version,slot,as_of):
    row=con.execute(runtime.SELECT+" WHERE horizon=? AND version=? AND created_at<=? "
        "AND SUBSTR(signal_at,12,5)=? ORDER BY signal_at LIMIT 1",
        (horizon,version,_utc(as_of),settlement.UTC_CLOCKS[slot])).fetchone()
    if row is None:return None
    return datetime.fromisoformat(runtime.read_record(row,runs)['signal_at']).astimezone(TAIPEI).date()


def stub(horizon,version,slot,first=None):
    return dict(horizon=horizon,version=version,slot=slot,recipe=recipe(),status='awaiting_observations',
        cohort_start=first.isoformat() if first else None,cohort_dates=[],mature_scheduled_dates=0,
        observed_dates=0,probability_preference=None,return_preference=None,metrics={},paired={},reasons=[],
        source_evidence_sha256=None,research_only=True,servable=False,automatic_selection=False,
        predictive_edge_verified=False,broker_fills_verified=False)


def audit_slot(root,con,runs,horizon,version,slot,as_of,cache,anchor=None):
    first=_first(con,runs,horizon,version,slot,as_of)
    report=stub(horizon,version,slot,first)
    if anchor and report['cohort_start']!=anchor:
        return dict(report,cohort_start=anchor,status='blocked_evidence',reasons=['fixed_cohort_anchor_changed'])
    if first is None:return report
    path=_path(root,CALENDAR)
    if not path.is_file():return dict(report,status='blocked_evidence',reasons=['official_calendar_missing'])
    local=as_of.astimezone(TAIPEI)
    calendar=ResearchCalendarStore(path).sessions_as_of(exchange='TWSE',since=first,
        until=min(local.date(),first+timedelta(days=180)),prediction_at=as_of)
    if calendar['status']!='available':
        return dict(report,status='blocked_evidence',reasons=['fixed_cohort_calendar_missing'])
    for source in calendar['sources']:validate_calendar_supplements(source,as_of=as_of)
    days=calendar['sessions']
    if not days or days[0]!=first:
        return dict(report,status='blocked_evidence',reasons=['first_score_not_in_official_calendar'])
    offset=horizon if slot=='next_session' else horizon-1
    dates=days[:N]
    mature=[d for i,d in enumerate(dates) if i+offset<len(days)
        and as_of>=datetime.combine(days[i+offset],time(13,31),TAIPEI)]
    report.update(cohort_dates=[d.isoformat() for d in dates],mature_scheduled_dates=len(mature))
    if first<=COST_END:
        available=ResearchCalendarStore(path).sessions_as_of(exchange='TWSE',since=first,until=COST_END,prediction_at=as_of)
        if available['status']=='available':
            for source in available['sources']:validate_calendar_supplements(source,as_of=as_of)
            report['maximum_mature_dates_in_current_cost_window']=max(0,len(available['sessions'])-offset)
    # The original forward cost review is fixed. Do not extrapolate it or
    # pretend its validity can support a new cohort after the reviewed window.
    if local.date()>COST_END:
        return dict(report,status='review_window_expired',reasons=['new_forward_cost_review_and_contract_required'])
    if len(mature)<N:
        reasons=['fixed_60_date_cohort_not_mature']
        if report.get('maximum_mature_dates_in_current_cost_window',N)<N:
            reasons.append('current_cost_review_cannot_cover_fixed_cohort')
        return dict(report,status='awaiting_maturity',reasons=reasons)
    rows=_rows(con,runs,horizon=horizon,version=version,slot=slot,as_of=as_of,
        first=datetime.combine(dates[0],time.min,TAIPEI),
        last=datetime.combine(dates[-1],time.max,TAIPEI))
    if set(rows)-set(dates):raise ValueError('Score outside fixed official cohort')
    paired=[];evidence=[]
    for day in dates:
        item=rows.get(day)
        if item is None:
            paired.append(None);evidence.append([day.isoformat(),None,None,'missing_score']);continue
        score,digest=item
        outcome=settlement.latest_outcome(con,score,digest,as_of)
        if outcome is None or outcome['result']['status']!='observed_price_only_proxy':
            paired.append(None)
            evidence.append([day.isoformat(),digest,outcome['record_sha256'] if outcome else None,'unsettled']);continue
        # A previously settled score is not enough: independently replay the
        # current retained evidence, including receipt withdrawal checks.
        try:current=settlement.evaluate(root,score,as_of,cache)
        except (OSError,ValueError,KeyError,TypeError,sqlite3.Error,ArithmeticError):current=None
        if current!=outcome['result']:
            paired.append(None);evidence.append([day.isoformat(),digest,outcome['record_sha256'],'evidence_changed']);continue
        value=current['immediate']
        paired.append(dict(label_win=value['label_win'],net=float(value['net_proxy_return']),
                           scores=score['output']['immediate_entry_scores']))
        evidence.append([day.isoformat(),digest,outcome['record_sha256'],'verified'])
    report['source_evidence_sha256']=sha([calendar['sources'],evidence])
    artifact=runs[(horizon,version)]['report']
    models={'daily_next_open':artifact['next_session_model']} if slot=='next_session' else artifact['intraday_models']
    result=review_complete(paired,models)
    report.update(result)
    if result['observed_dates']<math.ceil(N*MIN_COVERAGE) or min(result['positive_labels'],result['negative_labels'])<MIN_CLASS:
        report['status']='blocked_evidence'
    elif result['probability_preference'] or result['return_preference']:
        report['status']='research_preference_review'
    else:report['status']='no_research_preference'
    return report


def _latest(con,horizon,version,slot,as_of):
    row=con.execute("""SELECT SUBSTR(payload,1,100001),digest,created_at FROM entry_review
        WHERE horizon=? AND version=? AND slot=? AND created_at<=? ORDER BY id DESC LIMIT 1""",
        (horizon,version,slot,_utc(as_of))).fetchone()
    if row is None:return None
    raw,digest,created=row
    if len(raw)>100000:raise ValueError('Review payload budget exceeded')
    item=json.loads(raw)
    result=item['review']
    if (sha(item)!=digest or item['schema']!=SCHEMA or item['created_at']!=created
        or (result['horizon'],result['version'],result['slot'])!=(horizon,version,slot)
        or result['status'] not in STATES or result['servable'] is not False
        or result['automatic_selection'] is not False or result['research_only'] is not True):
        raise ValueError('Review record integrity mismatch')
    return dict(item,record_sha256=digest)


def persist(root,reviews,*,as_of,clock):
    if not reviews:return 0
    path=_path(root,LEDGER)
    # Do not allow a hard link to another private archive.
    if path.exists():
        for other in root.glob('*.sqlite3'):
            if other!=path and os.path.samefile(path,other):
                raise ValueError('Governance ledger aliases another archive')
    inserted=0
    with closing(sqlite3.connect(path,timeout=2)) as con,con:
        tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables-{'entry_review'}:raise ValueError('Dedicated review ledger required')
        con.execute(SQL);con.execute(INDEX);con.execute('BEGIN IMMEDIATE')
        for review in reviews:
            created=clock();_utc(created)
            if not as_of<=created<=datetime.now(timezone.utc):raise ValueError('Review clock moved')
            previous=_latest(con,review['horizon'],review['version'],review['slot'],created)
            if previous and (datetime.fromisoformat(previous['as_of'])>as_of or previous['review']==review):continue
            old=previous['review'] if previous else {}
            if old.get('cohort_start') and review['cohort_start']!=old['cohort_start']:
                raise ValueError('Fixed review anchor changed during commit')
            transitions={}
            for endpoint in ('probability','return'):
                prior=old.get(endpoint+'_preference');new=review[endpoint+'_preference']
                transitions[endpoint]=('retain_research_preference' if new and prior==new
                    else 'replace_research_preference' if prior and new
                    else 'propose_research_preference' if new
                    else 'withdraw_research_preference' if prior else 'retain_no_preference')
            item=dict(schema=SCHEMA,as_of=_utc(as_of),created_at=_utc(created),
                previous_digest=previous['record_sha256'] if previous else ZERO,
                transitions=transitions,review=review)
            raw=json.dumps(item,sort_keys=True,separators=(',',':'),allow_nan=False)
            if len(raw)>100000:raise ValueError('Review exceeds record budget')
            con.execute('INSERT INTO entry_review(horizon,version,slot,created_at,payload,digest) VALUES (?,?,?,?,?,?)',
                (review['horizon'],review['version'],review['slot'],_utc(created),raw,sha(item)))
            inserted+=1
    return inserted


def run(root,*,versions=None,execute=False,clock=lambda:datetime.now(timezone.utc)):
    root=root_path(root);now=clock();_utc(now)
    if type(execute) is not bool or now>datetime.now(timezone.utc):raise ValueError('Actual review clock required')
    result=dict(schema=SCHEMA,scope='TWSE2330',status='not_configured',mode='execute' if execute else 'dry_run',
        reviews=[],inserted=0,requests=0,mysql_writes=0,fit_calls=0,automatic_selection=False,
        research_only=True,servable=False,production_predictions_enabled=False)
    versions=configured_versions(root) if versions is None else versions
    if versions is None:return result
    if set(versions)!={3,5}:raise ValueError('Two explicit pinned versions required')
    for version in versions.values():check_sha(version)
    anchors={}
    ledger=_path(root,LEDGER)
    if ledger.is_file():
        with closing(sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True)) as con:
            for h in (3,5):
                for slot in policy.SLOTS:
                    old=_latest(con,h,versions[h],slot,now)
                    if old:anchors[(h,slot)]=old['review']['cohort_start']
    path=_path(root,runtime.ARCHIVE)
    try:runs=runtime.model_runs(root,now)
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error,ArithmeticError):runs={}
    reason=None
    if any((h,versions[h]) not in runs for h in (3,5)):reason='blocked_models'
    elif not path.is_file():reason='no_forward_scores'
    reviews=[];cache={}
    if reason:
        # Never interpret a missing archive as approval or retain a stale
        # research preference. No empty ledger on a first-run preflight.
        if not anchors:return dict(result,status=reason)
        for h in (3,5):
            for slot in policy.SLOTS:
                if (h,slot) not in anchors:continue
                old=anchors[(h,slot)]
                row=stub(h,versions[h],slot,date.fromisoformat(old) if old else None)
                reviews.append(dict(row,status='blocked_evidence',reasons=[reason]))
    else:
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as con:
            for h in (3,5):
                for slot in policy.SLOTS:
                    anchor=anchors.get((h,slot))
                    try:row=audit_slot(root,con,runs,h,versions[h],slot,now,cache,anchor=anchor)
                    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error,ArithmeticError):
                        row=dict(stub(h,versions[h],slot,date.fromisoformat(anchor) if anchor else None),
                            status='blocked_evidence',reasons=['invalid_or_unavailable_fixed_cohort_evidence'])
                    reviews.append(row)
    result.update(status=reason or 'reviewed_research_only',reviews=reviews)
    if execute:result['inserted']=persist(root,reviews,as_of=now,clock=clock)
    return result
