from datetime import datetime,time,timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from contextlib import closing
import json
import sys
from urllib.parse import urlencode
from xml.sax.saxutils import escape

import pytest

from market.services.core_research_windows import TAIPEI
from market.services.news_intelligence import SCHEMA,connect,current_events,prepare,persist_event,sync_source
from market.services.news_intelligence_sources import SOURCES

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"work"))
import run_core_v2_intraday_live as live


def stamp(h,m,s=0,day=4):
    return datetime(2026,12,day,h,m,s,tzinfo=TAIPEI)


def source(key):
    return next(item for item in SOURCES if item.feed.key==key)


def test_scheduled_minutes_respect_formal_capture_and_no_night_or_missed_replay():
    base=stamp(9,0)
    minutes=[base+timedelta(minutes=i) for i in range(271)]
    assert [m for m in minutes if live.phases(m+timedelta(seconds=24))[2]=="forecast"]==minutes[5:266:5]
    captures=[m for m in minutes if live.phases(m+timedelta(seconds=5))[2]=="capture"]
    assert len(captures)==261
    assert set(live.PROTECTED).isdisjoint(m.time() for m in captures)
    assert live.phases(stamp(9,5,23))[2] is None
    assert live.phases(stamp(9,5,50))[2] is None
    assert live.phases(stamp(9,5,24,day=5))==(None,None,None)
    assert live.phases(stamp(13,30,1))==(None,None,None)


def test_capture_journal_uses_post_write_clock_and_prevents_duplicate_slots(tmp_path):
    journal=live.Journal(tmp_path/"operations.sqlite3")
    day=stamp(9,5)
    assert journal.start("capture",day,stamp(9,5,4))
    assert not live.Journal(tmp_path/"operations.sqlite3").start("capture",day,stamp(9,5,5))
    assert not journal.committed("first",stamp(9,5,10))
    journal.finish("capture",day,"saved",stamp(9,5,11),requested=True,revision="first")
    assert not journal.committed("first",stamp(9,5,10))
    assert journal.committed("first",stamp(9,5,11))
    journal.finish("capture",day,"saved",stamp(9,5,12),requested=True,revision="second")
    assert not journal.committed("second",stamp(9,5,30))


@pytest.mark.parametrize("with_return_model",[False,True])
def test_research_slot_replays_private_receipt_with_real_ingest_and_separate_ledger(tmp_path,monkeypatch,with_return_model):
    from market.providers.minute_candles import MinuteSourceResponse
    from market.services.fugle_minute_permission import MINUTE_URL
    from market.services.probabilistic_registry import ForecastRegistry
    from market.services.research_minute_source import ResearchMinuteSourceStore
    local=stamp(9,5)
    observed=local+timedelta(seconds=5)
    original={"symbol":"2330","market":"TSE","exchange":"TWSE","type":"EQUITY","timeframe":"1",
              "date":local.date().isoformat(),"data":[
                {"date":(local-timedelta(minutes=1)).isoformat(),"open":2260,"low":2260,
                 "high":2265,"close":2265,"volume":10},
                {"date":local.isoformat(),"open":2265,"low":2265,"high":2265,"close":2265,"volume":1}]}
    receipt=MinuteSourceResponse(json.dumps(original).encode(),MINUTE_URL,observed,200)
    journal=live.Journal(tmp_path/"operations.sqlite3")
    journal.start("capture",local,observed)
    stored=ResearchMinuteSourceStore(tmp_path/live.SOURCE_CACHE).ingest(receipt,permission_sha256="a"*64)
    # EOF of the next minute is absent. The first one becomes usable after commit.
    assert live.latest_bar(tmp_path,journal,local,local+timedelta(seconds=24)) is None
    journal.finish("capture",local,"source_receipt_saved",local+timedelta(seconds=8),
                   requested=True,revision=stored["response_sha256"])
    row=live.latest_bar(tmp_path,journal,local,local+timedelta(seconds=24))
    assert row.close==Decimal(2265) and row.bar_end_at==local
    monkeypatch.setattr(live,"WORK",tmp_path)
    model={"schema":"core-v2-5m-empirical-v1","trained_at":stamp(8,0).isoformat(),
           "training_dates":659,"slots":{"5":{"low":[-.02,-.01,0],"quantiles":[-.02,-.01,0]}}}
    monkeypatch.setattr(live,"legal_band",lambda *_:(Decimal(2030),Decimal(2260),Decimal(2485),{}))
    curve={h:{"dates":[.95]*20,"entries":[.95]*20,"nonwins":[.98]*8} for h in ("3","5")}
    optional=("frozen-returns",{"trained_at":stamp(8,0).isoformat(),"slots":{"5":curve}}) if with_return_model else None
    assert live.forecast_slot(tmp_path,journal,model,local,5,lambda:local+timedelta(seconds=25),
                              return_model=optional)=="saved_research_forecast"
    result=ForecastRegistry(tmp_path/"forecasts.sqlite3").list("2330","TWSE","intraday")[0]
    assert result["publication_mode"]=="core_v2_5m_research"
    assert result["forecast"]["touch_probability"]>=result["forecast"]["strict_penetration_probability"]
    if with_return_model:
        assert result["forecast"]["returns"]["3"]["win_probability"]==.6
        assert result["forecast"]["returns"]["5"]["samples"]==20
    else:
        assert result["forecast"]["returns"] is None
    assert live.forecast_slot(tmp_path,journal,model,local,5,lambda:local+timedelta(seconds=51))=="forecast_deadline_elapsed"


