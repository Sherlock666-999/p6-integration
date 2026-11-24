"""Reconstruct the exact parent cohort and train a separate price challenger.

The parent's immediate-entry models are copied unchanged. Neither the old
artifact nor its scores are modified. The parent's archive vintage and all
sample hashes must match, so a later correction cannot silently alter the
comparison. No HTTP, formal writes, provider access, or broker orders.
"""
from contextlib import closing
from datetime import date,datetime,timezone
import hashlib
from pathlib import Path

from market.services import research_2330_entry_training as old
from market.services import research_2330_entry_policy as policy
from market.services import research_2330_adaptive_price as adaptive
from market.services.research_2330_capital import Composite2330Actions,COMPOSITE_SOURCE
from market.services.research_calendar import ResearchCalendarStore,validate_calendar_supplements
from market.services.research_historical_minute_shadow import root_path
from market.services.research_price_store import _utc
from market.services.research_registry import ResearchRegistry
from market.services.research_shadow_models import check_sha,sha


def legacy_diagnostics(artifact):
    result={}
    for slot,groups in artifact['policies'].items():
        result[slot]={}
        for group,candidates in groups.items():
            rows=list(candidates.values())
            intervals=[c['utility_interval'][0] for c in rows if c['utility_interval'][0] is not None]
            returns=[c['mean_net_per_signal'] for c in rows if c['mean_net_per_signal'] is not None]
            result[slot][group]=dict(
                adequate=sum(c['adequate'] for c in rows),eligible=sum(c['eligible'] for c in rows),
                insufficient_dates=sum(c['complete_signals']<policy.MIN_DATES for c in rows),
                insufficient_coverage=sum(c['complete_signals']*100<95*c['signals'] for c in rows),
                insufficient_fills=sum(c['assumed_fills']<policy.MIN_FILLS for c in rows),
                nonpositive_lower_bound=sum(c['adequate'] and not c['eligible'] for c in rows),
                best_utility_lower_bound=max(intervals,default=None),
                best_net_per_signal=max(returns,default=None))
    return result


def reconstruct(root,parent):
    m=parent['manifest'];since=date.fromisoformat(m['since']);until=date.fromisoformat(m['until'])
    cutoff=datetime.fromisoformat(m['archive_as_of']);horizon=parent['horizon']
    _utc(cutoff)
    if not old.PROFILE.valid_from<=since<until<=old.PROFILE.valid_through or (until-since).days>730:
        raise ValueError('Invalid parent date scope')
    for name in (old.DAILY_ARCHIVE,old.CALENDAR,old.ACTIONS,old.MINUTE_ARCHIVE):
        if not old.private_path(root,name).is_file():raise ValueError('Parent source archive missing')
    cal=ResearchCalendarStore(root/old.CALENDAR).sessions_as_of(
        exchange='TWSE',since=since,until=until,prediction_at=cutoff)
    if cal['status']!='available':raise ValueError('Parent calendar unavailable')
    for source in cal['sources']:validate_calendar_supplements(source,as_of=cutoff)
    sessions=cal['sessions']
    actions=Composite2330Actions(root/old.ACTIONS).actions_as_of(exchange='TWSE',symbol='2330',
        source=COMPOSITE_SOURCE,starts_on=since,ends_on=until,prediction_at=cutoff)
    if actions['coverage_status']!='complete':raise ValueError('Parent corporate action coverage unavailable')
    events={a.effective_date for a in actions['actions'] if a.kind!='issuer_share_count_change'}
    daily=old.daily_rows(root,sessions,cutoff)
    minutes,minute_sha,count=old.minute_groups(root,sessions,cutoff)
    evidence=dict(daily_sha256=sha([list(daily[d].row()) for d in sorted(daily)]),
        minute_sha256=minute_sha,calendar_sha256=sha([cal['sources'],[d.isoformat() for d in sessions]]),
        action_coverage_sha256=actions['coverage_sha256'],
        action_rows_sha256=sha([list(a.row()) for a in actions['actions']]))
    if any(m[k]!=v for k,v in evidence.items()):raise ValueError('Parent source hashes no longer reproduce')
    cohorts=[]
    for role,indices in zip(('training','holdout'),policy.partition(len(sessions),horizon)):
        rows=[];augmented=[]
        for i in indices:
            for slot in policy.SLOTS:
                row,reason=old.sample(sessions,daily,minutes,i,slot,horizon,events)
                if row is None:continue
                rows.append(row)
                candidates=adaptive.outcomes(row,daily,minutes,sessions[i:i+horizon])
                if (candidates is None)!=(row['limits'] is None):
                    raise ValueError('Common entry-window coverage changed')
                augmented.append(dict(row,adaptive_limits=candidates))
        if sha(rows)!=m[role+'_sha256']:raise ValueError('Parent cohort no longer reproduces')
        cohorts.append(augmented)
    return dict(sessions=sessions,training=cohorts[0],holdout=cohorts[1],
        minute_rows=count,minute_sessions=len(minutes),
        missing_complete_minute_dates=[d.isoformat() for d in sessions if d not in minutes])


def recipe():
    return dict(schema=adaptive.SCHEMA,actions=list(adaptive.ACTIONS),
        volatility_multipliers={k:str(v) for k,v in adaptive.MULTIPLIERS.items()},
        ridge_penalty=adaptive.RIDGE,feature_clip=adaptive.CLIP,
        max_discount_bps=adaptive.MAX_DISCOUNT_BPS,minimum_dates=adaptive.MIN_DATES,
        minimum_fills=adaptive.MIN_FILLS,minimum_coverage=adaptive.MIN_COVERAGE,
        risk_penalty=policy.PENALTY,embargo_sessions=policy.EMBARGO,
        folds=adaptive.FOLDS,initial_training_fraction=.5,bootstrap_block=adaptive.BLOCK,
        bootstrap_draws=adaptive.DRAWS,one_sided_tail=adaptive.TAIL,
        missing_window_policy='unknown_common_cohort',
        risk_policy='fill_bar_and_later_lows_else_full_day_fallback')


