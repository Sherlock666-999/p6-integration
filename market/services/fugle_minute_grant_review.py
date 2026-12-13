"""Local evidence-bound minute-grant review. No provider calls or quota writes.

An operator's consent is not evidence of the provider's rights. A human/local
reviewer must examine the actual account and applicable retention terms.
This code verifies the recorded scope and bytes, not the legal conclusions.
"""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from market.services.fugle_readonly_control import account_id
from market.services.research_price_store import _utc

SCHEMA = 'fugle-2330-scoped-minute-review-v1'
FILENAMES = {
    'm1': 'v3-m1-minute-permission.reviewed.json',
    'fixed': 'v3-2330-preview-followup-permission.reviewed.json',
    'daily': 'v3-2330-daily-followup-permission.reviewed.json',
}
REVIEW_FIELDS = {'schema', 'scope', 'account_sha256', 'reviewed_at', 'expires_at',
                 'operator_authorized', 'api_access_confirmed', 'raw_retention_confirmed',
                 'private_research_confirmed', 'evidence'}


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _read(root, name, limit):
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', name):
        raise ValueError('Invalid private evidence filename')
    path = root / name
    if path.is_symlink() or not path.is_file() or path.resolve().parent != root:
        raise ValueError('Private evidence unavailable')
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    if not raw or len(raw) > limit:
        raise ValueError('Private evidence size invalid')
    return raw


def _review(root, raw, api_key, scope, now):
    doc = json.loads(raw.decode('utf-8-sig'))
    if (not isinstance(doc, dict) or set(doc) != REVIEW_FIELDS
            or doc['schema'] != SCHEMA or doc['scope'] != scope
            or doc['account_sha256'] != account_id(api_key)
            or any(doc[k] is not True for k in ('operator_authorized', 'api_access_confirmed',
                'raw_retention_confirmed', 'private_research_confirmed'))):
        raise ValueError('Independent scoped account and retention review required')
    reviewed, expires = (datetime.fromisoformat(doc[k]) for k in ('reviewed_at', 'expires_at'))
    _utc(reviewed); _utc(expires); _utc(now)
    if not reviewed <= now < expires:
        raise ValueError('Review is future dated or expired')
    items = doc['evidence']
    if not isinstance(items, list) or not 1 <= len(items) <= 3:
        raise ValueError('Account/retention evidence required')
    names = set()
    for item in items:
        if (not isinstance(item, dict) or set(item) != {'file', 'sha256'}
                or not isinstance(item['file'], str) or item['file'] in names
                or item['file'] in FILENAMES.values()
                or item['file'].startswith('v3-minute-scope-review-')
                or not isinstance(item['sha256'], str)
                or not re.fullmatch(r'[a-f0-9]{64}', item['sha256'])
                or _sha(_read(root, item['file'], 1_000_000)) != item['sha256']):
            raise ValueError('Independent evidence missing, copied grant, or digest mismatch')
        names.add(item['file'])
    return doc, reviewed, expires


def validate_scope_review(api_key, grant_path, grant, *, scope, now):
    """Reject a renamed legacy grant in the independently authorized daily mode."""
    root = Path(grant_path).parent.resolve()
    reviews = [item for item in grant['evidence']
               if item['file'].startswith('v3-minute-scope-review-')]
    if len(reviews) != 1:
        raise ValueError('BLOCKED_SOURCE_PERMISSION')
    item = reviews[0]
    raw = _read(root, item['file'], 16_384)
    if item['file'] != 'v3-minute-scope-review-' + _sha(raw) + '.json' or item['sha256'] != _sha(raw):
        raise ValueError('BLOCKED_SOURCE_PERMISSION')
    doc, reviewed, expires = _review(root, raw, api_key, scope, now)
    if (datetime.fromisoformat(grant['reviewed_at']) != reviewed
            or datetime.fromisoformat(grant['expires_at']) != expires
            or [i for i in grant['evidence'] if i != item] != doc['evidence']):
        raise ValueError('BLOCKED_SOURCE_PERMISSION')


