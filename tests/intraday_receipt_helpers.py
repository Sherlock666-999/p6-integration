"""Synthetic original-response fixtures; never production source receipts."""
from decimal import Decimal
import hashlib,json
from market.services.research_price_store import _utc


def archive_packet(root,rows,received):
    def value(v):return str(v) if isinstance(v,Decimal) else json.dumps(v,separators=(',',':'))
    data='['+','.join('{'+','.join(json.dumps(k)+':'+value(v) for k,v in row.items())+'}' for row in rows)+']'
    body=('{"symbol":"2330","timeframe":"1","exchange":"TWSE","market":"TSE","type":"EQUITY","data":'+data+'}').encode()
    digest=hashlib.sha256(body).hexdigest();folder=root/'v3-intraday-original-receipts';folder.mkdir(exist_ok=True)
    (folder/(digest+'.body')).write_bytes(body)
    meta=dict(schema='original-minute-source-receipt-v1',source_id='FugleMinuteCandleProvider',
        source_url='https://api.fugle.tw/marketdata/v1.0/stock/intraday/candles/2330?timeframe=1&sort=asc',
        source_version='fugle-stock-1m-original-v1',http_status=200,document_sha256=digest,
        received_at=_utc(received),first_seen_at=_utc(received))
    (folder/(digest+'.meta.json')).write_text(json.dumps(meta),encoding='utf-8')
    return digest