def run(root,*,parent_version,horizon,execute=False,confirmed=False,
        clock=lambda:datetime.now(timezone.utc)):
    root=root_path(root);now=clock();_utc(now);check_sha(parent_version)
    if (type(horizon) is not int or horizon not in (3,5) or type(execute) is not bool
            or execute and confirmed is not True or now>datetime.now(timezone.utc)):
        raise ValueError('Explicit local research confirmation and actual clock required')
    out=dict(schema=adaptive.SCHEMA,scope='TWSE2330',horizon=horizon,parent_version=parent_version,
        mode='execute' if execute else 'dry_run',requests=0,mysql_writes=0,fit_calls=0,
        registered_models=0,missing=[],research_only=True,servable=False,
        historical_pit_certified=False,independent_blind_oos_verified=False,
        reused_historical_period=True,probability_models_unchanged=True)
    path=old.private_path(root,old.REGISTRY)
    if not path.is_file():return dict(out,status='blocked_parent_model',missing=['entry_registry_missing'])
    # Shared validation verifies the exact artifact/manifest identity and
    # model shape; only a v1 parent may be used by this fixed challenger.
    from market.services.research_2330_entry_runtime import model_runs
    parent=model_runs(root,now).get((horizon,parent_version))
    if parent is None or 'price_policy_v2' in parent['report']:
        return dict(out,status='blocked_parent_model',missing=['explicit_v1_parent_required'])
    data=reconstruct(root,parent);training=data['training'];holdout=data['holdout']
    source=Path(__file__).parent
    code=sha([[name,hashlib.sha256((source/name).read_bytes()).hexdigest()] for name in (
        'research_2330_adaptive_price.py','research_2330_adaptive_training.py',
        'research_2330_entry_training.py','research_2330_entry_policy.py',
        'research_historical_minute_bootstrap.py','intraday_entry_model.py',
        'daily_forecast_research.py','trading_costs.py')])
    manifest=dict(parent['manifest'],adaptive_policy_schema=adaptive.SCHEMA,
        parent_version=parent_version,parent_artifact_sha256=parent['artifact_sha256'],
        adaptive_code_sha256=code,adaptive_recipe=recipe(),
        adaptive_training_sha256=sha(training),adaptive_holdout_sha256=sha(holdout))
    version=sha(manifest)
    out.update(version=version,archive_as_of=manifest['archive_as_of'],
        training_rows=len(training),holdout_rows=len(holdout),minute_rows=data['minute_rows'],
        minute_sessions=data['minute_sessions'],
        missing_complete_minute_dates=data['missing_complete_minute_dates'],
        legacy_diagnostics=legacy_diagnostics(parent['report']))
    if not execute:return dict(out,status='ready_adaptive_research_only')
    registry=ResearchRegistry(path)
    key='2330-adaptive-price:'+version;token=registry.claim_job(key,now=now,seconds=1800)
    if token is None:return dict(out,status='busy')
    try:
        for saved in registry.status():
            if (saved['model_id'],saved['version'],saved['horizon'])==(old.MODEL_ID,version,horizon):
                if saved['artifact_kind']!=old.KIND or saved['manifest']!=manifest:
                    raise ValueError('Immutable adaptive artifact conflict')
                return dict(out,status='existing_adaptive_model',
                    price_policy=saved['report']['holdout']['adaptive_price_policy'])
        session_index={d.isoformat():i for i,d in enumerate(data['sessions'])}
        fitted={};reports={}
        for slot in policy.SLOTS:
            train=[r for r in training if r['slot']==slot]
            test=[r for r in holdout if r['slot']==slot]
            if not train or not test or max(r['exit_date'] for r in train)>=min(r['entry_date'] for r in test):
                raise ValueError('Adaptive chronological cohort mismatch')
            model=adaptive.fit_validated(train,slot,session_index);fitted[slot]=model
            reports[slot]=dict(validation_gate_passed=model['enabled'],reasons=model['reasons'],
                validation=model['validation'],folds=model['folds'],
                fixed_50bps_validation=model['fixed_50bps_validation'],
                training_candidate_diagnostics={action:{k:v for k,v in info.items() if not k.endswith('_weights')}
                    for action,info in model['model']['candidates'].items()},
                holdout=adaptive.evaluate(model,test,slot),
                legacy_holdout=parent['report']['holdout']['price_policy'][slot])
        completed=clock();_utc(completed)
        if not now<=completed<=datetime.now(timezone.utc):raise ValueError('Adaptive training clock invalid')
        with closing(registry._connect('ro')) as con:
            lease=con.execute('SELECT token,expires_at FROM research_job_lease WHERE job_key=?',(key,)).fetchone()
        if lease is None or lease[0]!=token or datetime.fromisoformat(lease[1])<=completed:
            raise ValueError('Adaptive training lease expired or reclaimed')
        artifact=dict(parent['report'],version=version,trained_at=_utc(completed),
            price_policy_v2=dict(schema=adaptive.SCHEMA,parent_version=parent_version,slots=fitted),
            holdout=dict(parent['report']['holdout'],adaptive_price_policy=reports))
        registry._register(model_id=old.MODEL_ID,version=version,horizon=horizon,
            report=artifact,manifest=manifest,kind=old.KIND)
        return dict(out,status='adaptive_model_registered',fit_calls=len(policy.SLOTS)*(adaptive.FOLDS+1),
            registered_models=1,price_policy=reports)
    finally:registry.release_job(key,token)
