"""Isolated synthetic engineering receipts; never real warmup performance."""
import csv,gzip,hashlib,json
from datetime import date,datetime,timezone,timedelta
import pytest
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_twse_csv import audit_import,eligibility

NOW=datetime(2026,11,22,10,tzinfo=timezone.utc)


@pytest.fixture
def inputs(tmp_path):
    master=tmp_path/'master.csv'
    fields=['代號','TSE上市日','OTC上市日','下市日期','TSE 產業別','國際證券編號']
    with master.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(fields)
        for code,listed,ended,industry in [('2330','1994/09/05','','24'),('2841','1999/01/08','2022/08/04','14'),
            ('6000','2021/01/05','','24'),('7777','2022/01/01','','24'),('9105','2003/09/22','','91')]:
            writer.writerow([code,listed,'',ended,industry,'TW0002330008'])
    raw=tmp_path/'daily_raw';raw.mkdir()
    rows=[]
    source_fields=['證券代號','開盤價','最高價','最低價','收盤價','成交股數','成交金額','成交筆數']
    days=[date(2021,1,4),date(2021,1,5),date(2021,1,6)]
    for day in days:
        data=[[code,'10','12','9','11','1,234','13,574','5'] for code in ('2330','2841','6000','7777','9105','0050','020001','2882A','000001')]
        url='https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date='+day.strftime('%Y%m%d')+'&type=ALLBUT0999&response=json'
        received=(NOW-timedelta(minutes=1)).isoformat()
        envelope=dict(kind='trading',date=day.isoformat(),url=url,retrieved_at_utc=received,
            receipt_sha256='a'*64,payload=dict(stat='OK',fields9=source_fields,data9=data))
        (raw/(day.strftime('%Y%m%d')+'.json.gz')).write_bytes(gzip.compress(json.dumps(envelope).encode()))
        for item in data:
            rows.append(dict(trade_date=day.isoformat(),market='TWSE',code=item[0],
                **dict(zip(('open','high','low','close','volume_shares','turnover_twd','transactions'),[v.replace(',','') for v in item[1:]])),
                source='TWSE_MI_INDEX_ALLBUT0999',source_url=url,receipt_sha256='a'*64,retrieved_at_utc=received))
    path=tmp_path/'source.csv'
    def write(items):
        with path.open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=rows[0]);writer.writeheader();writer.writerows(items)
    write(rows)
    calendars=ResearchCalendarStore(tmp_path/'calendar.sqlite3');calendars.initialize()
    all_days=[date(2021,1,1)+timedelta(days=i) for i in range(365)]
    calendars.append_calendar(dict(exchange='TWSE',year=2021,closed_dates=[d.isoformat() for d in all_days if d not in days],
        source_url='https://www.twse.com.tw/test-calendar',fetched_at=(NOW-timedelta(hours=1)).isoformat()),observed_at=NOW-timedelta(hours=1))
    return path,master,calendars,tmp_path/'research.sqlite3',rows,write


def test_dry_run_then_resumable_real_writer_keeps_later_delisted_and_excludes_products(inputs):
    path,master,calendars,archive,_,_=inputs
    before=hashlib.sha256(path.read_bytes()).hexdigest()
    result=audit_import(path,master,calendars,archive,now=NOW)
    assert not archive.exists() and result['statistics']['ordinary_accepted']==8
    assert result['ordinary_symbols']==3 and result['missing_market_dates']==[]
    assert next(s for s in result['stocks'] if s['symbol']=='2841')['later_delisted']
    first=audit_import(path,master,calendars,archive,execute=True,max_batches=1,now=NOW)
    assert first['inserted']==2 and first['remaining_batches']==2 and first['status']=='paused'
    resumed=audit_import(path,master,calendars,archive,execute=True,now=NOW)
    assert resumed['inserted']==6 and resumed['status']=='complete'
    saved=hashlib.sha256(archive.read_bytes()).hexdigest()
    assert audit_import(path,master,calendars,archive,execute=True,now=NOW)['inserted']==0
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==saved
    assert hashlib.sha256(path.read_bytes()).hexdigest()==before


def test_changed_csv_cannot_be_promoted_as_original_payload(inputs):
    path,master,calendars,archive,rows,write=inputs
    rows[0]['volume_shares']='1234000';write(rows)
    with pytest.raises(ValueError,match='reconcile'):
        audit_import(path,master,calendars,archive,execute=True,now=NOW)
    assert not archive.exists()


def test_identical_duplicates_counted_conflicting_duplicates_blocked(inputs):
    path,master,calendars,archive,rows,write=inputs
    write([rows[0],*rows])
    assert audit_import(path,master,calendars,archive,now=NOW)['statistics']['identical_duplicates']==1
    different=dict(rows[0],close='99');write([different,*rows])
    with pytest.raises(ValueError):audit_import(path,master,calendars,archive,execute=True,now=NOW)
    assert not archive.exists()


def test_market_lifecycle_is_dated_not_current_survival():
    info={'listed':date(2020,1,1),'otc':date(2021,7,1),'delisted':date(2022,1,1),
          'industry':'24','isin':'TW0002330008'}
    assert eligibility('2330',date(2021,6,30),{'2330':info})=='ordinary_reconstructed'
    assert eligibility('2330',date(2021,7,1),{'2330':info})=='after_transfer_to_tpex'
    assert eligibility('0050',date(2021,1,4),{})=='non_ordinary_code_shape'
    assert eligibility('9103',date(2021,1,4),{})=='depositary_receipt'
