"""Bounded prospective daily work; no HTTP, ORM, training or publication."""
from datetime import datetime, time, timedelta, timezone
import json
import re
import sqlite3

from market.services.research_daily_quotes import DAILY_SOURCES
from market.services.research_observed_labels import holding_schedule
from market.services.research_price_store import _utc
from market.services.research_shadow_inputs import build_shadow_input, FEATURE_VERSION, TAIPEI
from market.services.research_shadow_models import sha
from market.services.research_target_contracts import decode_profile, validate_cash_target


def cash_preflight(artifact, calendars, *, exchange, signal_at, horizon):
    """Require known future sessions and a cost contract valid through exit."""
    target = artifact.get('target_contract')
    if target is None:
        return ['exact_cash_target_required']
    from market.services.research_absolute_labels import validate_research_cash_target
    validate_research_cash_target(target)
    schedule = holding_schedule(calendars, exchange=exchange,
        signal_date=signal_at.astimezone(TAIPEI).date(), horizon=horizon, as_of=signal_at)
    if schedule['status'] != 'available':
        return [schedule['missing_reason']]
    profile = decode_profile(target['cost_profile'])
    days = schedule['sessions'][1:]
    if any(not profile.valid_from <= day <= profile.valid_through
           or not datetime(2025, 1, 1).date() <= day <= datetime(2026, 12, 31).date()
           for day in days):
        return ['holding_dates_outside_verified_cost_window']
    return []


def _saved(jobs, key):
    with jobs._connect('ro') as connection:
        row = connection.execute('''SELECT result_json FROM research_job_run
            WHERE job_key=? AND status IN ('completed','closed','missed','blocked_data')
            ORDER BY rowid DESC LIMIT 1''', (key,)).fetchone()
    return json.loads(row[0]) if row else None


