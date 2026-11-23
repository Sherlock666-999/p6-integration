"""Offline TWSE-2021 validation and bounded import using existing research store.

Never executes the supplied downloader or accesses ORM/network. Historical
identity is reconstructed, not declared PIT; unresolved identities are excluded.
"""
from collections import Counter,defaultdict
import base64,csv,gzip,hashlib,html,json,re
from datetime import date,datetime,time,timezone
from decimal import Decimal,InvalidOperation
from itertools import groupby
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from zoneinfo import ZoneInfo

from market.services.research_price_store import PriceObservation,ResearchPriceStore
from market.services.research_warmup import indicators

TAIPEI=ZoneInfo('Asia/Taipei')
SOURCE='TWSE_MI_INDEX_ALLBUT0999'
VERSION='user-twse2021-lifecycle-reconstruction-v1'
NUMERIC=('open','high','low','close','volume_shares','turnover_twd','transactions')


def digest(path):
    result=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):result.update(block)
    return result.hexdigest()


def _date(value):
    return date.fromisoformat(value.strip().replace('/','-')) if value.strip() else None


def issuer_master(path):
    """Whitelist only identity/lifecycle columns; no personal/contact data retained."""
    result={}
    with Path(path).open(encoding='utf-8-sig',newline='') as stream:
        for row in csv.DictReader(stream):
            code=row['代號'].strip()
            if code in result:raise ValueError('Ambiguous duplicate issuer identity')
            result[code]=dict(listed=_date(row['TSE上市日']),otc=_date(row['OTC上市日']),
                delisted=_date(row['下市日期']),industry=row['TSE 產業別'].strip(),
                isin=row['國際證券編號'].strip())
    return result


def eligibility(code,day,master):
    if not re.fullmatch('[1-9][0-9]{3}',code):return 'non_ordinary_code_shape'
    info=master.get(code)
    if code.startswith('91') or (info and info['industry']=='91'):return 'depositary_receipt'
    if not info:return 'unresolved_historical_issuer'
    if not info['listed'] or info['listed']>day:return 'not_proven_twse_listed_on_day'
    if info['delisted'] and day>=info['delisted']:return 'on_or_after_delisting'
    if info['otc'] and info['otc']>info['listed'] and day>=info['otc']:
        return 'after_transfer_to_tpex'
    if not info['industry'] or not re.fullmatch('[A-Z]{2}[A-Z0-9]{10}',info['isin']):
        return 'unresolved_security_class'
    return 'ordinary_reconstructed'


def _number(text):
    text=html.unescape(str(text)).replace(',','').replace('+','').strip()
    if text in ('','-','--','---','－','—','N/A','NULL','null'):return ''
    return text if re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?',text) else ''


