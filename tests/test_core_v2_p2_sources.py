from datetime import timedelta
import json
from urllib.error import HTTPError

import pytest

from market.services import news_probability_adjustment as npa
from market.services.core_v2_npa import evidence_snapshot
from market.services.fed_policy_facts import METRIC, SOURCE_KEY, decisions, parse_statement
from market.services.news_intelligence import fetch, prepare, sync_source, connect
from market.services.news_intelligence_sources import SOURCES
from market.services.news_release_calendar import release_plan
from market.services.sec_edgar_facts import ISSUERS, EdgarAccess, approved_agent, parse_submissions
from test_core_v2_npa import CUTOFF, source_observation

SOURCES_BY_KEY = {s.feed.key: s for s in SOURCES}
FED_URL = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261207a.htm"


def fed_body(published, change):
    row = dict(published_at=published.isoformat(),period="20261207",url=FED_URL,
               statement_hash="a"*64,facts=dict(source=SOURCE_KEY,metric=METRIC,value=change))
    return json.dumps([row]).encode()


def test_fomc_requires_official_fresh_article_and_extracts_stated_move():
    spec=SOURCES_BY_KEY[SOURCE_KEY].feed
    feed=(f"<rss><channel><item><title>Federal Reserve issues FOMC statement</title>"
          f"<link>{FED_URL}</link><pubDate>{CUTOFF:%a, %d %b %Y %H:%M:%S GMT}</pubDate>"
          "</item></channel></rss>").encode()
    assert list(decisions(feed,spec,CUTOFF))[0][1]=="20261207"
    assert list(decisions(feed,spec,CUTOFF-timedelta(seconds=1)))==[]
    assert list(decisions(feed.replace(b"www.federalreserve.gov",b"example.org"),spec,CUTOFF))==[]
    statement=(b"<p>The Committee decided to lower the target range for the federal funds rate "
               b"by 1/4 percentage point to 3-3/4 to 4 percent.</p>")
    result=parse_statement(statement)
    assert result["value"]==-25 and result["target_lower_pct"]==3.75 and result["expectation"] is None
    assert parse_statement(b"Maintain the target range for the federal funds rate at 3.75 to 4 percent.")["value"]==0
    with pytest.raises(ValueError,match="unverified_fomc"):
        parse_statement(b"Other non-Board content or unrelated statement")


def test_fed_feature_requires_commit_deduplicates_and_quarantines_changed_statement(tmp_path):
    path=tmp_path/"news.sqlite"
    source_observation(path)
    source=SOURCES_BY_KEY[SOURCE_KEY]
    start=CUTOFF-timedelta(minutes=5)
    published=start-timedelta(minutes=40)
    signal_record=dict(market="TWSE",symbol="2330",data_cutoff=CUTOFF.isoformat(),forecast_type="intraday",
                       publication_mode="scheduled",model_version="core",calibration_version="raw")
    with connect(path) as db:
        clock=iter([start,start,start,CUTOFF+timedelta(seconds=1)])
        first=sync_source(db,source,clock=lambda:next(clock),transport=lambda *_:(200,fed_body(published,-25),"",""))
        assert first["new_events"]==1
        before=evidence_snapshot(path,signal_record)
        assert before["macro"]==[]
        later=CUTOFF+timedelta(minutes=16)
        signal_record["data_cutoff"]=later.isoformat()
        snap=evidence_snapshot(path,signal_record)
        assert snap["macro"][0]["value"]==-25 and snap["macro"][0]["published_at"]==published.isoformat()
        assert npa.news_signal(signal_record,snap).macro[-2]<0
        legacy={**snap,"macro":[]}
        del legacy["feature_contract"]
        assert npa.evidence_scope(signal_record,3,snap)!=npa.evidence_scope(signal_record,3,legacy)
        same=sync_source(db,source,clock=lambda:later,transport=lambda *_:(200,fed_body(published,-25),"",""))
        assert same["new_events"]==same["research_events"]==0
        changed=later+timedelta(minutes=16)
        correction=sync_source(db,source,clock=lambda:changed,transport=lambda *_:(200,fed_body(published,25),"",""))
        assert correction["new_events"]==0 and correction["research_events"]==1
        assert evidence_snapshot(path,{**signal_record,"data_cutoff":changed.isoformat()})["macro"]==[]
        assert evidence_snapshot(path,signal_record)["macro"][0]["value"]==-25
        assert evidence_snapshot(path,{**signal_record,"symbol":"5347"})["macro"]==[]


