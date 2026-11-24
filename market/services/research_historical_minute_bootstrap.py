"""Separate, explicitly retrospective 2330 minute-cache bootstrap research.

This does not certify historical availability, broker fills, or the M1 cash
target. Never write an M1 snapshot, label, daily model or production registry.
"""
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, localcontext
import hashlib
import math
from pathlib import Path
from statistics import mean, pstdev

from market.services.intraday_entry_model import MinuteBar, classify_completed_bars
from market.services.research_2330_capital import Composite2330Actions, COMPOSITE_SOURCE
from market.services.research_calendar import ResearchCalendarStore, validate_calendar_supplements
from market.services.research_intraday_inputs import FEATURE_NAMES
from market.services.research_intraday_models import vector, _design, _fit_logistic, _fit_ridge, _linear
from market.services.daily_forecast_research import _sigmoid
from market.services.research_minute_cache import SOURCE
from market.services.research_historical_minute_backfill import (
    ARCHIVE as BACKFILL_ARCHIVE, groups_at as historical_groups_at,
)
from market.services.research_price_store import ResearchPriceStore, _utc
from market.services.research_registry import ResearchRegistry
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI
from market.services.trading_costs import (CostProfile, HISTORICAL_TWSE_TICK_VERSION,
    compute_roundtrip_net_return, ordinary_stock_tick)

SCHEMA = 'historical-minute-bootstrap-v1'
MODEL_ID = 'historical-minute-bootstrap-2330'
KIND = 'historical_minute_proxy_model_json'
REGISTRY = 'v3-historical-minute-bootstrap-registry.sqlite3'
SOURCES = ('v3-cached-minute-observations.sqlite3',
           'v3-calendar-observations.sqlite3', 'v3-corporate-actions.sqlite3')
CLOCKS = (time(10, 30), time(11, 30), time(12, 30))
PROFILE = CostProfile('bootstrap-full-fee-5bps-v1', date(2021, 1, 1), date(2026, 11, 20),
    Decimal('.001425'), Decimal('10'), Decimal('20'), Decimal('.003'), Decimal('5'),
    'Explicit historical price-only scenario; not broker fills', tick_rule_version=HISTORICAL_TWSE_TICK_VERSION)
MINIMA = {'training': (45, 20), 'holdout': (15, 7)}
EMBARGO = 5


def _fingerprint(root, names=SOURCES):
    items, total = [], 0
    for name in names:
        for suffix in ('', '-wal', '-journal'):
            path = root / (name + suffix)
            if path.is_symlink():
                raise ValueError('Historical archive alias rejected')
            digest = None
            if path.exists():
                if not path.is_file():
                    raise ValueError('Historical source must be a regular file')
                size = path.stat().st_size
                total += size
                if total > 400_000_000:
                    raise ValueError('Historical archive fingerprint exceeds byte budget')
                if not (suffix and size == 0):
                    h = hashlib.sha256()
                    with path.open('rb') as stream:
                        while chunk := stream.read(1_000_000):
                            h.update(chunk)
                    digest = h.hexdigest()
            items.append([name + suffix, digest])
    return sha(items)


def _code_hash():
    folder = Path(__file__).parent
    names = ('research_historical_minute_bootstrap.py', 'intraday_entry_model.py',
             'research_intraday_models.py', 'daily_forecast_research.py', 'trading_costs.py',
             'research_2330_capital.py', 'research_corporate_actions.py',
             'research_calendar.py', 'research_price_store.py')
    return sha([[name, hashlib.sha256((folder / name).read_bytes()).hexdigest()] for name in names])


def split_roles(sessions, horizon):
    # Predeclared by calendar only, never by labels or model performance.
    # First ten sessions are indicator warmup, last horizon-1 lack a full path.
    if type(horizon) is not int or horizon not in (3, 5):
        raise ValueError('Explicit 3/5 session horizon required')
    if sessions != sorted(set(sessions)):
        raise ValueError('Ordered unique official sessions required')
    candidates = list(range(10, max(10, len(sessions) - horizon + 1)))
    cut = len(candidates) * 3 // 4
    if not cut or cut == len(candidates):
        return {'training': [], 'holdout': []}
    first_test = candidates[cut]
    return {'training': [i for i in candidates[:cut] if i + horizon - 1 < first_test - EMBARGO],
            'holdout': candidates[cut:]}


