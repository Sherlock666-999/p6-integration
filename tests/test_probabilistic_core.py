from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.test import Client, override_settings

from market.services.probabilistic_core import (
    InstrumentConfig, ObservationClock, intraday_band_block_reason, intraday_forecast, is_future_minute,
    legal_passive_price, opening_forecast, return_summary,
)
from market.services.probabilistic_evaluator import ObservedMinute, settle_forecast
from market.services.probabilistic_registry import ForecastRegistry


def test_real_observation_requires_receipt_and_availability_by_cutoff():
    now=datetime(2026,12,4,12,tzinfo=timezone.utc)
    assert ObservationClock(now,now,now,"official","r1").known_at(now)
    assert not ObservationClock(now,now,now+timedelta(seconds=1),"official","r1").known_at(now)
    assert not ObservationClock(now,now+timedelta(seconds=1),now,"official","r1").known_at(now)
    assert not is_future_minute(now-timedelta(seconds=1),now)
    assert is_future_minute(now,now)


def test_price_rules_are_per_instrument_and_require_a_reviewed_band():
    fixed=lambda _: Decimal(".25")
    config=InstrumentConfig("AA","TPEX",fixed,lambda r:(r*Decimal(".9"),r*Decimal("1.1")))
    assert legal_passive_price(config,Decimal("12.49"),Decimal("13"),Decimal("12"))==Decimal("12.25")
    assert legal_passive_price(config,Decimal("9"),Decimal("13"),Decimal("12")) is None
    assert legal_passive_price(InstrumentConfig("AA","TPEX"),Decimal("12"),Decimal("13"),Decimal("12")) is None


def test_intraday_quote_requires_verified_reference_and_applicable_band():
    assert intraday_band_block_reason(action_coverage="incomplete",dated_bounds=True,
                                      legal_bounds=False) is None
    assert intraday_band_block_reason(action_coverage="complete",dated_bounds=False,
                                      legal_bounds=True) is None
    assert intraday_band_block_reason(action_coverage="incomplete",dated_bounds=False,
                                      legal_bounds=True)=="盤中參考價的公司行動覆蓋不完整"
    assert intraday_band_block_reason(action_coverage="complete",dated_bounds=False,
                                      legal_bounds=False)=="盤中缺少適用當日的官方合法價格範圍"


def test_touch_penetration_and_win_are_separate_denominators():
    config=InstrumentConfig("AA","TWSE",price_band=lambda r:(r*Decimal(".9"),r*Decimal("1.1")))
    rows=[dict(relative_low=-.02),dict(relative_low=-.01),dict(relative_low=.001)]
    result=intraday_forecast(config,Decimal("100"),Decimal("100"),rows,lambda r,p,h:.01,min_samples=1)
    assert result["reference_buy"]==99
    assert result["touch_probability"]==2/3
    assert result["strict_penetration_probability"]==1/3
    assert result["returns"]["3"]["win_probability"]==1
    assert result["returns"]["3"]["joint_win_probability"]==1/3
    missing=intraday_forecast(config,Decimal("100"),Decimal("100"),rows,lambda r,p,h:None,min_samples=1)
    assert missing["returns"]["3"]["win_probability"] is None
    assert return_summary([0],min_samples=1)["win_probability"]==0


def test_opening_distribution_keeps_flat_and_actual_open_return_conditions_separate():
    forecast=opening_forecast(Decimal("12"),[dict(gap=0,returns={"3":.02}),dict(gap=.1,returns={})],min_samples=1)
    assert forecast["predicted_open"]==12
    assert forecast["opening_direction"]=={"up":.5,"flat":.5,"down":0}
    assert forecast["returns"]["3"]["samples"]==1
    assert forecast["returns"]["5"]["mean"] is None