def run_daily_prediction(prices, calendars, companies, features, registry, governance, predictions, jobs,
                         *, exchange, models=(), execute=False, price_source=None, symbols=(),
                         clock=lambda: datetime.now(timezone.utc)):
    """One market/day/config lease, cutoff at 20:00 and deadline 20:05 Taipei.

    Models are explicit frozen identities, never selected by holdout performance.
    An empty selection still captures eligible features for model-free labels.
    Dry runs create no archive and perform no inference.
    """
    stores = (prices, calendars, companies, features, registry, governance, predictions, jobs)
    if (exchange not in {'TWSE', 'TPEX'} or type(execute) is not bool
            or len({store.path for store in stores}) != len(stores)):
        raise ValueError('Explicit market, mode and eight separate archives required')
    official_source = next(source for market, source in DAILY_SOURCES.values() if market == exchange)
    source = official_source if price_source is None else price_source
    if not isinstance(source,str) or source not in {official_source, 'FugleHistoricalProvider'}:
        raise ValueError('Explicit matching-market official or direct Fugle daily source required')
    if (not isinstance(symbols, (list, tuple)) or len(symbols)>10
            or any(not isinstance(s,str) or re.fullmatch(r'[A-Za-z0-9._-]{1,12}',s) is None for s in symbols)
            or len(set(symbols))!=len(symbols)):
        raise ValueError('At most ten distinct explicit symbols, or empty for the full official universe')
    symbols = sorted(symbols)
    models = list(models)
    if source != official_source and (models or not symbols):
        raise ValueError('Alternate source currently requires explicit model-free observation symbols')
    approved_ids={'2330-raw-logistic-runtime-v1','2330-C1-logistic-runtime-v1'}
    parallel=(exchange=='TWSE' and symbols==['2330'] and source==official_source and models
        and all(isinstance(m,dict) and m.get('model_id') in approved_ids for m in models))
    if len(models) > (4 if parallel else 2):
        raise ValueError('At most one explicit model per 3/5-session horizon')
    for model in models:
        if (set(model) != {'model_id', 'version', 'horizon'}
                or type(model['horizon']) is not int or model['horizon'] not in {3, 5}
                or any(not isinstance(model[key], str) or not 1 <= len(model[key]) <= 128
                       for key in ('model_id', 'version'))):
            raise ValueError('Invalid explicit model identity')
    if (len({(m['model_id'],m['horizon']) for m in models})!=len(models)
            or (not parallel and len({m['horizon'] for m in models}) != len(models))):
        raise ValueError('Ambiguous horizon selection')
    models.sort(key=lambda model: (model['horizon'],model['model_id'],model['version']))
    # Only the explicit research-wrapper identities may opt into this source
    # policy; every row retains its real publisher and acquisition timestamp.
    supplement=('TWSE_MI_INDEX_ALLBUT0999' if exchange=='TWSE' and symbols==['2330'] and models
        and all(m['model_id'] in approved_ids for m in models) else None)
    now = clock(); _utc(now)
    signal = datetime.combine(now.astimezone(TAIPEI).date(), time(20), TAIPEI)
    deadline = signal + timedelta(minutes=5)
    config = dict(version='daily-research-job-v1', exchange=exchange, models=models,
                  source=source, feature_version=FEATURE_VERSION,
                  archives=[str(store.path) for store in stores])
    if source != official_source or symbols:
        config.update(version='daily-research-job-v2-source-scope', symbols=symbols)
    if supplement:config.update(version='daily-research-job-v3-official-raw-facts',supplemental_price_source=supplement)
    key = 'daily-prediction:' + _utc(signal) + ':' + sha(config)
    report = dict(version=config['version'], mode='execute' if execute else 'dry_run',
        exchange=exchange, price_source=source, symbols=symbols, signal_at=_utc(signal), started_at=_utc(now), status='blocked_data',
        features_inserted=0, predictions_inserted=0, ready=0, results=[], missing=[],
        prediction_status='not_evaluated',
        requests=0, mysql_writes=0, production_predictions_enabled=False, servable=False)
    if jobs.path.is_file():
        previous = _saved(jobs, key)
        if previous is not None:
            return dict(previous, reused=True, features_inserted=0, predictions_inserted=0)
    if now < signal:
        return dict(report, status='waiting', missing=['signal_not_reached'])

    def perform():
        if not calendars.path.is_file():
            report['missing'].append('missing_calendar_archive'); return
        schedule = calendars.sessions_as_of(exchange=exchange, since=signal.date(),
            until=signal.date(), prediction_at=signal)
        if schedule['status'] != 'available':
            report['missing'].append('official_calendar_unavailable_at_signal'); return
        if signal.date() not in schedule['sessions']:
            report['status'] = 'closed'; return
        if now > deadline:
            report.update(status='missed', missing=['prospective_window_missed']); return
        for name, store in (('prices', prices), ('companies', companies)):
            if not store.path.is_file(): report['missing'].append('missing_' + name + '_archive')
        if report['missing']: return
        universe = [row for row in companies.universe_as_of(exchange=exchange, prediction_at=signal)
                    if row['active'] and row['currency'] == 'TWD' and row['lot_size'] == 1000]
        if symbols:
            universe = [row for row in universe if row['symbol'] in symbols]
            if {row['symbol'] for row in universe} != set(symbols):
                report['missing'].append('requested_company_unavailable_at_signal'); return
        if not 1 <= len(universe) <= 2000:
            report['missing'].append('ordinary_universe_empty_or_over_budget'); return
        # Validate every chosen model before capturing any features or predicting.
        eligible = []
        for model in models:
            if not registry.path.is_file() or not governance.path.is_file():
                report['missing'].append('model_or_governance_archive_missing'); continue
            try:
                run = registry.load_shadow_run(**model, signal_at=signal)
                gaps = cash_preflight(run['report'], calendars, exchange=exchange,
                                      signal_at=signal, horizon=model['horizon'])
                if gaps: report['missing'].extend(gaps)
                else: eligible.append(model)
            except (ValueError, KeyError, TypeError, OSError, sqlite3.Error):
                report['missing'].append('selected_model_unavailable')
        if not models: report['missing'].append('no_explicit_shadow_model')
        for company in sorted(universe, key=lambda row: row['symbol']):
            if clock() > deadline:
                report['missing'].append('batch_deadline_reached'); break
            result = dict(symbol=company['symbol'], status='blocked_data', missing=[])
            report['results'].append(result)
            try:
                options=dict(exchange=exchange,symbol=company['symbol'],source=source,signal_at=signal)
                if supplement:options['supplemental_source']=supplement
                payload = build_shadow_input(prices, calendars, **options)
                result.update(status=payload['status'], missing=payload['missing_reasons'])
                if payload['status'] != 'ready':
                    if exchange=='TWSE' and company['symbol']=='2330' and source==official_source:
                        dates=payload.get('provenance',{}).get('missing_price_dates')
                        if dates is not None:
                            result['missing_price_dates']=list(dates)
                    continue
                report['ready'] += 1
                if not execute: continue
                if clock() > deadline:
                    result.update(status='missed', missing=['batch_deadline_reached']); break
                features.initialize()
                report['features_inserted'] += features.save_feature(exchange=exchange,
                    symbol=company['symbol'], prediction_at=signal, feature_version=FEATURE_VERSION,
                    input_sha256=payload['input_sha256'],
                    source_cutoff=datetime.fromisoformat(payload['source_cutoff']), features=payload)
                for model in eligible:
                    try:
                        options = dict(model, exchange=exchange, symbol=company['symbol'], signal_at=signal)
                        predictions.plan(registry, features, governance, **options)
                        predictions.initialize()
                        inserted, _ = predictions.save(registry, features, governance, **options)
                        report['predictions_inserted'] += inserted
                    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error):
                        result['missing'].append('shadow_activation_or_inference_blocked')
            except (ValueError, KeyError, TypeError, OSError, sqlite3.Error):
                result.update(status='blocked_data', missing=['invalid_or_unavailable_retained_input'])
        report['status'] = 'completed' if report['ready'] else 'blocked_data'
        report['prediction_status'] = ('no_selected_model' if not models else
            'recorded_research_only' if report['predictions_inserted'] else 'blocked_or_dry_run')

    if not execute:
        perform()
        return dict(report, finished_at=_utc(clock()))
    jobs.initialize()
    token = jobs.claim_job(key, now=now, seconds=360)
    if token is None: return dict(report, status='busy')
    run_id = None
    try:
        previous = _saved(jobs, key)
        if previous is not None:
            return dict(previous, reused=True, features_inserted=0, predictions_inserted=0)
        run_id = jobs.start_run(key, config, now=clock(), lease_token=token)
        perform()
        report['finished_at'] = _utc(clock())
        jobs.finish_run(run_id, now=clock(), result=report)
        return report
    except Exception:
        if run_id is not None:
            jobs.finish_run(run_id, now=clock(), result=dict(status='failed', error_code='DAILY_JOB_FAILED'))
        raise
    finally:
        jobs.release_job(key, token)
