"""Isolated retained-source producer lifecycle; no real data or external I/O."""
from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from io import StringIO
import hashlib
import json
import os
from pathlib import Path

import pytest
from django.core.management import call_command

from market.services.research_calendar import ResearchCalendarStore
from market.services.research_corporate_actions import ActionCoverage, CorporateAction, ResearchActionStore
from market.services.research_long_label_producer import run_long_label_producer
from market.services.research_long_labels import ResearchLongLabelStore
from market.services.research_price_store import PriceObservation, ResearchPriceStore, _utc
from market.services.research_return_evidence import BenchmarkObservation, ResearchReturnEvidenceStore, SessionConstraint
from market.services.research_shadow_outcomes import _json_value
from market.services.research_total_return import LABEL_VERSION, TAIPEI
from market.services.trading_costs import CostProfile


SIGNAL = date(2025,1,2)
KNOWN_2025 = datetime(2025,12,31,20,tzinfo=TAIPEI)
OBSERVED_2026 = datetime(2026,11,20,20,tzinfo=TAIPEI)
WITHDRAWN_2027 = datetime(2027,1,10,20,tzinfo=TAIPEI)
RESTORED_2028 = datetime(2028,1,10,20,tzinfo=TAIPEI)


def stamp(day,hour=15):
    return datetime.combine(day,time(hour),TAIPEI)


def small_archives(root, *, populate=True):
    stores=(ResearchPriceStore(root/"prices.sqlite3"),ResearchCalendarStore(root/"calendar.sqlite3"),
        ResearchActionStore(root/"actions.sqlite3"),ResearchReturnEvidenceStore(root/"evidence.sqlite3"),
        ResearchLongLabelStore(root/"labels.sqlite3"))
    profile=CostProfile("synthetic-zero-v1",date(2025,1,1),date(2026,12,31),
        Decimal("0"),Decimal("10"),Decimal("0"),Decimal("0"),Decimal("0"),"isolated synthetic assumptions")
    options=dict(signal_dates=[SIGNAL],as_of=OBSERVED_2026,price_source="TWSEOfficialDailyOpenData",
        action_source="synthetic-actions",constraint_source="synthetic-constraints",benchmark_exchange="TWSE",
        benchmark_symbol="SYNTHETIC_TR",benchmark_source="synthetic-tr",profile=profile,
        clock=lambda:OBSERVED_2026+timedelta(days=1))
    if not populate:
        return stores,options,[]
    prices,calendars,actions,evidence,_=stores
    for store in stores[:4]:store.initialize()
    days=[];current=SIGNAL
    while len(days)<270:
        if current.weekday()<5:days.append(current)
        current+=timedelta(days=1)
    for year in (2025,2026):
        observed=stamp(date(year-1,12,1))
        calendars.append_calendar(dict(exchange="TWSE",year=year,closed_dates=[],
            source_url="https://www.twse.com.tw/synthetic-calendar",fetched_at=_utc(observed)),observed_at=observed)
    prices.append([PriceObservation("TWSE","2330","D",options["price_source"],stamp(day,9),
        datetime.combine(day,time(13,30),TAIPEI),stamp(day),stamp(day),"v1",*[Decimal("100")]*4,100_000) for day in days])
    actions.append_actions(coverages=[ActionCoverage("TWSE","2330",options["action_source"],days[1],days[h],True,
        "a"*64,stamp(days[h],16),stamp(days[h],16),"coverage-"+str(h)) for h in (126,252)])
    points=sorted({days[1],days[126],days[252]})
    evidence.append_evidence([
        SessionConstraint("TWSE","2330",options["constraint_source"],day,"v1",stamp(day),stamp(day),
            "https://www.twse.com.tw/synthetic-constraints","b"*64,"synthetic only",True,Decimal("80"),Decimal("120"))
        for day in points]+[
        BenchmarkObservation("TWSE",options["benchmark_symbol"],options["benchmark_source"],day,"v1",stamp(day),stamp(day),
            "https://www.twse.com.tw/synthetic-tr","c"*64,"synthetic only",Decimal("100"),Decimal("100"),"TWSE")
        for day in points])
    return stores,options,days


def produce(stores,options,**changes):
    return run_long_label_producer(*stores,**dict(options,**changes))


def read(stores,at,horizon=252):
    return stores[-1].labels_as_of(exchange="TWSE",symbol="2330",horizon_sessions=horizon,
                                  label_version=LABEL_VERSION,prediction_at=at)