def test_mapped_touch_and_conditional_returns_share_legal_tick():
    config=InstrumentConfig("AA","TWSE",price_band=lambda r:(r*Decimal(".9"),r*Decimal("1.1")))
    rows=[dict(relative_low=-.02,low="97"),dict(relative_low=-.01,low="99")]
    tested=[]
    result=intraday_forecast(config,Decimal("100"),Decimal("100"),rows,
        lambda row,ratio,h: (tested.append(row["low"]) or .02),min_samples=1,
        scenario_limit=lambda row,ratio: Decimal("98") if row["low"]=="97" else Decimal("99"))
    assert result["touch_probability"]==1
    assert result["strict_penetration_probability"]==.5
    assert tested==["97","97"]


def test_settlement_uses_future_positive_volume_and_exchange_session_indices():
    days=[date(2026,12,d) for d in (4,7,8,9,10)]
    now=datetime.combine(days[0],time(12),timezone.utc)
    observed_at=now+timedelta(days=7)
    def b(start,low,volume=100):
        event=start+timedelta(minutes=1)
        return ObservedMinute(ObservationClock(event,event,event,"official","v1"),start,Decimal(low),volume)
    forecast=dict(target_session=days[0].isoformat(),forecast_type="intraday",data_cutoff=now.isoformat(),
                  forecast={"reference_buy":100})
    daily={d:SimpleNamespace(close=Decimal(101)) for d in days}
    options=dict(sessions=days,daily=daily,verified_window=True,observed_at=observed_at,
                 corporate_actions=[SimpleNamespace(kind="cash_dividend",effective_date=days[0],cash_per_old_share=Decimal(3)),
                                    SimpleNamespace(kind="cash_dividend",effective_date=days[1],cash_per_old_share=Decimal(2))],
                 actions_complete=lambda start,end:True,
                 net_return=lambda buy,sell,start,end,cash:(sell+cash)/buy-1)
    touched=settle_forecast(forecast,future_minutes=[b(now-timedelta(minutes=1),99),b(now,100),b(now,99,0)],**options)
    assert touched["touch"]["touched"] and not touched["touch"]["strict_penetration"]
    assert touched["touch"]["actual_remaining_low"]==100
    assert "3" not in touched
    outcome=settle_forecast(forecast,future_minutes=[b(now,99)],**options)
    assert outcome["3"]["exit_session"]=="2026-12-08"
    assert outcome["5"]["exit_session"]=="2026-12-10"
    assert outcome["3"]["net_return"]==.03
    assert not outcome["touch"]["true_execution_observed"]
    def unsupported_fee(*_):
        raise ValueError("unsupported fee date")
    assert set(settle_forecast(forecast,future_minutes=[b(now,99)],
                              **dict(options,net_return=unsupported_fee)))=={"touch"}
    empty_tape=settle_forecast(forecast,future_minutes=[b(now,99,0)],**options)
    assert empty_tape["touch"]["touched"] is False
    assert empty_tape["touch"]["actual_remaining_low"] is None
    price_only=dict(forecast,forecast={"remaining_low_quantiles":{"p10":95,"p50":98,"p90":101}})
    assert settle_forecast(price_only,future_minutes=[b(now,99)],**options)=={
        "touch":{"actual_remaining_low":99,"price_only":True}}
    late=b(observed_at,99)
    assert settle_forecast(forecast,future_minutes=[b(now,101),late],**options)=={}


def test_registry_is_append_only_and_isolated(tmp_path):
    db=ForecastRegistry(tmp_path/"forecast.sqlite3")
    now=datetime(2026,12,4,12,tzinfo=timezone.utc)
    base=dict(symbol="AA",market="TWSE",forecast_type="opening",track="prospective",as_of=now,
              data_cutoff=now,generated_at=now,forecast={"predicted_open":10})
    a=db.append(base)
    assert db.append(dict(base,forecast={"predicted_open":20}))==a
    assert db.list("AA","TPEX")==[]
    assert db.list("BB","TWSE")==[]
    assert db.list("AA","TWSE",track="historical_reconstructed_development")==[]
    assert db.settle(a["forecast_id"],"opening",{"actual_open":11})=={"actual_open":11}
    assert db.settle(a["forecast_id"],"opening",{"actual_open":12})=={"actual_open":11}
    assert db.list("AA","TWSE")[0]["settlements"]["opening"]["actual_open"]==11
    with pytest.raises(ValueError):
        db.append(dict(base,generated_at=now-timedelta(seconds=1)))


