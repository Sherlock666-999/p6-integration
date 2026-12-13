"""Synthetic dates and receipts for the offline contract; never a market dataset."""
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import unittest
from unittest.mock import patch

from market.services import pilot_2303_offline as pilot


AS_OF = datetime(2025, 12, 31, tzinfo=timezone.utc)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fixture(n=121):
    day = date(2025, 1, 6)
    days = []
    while len(days) < n:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)

    def proof(source, trade_day, received_day):
        stamp = f"{received_day}T16:00:00+08:00"
        return dict(exchange="TWSE", symbol="2303", trade_date=str(trade_day), source=source,
                    revision="synthetic", response_sha256=sha(f"fixture:{source}:{trade_day}".encode()),
                    received_at=stamp, committed_at=stamp)

    rows = []
    for i, day in enumerate(days):
        prior = days[i-1] if i else day - timedelta(days=1)
        row = dict(proof(pilot.DAILY, day, day), price_basis="raw", tradable=True,
                   open="50", high="51", low="49", close="50", volume_shares=50_000,
                   bounds=dict(proof(pilot.BOUNDS, day, prior), lower="45", upper="55", reference="50"))
        if i:
            row["action_coverage"] = dict(proof(pilot.ACTIONS, day, day),
                                          starts_on=str(prior + timedelta(days=1)),
                                          complete=True, events=[])
        rows.append(row)
    calendar = dict(proof("reviewed-TWSE-calendar-v1", days[0], days[0]), sessions=list(map(str, days)))
    return dict(schema=pilot.SCHEMA, scope="offline_research_only", exchange="TWSE", symbol="2303",
                calendar=calendar, rows=rows)


def run_bundle(doc, as_of=AS_OF):
    raw = json.dumps(doc).encode()
    return pilot.evaluate(raw, reviewed_sha256=sha(raw), as_of=as_of)


