"""Immutable weekly research evidence reports; no providers, fitting or publication."""
from collections import Counter
from datetime import datetime,timedelta,timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_observed_labels import ResearchObservedLabelStore
from market.services.research_maintenance import _fingerprint,_implementation_hash
from market.services.v3_status import archive_coverage,registry_status,ResearchStatusUnavailable

SCHEMA='weekly-research-evidence-v3'
JOB_STATES={'running','completed','committed','failed','partial','skipped','no_inputs','blocked_data',
    'source_probe_received','unchanged_inputs','evaluated_research_only','research_candidates_registered',
    'existing_research_candidates','missed_signal_window','no_eligible_inputs','retained_inputs_only'}
INPUTS=('v3-cached-price-observations.sqlite3','v3-calendar-observations.sqlite3',
    'v3-company-observations.sqlite3','v3-corporate-actions.sqlite3','v3-return-evidence.sqlite3',
    'v3-daily-feature-observations.sqlite3','v3-prospective-predictions.sqlite3',
    'v3-observed-cash-labels.sqlite3','v3-shadow-outcomes.sqlite3','v3-model-registry.sqlite3',
    'v3-model-governance.sqlite3','v3-public-official-feeds.sqlite3',
    'v3-daily-prediction-jobs.sqlite3','v3-maintenance-jobs.sqlite3','v3-daily-prediction-twse.json',
    'v3-cached-minute-observations.sqlite3','v3-fundamental-observations.sqlite3','v3-news-observations.sqlite3',
    'v3-long-labels.sqlite3','v3-long-feature-observations.sqlite3',
    'v3-intraday-cash-observations.sqlite3','v3-intraday-feature-observations.sqlite3')


def _intraday_labels(root,now):
    """Read M1 independently; an audit or saved ready claim is not a verified label."""
    from market.services.research_intraday_observations import ResearchIntradayObservationStore
    from market.services.research_intraday_dataset import build_intraday_cash_dataset
    from market.providers.intraday import IntradayProviderError
    store=ResearchIntradayObservationStore(root/'v3-intraday-cash-observations.sqlite3')
    result={}
    for horizon in (3,5):
        if not store.path.is_file():
            result[str(horizon)]=dict(status='missing_archive',counts=None);continue
        try:
            entries=store.snapshot(as_of=now,horizon=horizon)
            latest={}
            for entry in entries:
                row=entry['record'];previous=latest.get(row['sample_key'])
                if previous is None or (row['as_of'],row['computed_at'])>(previous['as_of'],previous['computed_at']):
                    latest[row['sample_key']]=row
            # Replay source receipts and exact cash accounting, never trust status alone.
            dataset=build_intraday_cash_dataset(store,as_of=now,horizon=horizon)
            result[str(horizon)]=dict(status='observed',dataset_status=dataset['status'],
                counts=dict(archive_versions=len(entries),latest_samples=len(latest),
                    audit_records=sum(e['record']['history_kind']=='readiness_audit_without_observed_signal' for e in entries),
                    observed_signals=dataset['counts']['observed_intraday_signals'],
                    saved_ready_claims=sum(row['status']=='ready_research_label' for row in latest.values()),
                    verified_cash_examples=dataset['counts']['eligible_examples']),
                latest_states=dataset['counts']['latest_states'],missing=dataset['missing'],
                evidence_sha256=hashlib.sha256(json.dumps([e['record_sha256'] for e in entries]).encode()).hexdigest(),
                model_ready=False,fit_calls=0,servable=False)
        except (sqlite3.Error,ValueError,KeyError,TypeError,OSError,ArithmeticError,IntradayProviderError):
            result[str(horizon)]=dict(status='unreadable_or_invalid_source_evidence',counts=None,
                model_ready=False,fit_calls=0,servable=False)
    return result


def _labels(root,now):
    store=ResearchObservedLabelStore(root/'v3-observed-cash-labels.sqlite3')
    result={}
    for horizon in (3,5):
        if not store.path.is_file():
            result[str(horizon)]=dict(status='missing_archive',counts=None);continue
        try:
            latest={}
            for entry in store.snapshot(as_of=now,horizon=horizon,max_records=10000):
                row=entry['record']
                if row['as_of']>_utc(now):continue
                latest.setdefault(row['sample_key'],row)
            counts=Counter(row['status'] for row in latest.values())
            if set(counts)-{'ready_research_label','pending_maturity','blocked_data'}:
                raise ValueError('Unexpected label state')
            result[str(horizon)]=dict(status='observed',counts={
                key:counts[name] for key,name in (('ready','ready_research_label'),
                    ('pending','pending_maturity'),('blocked','blocked_data'))},
                unique_sample_keys=len(latest))
        except (sqlite3.Error,ValueError,KeyError,TypeError,OSError):
            result[str(horizon)]=dict(status='unreadable_or_over_budget',counts=None)
    return result


