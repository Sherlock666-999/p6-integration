"""Forward-only adaptive price learning, isolated from pinned scoring models.

Only immutable next-session scores and their latest mature, reproducible
price-penetration outcomes are eligible. No network, historical substitution,
cash-label mixing, production registry update, or automatic promotion.
"""
from collections import Counter
from contextlib import closing
from datetime import date, datetime, time, timezone
from pathlib import Path
from decimal import Decimal
import hashlib
import math
import sqlite3

from market.services import research_2330_adaptive_price as adaptive
from market.services import research_2330_entry_policy as policy
from market.services import research_2330_entry_runtime as runtime
from market.services import research_2330_entry_settlement as settlement
from market.services.research_calendar import ResearchCalendarStore, validate_calendar_supplements
from market.services.research_2330_entry_cost_renewal import economic_pair
from market.services.research_historical_minute_shadow import root_path, checked_path
from market.services.research_price_store import _utc
from market.services.research_registry import ResearchRegistry
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI

SCHEMA = '2330-forward-adaptive-learning-v1'
MODEL_ID = '2330-forward-adaptive-price-candidate'
REGISTRY = 'v3-2330-forward-adaptive-learning.sqlite3'
SLOT = 'next_session'
MAX_SCORES = settlement.LEARNING_NEXT_SESSION_LIMIT
HOLDOUT_DATES = 30


def _code_hash():
    folder = Path(__file__).parent
    return sha([[name, hashlib.sha256((folder/name).read_bytes()).hexdigest()] for name in (
        'research_2330_forward_adaptive_learning.py',
        'research_2330_adaptive_price.py',
        'research_2330_entry_policy.py',
        'research_2330_entry_runtime.py',
        'research_2330_entry_settlement.py',
        'research_2330_entry_cost_renewal.py',
        'trading_costs.py',
    )])


def _matrix(record, result):
    if result is None or result['status'] != 'observed_price_only_proxy':
        return None
    matrix = result.get('adaptive_candidate_outcomes')
    if matrix is None:
        return None
    if set(matrix) != set(adaptive.ACTIONS):
        raise ValueError('Incomplete saved candidate identities')
    if any(o['status'] == 'unknown' for o in matrix.values()):
        return None
    candidates = settlement._adaptive_candidate_records(record)
    values = {}
    for action in adaptive.ACTIONS:
        o = matrix[action]
        price = candidates[action]['output']['limit_scenario']['candidate_price']
        if (o['status'] not in {'assumed_fill', 'assumed_not_filled'}
                or o['assumed_fill'] is not (o['status'] == 'assumed_fill')
                or Decimal(o['limit_price']) != Decimal(price)):
            raise ValueError('Candidate label identity mismatch')
        net = float(o['net_per_signal'])
        risk = float(o['downside_proxy'])
        fallback = o.get('whole_day_risk_fallback', False)
        if (not math.isfinite(net) or not math.isfinite(risk) or not 0 <= risk <= 1
                or type(fallback) is not bool
                or not o['assumed_fill'] and (net != 0 or risk != 0 or fallback)):
            raise ValueError('Invalid mature candidate label')
        values[action] = dict(limit=price, net=net, risk=risk,
            assumed_fill=o['assumed_fill'], whole_day_risk_fallback=fallback)
    return values


