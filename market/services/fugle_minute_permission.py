"""Explicit private evidence gate; public pricing is not account authorization."""
from datetime import date,datetime,time,timedelta,timezone
from pathlib import Path
import hashlib,json,re

MINUTE_URL='https://api.fugle.tw/marketdata/v1.0/stock/intraday/candles/2330?timeframe=1&sort=asc'
SOURCE='FugleMinuteCandleProvider'
AFTER_CLOSE_CAPTURE_START = time(20, 10)
HISTORICAL_MINUTE_URL='https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/2330'
HISTORICAL_SCHEMA='fugle-2330-historical-minute-permission-v1'


def reviewed_minute_permission(api_key,path,*,now=None,require_retention=True,allow_probe=False,historical=False,scope=None):
    """Read only. No credential, provider request or quota reservation is made."""
    from market.services.fugle_readonly_control import account_id
    from market.services.research_price_store import _utc
    now=now or datetime.now(timezone.utc);_utc(now)
    if not path:raise ValueError('BLOCKED_SOURCE_PERMISSION')
    path=Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size>16384:
        raise ValueError('BLOCKED_SOURCE_PERMISSION')
    raw=path.read_bytes();doc=json.loads(raw.decode('utf-8-sig'))
    required={'schema','source_id','exchange','symbol','timeframe','endpoint','account_sha256',
        'api_access_confirmed','operator_probe_authorized','raw_retention_confirmed','private_research_confirmed','reviewed_at','expires_at','evidence'}
    if historical:
        required.add('operator_historical_scope_attested')
        if doc.get('operator_historical_scope_attested') is not True or allow_probe:
            raise ValueError('BLOCKED_SOURCE_PERMISSION')
    schema=HISTORICAL_SCHEMA if historical else 'fugle-2330-minute-permission-v1'
    endpoint=HISTORICAL_MINUTE_URL if historical else MINUTE_URL
    if (set(doc)!=required or doc['schema']!=schema or doc['source_id']!=SOURCE
        or (doc['exchange'],doc['symbol'],doc['timeframe'],doc['endpoint'])!=('TWSE','2330','1',endpoint)
        or doc['account_sha256']!=account_id(api_key)
        or any(type(doc[k]) is not bool for k in ('api_access_confirmed','operator_probe_authorized','raw_retention_confirmed','private_research_confirmed'))
        or doc['private_research_confirmed'] is not True
        or not (doc['api_access_confirmed'] is True or (allow_probe and doc['operator_probe_authorized'] is True))
        or (require_retention and doc['raw_retention_confirmed'] is not True)):
        raise ValueError('BLOCKED_SOURCE_PERMISSION')
    reviewed=datetime.fromisoformat(doc['reviewed_at']);expires=datetime.fromisoformat(doc['expires_at'])
    _utc(reviewed);_utc(expires)
    if not reviewed<=now<expires or not isinstance(doc['evidence'],list) or not 1<=len(doc['evidence'])<=4:
        raise ValueError('BLOCKED_SOURCE_PERMISSION')
    for item in doc['evidence']:
        if (set(item)!={'file','sha256'} or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',item['file'])
            or not re.fullmatch('[a-f0-9]{64}',item['sha256'])):raise ValueError('BLOCKED_SOURCE_PERMISSION')
        evidence=path.parent/item['file']
        if (evidence.is_symlink() or not evidence.is_file() or evidence.stat().st_size>1000000
            or hashlib.sha256(evidence.read_bytes()).hexdigest()!=item['sha256']):
            raise ValueError('BLOCKED_SOURCE_PERMISSION')
    # New daily capture must have an independently scoped evidence review.
    # Keep existing M1/fixed/historical grant contracts unchanged by default.
    from market.services.fugle_minute_grant_review import FILENAMES, validate_scope_review
    if scope is None and path.name == FILENAMES['daily']:
        scope='daily'
    if scope is not None:
        if historical or scope not in FILENAMES:
            raise ValueError('BLOCKED_SOURCE_PERMISSION')
        validate_scope_review(api_key,path,doc,scope=scope,now=now)
    return dict(sha256=hashlib.sha256(raw).hexdigest(), reviewed_at=reviewed, expires_at=expires,
                raw_retention_confirmed=doc['raw_retention_confirmed'])


