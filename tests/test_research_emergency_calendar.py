from copy import deepcopy
from datetime import date,datetime,timezone,timedelta
import pytest

from market.services.research_calendar import ResearchCalendarStore,validate_calendar_supplements

NOW=datetime(2026,11,22,10,tzinfo=timezone.utc)


def schedule():
    return dict(exchange='TWSE',year=2023,source_url='https://www.twse.com.tw/annual',
        closed_dates=['2023-08-03'],fetched_at=(NOW-timedelta(days=1)).isoformat(),
        supplemental_closures=[dict(exchange='TWSE',closed_date='2023-08-03',
            source_url='https://investoredu.twse.com.tw/test-only.pdf',body_sha256='a'*64,
            retrieved_at=NOW.isoformat(),source_published_on='2023-08-02',
            closure_scope='full_session',verification_version='official-body-reviewed-v1')])


def test_supplement_changes_hash_preserves_old_asof_and_idempotence(tmp_path):
    store=ResearchCalendarStore(tmp_path/'calendar.sqlite3');store.initialize()
    annual=schedule();annual.pop('supplemental_closures');annual['closed_dates']=[]
    prior=NOW-timedelta(hours=1)
    assert store.append_calendar(annual,observed_at=prior)
    old=store.calendar_as_of(exchange='TWSE',year=2023,prediction_at=prior)
    assert store.append_calendar(schedule(),observed_at=NOW)
    assert not store.append_calendar(schedule(),observed_at=NOW+timedelta(seconds=1))
    current=store.calendar_as_of(exchange='TWSE',year=2023,prediction_at=NOW)
    assert current['content_sha256']!=old['content_sha256']
    assert current['supplemental_closures'][0]['source_published_on']=='2023-08-02'
    assert store.calendar_as_of(exchange='TWSE',year=2023,prediction_at=prior)==old
    assert store.sessions_as_of(exchange='TWSE',since=date(2023,8,2),until=date(2023,8,4),prediction_at=NOW)['sessions']==[date(2023,8,2),date(2023,8,4)]
    with pytest.raises(ValueError):validate_calendar_supplements(current,as_of=prior)


@pytest.mark.parametrize('change',[
    {'exchange':'TPEX'}, {'body_sha256':'unverified'},
    {'source_url':'https://www.example.com/closure'},
    {'retrieved_at':(NOW+timedelta(seconds=1)).isoformat()},
    {'source_published_on':'2023-08-04'}, {'closed_date':'2024-08-03'},
    {'closure_scope':'partial'},
])
def test_unverified_cross_market_and_future_evidence_rejected(change):
    value=schedule();value['available_at']=NOW.isoformat()
    value['supplemental_closures'][0].update(change)
    with pytest.raises(ValueError):validate_calendar_supplements(value,as_of=NOW)


def test_same_annual_closures_new_proof_is_retained_as_new_revision(tmp_path):
    store=ResearchCalendarStore(tmp_path/'calendar.sqlite3');store.initialize()
    value=schedule();value.pop('supplemental_closures')
    store.append_calendar(value,observed_at=NOW-timedelta(seconds=1))
    assert store.append_calendar(schedule(),observed_at=NOW)
    changed=deepcopy(schedule());changed['supplemental_closures'][0]['body_sha256']='b'*64
    assert store.append_calendar(changed,observed_at=NOW+timedelta(seconds=1))