def _collect(root, horizon, as_of, *, verify=False):
    path = checked_path(root, runtime.ARCHIVE)
    if not path.is_file():
        return [], {}, [], []
    runs = runtime.model_runs(root, as_of)
    rows = []
    counts = Counter()
    stale = []
    contracts = set()
    seen = set()
    cache = {}
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as con:
        records, omitted = settlement.next_session_learning_scores(con, horizon=horizon, as_of=as_of)
        counts['older_scores_outside_rolling_cohort'] = omitted
        # Select by recency only, never performance. The selected records are
        # then restored to chronological order before the purge and holdout.
        for raw in sorted(records,key=lambda row:(row[0],row[2])):
            record = runtime.read_record(raw, runs)
            counts['saved_scores'] += 1
            if record['slot'] != SLOT:
                raise ValueError('Forward cohort slot mismatch')
            if not settlement._adaptive_candidate_records(record):
                counts['noneligible_context_or_legacy'] += 1
                continue
            context = record['context']
            entry = date.fromisoformat(context['entry_date'])
            exit_day = date.fromisoformat(context['exit_date'])
            if as_of < datetime.combine(exit_day, time(13,31), TAIPEI):
                counts['pending_maturity'] += 1
                continue
            if entry in seen:
                raise ValueError('Multiple frozen versions for the same entry date require review')
            seen.add(entry)
            counts['mature_scores'] += 1
            outcome = settlement.latest_outcome(con, record, raw[-1], as_of)
            result = outcome['result'] if outcome else None
            if verify:
                current = settlement.evaluate(root, record, as_of, cache)
                if result != current:
                    stale.append(entry.isoformat())
                    # A changed or missing outcome must be re-settled first.
                    # Never silently fit a freshly manufactured replacement.
                    result = None
            if result and result['status'] == 'excluded_holder_action':
                counts['excluded_holder_action'] += 1
                continue
            matrix = _matrix(record, result)
            if matrix is None:
                counts['unknown_or_blocked'] += 1
            else:
                counts['complete_candidate_dates'] += 1
                evidence = result['evidence']
                contracts.add(economic_pair((evidence['cost_profile'], evidence['limit_buy_profile'])))
            choice = record['output']['limit_scenario']
            selected = choice.get('action')
            best = choice.get('exploratory_best')
            exploratory = best['action'] if best else None
            if ((choice['status']=='research_candidate') != (selected is not None)
                    or selected is not None and selected not in adaptive.ACTIONS
                    or exploratory is not None and exploratory not in adaptive.ACTIONS):
                raise ValueError('Saved adaptive decision mismatch')
            rows.append(dict(slot=SLOT, entry_date=entry.isoformat(), exit_date=exit_day.isoformat(),
                signal_at=record['signal_at'], features=record['features'], reference=record['reference_price'],
                adaptive_limits=matrix, original_selected=selected, original_exploratory=exploratory,
                score_sha256=raw[-1], outcome_sha256=outcome['record_sha256'] if outcome else None,
                model_version=record['version']))
    return rows, dict(counts), sorted(contracts), stale


def _coverage(rows):
    complete = [r for r in rows if r['adaptive_limits'] is not None]
    fills = {a:sum(r['adaptive_limits'][a]['assumed_fill'] for r in complete) for a in adaptive.ACTIONS}
    return dict(signals=len(rows), complete_dates=len(complete),
                coverage=len(complete)/len(rows) if rows else 0.,
                candidate_fills=fills)


def _adequate(rows):
    c = _coverage(rows)
    return (c['complete_dates'] >= adaptive.MIN_DATES and c['coverage'] >= adaptive.MIN_COVERAGE
            and max(c['candidate_fills'].values()) >= adaptive.MIN_FILLS)