def _features(groups, sessions, index, signal):
    # Reconstruct using bar intervals ONLY, at today's real archive vintage.
    # This is intentionally not the M1 PIT builder.
    window = []
    for day in sessions[index - 10:index + 1]:
        clock = datetime.combine(day, signal.time(), TAIPEI)
        bars = [b for b in groups[day] if b.completed_at <= clock and b.volume_lots > 0]
        if len(bars) < 20 or bars[0].started_at.astimezone(TAIPEI).time() != time(9):
            return None
        window.append(bars)
    current = window[-1]
    if current[-1].completed_at < signal - timedelta(minutes=2):
        return None
    with localcontext() as ctx:
        ctx.prec = 34
        value = classify_completed_bars(current, window[:-1])
        if not value['available'] or value['volume_ratio'] is None or value['minute_volume_ratio'] is None:
            return None
        return {**{key: str(value[key]) for key in FEATURE_NAMES[:4]},
                'ohlc_vwap_proxy_gap': str(current[-1].close / value['vwap'] - 1),
                'breakdown': int(value['breakdown'])}


def _sample(groups, sessions, index, clock, horizon, event_days):
    day, exit_day = sessions[index], sessions[index + horizon - 1]
    signal = datetime.combine(day, clock, TAIPEI)
    # Exclude all holder-action windows, including dividend ex-dates, rather
    # than label raw price drops as losses or invent adjustment factors.
    if any(day < event <= exit_day for event in event_days):
        return None, 'holder_action_window'
    features = _features(groups, sessions, index, signal)
    if features is None:
        return None, 'incomplete_reconstructed_features'
    eligible = signal + timedelta(seconds=1)
    entry = next((b for b in groups[day] if b.started_at >= eligible and b.volume_lots > 0), None)
    terminal = next((b for b in groups[exit_day] if
                     b.started_at.astimezone(TAIPEI).time() == time(13, 30) and b.volume_lots > 0), None)
    if entry is None or entry.started_at > eligible + timedelta(minutes=2) or terminal is None:
        return None, 'missing_entry_or_closing_auction'
    # Require observed endpoints and at least one traded bar on every holding
    # session. No claim of full intraday coverage or queue executability.
    if any(not any(b.volume_lots > 0 for b in groups[d]) for d in sessions[index:index + horizon]):
        return None, 'missing_holding_session'
    result = compute_roundtrip_net_return(entry.open, terminal.close, 1000,
        entry_date=day, exit_date=exit_day, unit='board', buy_profile=PROFILE, sell_profile=PROFILE)
    net = result['net_return']
    return dict(signal_at=_utc(signal), entry_at=_utc(entry.started_at),
                exit_at=_utc(terminal.started_at), features=features, net_proxy_return=str(net),
                label_win=int(net > 0)), None


def _fit_and_evaluate(training, holdout):
    values = [vector(row['features']) for row in training]
    means = [mean(row[i] for row in values) for i in range(len(FEATURE_NAMES))]
    scales = [pstdev(row[i] for row in values) or 1.0 for i in range(len(FEATURE_NAMES))]
    design = _design(training, means, scales)
    labels = [row['label_win'] for row in training]
    targets = [float(row['net_proxy_return']) for row in training]
    logistic, ridge = _fit_logistic(design, labels), _fit_ridge(design, targets)
    baseline, return_baseline = mean(labels), mean(targets)
    test_design = _design(holdout, means, scales)
    probs = [_sigmoid(_linear(logistic, row)) for row in test_design]
    returns = [_linear(ridge, row) for row in test_design]
    actual = [row['label_win'] for row in holdout]
    observed = [float(row['net_proxy_return']) for row in holdout]
    def brier(p):
        return mean((a - b) ** 2 for a, b in zip(p, actual))
    def logloss(p):
        return -mean(y * math.log(max(1e-12, x)) + (1-y) * math.log(max(1e-12, 1-x))
                     for x, y in zip(p, actual))
    def rmse(p):
        return math.sqrt(mean((a-b)**2 for a,b in zip(p, observed)))
    return dict(means=means, scales=scales, logistic=logistic, ridge_return=ridge,
                training_positive_rate=baseline, training_mean_proxy_return=return_baseline,
                holdout=dict(rows=len(actual), brier=brier(probs), baseline_brier=brier([baseline]*len(actual)),
                             logloss=logloss(probs), baseline_logloss=logloss([baseline]*len(actual)),
                             rmse=rmse(returns), baseline_rmse=rmse([return_baseline]*len(actual)),
                             classification_accuracy=mean(int((p >= .5) == bool(y)) for p,y in zip(probs,actual)),
                             label_positive_rate=mean(actual), mean_proxy_return=mean(observed)))