def _raw_day(root,day,now):
    path=Path(root)/(day.strftime('%Y%m%d')+'.json.gz')
    with gzip.open(path,'rb') as stream:body=stream.read(10_000_001)
    if len(body)>10_000_000:raise ValueError('Bounded source envelope exceeded')
    record=json.loads(body)
    wire_verified=False
    if 'raw_response_b64' in record:
        # New downloader preserves the original wire bytes. Normalize in memory;
        # never rewrite either the downloaded archive or its acquisition clock.
        if (record.get('archive_version')!=1 or record.get('source')!=SOURCE
                or record.get('response_date_status')!='matched'):
            raise ValueError('Unsupported wire receipt envelope')
        wire=base64.b64decode(record['raw_response_b64'],validate=True)
        if len(wire)>7_000_000 or hashlib.sha256(wire).hexdigest()!=record.get('receipt_sha256'):
            raise ValueError('Original wire checksum mismatch')
        payload=json.loads(wire)
        if payload.get('stat')!='OK' or payload.get('date')!=day.strftime('%Y%m%d'):
            raise ValueError('Original wire trading date mismatch')
        record=dict(record,url=record['source_url'],payload=payload)
        wire_verified=True
    received=datetime.fromisoformat(record['retrieved_at_utc'])
    url=urlsplit(record['url']);query=parse_qs(url.query)
    if (record['kind']!='trading' or record['date']!=day.isoformat()
            or received.utcoffset() is None or received>now
            or received<datetime.combine(day,time(13,30),TAIPEI)
            or url.scheme!='https' or url.netloc!='www.twse.com.tw'
            or url.path not in ('/rwd/zh/afterTrading/MI_INDEX','/exchangeReport/MI_INDEX')
            or query!={'date':[day.strftime('%Y%m%d')],'type':['ALLBUT0999'],'response':['json']}
            or not re.fullmatch('[0-9a-f]{64}',record['receipt_sha256'])):
        raise ValueError('Source identity, date, receipt or actual acquisition invalid')
    payload=record['payload'];options=[]
    tables=list(payload.get('tables',[]))
    for suffix in ['']+[str(i) for i in range(1,21)]:
        if 'fields'+suffix in payload:tables.append(dict(fields=payload['fields'+suffix],data=payload.get('data'+suffix,[])))
    required=('證券代號','開盤價','最高價','最低價','收盤價','成交股數','成交金額','成交筆數')
    for table in tables:
        fields=[re.sub(r'\s','',str(v)) for v in table.get('fields',[])]
        if all(field in fields for field in required):options.append((table,fields))
    if len(options)!=1:raise ValueError('Unique original OHLCV table not proven')
    table,fields=options[0];rows={}
    for raw in table['data']:
        code=str(raw[fields.index('證券代號')]).strip()
        values={key:_number(raw[fields.index(label)]) for key,label in zip(NUMERIC,required[1:])}
        if code in rows:raise ValueError('Duplicate code in original source table')
        rows[code]=values
    evidence=dict(source_url=record['url'],retrieved_at=received.isoformat(),
        supplied_wire_sha256=record['receipt_sha256'],wire_bytes_preserved=wire_verified,
        wire_sha_independently_recomputed=wire_verified,raw_archive_sha256=digest(path),
        parsed_payload_sha256=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
        source_published_at=None,price_adjustment='unadjusted',volume_unit='shares',turnover_unit='TWD')
    return rows,evidence


