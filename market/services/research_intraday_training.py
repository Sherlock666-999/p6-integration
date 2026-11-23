"""Bounded verified M1 archive -> frozen splits -> separate research artifacts."""
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
from pathlib import Path
import platform

from market.services.research_calendar import ResearchCalendarStore, validate_calendar_supplements
from market.services.research_intraday_dataset import build_intraday_cash_dataset
from market.services.research_intraday_inputs import FEATURE_NAMES, FEATURE_VERSION
from market.services.research_intraday_models import (
    RECIPE, fit_intraday_model, validate_intraday_model, validate_example, evaluate_intraday_model,
)
from market.services.research_intraday_observations import ResearchIntradayObservationStore, intraday_target, INPUTS
from market.services.research_price_store import ResearchPriceStore, _utc
from market.services.research_registry import ResearchRegistry
from market.services.research_shadow_models import sha
from market.services.research_target_contracts import decode_profile
from market.services.research_total_return import TAIPEI


SCHEMA = 'verified-intraday-training-job-v1'
PLAN_SCHEMA = 'intraday-frozen-split-v1'
ROLES = ('training', 'calibration', 'validation', 'test')
MODEL_ID = 'intraday-fixed-2330'
MODEL_KIND = 'intraday_fixed_model_json'
EVALUATION_KIND = 'intraday_fixed_evaluation_json'
EMBARGO_SESSIONS = 5
# Engineering readiness minima, not independent sample counts or statistical qualification.
MINIMA = {'training': (100, 40), 'calibration': (30, 10), 'validation': (30, 10), 'test': (30, 10)}


def _midnight(day):
    return datetime.combine(day, time(0), TAIPEI)


def validate_split_plan(plan, horizon):
    required = {'schema', 'exchange', 'symbol', 'horizon', 'feature_version', 'recipe',
                'target_contract', 'embargo_sessions', *ROLES}
    if (not isinstance(plan, dict) or set(plan) != required or plan['schema'] != PLAN_SCHEMA
            or (plan['exchange'], plan['symbol']) != ('TWSE', '2330')
            or type(horizon) is not int or horizon not in (3, 5) or type(plan['horizon']) is not int
            or plan['horizon'] != horizon or plan['feature_version'] != FEATURE_VERSION
            or plan['recipe'] != RECIPE or type(plan['embargo_sessions']) is not int
            or plan['embargo_sessions'] != EMBARGO_SESSIONS):
        raise ValueError('Explicit independent M1 frozen split plan required')
    target = plan['target_contract']
    if target != intraday_target(decode_profile(target['cost_profile'])):
        raise ValueError('M1 split plan target mismatch')
    bounds = {}
    for role in ROLES:
        item = plan[role]
        if not isinstance(item, dict) or set(item) != {'from', 'until'}:
            raise ValueError('Every M1 split requires exclusive fixed date bounds')
        start, end = (date.fromisoformat(item[key]) for key in ('from', 'until'))
        if item != {'from': start.isoformat(), 'until': end.isoformat()} or not start < end:
            raise ValueError('Canonical ordered M1 split dates required')
        bounds[role] = (start, end)
    if ((bounds['test'][1] - bounds['training'][0]).days > 1827
            or any(not bounds[left][1] < bounds[right][0]
                   for left, right in zip(ROLES, ROLES[1:]))):
        raise ValueError('Training, calibration, validation, test must be separate and ordered')
    return bounds


