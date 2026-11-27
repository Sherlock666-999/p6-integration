"""Derived cash-session evidence from an official scoped halt query and prints.

This supports the existing conditional opening/closing-price label assumption.
It does not certify queue fills, auction depth, disposition or broker funding.
"""
from datetime import date,datetime,time,timedelta
from decimal import Decimal
import hashlib,json,re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs

from market.services.research_return_evidence import (
    SessionConstraint,TEJ_BOUNDS_SOURCE,TWSE_TWT84U_BOUNDS_SOURCE,_decode,ResearchReturnEvidenceStore,twse_price_bands_url,
)
from market.services.research_tej_xlsx import read_workbook,source_date,digest
from market.services.research_total_return import TAIPEI

SOURCE='2330ReviewedConditionalCashSession-v1'


class ReviewedCashEvidence(ResearchReturnEvidenceStore):
    def as_of(self,*,kind,exchange,symbol,source,starts_on,ends_on,as_of):
        rows=super().as_of(kind=kind,exchange=exchange,symbol=symbol,source=source,starts_on=starts_on,ends_on=ends_on,as_of=as_of)
        if kind=='session_constraint' and source==SOURCE:
            by_day={item.trade_date:item for item in rows}
            for alternate in (TWSE_TWT84U_BOUNDS_SOURCE,TEJ_BOUNDS_SOURCE):
                observations=super().as_of(kind=kind,exchange=exchange,symbol=symbol,source=alternate,
                    starts_on=starts_on,ends_on=ends_on,as_of=as_of)
                for item in observations:
                    existing=by_day.get(item.trade_date)
                    if existing and alternate==TWSE_TWT84U_BOUNDS_SOURCE and (
                           existing.limit_down,existing.limit_up)!=(item.limit_down,item.limit_up):
                        # Contradictory primary bounds withdraw any assumed
                        # tradability for this checkout, without rewriting it.
                        by_day[item.trade_date]=item
                    else:
                        by_day.setdefault(item.trade_date,item)
            return [by_day[day] for day in sorted(by_day)]
        return rows


def reviewed_twse_price_bands(record,folder,*,now):
    from market.services.research_price_store import _utc
    from market.services.trading_costs import ordinary_stock_tick
    key=record['date']
    if not re.fullmatch(r'\d{8}',key):
        raise ValueError('Exact TWT84U trading date required')
    day=datetime.strptime(key,'%Y%m%d').date()
    filename=key+'-TWT84U.json'
    if (record['http_status']!=200 or record['source_url']!=twse_price_bands_url(day)
            or record['body_file']!=filename or folder.is_symlink()):
        raise ValueError('Unexpected TWT84U receipt origin or name')
    path=folder/filename
    if path.is_symlink() or not 0<path.stat().st_size<=500_000:
        raise ValueError('TWT84U receipt must be a bounded original body')
    body=path.read_bytes();sha=hashlib.sha256(body).hexdigest()
    seen=datetime.fromisoformat(record['received_at']);_utc(seen);_utc(now)
    if sha!=record['sha256'] or seen>now:
        raise ValueError('TWT84U receipt SHA or observation time mismatch')
    doc=json.loads(body)
    fields=['證券代號','證券名稱','漲停價','開盤競價基準','跌停價','開盤競價基準',
            '收盤價','買進揭示價','賣出揭示價','最近成交日','可否零股交易']
    if (doc['stat']!='OK' or doc['date']!=key or doc['fields']!=fields
            or not isinstance(doc['data'],list) or len(doc['data'])>2000):
        raise ValueError('Unexpected TWT84U trading date or schema')
    matched=[row for row in doc['data'] if isinstance(row,list) and row and row[0]=='2330']
    if len(matched)!=1 or len(matched[0])!=len(fields):
        raise ValueError('Missing or ambiguous TWT84U stock row')
    upper,reference,lower=(Decimal(matched[0][i].replace(',','')) for i in (2,3,4))
    if (not all(v.is_finite() and 0<v<=1_000_000 and not v%ordinary_stock_tick(v) for v in (upper,reference,lower))
            or not lower<reference<upper):
        raise ValueError('Invalid TWT84U bounds or opening reference')
    result=SessionConstraint('TWSE','2330',TWSE_TWT84U_BOUNDS_SOURCE,day,sha,seen,seen,
        twse_price_bands_url(day),sha,'TWSE historical TWT84U, official bounds only; no tradability or fill certification.',
        None,lower,upper)
    result.payload()
    return result


