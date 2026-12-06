from datetime import date,datetime,timezone

from market.services.fed_policy_facts import parse_statement
from market.services.news_probability_adjustment import candidate_probability
from work.run_npa_historical_bootstrap import Pair,evaluate,next_fed_availability,signal_at


def test_official_rate_decision_excludes_dissent():
    text=(b"The Committee decided to lower the target range for the federal funds rate by "
          b"1/2 percentage point to 4-3/4 to 5 percent. "
          b"A dissenting voter preferred to lower the target range for the federal funds rate by 1/4 percentage point.")
    assert parse_statement(text)["value"]==-50


def test_historical_weekend_and_sensitivity_delay_never_backfill_preopen():
    sessions=[date(2026,12,4),date(2026,12,7),date(2026,12,8)]
    published=datetime(2026,12,5,15,0,tzinfo=timezone.utc)
    assert next_fed_availability(published,sessions,0).isoformat()=="2026-12-07T08:31:00+08:00"
    assert next_fed_availability(published,sessions,5).isoformat()=="2026-12-07T08:36:00+08:00"
    assert next_fed_availability(published,sessions,15).isoformat()=="2026-12-07T19:51:00+08:00"


def test_future_and_missing_story_maintain_exact_core_probability():
    released=datetime(2026,12,6,10,0,tzinfo=timezone.utc)
    confirmed=datetime(2026,12,7,0,31,tzinfo=timezone.utc)
    events=[(confirmed,released,25,"source:release")]
    before=signal_at(datetime(2026,12,7,0,30,tzinfo=timezone.utc),events)
    assert not before.active
    assert [candidate_probability(p,before,(1,)*7) for p in (None,0,1)]==[None,0,1]
    assert signal_at(confirmed,events).stories==("source:release",)


def test_small_block_never_fits_or_publishes(monkeypatch):
    row=Pair("2026-12-07","2026-12-09",.42,1,"2026-12-07T08:45:00+08:00")
    monkeypatch.setattr("market.services.news_probability_adjustment.estimate",
                        lambda *a,**k: (_ for _ in ()).throw(AssertionError("must not fit")))
    result=evaluate([row],("2026-12-07","2026-12-10"),
                    ["2026-12-04","2026-12-07","2026-12-08","2026-12-09","2026-12-10"],{0:[]})
    assert result["status"]=="insufficient_history"
    assert result["coefficients"] is None
    assert result["metrics"]["A"]["all"]["brier"]>0
