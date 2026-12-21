"""Replay the published historical examples. No synthetic forecasts or network calls."""
from datetime import datetime
import json
import unittest
from unittest.mock import patch

from application import create_app
from application.services import quant_review as qr


class QuantReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = create_app().test_client()
        cls.url = "/api/v4/forecasts/2330/"
        cls.result = cls.client.get(cls.url).get_json()
        cls.study = cls.result["daily_comparison"]
        cls.report = cls.study["quant"]

    def test_replay_all_groups(self):
        frozen = json.loads(qr.FROZEN.read_bytes())
        self.assertEqual(set(self.report["groups"]), {s+"/H"+h for s in qr.SLOTS for h in "35"})
        for key, row in self.report["groups"].items():
            event = frozen["groups"][key]["example"]
            self.assertLess(event["train_until"], event["cutoff"][:10])
            self.assertLessEqual(event["cutoff"][:10], event["session"])
            self.assertAlmostEqual(row["example"]["adjusted"], event["candidate"], places=11)
            self.assertNotEqual(row["example"]["adjusted"], row["example"]["prior"])
            for f in row["folds"]:
                if f["qualified"]:
                    self.assertGreaterEqual(f["training"], 60)
                    self.assertGreaterEqual(f["test"], 30)
                    self.assertGreaterEqual(f["news"], 10)
                    self.assertGreaterEqual(f["stories"], 6)

    def test_reject_lookahead(self):
        example = json.loads(qr.FROZEN.read_bytes())["groups"]["evening/H3"]["example"]
        example["train_until"] = example["session"]
        with self.assertRaises(ValueError):
            qr.replay({"example": example})
        if "at_close" in self.report:
            close = self.report["at_close"]
            for row in close["manual"].values():
                self.assertLess(row["released"], row["received"])
                self.assertLess(row["received"], close["cutoff"])
                self.assertTrue(row["stale"])
        self.assertLessEqual(datetime.fromisoformat(self.report["sources"]["checked"]),
                             datetime.fromisoformat(self.report["as_of"]))

    def test_weak_result_is_not_promoted(self):
        row = self.report["groups"]["evening/H3"]
        self.assertGreater(row["scores"]["A"]["brier"], row["scores"]["N"]["brier"])
        self.assertLess(row["bounds"]["newsA"]["refit_low"], 0)
        self.assertEqual(self.report["total_passed"], 0)
        self.assertFalse(qr.evaluate_evidence(row))
        for group in self.report["groups"].values():
            self.assertEqual(set(group["delay_deltas"]), {"0", "5", "15", "30"})
            self.assertAlmostEqual(group["delay_deltas"]["0"], group["bounds"]["newsA"]["delta"])
            for key in ("news", "all"):
                score = group["scores" if key == "news" else "all"]
                for base in "AB":
                    self.assertAlmostEqual(group["bounds"][key+base]["delta"],
                                           score[base]["brier"]-score["N"]["brier"], places=10)

    def test_failure_preserves_original(self):
        for kw in [dict(return_value=b""), dict(side_effect=OSError)]:
            with patch.object(qr, "FROZEN") as source:
                source.read_bytes.configure_mock(**kw)
                data = self.client.get(self.url).get_json()
            self.assertEqual(data["forecasts"], self.result["forecasts"])
            self.assertEqual(data["decision_review"], self.result["decision_review"])
            self.assertNotIn("quant", data["daily_comparison"])
            self.assertEqual(data["news_status"]["3"]["mode"], "fallback")

    def test_same_scope_and_summary(self):
        summary = self.client.get(self.url+"?view=summary").get_json()
        records = summary["history"]
        self.assertEqual(len(records), 7)
        self.assertTrue(records[0]["generated_at"].startswith("2026-12-21T20:00:01"))
        self.assertTrue(records[1]["generated_at"].startswith("2026-12-21T16:05:58"))
        self.assertNotEqual(records[0]["forecast_id"], records[1]["forecast_id"])
        self.assertEqual(records[0]["forecast"]["returns"], records[1]["forecast"]["returns"])
        snapshot = self.report["at_close"]
        self.assertLess(self.study["market"]["volume_received"], snapshot["cutoff"])
        self.assertEqual(snapshot["completed"], self.study["generated_at"])
        self.assertEqual(snapshot["opening"], self.study["opening"]["price"])
        self.assertEqual(snapshot["candidate"], self.study["sweet"]["price"])
        self.assertEqual(snapshot["qualified_after_cost"], 0)
        self.assertFalse(snapshot["active"])
        self.assertEqual(summary["forecasts"], self.result["forecasts"])
        self.assertNotIn("daily_comparison", summary)
        self.assertIsNone(qr.read_report("2303", summary["forecasts"]["opening"]))
        for h in ("3", "5"):
            self.assertFalse(summary["news_status"][h]["applied"])
            self.assertEqual(summary["news_status"][h]["reason"], "insufficient_increment")

    def test_benchmark_includes_cash_days(self):
        for h, r in self.report["risk"].items():
            self.assertAlmostEqual(r["open_sharpe"], self.study["analysis"]["risk"][h]["open"]["sharpe"])
            self.assertEqual(r["positive"], sum(v > 0 for v in r["folds"]))
            self.assertLessEqual(r["fills"], r["orders"])
            self.assertLess(r["exclude5"], 0)
            self.assertFalse(r["eligible"])
            self.assertAlmostEqual(r["gross"]-r["cost"], r["total"])
            self.assertEqual(len(r["lag_sharpe"]), int(h))
            self.assertEqual([v["offset"] for v in r["phase"]], list(range(int(h))))
            self.assertEqual(sum(v["opportunities"] for v in r["phase"]),
                             self.study["metrics"]["p"+h]["new"]["n"])
            self.assertEqual(self.study["metrics"]["limit"+h]["new"]["n"],
                             self.study["metrics"]["p5"]["new"]["n"])
            for phase in r["phase"]:
                self.assertEqual(phase["open"]["n"], phase["opportunities"])
                self.assertEqual(phase["open"]["days"], phase["rule"]["days"])
            self.assertAlmostEqual(r["lag_sharpe"][0], r["sharpe"])
        five = self.report["risk"]["5"]
        self.assertGreater(five["sharpe"], 0)
        self.assertLess(five["sharpe"], five["open_sharpe"])