def _partition(rows, index):
    """Reserve the latest fixed holdout dates, with a full session embargo."""
    rows = sorted(rows, key=lambda row: row['entry_date'])
    if len({r['entry_date'] for r in rows}) != len(rows):
        raise ValueError('One row per entry date required')
    if len(rows) <= HOLDOUT_DATES:
        return [], [], ['insufficient_distinct_mature_dates']
    holdout = rows[-HOLDOUT_DATES:]
    boundary = index[holdout[0]['entry_date']]
    training = [r for r in rows[:-HOLDOUT_DATES]
                if index[r['exit_date']] < boundary-policy.EMBARGO]
    missing = []
    if not _adequate(training):
        missing.append('training_minimum_or_coverage_or_fills')
    if not _adequate(holdout):
        missing.append('holdout_minimum_or_coverage_or_fills')
    start = len(training)//2
    bounds = [start+(len(training)-start)*i//adaptive.FOLDS for i in range(adaptive.FOLDS+1)]
    validation = []
    for left,right in zip(bounds,bounds[1:]):
        block = training[left:right]
        if not block:
            missing.append('empty_chronological_validation_fold')
            continue
        first = index[block[0]['entry_date']]
        past = [r for r in training[:left] if index[r['exit_date']] < first-policy.EMBARGO]
        if not _adequate(past):
            missing.append('validation_fold_training_minimum')
        validation.extend(block)
    if not _adequate(validation):
        missing.append('chronological_validation_minimum')
    return training, holdout, sorted(set(missing))


def _prepare(root, horizon, now, *, verify=False):
    rows, counts, contracts, stale = _collect(root, horizon, now, verify=verify)
    result = dict(status='accumulating_mature_candidate_outcomes', counts=counts,
        minimum_training_dates=adaptive.MIN_DATES, holdout_dates=HOLDOUT_DATES,
        minimum_coverage=adaptive.MIN_COVERAGE, minimum_candidate_fills=adaptive.MIN_FILLS,
        fit_calls=0, missing=[], research_only=True, servable=False,
        independent_blind_oos_verified=False, automatic_selection=False)
    if stale:
        return dict(result,status='blocked_data',missing=['outcomes_require_reconciliation'],
                    stale_dates=stale), None
    if len(rows) < adaptive.MIN_DATES+HOLDOUT_DATES:
        return dict(result,missing=['insufficient_distinct_mature_dates']), None
    if len(contracts) != 1:
        return dict(result,status='blocked_data',missing=['single_verified_cost_contract_required']), None
    calendar = checked_path(root, runtime.CALENDAR)
    if not calendar.is_file():
        return dict(result,status='blocked_data',missing=['calendar_missing']), None
    cal = ResearchCalendarStore(calendar).sessions_as_of(exchange='TWSE',
        since=date.fromisoformat(min(r['entry_date'] for r in rows)),
        until=date.fromisoformat(max(r['exit_date'] for r in rows)), prediction_at=now)
    if cal['status'] != 'available':
        return dict(result,status='blocked_data',missing=['calendar_missing']), None
    for source in cal['sources']:
        validate_calendar_supplements(source, as_of=now)
    index = {day.isoformat():i for i,day in enumerate(cal['sessions'])}
    for r in rows:
        if index[r['exit_date']]-index[r['entry_date']] != horizon-1:
            raise ValueError('Forward holding calendar changed')
    training, holdout, missing = _partition(rows,index)
    result.update(training=_coverage(training),holdout=_coverage(holdout),missing=missing)
    if missing:
        return result,None
    manifest = dict(schema=SCHEMA,scope='TWSE2330',slot=SLOT,horizon=horizon,
        code_sha256=_code_hash(),cost_contract=list(contracts[0]),
        calendar_sessions_sha256=sha([day.isoformat() for day in cal['sessions']]),
        cohort_policy='rolling_latest_250_scores_then_30_signal_dates_holdout_with_session_embargo_v2',
        max_saved_scores=MAX_SCORES,
        embargo_sessions=policy.EMBARGO,training_sha256=sha(training),holdout_sha256=sha(holdout),
        training_sources=[[r['score_sha256'],r['outcome_sha256']] for r in training],
        holdout_sources=[[r['score_sha256'],r['outcome_sha256']] for r in holdout])
    version = sha(manifest)
    return dict(result,status='ready_forward_adaptive_research',version=version), (training,holdout,index,manifest)


def _existing(registry, horizon, version, manifest):
    for item in registry.status() if registry.path.is_file() else []:
        if (item['model_id'],item['version'],item['horizon']) == (MODEL_ID,version,horizon):
            if item['manifest'] != manifest or item['artifact_kind'] != 'evaluation_report':
                raise ValueError('Immutable forward candidate conflict')
            return True
    return False


def run_forward_learning(root, *, execute=False, clock=lambda:datetime.now(timezone.utc)):
    root = root_path(root)
    now = clock()
    _utc(now)
    if type(execute) is not bool or now > datetime.now(timezone.utc):
        raise ValueError('Actual clock and explicit mode required')
    registry = ResearchRegistry(checked_path(root,REGISTRY))
    report = dict(schema=SCHEMA,scope='TWSE2330',mode='execute' if execute else 'dry_run',
        horizons={},fit_calls=0,registered_models=0,requests=0,mysql_writes=0,
        research_only=True,servable=False,automatic_selection=False,
        independent_blind_oos_verified=False)
    for h in (3,5):
        token = None
        key = 'forward-adaptive-learning:'+str(h)
        try:
            detail, prepared = _prepare(root,h,now)
            report['horizons'][str(h)] = detail
            if prepared is None:
                continue
            # The preliminary count is not a fit authorization. Reproduce all
            # retained original source outcomes before permitting any fitting.
            detail, prepared = _prepare(root,h,now,verify=True)
            report['horizons'][str(h)] = detail
            if prepared is None or not execute:
                continue
            training, holdout, index, manifest = prepared
            version = detail['version']
            if _existing(registry,h,version,manifest):
                detail['status'] = 'existing_forward_adaptive_candidate'
                continue
            registry.initialize()
            token = registry.claim_job(key,now=clock(),seconds=900)
            if token is None:
                detail['status'] = 'busy'
                continue
            if _existing(registry,h,version,manifest):
                detail['status'] = 'existing_forward_adaptive_candidate'
                continue
            fitted = adaptive.fit_validated(training,SLOT,index)
            report['fit_calls'] += adaptive.FOLDS+1
            detail['fit_calls'] = adaptive.FOLDS+1
            comparison = adaptive.evaluate(fitted,holdout,SLOT)
            comparison['saved_gated'] = adaptive._summarize([(r,r['original_selected']) for r in holdout])
            comparison['saved_exploratory'] = adaptive._summarize([(r,r['original_exploratory']) for r in holdout])
            completed = clock()
            if not now <= completed <= datetime.now(timezone.utc):
                raise ValueError('Forward training clock invalid')
            checked, current = _prepare(root,h,completed,verify=True)
            if current is None or checked['version'] != version:
                detail.update(status='blocked_data',missing=['training_evidence_changed_discarded'])
                continue
            with registry._connect('ro') as con:
                lease = con.execute('SELECT token,expires_at FROM research_job_lease WHERE job_key=?',(key,)).fetchone()
            final = clock()
            if (lease is None or lease[0]!=token or datetime.fromisoformat(lease[1])<=final
                    or not completed<=final<=datetime.now(timezone.utc)):
                raise ValueError('Forward training lease expired or reclaimed')
            artifact = dict(schema=SCHEMA,horizon=h,version=version,trained_at=_utc(final),
                candidate=fitted,holdout_comparison=comparison,
                holdout_is_repeated_chronological_diagnostic=True,
                independent_blind_oos_verified=False,research_only=True,servable=False,automatic_selection=False)
            registry.register_report(model_id=MODEL_ID,version=version,horizon=h,report=artifact,manifest=manifest)
            report['registered_models'] += 1
            detail.update(status='forward_adaptive_candidate_registered',validation_gate_passed=fitted['enabled'],
                          holdout_comparison=comparison)
        except (OSError,ValueError,KeyError,TypeError,ArithmeticError,sqlite3.Error):
            old = report['horizons'].get(str(h),{})
            report['horizons'][str(h)] = dict(old,status='blocked_data',
                missing=['invalid_or_unavailable_forward_learning_evidence'],
                fit_calls=old.get('fit_calls',0))
        finally:
            if token:
                registry.release_job(key,token)
    states = {v['status'] for v in report['horizons'].values()}
    report['status'] = ('research_candidates_registered' if report['registered_models']
        else 'ready_to_train' if 'ready_forward_adaptive_research' in states
        else 'existing_research_candidates' if 'existing_forward_adaptive_candidate' in states
        else 'blocked_data' if 'blocked_data' in states else 'busy' if 'busy' in states
        else 'accumulating_mature_candidate_outcomes')
    return report