def run_historical_bootstrap(root, *, since, until, as_of, horizon, execute=False,
                             local_research_use_confirmed=False, use_historical_backfill=False,
                             clock=lambda: datetime.now(timezone.utc)):
    now = clock()
    _utc(as_of); _utc(now)
    root = Path(root)
    if (not root.is_dir() or root.is_symlink() or type(since) is not date or type(until) is not date
            or since < PROFILE.valid_from or until > PROFILE.valid_through
            or type(use_historical_backfill) is not bool
            or not 1 <= (until - since).days <= (730 if use_historical_backfill else 366) or as_of > now
            or as_of < datetime.combine(until, time(13, 31), TAIPEI)
            or type(horizon) is not int or horizon not in (3, 5)):
        raise ValueError('Existing isolated root and bounded completed historical window required')
    root = root.resolve()
    if execute and local_research_use_confirmed is not True:
        raise ValueError('Explicit local historical research use confirmation required')
    result = dict(schema=SCHEMA, scope='TWSE2330', horizon=horizon,
        since=since.isoformat(), until=until.isoformat(), archive_as_of=_utc(as_of),
        mode='execute' if execute else 'dry_run', status='blocked_data',
        historical_pit_certified=False, historical_reconstruction=True,
        target='cost_scenario_price_only_return_excluding_holder_actions',
        probability_calibrated=False, broker_fills_verified=False, research_only=True,
        servable=False, predictive_edge_verified=False, independent_blind_oos_verified=False,
        automatic_model_selection=False, requests=0, mysql_writes=0, fit_calls=0,
        registered_models=0, missing=[], roles={})
    names = SOURCES + ((BACKFILL_ARCHIVE,) if use_historical_backfill else ())
    if use_historical_backfill:
        result['minute_archive_policy'] = 'complete_session_backfill_preferred_no_mixing'
    before = _fingerprint(root,names)
    if any(not (root / name).is_file() for name in names):
        result['missing'] = ['missing:' + name for name in names if not (root / name).is_file()]
        return result
    calendars = ResearchCalendarStore(root / SOURCES[1])
    calendar = calendars.sessions_as_of(exchange='TWSE', since=since, until=until, prediction_at=as_of)
    if calendar['status'] != 'available':
        return dict(result, missing=['official_historical_calendar_missing'])
    for source in calendar['sources']:
        validate_calendar_supplements(source, as_of=as_of)
    sessions = calendar['sessions']
    if not sessions:
        return dict(result, missing=['no_official_sessions'])
    actions = Composite2330Actions(root / SOURCES[2]).actions_as_of(
        exchange='TWSE', symbol='2330', source=COMPOSITE_SOURCE, starts_on=since,
        ends_on=until, prediction_at=as_of)
    if actions['coverage_status'] != 'complete':
        return dict(result, missing=['complete_historical_holder_action_coverage_missing'])
    event_days = {a.effective_date for a in actions['actions'] if a.kind != 'issuer_share_count_change'}
    groups = {day: [] for day in sessions}
    prices = ResearchPriceStore(root / SOURCES[0])
    # Bound per-query row materialization using at most 20 calendar days.
    cursor = since
    source_rows = []
    while cursor <= until:
        stop = min(cursor + timedelta(days=20), until + timedelta(days=1))
        if use_historical_backfill:
            batch = historical_groups_at(root,cursor,stop-timedelta(days=1),as_of)
            rows = [r for day in sorted(batch) for r in batch[day]]
        else:
            rows = prices.as_of(exchange='TWSE', symbol='2330', timeframe='1m', source=SOURCE,
                start_at=datetime.combine(cursor, time.min, TAIPEI),
                end_at=datetime.combine(stop, time.min, TAIPEI), prediction_at=as_of)
        if len(rows) > 6000 or len(source_rows) + len(rows) > (150000 if use_historical_backfill else 100000):
            raise ValueError('Historical minute row budget exceeded')
        for row in rows:
            row.row()
            local = row.bar_start_at.astimezone(TAIPEI)
            if (local.date() not in groups or local.second or local.microsecond
                    or not (time(9) <= local.time() <= time(13, 24) or local.time() == time(13, 30))
                    or row.volume_shares is None or row.volume_shares % 1000
                    or any(p > Decimal('1000000') or p % ordinary_stock_tick(p)
                           for p in (row.open, row.high, row.low, row.close))):
                raise ValueError('Invalid cached minute identity, volume or tick')
            groups[local.date()].append(MinuteBar(row.bar_start_at, row.open, row.high, row.low,
                                                 row.close, row.volume_shares // 1000))
            source_rows.append(list(row.row()))
        cursor = stop
    roles = split_roles(sessions, horizon)
    cohorts, exclusions = {}, {}
    for role, indices in roles.items():
        cohort, rejected = [], Counter()
        for index in indices:
            for fixed in CLOCKS:
                sample, reason = _sample(groups, sessions, index, fixed, horizon, event_days)
                if sample is None:
                    rejected[reason] += 1
                else:
                    cohort.append(sample)
        cohorts[role] = cohort
        exclusions[role] = dict(rejected)
        days = len({datetime.fromisoformat(row['signal_at']).astimezone(TAIPEI).date() for row in cohort})
        min_rows, min_days = MINIMA[role]
        result['roles'][role] = dict(rows=len(cohort), signal_dates=days, minimum_rows=min_rows,
            minimum_signal_dates=min_days, exclusions=dict(rejected),
            planned_first=sessions[indices[0]].isoformat() if indices else None,
            planned_last=sessions[indices[-1]].isoformat() if indices else None)
        if len(cohort) < min_rows or days < min_days:
            result['missing'].append(role + '_engineering_minimum_not_met')
    if len({r['label_win'] for r in cohorts['training']}) != 2:
        result['missing'].append('training_requires_both_classes')
    result['observed_minute_rows'] = len(source_rows)
    result['official_sessions'] = len(sessions)
    result['observed_sessions'] = sum(bool(bars) for bars in groups.values())
    code = _code_hash()
    manifest = dict(schema=SCHEMA, scope='TWSE2330', horizon=horizon, since=since.isoformat(),
        until=until.isoformat(), archive_as_of=_utc(as_of), source=SOURCE, source_sha256=sha(source_rows),
        calendar_sha256=sha([calendar['sources'], [d.isoformat() for d in sessions]]),
        action_coverage_sha256=actions['coverage_sha256'],
        action_rows_sha256=sha([list(a.row()) for a in actions['actions']]),
        training_sha256=sha(cohorts['training']), holdout_sha256=sha(cohorts['holdout']),
        code_sha256=code, feature_names=list(FEATURE_NAMES),
        cost_scenario=PROFILE.version, target=result['target'], embargo_sessions=EMBARGO,
        historical_pit_certified=False)
    if use_historical_backfill:
        manifest.update(minute_archive_policy=result['minute_archive_policy'],
            source='retrospective_whole_session_backfill_or_legacy_cache',
            roles=result['roles'], source_counts=dict(Counter(row[3] for row in source_rows)))
    intent = sha(manifest)
    result['version'] = intent
    if _fingerprint(root,names) != before or _code_hash() != code:
        raise ValueError('Historical inputs changed during assembly')
    if result['missing']:
        return result
    if not execute:
        return dict(result, status='ready_historical_research_only')
    path = root / REGISTRY
    if path.is_symlink() or any((root / (REGISTRY + suffix)).is_symlink() for suffix in ('-wal', '-journal')):
        raise ValueError('Historical registry alias rejected')
    registry = ResearchRegistry(path)
    registry.initialize()
    key = 'historical-minute-bootstrap:' + intent
    claimed_at = clock()
    lease = registry.claim_job(key, now=claimed_at, seconds=300)
    if lease is None:
        return dict(result, status='busy')
    try:
        if _fingerprint(root,names) != before or _code_hash() != code:
            raise ValueError('Historical inputs changed before fitting')
        previous = next((r for r in registry.status() if r['model_id'] == MODEL_ID
                         and r['version'] == intent and r['horizon'] == horizon), None)
        if previous:
            if previous['artifact_kind'] != KIND or previous['manifest'] != manifest:
                raise ValueError('Historical immutable artifact mismatch')
            return dict(result, status='existing_historical_model', model=previous['report'])
        fitted = _fit_and_evaluate(cohorts['training'], cohorts['holdout'])
        if _fingerprint(root,names) != before or _code_hash() != code:
            raise ValueError('Historical inputs changed; candidate discarded')
        completed = clock()
        with registry._connect('ro') as connection:
            current_lease = connection.execute(
                'SELECT token,expires_at FROM research_job_lease WHERE job_key=?', (key,)).fetchone()
        if (not claimed_at <= completed < claimed_at + timedelta(seconds=300)
                or current_lease != (lease, _utc(claimed_at + timedelta(seconds=300)))):
            raise ValueError('Historical fit lease changed or expired; candidate discarded')
        artifact = dict(schema=SCHEMA, version=intent, horizon=horizon, model_id=MODEL_ID,
            trained_at=_utc(completed), feature_names=list(FEATURE_NAMES), target=result['target'],
            historical_pit_certified=False, historical_reconstruction=True, research_only=True,
            servable=False, probability_calibrated=False, predictive_edge_verified=False,
            independent_blind_oos_verified=False, broker_fills_verified=False, **fitted)
        inserted = registry._register(model_id=MODEL_ID, version=intent, horizon=horizon,
            report=artifact, manifest=manifest, kind=KIND)
        return dict(result, status='historical_model_registered', fit_calls=2,
                    registered_models=int(inserted), model=artifact)
    finally:
        registry.release_job(key, lease)
