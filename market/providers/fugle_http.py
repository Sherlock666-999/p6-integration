import ssl
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import sqlite3
from urllib.error import HTTPError
from urllib.parse import urlsplit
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
    try:
        control = configured_control(request.get_header('X-api-key'))
    except (ValueError, OSError, sqlite3.Error):
        raise IntradayProviderError('SHARED_CONTROL_UNAVAILABLE', 60) from None
    if control is None:
        return _FUGLE_OPENER.open(request, timeout=timeout)
    return _controlled_open(control, request, timeout=timeout)


@contextmanager
def _controlled_open(control, request, *, timeout):
    from market.providers.intraday import IntradayProviderError, _retry_after_datetime, _retry_after_seconds
    import re
    parsed = urlsplit(request.full_url)
    match = re.fullmatch(r'/marketdata/v1\.0/stock/(intraday/quote|historical/candles)/([A-Za-z0-9._-]{1,12})', parsed.path)
    # Premium/previously-denied endpoints are not enabled by this quota work.
    if parsed.scheme != 'https' or parsed.netloc != 'api.fugle.tw' or not match:
        raise IntradayProviderError('SHARED_CONTROL_ENDPOINT_NOT_ALLOWED', 3600)
    try:
        token = control.reserve(symbol=match[2], scope='quote' if match[1]=='intraday/quote' else 'daily',
                                now=datetime.now(timezone.utc))
    except (ValueError, OSError, sqlite3.Error):
        raise IntradayProviderError('SHARED_CONTROL_UNAVAILABLE', 60) from None
    code, retry_until = None, None
    try:
        with _FUGLE_OPENER.open(request, timeout=timeout) as response:
            yield response
    except BaseException as error:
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