def test_historical_reconstruction_withdraw_restore_and_late_old_cutoff(tmp_path):
    stores,options,_=small_archives(tmp_path)
    first=produce(stores,options,execute=True)
    assert first["labels_inserted"] == first["observations_inserted"] == 2
    historical=read(stores,KNOWN_2025)
    assert len(historical)==1 and historical[0]["available_at"]<=_utc(KNOWN_2025)
    original_sha=historical[0]["input_sha256"]
    parked=stores[0].path.with_suffix(".temporarily-unavailable")
    stores[0].path.rename(parked)
    withdrawn=produce(stores,options,as_of=WITHDRAWN_2027,clock=lambda:WITHDRAWN_2027,execute=True)
    assert withdrawn["labels_inserted"]==0 and withdrawn["observations_inserted"]==2
    assert read(stores,WITHDRAWN_2027)==[]
    assert read(stores,KNOWN_2025)==historical
    parked.rename(stores[0].path)
    old=produce(stores,options,clock=lambda:WITHDRAWN_2027+timedelta(hours=1),execute=True)
    assert old["labels_inserted"]==old["observations_inserted"]==0
    assert read(stores,WITHDRAWN_2027+timedelta(hours=1))==[]
    restored=produce(stores,options,as_of=RESTORED_2028,clock=lambda:RESTORED_2028,execute=True)
    assert restored["labels_inserted"]==0 and restored["observations_inserted"]==2
    assert read(stores,RESTORED_2028)[0]["input_sha256"]==original_sha
    assert read(stores,WITHDRAWN_2027+timedelta(days=1))==[]
    assert read(stores,KNOWN_2025)==historical
    again=produce(stores,options,as_of=RESTORED_2028,clock=lambda:RESTORED_2028,execute=True)
    assert again["labels_inserted"]==again["observations_inserted"]==0
    with pytest.raises(ValueError,match="producer-bound"):
        stores[-1].append_label(historical[0],computed_at=RESTORED_2028)


def test_no_sources_dry_run_does_not_initialize_and_execute_records_only_blocked(tmp_path):
    stores,options,_=small_archives(tmp_path,populate=False)
    result=produce(stores,options)
    assert result["counts"]["blocked_data"]==2
    assert result["labels_inserted"]==result["observations_inserted"]==0
    assert list(tmp_path.iterdir())==[]
    stored=produce(stores,options,execute=True)
    assert stored["labels_inserted"]==0 and stored["observations_inserted"]==2
    assert read(stores,OBSERVED_2026)==[]
    assert len(list(tmp_path.iterdir()))==1


def test_126_only_keeps_252_unmodified_and_can_resume_both(tmp_path):
    stores,options,_=small_archives(tmp_path)
    only=produce(stores,options,horizon_sessions=126,execute=True)
    assert only["selected_horizons"]==[126]
    assert only["labels_inserted"]==only["observations_inserted"]==1
    assert read(stores,OBSERVED_2026,horizon=252)==[]
    both=produce(stores,options,execute=True)
    assert both["labels_inserted"]==both["observations_inserted"]==1
    assert len(read(stores,OBSERVED_2026,horizon=126))==len(read(stores,OBSERVED_2026,horizon=252))==1


@pytest.mark.parametrize("change",["price","benchmark","cost"])
def test_archive_cannot_mix_source_or_target_contracts(tmp_path,change):
    stores,options,_=small_archives(tmp_path)
    produce(stores,options,execute=True)
    before=stores[-1].path.read_bytes()
    changes={"price_source":"FugleHistoricalProvider"} if change=="price" else (
        {"benchmark_source":"another-retained-benchmark"} if change=="benchmark" else
        {"profile":replace(options["profile"],version="different-policy")})
    with pytest.raises(ValueError,match="contract is frozen"):
        produce(stores,options,execute=True,**changes)
    assert stores[-1].path.read_bytes()==before


def test_unbound_current_labels_require_separate_archive_but_legacy_rows_survive(tmp_path):
    stores,options,_=small_archives(tmp_path)
    planned=produce(stores,options)
    stores[-1].initialize()
    stores[-1].append_label(planned["records"][0]["label"],computed_at=OBSERVED_2026)
    with pytest.raises(ValueError,match="separate producer archive"):
        produce(stores,options,execute=True)
    assert len(read(stores,OBSERVED_2026,horizon=126))==1
    fresh=ResearchLongLabelStore(tmp_path/"legacy-and-producer.sqlite3");fresh.initialize()
    old=dict(planned["records"][0]["label"],label_version="long-total-return-raw-cash-v1")
    fresh.append_label(old,computed_at=OBSERVED_2026)
    managed=(*stores[:-1],fresh)
    assert produce(managed,options,execute=True)["labels_inserted"]==2
    assert fresh.labels_as_of(exchange="TWSE",symbol="2330",horizon_sessions=126,
        label_version="long-total-return-raw-cash-v1",prediction_at=OBSERVED_2026)==[old]


def test_future_action_revision_changes_only_the_later_source_cutoff(tmp_path):
    stores,options,days=small_archives(tmp_path)
    produce(stores,options,execute=True)
    old=read(stores,KNOWN_2025)
    stores[2].append_actions([CorporateAction("TWSE","2330",options["action_source"],"later-dividend",days[20],
        "cash_dividend",Decimal("1"),Decimal("4"),WITHDRAWN_2027,WITHDRAWN_2027,WITHDRAWN_2027,"new-source-v2")])
    assert produce(stores,options,execute=True)["observations_inserted"]==0
    revised=produce(stores,options,as_of=WITHDRAWN_2027,clock=lambda:WITHDRAWN_2027,execute=True)
    assert revised["labels_inserted"]==revised["observations_inserted"]==2
    assert read(stores,KNOWN_2025)==old
    assert read(stores,WITHDRAWN_2027)[0]["available_at"]==_utc(WITHDRAWN_2027)
    assert Decimal(read(stores,WITHDRAWN_2027)[0]["net_total_return"])==Decimal("0.04")