def _ledger_review(control, reviewed):
    # Opening the existing ledger read-only must not consume or reset quota.
    if control is None or not control.path.is_file():
        raise ValueError('Existing shared account ledger required')
    with closing(sqlite3.connect(control.path.as_uri() + '?mode=ro', uri=True, timeout=2)) as con:
        row = con.execute('SELECT account, policy FROM control WHERE id=1').fetchone()
        if row != (control.account, control.policy):
            raise ValueError('Shared account or policy mismatch')
        denied = con.execute("""SELECT MAX(finished_at) FROM request_run WHERE scope='minute'
            AND error_code IN ('UPSTREAM_HTTP_401','UPSTREAM_HTTP_403')""").fetchone()[0]
        if denied and _utc(reviewed) <= denied:
            raise ValueError('New actual review required following provider denial')


def _write_once(path, raw):
    if path.exists() or path.is_symlink():
        if path.is_symlink() or not path.is_file() or path.read_bytes() != raw:
            raise ValueError('Immutable review evidence differs')
        return
    with path.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def record_grant(root, api_key, *, scope, review_name, control, execute=False, now=None):
    """Validate and optionally install a reviewed grant; never infer an expiry.

    The caller must supply a local review of actual evidence. Existing grants
    are archived by digest before atomic replacement; review is never automatic.
    """
    from market.services.fugle_minute_permission import MINUTE_URL, SOURCE, reviewed_minute_permission
    from market.services.research_2330_evening_cycle import process_lock

    root = Path(root).resolve()
    supplied_clock = now
    now = now or datetime.now(timezone.utc)
    if scope not in FILENAMES or not root.is_dir() or type(execute) is not bool:
        raise ValueError('Existing private root and explicit scope required')
    raw = _read(root, review_name, 16_384)
    doc, reviewed, expires = _review(root, raw, api_key, scope, now)
    _ledger_review(control, reviewed)
    review_digest = _sha(raw)
    bound_name = 'v3-minute-scope-review-' + review_digest + '.json'
    grant = dict(schema='fugle-2330-minute-permission-v1', source_id=SOURCE, exchange='TWSE',
        symbol='2330', timeframe='1', endpoint=MINUTE_URL, account_sha256=account_id(api_key),
        api_access_confirmed=True, operator_probe_authorized=False, raw_retention_confirmed=True,
        private_research_confirmed=True, reviewed_at=_utc(reviewed), expires_at=_utc(expires),
        evidence=doc['evidence'] + [dict(file=bound_name, sha256=review_digest)])
    encoded = json.dumps(grant, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    target = root / FILENAMES[scope]
    result = dict(status='review_ready', scope=scope, reviewed_at=_utc(reviewed),
                  expires_at=_utc(expires), requests=0, quota_writes=0, mysql_writes=0,
                  task_changes=0, research_only=True, servable=False)
    if not execute:
        return result
    with process_lock(root / 'v3-2330-minute-grant-review.lock') as locked:
        if not locked:
            raise ValueError('Another grant review is active')
        # Recheck bytes, actual clock and shared account before installing.
        # A supplied synthetic test clock is only used by isolated service tests.
        effective = supplied_clock or datetime.now(timezone.utc)
        if _read(root, review_name, 16_384) != raw:
            raise ValueError('Review changed during install')
        _review(root, raw, api_key, scope, effective)
        _ledger_review(control, reviewed)
        if target.is_symlink():
            raise ValueError('Grant target alias forbidden')
        if target.exists():
            previous = _read(root, target.name, 16_384)
            if previous == encoded:
                reviewed_minute_permission(api_key, target, now=effective, scope=scope)
                return dict(result, status='existing_reviewed_grant')
            previous_doc = json.loads(previous.decode('utf-8-sig'))
            prior = datetime.fromisoformat(previous_doc['reviewed_at'])
            _utc(prior)
            if (previous_doc.get('account_sha256') != account_id(api_key) or reviewed <= prior):
                raise ValueError('A newer actual review for the same account is required')
            _write_once(root / ('v3-minute-grant-archive-' + _sha(previous) + '.json'), previous)
        _write_once(root / bound_name, raw)
        pending = root / ('v3-minute-grant-pending-' + uuid4().hex + '.json')
        try:
            _write_once(pending, encoded)
            reviewed_minute_permission(api_key, pending, now=effective, scope=scope)
            os.replace(pending, target)
        finally:
            if pending.exists():
                pending.unlink()
        return dict(result, status='reviewed_grant_installed')
