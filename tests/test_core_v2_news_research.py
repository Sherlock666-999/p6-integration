from contextlib import closing
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from market.services.core_news_reactions import pair_event
from market.services.core_research_windows import TAIPEI,news_window,trading_session
from market.services.news_financial_facts import extract_disclosed_facts,monthly_facts
from market.services.news_intelligence import (
    SCHEMA,chart_events,confirm_publications,connect,persist_event,research_snapshot,sync_source,withdraw_referenced_event,
)
from market.services.news_intelligence_sources import SOURCES


def at(hour,minute=0,second=0,day=7):
    return datetime(2026,12,day,hour,minute,second,tzinfo=TAIPEI)


def test_news_windows_closed_by_default_and_bounded(tmp_path):
    assert [news_window(at(h,m)) for h,m in ((8,29),(8,30),(8,45),(9,0),(13,29),(13,30),(19,50),(20,10))]==[
        None,"preopen",None,"intraday","intraday",None,"evening",None]
    assert news_window(at(8,44,46),request_margin=15) is None
    assert news_window(at(10,day=5)) is None
    assert news_window(at(9).astimezone(timezone.utc))=="intraday"
    assert trading_session(tmp_path/"absent.sqlite3",at(9))=="calendar_unavailable"


def test_confirmed_cutoff_and_legacy_rows(tmp_path):
    path=tmp_path/"news.sqlite3"
    news=dict(event_id="first",market="TWSE",symbol="2330",published_at=None,title="公告",
              research_eligible=True,direction_score=None)
    with closing(connect(path)) as db:
        db.executescript(SCHEMA.replace("CREATE TRIGGER IF NOT EXISTS queue_news_publication AFTER INSERT ON event_revision\n"
            "BEGIN\n    INSERT INTO publication_receipt(revision_id) VALUES (NEW.id);\nEND;",""))
        with db:
            persist_event(db,"twse-announcements",dict(news,event_id="legacy"),at(8,30),at(8,30))
        db.executescript(SCHEMA)
        with db:
            persist_event(db,"twse-announcements",news,at(8,42),at(8,42))
            with pytest.raises(ValueError,match="committed"):
                confirm_publications(db)
        assert not research_snapshot(path,"TWSE","2330",at(8,44),confirmed=True)["events"]
        confirm_publications(db,clock=lambda:at(8,44))
        with db:
            persist_event(db,"twse-announcements",dict(news,title="更正"),at(8,45),at(8,45))
        confirm_publications(db,clock=lambda:at(8,46))
    result=research_snapshot(path,"TWSE","2330",at(8,45),confirmed=True)
    assert [row["title"] for row in result["events"]]==["公告"]
    assert result["events"][0]["commit_observed_at"]==at(8,44).astimezone(timezone.utc).isoformat(timespec="microseconds")
    assert result["events"][0]["analyzed_at"]<result["events"][0]["available_at"]
    assert [r["title"] for r in research_snapshot(path,"TWSE","2330",at(8,47),confirmed=True)["events"]]==["更正"]


def test_same_http_200_bytes_do_not_reanalyze(tmp_path,monkeypatch):
    import market.services.news_intelligence as service
    body=b"stable payload"
    count=0
    def prepare(*args):
        nonlocal count
        count+=1
        return []
    monkeypatch.setattr(service,"prepare",prepare)
    with closing(connect(tmp_path/"news.sqlite3")) as db:
        db.executescript(SCHEMA)
        transport=lambda *_:(200,body,"","")
        source=SOURCES[0]
        sync_source(db,source,clock=lambda:at(10),transport=transport)
        sync_source(db,source,clock=lambda:at(10,day=8),transport=transport)
    assert count==1


def test_correction_retracts_counterparty_feature_after_commit(tmp_path):
    path=tmp_path/"news.sqlite3"
    item=dict(event_id="original",market="TWSE",symbol="2303",published_at=at(9).isoformat(),
              title="公告",research_eligible=True,direction_score=1)
    with closing(connect(path)) as db:
        db.executescript(SCHEMA)
        with db:
            persist_event(db,"twse-announcements",item,at(9,1),at(9,1))
            persist_event(db,"twse-announcements",dict(item,event_id="related",story_id="original",symbol="2330"),
                          at(9,1),at(9,1))
        confirm_publications(db,clock=lambda:at(9,2))
        with db:
            withdraw_referenced_event(db,"twse-announcements",dict(event_id="correction",market="TWSE",
                                      symbol="2303",correction_target="original"),at(9,3),at(9,3))
        assert research_snapshot(path,"TWSE","2330",at(9,3),confirmed=True)["events"][0]["direction_score"]==1
        confirm_publications(db,clock=lambda:at(9,4))
    result=research_snapshot(path,"TWSE","2330",at(9,4),confirmed=True)["events"][0]
    assert result["claim_status"]=="retracted" and result["direction_score"] is None


