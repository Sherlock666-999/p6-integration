"""Single-process Fugle cache for explicit SQL-read-only acceptance only."""
from collections import deque
from datetime import datetime,timedelta,timezone as datetime_timezone
from threading import RLock

from django.conf import settings
from django.utils import timezone
from market.models import IntradayQuoteCache
from market.providers.intraday import IntradayProviderError

_lock=RLock()
_cache={}
_requests=deque()
_retry={}
_busy=set()
_next=None
_backoff=None


def reset():
    global _next,_backoff
    with _lock:
        _cache.clear();_requests.clear();_retry.clear();_busy.clear();_next=None;_backoff=None


def get_quote(instrument,provider,now):
    from market.services.intraday import IntradayResult,_confirmed_close_until,_market_state,_TAIPEI
    global _next,_backoff
    if provider.name!='FugleRestProvider' or provider.data_mode!='realtime':
        raise IntradayProviderError('READ_ONLY_ACCEPTANCE_REQUIRES_FUGLE',0)
    key=(instrument.exchange,instrument.symbol)
    def result(status,error=None,retry=None):
        return IntradayResult(_cache.get(key),status,error,retry,data_mode='realtime',source=provider.name)
    with _lock:
        cached=_cache.get(key)
        if cached and cached.last_error_code is None and (
            cached.expires_at>now or _confirmed_close_until(cached,now) is not None):
            return result('cached')
        until=max([value for value in (_retry.get(key),_backoff,_next) if value is not None],default=now)
        if until>now: return result('cooldown',getattr(cached,'last_error_code',None),max(1,int((until-now).total_seconds())+1))
        if key in _busy: return result('busy',retry=1)
        while _requests and _requests[0]<=now-timedelta(minutes=1): _requests.popleft()
        if len(_requests)>=settings.INTRADAY_MAX_REQUESTS_PER_MINUTE: return result('rate_limited',retry=60)
        if key not in _cache and len(_cache)>=settings.INTRADAY_MAX_ACTIVE_SYMBOLS:
            return result('active_symbol_limit',retry=60)
        _busy.add(key);_requests.append(now)
        _next=now+timedelta(seconds=settings.INTRADAY_MIN_REQUEST_INTERVAL_SECONDS)
    try:
        quote=provider.fetch_quote(instrument.symbol)
        fetched=timezone.now()
        with _lock:
            cached=_cache.get(key)
            if cached and (quote.provider_asof<cached.provider_asof or quote.provider_date<cached.provider_date
                or quote.last_trade_at and cached.last_trade_at and quote.last_trade_at<cached.last_trade_at):
                raise IntradayProviderError('STALE_RESPONSE',settings.INTRADAY_STALE_RESPONSE_BACKOFF_SECONDS)
            if quote.symbol!=instrument.symbol or quote.provider_asof>fetched+timedelta(seconds=5):
                raise IntradayProviderError('UPSTREAM_FORMAT_ERROR',30)
            current=IntradayQuoteCache(instrument=instrument,source=provider.name,data_mode='realtime',
                provider_date=quote.provider_date,provider_asof=quote.provider_asof,
                last_trade_price=quote.last_trade_price,last_trade_at=quote.last_trade_at,
                trade_date=timezone.localtime(quote.last_trade_at,_TAIPEI).date() if quote.last_trade_at else None,
                fetched_at=fetched,expires_at=fetched+timedelta(seconds=settings.INTRADAY_QUOTE_TTL_SECONDS),
                last_attempt_at=now,last_error_code=None,
                status=IntradayQuoteCache.Status.OK if quote.last_trade_price is not None else IntradayQuoteCache.Status.NO_TRADE,
                market_state=_market_state(quote),is_trial=quote.is_trial,is_close=quote.is_close,
                is_delayed_close=quote.is_delayed_close)
            _cache[key]=current
            return result('updated' if quote.last_trade_price is not None else 'no_trade')
    except IntradayProviderError as error:
        with _lock:
            failure=timezone.now()
            retry=error.retry_after_seconds if type(error.retry_after_seconds) is int and error.retry_after_seconds>0 else 30
            largest=datetime.max.replace(tzinfo=datetime_timezone.utc)-failure
            retry=min(retry,largest.days*86400+largest.seconds)
            until=failure+timedelta(seconds=retry)
            if error.retry_after_at is not None and error.retry_after_at>until:
                until=error.retry_after_at
                retry=max(retry,int((until-failure).total_seconds())+1)
            _retry[key]=until
            _backoff=_retry[key]
            if key in _cache:
                _cache[key].status=IntradayQuoteCache.Status.STALE
                _cache[key].last_error_code=error.code
            return result('failed',error.code,retry)
    finally:
        with _lock: _busy.discard(key)
