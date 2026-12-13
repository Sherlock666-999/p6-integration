from contextlib import closing
from datetime import datetime, timedelta, timezone
import csv
import io
from urllib.error import HTTPError

import pytest

from market.services.news_intelligence import (
    SCHEMA, WorkerBusy, connect, current_events, explicit_correction_target,
    persist_event, quarantine_legacy_directions, research_snapshot, sync_source, withdraw_referenced_event,
    worker_lock,
)
from market.services.news_intelligence_relationships import disclosed_counterparties
from market.services.news_intelligence_sources import SOURCES


START = datetime(2026,12,5,9,tzinfo=timezone.utc)


def bulletin(entries):
    output=io.StringIO()
    fields=("公司代號","公司名稱","主旨","發言日期","發言時間","說明")
    writer=csv.DictWriter(output,fieldnames=fields)
    writer.writeheader()
    for symbol,title,body in entries:
        writer.writerow(dict(zip(fields,(symbol,"公司",title,"1151204","131000",body))))
    return output.getvalue().encode()


@pytest.mark.parametrize("title,body,impact",[
    ("一般公告","本公司今日已正式簽約，取得訂單並依約交貨。","material_operations"),
    ("月營收報告","本公司本月合併營收年成長百分之十。","financial_release"),
    ("取得訂單","本公司僅公告下次董事會召開日期。","official_disclosure"),
])
def test_impact_matches_real_body_topics_without_guessing_direction(title,body,impact):
    from market.services.news_intelligence import prepare
    item,=prepare(SOURCES[0],bulletin([("2330",title,body)]),START)
    assert item["event_impact"]==impact
    if impact!="material_operations":
        assert item["direction_score"] is None


def test_upgrade_is_not_a_revenue_correction_and_revisions_do_not_restore_direction(tmp_path):
    source="twse-monthly-revenue"
    facts=dict(period_end="2026-11-30",revenue_thousand_twd="120",month_yoy_pct="1.5")
    old=dict(event_id="a",market="TWSE",symbol="2330",title="營收",published_at=None,
             analysis_version="revenue-facts-v1",facts=facts,evidence_hash="v1",research_eligible=True)
    upgrade=dict(old,analysis_version="revenue-facts-v2",facts=dict(facts,month_mom_pct="2.1"),
                 evidence_hash="v2")
    revised=dict(upgrade,facts=dict(upgrade["facts"],month_yoy_pct="1.1"),evidence_hash="v3")
    with closing(connect(tmp_path/"cache.db")) as db:
        db.executescript(SCHEMA)
        for offset,item in enumerate((old,upgrade,revised,dict(revised,reason="解析器升級"))):
            now=START+timedelta(hours=offset)
            persist_event(db,source,item,now,now)
            latest=current_events(db,"TWSE","2330",as_of=now,limit=1)[0]
            assert datetime.fromisoformat(latest["first_seen_at"])==START
            if offset<2:
                assert not latest.get("corrected_at")
            else:
                assert datetime.fromisoformat(latest["corrected_at"])==START+timedelta(hours=2)


def test_sync_pit_isolation_and_304(tmp_path):
    path=tmp_path/"news.sqlite3"
    source=SOURCES[0]
    now=START
    body=bulletin([("2330","公司公告","公司公告已依規程完成，本次不另提供財務預測。"),
                   ("2303","另一公司公告","公司說明董事會將審議相關財務報告。")])
    with closing(connect(path)) as db:
        db.executescript(SCHEMA)
        first=sync_source(db,source,clock=lambda:now,transport=lambda *_:(200,body,"mark",""))
        assert first["new_events"]==2
        assert sync_source(db,source,clock=lambda:now,transport=lambda *_:pytest.fail("too early")) is None
        assert current_events(db,"TPEX","2330",as_of=now,limit=30)==[]
        rows=current_events(db,"TWSE","2330",as_of=now,limit=30)
        assert [row["symbol"] for row in rows]==["2330"]
        assert "本次不另提供財務預測" not in str(rows)
        assert current_events(db,"TWSE","2330",as_of=now-timedelta(seconds=1),limit=30)==[]
        assert research_snapshot(path,"TWSE","2330",now-timedelta(seconds=1))["eligible_events"] is None
        assert research_snapshot(path,"TWSE","2330",now)["eligible_events"]==1
        now+=timedelta(days=1)

        def unchanged(_,state):
            assert state["etag"]=="mark"
            return 304,b"","mark",""

        second=sync_source(db,source,clock=lambda:now,transport=unchanged)
        assert second["status"]=="not_modified" and second["new_events"]==0
        assert len(current_events(db,"TWSE","2330",as_of=now,limit=30))==1
        now+=timedelta(days=1)

        def denied(*_):
            raise HTTPError(source.feed.feed_url,403,"Forbidden",{},None)

        assert sync_source(db,source,clock=lambda:now,transport=denied)["status"]=="permission_blocked"
        assert current_events(db,"TWSE","2330",as_of=now,limit=30)==rows
        assert sync_source(db,source,clock=lambda:now+timedelta(days=2),
                           transport=lambda *_:pytest.fail("retry forbidden")) is None


