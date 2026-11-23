"""Reviewed TPEx latest after-hours CSV, including unclassified securities."""
import csv
from datetime import datetime,time
from decimal import Decimal
from io import StringIO
import re

from market.providers.research_official import SOURCES,source_date,LICENSE_URL
from market.services.research_total_return import TAIPEI

SOURCE_KEY='tpex_daily_quotes'
PARSER_VERSION='tpex-official-daily-csv-v1'
REQUIRED={'資料日期','代號','開盤','最高','最低','收盤','成交股數','次日漲停價','次日跌停價'}


def _numeric(value,*,integer=False):
    if not isinstance(value,str) or len(value)>40:raise ValueError('CSV numeric text required')
    raw=value.strip()
    # TPEx's retained 2026-11-20 batch uses exactly four dashes for no quote.
    if raw in {'','--','-','----'}:return None
    pattern=r'(?:\d+|\d{1,3}(?:,\d{3})+)'+('' if integer else r'(?:\.\d+)?')
    if re.fullmatch(pattern,raw) is None:raise ValueError('Invalid official numeric text')
    plain=raw.replace(',','')
    if integer:
        number=int(plain)
        if number>=2**63:raise ValueError('Official share volume exceeds bounds')
        return number
    number=Decimal(plain)
    if number>Decimal('1000000000000'):raise ValueError('Official price exceeds research bounds')
    return plain if number>0 else None


def parse_tpex_daily_csv(body,*,fetched_at):
    return _parse_daily_csv(body,fetched_at=fetched_at,source_key=SOURCE_KEY)


def parse_twse_daily_csv(body,*,fetched_at,content_disposition):
    from market.providers.open_data import _parse_filename_date,ProviderFailure
    try:filename_day=_parse_filename_date(content_disposition)
    except ProviderFailure:raise ValueError('Official filename date missing or invalid') from None
    rows=_parse_daily_csv(body,fetched_at=fetched_at,source_key='twse_daily_quotes')
    if any(row['trade_date']!=filename_day.isoformat() for row in rows):raise ValueError('CSV and filename dates disagree')
    return rows


def _parse_daily_csv(body,*,fetched_at,source_key):
    if not isinstance(body,bytes) or len(body)>2_000_000 or fetched_at.utcoffset() is None:
        raise ValueError('Invalid official CSV or acquisition time')
    twse=source_key=='twse_daily_quotes'
    columns={'date':'日期' if twse else '資料日期','code':'證券代號' if twse else '代號','volume':'成交股數',
        'open':'開盤價' if twse else '開盤','high':'最高價' if twse else '最高',
        'low':'最低價' if twse else '最低','close':'收盤價' if twse else '收盤'}
    required=set(columns.values()) if twse else REQUIRED
    reader=csv.DictReader(StringIO(body.decode('utf-8-sig')));fields=reader.fieldnames or []
    if len(fields)!=len(set(fields)) or not required.issubset(fields):raise ValueError('Official daily CSV columns changed')
    rows=[];identities=set();dates=set();source=SOURCES[source_key]
    for raw in reader:
        if len(rows)>=10000 or None in raw or any(value is None for value in raw.values()):
            raise ValueError('Official daily CSV row limit/shape changed')
        day=source_date(raw[columns['date']]);symbol=raw[columns['code']].strip()
        if re.fullmatch(r'[A-Z0-9]{4,12}',symbol) is None or datetime.combine(day,time(13,30),TAIPEI)>fetched_at:
            raise ValueError('Invalid security code or unfinished daily close')
        identity=symbol+':'+day.isoformat()
        if identity in identities:raise ValueError('Duplicate official daily security row')
        identities.add(identity);dates.add(day)
        prices={key:_numeric(raw[columns[key]]) for key in ('open','high','low','close')}
        volume=_numeric(raw['成交股數'],integer=True)
        rows.append(dict(event_key=identity,exchange=source['exchange'],symbol=symbol,trade_date=day.isoformat(),**prices,
            volume_shares=volume,ohlcv_complete=all(value is not None for value in prices.values()) and volume is not None and volume>0,
            next_session_limit_up=None if twse else _numeric(raw['次日漲停價']),next_session_limit_down=None if twse else _numeric(raw['次日跌停價']),
            limit_scope='not_provided' if twse else 'next_trading_session_date_not_assumed',instrument_type='unverified_from_daily_feed',
            source_key=source_key,source=source['url'],dataset=source['dataset'],license_url=LICENSE_URL,
            parser_version='twse-official-daily-csv-v1' if twse else PARSER_VERSION,
            attribution='臺灣證券交易所 2026 上市個股日成交資訊；政府資料開放授權條款第1版' if twse else '證券櫃檯買賣中心 2026 上櫃股票收盤行情；政府資料開放授權條款第1版'))
    if not rows or len(dates)!=1:raise ValueError('Empty or mixed-date official latest feed')
    return rows
