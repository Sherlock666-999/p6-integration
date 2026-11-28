"""Independent local evaluate/retrain jobs; no providers, ORM or publication."""
from datetime import datetime,timedelta,timezone
import hashlib
import sqlite3
from pathlib import Path

from market.services.research_price_store import _utc
from market.services.research_result_evaluation import evaluate_results
from market.services.research_initial_dataset import build_initial_cash_dataset
from market.services.research_cash_training import parse_cash_row
from market.services.research_shadow_models import sha,train_shadow_model,validate_shadow_model
from market.services.research_shadow_outcomes import _json_value
from market.services.research_total_return import TAIPEI


def _implementation_hash():
    root=Path(__file__).resolve().parents[1]
    paths=sorted([*(root/'services').glob('*.py'),*(root/'providers').glob('*.py')])
    if len(paths)>1000 or sum(path.stat().st_size for path in paths)>20_000_000:
        raise ValueError('Research implementation fingerprint exceeds budget')
    return sha([[str(path.relative_to(root)),hashlib.sha256(path.read_bytes()).hexdigest()] for path in paths])


def _fingerprint(stores,context):
    files=[];total=0
    for store in stores:
        # A committed WAL revision need not change the main database file.
        # The shared-memory index is volatile reader/lock state, not input data.
        for suffix in ('','-wal','-journal'):
            path=Path(str(store.path)+suffix);digest=None
            if path.is_symlink():raise ValueError('Maintenance input sidecar alias rejected')
            if path.exists():
                if not path.is_file():raise ValueError('Maintenance input must be a regular file')
                size=path.stat().st_size
                if total+size>200_000_000:raise ValueError('Maintenance input byte budget exceeded')
                # SQLite may create an empty WAL on a read-only open. Treat
                # empty sidecars as absent without conflating empty main files.
                if size or not suffix:
                    hasher=hashlib.sha256()
                    with path.open('rb') as stream:
                        while chunk:=stream.read(1_000_000):
                            total+=len(chunk)
                            if total>200_000_000:raise ValueError('Maintenance input byte budget exceeded')
                            hasher.update(chunk)
                    digest=hasher.hexdigest()
            files.append([str(path),digest])
    return sha(dict(context=context,files=files))