def test_correction_with_explicit_original_reference_is_forward_only(tmp_path):
    correction="原公告日期：1151204；原公告時間：13:10:00"
    target=explicit_correction_target("TWSE","2330",correction,START)
    assert target is not None
    assert explicit_correction_target("TWSE","2330","原公告日期：1151204",START) is None
    event=dict(event_id=target,market="TWSE",symbol="2330",published_at="2026-12-04T05:10:00+00:00",
               title="原公告",research_eligible=True,direction_score=1,claim_status="confirmed")
    with closing(connect(tmp_path/"news.sqlite3")) as db, db:
        db.executescript(SCHEMA)
        persist_event(db,"source",event,START,START)
        later=START+timedelta(minutes=1)
        withdraw_referenced_event(db,"source",dict(event_id="official-correction",market="TWSE",
                                  symbol="2330",correction_target=target),later,later)
        assert current_events(db,"TWSE","2330",as_of=START,limit=10)[0]["direction_score"]==1
        latest=current_events(db,"TWSE","2330",as_of=later,limit=10)[0]
        assert latest["direction_score"] is None and latest["claim_status"]=="retracted"
        assert persist_event(db,"source",event,later,later)==(False,False)
        assert db.execute("SELECT count(*) FROM event_revision").fetchone()[0]==2


def test_relationship_requires_explicit_conduit():
    assert list(disclosed_counterparties("TWSE","2303","本公司與台積電簽署供貨合約"))==[("TWSE","2330","供貨")]
    for statement in ("半導體產業AI需求提升","台積電是同行。公司宣布已接訂單。","傳聞台積電增加訂單，尚未簽約","TSMCX purchase order"):
        assert list(disclosed_counterparties("TWSE","2303",statement))==[]
    assert list(disclosed_counterparties("TWSE","2330","台積電公告新增採購"))==[]


def test_review_gate_revises_clarification_without_rewriting_first_observation(tmp_path):
    with closing(connect(tmp_path/"news.sqlite3")) as db:
        db.executescript(SCHEMA)
        with db:
            persist_event(db,"source",dict(event_id="clarification",market="TWSE",symbol="2330",
                title="澄清媒體報導",published_at=None,research_eligible=True,direction_score=.5,
                analysis_version="previous",claim_status="reported"),START,START)
        later=START+timedelta(minutes=1)
        assert quarantine_legacy_directions(db,later)==1
        assert quarantine_legacy_directions(db,later)==0
        assert current_events(db,"TWSE","2330",as_of=START,limit=10)[0]["direction_score"]==.5
        revised=current_events(db,"TWSE","2330",as_of=later,limit=10)[0]
        assert revised["direction_score"] is None
        assert revised["received_at"]==revised["first_seen_at"]
        assert revised["available_at"]>revised["received_at"]


def test_worker_lock_is_exclusive_and_released(tmp_path):
    path=tmp_path/"worker.lock"
    with worker_lock(path):
        with pytest.raises(WorkerBusy):
            with worker_lock(path):
                pytest.fail("duplicate collector ran")
    with worker_lock(path):
        assert path.is_file()
