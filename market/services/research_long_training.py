"""Bounded retained-archive long research orchestration, independent of short models."""
from collections import Counter
from dataclasses import asdict
from datetime import datetime,timedelta,timezone
import json,re,platform,sys
from importlib.metadata import version,PackageNotFoundError
from market.services.research_price_store import _utc
from market.services.research_features import ResearchFeatureStore
from market.services.research_long_labels import ResearchLongLabelStore
from market.services.research_long_features import FEATURE_VERSION
from market.services.research_long_samples import long_sample_from_snapshot
from market.services.research_long_horizon import (fit_long_ridge,evaluate_long_ridge,_nonoverlapping_windows,
    MINIMUM_SAMPLES,MINIMUM_SIGNAL_DATES,MINIMUM_NONOVERLAPPING_WINDOWS,MODEL_VERSION,_hash)
from market.services.research_total_return import LABEL_VERSION
from market.services.research_shadow_models import sha
from market.services.research_maintenance import _fingerprint,_implementation_hash

SCHEMA='retained-long-research-job-v1'


def _environment():
    try:django=version('Django')
    except PackageNotFoundError:django=None
    return dict(python=platform.python_version(),implementation=platform.python_implementation(),
        platform=sys.platform,machine=platform.machine(),django=django)


def _samples(features,labels,*,exchange,symbols,horizon,training_from,training_cutoff,as_of,recorded_as_of):
    exclusions=Counter();groups={'training':[],'evaluation':[]};seen=set();identities=[]
    if not features.path.is_file() or not labels.path.is_file():
        return groups,dict(missing=['long_feature_or_label_archive_missing'],exclusions={})
    with features._connect('ro') as c:
        params=[exchange,FEATURE_VERSION,*symbols,_utc(training_from),_utc(as_of)]
        rows=c.execute('''SELECT symbol,prediction_at,created_at FROM research_feature_snapshot
            WHERE exchange=? AND feature_version=? AND symbol IN ('''+','.join('?' for _ in symbols)+''')
            AND prediction_at>=? AND prediction_at<=? ORDER BY prediction_at,symbol LIMIT 2001''',params).fetchall()
    if len(rows)>2000:raise ValueError('Narrow the fixed long cohort/date archive before assembly')
    used=0
    for symbol in symbols:
        # Training reads the versions available at its own cutoff, not later corrected outcomes.
        snapshots={role:{_utc(datetime.fromisoformat(r['signal_at'])):r for r in labels.labels_as_of(exchange=exchange,symbol=symbol,
            horizon_sessions=horizon,label_version=LABEL_VERSION,prediction_at=cutoff,max_records=2000)}
            for role,cutoff in (('training',training_cutoff),('evaluation',as_of))}
        if sum(len(v) for v in snapshots.values())>4000:raise ValueError('Long label record budget exceeded')
        for stock,signal,created in rows:
            if stock!=symbol:continue
            if datetime.fromisoformat(created)>recorded_as_of:exclusions['feature_not_yet_computed_at_research_run']+=1;continue
            instant=datetime.fromisoformat(signal)
            if instant<training_from:exclusions['before_declared_training_window']+=1;continue
            if instant>as_of:exclusions['future_signal']+=1;continue
            snapshot=features.load_feature(exchange=exchange,symbol=symbol,prediction_at=instant,feature_version=FEATURE_VERSION)
            used+=len(json.dumps(snapshot,allow_nan=False).encode())
            if used>20_000_000:raise ValueError('Long feature byte budget exceeded')
            payload=snapshot['features']
            if payload.get('status')!='ready_research_features':
                exclusions['blocked_long_features']+=1
                for reason in payload.get('missing_reasons',[]):exclusions['feature:'+reason]+=1
                continue
            role='training' if instant<training_cutoff else 'evaluation'
            label=snapshots[role].get(_utc(instant))
            if label is None:exclusions['no_mature_'+role+'_label_at_cutoff']+=1;continue
            sample=long_sample_from_snapshot(snapshot,label)
            key=(sample.exchange,sample.symbol,sample.horizon_sessions,sample.signal_at)
            if key in seen:raise ValueError('Duplicate retained long sample')
            seen.add(key);groups[role].append(sample)
            identities.append([role,symbol,_utc(instant),sample.feature_sha256,sample.label_input_sha256])
    return groups,dict(feature_candidates=len(rows),exclusions=dict(exclusions),sample_manifest=identities)


