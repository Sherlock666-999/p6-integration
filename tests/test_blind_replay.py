from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace

import pytest

pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work"))
if not (Path(sys.path[0]) / "run_predictability_audit_v1.py").is_file():
    pytest.skip("Requires the local offline market adapter", allow_module_level=True)
import blind_replay as br
from blind_metrics import daily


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
    src = dict(sessions=dates,minutes={day:bars},history={str(day):True},labels={0:{"net_h3":.1}})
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