class TestPilot(unittest.TestCase):
    def test_purge_maturity_and_genuine_zero(self):
        doc = fixture()
        result = run_bundle(doc)
        self.assertEqual(result["status"], "offline_scored", result)
        self.assertFalse(result["servable"] or result["historical_pit_certified"])
        self.assertNotIn("win_probability", json.dumps(result))
        dates = doc["calendar"]["sessions"]
        self.assertEqual(result["purged_entry_dates"], 10)
        self.assertEqual(result["last_training_entry"], dates[80])
        self.assertEqual(result["last_possible_training_exit"], dates[84])
        self.assertEqual(result["first_test_entry"], dates[91])
        for key, expected in [("opening", 30), ("3", 28), ("5", 26)]:
            task = result["tasks"][key]
            self.assertEqual((task["training_dates"], task["test_dates"]), (80, expected))
            if key == "opening":
                self.assertEqual(task["scores"]["mae_twd"], 0)
                self.assertEqual(task["scores"]["prior_ohlc_neighbours_mae_twd"], 0)
            else:
                # Flat raw prices lose after costs; zero wins must not be treated as missing.
                self.assertEqual(task["scores"]["brier"], 0)
                self.assertGreater(task["scores"]["zero_return_mae"], 0)
                self.assertEqual(task["test_exclusions"]["unmatured_calendar_tail"], 30 - expected)

    def test_small_samples_report_null_not_odds(self):
        for n in (2, 20, 65, 120):
            with self.subTest(rows=n):
                result = run_bundle(fixture(n))
                self.assertEqual(result["status"], "insufficient_data")
                self.assertTrue(all(v["scores"] is None for v in result["tasks"].values()))
                if n == 2:
                    self.assertEqual(result["tasks"]["5"]["missing_test_dates"], 20)

    def test_opening_challenger_never_sees_same_day_ohlc(self):
        doc = fixture()
        doc["rows"][91].update(open="49", close="51")
        with patch.object(pilot, "estimate", wraps=pilot.estimate) as candidate:
            run_bundle(doc)
            self.assertEqual(candidate.call_count, 30)
            self.assertEqual(candidate.call_args_list[0].args[1], pilot.features((50, 51, 49, 50)))
            self.assertEqual(candidate.call_args_list[1].args[1], pilot.features((49, 51, 49, 51)))

    def test_held_out_and_embargo_outcomes_cannot_change_training(self):
        doc = fixture()
        with patch.object(pilot, "opening_forecast", wraps=pilot.opening_forecast) as compute:
            run_bundle(doc)
            original = compute.call_args.args[1]
            for row in doc["rows"][85:]:
                row.update(open="49", close="51")
            metrics = run_bundle(doc)["tasks"]
            self.assertEqual(original, compute.call_args.args[1])
            self.assertEqual(compute.call_count, 2)
        self.assertEqual(metrics["opening"]["scores"]["mae_twd"], 1)
        self.assertEqual(metrics["5"]["scores"]["brier"], 1)

    def test_late_signal_or_training_receipt_blocks(self):
        for field in ("bounds", "prior", "label"):
            doc = fixture()
            rows = doc["rows"]
            if field == "bounds":
                rows[91]["bounds"]["committed_at"] = rows[90]["trade_date"] + "T20:00:01+08:00"
            elif field == "prior":
                rows[90]["committed_at"] = rows[90]["trade_date"] + "T20:00:01+08:00"
            else:
                rows[2]["committed_at"] = rows[91]["committed_at"]
            with self.subTest(field=field):
                result = run_bundle(doc)
                self.assertEqual(result["status"], "blocked_data")
                self.assertTrue(all(v["scores"] is None for v in result["tasks"].values()))

    def test_labels_received_after_freeze_are_never_training_data(self):
        doc = fixture()
        rows = doc["rows"]
        rows[84]["action_coverage"]["committed_at"] = rows[91]["committed_at"]
        tasks = run_bundle(doc)["tasks"]
        self.assertEqual(tasks["opening"]["status"], "offline_scored")
        self.assertEqual(tasks["3"]["status"], "offline_scored")
        self.assertEqual(tasks["5"]["status"], "blocked_data")
        self.assertEqual(tasks["5"]["training_dates"], 79)
        self.assertIsNone(tasks["5"]["scores"])

    def test_missing_coverage_or_locked_prices_do_not_fabricate_execution(self):
        for issue in ("absent", "incomplete", "locked"):
            doc = fixture()
            row = doc["rows"][95]
            if issue == "absent":
                del row["action_coverage"]
            elif issue == "incomplete":
                row["action_coverage"]["complete"] = False
            else:
                row.update(open="55", high="55", low="55", close="55")
            with self.subTest(issue=issue):
                tasks = run_bundle(doc)["tasks"]
                self.assertEqual(tasks["opening"]["status"], "offline_scored")
                self.assertIsNone(tasks["3"]["scores"])
                self.assertIsNone(tasks["5"]["scores"])

    def test_dividend_excludes_entry_and_includes_exit(self):
        doc = fixture()
        row = doc["rows"][95]
        event = dict(exchange="TWSE", symbol="2303", source=pilot.ACTIONS, event_id="fixture",
                     effective_date=row["trade_date"], kind="cash_dividend", share_factor="1",
                     cash_per_old_share="1", announced_at=None, revision="synthetic",
                     first_seen_at=row["received_at"], available_at=row["committed_at"])
        row["action_coverage"]["events"].append(event)
        tasks = run_bundle(doc)["tasks"]
        self.assertAlmostEqual(tasks["3"]["scores"]["brier"], 2/28)
        self.assertAlmostEqual(tasks["5"]["scores"]["brier"], 4/26)
        event["symbol"] = "2330"
        self.assertEqual(run_bundle(doc)["status"], "blocked_data")

    def test_provenance_and_calendar_fail_closed(self):
        for alter in (
            lambda d: d.update(symbol="2330"),
            lambda d: d["rows"][3].update(symbol="2330"),
            lambda d: d["rows"][3]["bounds"].update(exchange="TPEX"),
            lambda d: d["rows"][3].update(price_basis="adjusted"),
            lambda d: d["rows"][3].update(open="50.01"),
            lambda d: d["rows"][3].update(volume_shares=True),
            lambda d: d["rows"][3].update(source="vendor"),
            lambda d: d["rows"][3].update(response_sha256="missing"),
            lambda d: d["rows"][3].update(received_at="2025-01-09T10:00:00+08:00"),
            lambda d: d["rows"][3].update(committed_at="2025-01-09T19:00:00"),
            lambda d: d["rows"][3]["action_coverage"].update(source="twse_exright_forecast"),
            lambda d: d["rows"][3]["action_coverage"].update(starts_on="2025-01-08"),
            lambda d: d["calendar"].update(committed_at="2025-01-08T17:00:00+08:00"),
            lambda d: d["calendar"]["sessions"].insert(0, d["calendar"]["sessions"][0]),
            lambda d: d["rows"].pop(2),
            lambda d: d["rows"].__setitem__(2, d["rows"][1]),
        ):
            doc = fixture(12)
            alter(doc)
            with self.subTest(at=alter.__code__.co_firstlineno):
                self.assertEqual(run_bundle(doc)["status"], "blocked_data")

    def test_pin_and_clocks_are_required(self):
        raw = b'{"symbol":"2330","symbol":"2303"}'
        for digest, reason in [(sha(b"other"), "reviewed_bundle_hash_mismatch"),
                               (sha(raw), "duplicate_json_key")]:
            self.assertEqual(pilot.evaluate(raw, reviewed_sha256=digest, as_of=AS_OF)["reason"], reason)
        for as_of in (AS_OF.replace(tzinfo=None), datetime.now(timezone.utc) + timedelta(days=2),
                      datetime(2025, 1, 9, tzinfo=timezone.utc)):
            self.assertEqual(run_bundle(fixture(12), as_of)["status"], "blocked_data")