def edgar_body(when, *, issuer="tsm", form="6-K"):
    recent=dict(accessionNumber=["0001046179-26-000001"],form=[form],
                acceptanceDateTime=[when.isoformat()],reportDate=["2026-12-06"],items=[""],
                primaryDocument=["tsm-revenue20261207.htm"],primaryDocDescription=["6-K"])
    return json.dumps(dict(cik=ISSUERS[issuer].cik,filings={"recent":recent})).encode()


def test_edgar_identity_pit_scoping_and_metadata_only(tmp_path,monkeypatch):
    path=tmp_path/"contact.json"
    assert approved_agent(path) is None
    payload=dict(client_name="Fixture",contact_email="fixture@example.invalid",authorized_for_sec=False)
    path.write_text(json.dumps(payload))
    assert approved_agent(path) is None
    payload["authorized_for_sec"]=True
    path.write_text(json.dumps(payload))
    agent=approved_agent(path)
    source=SOURCES_BY_KEY["edgar-tsm"]
    monkeypatch.setattr("market.services.news_intelligence._request",
                        lambda *args,**kwargs:pytest.fail("Unauthorized contact reached transport"))
    with pytest.raises(ValueError,match="edgar_identity_not_authorized"):
        fetch(source,{})
    body=edgar_body(CUTOFF-timedelta(days=1))
    calls=[]
    def answer(url,headers,*,timeout):
        calls.append((url,headers,timeout))
        return 200,body,"",""
    monkeypatch.setattr("market.services.news_intelligence._request",answer)
    assert fetch(source,{"etag":"test-etag"},edgar_agent=agent)[0]==200
    assert calls[0][0].startswith("https://data.sec.gov/") and calls[0][1]["User-Agent"]==agent
    assert calls[0][1]["If-None-Match"]=="test-etag"
    row,=prepare(source,body,CUTOFF)
    assert row["published_at"] is None and row["direction_score"] is None
    assert row["facts"]["categories"]==["issuer_revenue_release"]
    assert list(parse_submissions("edgar-tsm",edgar_body(CUTOFF+timedelta(minutes=1)),CUTOFF))==[]
    with pytest.raises(ValueError,match="unexpected_edgar_issuer"):
        list(parse_submissions("edgar-aapl",body,CUTOFF))
    amendment,=prepare(source,edgar_body(CUTOFF,form="6-K/A"),CUTOFF)
    assert amendment["claim_status"]=="amended" and amendment["direction_score"] is None


def test_sec_throttle_is_shared_across_issuers_without_blocking_other_hosts(monkeypatch):
    edgar=EdgarAccess()
    monkeypatch.setattr("market.services.sec_edgar_facts.monotonic",lambda:1000)
    def limited(source,state):
        raise HTTPError(source.feed.feed_url,429,"fixture",{},None)
    with pytest.raises(HTTPError):
        edgar.request(limited,SOURCES_BY_KEY["edgar-tsm"],{})
    assert not edgar.ready()
    with pytest.raises(ValueError,match="edgar_host_backoff"):
        edgar.request(lambda *_:pytest.fail("Another SEC issuer was requested"),SOURCES_BY_KEY["edgar-nvda"],{})
    assert SOURCES_BY_KEY[SOURCE_KEY].kind=="fed_fomc"


def test_tsmc_monthly_fact_keeps_unknown_release_clock_and_ignores_edgar_titles(tmp_path):
    path=tmp_path/"news.sqlite"
    source_observation(path)
    received=CUTOFF-timedelta(minutes=2)
    official=[{"公司代號":"2330","資料年月":"11511","出表日期":"1151207",
               "營業收入-當月營收":"500000000","營業收入-去年同月增減(%)":"25"}]
    with connect(path) as db:
        for key,body in (("twse-monthly-revenue",json.dumps(official).encode()),
                         ("edgar-tsm",edgar_body(received))):
            outcome=sync_source(db,SOURCES_BY_KEY[key],clock=lambda:received,
                                transport=lambda *_:(200,body,"",""))
            assert outcome["new_events"]==1
    record=dict(market="TWSE",symbol="2330",data_cutoff=CUTOFF.isoformat(),forecast_type="intraday",
                forecast={"reference_buy":2260,"returns":{"3":{"win_probability":.41}}})
    snapshot=evidence_snapshot(path,record)
    assert len(snapshot["events"])==1
    assert [e["metric"] for e in snapshot["macro"]]==[npa.TSMC_REVENUE_METRIC]
    assert "published_at" not in snapshot["macro"][0]
    assert npa.news_signal(record,snapshot).macro[-1]>0
    assert npa.research_preview(record,snapshot,3)["win_probability"]==.41
    assert record["forecast"]["reference_buy"]==2260


