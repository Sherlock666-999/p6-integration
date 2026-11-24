"""Isolated account-bound setup; confirmation never makes a live request."""
from datetime import timedelta
import json,sqlite3
from django.test import override_settings
from market.services import research_historical_minute_proxy_setup as setup
from market.services.fugle_minute_permission import reviewed_minute_permission
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_price_store import _utc
from tests.test_fugle_readonly_control import control,settings_for,NOW,KEY
from tests.test_research_historical_minute_backfill import make_grant


def test_explicit_live_scope_preserves_expiry_and_existing_ledger(tmp_path,monkeypatch):
    _,grant=make_grant(tmp_path)
    grant.rename(tmp_path/setup.HISTORICAL)
    item=control(tmp_path)
    now=NOW+timedelta(minutes=1)
    versions={3:'a'*64,5:'b'*64}
    monkeypatch.setattr(setup,'registered',lambda *a:{(h,v):None for h,v in versions.items()})
    calendar=ResearchCalendarStore(tmp_path/'v3-calendar-observations.sqlite3')
    calendar.initialize()
    calendar.append_calendar(dict(exchange='TWSE',year=2026,closed_dates=[],
        source_url='https://www.twse.com.tw/synthetic-calendar',fetched_at=_utc(NOW)),observed_at=NOW)
    monkeypatch.setattr(setup,'warmup_status',lambda *a,**k:dict(status='warmup_ready',missing_dates=[]))
    before=item.path.read_bytes()
    with settings_for(item),override_settings(FUGLE_API_KEY=KEY):
        result=setup.prepare(tmp_path,versions=versions,clock=lambda:now)
        assert result['status']=='local_setup_pending' and not (tmp_path/setup.LIVE).exists()
        result=setup.prepare(tmp_path,versions=versions,confirm=True,clock=lambda:now)
        assert result['status']=='ready_for_next_live_slot' and result['requests']==0
        permission=reviewed_minute_permission(KEY,tmp_path/setup.LIVE,now=now)
        assert permission['reviewed_at']==now
        live=(tmp_path/setup.LIVE).read_bytes()
        assert json.loads(live)['expires_at']==json.loads((tmp_path/setup.HISTORICAL).read_bytes())['expires_at']
        assert setup.prepare(tmp_path,versions=versions,confirm=True,clock=lambda:now)['live_permission_ready']
        assert (tmp_path/setup.LIVE).read_bytes()==live
    assert item.path.read_bytes()==before


def test_prior_denial_is_not_overridden(tmp_path,monkeypatch):
    _,grant=make_grant(tmp_path)
    grant.rename(tmp_path/setup.HISTORICAL)
    item=control(tmp_path)
    token=item.reserve(symbol='2330',scope='minute',now=NOW,minute_reviewed_at=NOW-timedelta(days=1))
    item.finish(token,now=NOW+timedelta(seconds=1),error_code='UPSTREAM_HTTP_403')
    versions={3:'a'*64,5:'b'*64}
    monkeypatch.setattr(setup,'registered',lambda *a:{(h,v):None for h,v in versions.items()})
    with settings_for(item),override_settings(FUGLE_API_KEY=KEY):
        result=setup.prepare(tmp_path,versions=versions,confirm=True,clock=lambda:NOW+timedelta(minutes=1))
    assert result['status']=='blocked_previous_provider_denial'
    assert not (tmp_path/setup.LIVE).exists()
    with sqlite3.connect(item.path) as c:
        assert c.execute('SELECT COUNT(*) FROM request_run').fetchone()[0]==1