class ResearchIntradayRegistry(ResearchRegistry):
    """Same immutable SQL, independent kinds; daily shadow loaders reject these."""
    def register_intraday_model(self, *, horizon, artifact, manifest):
        validate_intraday_model(artifact)
        if artifact['horizon'] != horizon or artifact['training_intent_sha256'] != manifest['training_intent_sha256']:
            raise ValueError('M1 registry intent mismatch')
        return self._register(model_id=MODEL_ID, version=artifact['training_intent_sha256'], horizon=horizon,
                              report=artifact, manifest=manifest, kind=MODEL_KIND)

    def register_intraday_evaluation(self, *, horizon, report, manifest):
        if (type(horizon) is not int or horizon not in (3, 5)
                or type(report.get('horizon')) is not int
                or report.get('schema') != 'intraday-fixed-evaluation-v1' or report.get('horizon') != horizon
                or report.get('servable') is not False or report.get('research_only') is not True):
            raise ValueError('Independent M1 evaluation required')
        return self._register(model_id=MODEL_ID + '-evaluation', version=sha(report), horizon=horizon,
                              report=report, manifest=manifest, kind=EVALUATION_KIND)


def _implementation_hash():
    folder = Path(__file__).parent
    names = ('research_intraday_training.py', 'research_intraday_models.py', 'research_intraday_dataset.py',
             'research_intraday_observations.py', 'research_intraday_inputs.py', 'research_intraday_lineage.py',
             'research_intraday_labels.py', 'daily_forecast_research.py', 'research_calendar.py',
             'research_total_return.py', 'trading_costs.py')
    return sha([[name, hashlib.sha256((folder / name).read_bytes()).hexdigest()] for name in names])


def _source_fingerprint(root):
    """Also bind SQLite WALs and original bodies; never mistake a DB file for a snapshot."""
    paths = []
    for name in (*INPUTS, 'v3-intraday-cash-observations.sqlite3'):
        for suffix in ('', '-wal', '-journal'):
            paths.append(root / (name + suffix))
    folder = root / 'v3-intraday-original-receipts'
    if folder.is_symlink():
        raise ValueError('M1 receipt folder alias rejected')
    if folder.exists():
        if not folder.is_dir():
            raise ValueError('M1 receipt folder required')
        retained = sorted(folder.iterdir())
        if len(retained) > 10000:
            raise ValueError('M1 receipt fingerprint budget exceeded')
        paths.extend(retained)
    result = []
    total = 0
    for path in paths:
        if path.is_symlink():
            raise ValueError('M1 source alias rejected')
        checksum = None
        if path.exists():
            if not path.is_file():
                raise ValueError('M1 source must be a regular file')
            size = path.stat().st_size
            total += size
            if total > 200_000_000:
                raise ValueError('M1 source fingerprint byte budget exceeded')
            # A read-only WAL connection can itself create empty sidecars.
            # They contain no pending evidence; primary empty files stay distinct.
            empty_sidecar = size == 0 and path.parent == root and path.name.endswith(('-wal', '-journal'))
            if not empty_sidecar:
                digest = hashlib.sha256()
                with path.open('rb') as stream:
                    while chunk := stream.read(1_000_000):
                        digest.update(chunk)
                checksum = digest.hexdigest()
        result.append([str(path.relative_to(root)), checksum])
    return sha(result)


def _embargo(calendars, bounds, now, *, roles=ROLES):
    missing, evidence = [], []
    if not calendars.path.is_file():
        return ['missing_official_embargo_calendar'], evidence
    for left, right in zip(roles, roles[1:]):
        since, until = bounds[left][1], bounds[right][0] - timedelta(days=1)
        if (until - since).days > 730:
            raise ValueError('M1 embargo interval exceeds bounded official calendar query')
        cutoff = min(_midnight(bounds[right][0]), now)
        calendar = calendars.sessions_as_of(exchange='TWSE', since=since, until=until, prediction_at=cutoff)
        if calendar['status'] != 'available':
            missing.append(left + '_to_' + right + '_official_embargo_calendar_missing')
            continue
        for source in calendar['sources']:
            validate_calendar_supplements(source, as_of=cutoff)
        if len(calendar['sessions']) < EMBARGO_SESSIONS:
            missing.append(left + '_to_' + right + '_fewer_than_5_official_embargo_sessions')
        evidence.append(dict(after=left, before=right,
            sessions=[day.isoformat() for day in calendar['sessions']], sources=calendar['sources']))
    return missing, evidence