def test_source_change_during_batch_rolls_back_every_observation_and_label(tmp_path,monkeypatch):
    import market.services.research_long_label_producer as producer
    stores,options,_=small_archives(tmp_path)
    fingerprint=producer._fingerprint;calls=[]
    def changed(sources,context):
        calls.append(None)
        return "changed-before-commit" if len(calls)==3 else fingerprint(sources,context)
    monkeypatch.setattr(producer,"_fingerprint",changed)
    with pytest.raises(ValueError,match="not committed"):
        produce(stores,options,execute=True)
    with stores[-1]._connect("ro") as connection:
        for table in ("research_long_label","research_long_label_observation","research_long_label_producer"):
            assert connection.execute("SELECT COUNT(*) FROM "+table).fetchone()[0]==0


def test_pending_and_calendar_withdrawal_never_manufacture_ready_labels(tmp_path):
    stores,options,_=small_archives(tmp_path)
    pending=produce(stores,options,as_of=stamp(date(2025,2,1),20),execute=True)
    assert pending["labels_inserted"]==0 and pending["counts"]["pending_maturity"]==2
    produce(stores,options,execute=True)
    stores[1].append_calendar(dict(exchange="TWSE",year=2025,closed_dates=[SIGNAL.isoformat()],
        source_url="https://www.twse.com.tw/synthetic-calendar",fetched_at=_utc(WITHDRAWN_2027)),observed_at=WITHDRAWN_2027)
    withdrawn=produce(stores,options,as_of=WITHDRAWN_2027,clock=lambda:WITHDRAWN_2027,execute=True)
    assert withdrawn["labels_inserted"]==0 and withdrawn["counts"]["blocked_data"]==2
    assert read(stores,WITHDRAWN_2027)==[]
    assert len(read(stores,OBSERVED_2026))==1


def test_cli_defaults_to_read_only_and_lists_explicit_contract_inputs(tmp_path):
    from dataclasses import asdict
    stores,options,_=small_archives(tmp_path)
    profile=tmp_path/"profile.json";profile.write_text(json.dumps(_json_value(asdict(options["profile"]))))
    output=StringIO()
    call_command("build_long_research_labels",**dict(zip(
        ("price_archive","calendar_archive","action_archive","evidence_archive","label_archive"),
        (store.path for store in stores))),signal_dates=[SIGNAL.isoformat()],as_of=_utc(OBSERVED_2026),
        cost_profile=profile,stdout=output,**{key:options[key] for key in
            ("price_source","action_source","constraint_source","benchmark_exchange","benchmark_symbol","benchmark_source")})
    result=json.loads(output.getvalue())
    assert result["counts"]["ready_research_label"]==2 and result["labels_inserted"]==0
    assert not stores[-1].path.exists()


@pytest.mark.parametrize("alias",["relative","symlink"])
def test_canonical_source_paths_cannot_alias_the_output_archive(tmp_path,alias):
    stores,options,_=small_archives(tmp_path)
    before=stores[0].path.read_bytes()
    if alias=="relative":
        path=Path(os.path.relpath(stores[0].path,Path.cwd()))
    else:
        path=tmp_path/"source-alias.sqlite3"
        try:
            path.symlink_to(stores[0].path)
        except OSError as error:
            if os.name=="nt" and getattr(error,"winerror",None)==1314:
                pytest.skip("Windows symlink privilege unavailable (WinError 1314); real symlink alias not verified")
            raise
    output=ResearchLongLabelStore(path)
    assert output.path==stores[0].path
    with pytest.raises(ValueError,match="separate archives"):
        produce((*stores[:-1],output),options,execute=True)
    assert stores[0].path.read_bytes()==before


@pytest.mark.parametrize("damage",["chronology","identity","oversize","missing_label"])
def test_observation_readers_fail_closed_on_invalid_retained_state(tmp_path,damage):
    stores,options,_=small_archives(tmp_path)
    produce(stores,options,execute=True)
    with stores[-1]._connect("rw") as connection:
        row=connection.execute("SELECT id,record_json FROM research_long_label_observation WHERE horizon_sessions=252").fetchone()
        record=json.loads(row[1])
        if damage=="missing_label":
            connection.execute("DELETE FROM research_long_label WHERE horizon_sessions=252")
        else:
            if damage=="chronology":
                record["as_of"]=_utc(RESTORED_2028)
            elif damage=="identity":
                record["label"]["symbol"]="foreign-synthetic-stock"
            else:
                record["input_manifest"]["oversize"]="x"*1_000_001
            raw=json.dumps(record,sort_keys=True,separators=(",",":"))
            connection.execute("UPDATE research_long_label_observation SET as_of=?,record_json=?,record_sha256=? WHERE id=?",
                (record["as_of"],raw,hashlib.sha256(raw.encode()).hexdigest(),row[0]))
    with pytest.raises(ValueError,match="chronology|identity|integrity|bound immutable"):
        read(stores,RESTORED_2028)
