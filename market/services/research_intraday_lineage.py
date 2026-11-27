"""Offline verification of actual minute receipts; never authorizes HTTP access."""
from datetime import date,datetime,time
from decimal import Decimal
from pathlib import Path
import hashlib,json,re
from urllib.parse import parse_qs,urlsplit
from market.providers.minute_candles import parse_minute_payload
from market.services.research_intraday_labels import IntradayMinuteReceipt
from market.services.research_price_store import PriceObservation,_utc
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI

WARMUP_POLICY='verified-completed-historical-prior-sessions-v1'


def historical_warmup_proofs(rows,root,signal):
    from market.services.research_historical_minute_backfill import RECEIPTS,SCHEMA,SOURCE,historical_url
    proofs={};packets={};total_bytes=0
    for raw in rows:
        row=PriceObservation(*raw[:4],*map(datetime.fromisoformat,raw[4:8]),raw[8],*map(Decimal,raw[9:13]),raw[13]);row.row()
        digest=row.revision
        if digest not in proofs:
            if len(proofs)>=10 or not re.fullmatch('[a-f0-9]{64}',digest):
                raise ValueError('Invalid historical warmup receipt count or identity')
            folder=root/RECEIPTS;body_path=folder/(digest+'.body');meta_path=folder/(digest+'.json')
            if folder.is_symlink() or body_path.is_symlink() or meta_path.is_symlink():
                raise ValueError('Historical receipt aliases are not allowed')
            if body_path.stat().st_size>5_000_000 or meta_path.stat().st_size>16_000:
                raise ValueError('Historical warmup receipt exceeds byte budget')
            body=body_path.read_bytes();total_bytes+=len(body)
            if total_bytes>50_000_000:
                raise ValueError('Historical warmup total receipt budget exceeded')
            meta=json.loads(meta_path.read_text(encoding='utf-8'))
            body_sha=hashlib.sha256(body).hexdigest()
            url=meta['source_url'];query=parse_qs(urlsplit(url).query)
            first=date.fromisoformat(query['from'][0]);last=date.fromisoformat(query['to'][0])
            received=datetime.fromisoformat(meta['received_at']);_utc(received)
            if (meta['schema']!=SCHEMA or meta['revision']!=digest or meta['body_sha256']!=body_sha
                    or digest!=sha([url,body_sha]) or url!=historical_url(first,last)
                    or not 0<=(last-first).days<20 or not last<received.astimezone(TAIPEI).date()
                    or received>signal or meta['historical_pit_certified'] is not False
                    or not re.fullmatch('[a-f0-9]{64}',meta['permission_sha256'])):
                raise ValueError('Historical warmup receipt is out of scope or SHA-mismatched')
            doc=json.loads(body.decode('utf-8'),parse_float=Decimal)
            if (not isinstance(doc,dict) or doc.get('exchange')!='TWSE'
                    or doc.get('market','TSE')!='TSE' or doc.get('type','EQUITY')!='EQUITY'):
                raise ValueError('Historical warmup receipt market does not match')
            bars=parse_minute_payload(doc,'2330')
            if not 1<=len(bars)<=20*266 or any(not first<=b.started_at.astimezone(TAIPEI).date()<=last for b in bars):
                raise ValueError('Historical warmup rows exceed source scope')
            proofs[digest]=meta
            packets[digest]=(received,{b.started_at:b for b in bars})
        received,by_start=packets[digest];bar=by_start.get(row.bar_start_at)
        if (row.source!=SOURCE or bar is None or bar.volume_lots is None
                or row.bar_start_at.astimezone(TAIPEI).date()>=signal.astimezone(TAIPEI).date()
                or row.bar_end_at>received or row.available_at!=received or row.first_seen_at!=received
                or (row.open,row.high,row.low,row.close,row.volume_shares)!=(bar.open,bar.high,bar.low,bar.close,bar.volume_lots*1000)):
            raise ValueError('Historical warmup row does not match an eligible retained receipt')
    return [proofs[digest] for digest in sorted(proofs)]


def reviewed_historical_session_receipt(root,day,as_of):
    """Use a verified batch as exit evidence, retaining every original byte."""
    from market.services.research_historical_minute_backfill import RECEIPTS,SOURCE,complete_day,groups_at
    rows=groups_at(root,day,day,as_of).get(day,[])
    if not complete_day(rows) or any(row.source!=SOURCE for row in rows):
        return None
    proofs=historical_warmup_proofs([list(row.row()) for row in rows],root,as_of)
    if len(proofs)!=1:
        raise ValueError('One independently retained receipt must cover the exit session')
    meta=proofs[0]
    body=(root/RECEIPTS/(meta['revision']+'.body')).read_bytes()
    if hashlib.sha256(body).hexdigest()!=meta['body_sha256']:
        raise ValueError('Historical exit receipt changed during verification')
    receipt=IntradayMinuteReceipt(body,meta['source_url'],datetime.fromisoformat(meta['received_at']))
    if not receipt.candles(day,as_of):
        raise ValueError('Historical exit receipt did not contain a qualified session')
    return receipt