def test_slot_audit_records_absence_once_and_preserves_blocked_attempts(tmp_path):
    db = ForecastRegistry(tmp_path / "forecast.sqlite3")
    assert db.capture_health("2330", "TWSE")["unobserved_slots"] is None
    slot = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
    db.append(dict(symbol="2330", market="TWSE", forecast_type="opening",
                   track="prospective", as_of=slot, data_cutoff=slot,
                   generated_at=slot, forecast=None))
    earlier = slot - timedelta(hours=7)
    slots = [("opening", slot), ("intraday", earlier),
             ("intraday", slot + timedelta(minutes=4))]
    now = slot + timedelta(minutes=5)
    gaps = db.record_unobserved_slots("2330", "TWSE", slots, now)
    assert [gap["cutoff"] for gap in gaps] == [earlier.isoformat()]
    assert db.record_unobserved_slots("2330", "TWSE", slots, now) == []
    assert len(db.list("2330", "TWSE")) == 1
    assert db.capture_health("2330", "TWSE") == {
        "blocked_attempts": 1, "unobserved_slots": 1, "latest_unobserved_slot": earlier.isoformat(),
    }
    assert db.capture_health("2330", "TPEX")["unobserved_slots"] is None
    assert db.record_unobserved_slots("2330", "TWSE", [("opening", slot)], now) == []


def test_opening_and_short_hold_settle_without_five_day_coverage():
    days=[date(2026,12,d) for d in (4,7,8,9,10)]
    now=datetime.combine(days[-1],time(18),timezone.utc)
    record=dict(target_session=days[0].isoformat(),forecast_type="opening",
                forecast={"reference":100,"predicted_open":100,"opening_price_quantiles":{"p10":98,"p90":102}})
    daily={d:SimpleNamespace(open=Decimal(101),close=Decimal(102)) for d in days}
    outcome=settle_forecast(record,sessions=days,daily=daily,future_minutes=[],verified_window=False,
        corporate_actions=[],actions_complete=lambda start,end:end<=days[2],
        observed_at=now,net_return=lambda buy,sell,start,end,cash:(sell+cash)/buy-1)
    assert outcome["opening"]["actual_open"]==101
    assert outcome["3"]["exit_session"]=="2026-12-08"
    assert "5" not in outcome


def test_versioned_api_keeps_scope_and_private_snapshot(tmp_path):
    import json
    db=ForecastRegistry(tmp_path/"forecasts.sqlite3")
    now=datetime(2026,12,4,12,tzinfo=timezone.utc)
    db.append(dict(symbol="2330",market="TWSE",forecast_type="opening",track="prospective",as_of=now,
                   data_cutoff=now,generated_at=now,forecast={"predicted_open":None},
                   input_snapshot={"provider_private_evidence":"not_public"}))
    (tmp_path/"2330-validation-v1.json").write_text(json.dumps({
        "symbol":"2330","market":"TWSE","cohort":12,"folds":[]}),encoding="utf-8")
    with override_settings(PROBABILISTIC_CORE_ROOT=tmp_path):
        client=Client()
        visible=client.get("/api/v4/forecasts/2330/?market=TWSE",secure=True).json()
        assert visible["pending_prospective_forecasts_in_history"]==1
        assert visible["capture_health"]["unobserved_slots"] is None
        assert db.record_unobserved_slots("2330", "TWSE", [("opening", now)],
                                          now+timedelta(minutes=5)) == []
        audited=client.get("/api/v4/forecasts/2330/?market=TWSE",secure=True).json()
        assert audited["capture_health"]["unobserved_slots"] == 0
        assert visible["forecasts"]["opening"]["settlement_status"]=="pending"
        assert visible["forecasts"]["opening"]["forecast"]["predicted_open"] is None
        assert "input_snapshot" not in visible["forecasts"]["opening"]
        summary=client.get("/api/v4/forecasts/2330/?market=TWSE&view=summary",secure=True).json()
        assert summary["forecasts"]==visible["forecasts"]
        assert summary["history"]==visible["history"]
        assert summary["prospective_quality_scope"]==visible["prospective_quality_scope"]
        assert not {"historical_validation","quality_chart","prospective_quality","capture_health"} & summary.keys()
        assert client.get("/api/v4/forecasts/2330/?market=TPEX",secure=True).json()["status"]=="model_unavailable"
        assert client.get("/api/v4/forecasts/5347/?market=TPEX",secure=True).json()["forecasts"]["opening"] is None
        assert client.get("/api/v4/forecasts/2330/?market=invalid",secure=True).status_code==400