def review_halt_query(receipts_path,form_receipt_path):
    records=json.loads(Path(receipts_path).read_text(encoding='utf-8'))
    if len(records)!=2:raise ValueError('Declared query and positive-control pair required')
    selected,control=records
    payloads=[]
    for record in records:
        raw=Path(record['original_path']).read_bytes()
        if record.get('http_status')!=200 or hashlib.sha256(raw).hexdigest()!=record['sha256']:
            raise ValueError('Original halt response integrity failed')
        payloads.append(json.loads(raw))
    params=parse_qs(urlsplit(selected['url']).query)
    if params!={'startDate':['20220101'],'endDate':['20261120'],'stockNo':['2330'],'querytype':['1'],'response':['json']}:
        raise ValueError('2330 historical halt query scope mismatch')
    if urlsplit(selected['url']).netloc!='www.twse.com.tw' or urlsplit(selected['url']).path!='/rwd/zh/afterTrading/TWTAWU':
        raise ValueError('Original official historical endpoint required')
    title=payloads[0].get('title','')
    if (payloads[0].get('stat')!='很抱歉，沒有符合條件的資料!'
            or '111/01/01' not in title or '115/11/20' not in title or '查詢範圍：證券' not in title):
        raise ValueError('Official response does not establish the requested no-record result')
    positive=payloads[1]
    if positive.get('stat')!='OK' or not positive.get('data') or '證券代號' not in positive.get('fields',[]):
        raise ValueError('Positive historical source control unavailable')
    code_index=positive['fields'].index('證券代號')
    if any(str(row[code_index])=='2330' for row in positive['data']):
        raise ValueError('Positive control contradicts the selected-stock absence')
    form=json.loads(Path(form_receipt_path).read_text(encoding='utf-8'))
    body=Path(form_receipt_path).parent.joinpath('v3-private-2330-halt-form.html').read_bytes()
    if hashlib.sha256(body).hexdigest()!=form['sha256']:
        raise ValueError('Published query-form contract changed')
    text=body.decode('utf-8')
    if not all(s in text for s in ('data-api="/afterTrading/TWTAWU"','name="stockNo"','name="querytype" value="1"')):
        raise ValueError('Stock query parameters are not in the official form')
    return dict(source_url=selected['url'],body_sha256=selected['sha256'],control_sha256=control['sha256'],
        form_sha256=form['sha256'],first_seen_at=selected['received_at'],
        starts_on='2022-01-01',ends_on='2026-11-20',symbol='2330',
        finding='no_registered_halt_events_in_official_stock_specific_query',
        limitations=['Not a claim about every transient technical interruption','Not broker fill or auction-depth evidence',
                     'Stock selector verified against published form; positive control verifies historical service response'])


def promote_cash_sessions(prices,evidence,tej_path,halt_receipts_path,form_receipt_path,*,now,execute=False):
    halt=review_halt_query(halt_receipts_path,form_receipt_path)
    book=read_workbook(tej_path);flags={source_date(r['年月日']):r for r in book['records']}
    with evidence._connect('ro') as con:
        raw=con.execute('SELECT payload_json,payload_sha256 FROM research_return_evidence WHERE source=?',(TEJ_BOUNDS_SOURCE,)).fetchall()
    bounds={}
    for encoded,sha in raw:
        if hashlib.sha256(encoded.encode()).hexdigest()!=sha:raise ValueError('Reported bound integrity failure')
        item=_decode(json.loads(encoded));bounds[item.trade_date]=item
    quotes={}
    for source in ('TWSE_MI_INDEX_ALLBUT0999','FugleHistoricalProvider'):
        for bar in prices.as_of(exchange='TWSE',symbol='2330',timeframe='D',source=source,
            start_at=datetime(2022,1,1,tzinfo=TAIPEI),prediction_at=now):
            quotes.setdefault(bar.bar_start_at.astimezone(TAIPEI).date(),bar)
    retained={}
    with evidence._connect('ro') as con:
        for encoded,sha in con.execute('SELECT payload_json,payload_sha256 FROM research_return_evidence WHERE source=?',(SOURCE,)):
            if hashlib.sha256(encoded.encode()).hexdigest()!=sha:raise ValueError('Derived session integrity failure')
            item=_decode(json.loads(encoded));retained[(item.trade_date,item.revision)]=item
    planned=[];unknown=[]
    for day,bound in sorted(bounds.items()):
        quote=quotes.get(day);row=flags.get(day)
        if quote is None or row is None:
            unknown.append(dict(trade_date=day.isoformat(),reason='verified_quote_or_flag_row_missing'));continue
        if quote.volume_shares is None or quote.volume_shares<1000 or quote.low==quote.high and quote.low in {bound.limit_down,bound.limit_up}:
            unknown.append(dict(trade_date=day.isoformat(),reason='insufficient_printed_liquidity_or_locked_limit'));continue
        if not bound.limit_down<=quote.low<=quote.high<=bound.limit_up:
            unknown.append(dict(trade_date=day.isoformat(),reason='quote_conflicts_with_session_bounds'));continue
        if row.get('處置股票(D)') or row.get('全額交割(Y)'):
            unknown.append(dict(trade_date=day.isoformat(),reason='explicit_disposition_or_cash_settlement_requires_separate_execution_review'));continue
        revision=digest(dict(halt=halt,bounds=bound.payload(),price=list(quote.row()),source_flags_sha256=digest(row)))
        item=SessionConstraint('TWSE','2330',SOURCE,day,revision,now,now,halt['source_url'],halt['body_sha256'],
            'Derived: official scoped no-registered-halt response + verified original daily print + aligned TEJ bounds; '+
            'conditional observed open/close cash label only; unmarked disposition/full-cash fields are NOT certified absent; no broker fill guarantee',
            True,bound.limit_down,bound.limit_up)
        planned.append(retained.get((day,revision),item))
    result=dict(status='completed' if execute else 'dry_run',source=SOURCE,planned=len(planned),inserted=0,unknown=unknown,
        halt_evidence=halt,strategy_execution_certified=False,formal_mysql_writes=0,
        derivation_policy='scoped_registered_halt_absence_plus_observed_unlocked_cash_price_prints_v1')
    if execute:result['inserted']=evidence.append_evidence(planned)
    return result
