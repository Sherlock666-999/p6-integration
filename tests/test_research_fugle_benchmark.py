"""Isolated index-source contract checks, not real historical performance."""
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
import json

import pytest

from market.services.research_fugle_benchmark import promote_benchmark_receipt
from market.services.research_return_evidence import ResearchReturnEvidenceStore, SessionConstraint
from market.services.research_total_return import TAIPEI

DAY=date(2025,3,4)
SEEN=datetime(2026,11,22,2,24,tzinfo=TAIPEI)


def body(**changes):
    rows=[dict(date=f'2025-03-04T{hour}:00.000+08:00',open=100,high=102,low=99,close=101,volume=0)
        for hour in ('09:00','13:30')]
    payload=dict(symbol='IR0001',exchange='TWSE',market='TSE',type='INDEX',timeframe='1',sort='asc',data=rows)
    payload.update(changes)
    return json.dumps(payload).encode()


def test_index_endpoints_promote_idempotently_without_volume_as_shares(tmp_path):
    store=ResearchReturnEvidenceStore(tmp_path/'evidence.sqlite3')
    dry=promote_benchmark_receipt(store,body=body(),trade_date=DAY,fetched_at=SEEN)
    assert dry['status']=='ready_to_promote' and not store.path.exists()
    assert dry['minute_gaps']==269 and dry['volume_interpretation']=='unused_index_not_stock_shares'
    first=promote_benchmark_receipt(store,body=body(),trade_date=DAY,fetched_at=SEEN,execute=True)
    assert first['inserted']==1
    assert promote_benchmark_receipt(store,body=body(),trade_date=DAY,fetched_at=SEEN,execute=True)['inserted']==0
    rows=store.as_of(kind='total_return_benchmark',exchange='TWSE',symbol='IR0001',
        source=first['source'],starts_on=DAY,ends_on=DAY,as_of=SEEN)
    assert len(rows)==1 and rows[0].open==Decimal('100') and rows[0].close==Decimal('101')
    assert rows[0].first_seen_at==rows[0].available_at==SEEN
    assert rows[0].reference_market=='TWSE'
    with pytest.raises(ValueError):replace(rows[0],reference_market='TAIWAN_BROAD').payload()
    with pytest.raises(ValueError):replace(rows[0],symbol='IX0001').payload()
    with pytest.raises(ValueError):replace(rows[0],source_url=rows[0].source_url+'&api_key=secret').payload()
    with pytest.raises(ValueError):
        SessionConstraint('TWSE','2330',first['source'],DAY,'v1',SEEN,SEEN,rows[0].source_url,
            'a'*64,'Not an exchange constraint',True,Decimal('90'),Decimal('110')).payload()


@pytest.mark.parametrize('change',[{'symbol':'IX0001'},{'exchange':'TPEX'},{'type':'EQUITY'},{'timeframe':'D'}])
def test_wrong_index_or_timeframe_does_not_create_archive(tmp_path,change):
    store=ResearchReturnEvidenceStore(tmp_path/'evidence.sqlite3')
    with pytest.raises(ValueError):promote_benchmark_receipt(store,body=body(**change),trade_date=DAY,fetched_at=SEEN,execute=True)
    assert not store.path.exists()


def test_missing_open_or_terminal_bar_cannot_be_replaced_by_nearest_minute(tmp_path):
    store=ResearchReturnEvidenceStore(tmp_path/'evidence.sqlite3')
    for clock in ('09:01','13:29'):
        payload=json.loads(body())
        payload['data'][0 if clock=='09:01' else 1]['date']='2025-03-04T'+clock+':00+08:00'
        with pytest.raises(ValueError):
            promote_benchmark_receipt(store,body=json.dumps(payload).encode(),trade_date=DAY,fetched_at=SEEN,execute=True)
    assert not store.path.exists()


def test_unfinished_final_minute_or_duplicate_is_not_promoted(tmp_path):
    store=ResearchReturnEvidenceStore(tmp_path/'evidence.sqlite3')
    with pytest.raises(ValueError):
        promote_benchmark_receipt(store,body=body(),trade_date=DAY,
            fetched_at=datetime(2025,3,4,13,30,59,tzinfo=TAIPEI),execute=True)
    payload=json.loads(body());payload['data'].append(payload['data'][-1])
    with pytest.raises(ValueError):promote_benchmark_receipt(store,body=json.dumps(payload).encode(),trade_date=DAY,fetched_at=SEEN,execute=True)
    assert not store.path.exists()
