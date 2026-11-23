from dataclasses import replace
from datetime import date,datetime,timezone
from decimal import Decimal
import hashlib

import pytest

from market.services import research_tej_bounds as intake
from market.services.research_return_evidence import ResearchReturnEvidenceStore,SessionConstraint,TEJ_BOUNDS_SOURCE

NOW=datetime(2026,11,22,15,tzinfo=timezone.utc)


def constraint():
    return SessionConstraint('TWSE','2330',TEJ_BOUNDS_SOURCE,date(2022,1,4),'r1',NOW,NOW,
        'tej-local://sha256/'+'a'*64+'/20261122195515DataExport.xlsx','a'*64,'isolated reported bounds only',None,Decimal(90),Decimal(110))


def test_local_bounds_do_not_certify_tradability(tmp_path):
    item=constraint();assert item.payload()['tradable'] is None
    store=ResearchReturnEvidenceStore(tmp_path/'evidence.sqlite3');store.initialize()
    assert store.append_evidence([item])==1
    assert store.append_evidence([item])==0
    saved=store.as_of(kind='session_constraint',exchange='TWSE',symbol='2330',source=TEJ_BOUNDS_SOURCE,
        starts_on=item.trade_date,ends_on=item.trade_date,as_of=NOW)
    assert saved[0].tradable is None and saved[0].limit_up==Decimal(110)


@pytest.mark.parametrize('change',[
    dict(tradable=True),dict(source_url='https://www.twse.com.tw/fake-tej-official-origin'),
    dict(source_url='tej-local://sha256/'+'b'*64+'/20261122195515DataExport.xlsx')])
def test_local_source_cannot_impersonate_halt_or_original_digest(change):
    with pytest.raises(ValueError):replace(constraint(),**change).payload()


def test_previous_session_bounds_are_shifted_and_resume_preserves_time(tmp_path,monkeypatch):
    path=tmp_path/'20261122195515DataExport.xlsx';path.write_bytes(b'isolated-workbook-identity')
    sha=hashlib.sha256(path.read_bytes()).hexdigest()
    rows=[{'年月日':'2021/12/30','次日漲停價':'110','次日跌停價':'90','最高價(元)':'102','最低價(元)':'98'},
          {'年月日':'2022/01/03','次日漲停價':'121','次日跌停價':'99','最高價(元)':'105','最低價(元)':'100'},
          {'年月日':'2022/01/04','次日漲停價':'132','次日跌停價':'108','最高價(元)':'120','最低價(元)':'110'}]
    monkeypatch.setattr(intake,'read_workbook',lambda _:dict(sha256=sha,headers=list(rows[0]),records=rows))
    class Calendars:
        def sessions_as_of(self,**kw):
            days=[date(2021,12,30)] if kw['since'].year==2021 else [date(2022,1,3),date(2022,1,4)] if kw['since'].year==2022 else []
            return dict(status='available',sessions=days,sources=[dict(revision='isolated-'+str(kw['since'].year))])
    evidence=ResearchReturnEvidenceStore(tmp_path/'evidence.sqlite3')
    assert intake.import_2330_reported_bounds(path,Calendars(),evidence,now=NOW,execute=False)['planned']==2
    assert not evidence.path.exists()
    assert intake.import_2330_reported_bounds(path,Calendars(),evidence,now=NOW,execute=True)['inserted']==2
    from datetime import timedelta
    assert intake.import_2330_reported_bounds(path,Calendars(),evidence,now=NOW+timedelta(seconds=1),execute=True)['inserted']==0
    saved=evidence.as_of(kind='session_constraint',exchange='TWSE',symbol='2330',source=TEJ_BOUNDS_SOURCE,
        starts_on=date(2022,1,3),ends_on=date(2022,1,4),as_of=NOW+timedelta(seconds=1))
    assert [(c.trade_date,c.limit_up,c.first_seen_at) for c in saved]==[(date(2022,1,3),Decimal(110),NOW),(date(2022,1,4),Decimal(121),NOW)]
