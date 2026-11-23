"""Promote only directory-matched ordinary OHLCV, never synthesize missing data."""
from datetime import date,datetime,time,timezone
from decimal import Decimal

from market.services.research_price_store import PriceObservation,_utc
from market.services.research_shadow_models import sha
from market.services.research_total_return import ReturnBar,TAIPEI

PRICE_SOURCE='TPEXOfficialDailyOpenData'
SOURCE_KEY='tpex_daily_quotes'
DAILY_SOURCES={'tpex_daily_quotes':('TPEX',PRICE_SOURCE),'twse_daily_quotes':('TWSE','TWSEOfficialDailyOpenData')}


def promote_daily_quotes(feeds,companies,prices,*,as_of=None,execute=False,source_key=SOURCE_KEY):
    if source_key not in DAILY_SOURCES:raise ValueError('Reviewed daily source required')
    exchange,price_source=DAILY_SOURCES[source_key]
    cutoff=datetime.now(timezone.utc) if as_of is None else as_of
    if type(execute) is not bool or _utc(cutoff)>_utc(datetime.now(timezone.utc)):
        raise ValueError('Invalid daily promotion cutoff or mode')
    if len({store.path for store in (feeds,companies,prices)})!=3:
        raise ValueError('Daily quote sources and price archive must be separate')
    result=dict(status='blocked_data',price_bars_planned=0,inserted=0,excluded=[],missing=[],
        source=price_source,company_scope='saved_directory_at_acquisition_not_historical_membership_certification',
        current_session_limits_inferred=False,models_trained=0,production_predictions_enabled=False)
    for name,store in (('official_feed',feeds),('company',companies)):
        if not store.path.is_file():result['missing'].append('missing_'+name+'_archive')
    if result['missing']:return result
    quotes=feeds.observations_as_of(source_key=source_key,prediction_at=cutoff,latest_members_only=True)
    observations=[];matched=[]
    # A batch has one acquisition timestamp; use its membership-time universe,
    # rather than a newer directory to rewrite the interpretation of an old batch.
    universes={}
    for quote in quotes:
        acquired=datetime.fromisoformat(quote['available_at'])
        if acquired not in universes:
            universes[acquired]={item['symbol']:item for item in companies.universe_as_of(exchange=exchange,prediction_at=acquired)}
        company=universes[acquired].get(quote['symbol'])
        reason=None
        if company is None:reason='not_in_saved_ordinary_directory'
        elif company['active'] is not True:reason='inactive_company'
        elif company['currency']!='TWD' or company['lot_size']!=1000:reason='ordinary_metadata_incomplete'
        elif quote['ohlcv_complete'] is not True:reason='incomplete_or_zero_volume_ohlcv'
        if reason:
            result['excluded'].append(dict(symbol=quote['symbol'],reason=reason));continue
        day=date.fromisoformat(quote['trade_date']);values=[Decimal(quote[key]) for key in ('open','high','low','close')]
        if quote['exchange']!=exchange:raise ValueError('Daily quote market does not match reviewed source')
        revision=sha(dict(source=price_source,symbol=quote['symbol'],trade_date=quote['trade_date'],
            prices=[str(value) for value in values],volume_shares=quote['volume_shares']))
        bar=ReturnBar(exchange,quote['symbol'],day,*values,quote['volume_shares'],acquired,price_source,revision)
        bar.validate()
        observation=PriceObservation(exchange,quote['symbol'],'D',price_source,datetime.combine(day,time(0),TAIPEI),
            datetime.combine(day,time(13,30),TAIPEI),acquired,acquired,revision,*values,quote['volume_shares'])
        observation.row();observations.append(observation)
        matched.append(dict(symbol=quote['symbol'],trade_date=quote['trade_date'],first_seen_at=_utc(acquired),
            source_observation_revision=quote['revision'],company_revision=company['revision']))
    result.update(price_bars_planned=len(observations),source_rows=len(quotes),matched=matched,
        status='ready_to_promote' if observations else 'blocked_data',attribution=('臺灣證券交易所 上市日成交資訊；OGDL 1.0' if exchange=='TWSE' else '證券櫃檯買賣中心 上櫃股票收盤行情；OGDL 1.0'))
    if execute and observations:
        prices.initialize();result['inserted']=prices.append(observations)
    return result
