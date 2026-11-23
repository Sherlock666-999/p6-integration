import base64
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import json
import sqlite3

import pytest

from market.services.research_2330_official_csv import import_official_2330
from market.services.research_settlement_inputs import settlement_price_source


def inputs(tmp_path):
    day = '2022-01-03'
    url = 'https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=20220103&type=ALLBUT0999&response=json'
    payload = dict(stat='OK', date='20220103', tables=[dict(
        fields=['證券代號', '開盤價', '最高價', '最低價', '收盤價', '成交股數', '成交金額', '成交筆數'],
        data=[['2330', '615', '620', '610', '618', '2001', '1230000', '20']])])
    body = json.dumps(payload, ensure_ascii=False).encode()
    sha = hashlib.sha256(body).hexdigest()
    receipt = dict(archive_version=1, date=day, kind='trading', source='TWSE_MI_INDEX_ALLBUT0999',
                   source_url=url, retrieved_at_utc='2026-11-22T10:00:00+00:00',
                   receipt_sha256=sha, response_date_status='matched', raw_response_b64=base64.b64encode(body).decode())
    raw = tmp_path / 'raw'
    raw.mkdir()
    (raw / '20220103.json.gz').write_bytes(gzip.compress(json.dumps(receipt).encode()))
    path = tmp_path / 'daily.csv'
    row = dict(trade_date=day, market='TWSE', code='2330', source='TWSE_MI_INDEX_ALLBUT0999',
               source_url=url, receipt_sha256=sha, retrieved_at_utc=receipt['retrieved_at_utc'],
               open='615', high='620', low='610', close='618', volume_shares='2001', turnover_twd='1230000', transactions='20')
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)
    master = tmp_path / 'master.csv'
    master.write_text('代號,TSE上市日,OTC上市日,下市日期,TSE 產業別,國際證券編號\n2330,1994-09-05,,,24,TW0002330008\n', encoding='utf-8')
    kwargs = dict(raw_root=raw, master_path=master, archive=tmp_path / 'research.sqlite3',
                  now=datetime(2026, 11, 22, 12, tzinfo=timezone.utc))
    return path, receipt, kwargs


def test_original_wire_verified_exact_volume_and_repeat(tmp_path):
    path, _, kwargs = inputs(tmp_path)
    assert import_official_2330(path, **kwargs)['inserted'] == 0
    assert not kwargs['archive'].exists()
    assert import_official_2330(path, **kwargs, execute=True)['inserted'] == 1
    assert import_official_2330(path, **kwargs, execute=True)['inserted'] == 0
    with sqlite3.connect(kwargs['archive']) as con:
        assert con.execute('SELECT volume_shares,first_seen_at FROM research_price_bar').fetchone() == (2001, '2026-11-22T10:00:00.000000+00:00')
        plan = json.loads(con.execute('SELECT plan_json FROM research_job_run LIMIT 1').fetchone()[0])
    assert plan['receipts'][0]['wire_sha_independently_recomputed'] is True


def test_wire_tamper_rejected_before_database_creation(tmp_path):
    path, receipt, kwargs = inputs(tmp_path)
    receipt['receipt_sha256'] = 'a' * 64
    (kwargs['raw_root'] / '20220103.json.gz').write_bytes(gzip.compress(json.dumps(receipt).encode()))
    with pytest.raises(ValueError, match='checksum'):
        import_official_2330(path, **kwargs, execute=True)
    assert not kwargs['archive'].exists()


def test_csv_tamper_rejected_before_database_creation(tmp_path):
    path, _, kwargs = inputs(tmp_path)
    text = path.read_text(encoding='utf-8').replace(',2001,', ',2002,')
    path.write_text(text, encoding='utf-8')
    with pytest.raises(ValueError, match='differs'):
        import_official_2330(path, **kwargs, execute=True)
    assert not kwargs['archive'].exists()


def test_official_receipt_source_remains_market_specific():
    assert settlement_price_source('TWSE', 'TWSE_MI_INDEX_ALLBUT0999') == 'TWSE_MI_INDEX_ALLBUT0999'
    with pytest.raises(ValueError):
        settlement_price_source('TPEX', 'TWSE_MI_INDEX_ALLBUT0999')
    with pytest.raises(ValueError):
        settlement_price_source('TWSE', 'TEJ_PRO_XLSX_2330_DAILY_V1_ADJUSTMENT_UNCONFIRMED')