def _groups(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as stream:
        reader=csv.DictReader(stream)
        required={'trade_date','market','code','source','source_url','receipt_sha256','retrieved_at_utc',*NUMERIC}
        if not required<=set(reader.fieldnames or []):raise ValueError('CSV schema incomplete')
        previous=None
        for key,rows in groupby(reader,lambda row:row['trade_date']):
            day=date.fromisoformat(key)
            if day.year!=2021 or (previous and day<=previous):raise ValueError('Ordered 2021 daily blocks required')
            previous=day
            batch=list(rows)
            if len(batch)>10000:raise ValueError('Bounded daily securities batch exceeded')
            yield day,batch


def validated_day(day,batch,master,raw_root,now):
    original,evidence=_raw_day(raw_root,day,now)
    counters=Counter();accepted=[];seen={};stock_reasons=defaultdict(Counter)
    for row in batch:
        counters['rows']+=1;code=row['code']
        if code in seen:
            if seen[code]!=row:raise ValueError('Conflicting duplicate CSV stock/date')
            counters['identical_duplicates']+=1;continue
        seen[code]=row
        if (row['market']!='TWSE' or row['source']!=SOURCE or row['source_url']!=evidence['source_url']
                or row['receipt_sha256']!=evidence['supplied_wire_sha256']
                or datetime.fromisoformat(row['retrieved_at_utc'])!=datetime.fromisoformat(evidence['retrieved_at'])
                or code not in original or any(row[key]!=original[code][key] for key in NUMERIC)):
            raise ValueError('CSV does not reconcile to independently parsed source payload')
        reason=eligibility(code,day,master)
        if any(row[key]=='' for key in ('open','high','low','close','volume_shares')):
            counters['all_securities_missing_ohlcv']+=1
        else:
            try:
                p=[Decimal(row[key]) for key in ('open','high','low','close')]
                v=Decimal(row['volume_shares'])
                all_valid=(all(x.is_finite() and x>0 for x in p)
                    and p[2]<=min(p[0],p[3])<=max(p[0],p[3])<=p[1]
                    and v.is_finite() and v>=0 and v==int(v))
            except (InvalidOperation,ValueError,OverflowError):all_valid=False
            counters['all_securities_invalid_ohlcv']+=not all_valid
        if reason!='ordinary_reconstructed':
            counters[reason]+=1;stock_reasons[code][reason]+=1;continue
        if any(row[key]=='' for key in ('open','high','low','close','volume_shares')):
            counters['ordinary_missing_ohlcv']+=1;stock_reasons[code]['missing_ohlcv']+=1;continue
        try:
            values=[Decimal(row[key]) for key in ('open','high','low','close')]
            volume=Decimal(row['volume_shares'])
            valid=(all(v.is_finite() and 0<v<=1000000 for v in values)
                and values[2]<=min(values[0],values[3])<=max(values[0],values[3])<=values[1]
                and volume.is_finite() and volume>=0 and volume==int(volume) and volume<2**63)
            for field in ('turnover_twd','transactions'):
                if row[field]:
                    value=Decimal(row[field]);valid &= value.is_finite() and value>=0 and value==int(value)
        except (ValueError,InvalidOperation,OverflowError):valid=False
        if not valid:
            counters['ordinary_invalid_ohlcv']+=1;stock_reasons[code]['invalid_ohlcv']+=1;continue
        counters['ordinary_accepted']+=1;counters['ordinary_zero_volume']+=volume==0
        accepted.append((code,values,int(volume)))
    if set(seen)!=set(original):raise ValueError('CSV is missing original source securities')
    return accepted,counters,evidence,stock_reasons


def audit_import(csv_path,master_path,calendars,archive,*,raw_root=None,execute=False,max_batches=261,now=None):
    now=now or datetime.now(timezone.utc)
    if type(execute) is not bool or type(max_batches) is not int or not 1<=max_batches<=261:
        raise ValueError('Explicit bounded import mode required')
    csv_path,master_path,archive=map(lambda p:Path(p).resolve(),(csv_path,master_path,archive))
    raw_root=Path(raw_root).resolve() if raw_root is not None else csv_path.parent/'daily_raw'
    if archive in (csv_path,master_path,calendars.path):raise ValueError('Independent research archive required')
    file_sha,master_sha=digest(csv_path),digest(master_path);master=issuer_master(master_path)
    calendar=calendars.sessions_as_of(exchange='TWSE',since=date(2021,1,1),until=date(2021,12,31),prediction_at=now)
    if calendar['status']!='available':raise ValueError('Retained official TWSE annual calendar required')
    expected=set(calendar['sessions']);dates=set();totals=Counter();stocks=defaultdict(set)
    exclusions=defaultdict(Counter);daily=[]
    # Complete validation first; no price archive exists/writes on a bad receipt.
    for day,batch in _groups(csv_path):
        if day not in expected:raise ValueError('CSV trading date outside official annual schedule')
        accepted,counts,evidence,reasons=validated_day(day,batch,master,raw_root,now)
        dates.add(day);totals.update(counts)
        for code,_,_ in accepted:stocks[code].add(day)
        for code,rs in reasons.items():exclusions[code].update(rs)
        daily.append(dict(date=day.isoformat(),counts=dict(counts),evidence=evidence))
    if digest(csv_path)!=file_sha or digest(master_path)!=master_sha:raise ValueError('Original changed during validation')
    result=dict(version=VERSION,checked_at=now.isoformat(),csv_sha256=file_sha,master_sha256=master_sha,
        source=SOURCE,actual_http_requests=0,market='TWSE',statistics=dict(totals),
        expected_trading_dates=len(expected),observed_trading_dates=len(dates),
        missing_market_dates=[d.isoformat() for d in sorted(expected-dates)],
        historical_identity_policy='TEJ_TSE_lifecycle_plus_2021_official_row_and_2020_security_codebook_reconstruction',
        historical_pit_qualified=False,qualified_pit_features=0,formal_training_performed=False,
        formal_mysql_writes=0,daily=daily,excluded_symbols=[dict(symbol=k,reasons=dict(v)) for k,v in sorted(exclusions.items())],
        ordinary_symbols=len(stocks),inserted=0,committed_batches=0)
    if execute:
        store=ResearchPriceStore(archive);store.initialize()
        for day,batch in _groups(csv_path):
            key='csv2021:'+file_sha+':'+day.isoformat()
            if store.checkpoint(key):continue
            if result['committed_batches']>=max_batches:break
            accepted,_,proof,_=validated_day(day,batch,master,raw_root,now)
            if proof!=next(item['evidence'] for item in daily if item['date']==day.isoformat()):
                raise ValueError('Original receipt changed after validation')
            token=store.claim_job(key,now=datetime.now(timezone.utc),seconds=120)
            if not token:raise ValueError('Import batch busy')
            try:
                observed=datetime.now(timezone.utc)
                run=store.start_run(key,dict(version=VERSION,csv_sha256=file_sha,master_sha256=master_sha,
                    receipt=proof,turnover_storage='original_csv_and_parsed_source_payload',
                    availability_class='C_posthoc_reconstruction_not_PIT',date=day.isoformat()),now=observed,lease_token=token)
                observations=[]
                for code,values,volume in accepted:
                    revision=hashlib.sha256((file_sha+day.isoformat()+code).encode()).hexdigest()
                    observations.append(PriceObservation('TWSE',code,'D',SOURCE,
                        datetime.combine(day,time(9),TAIPEI),datetime.combine(day,time(13,30),TAIPEI),
                        observed,observed,revision,*values,volume))
                result['inserted']+=store.append(observations,job_key=key,expected_checkpoint=None,checkpoint='1',
                    lease_token=token,now=observed,run_id=run,run_result={'rows':len(observations)})
                result['committed_batches']+=1
            finally:store.release_job(key,token)
    result['stocks']=[]
    for code,found in sorted(stocks.items()):
        identity=master[code];active_end=identity['delisted'] or date.max
        if identity['otc'] and identity['otc']>identity['listed']:active_end=min(active_end,identity['otc'])
        applicable={d for d in expected if identity['listed']<=d<active_end}
        result['stocks'].append(dict(symbol=code,rows=len(found),first_date=min(found).isoformat(),last_date=max(found).isoformat(),
            expected_listed_dates=len(applicable),unexplained_absences=[d.isoformat() for d in sorted(applicable-found)],
            later_delisted=bool(identity['delisted'] and identity['delisted']>date(2021,12,31)),
            listed_during_2021=identity['listed'].year==2021,ma200_count_ready=len(found)>=200,
            rsi14_count_ready=len(found)>=15,macd_count_ready=len(found)>=34))
    result['original_sha_unchanged']=digest(csv_path)==file_sha and digest(master_path)==master_sha
    if not result['original_sha_unchanged']:raise ValueError('Original changed during import')
    remaining=None
    if execute:
        remaining=sum(store.checkpoint('csv2021:'+file_sha+':'+d['date']) is None for d in daily)
    result['remaining_batches']=remaining
    result['status']='dry_run' if not execute else 'paused' if remaining else 'complete'
    return result


def warmup_saved(archive):
    """Each stock at most one year in memory; no input after 2021-12-31."""
    store=ResearchPriceStore(archive);output=[]
    with store._connect('ro') as connection:
        cursor=connection.execute("SELECT symbol,bar_start_at,close FROM research_price_bar WHERE exchange='TWSE' AND source=? AND timeframe='D' AND date(bar_start_at,'+8 hours') BETWEEN '2021-01-01' AND '2021-12-31' ORDER BY symbol,bar_start_at",(SOURCE,))
        for code,rows in groupby(cursor,lambda row:row[0]):
            rows=list(rows);closes=[Decimal(row[2]) for row in rows]
            values=indicators(closes)
            shorter=indicators(closes[-200:]) if len(closes)>200 else None
            output.append(dict(symbol=code,**values,last_date=rows[-1][1][:10],
                finite_seed_sensitivity={key:(values[key]-shorter[key]
                    if len(closes)>200 and values[key] is not None else None) for key in ('rsi14','macd','macd_signal')}))
    return output
