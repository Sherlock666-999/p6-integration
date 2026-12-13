"""Synthetic offline authorization cases: no market API or real credential."""
from datetime import timedelta
import hashlib
import json

import pytest

from market.services.fugle_minute_grant_review import FILENAMES, SCHEMA, record_grant
from market.services.fugle_minute_permission import minute_permission_status, reviewed_minute_permission
from tests.test_fugle_readonly_control import KEY, NOW, control
from tests.test_m1_minute_source import permission


def review(root, scope='daily', **changes):
    from market.services.fugle_readonly_control import account_id
    source = root / 'synthetic-provider-retention-evidence.txt'
    source.write_text('SYNTHETIC TEST ONLY; not a real provider approval')
    doc = dict(schema=SCHEMA, scope=scope, account_sha256=account_id(KEY),
               reviewed_at=NOW.isoformat(), expires_at=(NOW+timedelta(days=7)).isoformat(),
               operator_authorized=True, api_access_confirmed=True, raw_retention_confirmed=True,
               private_research_confirmed=True,
               evidence=[dict(file=source.name, sha256=hashlib.sha256(source.read_bytes()).hexdigest())])
    doc.update(changes)
    path = root / 'isolated-review.json'
    path.write_text(json.dumps(doc))
    return path.name


def test_daily_review_dry_run_then_install_idempotently(tmp_path):
    ledger = control(tmp_path)
    name = review(tmp_path)
    target = tmp_path / FILENAMES['daily']
    before = ledger.path.read_bytes()
    plan = record_grant(tmp_path, KEY, scope='daily', review_name=name, control=ledger, now=NOW)
    assert plan['status'] == 'review_ready' and not target.exists()
    assert not list(tmp_path.glob('v3-minute-scope-review-*'))
    result = record_grant(tmp_path, KEY, scope='daily', review_name=name, control=ledger, now=NOW, execute=True)
    assert result['status'] == 'reviewed_grant_installed' and result['requests'] == 0
    assert reviewed_minute_permission(KEY, target, now=NOW)['raw_retention_confirmed'] is True
    assert record_grant(tmp_path, KEY, scope='daily', review_name=name, control=ledger, now=NOW, execute=True)['status'] == 'existing_reviewed_grant'
    assert ledger.path.read_bytes() == before
    assert KEY not in target.read_text()


@pytest.mark.parametrize('changes', [
    {'operator_authorized': False}, {'raw_retention_confirmed': False},
    {'private_research_confirmed': False}, {'api_access_confirmed': False},
    {'account_sha256': 'b'*64}, {'scope': 'fixed'},
    {'expires_at': (NOW-timedelta(seconds=1)).isoformat()},
    {'reviewed_at': (NOW+timedelta(seconds=1)).isoformat()},
    {'evidence': []},
])
def test_unreviewed_or_wrong_scope_cannot_install(tmp_path, changes):
    ledger = control(tmp_path)
    name = review(tmp_path, **changes)
    with pytest.raises(ValueError):
        record_grant(tmp_path, KEY, scope='daily', review_name=name, control=ledger, now=NOW, execute=True)
    assert not (tmp_path / FILENAMES['daily']).exists()


def test_copied_legacy_grant_cannot_authorize_daily_scope(tmp_path):
    old = permission(tmp_path)
    copied = tmp_path / FILENAMES['daily']
    copied.write_bytes(old.read_bytes())
    assert reviewed_minute_permission(KEY, old, now=NOW)
    with pytest.raises(ValueError):
        reviewed_minute_permission(KEY, copied, now=NOW)


def test_mutated_evidence_invalidates_installed_grant(tmp_path):
    ledger = control(tmp_path)
    name = review(tmp_path)
    record_grant(tmp_path, KEY, scope='daily', review_name=name, control=ledger, now=NOW, execute=True)
    (tmp_path / 'synthetic-provider-retention-evidence.txt').write_text('changed')
    with pytest.raises(ValueError):
        reviewed_minute_permission(KEY, tmp_path / FILENAMES['daily'], now=NOW)


def test_renewal_preserves_old_grant_and_requires_later_review(tmp_path):
    ledger = control(tmp_path)
    name = review(tmp_path, scope='m1')
    record_grant(tmp_path, KEY, scope='m1', review_name=name, control=ledger, now=NOW, execute=True)
    target = tmp_path / FILENAMES['m1']
    previous = target.read_bytes()
    later = NOW+timedelta(days=1)
    name = review(tmp_path, scope='m1', reviewed_at=later.isoformat(), expires_at=(later+timedelta(days=7)).isoformat())
    record_grant(tmp_path, KEY, scope='m1', review_name=name, control=ledger, now=later, execute=True)
    assert target.read_bytes() != previous
    archives = list(tmp_path.glob('v3-minute-grant-archive-*'))
    assert len(archives) == 1 and archives[0].read_bytes() == previous
    assert reviewed_minute_permission(KEY, target, now=later, scope='m1')


def test_prior_provider_denial_requires_new_review(tmp_path):
    ledger = control(tmp_path)
    token = ledger.reserve(symbol='2330', scope='minute', now=NOW, minute_reviewed_at=NOW)
    ledger.finish(token, now=NOW+timedelta(seconds=1), error_code='UPSTREAM_HTTP_403')
    name = review(tmp_path)
    with pytest.raises(ValueError, match='provider denial'):
        record_grant(tmp_path, KEY, scope='daily', review_name=name, control=ledger,
                     now=NOW+timedelta(seconds=2), execute=True)
    assert not (tmp_path / FILENAMES['daily']).exists()


def test_display_grant_check_uses_runtime_validation_and_only_exposes_expiry(tmp_path):
    ledger = control(tmp_path)
    name = review(tmp_path)
    record_grant(tmp_path, KEY, scope='daily', review_name=name, control=ledger, now=NOW, execute=True)
    expires = NOW + timedelta(days=7)
    before = ledger.path.read_bytes()
    assert minute_permission_status(tmp_path, KEY, as_of=NOW) == {
        'm1': {'status': 'unverified'},
        'fixed': {'status': 'unverified'},
        'daily': {'status': 'verified', 'expires_at': expires.isoformat()},
    }
    assert minute_permission_status(tmp_path, KEY, as_of=expires)['daily'] == {'status': 'unverified'}
    (tmp_path / 'synthetic-provider-retention-evidence.txt').write_text('changed')
    assert minute_permission_status(tmp_path, KEY, as_of=NOW)['daily'] == {'status': 'unverified'}
    assert ledger.path.read_bytes() == before