def _jobs(root,now):
    result={};cutoff=_utc(now);start=_utc(now-timedelta(days=7))
    for name in ('v3-public-official-feeds.sqlite3','v3-daily-prediction-jobs.sqlite3','v3-maintenance-jobs.sqlite3'):
        path=root/name
        if not path.is_file():
            result[name]=dict(status='missing_archive');continue
        try:
            with ResearchPriceStore(path)._connect('ro') as connection:
                rows=connection.execute('''SELECT status,started_at,finished_at FROM research_job_run
                    WHERE started_at>=? AND started_at<=? ORDER BY started_at DESC LIMIT 10001''',
                    (start,cutoff)).fetchall()
            if len(rows)>10000:raise ValueError('Job report exceeds record budget')
            counts=Counter(row[0] if row[0] in JOB_STATES else 'other_state' for row in rows)
            # Do not export plan_json/result_json: they may contain vendor payloads.
            result[name]=dict(status='observed',attempts_last_7d=len(rows),states=dict(counts),
                last_finished_at=max((row[2] for row in rows if row[2] and row[2]<=cutoff),default=None),
                unfinished_attempts=sum(not row[2] or row[2]>cutoff for row in rows),
                data_success_not_inferred_from_job_exit=True)
        except (sqlite3.Error,ValueError,TypeError,OSError):
            result[name]=dict(status='unreadable_or_over_budget')
    return result


def _collect(root,now):
    coverage=archive_coverage(root,as_of=now)
    try:
        status=registry_status(root,as_of=now)
        models={key:status[key] for key in ('status','registered_artifacts','published_models',
            'predictive_edge_verified','site_recommendation_enabled')}
    except ResearchStatusUnavailable:
        models=dict(status='unreadable',registered_artifacts=None,published_models=None,
            predictive_edge_verified=False,site_recommendation_enabled=False)
    labels=_labels(root,now);jobs=_jobs(root,now);intraday=_intraday_labels(root,now)
    alerts=[]
    for name,item in coverage.items():
        if item['status'] in {'unavailable','empty'}:alerts.append('coverage_'+name+'_'+item['status'])
    if any(item['status']!='observed' for item in labels.values()):alerts.append('observed_labels_not_fully_readable')
    if any(item.get('states',{}).get('failed',0) for item in jobs.values()):alerts.append('failed_job_attempts_last_7d')
    if any(item.get('unfinished_attempts',0) for item in jobs.values()):alerts.append('unfinished_jobs_require_process_check')
    if not models.get('published_models'):alerts.append('no_approved_serving_model')
    if any(item['status']!='observed' for item in intraday.values()):alerts.append('m1_source_evidence_not_fully_readable')
    if any(item.get('counts',{}).get('verified_cash_examples',0)==0 for item in intraday.values() if item.get('counts') is not None):
        alerts.append('m1_no_verified_cash_examples')
    from market.services.research_prospective_monitor import prospective_monitor
    prospective=prospective_monitor(root,as_of=now)
    alerts.extend(prospective['alerts'])
    return dict(coverage=coverage,observed_labels=labels,intraday_labels=intraday,jobs=jobs,models=models,alerts=alerts,
        feature_drift=dict(status='version_bound_descriptive_monitor',
            reference='Selected frozen training standardizer; see prospective_diagnostics.models[].feature_diagnostics',
            statistical_drift_verified=False,automatic_publication=False),
        calibration_drift=dict(status='not_evaluated',
            reason='Requires an independently verified frozen reference and sufficient version-matched mature prospective results',
            descriptive_reliability_path='prospective_diagnostics.models[].diagnostics.reliability',
            statistical_drift_verified=False),
        paper_performance=dict(status='not_evaluated',reason='Not inferred from job success or model registry counts'),
        prospective_diagnostics=prospective,
        limitations=['Counts are retained source versions, not complete market coverage or independent training samples.',
            'Missing/unreadable evidence is not zero performance or stable calibration.',
            'Unfinished journal entries do not prove a process is stopped; inspect the live worker before recovery.',
            'Alerts never publish, disable or replace models automatically.'])


