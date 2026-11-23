"""Bounded official acquisition and ordinary-stock promotion; no ORM or model calls."""
from collections import Counter
from datetime import datetime, timezone

from market.providers.research_official import OfficialResearchProvider
from market.services.research_daily_quotes import SOURCE_KEY,DAILY_SOURCES,promote_daily_quotes
from market.services.research_price_store import _utc
from market.services.research_public_feeds import sync_official_feed


def run_public_daily_data(feeds, companies, prices, *, execute=False, source_authorized=False,
                          provider=None, clock=lambda: datetime.now(timezone.utc),source_key=SOURCE_KEY):
    if source_key not in DAILY_SOURCES:raise ValueError('Reviewed daily source required')
    exchange,_=DAILY_SOURCES[source_key]
    if type(execute) is not bool or type(source_authorized) is not bool:
        raise ValueError('Explicit boolean execution and authorization flags required')
    if execute and not source_authorized:
        raise ValueError('Official source authorization is required for acquisition')
    if len({store.path for store in (feeds, companies, prices)}) != 3:
        raise ValueError('Separate official, company and price archives required')
    now=clock();_utc(now)
    report=dict(version='public-daily-data-v1',mode='execute' if execute else 'dry_run',
        started_at=_utc(now),source_key=source_key,request_budget=1,requests=0,status='blocked_data',
        acquisition=None,promotion=None,missing=[],mysql_writes=0,models_trained=0,
        production_predictions_enabled=False)
    if not companies.path.is_file():
        report['missing'].append('missing_company_archive');report['finished_at']=_utc(clock());return report
    if not companies.universe_as_of(exchange=exchange,prediction_at=now):
        report['missing'].append('no_known_'+exchange.lower()+'_company_directory');report['finished_at']=_utc(clock());return report
    if execute:
        feeds.initialize()
        acquired=sync_official_feed(feeds,source_key=source_key,
            provider=provider if provider is not None else OfficialResearchProvider(),clock=clock)
        report.update(acquisition=acquired,requests=acquired['requests'])
        if acquired['status'] in {'failed','busy'}:
            report.update(status=acquired['status'],finished_at=_utc(clock()));return report
    if not feeds.path.is_file():
        report.update(status='dry_run',missing=['official_archive_not_yet_created'],finished_at=_utc(clock()));return report
    promoted=promote_daily_quotes(feeds,companies,prices,as_of=clock(),execute=execute,source_key=source_key)
    report['promotion']={key:promoted[key] for key in
        ('status','source','source_rows','price_bars_planned','inserted','missing') if key in promoted}
    report['promotion']['exclusion_counts']=dict(Counter(row['reason'] for row in promoted['excluded']))
    state=next((row for row in feeds.status() if row['source_key']==source_key),None)
    report.update(source_state=state,last_success=feeds.last_success_summary(source_key),status=('ready' if promoted['price_bars_planned'] else 'blocked_data')
        if execute else 'dry_run',finished_at=_utc(clock()))
    return report
