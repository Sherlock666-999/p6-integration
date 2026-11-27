"""Independent versioned settlement evidence; absence never certifies tradability."""
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
import hashlib
import json
import re
from urllib.parse import urlsplit, urlencode

from market.services.research_price_store import ResearchPriceStore, _utc
from market.services.research_shadow_outcomes import _raw
from market.services.research_total_return import TAIPEI

SCHEMA='''
CREATE TABLE IF NOT EXISTS research_return_evidence (
 id INTEGER PRIMARY KEY, kind TEXT NOT NULL, exchange TEXT NOT NULL, symbol TEXT NOT NULL,
 source TEXT NOT NULL, trade_date TEXT NOT NULL, revision TEXT NOT NULL,
 available_at TEXT NOT NULL, payload_json TEXT NOT NULL, payload_sha256 TEXT NOT NULL,
 UNIQUE(kind,exchange,symbol,source,trade_date,revision)
);
CREATE INDEX IF NOT EXISTS ix_return_evidence_asof
ON research_return_evidence(kind,exchange,symbol,source,trade_date,available_at);
'''

FUGLE_TR_SOURCE='FugleTotalReturnMinuteEndpoints-v1'
TEJ_BOUNDS_SOURCE='TEJLocalReportedNextSessionBounds-v1'
TWSE_TWT84U_BOUNDS_SOURCE='TWSEOfficialHistoricalPriceBands2330-v1'


def twse_price_bands_url(trade_date):
    return 'https://www.twse.com.tw/rwd/zh/variation/TWT84U?'+urlencode({
        'date':trade_date.strftime('%Y%m%d'),'selectType':'24','response':'json'})


def fugle_total_return_url(trade_date):
    return 'https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/IR0001?'+urlencode({
        'from':trade_date.isoformat(),'to':trade_date.isoformat(),'timeframe':'1',
        'fields':'open,high,low,close,volume','sort':'asc'})


def _common(item):
    if (item.exchange not in {'TWSE','TPEX'} or type(item.trade_date) is not date
            or any(not isinstance(value,str) or not 1<=len(value)<=200
                   for value in (item.symbol,item.source,item.revision))
            or not isinstance(item.attribution,str) or not 1<=len(item.attribution)<=1000
            or not isinstance(item.document_sha256,str) or re.fullmatch('[a-f0-9]{64}',item.document_sha256) is None
            or not isinstance(item.source_url,str)):
        raise ValueError('Evidence requires bounded identity, attribution and a retained document digest')
    url=urlsplit(item.source_url)
    host='twse.com.tw' if item.exchange=='TWSE' else 'tpex.org.tw'
    official=url.hostname and (url.hostname==host or url.hostname.endswith('.'+host)) and item.source not in {FUGLE_TR_SOURCE,TEJ_BOUNDS_SOURCE}
    # A licensed index receipt is not an exchange session-constraint document.
    # Admit only the reviewed TWSE total-return index and exact bounded query.
    fugle=(isinstance(item,BenchmarkObservation) and item.source==FUGLE_TR_SOURCE
        and item.exchange=='TWSE' and item.symbol=='IR0001' and item.reference_market=='TWSE'
        and item.source_url==fugle_total_return_url(item.trade_date))
    # User-provided licensed local TEJ export: this source certifies reported
    # bounds only. It must never claim official origin or tradability certainty.
    local_bounds=(isinstance(item,SessionConstraint) and item.source==TEJ_BOUNDS_SOURCE
        and item.exchange=='TWSE' and item.symbol=='2330'
        and item.source_url=='tej-local://sha256/'+item.document_sha256+'/20261122195515DataExport.xlsx'
        and item.tradable is None and item.limit_down is not None and item.limit_up is not None)
    if ((not local_bounds and (url.scheme!='https' or not url.hostname or not (official or fugle)))
            or url.username or url.password or url.fragment or len(item.source_url)>2048):
        raise ValueError('Evidence requires its reviewed original HTTPS source, without credentials')
    if item.source==TWSE_TWT84U_BOUNDS_SOURCE and (
            not isinstance(item,SessionConstraint) or (item.exchange,item.symbol)!=('TWSE','2330')
            or item.source_url!=twse_price_bands_url(item.trade_date) or item.tradable is not None
            or item.limit_down is None or item.limit_up is None or item.revision!=item.document_sha256
            or _utc(item.first_seen_at)<_utc(datetime.combine(item.trade_date,time(13,30),TAIPEI))):
        raise ValueError('TWT84U evidence establishes price bands only')
    if _utc(item.available_at)<_utc(item.first_seen_at):
        raise ValueError('Evidence cannot be available before first observation')


def _price(value):
    if value is not None and (not isinstance(value,Decimal) or not value.is_finite() or not 0<value<=Decimal('1000000')):
        raise ValueError('Evidence values require finite bounded Decimal, or explicit unknown')


@dataclass(frozen=True)
class SessionConstraint:
    exchange:str
    symbol:str
    source:str
    trade_date:date
    revision:str
    first_seen_at:datetime
    available_at:datetime
    source_url:str
    document_sha256:str
    attribution:str
    tradable:bool|None
    limit_down:Decimal|None
    limit_up:Decimal|None

    def payload(self):
        _common(self)
        if self.tradable is not None and type(self.tradable) is not bool:
            raise ValueError('Tradability must be explicitly true, false or unknown')
        for value in (self.limit_down,self.limit_up):_price(value)
        if ((self.limit_down is None)!=(self.limit_up is None)
                or self.limit_down is not None and self.limit_down>self.limit_up):
            raise ValueError('Both ordered limits are required for the explicit effective session')
        return json.loads(_raw(dict(kind='session_constraint',**self.__dict__)))


