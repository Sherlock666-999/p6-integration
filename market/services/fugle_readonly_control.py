"""Persistent account budget for explicitly read-only Fugle workers, without ORM.

Initialization is an explicit, stopped-client handoff. Opening/reserving never
creates a missing ledger or resets a cooldown. No credential or payload is saved.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from market.services.research_price_store import _utc


VERSION = 'readonly-provider-control-v1'
_POLICY_LIMITS = {'per_minute': (1, 60), 'spacing_seconds': (1, 60),
                  'active_symbols': (1, 500), 'active_seconds': (30, 3600), 'lease_seconds': (31, 60)}
_SCHEMA = '''
CREATE TABLE control (
 id INTEGER PRIMARY KEY CHECK(id=1), account TEXT NOT NULL, policy TEXT NOT NULL,
 seeded_at TEXT NOT NULL, handoff_sha256 TEXT NOT NULL, last_clock TEXT NOT NULL,
 next_request_at TEXT NOT NULL, backoff_until TEXT NOT NULL,
 window_start TEXT NOT NULL, requests_in_window INTEGER NOT NULL,
 lease_token TEXT, lease_until TEXT, last_error TEXT
);
CREATE TABLE active_symbol (symbol TEXT PRIMARY KEY, active_until TEXT NOT NULL);
CREATE TABLE request_run (
 token TEXT PRIMARY KEY, symbol TEXT NOT NULL, scope TEXT NOT NULL,
 started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL, error_code TEXT
);
'''


def account_id(api_key):
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError('Nonempty account credential required, never persisted')
    return hashlib.sha256(api_key.strip().encode()).hexdigest()


def _policy(policy):
    if set(policy) != set(_POLICY_LIMITS) or any(
            type(policy[k]) is not int or not lo <= policy[k] <= hi
            for k, (lo, hi) in _POLICY_LIMITS.items()):
        raise ValueError('Invalid immutable shared request policy')
    return json.dumps(dict(version=VERSION, **policy), sort_keys=True)


class ReadonlyProviderControl:
    def __init__(self, path, *, account, policy):
        self.path = Path(path).resolve()
        if not re.fullmatch(r'[0-9a-f]{64}', account):
            raise ValueError('Account fingerprint required')
        self.account, self.policy = account, _policy(policy)
        self.options = dict(policy)

    @contextmanager
    def _connection(self):
        # mode=rw is deliberate: deletion/restart cannot manufacture fresh quota.
        connection = sqlite3.connect(self.path.as_uri()+'?mode=rw', uri=True, timeout=2)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                connection.execute('BEGIN IMMEDIATE')
                row = connection.execute('SELECT * FROM control WHERE id=1').fetchone()
                if row is None or row['account'] != self.account or row['policy'] != self.policy:
                    raise ValueError('Shared account or policy mismatch; stopped-client handoff required')
                yield connection, row
        finally:
            connection.close()

    def bootstrap(self, *, now, prior_backoff_until, prior_next_request_at, handoff_sha256):
        """Create once after all legacy clients stop; preserve known restrictions.

        Quarantine a complete request window and active-symbol TTL to drain any
        unobservable old in-memory activity. Never open an existing file here.
        """
        now_text = _utc(now)
        if not re.fullmatch(r'[0-9a-f]{64}', handoff_sha256):
            raise ValueError('Audited handoff checksum required')
        not_before = max(now + timedelta(seconds=max(60, self.options['active_seconds'])),
                         prior_backoff_until or now, prior_next_request_at or now)
        until = _utc(not_before)
        # Exclusive filesystem creation prevents an operator from reseeding state.
        with self.path.open('xb'):
            pass
        connection = sqlite3.connect(self.path)
        try:
            with connection:
                connection.executescript(_SCHEMA)
                connection.execute('INSERT INTO control VALUES (1,?,?,?,?,?,?,?,?,?,NULL,NULL,NULL)',
                    (self.account, self.policy, now_text, handoff_sha256, now_text, until, until,
                     _utc(now.replace(second=0, microsecond=0)), 0))
        finally:
            connection.close()

    def _minute_allowed(self, symbol, now):
        return symbol == '2330'

    def reserve(self, *, symbol, scope, now,minute_reviewed_at=None,minute_probe_only=False):
        from market.providers.intraday import IntradayProviderError
        benchmark=bool(re.fullmatch(r'index_minute:\d{4}-\d{2}-\d{2}',scope))
        if (not re.fullmatch(r'[A-Za-z0-9._-]{1,12}', symbol)
                or (benchmark and (symbol!='IR0001' or minute_probe_only or minute_reviewed_at is None))
                or (not benchmark and scope not in {'quote','daily','minute'})
                or (scope=='minute' and not self._minute_allowed(symbol, now))):
            raise ValueError('Unsupported controlled Fugle request')
        at = _utc(now)
        now = now.astimezone(timezone.utc)
        with self._connection() as (connection, row):
            if benchmark:
                reviewed=_utc(minute_reviewed_at)
                if reviewed>at:
                    raise ValueError('Benchmark permission is from the future')
                denied=connection.execute("""SELECT MAX(finished_at) FROM request_run WHERE scope LIKE 'index_minute:%'
                    AND error_code IN ('UPSTREAM_HTTP_401','UPSTREAM_HTTP_403')""").fetchone()[0]
                if denied and reviewed<=denied:
                    raise IntradayProviderError('BLOCKED_SOURCE_PERMISSION',3600)
                used=connection.execute("SELECT 1 FROM request_run WHERE scope=? AND started_at>=? LIMIT 1",(scope,reviewed)).fetchone()
                if used:
                    raise IntradayProviderError('BENCHMARK_SESSION_ALREADY_ATTEMPTED',3600)
            if scope=='minute':
                if minute_probe_only:
                    if minute_reviewed_at is None:raise ValueError('Reviewed one-shot probe required')
                    used=connection.execute("SELECT 1 FROM request_run WHERE scope='minute' AND started_at>=? LIMIT 1",(_utc(minute_reviewed_at),)).fetchone()
                    if used:raise IntradayProviderError('MINUTE_PROBE_ALREADY_ATTEMPTED',3600)
                denied=connection.execute("SELECT MAX(finished_at) FROM request_run WHERE scope='minute' AND error_code IN ('UPSTREAM_HTTP_401','UPSTREAM_HTTP_403')").fetchone()[0]
                if denied and (minute_reviewed_at is None or _utc(minute_reviewed_at)<=denied):
                    raise IntradayProviderError('BLOCKED_SOURCE_PERMISSION',3600)
            if at < row['last_clock']:
                raise IntradayProviderError('SHARED_CONTROL_CLOCK_REVERSED', 60)
            until = max(row['next_request_at'], row['backoff_until'], row['lease_until'] or at)
            if until > at:
                delay = datetime.fromisoformat(until)-now
                raise IntradayProviderError('SHARED_PROVIDER_COOLDOWN',
                    max(1, delay.days*86400+delay.seconds+bool(delay.microseconds)))
            connection.execute('DELETE FROM active_symbol WHERE active_until<=?', (at,))
            active = connection.execute('SELECT 1 FROM active_symbol WHERE symbol=?', (symbol,)).fetchone()
            count = connection.execute('SELECT COUNT(*) FROM active_symbol').fetchone()[0]
            if not active and count >= self.options['active_symbols']:
                raise IntradayProviderError('ACTIVE_SYMBOL_LIMIT', self.options['active_seconds'])
            window = now.replace(second=0, microsecond=0)
            window_text = _utc(window)
            requests = row['requests_in_window'] if row['window_start'] == window_text else 0
            if requests >= self.options['per_minute']:
                delay = window+timedelta(minutes=1)-now
                raise IntradayProviderError('UPSTREAM_RATE_LIMITED', max(1, delay.seconds+bool(delay.microseconds)))
            token = uuid4().hex
            connection.execute('INSERT INTO active_symbol VALUES (?,?) ON CONFLICT(symbol) '
                'DO UPDATE SET active_until=excluded.active_until',
                (symbol, _utc(now+timedelta(seconds=self.options['active_seconds']))))
            connection.execute('UPDATE control SET last_clock=?,next_request_at=?,window_start=?, '
                'requests_in_window=?,lease_token=?,lease_until=? WHERE id=1',
                (at, _utc(now+timedelta(seconds=self.options['spacing_seconds'])), window_text,
                 requests+1, token, _utc(now+timedelta(seconds=self.options['lease_seconds']))))
            connection.execute('INSERT INTO request_run VALUES (?,?,?,?,NULL,?,NULL)',
                               (token, symbol, scope, at, 'reserved'))
            return token

    def finish(self, token, *, now, error_code=None, retry_until=None):
        at = _utc(now)
        if error_code is not None and not re.fullmatch(r'[A-Z0-9_]{1,64}', error_code):
            raise ValueError('Only sanitized error codes may be recorded')
        until = _utc(retry_until) if retry_until else at
        with self._connection() as (connection, row):
            request = connection.execute('SELECT status FROM request_run WHERE token=?', (token,)).fetchone()
            if request is None or request['status'] != 'reserved':
                raise ValueError('Unknown or already finalized request lease')
            # A late failure still extends the account cooldown, but cannot
            # release a newer in-flight request's lease or erase its state.
            connection.execute('UPDATE request_run SET finished_at=?,status=?,error_code=? WHERE token=?',
                (at, 'failed' if error_code else 'received', error_code, token))
            connection.execute('UPDATE control SET last_clock=?,backoff_until=?,last_error=? WHERE id=1',
                (max(at, row['last_clock']), max(until, row['backoff_until']), error_code or row['last_error']))
            if row['lease_token'] == token:
                connection.execute('UPDATE control SET lease_token=NULL,lease_until=NULL WHERE id=1')


def configured_control(api_key):
    """Only explicit SQL-read-only settings can opt in; construction makes no file."""
    from django.conf import settings
    if not settings.configured:
        return None
    path = getattr(settings, 'FUGLE_READONLY_CONTROL_PATH', None)
    if not path:
        return None
    if not getattr(settings, 'INTRADAY_READ_ONLY_CACHE', False):
        raise ValueError('Shared read-only ledger requires formal SQL read-only mode')
    return ReadonlyProviderControl(path, account=account_id(api_key), policy={
        'per_minute': settings.INTRADAY_MAX_REQUESTS_PER_MINUTE,
        'spacing_seconds': settings.INTRADAY_MIN_REQUEST_INTERVAL_SECONDS,
        'active_symbols': settings.INTRADAY_MAX_ACTIVE_SYMBOLS,
        'active_seconds': settings.INTRADAY_ACTIVE_SYMBOL_SECONDS,
        'lease_seconds': 60,
    })