def run_maintenance(prices,calendars,actions,evidence,features,predictions,labels,outcomes,registry,jobs,*,
                    job_kind,exchange,symbols=(),evaluation_options=None,execute=False,
                    clock=lambda:datetime.now(timezone.utc)):
    """Preflight by default. Unchanged inputs reuse; only ready cash rows may fit.

    A fitted candidate has no independent holdout qualification and cannot be
    published or automatically replace any served model. No fitting occurs in
    the evaluate path. Scheduler activation is separate from this command.
    """
    stores=(prices,calendars,actions,evidence,features,predictions,labels,outcomes,registry,jobs)
    if (job_kind not in {'evaluate','retrain'} or exchange not in {'TWSE','TPEX'} or type(execute) is not bool
            or len({store.path for store in stores})!=10):
        raise ValueError('Explicit job, market, mode and ten separate research archives required')
    import re
    if (not isinstance(symbols,(tuple,list)) or len(symbols)>500 or any(not isinstance(s,str)
            or re.fullmatch('[A-Za-z0-9._-]{1,12}',s) is None for s in symbols)
            or job_kind=='retrain' and not symbols):
        raise ValueError('Retraining requires a bounded explicit fixed stock cohort')
    now=clock();_utc(now)
    options=dict(action_source='not_configured',constraint_source='not_configured',benchmark_exchange=exchange,
        benchmark_symbol='not_configured',benchmark_source='not_configured',profile=None)
    if evaluation_options:
        allowed=set(options)|{'price_source'}
        if set(evaluation_options)-allowed:raise ValueError('Unreviewed evaluation option')
        options.update(evaluation_options)
    period=now.astimezone(TAIPEI).strftime('%Y-%m-%d' if job_kind=='evaluate' else '%Y-%m')
    context=dict(version='research-maintenance-v1',job_kind=job_kind,exchange=exchange,period=period,
        symbols=sorted(set(symbols)),evaluation_options=_json_value(options),source_code_sha256=_implementation_hash())
    key='maintenance:'+job_kind+':'+exchange
    report=dict(version=context['version'],job_kind=job_kind,exchange=exchange,period=period,
        mode='execute' if execute else 'dry_run',started_at=_utc(now),status='blocked_data',
        models_trained=0,independent_oos_performed=False,requests=0,mysql_writes=0,
        production_predictions_enabled=False,servable=False,horizons={},source_code_sha256=context['source_code_sha256'])
    token=None;run=None
    if execute:
        jobs.initialize();token=jobs.claim_job(key,now=now,seconds=600)
        if token is None:return dict(report,status='busy')
    try:
        fingerprint=_fingerprint(stores[:-1],context)
        previous=jobs.checkpoint(key) if execute else None
        if execute and previous==fingerprint:return dict(report,status='unchanged_inputs')
        if execute:run=jobs.start_run(key,dict(context,input_sha256=fingerprint),now=now,lease_token=token)
        if job_kind=='evaluate':
            result=evaluate_results(*stores[:8],exchange=exchange,execute=execute,clock=clock,symbols=symbols,**options)
            report.update(status=result['status'],evaluation=result)
        else:
            for horizon in (3,5):
                try:
                    retained=_fingerprint((features,labels),{})
                    built=build_initial_cash_dataset(features,labels,horizon=horizon,as_of=now,
                        symbols=[exchange+':'+symbol for symbol in sorted(set(symbols))])
                    if _fingerprint((features,labels),{})!=retained:
                        raise ValueError('Dataset source changed during assembly')
                    detail={key:value for key,value in built.items() if key not in {'document','excluded'}}
                    report['horizons'][str(horizon)]=detail
                    if built['status']!='ready':continue
                    detail['status']='ready_to_retrain'
                    if not execute:continue
                    model_id='cash-retrain-'+exchange;dataset_sha=built['dataset_sha256']
                    version=sha(dict(dataset_sha256=dataset_sha,source_code_sha256=context['source_code_sha256']))
                    existing=[row for row in registry.status() if (row['model_id'],row['version'],row['horizon'])==
                        (model_id,version,horizon)] if registry.path.is_file() else []
                    if existing:
                        row=existing[0];validate_shadow_model(row['report'])
                        if (row['artifact_kind']!='shadow_model_json' or row['manifest'].get('dataset_sha256')!=dataset_sha
                                or row['manifest'].get('source_code_sha256')!=context['source_code_sha256']):
                            raise ValueError('Immutable training intent changed')
                        detail.update(status='existing_research_candidate',model_id=model_id,model_version=version)
                        continue
                    document=built['document']
                    artifact=train_shadow_model([parse_cash_row(row) for row in document['training']],
                        [parse_cash_row(row) for row in document['calibration']],horizon=horizon,
                        trained_at=now,valid_from=now,expires_at=now+timedelta(days=7))
                    if (_fingerprint((features,labels),{})!=retained
                            or _implementation_hash()!=context['source_code_sha256']):
                        raise ValueError('Training source changed; discard this candidate')
                    registry.initialize()
                    inserted=registry.register_shadow_model(model_id=model_id,version=version,horizon=horizon,artifact=artifact,
                        manifest=dict(dataset_sha256=dataset_sha,source_code_sha256=context['source_code_sha256'],
                            schema=document['schema'],input_manifest=document['input_manifest'],
                            cohort=document['cohort'],split_policy=document['split_policy'],
                            evidence_scope='retained_exact_cash_rows_not_independent_holdout_qualification'))
                    report['models_trained']+=1
                    detail.update(status='research_candidate_registered',inserted=inserted,model_id=model_id,model_version=version)
                except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
                    report['horizons'][str(horizon)]=dict(status='blocked_data',missing=['invalid_retained_training_evidence'])
            states={row['status'] for row in report['horizons'].values()}
            report['status']=('research_candidates_registered' if report['models_trained'] else
                'existing_research_candidates' if 'existing_research_candidate' in states else
                'ready_to_retrain' if 'ready_to_retrain' in states else 'blocked_data')
        report['finished_at']=_utc(clock())
        if execute:
            invalid_training_evidence = job_kind == 'retrain' and any(
                'invalid_retained_training_evidence' in row.get('missing', []) for row in report['horizons'].values())
            if not invalid_training_evidence:
                after=_fingerprint(stores[:-1],context)
                jobs.append([],job_key=key,expected_checkpoint=previous,checkpoint=after,lease_token=token,now=clock())
            jobs.finish_run(run,now=clock(),result=report)
        return report
    except Exception:
        report.update(status='failed',error_code='MAINTENANCE_JOB_FAILED',finished_at=_utc(clock()))
        if run:jobs.finish_run(run,now=clock(),result=report)
        if not execute:raise
        return report
    finally:
        if token:jobs.release_job(key,token)