def test_dashboard_explains_the_current_minute_capture_windows():
    from django.template.loader import render_to_string

    page=render_to_string("market/_probabilistic.html")
    assert "研究資料擷取排程預定在 09:04、10:29、11:59、12:59 執行" in page
    assert "常規分鐘資料在 10:29 收集一次" not in page


def test_no_penetration_is_terminal_without_counting_as_mature_return():
    from market.probabilistic_views import settlement_status
    row=dict(forecast_type="intraday",forecast={"reference_buy":100},
             settlements={"touch":{"touched":True,"strict_penetration":False}})
    assert settlement_status(row)=="no_assumed_entry"
    row["settlements"]={"touch":{"strict_penetration":True},"3":{"net_return":.01}}
    assert settlement_status(row)=="partial"


def test_mapped_evaluation_requires_identical_model_and_scope(tmp_path):
    import json
    from market.probabilistic_views import selected_model
    from market.services.probabilistic_core import MAPPED_EVALUATION, matches_mapped_evaluation

    baseline=dict(symbol="2330",market="TWSE",model_sha256="original")
    replay=dict(baseline,evaluation_version=MAPPED_EVALUATION)
    (tmp_path/"2330-validation-v1.json").write_text(json.dumps(baseline))
    path=tmp_path/"2330-validation-v1-mapped-ticks.json"
    for key in ("symbol","market","model_sha256","evaluation_version"):
        wrong=dict(replay,**{key:"other"})
        path.write_text(json.dumps(wrong))
        assert not matches_mapped_evaluation(baseline,wrong)
        assert selected_model(tmp_path,"2330","TWSE")==baseline
    path.write_text(json.dumps(replay))
    assert selected_model(tmp_path,"2330","TWSE")==replay


def test_settlement_queue_keeps_old_records_and_excludes_terminal_ones(tmp_path):
    db=ForecastRegistry(tmp_path/"forecast.sqlite3")
    base=datetime(2026,12,1,12,tzinfo=timezone.utc)
    def add(i,kind="opening",forecast=None,track="prospective"):
        at=base+timedelta(minutes=i)
        return db.append(dict(symbol="AA",market="TWSE",forecast_type=kind,track=track,
                              as_of=at,data_cutoff=at,generated_at=at,forecast=forecast))
    old=add(0,forecast={"predicted_open":101})
    db.settle(old["forecast_id"],"3",{"net_return":.01})
    for i in range(1,252):
        add(i)
    missed=add(252,"intraday",{"reference_buy":100})
    db.settle(missed["forecast_id"],"touch",{"strict_penetration":False})
    add(253,forecast={"predicted_open":99},track="historical_reconstructed_development")
    price_only=add(254,"intraday",{"remaining_low_quantiles":{"p10":95,"p50":98,"p90":101}})
    db.settle(price_only["forecast_id"],"touch",{"price_only":True,"actual_remaining_low":99})
    assert old["forecast_id"] not in {r["forecast_id"] for r in db.list("AA","TWSE",limit=250)}
    assert [r["forecast_id"] for r in db.pending("AA","TWSE")]==[old["forecast_id"]]
    assert db.prospective_counts("AA","TWSE")=={"settled":0,"pending":1,"no_assumed_entry":1,"price_only_settled":1}
    db.settle(old["forecast_id"],"5",{"net_return":.02})
    assert db.pending("AA","TWSE")==[]
    assert db.prospective_counts("AA","TWSE")=={"settled":1,"pending":0,"no_assumed_entry":1,"price_only_settled":1}
    assert db.prospective_counts("AA","TPEX")=={"settled":0,"pending":0,"no_assumed_entry":0,"price_only_settled":0}


