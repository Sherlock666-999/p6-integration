"""Contract tests against the saved market forecast and the separate CORE archive."""
from copy import deepcopy
from datetime import datetime, timedelta
import json
import unittest
from unittest.mock import patch

from application import create_app
from application.services import opening


class OpeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = create_app().test_client()
        cls.url = "/api/v4/forecasts/2330/"
        cls.data = cls.client.get(cls.url).get_json()
        cls.latest = cls.data["forecasts"]["opening"]
        cls.saved = cls.data["history"][0]
        cls.terms = json.loads(opening.DATA.read_bytes())
        cls.issued = datetime.fromisoformat(cls.terms["generated_at"])

    def test_primary_matches_frozen_model(self):
        forecast = self.latest["forecast"]
        model = self.data["daily_comparison"]["opening"]
        self.assertEqual(self.latest["model_version"], opening.VERSION)
        self.assertEqual(self.latest["generated_at"], self.terms["generated_at"])
        self.assertAlmostEqual(forecast["predicted_open"], model["price"], places=9)
        self.assertAlmostEqual(forecast["predicted_gap"], model["gap"], places=12)
        for key, value in zip(["p10", "p90"], model["interval"]):
            self.assertAlmostEqual(forecast["opening_price_quantiles"][key], value, places=9)
        self.assertEqual(forecast["nearest_tick"], model["tick"])
        self.assertNotIn("p50", forecast["opening_price_quantiles"])
        self.assertNotIn("opening_direction", forecast)
        self.assertFalse(self.data["opening_context"]["forward_verified"])

    def test_source_and_terms_preserved(self):
        self.assertEqual(self.saved["forecast"]["predicted_open"], 2195)
        self.assertEqual(self.saved["forecast_id"], self.latest["source_forecast_id"])
        self.assertNotEqual(self.saved["forecast_id"], self.latest["forecast_id"])
        self.assertEqual(self.saved["forecast"]["returns"], self.latest["forecast"]["returns"])
        self.assertEqual(self.latest["forecast"]["returns_model"], self.saved["model_version"])
        self.assertIn(self.data["forecasts"]["intraday"], self.data["history"])
        self.assertFalse(self.data["opening_context"]["news_applied"])

    def test_stale_and_mismatched_records(self):
        for record in self.data["history"][1:]:
            self.assertIs(opening.current(record), record)
        for key in ("symbol", "target_session", "data_cutoff", "market"):
            record = dict(self.saved, **{key: None})
            self.assertIs(opening.current(record), record)
        record = deepcopy(self.saved)
        record["forecast"]["reference"] = None
        self.assertIs(opening.current(record), record)

    def test_no_access_before_completion(self):
        with self.assertRaises(ValueError):
            opening.project(self.saved, self.terms, self.issued - timedelta(microseconds=1))
        for key in ("training_end", "us_through"):
            with self.assertRaises(ValueError):
                opening.project(self.saved, dict(self.terms, **{key: self.terms["target"]}), self.issued)

    def test_damaged_file_falls_back_for_both_views(self):
        for kwargs in (dict(return_value=b"{}"), dict(side_effect=FileNotFoundError)):
            with patch.object(opening, "DATA") as snapshot:
                snapshot.read_bytes.configure_mock(**kwargs)
                for suffix in ("", "?view=summary"):
                    result = self.client.get(self.url + suffix).get_json()
                    self.assertEqual(result["forecasts"]["opening"], self.saved)
                    self.assertEqual(result["history"], self.data["history"])
                    self.assertEqual(result["forecasts"]["intraday"], self.data["forecasts"]["intraday"])
                    self.assertNotIn("source", result["opening_context"])
