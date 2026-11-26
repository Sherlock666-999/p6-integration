"""M2 orchestration for one reviewed, fixed M1 research plan; no publication."""
from datetime import datetime, time, timezone
import hashlib
import json
from pathlib import Path
import platform

from market.services.research_intraday_training import (
    _implementation_hash, run_intraday_training, validate_split_plan,
)
from market.services.research_total_return import TAIPEI

SCHEMA = 'm2-intraday-training-cycle-v1'
TRAINED = {'research_model_registered', 'existing_immutable_research_model'}
EVALUATED = {'research_evaluation_registered', 'existing_immutable_research_evaluation'}


def runtime_sha256():
    # Changing the orchestration, M1 implementation or interpreter requires review.
    manifest = dict(
        adapter=_implementation_hash(),
        cycle=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        python=platform.python_version(),
        implementation=platform.python_implementation(),
        platform=platform.system(),
        machine=platform.machine(),
    )
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode('utf-8')).hexdigest()


def _load_plan(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('Existing regular reviewed M1 plan required')
    with path.open('rb') as stream:
        raw = stream.read(16385)
    if len(raw) > 16384:
        raise ValueError('M1 plan exceeds bounded input budget')
    return json.loads(raw.decode('utf-8-sig')), hashlib.sha256(raw).hexdigest()


def _check_result(result, horizon, mode):
    if (not isinstance(result, dict) or result.get('scope') != 'TWSE2330'
            or result.get('horizon') != horizon or result.get('mode') != mode
            or result.get('research_only') is not True or result.get('servable') is not False
            or result.get('requests') != 0 or result.get('mysql_writes') != 0
            or result.get('predictive_edge_verified') is not False
            or result.get('independent_blind_oos_verified') is not False):
        raise ValueError('Unexpected M1 research result')


def run_training_cycle(root, *, horizon, plan_path, execute=False,
                       expected_plan_sha256=None, expected_runtime_sha256=None,
                       max_records=1000, clock=lambda: datetime.now(timezone.utc)):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Existing isolated research root required')
    if type(max_records) is not int or not 1 <= max_records <= 10000:
        raise ValueError('Bounded M1 row budget required')
    plan, plan_hash = _load_plan(plan_path)
    bounds = validate_split_plan(plan, horizon)
    runtime_hash = runtime_sha256()
    now = clock()
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('Timezone-aware clock required')
    closed = {role: now >= datetime.combine(end, time.min, TAIPEI)
              for role, (_, end) in bounds.items()}
    result = dict(schema=SCHEMA, scope='TWSE2330', horizon=horizon,
                  plan_sha256=plan_hash, runtime_sha256=runtime_hash,
                  closed_windows=closed, max_records=max_records, status='plan_only',
                  research_only=True, servable=False, production_predictions_enabled=False,
                  predictive_edge_verified=False, independent_blind_oos_verified=False,
                  automatic_model_selection=False, training=None, evaluation=None,
                  requests=0, mysql_writes=0)
    # Planning intentionally does not read the data or the test cohort.
    if not execute:
        return result
    if expected_plan_sha256 != plan_hash or expected_runtime_sha256 != runtime_hash:
        raise ValueError('M2 execution requires reviewed matching plan and runtime SHA256')
    if not (closed['training'] and closed['calibration']):
        return dict(result, status='waiting_training_calibration_cutoff')
    # Do not preflight the held-out data. The existing train mode reads ONLY the
    # frozen training/calibration cohorts, enforces minima and source checks, and
    # uses a lease + immutable training intent to avoid repeated fits.
    training = run_intraday_training(root, horizon=horizon, plan=plan,
                                     mode='train', max_records=max_records, clock=clock)
    _check_result(training, horizon, 'train')
    result['training'] = training
    if training['status'] not in TRAINED:
        return dict(result, status='busy' if training['status'] == 'busy' else 'blocked_training')
    if not (closed['validation'] and closed['test']):
        return dict(result, status='waiting_evaluation_cutoff')
    # Recheck approval before moving to the independent evaluation phase.
    # Never change a plan, tune against the test, or select/publish a winner.
    current_plan, current_hash = _load_plan(plan_path)
    if current_hash != plan_hash or current_plan != plan or runtime_sha256() != runtime_hash:
        raise ValueError('M2 reviewed plan/runtime changed during cycle')
    evaluation = run_intraday_training(root, horizon=horizon, plan=plan,
                                       mode='evaluate', max_records=max_records, clock=clock)
    _check_result(evaluation, horizon, 'evaluate')
    result['evaluation'] = evaluation
    if evaluation['status'] == 'busy':
        return dict(result, status='busy')
    return dict(result, status='research_cycle_complete' if evaluation['status'] in EVALUATED
                else 'blocked_evaluation')
