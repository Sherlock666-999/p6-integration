"""Offline CORE guardrails. Run with Python 3.10+: python -I -B tests/test_core_shadow_guardrails.py -v"""
import hashlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from market.services import probabilistic_registry as ledger
from market.services.probabilistic_core import (
    InstrumentConfig, MAPPED_CALIBRATION, MAPPED_EVALUATION,
    ObservationClock, intraday_forecast,
)
from market.services.probabilistic_evaluator import ObservedMinute, settle_forecast

TW = timezone(timedelta(hours=8))
T = datetime(2026, 12, 11, 12, tzinfo=TW)
D = Decimal
ONE = timedelta(minutes=1)
CFG = InstrumentConfig("2330", "TWSE", price_band=lambda r: (r*D(".9"), r*D("1.1")))


def runner():
    """Use actual runner & trainer. Replace only non-portable adapters, never touch a real ledger."""
    work = ROOT / "work"
    spec = spec_from_file_location("_guard_cycle", work / "run_probabilistic_core_cycle.py")
    result = module_from_spec(spec)
    deps = {
        "prospective_v5_shadow_capture": NS(),
        "walkforward_event_strategy_v5": NS(TAIPEI=TW,policy=NS(BUY_PROFILE=None),entry=NS()),
    }
    with patch.object(sys, "path", [str(work), *sys.path]), patch.dict(sys.modules, deps):
        sys.modules.pop("train_probabilistic_core_v1", None)
        spec.loader.exec_module(result)
    return result


def forecast(at=T, delay=12):
    return dict(symbol="2330", market="TWSE", track="prospective",forecast_type="intraday",
                target_session=str(at.date()), data_cutoff=at, as_of=at,
                generated_at=at+timedelta(seconds=delay), forecast={"reference_buy":100})


def evaluator(tape, generated=T+timedelta(seconds=12), published=None):
    row = dict(forecast(), data_cutoff=T.isoformat(), generated_at=generated.isoformat())
    if published is not None:
        row["registry_commit_observed_at"] = published.isoformat()
    return settle_forecast(row, sessions=[T.date()],daily={},future_minutes=tape,
                           verified_window=True, corporate_actions=[], actions_complete=lambda *a:False,
                           observed_at=T+timedelta(hours=8),net_return=None)


def minute(i, low=101, volume=1):
    start = T+i*ONE
    end = start+ONE
    return ObservedMinute(ObservationClock(end,end,end,"fixture","1"), start, D(low), volume)


def scenario(current="2010", low="2005"):
    return dict(current=current,reference=current,low=low,
                relative_low=float(D(low)/D(current)-1), sell_cash={})