def test_prospective_quality_uses_paired_actuals_and_excludes_reconstruction(tmp_path):
    db=ForecastRegistry(tmp_path/"forecasts.sqlite3")
    now=datetime(2026,12,4,12,tzinfo=timezone.utc)
    row=dict(symbol="AA",market="TWSE",forecast_type="opening",track="prospective",as_of=now,
             data_cutoff=now,generated_at=now,target_session="2026-12-07",
             model_version="m1",calibration_version="c1",
             forecast={"returns":{"3":{"win_probability":.75,"mean":.02,"downside":.01,
                                       "quantiles":{"p10":-.02,"p50":.02,"p90":.05}}},"reference":100,
                       "opening_price_quantiles":{"p10":97,"p50":100,"p90":106}})
    live=db.append(row)
    old=db.append(dict(row,track="historical_reconstructed_development"))
    db.settle(live["forecast_id"],"opening",{"actual_open":102,"absolute_error":2,"interval_hit":True})
    db.settle(live["forecast_id"],"3",{"win":True,"net_return":.03})
    db.settle(old["forecast_id"],"opening",{"absolute_error":99,"interval_hit":False})
    intraday=db.append(dict(row,forecast_type="intraday",
                            forecast={"touch_probability":.75,"strict_penetration_probability":.5,
                                      "remaining_low_quantiles":{"p10":95,"p50":99,"p90":103}}))
    db.settle(intraday["forecast_id"],"touch",{"touched":True,"strict_penetration":False,"actual_remaining_low":100})
    later=now+timedelta(minutes=1)
    repeat=db.append(dict(row,forecast_type="intraday",as_of=later,data_cutoff=later,generated_at=later,
                          forecast={"touch_probability":.75}))
    db.settle(repeat["forecast_id"],"touch",{"touched":True})
    quality=db.prospective_quality("AA","TWSE")
    realized=quality["opening_return_3d"]
    assert realized["samples"]==realized["unique_target_sessions"]==1
    assert realized["net_mae"]==pytest.approx(.01) and realized["downside_mae"]==.01
    assert realized["worst_observed_net"]==.03 and realized["empirical_net_cvar5"] is None
    assert realized["mean_pinball"]==pytest.approx({"p10":.005,"p50":.005,"p90":.002})
    assert realized["pinball_samples"]=={"p10":1,"p50":1,"p90":1}
    assert quality["intraday_touch"]["brier"]==.0625
    assert quality["intraday_touch"]["samples"]==2
    assert quality["intraday_touch"]["unique_target_sessions"]==1
    assert quality["intraday_remaining_low"]==dict(samples=1,unique_target_sessions=1,mae=1,
        median_absolute_error=1,coverage80=1,average_interval_width=8)
    exact=db.prospective_quality("AA","TWSE",intraday_slot="20:01")
    assert exact["intraday_touch"]["samples"]==1
    assert exact["intraday_penetration"]["samples"]==0
    assert exact["opening_price"]["samples"]==1
    assert quality["intraday_penetration"]["brier"]==.25
    assert quality["intraday_penetration"]["calibration"][0]["observed"]==0
    price=quality["opening_price"]
    assert price["samples"]==price["unique_target_sessions"]==price["coverage80"]==1
    assert price["mae"]==price["median_absolute_error"]==2
    assert price["relative_mae"]==.02 and price["average_interval_width"]==9
    assert price["mean_pinball"]==pytest.approx({"p10":.5,"p50":1,"p90":.4})
    win=quality["opening_win_3d"]
    assert win["brier"]==.0625 and win["auc"] is None
    assert win["brier_skill_vs_fixed_50"]==.75
    assert quality["opening_win_5d"]["brier_skill_vs_fixed_50"] is None
    assert win["log_loss"]==pytest.approx(.28768207245)
    assert win["mean_predicted"]==.75 and win["observed_rate"]==1
    assert win["calibration"]==[
        {"lower":.6,"upper":.8,"samples":1,"unique_target_sessions":1,"predicted":.75,"observed":1}]
    assert quality["opening_win_5d"]["brier"] is None and quality["opening_win_5d"]["log_loss"] is None
    assert db.prospective_quality("AA","TWSE",model_version="m1",calibration_version="c1")==quality
    assert db.prospective_quality("AA","TWSE",model_version="m2")["opening_price"]["samples"]==0
    assert db.prospective_quality("AA","TWSE",model_version="m1",calibration_version="c2")["opening_price"]["samples"]==0
    for offset,probability in ((2,.25),(3,.75)):
        at=now+timedelta(minutes=offset)
        missed=db.append(dict(row,forecast_type="intraday",as_of=at,data_cutoff=at,generated_at=at,
                              forecast={"touch_probability":probability}))
        db.settle(missed["forecast_id"],"touch",{"touched":False})
    assert db.prospective_quality("AA","TWSE")["intraday_touch"]["auc"]==.75


