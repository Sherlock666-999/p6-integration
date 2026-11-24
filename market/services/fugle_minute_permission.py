"""Explicit private evidence gate; public pricing is not account authorization."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,re

MINUTE_URL='https://api.fugle.tw/marketdata/v1.0/stock/intraday/candles/2330?timeframe=1&sort=asc'
SOURCE='FugleMinuteCandleProvider'


def reviewed_minute_permission(api_key,path,*,now=None,require_retention=True,allow_probe=False):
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
    if (set(doc)!=required or doc['schema']!='fugle-2330-minute-permission-v1' or doc['source_id']!=SOURCE
        or (doc['exchange'],doc['symbol'],doc['timeframe'],doc['endpoint'])!=('TWSE','2330','1',MINUTE_URL)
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
    return dict(sha256=hashlib.sha256(raw).hexdigest(),reviewed_at=reviewed,raw_retention_confirmed=doc['raw_retention_confirmed'])
