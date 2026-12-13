"""Original licensed minute receipts into the existing private research store."""
from datetime import datetime,timedelta,time,timezone,date
from decimal import Decimal,localcontext
from pathlib import Path
import hashlib,json,os,sqlite3
from uuid import uuid4
from market.providers.minute_candles import parse_minute_payload
from market.services.fugle_minute_permission import MINUTE_URL,SOURCE
from market.services.research_price_store import ResearchPriceStore,PriceObservation,_utc
from market.services.research_total_return import TAIPEI
from market.services.trading_costs import ordinary_stock_tick

SQL='''CREATE TABLE IF NOT EXISTS research_minute_receipt (
 digest TEXT PRIMARY KEY,manifest_json TEXT NOT NULL,manifest_sha256 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS research_minute_receipt_state (
 id INTEGER PRIMARY KEY,digest TEXT NOT NULL,status TEXT NOT NULL,observed_at TEXT NOT NULL,
 record_json TEXT NOT NULL,record_sha256 TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_minute_receipt_state ON research_minute_receipt_state(digest,observed_at,id);'''


def _raw(record):return json.dumps(record,sort_keys=True,separators=(',',':'),allow_nan=False)
def _sha(raw):return hashlib.sha256(raw.encode() if isinstance(raw,str) else raw).hexdigest()


def _write_once(path,body):
    if path.is_symlink():raise ValueError('Receipt alias rejected')
    if path.exists():
        if path.read_bytes()!=body:raise ValueError('Immutable receipt conflict')
        return
    pending=path.parent/(uuid4().hex+'.pending')
    try:
        with pending.open('xb') as stream:stream.write(body)
        try:os.link(pending,path)
        except FileExistsError:
            if path.read_bytes()!=body:raise ValueError('Concurrent receipt conflict')
    finally:
        if pending.is_file():pending.unlink()


