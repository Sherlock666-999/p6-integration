import ssl
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import sqlite3
from urllib.error import HTTPError
from urllib.parse import urlsplit, parse_qs, parse_qsl
from urllib.request import HTTPSHandler, HTTPRedirectHandler, build_opener


class RejectRedirectHandler(HTTPRedirectHandler):
    """Keep credentialed Fugle requests on their fixed origin."""

    def redirect_request(self, request, file, code, message, headers, new_url):
        return None


_FUGLE_OPENER = build_opener(
    RejectRedirectHandler(),
    HTTPSHandler(context=ssl.create_default_context()),
)


def fugle_urlopen(request, *, timeout):
    from market.services.fugle_readonly_control import configured_control
    from market.providers.intraday import IntradayProviderError
    from django.conf import settings
    try:
        control = configured_control(request.get_header('X-api-key'))
    except (ValueError, OSError, sqlite3.Error):
        raise IntradayProviderError('SHARED_CONTROL_UNAVAILABLE', 60) from None
    m1_intent = (getattr(request, 'fugle_m1_receipt', False) is True
                 or getattr(request, 'fugle_minute_probe', False) is True
                 or getattr(request, 'fugle_historical_minute', False) is True)
    benchmark_intent = getattr(request, 'fugle_benchmark_minute', False) is True
    readonly = settings.configured and getattr(settings, 'INTRADAY_READ_ONLY_CACHE', False)
    # The original non-read-only providers retain their existing control path.
    # New M1 receipt/probe requests never use that legacy fallback.
    if control is None and not readonly and not m1_intent and not benchmark_intent:
        return _FUGLE_OPENER.open(request, timeout=timeout)
    symbol, scope, reviewed_at = _request_scope(request)
    if m1_intent and scope != 'minute':
        raise IntradayProviderError('SHARED_CONTROL_ENDPOINT_NOT_ALLOWED', 3600)
    if control is None:
        if scope == 'minute' or benchmark_intent:
            raise IntradayProviderError('SHARED_CONTROL_REQUIRED', 3600)
        return _FUGLE_OPENER.open(request, timeout=timeout)
    return _controlled_open(control, request, timeout=timeout, symbol=symbol, scope=scope,reviewed_at=reviewed_at)