class Guardrails(unittest.TestCase):
    def test_taipei_midnight_and_due_queue(self):
        r = runner()
        calls = []
        def sessions(day, end, now):
            calls.append((str(day), str(end)))
            return [], {}
        r.calendar.trading_sessions = sessions
        fake = NS(load_protocol=lambda: (None,) * 4)
        with patch.dict(sys.modules, prospective_v5_shadow_settlement=fake):
            for stamp, target, expected in [
                ("2026-12-11T20:05:00+08:00", None, []),
                ("2026-12-13T15:59:59Z", "2026-12-14", []),
                ("2026-12-13T16:00:00Z", "2026-12-14", [("2026-12-14","2026-12-14")]),
                ("2026-12-13T16:00:00Z", "2026-12-11", [("2026-12-11","2026-12-14")]),
            ]:
                with self.subTest(stamp=stamp, target=target):
                    calls.clear()
                    rows = [dict(forecast={"reference":2010},target_session=target)] if target else []
                    now = datetime.fromisoformat(stamp.replace("Z","+00:00"))
                    report = r.settle_registry(CFG, now, NS(pending=lambda *a: rows))
                    self.assertEqual(calls, expected)
                    self.assertEqual(report["pending_evidence_checks"],
                                     {"calendar_unavailable":1} if expected else {})

    def test_exact_vs_genuine_subtick_no_epsilon(self):
        r = runner()
        def quote(rows, exact):
            return intraday_forecast(CFG,D(2010),D(2010),rows,lambda *a: None,
                scenario_limit=lambda item,ratio: r.transported_limit(item,ratio,CFG),
                exact_q65=exact)
        rows = [scenario() for _ in range(20)]
        legacy = quote(rows,False)
        self.assertEqual((legacy["reference_buy"],legacy["touch_probability"]), (2000,0))
        shadow = quote(rows,True)
        self.assertEqual((shadow["reference_buy"],shadow["touch_probability"],
                          shadow["strict_penetration_probability"]), (2005,1,0))
        # Both decimal ratios below can round to the same binary float as an exact tick.
        for low in ["2004.9999999999999999999999999999","2004.99"]:
            with self.subTest(low=low):
                self.assertEqual(quote([scenario(low=low)]*20,True)["reference_buy"],2000)
        with self.assertRaises(ValueError):
            quote([dict(relative_low=-.01)]*20, True)
        # Order by low/current, not absolute low. ceil(.65 * 20) is rank 13.
        ranked = [scenario("4020","4010")]*13 + [scenario("2010","2010")]*7
        self.assertEqual(quote(ranked,True)["reference_buy"],2005)

    def test_publication_excludes_ambiguous_first_bar_and_keeps_old_score(self):
        tape = [minute(i,99 if i==0 else 101) for i in [*range(85),90]]
        touch = evaluator(tape, published=T+timedelta(seconds=13))["touch"]
        self.assertEqual(touch["window_basis"],"data_cutoff_v1")
        self.assertTrue(touch["strict_penetration"])
        self.assertFalse(touch["true_execution_observed"])
        evidence = touch["post_publication_full_minutes"]
        self.assertEqual(evidence["eligible_from"],(T+ONE).isoformat())
        self.assertEqual(evidence["full_bars"],85)
        self.assertEqual(evidence["status"],"observed")
        self.assertFalse(evidence["touched"])
        self.assertFalse(evidence["strict_penetration"])
        self.assertFalse(evidence["true_execution_observed"])

    def test_clock_proxy_and_no_evidence_never_become_misses(self):
        tape = [minute(0,99),minute(1,100),minute(2,101)]
        old = evaluator(tape)["touch"]
        self.assertIsNone(old["post_publication_full_minutes"]["touched"])
        self.assertEqual(old["post_generation_full_minutes"]["basis"],"generation_proxy_v1")
        self.assertTrue(old["post_generation_full_minutes"]["touched"])
        self.assertFalse(old["post_generation_full_minutes"]["strict_penetration"])
        for stamp in [T, T.replace(tzinfo=None), T+timedelta(days=1)]:
            invalid = evaluator(tape, published=stamp)["touch"]["post_publication_full_minutes"]
            self.assertIsNone(invalid["strict_penetration"])
        at_end = evaluator(tape, published=T+3*ONE)["touch"]["post_publication_full_minutes"]
        self.assertEqual(at_end["status"],"no_full_minute")
        self.assertIsNone(at_end["touched"])
        dry = evaluator([minute(0,99),minute(1,98,0)], published=T+ONE)["touch"]
        self.assertEqual(dry["post_publication_full_minutes"]["status"], "no_positive_volume")
        self.assertIsNone(dry["post_publication_full_minutes"]["touched"])

    def test_boundary_and_receipt_later_than_generation(self):
        tape = [minute(0,99),minute(1,99),minute(2,101)]
        for stamp, observed in [(T,True),(T+ONE,True),(T+ONE+timedelta(microseconds=1),False)]:
            e = evaluator(tape,generated=T,published=stamp.astimezone(timezone.utc))["touch"]
            self.assertEqual(e["post_publication_full_minutes"]["strict_penetration"],observed)
        self.assertEqual(evaluator([minute(500,99)]),{})

    def test_only_first_insert_can_record_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = ledger.ForecastRegistry(Path(tmp)/"fixture.sqlite3")
            old = registry.append(forecast())
            self.assertNotIn("registry_commit_observed_at",registry.pending("2330","TWSE")[0])
            with patch.object(ledger,"_commit_observed_at",return_value=T+3*ONE) as witness:
                self.assertEqual(registry.append(forecast(),observe_publication=True),old)
                witness.assert_not_called()
                saved = registry.append(forecast(T+ONE),observe_publication=True)
                self.assertEqual(registry.append(forecast(T+ONE),observe_publication=True),saved)
                witness.assert_called_once()
            pending = registry.pending("2330","TWSE")
            self.assertNotIn("registry_commit_observed_at",pending[0])
            self.assertEqual(pending[1]["registry_commit_observed_at"], ledger.utc_iso(T+3*ONE))
            with closing(registry.open_writer()) as db:
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("DELETE FROM forecast_publication_v1")

    def test_publication_failure_is_missing_not_reconstructed(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = ledger.ForecastRegistry(Path(tmp)/"fixture.sqlite3")
            with patch.object(ledger,"_save_publication_receipt",side_effect=sqlite3.OperationalError), \
                    self.assertLogs(ledger.__name__,level="WARNING"):
                saved = registry.append(forecast(),observe_publication=True)
            self.assertEqual(registry.append(forecast(),observe_publication=True),saved)
            self.assertNotIn("registry_commit_observed_at",registry.pending("2330","TWSE")[0])

    def test_bad_receipt_schema_does_not_block_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = ledger.ForecastRegistry(Path(tmp)/"fixture.sqlite3")
            registry.append(dict(forecast(), registry_commit_observed_at=T.isoformat()))
            with closing(registry.open_writer()) as conn:
                conn.execute("CREATE TABLE forecast_publication_v1(other_column TEXT)")
            with self.assertLogs(ledger.__name__,level="WARNING"):
                pending = registry.pending("2330","TWSE")
            self.assertEqual(len(pending),1)
            self.assertNotIn("registry_commit_observed_at",pending[0])

    def test_singleton_exact_boundary_grid(self):
        # Property checks, NOT a price history or an estimate of live errors.
        r = runner()
        cases = old_mismatches = 0
        for current in range(1000,2801,5):
            c = D(current)
            for low in range(current,max(999,current-100),-5):
                rows = [scenario(str(current),str(low))]
                kw = dict(min_samples=1,scenario_limit=lambda x,p:r.transported_limit(x,p,CFG))
                v1 = intraday_forecast(CFG,c,c,rows,lambda *_:None,**kw)
                shadow = intraday_forecast(CFG,c,c,rows,lambda *_:None,exact_q65=True,**kw)
                cases += 1
                old_mismatches += v1["reference_buy"] != low
                self.assertEqual((shadow["reference_buy"],shadow["touch_probability"],
                                  shadow["strict_penetration_probability"]), (low,1,0))
        self.assertEqual((cases,old_mismatches),(7030,3141))

    def test_cli_preflight_isolated_and_legacy_ledger_round_trip(self):
        r = runner()
        class Clock(datetime):
            stamp = T+timedelta(seconds=12)
            @classmethod
            def now(cls, tz=None):
                return cls.stamp.astimezone(tz)
        r.datetime = Clock
        sessions = [date(2026,12,d) for d in (10,11,14)]
        r.calendar.trading_sessions = lambda a,b,now: ([d for d in sessions if a<=d<=b],{})
        def price_bar(start, low):
            end = start+ONE
            return NS(bar_start_at=start,bar_end_at=end,available_at=end,first_seen_at=end,
                      source="synthetic",revision="a",low=D(low),close=D(2010),volume_shares=100,
                      row=lambda: (start.isoformat(),str(low)))
        r.archive.entry.daily_rows = lambda _,days,now: {
            d:price_bar(datetime(d.year,d.month,d.day,13,30,tzinfo=TW),1995) for d in days}
        r.action_review = lambda *args: dict(source="fixture",actions=[],coverage_status="complete")
        r.retained_dated_bounds = lambda *args:(D(1810),D(2010),D(2210),{})
        def minutes(cfg,day,cutoff):
            if cutoff < T+timedelta(hours=1):
                return [price_bar(cutoff-ONE,2005)]
            return [price_bar(T+i*ONE,1995 if i==0 else 2010) for i in [*range(85),90]]
        r.observed_minutes = minutes
        def cli(*argv):
            stdout = io.StringIO()
            with patch.object(sys,"argv",["run_probabilistic_core_cycle.py",*argv]), redirect_stdout(stdout):
                r.main(r.parse_args())
            return json.loads(stdout.getvalue())
        with tempfile.TemporaryDirectory() as tmp:
            r.OUT=r.WORK=Path(tmp)
            model=dict(symbol="2330",trained_at=(T-timedelta(days=1)).isoformat(),
                       intraday={slot:[scenario()]*20 for slot in ("10:30","12:00")})
            raw=json.dumps(model).encode()
            base=dict(symbol="2330",market="TWSE",model_sha256=hashlib.sha256(raw).hexdigest())
            (r.OUT/"2330-empirical-v1.json").write_bytes(raw)
            (r.OUT/"2330-validation-v1.json").write_text(json.dumps(base),encoding="utf-8")
            (r.OUT/"2330-validation-v1-mapped-ticks.json").write_text(
                json.dumps(dict(base,evaluation_version=MAPPED_EVALUATION)),encoding="utf-8")
            registry = ledger.ForecastRegistry(r.OUT/"forecasts.sqlite3")
            before = {p.name:p.read_bytes() for p in r.OUT.iterdir()}
            for phase, options in [("intraday",[]),("opening",["--preflight"]),("settle",["--preflight"])]:
                with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                    cli("--phase",phase,*options,"--compare-exact-q65")
            self.assertNotIn("q65_comparison",cli("--phase","intraday","--preflight"))
            preview = cli("--phase","intraday","--preflight","--compare-exact-q65")["q65_comparison"]
            self.assertEqual(preview["baseline"]["reference_buy"],2000)
            self.assertEqual(preview["candidate"]["reference_buy"],2005)
            self.assertFalse(preview["serving"])
            self.assertEqual(before,{p.name:p.read_bytes() for p in r.OUT.iterdir()})
            with patch.object(ledger,"_commit_observed_at",return_value=T+timedelta(seconds=13)):
                formal = cli("--phase","intraday")
            self.assertEqual(formal["calibration_version"],MAPPED_CALIBRATION)
            self.assertEqual(formal["forecast"]["reference_buy"],2000)
            self.assertNotIn("q65_comparison",formal)
            self.assertNotIn("input_snapshot", formal)
            Clock.stamp = T+timedelta(hours=8,minutes=5)
            fake = NS(load_protocol=lambda:(None,)*4)
            with patch.dict(sys.modules,prospective_v5_shadow_settlement=fake):
                self.assertEqual(cli("--phase","settle")["new_settlements"],1)
                self.assertEqual(cli("--phase","settle")["new_settlements"],0)
            record = registry.list("2330","TWSE")[0]
            settled = record["settlements"]["touch"]
            self.assertTrue(settled["strict_penetration"])
            self.assertFalse(settled["post_publication_full_minutes"]["strict_penetration"])
            quality = registry.prospective_quality("2330","TWSE",intraday_slot="12:00")
            self.assertEqual(quality["intraday_penetration"]["samples"],1)
            self.assertEqual(quality["intraday_penetration"]["observed_rate"],1)


if __name__ == "__main__":
    unittest.main()