def run_long_training(features,labels,registry,jobs,*,exchange,symbols,training_from,training_cutoff,validation_from,
                      evaluation_as_of,horizon_sessions=None,mode='dry_run',clock=lambda:datetime.now(timezone.utc)):
    now=clock();_utc(now)
    for value in (training_from,training_cutoff,validation_from,evaluation_as_of):_utc(value)
    if horizon_sessions is not None and (type(horizon_sessions) is not int or horizon_sessions not in (126,252)):
        raise ValueError('Long training horizon must be 126 or 252 sessions')
    selected_horizons=(126,252) if horizon_sessions is None else (horizon_sessions,)
    if (mode not in {'dry_run','train','evaluate'} or exchange not in {'TWSE','TPEX'}
            or not isinstance(symbols,(list,tuple)) or not 1<=len(symbols)<=10 or len(set(symbols))!=len(symbols)
            or any(not isinstance(s,str) or re.fullmatch('[A-Za-z0-9._-]{1,12}',s) is None for s in symbols)
            or not training_from<training_cutoff or not training_cutoff+timedelta(days=7)<=validation_from<=evaluation_as_of<=now
            or len({s.path for s in (features,labels,registry,jobs)})!=4):
        raise ValueError('Explicit bounded cohort, ordered historical cutoffs, mode and separate archives required')
    context=dict(schema=SCHEMA,exchange=exchange,symbols=sorted(symbols),training_from=_utc(training_from),training_cutoff=_utc(training_cutoff),
        validation_from=_utc(validation_from),evaluation_as_of=_utc(evaluation_as_of),selected_horizons=list(selected_horizons),
        source_code_sha256=_implementation_hash(),environment=_environment())
    before=_fingerprint((features,labels),context)
    result=dict(**context,mode=mode,input_sha256=before,status='blocked_data',fit_calls=0,registered_reports=0,horizons={},
        requests=0,mysql_writes=0,servable=False,research_only=True,independent_blind_oos_verified=False,
        evidence_mode='retained_historical_reconstruction_not_prior_live_predictions')
    token=run=None;key='long-research:'+sha(dict(context,mode=mode,input_sha256=before))
    if mode!='dry_run':
        jobs.initialize();token=jobs.claim_job(key,now=now,seconds=600)
        if token is None:return dict(result,status='busy')
    try:
        if token:run=jobs.start_run(key,dict(context,input_sha256=before),now=now,lease_token=token)
        old=registry.status() if registry.path.is_file() else []
        for horizon in selected_horizons:
            samples,assembly=_samples(features,labels,exchange=exchange,symbols=sorted(symbols),horizon=horizon,
                training_from=training_from,training_cutoff=training_cutoff,as_of=evaluation_as_of,recorded_as_of=now)
            details={};result['horizons'][str(horizon)]=dict(assembly=assembly,sectors=details)
            for sector in ('financial','nonfinancial'):
                train=sorted([s for s in samples['training'] if s.sector_group==sector and s.label_available_at<training_cutoff and s.exit_at<training_cutoff],key=lambda s:(s.signal_at,s.exchange,s.symbol))
                validation=[s for s in samples['evaluation'] if s.sector_group==sector and s.signal_at>=validation_from]
                counts=dict(training=len(train),signal_dates=len({s.signal_at.date() for s in train}),
                    nonoverlapping_windows=_nonoverlapping_windows(train),evaluation=len(validation),
                    purged_training=len([s for s in samples['training'] if s.sector_group==sector])-len(train),
                    embargoed_signals=len([s for s in samples['evaluation'] if s.sector_group==sector and s.signal_at<validation_from]))
                eligible=(counts['training']>=MINIMUM_SAMPLES and counts['signal_dates']>=MINIMUM_SIGNAL_DATES
                    and counts['nonoverlapping_windows']>=MINIMUM_NONOVERLAPPING_WINDOWS)
                versions={(s.cost_profile_version,s.label_version) for s in train}
                if len(versions)>1:eligible=False
                detail=dict(status='ready_to_train' if eligible else 'blocked_data',counts=counts,
                    missing=[] if eligible else ['insufficient_mature_samples_dates_or_nonoverlapping_windows'])
                if len(versions)>1:detail['missing']=['mixed_cost_or_label_policy_versions']
                details[sector]=detail
                if not eligible or mode=='dry_run':continue
                intent=sha(dict(schema=SCHEMA,horizon=horizon,sector=sector,exchange=exchange,symbols=sorted(symbols),
                    training_from=_utc(training_from),training_cutoff=_utc(training_cutoff),validation_from=_utc(validation_from),
                    source_code_sha256=context['source_code_sha256'],environment=context['environment'],training=[[s.symbol,_utc(s.signal_at),s.feature_sha256,s.label_input_sha256,s.cost_profile_version,s.label_version] for s in train]))
                retained=[r for r in old if r['artifact_kind']=='evaluation_report' and r['report'].get('schema')==SCHEMA
                    and r['report'].get('training_intent_sha256')==intent]
                model=retained[0]['report']['frozen_model'] if retained else None
                if model is not None and (model.get('schema')!=MODEL_VERSION or model.get('status')!='research_only'
                        or model.get('servable') is not False or model.get('model_sha256')!=_hash({k:v for k,v in model.items() if k!='model_sha256'})
                        or model.get('training_sha256')!=_hash([asdict(s) for s in train])):
                    raise ValueError('Retained long model does not match the frozen training cohort')
                if model is None and mode=='evaluate':detail.update(status='blocked_data',missing=['no_frozen_long_model_for_this_training_intent']);continue
                if model is None:
                    model=fit_long_ridge(train,horizon_sessions=horizon,sector_group=sector,
                        training_cutoff=training_cutoff,validation_from=validation_from)
                    if model['status']!='research_only':raise ValueError('Long training eligibility changed during fit')
                    result['fit_calls']+=2  # Return and adverse Ridge, never Logistic or short calibration.
                detail.update(status='retained_research_model' if retained else 'fitted_research_model',model_sha256=model['model_sha256'])
                if mode=='train' and retained:continue
                evaluation=evaluate_long_ridge(model,validation,evaluation_as_of=evaluation_as_of) if mode=='evaluate' else None
                report=dict(schema=SCHEMA,status='research_only',research_only=True,servable=False,
                    training_intent_sha256=intent,frozen_model=model,mode=mode,counts=counts,evaluation=evaluation,
                    historical_evaluation_not_blind=True,created_at=_utc(now),context=context)
                # The report version binds evidence and mode, not the wall-clock generated time.
                version=sha(dict(intent=intent,mode=mode,evaluation=evaluation))
                identity=dict(model_id='long-sector-retained-'+sector,version=version,horizon=horizon)
                existing=next((r for r in old if all(r[k]==v for k,v in identity.items())),None)
                if existing:
                    if existing['report']['frozen_model']!=model:raise ValueError('Immutable long model conflict')
                    detail['status']='existing_research_report';continue
                if _fingerprint((features,labels),context)!=before or _implementation_hash()!=context['source_code_sha256']:
                    raise ValueError('Long sources changed; discard candidate')
                registry.initialize();registry.register_report(**identity,report=report,
                    manifest=dict(input_sha256=before,training_intent_sha256=intent,feature_version=FEATURE_VERSION,
                        label_version=LABEL_VERSION,source_code_sha256=context['source_code_sha256'],environment=context['environment']))
                result['registered_reports']+=1
                detail['registry_identity']=identity
        states=[r['status'] for h in result['horizons'].values() for r in h['sectors'].values()]
        result['status']='research_reports_registered' if result['registered_reports'] else 'ready_or_existing_research_only' if any(s!='blocked_data' for s in states) else 'blocked_data'
        if _fingerprint((features,labels),context)!=before:raise ValueError('Long sources changed during assembly')
        if run:jobs.finish_run(run,now=clock(),result=result)
        return result
    except Exception:
        if run:jobs.finish_run(run,now=clock(),result=dict(status='failed',error_code='LONG_RESEARCH_JOB_FAILED'))
        raise
    finally:
        if token:jobs.release_job(key,token)
