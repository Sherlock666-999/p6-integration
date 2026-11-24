"""Bounded read-only observation view; historical replay never becomes live evidence."""
from pathlib import Path
import json,sqlite3
from datetime import datetime
from market.services.research_predictions import ResearchPredictionStore
from market.services.research_shadow import ResearchShadowStore
from market.services.research_shadow_outcomes import ResearchShadowOutcomeStore,revision_order
from market.services.research_registry import ResearchRegistry
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_daily_prediction import cash_preflight
from market.services.research_total_return import TAIPEI


def observation_status(root,*,horizon,as_of):
    if type(horizon) is not int or horizon not in (3,5):raise ValueError('Separate horizon required')
    root=Path(root);historical=[];prospective=[];by_prediction={}
    for name in ('v3-2330-frozen-replay-outcomes.sqlite3','v3-shadow-outcomes.sqlite3'):
        outcomes=root/name
        if outcomes.is_file():
            for item in ResearchShadowOutcomeStore(outcomes).history(as_of=as_of,limit=1000):
                r=item['record'];prior=by_prediction.get(r['prediction_sha256'])
                if prior is None or revision_order(r)>revision_order(prior):by_prediction[r['prediction_sha256']]=r
                elif revision_order(r)==revision_order(prior) and r!=prior:raise ValueError('Ambiguous outcome revision')
    paths=[(root/'v3-prediction-replays.sqlite3',False),(root/'v3-prospective-predictions.sqlite3',True)]
    for path,live in paths:
        if not path.is_file():continue
        store=ResearchShadowStore(path) if live else ResearchPredictionStore(path)
        items=store.history(as_of=as_of,limit=100) if live else store.history(exchange='TWSE',symbol='2330',horizon=horizon,prediction_at=as_of)
        for item in items:
            r=item['record']
            if r['symbol']!='2330' or r['exchange']!='TWSE' or r['horizon']!=horizon:continue
            expected={'2330-raw-logistic-runtime-v1','2330-C1-logistic-runtime-v1'} if live else {'2330-raw-logistic-probability-v1'}
            if r['model_id'] not in expected:continue  # Exclude earlier engineering fixture replays.
            outcome=by_prediction.get(item['record_sha256'])
            row=dict(symbol='2330',horizon=horizon,model_id=r['model_id'],mode=r['mode'],signal_at=r.get('signal_at',r['prediction_at']),
                prediction_created_at=item['created_at'],model_version=r['model_version'],
                data_as_of=r.get('data_as_of'),source_cutoff=r.get('source_cutoff'),output=r['output'],
                result_status=outcome['status'] if outcome else 'pending_maturity_or_evidence',
                realized_label=outcome['label'] if outcome else None,
                record_sha256=item['record_sha256'],research_only=True,servable=False,
                is_prospective_prediction=live)
            (prospective if live else historical).append(row)
    runtime=[];registry_path=root/'v3-model-registry.sqlite3'
    config=root/'v3-daily-prediction-twse.json';selected=[]
    if config.is_file() and config.stat().st_size<=16384:
        selected=json.loads(config.read_text(encoding='utf-8-sig')).get('models',[])
    if registry_path.is_file():
        for run in ResearchRegistry(registry_path).status(prediction_at=as_of):
            if run['model_id'] not in {'2330-raw-logistic-runtime-v1','2330-C1-logistic-runtime-v1'} or run['horizon']!=horizon:continue
            signal=as_of.astimezone(TAIPEI).replace(hour=20,minute=0,second=0,microsecond=0)
            calendars=ResearchCalendarStore(root/'v3-calendar-observations.sqlite3')
            gaps=cash_preflight(run['report'],calendars,exchange='TWSE',signal_at=signal,horizon=horizon) if calendars.path.is_file() else ['missing_calendar_archive']
            if not datetime.fromisoformat(run['report']['valid_from'])<=as_of<datetime.fromisoformat(run['report']['expires_at']):gaps.append('frozen_runtime_outside_effective_window')
            identity={k:run[k] for k in ('model_id','version','horizon')}
            runtime.append(dict(model_id=run['model_id'],model_version=run['version'],selected_for_next_job=identity in selected,
                status='blocked_evidence' if gaps else 'cost_calendar_preflight_ready',
                missing=gaps,servable=False))
    # Corrupted minute evidence must not suppress the independently saved daily view.
    try:
        from market.services.research_historical_minute_shadow import status as minute_status
        minute=minute_status(root,horizon=horizon,as_of=as_of)
    except (ValueError,KeyError,TypeError,OSError,ArithmeticError,sqlite3.Error):
        minute=dict(status='unavailable',models=[],forward_scores=[],research_only=True,servable=False)
    try:
        from market.services.research_2330_entry_runtime import status as entry_status
        entry=entry_status(root,horizon=horizon,as_of=as_of)
    except (ValueError,KeyError,TypeError,OSError,ArithmeticError,sqlite3.Error):
        entry=dict(status='unavailable',models=[],scores=[],research_only=True,servable=False)
    return dict(symbol='2330',exchange='TWSE',horizon=horizon,historical_replay=historical,prospective=prospective,
        entry_research=entry,
        intraday_bootstrap=minute,
        runtime_status=runtime,
        first_prospective_prediction_status='OBSERVED' if prospective else 'PENDING_OBSERVATION',
        first_prospective_mature_result_status='OBSERVED' if any(r['result_status']=='settled_research' for r in prospective) else 'PENDING_OBSERVATION',
        # A true pre-outcome prediction may have been initiated manually. The
        # immutable prediction rows do not carry independent scheduler evidence.
        # Preserve legacy fields without upgrading unknown trigger provenance.
        first_natural_prediction_status='PENDING_OBSERVATION',
        first_natural_mature_result_status='PENDING_OBSERVATION',
        natural_trigger_provenance='not_recorded_in_prediction_archive',
        inspection_limit_per_archive=100,research_only=True,servable=False,
        limitations=['Prospective records alone do not prove a natural scheduler trigger',
                    'Historical replay is not a prediction made before the outcome',
                    'Pending or missing evidence is not a loss or zero return'])