def mops_body(index):
    query=urlencode({"TYPEK":"sii","i":index,f"h{index}1":"2330",f"h{index}4":"營運公告"},encoding="big5")
    link=escape("https://mopsov.twse.com.tw/mops/web/t05st02?"+query)
    return ("<?xml version='1.0' encoding='big5'?><rss><channel><item>"
            f"<title>(2330)台積電-重大訊息</title><link>{link}</link>"
            "<pubDate>Fri, 04 Dec 2026 09:02:00 +0800</pubDate><description>不保存的內文</description>"
            "</item></channel></rss>").encode("big5")


def test_big5_mops_notice_is_private_reader_metadata_and_stable_across_reindex(tmp_path):
    scoped=source("mops-live-rss")
    assert scoped.feed.interval_seconds==300 and not scoped.research
    with closing(connect(tmp_path/"news.sqlite3")) as db:
        db.executescript(SCHEMA)
        a=sync_source(db,scoped,clock=lambda:stamp(9,5),transport=lambda *_:(200,mops_body("1"),"",""))
        assert a["research_events"]==0 and a["new_events"]==1
        b=sync_source(db,scoped,clock=lambda:stamp(9,10),transport=lambda *_:(200,mops_body("12"),"",""))
        assert b["new_events"]==0
        before=current_events(db,"TWSE","2330",as_of=stamp(9,10),limit=10)
        assert len(before)==1 and before[0]["title"]=="營運公告" and "不保存的內文" not in str(before)
        with db:
            original=dict(before[0],event_id=before[0]["event_id"],title="官方 CSV",research_eligible=True)
            persist_event(db,"twse-announcements",original,stamp(9,11),stamp(9,11))
        after=current_events(db,"TWSE","2330",as_of=stamp(9,12),limit=10)
        assert len(after)==1 and after[0]["source_key"]=="twse-announcements"


def test_reader_due_intervals_and_no_price_research():
    cna=source("cna-finance")
    assert cna.feed.interval_seconds==source("cna-technology").feed.interval_seconds==900
    assert source("nvidia-reader").feed.interval_seconds==600
    xml=b"""<rss><channel><item><title>TSMC news</title><link>https://www.cna.com.tw/news/a/1</link>
    <pubDate>Fri, 04 Dec 2026 09:02:00 +0800</pubDate><description>not retained</description></item></channel></rss>"""
    result=list(prepare(cna,xml,stamp(9,5)))
    assert result[0]["symbol"]=="2330" and not result[0]["research_eligible"]
    assert "not retained" not in str(result)