def test_fed_timeout_leaves_twse_available_and_unverified_model_returns_core(tmp_path):
    path=tmp_path/"news.sqlite"
    source_observation(path)
    at=CUTOFF-timedelta(minutes=2)
    def timeout(*args):
        raise TimeoutError
    with connect(path) as db:
        outcome=sync_source(db,SOURCES_BY_KEY[SOURCE_KEY],clock=lambda:at,transport=timeout)
        assert outcome["status"]=="failed" and outcome["http_status"] is None
    record=dict(market="TWSE",symbol="2330",data_cutoff=CUTOFF.isoformat(),forecast_type="intraday",
                forecast={"reference_buy":2260,"returns":{"3":{"win_probability":.41}}})
    snapshot=evidence_snapshot(path,record)
    assert snapshot["coverage"]=="usable" and not snapshot["source_health"][SOURCE_KEY]
    assert snapshot["macro"]==[]
    assert npa.research_preview(record,snapshot,3)["win_probability"]==.41


def test_official_release_plan_advances_a_due_check_once_without_bypassing_backoff(tmp_path):
    path=tmp_path/"calendar.json"
    released=CUTOFF+timedelta(hours=3)
    path.write_text(json.dumps(dict(schema="core-v2-financial-calendar-v1",release_actuals=None,
        observed_no_later_than=(CUTOFF-timedelta(days=1)).isoformat(),
        entries=[dict(type="monthly_revenue",scope="2330",scheduled_at=released.isoformat(),
                      source="https://investor.tsmc.com/english/financial-calendar"),
                 dict(type="monthly_revenue",scope="2330",scheduled_at=released.isoformat(),
                      source="https://unapproved.example/calendar")])))
    source=SOURCES_BY_KEY["twse-monthly-revenue"]
    assert not release_plan(path,CUTOFF-timedelta(days=2))
    plan=release_plan(path,CUTOFF)
    assert plan[source.feed.key]==[released]
    calls=[]
    def cached(*args):
        calls.append(1)
        return 304,b"","",""
    with connect(tmp_path/"news.sqlite") as db:
        from market.services.news_intelligence import SCHEMA
        db.executescript(SCHEMA)
        sync_source(db,source,clock=lambda:CUTOFF,transport=cached,scheduled=plan[source.feed.key])
        sync_source(db,source,clock=lambda:released-timedelta(seconds=1),transport=cached,scheduled=plan[source.feed.key])
        assert len(calls)==1
        check=released+timedelta(hours=6)
        sync_source(db,source,clock=lambda:check,transport=cached,scheduled=plan[source.feed.key])
        sync_source(db,source,clock=lambda:check+timedelta(seconds=1),transport=cached,scheduled=plan[source.feed.key])
        assert len(calls)==2
        db.execute("UPDATE source_state SET status='failed',last_success_at=?",(CUTOFF.isoformat(),))
        sync_source(db,source,clock=lambda:check+timedelta(seconds=2),transport=cached,scheduled=plan[source.feed.key])
        assert len(calls)==2


def test_twse_outage_still_retains_independent_fed_research_and_core_probability(tmp_path):
    path=tmp_path/"news.sqlite"
    source_observation(path,failed=True)
    received=CUTOFF-timedelta(minutes=5)
    published=received-timedelta(minutes=10)
    with connect(path) as db:
        sync_source(db,SOURCES_BY_KEY[SOURCE_KEY],clock=lambda:received,
                    transport=lambda *_:(200,fed_body(published,-25),"",""))
    record=dict(market="TWSE",symbol="2330",data_cutoff=CUTOFF.isoformat(),forecast_type="intraday",
                forecast={"reference_buy":2260,"returns":{"3":{"win_probability":.41}}})
    snapshot=evidence_snapshot(path,record)
    assert snapshot["coverage"]=="usable"
    assert snapshot["source_health"]["twse-announcements"] is False
    assert snapshot["events"]==[] and [item["metric"] for item in snapshot["macro"]]==[METRIC]
    original=dict(record["forecast"])
    assert npa.research_preview(record,snapshot,3)["win_probability"]==.41
    assert record["forecast"]==original


