"""Explicit local operator setup, independent scope, no provider certificate fabricated."""
from contextlib import closing
from datetime import date,datetime,time,timedelta,timezone
import hashlib,json,sqlite3
from uuid import uuid4

from django.conf import settings
from django.test.utils import override_settings
from market.providers.minute_candles import FugleMinuteCandleProvider
from market.services.fugle_minute_permission import MINUTE_URL,SOURCE,reviewed_minute_permission
from market.services.fugle_readonly_control import configured_control
from market.services.research_historical_minute_backfill import run_backfill
from market.services.research_historical_minute_proxy_inputs import warmup_status
from market.services.research_historical_minute_shadow import registered,root_path
from market.services.research_calendar import ResearchCalendarStore,validate_calendar_supplements
from market.services.research_price_store import _utc
from market.services.research_total_return import TAIPEI
from market.services.research_shadow_models import check_sha

HISTORICAL='v3-historical-minute-permission.reviewed.json'
LIVE='v3-m1-minute-permission.reviewed.json'


def account():
    control=configured_control(settings.FUGLE_API_KEY)
    if control is None or not control.path.is_file():
        raise ValueError('Existing shared account ledger required')
    with closing(sqlite3.connect(control.path.as_uri()+'?mode=ro',uri=True)) as c:
        row=c.execute('SELECT account,policy FROM control WHERE id=1').fetchone()
        denied=c.execute("SELECT MAX(finished_at) FROM request_run WHERE scope='minute' AND error_code IN ('UPSTREAM_HTTP_401','UPSTREAM_HTTP_403')").fetchone()[0]
    if row!=(control.account,control.policy):
        raise ValueError('Shared account or policy mismatch')
    return control,denied


def prepare(root,*,versions,confirm=False,clock=lambda:datetime.now(timezone.utc)):
    root=root_path(root);now=clock();_utc(now)
    if set(versions)!={3,5} or type(confirm) is not bool or now>datetime.now(timezone.utc):
        raise ValueError('Explicit versions required')
    for v in versions.values():check_sha(v)
    runs=registered(root,now)
    missing=[h for h,v in versions.items() if (h,v) not in runs]
    result=dict(scope='TWSE2330',research_only=True,servable=False,requests=0,
        missing_model_horizons=missing,live_permission_ready=False,warmup=None)
    if missing:
        return dict(result,status='blocked_pinned_models')
    control,denied=account()
    key=settings.FUGLE_API_KEY;historical=root/HISTORICAL;live=root/LIVE
    grant=reviewed_minute_permission(key,historical,now=now,historical=True)
    if denied and _utc(grant['reviewed_at'])<=denied:
        return dict(result,status='blocked_previous_provider_denial')
    history=json.loads(historical.read_text(encoding='utf-8-sig'))
    if live.is_symlink():
        raise ValueError('Live permission alias rejected')
    if not live.exists() and confirm:
        # The operator confirms the separate intraday scope explicitly. Do not
        # silently turn historical access into intraday access or renew expiry.
        body=('Operator attestation, not provider-issued evidence. Explicitly confirms '
              'TWSE2330 intraday minute access, private retention and research use. '
              'Historical account-bound grant SHA256: '+grant['sha256']+'\nRecorded at: '+_utc(now)).encode()
        evidence=root/('intraday-operator-attestation-'+uuid4().hex+'.txt')
        with evidence.open('xb') as f:f.write(body)
        doc=dict(schema='fugle-2330-minute-permission-v1',source_id=SOURCE,exchange='TWSE',
            symbol='2330',timeframe='1',endpoint=MINUTE_URL,account_sha256=control.account,
            api_access_confirmed=True,operator_probe_authorized=False,raw_retention_confirmed=True,
            private_research_confirmed=True,reviewed_at=_utc(now),expires_at=history['expires_at'],
            evidence=[dict(file=evidence.name,sha256=hashlib.sha256(body).hexdigest())])
        with live.open('x',encoding='utf-8') as stream:json.dump(doc,stream,sort_keys=True)
    if live.exists():
        permission=reviewed_minute_permission(key,live,now=now)
        if denied and _utc(permission['reviewed_at'])<=denied:
            return dict(result,status='blocked_previous_provider_denial')
        result.update(live_permission_ready=True,permission_expires_at=json.loads(
            live.read_text(encoding='utf-8-sig'))['expires_at'])
    local=now.astimezone(TAIPEI)
    calendar=ResearchCalendarStore(root/'v3-calendar-observations.sqlite3')
    if not calendar.path.is_file():
        return dict(result,status='blocked_calendar')
    first=local.date()+(timedelta(days=1) if local.time()>=time(12,29,10) else timedelta())
    cal=calendar.sessions_as_of(exchange='TWSE',since=first,until=first+timedelta(days=7),prediction_at=now)
    if cal['status']!='available' or not cal['sessions']:
        return dict(result,status='blocked_calendar')
    for source in cal['sources']:validate_calendar_supplements(source,as_of=now)
    day=cal['sessions'][0];result['next_session']=day.isoformat()
    result['warmup']=warmup_status(root,day=day,as_of=now)
    result['status']=('ready_for_next_live_slot' if result['live_permission_ready']
        and result['warmup']['status']=='warmup_ready' else 'local_setup_pending')
    return result


def fill_warmup(root,ready):
    """One bounded request before the live window; never collect a past signal."""
    if ready['status']!='warmup_missing' or not ready['missing_dates']:
        return dict(status=ready['status'],requests=0)
    control,denied=account()
    key=settings.FUGLE_API_KEY;grant_path=root/HISTORICAL
    now=datetime.now(timezone.utc)
    grant=reviewed_minute_permission(key,grant_path,now=now,historical=True)
    if denied and _utc(grant['reviewed_at'])<=denied:
        return dict(status='blocked_previous_provider_denial',requests=0)
    # Only the missing completed dates; do not consume the next live slot's budget.
    first=date.fromisoformat(ready['missing_dates'][0]);last=date.fromisoformat(ready['missing_dates'][-1])
    with override_settings(FUGLE_HISTORICAL_MINUTE_PERMISSION_FILE=grant_path):
        result=run_backfill(root,first=first,last=last,execute=True,max_requests=1,
            provider=FugleMinuteCandleProvider(key),permission_sha256=grant['sha256'],
            spacing=control.options['spacing_seconds'])
    return dict(status='warmup_backfill_'+result['status'],requests=result['requests'],warmup_backfill=result)