def validate_packet(receipt,*,now):
    """Strict ordinary-stock response; forming bars remain in the original body."""
    _utc(now);_utc(receipt.received_at)
    if (receipt.source_url!=MINUTE_URL or receipt.http_status!=200 or receipt.received_at>now
        or type(receipt.body) is not bytes or not 0<len(receipt.body)<=5000000):
        raise ValueError('BLOCKED_RECEIPT')
    def reject(value):raise ValueError('Nonfinite source number')
    doc=json.loads(receipt.body.decode('utf-8'),parse_float=Decimal,parse_constant=reject)
    if not isinstance(doc,dict):raise ValueError('Invalid original minute envelope')
    if any(doc.get(k)!=v for k,v in [('symbol','2330'),('exchange','TWSE'),('market','TSE'),('type','EQUITY'),('timeframe','1')]):
        raise ValueError('Unexpected original minute market/stock/type')
    market_date=date.fromisoformat(doc['date'])
    if market_date>receipt.received_at.astimezone(TAIPEI).date():raise ValueError('Future market date')
    from market.providers.intraday import IntradayProviderError
    try:bars=parse_minute_payload(doc,'2330')
    except IntradayProviderError:raise ValueError('Invalid original minute rows') from None
    if not bars or len(bars)>266:raise ValueError('Bounded single-session minute response required')
    for bar in bars:
        local=bar.started_at.astimezone(TAIPEI)
        if (local.date()!=market_date or not time(9)<=local.time()<=time(13,30)
            or time(13,25)<=local.time()<time(13,30) or bar.started_at>receipt.received_at
            or type(bar.volume_lots) is not int or not 0<=bar.volume_lots<2**63//1000):
            raise ValueError('Invalid original minute session/volume')
        with localcontext() as context:
            context.prec=34
            if any(p%ordinary_stock_tick(p) for p in (bar.open,bar.high,bar.low,bar.close)):
                raise ValueError('Illegal ordinary-stock minute tick')
    complete=[b for b in bars if b.started_at+timedelta(minutes=1)<=receipt.received_at]
    return market_date,bars,complete


def receipt_state(root,digest,*,as_of=None,required=False):
    path=Path(root)/'v3-cached-minute-observations.sqlite3'
    if not path.is_file():
        if required:raise FileNotFoundError('Original minute state missing')
        return None
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='research_minute_receipt_state'").fetchone():
            if required:raise FileNotFoundError('Original minute state missing')
            return None
        row=c.execute('SELECT record_json,record_sha256,digest,status,observed_at FROM research_minute_receipt_state WHERE digest=? AND observed_at<=? ORDER BY observed_at DESC,id DESC LIMIT 1',
            (digest,_utc(as_of or datetime.now(timezone.utc)))).fetchone()
    if row is None:
        if required:raise FileNotFoundError('Original minute state missing')
        return None
    if _sha(row[0])!=row[1]:raise ValueError('Minute source state SHA mismatch')
    record=json.loads(row[0])
    if (set(record)!={'digest','status','observed_at','reason'} or record['digest']!=digest
        or record['status'] not in {'active','withdrawn'}
        or tuple(record[k] for k in ('digest','status','observed_at'))!=tuple(row[2:])):
        raise ValueError('Minute state identity mismatch')
    return record


class ResearchMinuteSourceStore(ResearchPriceStore):
    def initialize(self):
        if self.path.name!='v3-cached-minute-observations.sqlite3':raise ValueError('Dedicated minute archive required')
        super().initialize()
        with self._connect('rw') as c:c.executescript(SQL)

    def set_receipt_status(self,digest,status,*,observed_at,reason):
        _utc(observed_at)
        if status not in {'active','withdrawn'} or not isinstance(reason,str) or not 1<=len(reason)<=200:
            raise ValueError('Explicit source status and reason required')
        if observed_at>datetime.now(timezone.utc):raise ValueError('Future revision not observed')
        with self._connect('rw') as c:
            c.execute('BEGIN IMMEDIATE')
            manifest=c.execute('SELECT manifest_json,manifest_sha256 FROM research_minute_receipt WHERE digest=?',(digest,)).fetchone()
            if not manifest or _sha(manifest[0])!=manifest[1]:raise ValueError('Unknown source receipt')
            first=json.loads(manifest[0])['received_at']
            old=c.execute('SELECT status,observed_at FROM research_minute_receipt_state WHERE digest=? ORDER BY observed_at DESC,id DESC LIMIT 1',(digest,)).fetchone()
            if _utc(observed_at)<first or (old and _utc(observed_at)<old[1]):raise ValueError('Source revision time reversed')
            if old and old[0]==status:return 0
            record=dict(digest=digest,status=status,observed_at=_utc(observed_at),reason=reason)
            raw=_raw(record)
            c.execute('INSERT INTO research_minute_receipt_state(digest,status,observed_at,record_json,record_sha256) VALUES (?,?,?,?,?)',
                (digest,status,_utc(observed_at),raw,_sha(raw)))
            return 1

    def ingest(self,receipt,*,permission_sha256,now=None,index_from=None):
        now=now or datetime.now(timezone.utc)
        import re
        if not re.fullmatch('[a-f0-9]{64}',permission_sha256):raise ValueError('Reviewed permission receipt required')
        if index_from is not None:
            _utc(index_from)
        if self.path.name!='v3-cached-minute-observations.sqlite3':raise ValueError('Dedicated minute archive required')
        # Preserve licensed original bytes before JSON parsing, even if rejected.
        # A bare body has no active state and cannot certify a feature.
        if (receipt.source_url!=MINUTE_URL or receipt.http_status!=200 or type(receipt.body) is not bytes
            or not 0<len(receipt.body)<=5000000 or receipt.received_at>now):raise ValueError('BLOCKED_RECEIPT')
        folder=self.path.parent/'v3-intraday-original-receipts'
        if folder.is_symlink() or folder.resolve().parent!=self.path.parent:raise ValueError('Receipt directory escaped root')
        folder.mkdir(exist_ok=True)
        _write_once(folder/(_sha(receipt.body)+'.body'),receipt.body)
        day,bars,complete=validate_packet(receipt,now=now)
        digest=_sha(receipt.body)
        self.initialize();job='original-minute-ingest:TWSE:2330';token=self.claim_job(job,now=now,seconds=180)
        if token is None:return dict(status='busy',inserted=0)
        try:
            with self._connect('ro') as c:
                prior=c.execute('SELECT manifest_json,manifest_sha256 FROM research_minute_receipt WHERE digest=?',(digest,)).fetchone()
            if prior:
                if _sha(prior[0])!=prior[1]:raise ValueError('Original manifest SHA mismatch')
                manifest=json.loads(prior[0]);first=datetime.fromisoformat(manifest['received_at'])
                if (manifest['document_sha256']!=digest or manifest['source_provider']!=SOURCE
                    or manifest['source_url']!=receipt.source_url or first>receipt.received_at
                    or manifest['first_seen_at']!=_utc(first) or manifest['available_at']!=_utc(first)):
                    raise ValueError('Original manifest identity/time mismatch')
            else:
                first=receipt.received_at
                manifest=dict(source_provider=SOURCE,exchange='TWSE',symbol='2330',timeframe='1',market_date=day.isoformat(),
                    source_url=receipt.source_url,request_params={'timeframe':'1','sort':'asc'},http_status=200,
                    document_sha256=digest,received_at=_utc(first),first_seen_at=_utc(first),available_at=_utc(first),
                    source_version='fugle-stock-1m-original-v1',permission_sha256=permission_sha256,
                    volume_unit='board_lots_times_1000_to_shares',forming_rows=len(bars)-len(complete))
            folder=self.path.parent/'v3-intraday-original-receipts'
            if folder.is_symlink() or folder.resolve().parent!=self.path.parent:raise ValueError('Receipt directory escaped root')
            folder.mkdir(exist_ok=True)
            _write_once(folder/(digest+'.body'),receipt.body)
            meta=dict(schema='original-minute-source-receipt-v1',source_id=SOURCE,source_url=receipt.source_url,
                source_version='fugle-stock-1m-original-v1',http_status=200,document_sha256=digest,
                received_at=_utc(first),first_seen_at=_utc(first))
            _write_once(folder/(digest+'.meta.json'),_raw(meta).encode())
            raw=_raw(manifest)
            with self._connect('rw') as c:
                c.execute('INSERT OR IGNORE INTO research_minute_receipt VALUES (?,?,?)',(digest,raw,_sha(raw)))
            state=receipt_state(self.path.parent,digest)
            if state and state['status']=='withdrawn':raise ValueError('Withdrawn receipt requires explicit reviewed restoration')
            # A repeated response keeps its original arrival. A candle forming at
            # that arrival never becomes completed merely by waiting locally.
            complete=[b for b in bars if b.started_at+timedelta(minutes=1)<=first]
            rows=[PriceObservation('TWSE','2330','1m',SOURCE,b.started_at,b.started_at+timedelta(minutes=1),
                first,first,digest,b.open,b.high,b.low,b.close,b.volume_lots*1000) for b in complete
                if index_from is None or b.started_at>=index_from]
            inserted=self.append(rows)
            revisions=self.set_receipt_status(digest,'active',observed_at=now,reason='verified_original_source')
            return dict(status='source_receipt_saved',source_provider=SOURCE,exchange='TWSE',symbol='2330',
                market_date=day.isoformat(),received_at=_utc(first),response_sha256=digest,complete_bars=len(complete),
                forming_bars=len(bars)-len(complete),inserted=inserted,state_revisions_added=revisions,
                fit_calls=0,research_only=True,servable=False)
        finally:self.release_job(job,token)