def original_minute_receipt_proofs(payload,root):
    """A local row checksum alone cannot satisfy original-receipt provenance."""
    root=Path(root).resolve();signal=datetime.fromisoformat(payload['prediction_at']);proofs={};size=0
    rows=payload['provenance']['minute_rows']
    if not rows:raise FileNotFoundError('No observed minute lineage')
    if payload['provenance'].get('warmup_policy')==WARMUP_POLICY:
        from market.services.research_historical_minute_backfill import SOURCE as HISTORICAL_SOURCE
        historical=[row for row in rows if row[3]==HISTORICAL_SOURCE]
        live=[row for row in rows if row[3]!=HISTORICAL_SOURCE]
        live_only=dict(payload,provenance=dict(source=payload['provenance']['source'],minute_rows=live))
        return original_minute_receipt_proofs(live_only,root)+historical_warmup_proofs(historical,root,signal)
    revisions={r[8] for r in rows}
    if len(revisions)>32:raise ValueError('Minute source receipt count budget exceeded')
    bodies={}
    for digest in sorted(revisions):
        if not re.fullmatch('[a-f0-9]{64}',digest):raise FileNotFoundError('Minute revision is not an original receipt SHA')
        folder=root/'v3-intraday-original-receipts';body_path=folder/(digest+'.body');meta_path=folder/(digest+'.meta.json')
        if not body_path.resolve().is_relative_to(root) or not meta_path.resolve().is_relative_to(root):raise ValueError('Minute receipt path escaped root')
        if body_path.stat().st_size>5000000 or meta_path.stat().st_size>16384:raise ValueError('Minute receipt byte budget exceeded')
        body=body_path.read_bytes();size+=len(body)
        if size>50000000:raise ValueError('Minute snapshot total source byte budget exceeded')
        meta=json.loads(meta_path.read_text(encoding='utf-8-sig'))
        from market.services.research_minute_source import receipt_state
        from market.services.fugle_minute_permission import SOURCE as ORIGINAL_SOURCE
        state=receipt_state(root,digest,required=payload['provenance']['source']==ORIGINAL_SOURCE)
        if state and state['status']!='active':raise ValueError('Original minute receipt was withdrawn')
        required={'schema','source_id','source_url','source_version','http_status','document_sha256','received_at','first_seen_at'}
        if (set(meta)!=required or meta['schema']!='original-minute-source-receipt-v1' or meta['source_id']!='FugleMinuteCandleProvider'
            or meta['source_version']!='fugle-stock-1m-original-v1' or meta['http_status']!=200
            or meta['document_sha256']!=digest or hashlib.sha256(body).hexdigest()!=digest):
            raise ValueError('Original minute source receipt identity/SHA mismatch')
        received=datetime.fromisoformat(meta['received_at']);seen=datetime.fromisoformat(meta['first_seen_at'])
        _utc(received);_utc(seen)
        if not received<=seen<=signal:raise ValueError('Minute source was not actually available before signal')
        doc=json.loads(body.decode('utf-8'),parse_float=Decimal)
        if doc.get('exchange','TWSE')!='TWSE' or doc.get('market','TSE')!='TSE' or doc.get('type','EQUITY')!='EQUITY':
            raise ValueError('Original minute receipt belongs to another market or asset')
        bars=parse_minute_payload(doc,'2330')
        if not bars or len(bars)>10000 or any(b.started_at>received for b in bars):raise ValueError('Original receipt contains future-start minute or exceeds scope')
        # This validates fixed URL/stock/session rules without calling a source.
        # A forming last candle is permitted in the receipt, never in inputs.
        IntradayMinuteReceipt(body,meta['source_url'],received).validate_source_scope()
        if any(not time(9)<=b.started_at.astimezone(TAIPEI).time()<=time(13,30)
            or time(13,25)<=b.started_at.astimezone(TAIPEI).time()<time(13,30) for b in bars):
            raise ValueError('Original ordinary-stock receipt has invalid session clock')
        bodies[digest]={_utc(b.started_at):b for b in bars};proofs[digest]=meta
    for raw in rows:
        row=PriceObservation(*raw[:4],*map(datetime.fromisoformat,raw[4:8]),raw[8],*map(Decimal,raw[9:13]),raw[13]);row.row()
        meta=proofs[row.revision];bar=bodies[row.revision].get(_utc(row.bar_start_at))
        if (bar is None or bar.volume_lots is None or row.first_seen_at<datetime.fromisoformat(meta['first_seen_at'])
            or row.bar_end_at>datetime.fromisoformat(meta['received_at']) or row.available_at is None or row.available_at>signal
            or (row.open,row.high,row.low,row.close,row.volume_shares)!=(bar.open,bar.high,bar.low,bar.close,bar.volume_lots*1000)):
            raise ValueError('Observed minute does not match its completed original receipt')
    return [proofs[digest] for digest in sorted(proofs)]


def bind_original_minute_receipts(payload,root):
    try:proofs=original_minute_receipt_proofs(payload,root)
    except FileNotFoundError:
        payload.update(status='blocked_data',source_receipt_status='original_receipt_missing')
        payload['missing_reasons'].append('original_minute_receipt_body_or_metadata_missing')
        return payload
    payload['source_receipt_status']='original_receipts_verified'
    payload['provenance']['source_receipts']=proofs
    payload['input_sha256']=sha(payload['provenance'])
    return payload