def test_chart_event_requires_confirmed_direct_same_session_evidence(tmp_path):
    path=tmp_path/"news.sqlite3"
    item=dict(event_id="disclosure",market="TWSE",symbol="2330",published_at=at(9).isoformat(),
              title="財務公告",research_eligible=True,direction_score=None,
              relation="direct",event_impact="financial_release",claim_status="reported",evidence_strength="strong")
    with closing(connect(path)) as db:
        db.executescript(SCHEMA)
        with db:
            persist_event(db,"twse-announcements",item,at(9,1),at(9,1))
        confirm_publications(db,clock=lambda:at(9,2))
        assert not chart_events(db,path,"TWSE","2330",at(9,1))
        assert not chart_events(db,path,"TWSE","2303",at(9,3))
        result=chart_events(db,path,"TWSE","2330",at(9,3))
        assert [r["title"] for r in result]==["財務公告"]
        assert result[0]["reactions"] is None
        assert not chart_events(db,path,"TWSE","2330",at(9,3,day=8))


def test_financial_facts_keep_distinct_units_and_negative_scope():
    output=extract_disclosed_facts("營收年成長20%，毛利率下降3個百分點，明年營運展望上修。並未宣布營收增加75%。EPS為4.6新台幣元。")
    assert [(row["metric"],row["value"],row["unit"]) for row in output]==[
        ("營收","20","percent_yoy"),("毛利率","-3","percentage_point"),("營運展望",None,None),("EPS","4.6","新台幣元")]
    facts,proof=monthly_facts({"營業收入-當月營收":"586,890,319","營業收入-去年同月增減(%)":"59.70975"},
                              at(10,day=5).date())
    assert facts["revenue_thousand_twd"]=="586890319" and facts["month_yoy_change_pp"] is None
    assert proof["revenue_thousand_twd"]["unit"]=="TWD_thousand"


def bar(start,close,seen=None):
    end=start+timedelta(minutes=1)
    return SimpleNamespace(exchange="TWSE",symbol="2330",timeframe="1m",open=Decimal(close),close=Decimal(close),
        low=Decimal(close),volume_shares=100,bar_start_at=start,bar_end_at=end,
        available_at=seen or end,first_seen_at=seen or end,source="licensed",revision=str(close))


def test_news_price_pairing_uses_receipt_vintage_and_future_labels():
    evt=dict(event_id="sample",input_hash="id",market="TWSE",symbol="2330",
             published_at=at(9,6).isoformat(),received_at=at(9,7).isoformat(),
             analyzed_at=at(9,7,5).isoformat(),available_at=at(9,7,10).isoformat())
    bars=[bar(at(9,m),2200+m) for m in range(16)]
    corrected=list(bars)
    corrected[6]=bar(at(9,6),9000,at(9,45))
    result=pair_event(evt,corrected,outcome_as_of=at(10),observed_minutes_at=lambda _:bars)
    assert result["features"]["received_at"]["close"]=="2206"
    assert result["labels"]["5"]["price"]["close"]=="2211"
    assert result["labels"]["15"] is None and result["labels"]["30"] is None
    assert result["labels"]["5"]["abnormal_return"] is None
    assert result["remaining_low"] is None


def test_us_regular_close_respects_dst_holidays_and_early_close():
    import sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"work"))
    from core_v2_overnight import regular_closes
    winter=regular_closes(at(8,45))[0].astimezone(TAIPEI)
    summer=regular_closes(datetime(2026,7,7,8,45,tzinfo=TAIPEI))[0].astimezone(TAIPEI)
    thanksgiving=regular_closes(datetime(2026,11,30,8,45,tzinfo=TAIPEI))[0].astimezone(TAIPEI)
    assert winter.strftime("%m-%d %H:%M")=="12-05 05:00"
    assert summer.strftime("%m-%d %H:%M")=="07-07 04:00"
    assert thanksgiving.strftime("%m-%d %H:%M")=="11-28 02:00"

def test_us_overnight_capture_blocks_before_any_requests_without_private_inputs(monkeypatch, tmp_path):
    import sys
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "work"))
    import core_v2_overnight as overnight
    monkeypatch.setattr(overnight, "WORK", tmp_path)
    monkeypatch.setattr(overnight, "LICENSE_RECEIPTS", tmp_path / "missing-permissions")
    monkeypatch.setattr(overnight, "trading_session", lambda *args: "open")
    monkeypatch.setitem(sys.modules, "capture_v4_cross_market_sources", None)
    assert overnight.capture(at(8, 35)) == {
        "status": "source_permission_unavailable", "network_requests": 0,
    }
    monkeypatch.setattr(overnight, "licenses", lambda: {"fixture": "reviewed"})
    assert overnight.capture(at(8, 35)) == {
        "status": "source_adapter_unavailable", "network_requests": 0,
    }
    assert not list(tmp_path.iterdir())
