"""Offline verification of actual minute receipts; never authorizes HTTP access."""
from datetime import datetime,time
from decimal import Decimal
from pathlib import Path
import hashlib,json,re
from market.providers.minute_candles import parse_minute_payload
from market.services.research_intraday_labels import IntradayMinuteReceipt
from market.services.research_price_store import PriceObservation,_utc
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI


def original_minute_receipt_proofs(payload,root):
    """A local row checksum alone cannot satisfy original-receipt provenance."""
    root=Path(root).resolve();signal=datetime.fromisoformat(payload['prediction_at']);proofs={};size=0
    rows=payload['provenance']['minute_rows']
    if not rows:raise FileNotFoundError('No observed minute lineage')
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
