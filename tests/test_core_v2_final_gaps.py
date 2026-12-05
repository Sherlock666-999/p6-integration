from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json

import pytest

from market.services import news_probability_adjustment as npa
from market.services.bls_research_facts import SERIES, public_series_facts
from market.services.core_v2_five_minute_returns import conditionals, thresholds
from market.services.npa_prospective import fit_once, score_forward
from market.services.probabilistic_core import InstrumentConfig
from market.services.core_v2_npa import _calendar_matched
from market.services.news_intelligence_sources import SOURCES

UTC=timezone.utc
START=date(2026,1,5)
SCOPE=("TWSE","2330","intraday","scheduled_09:05","3","model","c")
DAYS=[START+timedelta(days=i) for i in range(450)
      if (START+timedelta(days=i)).weekday()<5 and i not in (14,28)]


def pair(index,*,story=None,outcome=None):
    day=DAYS[index]
    cutoff=datetime.combine(day,datetime.min.time(),UTC)+timedelta(hours=2)
    exit_day=DAYS[index+2]
    signal=npa.Signal(.3 if index%2 else 0,.3 if index%2==0 else 0,
                      (story or f"story-{index}",),f"snapshot-{index}")
    return npa.Pair(SCOPE,f"forecast-{index}",cutoff,day,exit_day,
                    datetime.combine(exit_day,datetime.min.time(),UTC)+timedelta(hours=12),
                    .5,signal,index%2 if outcome is None else outcome)


def test_freeze_waits_for_mature_pairs_even_after_many_missing_forecasts():
    old=[pair(i) for i in range(0,100,3)]  # 34 usable well past 70 observed dates
    ready=old+[pair(i) for i in range(100,126)]
    fit=ready[-1].settled_at+timedelta(minutes=1)
    assert fit_once(old,as_of=fit,fitted_clock=lambda:fit,calendar_proof=[]) is None
    freeze=fit_once(ready,as_of=fit,fitted_clock=lambda:fit,calendar_proof=["official-fixture"])
    assert freeze["train_counts"]["days"]==60 and freeze["training_last"]==DAYS[125].isoformat()
    assert freeze["last_train_exit"]==DAYS[127].isoformat()
    assert freeze["as_of"]==fit.isoformat() and len(freeze["train_sha256"])==64
    assert len(freeze["coefficients"])==5


def test_forward_has_actual_emitted_candidate_and_no_validation_boundary_move():
    training=[pair(i) for i in range(60)]
    date_fit=training[-1].settled_at+timedelta(minutes=1)
    freeze=fit_once(training,as_of=date_fit,fitted_clock=lambda:date_fit,calendar_proof=[])
    expected=npa.fingerprint(freeze)
    forward=[pair(i) for i in range(64,96)]
    overlap=pair(94,story=training[0].signal.stories[0])
    def preview(row):
        return dict(win_probability=row.base,candidate_hash=expected,
                    candidate_win_probability=npa.candidate_probability(row.base,row.signal,freeze["coefficients"]))
    previews={row.forecast_id:preview(row) for row in forward}
    previews[overlap.forecast_id]=preview(overlap)
    previews[forward[-1].forecast_id]["candidate_hash"]="not frozen fit"
    rows=training+forward[:-2]+[overlap,forward[-1]]
    not_ready=score_forward(freeze,rows[:-3],previews)
    final=score_forward(freeze,rows,previews)
    assert not_ready["status"]=="waiting_for_forward_validation"
    assert final["counts"]["days"]==30 and final["status"]=="validated_research_only"
    assert final["validation_start"]==not_ready["validation_start"]==DAYS[64].isoformat()


def test_trading_calendar_span_requires_actual_sessions():
    r=pair(7)
    first=DAYS[7]
    # Calendar data intentionally contains skips. Wall-calendar arithmetic
    # must not replace the exchange session index.
    assert _calendar_matched([r],{day:(0,i) for i,day in enumerate(DAYS)})==[r]
    assert _calendar_matched([r],{first:(0,0),r.exit_session:(0,3)})==[]
    assert _calendar_matched([r],{first:(0,0),r.exit_session:(1,2)})==[]


def test_conditional_curves_respect_strict_touch_and_cost_equality():
    band=InstrumentConfig("2330","TWSE",price_band=lambda ref:(ref*Decimal(".9"),ref*Decimal("1.1")))
    first,breakeven=thresholds(band,Decimal("2260"),Decimal("2260"),Decimal("2240"),Decimal("2250"))
    slot={h:{"dates":[first]*20,"entries":[first]*20,"nonwins":[breakeven]*20} for h in ("3","5")}
    assert conditionals(slot,Decimal("2240"),2260)["3"]["win_probability"] is None
    assert conditionals(slot,Decimal("2245"),2260)["3"]["win_probability"]==1
    assert conditionals(slot,Decimal("2250"),2260)["5"]["win_probability"]==0
    slot["3"]["dates"].pop()
    assert conditionals(slot,Decimal("2250"),2260)["3"]["win_probability"] is None


def test_bls_facts_only_use_observed_months_and_macro_model_keeps_stock_direction_unknown():
    key="bls-payroll-research"
    source=next(s for s in SOURCES if s.feed.key==key)
    assert source.research and source.windows==("preopen",)
    series,metric,_=SERIES[key]
    rows=[{"year":"2026","period":"M11","value":"159209"},
          {"year":"2026","period":"M10","value":"159215"},
          {"year":"2025","period":"M10","value":"-"}]
    observed=datetime(2026,12,7,0,30,tzinfo=UTC)
    blob=json.dumps({"status":"REQUEST_SUCCEEDED","Results":{"series":[{"seriesID":series,"data":rows}]}})
    facts=public_series_facts(source,blob,observed)
    assert facts["value"]==-6 and facts["release_clock"]=="not_provided_by_series_api"
    cutoff=observed+timedelta(minutes=15)
    confirmed=observed+timedelta(seconds=1)
    snap=dict(schema="npa-evidence-v1",market="TWSE",symbol="2330",coverage="usable",as_of=cutoff.isoformat(),events=[],
              macro=[dict(metric=metric,value=facts["value"],story_id="official-series-reference-month",
                          received_at=observed.isoformat(),confirmed_at=confirmed.isoformat())])
    r=dict(market="TWSE",symbol="2330",forecast_type="opening",data_cutoff=cutoff.isoformat())
    signal=npa.news_signal(r,snap)
    assert signal.positive==signal.negative==0 and signal.macro[1]<0 and signal.active
    assert npa.candidate_probability(.5,signal,(1,1,1))==.5
    assert npa.candidate_probability(.5,signal,(0,0,0,0,1))<.5
    snap["macro"][0]["confirmed_at"]=(cutoff+timedelta(seconds=1)).isoformat()
    with pytest.raises(ValueError):
        npa.news_signal(r,snap)