def run_weekly_monitor(root,*,execute=False,clock=lambda:datetime.now(timezone.utc)):
    root=Path(root).resolve();now=clock();_utc(now)
    if type(execute) is not bool or not root.is_dir():raise ValueError('Existing isolated research root required')
    if now>datetime.now(timezone.utc):raise ValueError('Future report cutoffs are not observed evidence')
    inputs=[ResearchPriceStore(root/name) for name in INPUTS]
    if any(store.path.parent!=root for store in inputs):raise ValueError('Research input alias escapes root')
    year,week,_=now.astimezone(timezone(timedelta(hours=8))).isocalendar()
    period=f'{year}-W{week:02d}'
    context=dict(schema=SCHEMA,period=period,observation_day=now.astimezone(timezone(timedelta(hours=8))).date().isoformat(),
        source_code_sha256=_implementation_hash(),intraday_labels=_intraday_labels(root,now))
    before=_fingerprint(inputs,context)
    destination=root/'v3-weekly-monitor'
    if destination.resolve().parent!=root:raise ValueError('Report destination escapes research root')
    target=destination/f'{period}-{before}.json'
    if target.resolve().parent!=destination.resolve():raise ValueError('Report file alias escapes root')
    jobs=ResearchPriceStore(root/'v3-weekly-monitor-jobs.sqlite3')
    if jobs.path.parent!=root:raise ValueError('Monitor job archive escapes root')
    result=dict(schema=SCHEMA,period=period,status='dry_run' if not execute else 'planned',
        input_sha256=before,report_file=target.name,changed=False,requests=0,mysql_writes=0,
        training_performed=False,production_predictions_enabled=False,servable=False)
    if not execute:return result
    jobs.initialize();token=jobs.claim_job('weekly-monitor',now=now,seconds=600)
    if token is None:return dict(result,status='busy')
    run=None;temporary=None
    try:
        previous=jobs.checkpoint('weekly-monitor')
        if target.is_file():
            if target.stat().st_size>2_000_000:raise ValueError('Report exceeds byte budget')
            envelope=json.loads(target.read_text(encoding='utf-8'))
            raw=json.dumps(envelope['report'],sort_keys=True,separators=(',',':'),allow_nan=False)
            if (hashlib.sha256(raw.encode()).hexdigest()!=envelope['report_sha256']
                    or envelope['report'].get('input_sha256')!=before or envelope['report'].get('schema')!=SCHEMA):
                raise ValueError('Saved report integrity mismatch')
            return dict(result,status='existing_report',report_sha256=envelope['report_sha256'])
        run=jobs.start_run('weekly-monitor',context,now=now,lease_token=token)
        report={**result,**_collect(root,now),'status':'research_evidence_report','as_of':_utc(now),
            'generated_at':_utc(datetime.now(timezone.utc)),
            'source_code_sha256':context['source_code_sha256']}
        if (_fingerprint(inputs,context)!=before or _implementation_hash()!=context['source_code_sha256']
                or report['intraday_labels']!=context['intraday_labels'] or _intraday_labels(root,now)!=context['intraday_labels']):
            raise ValueError('Report inputs changed; observe the next attempt')
        raw=json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False)
        digest=hashlib.sha256(raw.encode()).hexdigest()
        payload=json.dumps(dict(report=report,report_sha256=digest),ensure_ascii=False,indent=2)
        if len(payload.encode('utf-8'))>2_000_000:raise ValueError('Report exceeds byte budget')
        destination.mkdir(exist_ok=True)
        temporary=destination/('pending-'+uuid4().hex+'.json')
        with temporary.open('x',encoding='utf-8') as stream:stream.write(payload)
        # A complete file becomes visible atomically; a prior version is never replaced.
        os.link(temporary,target)
        result.update(status='report_saved',changed=True,report_sha256=digest)
        jobs.append([],job_key='weekly-monitor',expected_checkpoint=previous,checkpoint=before,lease_token=token,now=clock())
        jobs.finish_run(run,now=clock(),result=result)
        return result
    except (ValueError,KeyError,TypeError,OSError,sqlite3.Error):
        if run:jobs.finish_run(run,now=clock(),result=dict(status='failed',error_code='WEEKLY_MONITOR_FAILED'))
        return dict(result,status='failed',error_code='WEEKLY_MONITOR_FAILED')
    finally:
        if temporary and temporary.resolve().parent==destination.resolve() and temporary.is_file():temporary.unlink()
        jobs.release_job('weekly-monitor',token)