@dataclass(frozen=True)
class BenchmarkObservation:
    exchange:str
    symbol:str
    source:str
    trade_date:date
    revision:str
    first_seen_at:datetime
    available_at:datetime
    source_url:str
    document_sha256:str
    attribution:str
    open:Decimal|None
    close:Decimal|None
    reference_market:str
    return_basis:str='total_return_index'
    currency:str='TWD'

    def payload(self):
        _common(self)
        for value in (self.open,self.close):_price(value)
        if (self.return_basis!='total_return_index' or self.currency!='TWD'
                or self.reference_market not in {'TWSE','TPEX','TAIWAN_BROAD'}
                or self.available_at<datetime.combine(self.trade_date,time(13,30),TAIPEI)):
            raise ValueError('Benchmark needs completed, explicitly total-return Taiwan/TWD data')
        return json.loads(_raw(dict(kind='total_return_benchmark',**self.__dict__)))


def _decode(payload):
    value=dict(payload);kind=value.pop('kind')
    value['trade_date']=date.fromisoformat(value['trade_date'])
    for key in ('first_seen_at','available_at'):value[key]=datetime.fromisoformat(value[key])
    if kind=='session_constraint':cls=SessionConstraint;fields=('limit_down','limit_up')
    elif kind=='total_return_benchmark':cls=BenchmarkObservation;fields=('open','close')
    else:raise ValueError('Unknown return-evidence kind')
    for key in fields:
        if value[key] is not None:
            if not isinstance(value[key],str):raise ValueError('Evidence amounts require Decimal text')
            value[key]=Decimal(value[key])
    item=cls(**value)
    if item.payload()!=payload:raise ValueError('Noncanonical return evidence')
    return item


class ResearchReturnEvidenceStore(ResearchPriceStore):
    def initialize(self):
        with self._connect('rwc') as connection:
            tables={row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables-{'research_return_evidence'}:raise ValueError('Settlement evidence requires a separate archive')
            connection.executescript(SCHEMA)

    def append_evidence(self, items):
        if not isinstance(items,(list,tuple)) or len(items)>10000:
            raise ValueError('Evidence batch exceeds 10000 observations')
        encoded=[]
        for item in items:
            if not isinstance(item,(SessionConstraint,BenchmarkObservation)):
                raise ValueError('Typed return evidence required')
            payload=item.payload();raw=_raw(payload)
            encoded.append((payload,raw,hashlib.sha256(raw.encode()).hexdigest()))
        inserted=0
        with self._connect('rw') as connection:
            connection.execute('BEGIN IMMEDIATE')
            for payload,raw,digest in encoded:
                identity=tuple(payload[key] for key in ('kind','exchange','symbol','source','trade_date','revision'))
                prior=connection.execute('''SELECT payload_json,payload_sha256 FROM research_return_evidence
                    WHERE kind=? AND exchange=? AND symbol=? AND source=? AND trade_date=? AND revision=?''',identity).fetchone()
                if prior:
                    if prior!=(raw,digest):raise ValueError('Immutable return-evidence revision conflict')
                    continue
                connection.execute('''INSERT INTO research_return_evidence
                    (kind,exchange,symbol,source,trade_date,revision,available_at,payload_json,payload_sha256)
                    VALUES (?,?,?,?,?,?,?,?,?)''',(*identity,payload['available_at'],raw,digest))
                inserted+=1
        return inserted

    def as_of(self, *, kind, exchange, symbol, source, starts_on, ends_on, as_of):
        if (kind not in {'session_constraint','total_return_benchmark'} or exchange not in {'TWSE','TPEX'}
                or type(starts_on) is not date or type(ends_on) is not date
                or not 0<=(ends_on-starts_on).days<=60):
            raise ValueError('Evidence window must be a bounded explicit market/date interval')
        with self._connect('ro') as connection:
            rows=connection.execute('''SELECT payload_json,payload_sha256,kind,exchange,symbol,source,trade_date,revision,available_at
                FROM (SELECT *,ROW_NUMBER() OVER(PARTITION BY trade_date ORDER BY available_at DESC,id DESC) AS rank
                    FROM research_return_evidence WHERE kind=? AND exchange=? AND symbol=? AND source=?
                    AND trade_date>=? AND trade_date<=? AND available_at<=?)
                WHERE rank=1 ORDER BY trade_date LIMIT 62''',
                (kind,exchange,symbol,source,starts_on.isoformat(),ends_on.isoformat(),_utc(as_of))).fetchall()
        if len(rows)>61:raise ValueError('Return evidence window exceeded')
        result=[]
        for raw,digest,*metadata in rows:
            if len(raw)>10000 or hashlib.sha256(raw.encode()).hexdigest()!=digest:
                raise ValueError('Return-evidence integrity check failed')
            payload=json.loads(raw)
            if tuple(payload[key] for key in ('kind','exchange','symbol','source','trade_date','revision','available_at'))!=tuple(metadata):
                raise ValueError('Return-evidence identity mismatch')
            result.append(_decode(payload))
        return result