def test_preopen_collector_commits_fed_during_edgar_outage_and_stops_at_boundary(tmp_path,monkeypatch):
    from io import StringIO
    from django.test import override_settings
    from market.management.commands import run_news_intelligence as collector
    from market.services.research_calendar import ResearchCalendarStore

    at=CUTOFF.replace(hour=0,minute=37)
    work=tmp_path/"work"
    work.mkdir()
    calendar=ResearchCalendarStore(work/"v3-calendar-observations.sqlite3")
    calendar.initialize()
    calendar.append_calendar({"exchange":"TWSE","year":2026,"closed_dates":[],
        "source_url":"https://www.twse.com.tw/calendar","fetched_at":at.isoformat()},observed_at=at)
    (work/"sec-edgar-contact.json").write_text(json.dumps(dict(client_name="Fixture",
        contact_email="fixture@example.invalid",authorized_for_sec=True)))
    selected=("edgar-tsm","edgar-nvda",SOURCE_KEY)
    called=[]

    def transport(source,state,*,edgar_agent):
        called.append(source.feed.key)
        if source.kind=="edgar_submissions":
            raise HTTPError(source.feed.feed_url,429,"fixture",{"Retry-After":"900"},None)
        return 200,fed_body(at-timedelta(minutes=5),-25),"",""

    monkeypatch.setattr(collector,"SOURCES",tuple(SOURCES_BY_KEY[key] for key in selected))
    monkeypatch.setattr(collector,"utc_now",lambda:at)
    monkeypatch.setattr(collector,"fetch",transport)
    monkeypatch.setattr(collector,"sync_source",lambda *args,**kwargs:sync_source(*args,clock=lambda:at,**kwargs))
    with override_settings(BASE_DIR=tmp_path,INTRADAY_READ_ONLY_CACHE=True):
        collector.Command(stdout=StringIO()).handle(loop=False)
        at=at.replace(minute=45)
        out=StringIO()
        collector.Command(stdout=out).handle(loop=False)
    assert called==[SOURCE_KEY,"edgar-tsm"]
    assert json.loads(out.getvalue())=={"status":"outside_news_window_or_disabled","requests":0}
    snapshot=evidence_snapshot(work/"news-intelligence-v1.sqlite3",
                               dict(market="TWSE",symbol="2330",data_cutoff=at.isoformat()))
    assert snapshot["macro"][0]["confirmed_at"]==at.replace(minute=37).isoformat()


def test_latency_audit_separates_commit_first_use_and_sec_acceptance(tmp_path):
    from contextlib import closing
    import sqlite3
    from work.audit_core_v2_news_latency import audit
    from market.services.news_intelligence import SCHEMA, confirm_publications, persist_event
    from market.services.core_v2_npa import SCHEMA as NPA_SCHEMA

    day=CUTOFF.date()
    published=CUTOFF-timedelta(hours=12)
    received=published+timedelta(minutes=5)
    confirmed=received+timedelta(seconds=1)
    fed=dict(event_id="f",market="TWSE",symbol="2330",published_at=published.isoformat(),
             research_eligible=True)
    sec=dict(event_id="s",market="TWSE",symbol="2330",published_at=None,
             research_eligible=True,facts={"sec_accepted_at":published.isoformat()})
    with closing(connect(tmp_path/"news-intelligence-v1.sqlite3")) as db:
        db.executescript(SCHEMA)
        with db:
            persist_event(db,SOURCE_KEY,fed,received,received)
            persist_event(db,"edgar-tsm",sec,CUTOFF,CUTOFF)
        confirm_publications(db,clock=lambda:CUTOFF)
        with db:
            db.execute("UPDATE publication_receipt SET confirmed_at=? WHERE revision_id=1",(confirmed.isoformat(),))
        identity=db.execute("SELECT input_hash FROM event_revision WHERE event_id='f'").fetchone()[0]
    study=tmp_path/"core-v2"
    study.mkdir()
    with closing(sqlite3.connect(study/"npa-study.sqlite3")) as db:
        db.executescript(NPA_SCHEMA)
        payload=dict(evidence=dict(market="TWSE",symbol="2330",as_of=CUTOFF.isoformat(),coverage="usable",events=[],
            macro=[dict(source_key=SOURCE_KEY,story_id="f",input_hash=identity,confirmed_at=confirmed.isoformat())]),
            features={"stories":["f"]})
        with db:
            db.execute("INSERT INTO capture VALUES(?,?,?,?,?)",
                       ("forecast","core",CUTOFF.isoformat(),json.dumps(payload),"fixture"))
    result=audit(tmp_path,day,CUTOFF)["sources"]
    assert result[SOURCE_KEY]["latency"]["published_to_first_npa_use"]["maximum_seconds"]==43200
    assert result[SOURCE_KEY]["confirmed_research_revisions"]==0
    assert result["edgar-tsm"]["latency"]["sec_acceptance_to_confirmed"]["count"]==1
    assert result["edgar-tsm"]["latency"]["published_to_confirmed"]["count"]==0