def test_return_rank_ic_groups_by_date_and_uses_average_tied_ranks():
    from market.services.probabilistic_registry import date_rank_ic

    pairs=[(.01,.01,0,"a"),(.05,.05,0,"a"),(.02,.01,0,"b"),(.02,.05,0,"c")]
    assert date_rank_ic(pairs)==pytest.approx(0)
    assert date_rank_ic(pairs[:-1]) is None
    assert date_rank_ic([(y,.01,d,day) for y,_,d,day in pairs]) is None


def test_registry_rejects_a_tampered_forecast_payload(tmp_path):
    import sqlite3
    from contextlib import closing
    db=ForecastRegistry(tmp_path/"forecasts.sqlite3")
    now=datetime(2026,12,4,12,tzinfo=timezone.utc)
    row=db.append(dict(symbol="AA",market="TWSE",forecast_type="opening",track="prospective",
               as_of=now,data_cutoff=now,generated_at=now,forecast={"predicted_open":101}))
    with closing(db.open_writer()) as conn:
        with pytest.raises(sqlite3.IntegrityError,match="immutable"):
            conn.execute("INSERT OR REPLACE INTO forecast SELECT * FROM forecast")
    with closing(sqlite3.connect(db.path)) as conn,conn:
        conn.execute("drop trigger lock_forecast_update")
        conn.execute("update forecast set payload=json_set(payload,'$.forecast.predicted_open',999) where id=?",
                     (row["forecast_id"],))
    with pytest.raises(ValueError,match="integrity mismatch"):
        db.list("AA","TWSE")
    with pytest.raises(ValueError,match="integrity mismatch"):
        db.pending("AA","TWSE")


def test_current_intraday_preview_expires_and_never_masks_newer_scheduled(tmp_path):
    import json
    from datetime import datetime
    from market.probabilistic_views import manual_intraday
    from market.services.probabilistic_registry import digest

    row = dict(symbol="2330", market="TWSE", forecast_type="intraday",
               target_session="2026-12-10", data_cutoff="2026-12-10T03:00:00+00:00",
               generated_at="2026-12-10T03:00:03+00:00", publication_mode="manual_intraday_current",
               track="current_preview", blocked_reason=None, forecast={"remaining_low_quantiles":{"p50": 2260}})
    path = tmp_path / "2330-manual-intraday.json"
    path.write_text(json.dumps(dict(row, forecast_id=digest(row))), encoding="utf-8")
    now = datetime.fromisoformat("2026-12-10T11:00:05+08:00")
    assert manual_intraday(tmp_path, "2330", "TWSE", now, None)["forecast"] == row["forecast"]
    assert manual_intraday(tmp_path, "2330", "TWSE", now, {"data_cutoff":row["data_cutoff"]}) is None
    assert manual_intraday(tmp_path, "2303", "TWSE", now, None) is None
    assert manual_intraday(tmp_path, "2330", "TWSE", now.replace(hour=14), None) is None