def _request_scope(request):
    """Fixed origin, reviewed minute intent and no historical-minute misbilling."""
    import re
    from django.conf import settings
    from market.providers.intraday import IntradayProviderError
    from market.services.fugle_minute_permission import reviewed_benchmark_permission, reviewed_minute_permission
    parsed=urlsplit(request.full_url)
    match=re.fullmatch(r'/marketdata/v1\.0/stock/(intraday/quote|historical/candles|intraday/candles)/([A-Za-z0-9._-]{1,12})',parsed.path)
    if (parsed.scheme!='https' or parsed.netloc!='api.fugle.tw' or parsed.fragment
        or request.get_method()!='GET' or request.data is not None or not match):
        raise IntradayProviderError('SHARED_CONTROL_ENDPOINT_NOT_ALLOWED',3600)
    historical_intent=getattr(request,'fugle_historical_minute',False) is True
    if getattr(request,'fugle_benchmark_minute',False) is True:
        try:
            if match.groups()!=('historical/candles','IR0001') or historical_intent:
                raise ValueError('Unreviewed benchmark intent')
            day,reviewed_at=reviewed_benchmark_permission(request.get_header('X-api-key'),
                getattr(settings,'FUGLE_IR0001_BENCHMARK_PERMISSION_FILE',None),url=request.full_url,
                now=datetime.now(timezone.utc))
        except (ValueError,TypeError,KeyError,OSError):
            raise IntradayProviderError('BLOCKED_SOURCE_PERMISSION',3600) from None
        return 'IR0001','index_minute:'+day.isoformat(),reviewed_at
    if historical_intent:
        try:
            query=parse_qsl(parsed.query,keep_blank_values=True,strict_parsing=True)
            params=dict(query)
            if (match[1]!='historical/candles' or match[2]!='2330' or len(query)!=4
                or set(params)!={'from','to','timeframe','fields'}
                or params['timeframe']!='1' or params['fields']!='open,high,low,close,volume'
                or getattr(request,'fugle_minute_probe',False) is True):
                raise ValueError('Unreviewed historical minute scope')
            first,last=date.fromisoformat(params['from']),date.fromisoformat(params['to'])
            from market.services.research_total_return import TAIPEI
            now=datetime.now(timezone.utc)
            if (params['from']!=first.isoformat() or params['to']!=last.isoformat()
                or not 0<=(last-first).days<=19 or first<date(2023,5,23)
                or last>=now.astimezone(TAIPEI).date()):
                raise ValueError('Historical minute window outside reviewed scope')
            grant=reviewed_minute_permission(request.get_header('X-api-key'),
                getattr(settings,'FUGLE_HISTORICAL_MINUTE_PERMISSION_FILE',None),
                now=now,require_retention=True,historical=True)
        except (ValueError,TypeError,KeyError,OSError):
            raise IntradayProviderError('BLOCKED_SOURCE_PERMISSION',3600) from None
        return match[2],'minute',grant['reviewed_at']
    if match[1]=='intraday/candles':
        try:
            query=parse_qsl(parsed.query,keep_blank_values=True,strict_parsing=True)
            if match[2]!='2330' or sorted(query)!=[('sort','asc'),('timeframe','1')]:
                raise ValueError('Unreviewed minute scope')
            probe_only = getattr(request, 'fugle_minute_probe', False) is True
            grant=reviewed_minute_permission(request.get_header('X-api-key'),
                getattr(settings,'FUGLE_M1_MINUTE_PERMISSION_FILE',None) if settings.configured else None,
                now=datetime.now(timezone.utc),require_retention=not probe_only,
                allow_probe=probe_only)
        except (ValueError,TypeError,KeyError,OSError):
            raise IntradayProviderError('BLOCKED_SOURCE_PERMISSION',3600) from None
        return match[2],'minute',grant['reviewed_at']
    # Historical minute access requires a separate grant; it must never consume
    # the existing daily category merely because the path starts historical/.
    if match[1]=='historical/candles' and parse_qs(parsed.query).get('timeframe',['D'])!=['D']:
        raise IntradayProviderError('SHARED_CONTROL_ENDPOINT_NOT_ALLOWED',3600)
    return match[2],'quote' if match[1]=='intraday/quote' else 'daily',None


@contextmanager
def _controlled_open(control, request, *, timeout, symbol, scope,reviewed_at=None):
    from market.providers.intraday import IntradayProviderError, _retry_after_datetime, _retry_after_seconds
    try:
        options={'minute_reviewed_at':reviewed_at,'minute_probe_only':getattr(request,'fugle_minute_probe',False) is True} if scope=='minute' or scope.startswith('index_minute:') else {}
        token = control.reserve(symbol=symbol, scope=scope,
                                now=datetime.now(timezone.utc),**options)
    except (ValueError, OSError, sqlite3.Error):
        raise IntradayProviderError('SHARED_CONTROL_UNAVAILABLE', 60) from None
    code, retry_until = None, None
    try:
        with _FUGLE_OPENER.open(request, timeout=timeout) as response:
            yield response
    except BaseException as error:
        error.fugle_request_attempted=True
        now = datetime.now(timezone.utc)
        retry = 30
        if isinstance(error, HTTPError):
            code = 'UPSTREAM_HTTP_'+str(error.code)
            if error.code in {401,403,404}: retry = 3600
            elif error.code == 429:
                retry = _retry_after_seconds(error.headers.get('Retry-After'))
                retry_until = _retry_after_datetime(error.headers.get('Retry-After'))
        elif isinstance(error, IntradayProviderError):
            code = error.code
            retry = error.retry_after_seconds if type(error.retry_after_seconds) is int and error.retry_after_seconds>0 else 30
            retry_until = error.retry_after_at
        else:
            code = 'UPSTREAM_TRANSPORT_FAILED'
        maximum = datetime.max.replace(tzinfo=timezone.utc)
        delta = maximum-now
        seconds = min(retry, delta.days*86400+delta.seconds)
        retry_until = max(now+timedelta(seconds=seconds), retry_until or now)
        raise
    finally:
        try:
            control.finish(token, now=datetime.now(timezone.utc), error_code=code, retry_until=retry_until)
        except (ValueError, OSError, sqlite3.Error):
            raise IntradayProviderError('SHARED_CONTROL_UNAVAILABLE', 60) from None
