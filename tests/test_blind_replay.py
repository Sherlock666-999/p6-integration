from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace

import pytest

pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work"))
import blind_replay as br
from blind_metrics import blocks, daily, summarize


def test_future_market_shock_does_not_change_forecast_or_eligibility(tmp_path):
    db = br.database(tmp_path/"isolated.db")
    clock = br.Clock(db)
    dates = [date(2025,9,1)+timedelta(days=i) for i in range(7)]
    now = br.at(dates[-1],"09:05:24")
    clock.advance(now)
    daily_rows = {d:SimpleNamespace(close=Decimal("100")) for d in dates}
    bars = {br.at(dates[-1],"09:04"):SimpleNamespace(close=Decimal("101"))}
    config = br.InstrumentConfig("2330","TWSE",price_band=br.ordinary_band)
    paths = [(i,str(i),100,{m:101 for m in br.five.SLOTS},{m:99 for m in br.five.SLOTS}) for i in range(21)]
    dist = br.five.distributions(paths)
    model = dict(model=dist,aligned=dist,curves={5:None})
    def forecast():
        ref,_ = clock.reference(dates,6,daily_rows,{})
        return br.quote(config,model,"5m",ref,clock.current(bars),5)
    before = forecast()
    assert before[0] is not None
    daily_rows[dates[-1]].close = Decimal("9")
    for m in range(5,271):
        bars[br.at(dates[-1],"09:00")+timedelta(minutes=m)] = SimpleNamespace(close=Decimal("1"))
    assert forecast()==before
    for label in (0,1):
        assert not clock.mature(dict(session="2025-08-01",exit_session=str(dates[-1]),label=label),"2025-09-01")
    with pytest.raises(ValueError):
        clock.advance(now-timedelta(seconds=1))
    with pytest.raises(ValueError):
        clock.require(now+timedelta(seconds=1))
    db.close()


def test_settlement_delayed_equality_and_no_volume(tmp_path):
    db = br.database(tmp_path/"offline.db")
    clock = br.Clock(db)
    dates = [date(2025,9,1)+timedelta(days=i) for i in range(3)]
    day = dates[0]
    cutoff = br.at(day,"09:05:24")
    bars = [SimpleNamespace(started_at=br.at(day,t),low=Decimal(p),volume_lots=v) for t,p,v in
            [("09:05",95,100),("09:06",96,0),("09:07",100,1)]]
    src = dict(sessions=dates,cash={},minutes={day:bars},history={str(day):True},labels={0:{"net_h3":.1}})
    pending = {(2,"20:07"):[(1,0,"5m",cutoff,100,3,None)]}
    br.settle(src,clock,pending,2,"20:05")
    assert not db.execute("SELECT * FROM settlement").fetchone()
    br.settle(src,clock,pending,2,"20:07")
    result = br.json.loads(db.execute("SELECT body FROM settlement").fetchone()[0])
    assert result["status"]=="no_entry" and result["net"] is None
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM settlement")
    db.close()


def test_pooled_optimizer_same_coefficients_and_date_weight():
    rows = [SimpleNamespace(session=i//3,base=.2+i/100,outcome=i%2,
            signal=br.npa.Signal(0,0,("event",),"hash",(0.,1.,.3,-.1))) for i in range(35)]
    for macro in (False,True):
        expected = br.npa.estimate(rows,news=macro,include_macro=macro)
        assert br.vector_fit(rows,macro)==pytest.approx(expected,abs=1e-12,rel=0)
    assert daily([vars(r) for r in rows[:4]],[0,0,1,1],[0,1]).tolist()==[1/3,1]


def test_missing_news_and_scope_guard():
    fit = dict(coefficients={"D":[.2]*7},counts={"stories":["seen"]})
    assert br.predict(.43,fit,br.npa.Signal(0,0,(),"quiet"),[])["D"]==.43
    with pytest.raises(ValueError):
        br.predict(.43,fit,br.npa.Signal(0,0,("seen",),"old"),[])


@pytest.mark.parametrize("offset,expected,settled", [(1, 100, False), (None, 100, False), (0, 95, True)])
def test_unknown_dividend_cannot_suppress_a_prior_quote(tmp_path, offset, expected, settled):
    dates = [date(2025, 9, 1) + timedelta(days=i) for i in range(9)]
    daily_rows = {day: SimpleNamespace(close=Decimal(100)) for day in dates}
    day = dates[6]
    cutoff = br.at(dates[5], "20:00")
    announcement = cutoff + timedelta(seconds=offset) if offset is not None else None
    cash = {day: SimpleNamespace(announced_at=announcement, cash_per_old_share=Decimal(5))}
    db = br.database(tmp_path / "action.db")
    try:
        clock = br.Clock(db)
        clock.advance(cutoff)
        assert clock.reference(dates, 6, daily_rows, {})[0] == 100
        assert clock.reference(dates, 6, daily_rows, cash)[0] == expected
        src = dict(sessions=dates, cash=cash, labels={6: {"net_h3": .01}})
        pending = {(8, "20:05"): [(1, 6, "evening", cutoff, expected, 3, None)]}
        br.settle(src, clock, pending, 8, "20:05")
        result = br.json.loads(db.execute("SELECT body FROM settlement").fetchone()[0])
        assert result["status"] == ("opening" if settled else "missing_evidence")
        assert result["net"] == (.01 if settled else None)
    finally:
        db.close()


def test_unmatured_group_has_no_return_or_probability_instead_of_a_crash():
    row = dict(session="day1", group="5m/H3", price=100, net=None, status="pending", audit=None)
    result = summarize([row], ["day1"], blocks(1))
    assert result["pairs"] == 0 and result["status"] == {"pending": 1}
    assert result["returns"] == {"mean": None, "daily_quantiles": None}
    assert result["models"] == result["intervals"] == {}
    assert result["eligible"] is False


def test_news_subset_recomputes_equal_date_weights():
    def row(day, net, news):
        return dict(session=day, group="5m/H3", price=100, net=net, status="strict",
                    stories=["s"] if news else [], regime="up", p={"A": .2, "D": .3}, audit=None)

    rows = [row("day1", .1, True), row("day1", .1, False), row("day2", -.1, True)]
    result = summarize(rows, ["day1", "day2"], blocks(2))
    news = result["models"]["A"]["news"]
    assert news["observed"] == .5
    assert news["brier"] == pytest.approx((.8 ** 2 + .2 ** 2) / 2)
    assert result["intervals"]["D/A-news"] is None