def _role(store, plan, role, bounds, now, max_records):
    start, end = bounds[role]
    cutoff = _midnight(end)
    detail = dict(status='blocked_data', missing=[], counts={}, input_sha256=None,
                  data_as_of=_utc(cutoff), minimum_rows=MINIMA[role][0], minimum_signal_dates=MINIMA[role][1])
    if cutoff > now:
        detail['missing'] = ['fixed_' + role + '_window_not_closed']
        return [], detail
    built = build_intraday_cash_dataset(store, as_of=cutoff, horizon=plan['horizon'],
                                       target_contract=plan['target_contract'], max_records=max_records)
    document = built['document']
    detail['source_counts'] = built['counts']
    if document is None:
        detail['missing'] = built['missing']
        return [], detail
    if (document['schema'] != 'intraday-eligible-cash-examples-v1'
            or document['feature_names'] != list(FEATURE_NAMES) or document['horizon'] != plan['horizon']
            or document['target_contract'] != plan['target_contract'] or sha(document) != built['dataset_sha256']):
        raise ValueError('Verified M1 dataset adapter contract mismatch')
    rows, reasons, seen = [], Counter(), set()
    for row in document['examples']:
        validate_example(row, horizon=plan['horizon'], target=plan['target_contract'], cutoff=cutoff)
        signal = datetime.fromisoformat(row['signal_at'])
        if row['sample_key'] in seen:
            raise ValueError('Duplicate M1 verified sample')
        seen.add(row['sample_key'])
        if not start <= signal.astimezone(TAIPEI).date() < end:
            reasons['outside_fixed_signal_dates'] += 1
            continue
        # All labels and their actual computation must predate the next phase.
        if any(datetime.fromisoformat(row[key]) >= cutoff
               for key in ('label_end_at', 'label_available_at', 'observed_at')):
            reasons['label_or_observation_reaches_exclusive_cutoff'] += 1
            continue
        rows.append(row)
    rows.sort(key=lambda row: (row['signal_at'], row['sample_key']))
    days = len({datetime.fromisoformat(row['signal_at']).astimezone(TAIPEI).date() for row in rows})
    detail.update(counts=dict(rows=len(rows), signal_dates=days, exclusions=dict(reasons)), input_sha256=sha(rows))
    minimum_rows, minimum_days = MINIMA[role]
    if len(rows) < minimum_rows:
        detail['missing'].append('fewer_than_' + str(minimum_rows) + '_' + role + '_examples')
    if days < minimum_days:
        detail['missing'].append('fewer_than_' + str(minimum_days) + '_' + role + '_signal_dates')
    if role in ('training', 'calibration') and len({row['label_win'] for row in rows}) != 2:
        detail['missing'].append(role + '_requires_both_observed_classes')
    if not detail['missing']:
        detail['status'] = 'ready_engineering_only'
    return rows, detail