def minute_permission_status(root, api_key, *, as_of):
    """Only expose outcomes and expiry for the three operational grant checks."""
    from market.services.fugle_minute_grant_review import FILENAMES

    status = {}
    for scope, filename in FILENAMES.items():
        try:
            grant = reviewed_minute_permission(api_key, Path(root) / filename, now=as_of)
            status[scope] = {"status": "verified", "expires_at": grant["expires_at"].isoformat()}
        except (OSError, ValueError, TypeError, KeyError):
            status[scope] = {"status": "unverified"}
    return status


def record_historical_permission(api_key, current, destination, *, confirmed, now=None):
    """Record an explicit local operator attestation; never invent provider evidence."""
    from market.services.research_price_store import _utc
    now=now or datetime.now(timezone.utc)
    _utc(now)
    if confirmed is not True:
        raise ValueError('Explicit historical access and private retention attestation required')
    current,destination=Path(current),Path(destination)
    if current.parent.resolve()!=destination.parent.resolve() or destination.is_symlink():
        raise ValueError('Keep separately scoped grant beside the reviewed evidence')
    reviewed_minute_permission(api_key,current,now=now)
    if destination.exists():
        return reviewed_minute_permission(api_key,destination,now=now,historical=True)
    doc=json.loads(current.read_text(encoding='utf-8-sig'))
    # Reuse the account-bound evidence, explicitly distinguish the operator's
    # separate historical scope attestation from a provider certificate.
    doc.update(schema=HISTORICAL_SCHEMA,endpoint=HISTORICAL_MINUTE_URL,
               operator_historical_scope_attested=True,operator_probe_authorized=False,
               reviewed_at=_utc(now))
    encoded=json.dumps(doc,sort_keys=True,separators=(',',':'),allow_nan=False)
    with destination.open('x',encoding='utf-8') as stream:
        stream.write(encoded)
    return reviewed_minute_permission(api_key,destination,now=now,historical=True)


def reviewed_benchmark_permission(api_key,path,*,url,now):
    """Verify a separate dated private IR0001 acquisition scope."""
    from market.services.fugle_readonly_control import account_id
    from market.services.research_return_evidence import fugle_total_return_url
    from market.services.research_total_return import TAIPEI

    if not path:
        raise ValueError('Reviewed benchmark permission required')
    path=Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size>16_384:
        raise ValueError('Invalid benchmark permission document')
    doc=json.loads(path.read_text(encoding='utf-8-sig'))
    if (set(doc)!={'schema','account_sha256','trade_dates','operator_private_retention_confirmed','reviewed_at','expires_at'}
            or doc['schema']!='fugle-ir0001-benchmark-permission-v1'
            or doc['account_sha256']!=account_id(api_key) or doc['operator_private_retention_confirmed'] is not True
            or not isinstance(doc['trade_dates'],list) or not 1<=len(doc['trade_dates'])<=128):
        raise ValueError('Unreviewed benchmark account or date list')
    first=datetime.fromisoformat(doc['reviewed_at'])
    expiry=datetime.fromisoformat(doc['expires_at'])
    if (first.utcoffset() is None or expiry.utcoffset() is None or not first<=now<expiry
            or expiry-first>timedelta(days=7)):
        raise ValueError('Benchmark permission clock invalid or expired')
    days=tuple(date.fromisoformat(day) for day in doc['trade_dates'])
    today=now.astimezone(TAIPEI).date()
    if len(set(days))!=len(days) or any(not date(2023,5,23)<=day<today for day in days):
        raise ValueError('Unreviewed benchmark session dates')
    for day in days:
        if url==fugle_total_return_url(day):
            return day,first
    raise ValueError('Benchmark URL outside the reviewed date list')
