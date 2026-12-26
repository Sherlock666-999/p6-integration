import datetime as dt
import unittest
from unittest.mock import patch

import numpy as np

from engine import Panel, digest
from sources import TW
from opening_gap import apply_if_ready, estimate, previous_weekday


class PreopenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = Panel("6770", True)
        pred, cls.model = cls.panel.fit(cls.panel.n)
        cls.base = pred(cls.panel.n, True)
        cls.at = dt.datetime.fromisoformat(cls.panel.target + "T08:45:00+08:00")

    def test_missing_receipts_preserve_original(self):
        with patch("opening_gap._overnight_inputs", side_effect=ValueError):
            result, model = apply_if_ready(self.panel, self.base, self.model, self.at)
        self.assertIs(result, self.base)
        self.assertIs(model, self.model)

    def test_only_0845_and_approved_symbol(self):
        self.assertEqual(previous_weekday("2026-12-28"), "2026-12-25")
        with patch("opening_gap._overnight_inputs", side_effect=AssertionError):
            for at in (self.at.replace(hour=20), self.at.replace(minute=44)):
                self.assertIs(apply_if_ready(self.panel, self.base, self.model, at)[0], self.base)
            with patch.object(self.panel, "s", "5347"):
                self.assertIs(apply_if_ready(self.panel, self.base, self.model, self.at)[0], self.base)

    def test_price_only_on_real_training_rows(self):
        # Isolate the transformation from receipt freshness. No publication.
        with patch("opening_gap._overnight_inputs", return_value=None):
            result, model = apply_if_ready(self.panel, self.base, self.model, self.at)
        self.assertEqual(result["opening_version"], "CORE-US-Gap-1")
        for k in ("order", "returns", "input_hash", "trained_through", "feature_day"):
            self.assertEqual(result[k], self.base[k])
        self.assertEqual(digest(self.model), self.base["model_hash"])
        self.assertEqual(digest(model), result["model_hash"])
        self.assertNotEqual(result["model_hash"], self.base["model_hash"])
        self.assertTrue(np.isfinite(result["predicted_open"]))
        self.assertLessEqual(result["opening_price_quantiles"]["p10"], result["opening_price_quantiles"]["p90"])