def run_intraday_training(root, *, horizon, plan, mode='dry_run', max_records=1000,
                          clock=lambda: datetime.now(timezone.utc)):
    root = Path(root).resolve()
    now = clock()
    _utc(now)
    bounds = validate_split_plan(plan, horizon)
    if (not root.is_dir() or mode not in {'dry_run', 'train', 'evaluate'}
            or type(max_records) is not int or not 1 <= max_records <= 10000):
        raise ValueError('Existing isolated M1 root, explicit mode and bounded row budget required')
    names = ('v3-intraday-cash-observations.sqlite3', 'v3-calendar-observations.sqlite3',
             'v3-intraday-model-registry.sqlite3', 'v3-intraday-training-jobs.sqlite3')
    if any((root / name).is_symlink() or (root / name).resolve().parent != root for name in names):
        raise ValueError('Dedicated M1 archive aliases rejected')
    observations = ResearchIntradayObservationStore(root / names[0])
    calendars = ResearchCalendarStore(root / names[1])
    registry = ResearchIntradayRegistry(root / names[2])
    jobs = ResearchPriceStore(root / names[3])
    implementation = _implementation_hash()
    environment = dict(python=platform.python_version(), implementation=platform.python_implementation(),
                       platform=platform.system(), machine=platform.machine())
    result = dict(schema=SCHEMA, mode=mode, scope='TWSE2330', horizon=horizon, status='blocked_data',
        plan_sha256=sha(plan), source_code_sha256=implementation, environment=environment, roles={}, missing=[],
        fit_calls=0, registered_models=0, registered_evaluations=0, requests=0, mysql_writes=0,
        research_only=True, servable=False, predictive_edge_verified=False, independent_blind_oos_verified=False,
        minimum_policy='engineering_minima_not_independent_samples_or_statistical_qualification',
        evidence_mode='retained_verified_M1_historical_research_not_prospective_predictions')
    key = 'intraday-fixed-training:' + str(horizon) + ':' + sha(plan)
    token = run = None
    if mode != 'dry_run':
        jobs.initialize()
        token = jobs.claim_job(key, now=now, seconds=600)
        if token is None:
            return dict(result, status='busy')
        run = jobs.start_run(key, dict(plan=plan, mode=mode, source_code_sha256=implementation),
                             now=now, lease_token=token)
    try:
        before = _source_fingerprint(root)
        result['source_sha256'] = before
        inspected_roles = ('training', 'calibration') if mode == 'train' else ROLES
        missing, embargo_evidence = _embargo(calendars, bounds, now, roles=inspected_roles)
        fit_missing = [reason for reason in missing if reason == 'missing_official_embargo_calendar'
                       or reason.startswith('training_to_calibration_')]
        result['missing'].extend(fit_missing)
        result['evaluation_missing'] = [reason for reason in missing if reason not in fit_missing]
        result['embargo_evidence_sha256'] = sha(embargo_evidence)
        cohorts = {}
        for role in ROLES:
            if role not in inspected_roles:
                cohorts[role] = []
                result['roles'][role] = dict(status='not_read_in_training_mode', missing=[], counts={})
            else:
                cohorts[role], result['roles'][role] = _role(observations, plan, role, bounds, now, max_records)
        if _source_fingerprint(root) != before or _implementation_hash() != implementation:
            raise ValueError('M1 evidence changed during assembly')
        fit_ready = not fit_missing and all(result['roles'][role]['status'] == 'ready_engineering_only'
                                        for role in ('training', 'calibration'))
        evaluation_ready = fit_ready and not missing and all(result['roles'][role]['status'] == 'ready_engineering_only'
                                            for role in ('validation', 'test'))
        result.update(training_ready=fit_ready, evaluation_ready=evaluation_ready)
        if not fit_ready:
            result['missing'].extend(role + ':' + reason for role in ('training', 'calibration')
                                     for reason in result['roles'][role]['missing'])
        elif mode == 'dry_run':
            result['status'] = 'ready_to_train_research_only'
        else:
            intent = sha(dict(schema=SCHEMA, plan=plan, source_code_sha256=implementation, environment=environment,
                              training_sha256=sha(cohorts['training']), calibration_sha256=sha(cohorts['calibration'])))
            result['training_intent_sha256'] = intent
            entries = registry.status() if registry.path.is_file() else []
            prior = next((row for row in entries if (row['model_id'], row['version'], row['horizon']) ==
                          (MODEL_ID, intent, horizon)), None)
            model = None
            if prior:
                model = validate_intraday_model(prior['report'])
                if (prior['artifact_kind'] != MODEL_KIND or model['training_intent_sha256'] != intent
                        or model['training_sha256'] != sha(cohorts['training'])
                        or model['calibration_sha256'] != sha(cohorts['calibration'])
                        or prior['manifest']['plan'] != plan):
                    raise ValueError('Immutable M1 model no longer matches its frozen cohort')
            manifest = dict(plan=plan, plan_sha256=sha(plan), training_intent_sha256=intent,
                source_code_sha256=implementation, environment=environment,
                training_input_sha256=sha(cohorts['training']), calibration_input_sha256=sha(cohorts['calibration']),
                embargo_evidence=embargo_evidence, source_sha256=before, recipe=RECIPE,
                engineering_minima={role: dict(rows=limits[0], signal_dates=limits[1]) for role, limits in MINIMA.items()})
            if model is None and mode == 'evaluate':
                result['missing'].append('no_frozen_M1_model_for_declared_training_intent')
            elif mode == 'train' and model is not None:
                result['status'] = 'existing_immutable_research_model'
            elif mode == 'train':
                started = clock()
                model = fit_intraday_model(cohorts['training'], cohorts['calibration'], horizon=horizon,
                    target=plan['target_contract'], trained_at=started, training_intent=intent)
                completed = clock()
                if not now <= started <= completed < now + timedelta(seconds=600):
                    raise ValueError('M1 fit clock moved backwards or exceeded its lease')
                model['fit_started_at'] = _utc(started)
                model['trained_at'] = _utc(completed)
                model['model_sha256'] = sha({k: v for k, v in model.items() if k != 'model_sha256'})
                result['fit_calls'] = 4  # Logistic, two Ridge targets, one fixed chronological calibrator.
                if _source_fingerprint(root) != before or _implementation_hash() != implementation:
                    raise ValueError('M1 sources changed; candidate discarded')
                with jobs._connect('ro') as connection:
                    lease = connection.execute('SELECT token,expires_at FROM research_job_lease WHERE job_key=?', (key,)).fetchone()
                if lease != (token, _utc(now + timedelta(seconds=600))):
                    raise ValueError('M1 training lease changed')
                registry.initialize()
                result['registered_models'] = int(registry.register_intraday_model(horizon=horizon, artifact=model, manifest=manifest))
                result['status'] = 'research_model_registered'
            elif not evaluation_ready:
                result['missing'].extend(result['evaluation_missing'])
                result['missing'].extend(role + ':' + reason for role in ('validation', 'test')
                                         for reason in result['roles'][role]['missing'])
            else:
                report = dict(schema='intraday-fixed-evaluation-v1', horizon=horizon, training_intent_sha256=intent,
                    model_sha256=model['model_sha256'], plan_sha256=sha(plan), recipe=RECIPE,
                    validation=evaluate_intraday_model(model, cohorts['validation'], evaluation_as_of=_midnight(bounds['validation'][1])),
                    test=evaluate_intraday_model(model, cohorts['test'], evaluation_as_of=_midnight(bounds['test'][1])),
                    historical_research_not_prospective_or_blind=True, research_only=True, servable=False,
                    predictive_edge_verified=False, automatic_model_selection=False, fit_calls=0)
                if _source_fingerprint(root) != before or _implementation_hash() != implementation:
                    raise ValueError('M1 evaluation evidence changed')
                previous = next((row for row in entries if (row['model_id'], row['version'], row['horizon']) ==
                                 (MODEL_ID + '-evaluation', sha(report), horizon)), None)
                if previous:
                    if (previous['artifact_kind'] != EVALUATION_KIND or previous['report'] != report
                            or previous['manifest']['plan'] != plan
                            or previous['manifest']['training_intent_sha256'] != intent):
                        raise ValueError('Immutable M1 evaluation intent mismatch')
                else:
                    registry.initialize()
                    result['registered_evaluations'] = int(registry.register_intraday_evaluation(horizon=horizon, report=report, manifest=manifest))
                result.update(status='research_evaluation_registered' if result['registered_evaluations'] else 'existing_immutable_research_evaluation',
                              evaluation=report)
        if run:
            jobs.finish_run(run, now=clock(), result=result)
        return result
    except Exception:
        if run:
            jobs.finish_run(run, now=clock(), result=dict(status='failed', error_code='M1_TRAINING_JOB_FAILED'))
        raise
    finally:
        if token:
            jobs.release_job(key, token)
