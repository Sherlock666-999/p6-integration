"""Synthetic nightly opportunities must honor the existing journal, not reset quotas."""
from datetime import datetime,timedelta,timezone
import hashlib
import pytest
from market.providers.open_data import ProviderFailure
from market.providers.research_official import SOURCES
from market.services.research_public_feeds import ResearchPublicFeedStore,sync_official_feed


@pytest.mark.parametrize('mode,expected',[('offline',3),('retry_after',1),('success',1)])
def test_bounded_window_respects_backoff_retry_after_and_success_cooldown(tmp_path,mode,expected):
    store=ResearchPublicFeedStore(tmp_path/'feeds.sqlite3');store.initialize();calls=[]
    # UTC 10:00 is Taipei 18:00. Eight checks stop at 19:45.
    first=datetime(2026,11,20,10,tzinfo=timezone.utc)
    key='twse_daily_quotes'
    class Provider:
        def fetch(self,source_key,*,clock):
            calls.append(clock())
            if mode=='offline':raise ProviderFailure('UPSTREAM_CONNECTION_FAILED')
            if mode=='retry_after':raise ProviderFailure('UPSTREAM_RATE_LIMITED',3*3600)
            return dict(rows=[dict(event_key='fixture',source_key=key,source=SOURCES[key]['url'],trade_date='2026-11-20')],
                fetched_at=clock(),response_sha256=hashlib.sha256(b'isolated').hexdigest(),http_status=200)
    results=[]
    for minute in (0,15,30,45,60,75,90,105):
        when=first+timedelta(minutes=minute)
        results.append(sync_official_feed(store,source_key=key,provider=Provider(),clock=lambda:when))
    assert len(calls)==expected and sum(row['requests'] for row in results)==expected
    if mode=='offline':assert calls==[first,first+timedelta(minutes=30),first+timedelta(minutes=90)]
    else:assert calls==[first]
    assert store.status()[0]['next_attempt_at']>=(first+timedelta(hours=2)).isoformat()
