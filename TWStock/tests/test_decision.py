"""Regression checks with the bundled observations, no generated market data."""
import unittest
from unittest.mock import patch

from application import create_app
from application.services import daily_context as dc


class Decision(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = create_app().test_client()
        cls.path = '/api/v4/forecasts/2330/'
        cls.data = cls.client.get(cls.path).get_json()
        cls.item = cls.data['daily_comparison']

    def test_snapshot_matches(self):
        record = self.data['forecasts']['opening']
        self.assertEqual(record['target_session'], self.item['target'])
        self.assertEqual(record['forecast']['reference'], self.item['ref'])
        self.assertIsNone(dc.comparison('2303', record))
        self.assertIsNone(dc.comparison('2330', self.data['forecasts']['intraday']))

    def test_summary(self):
        summary = self.client.get(self.path+'?view=summary').get_json()
        self.assertNotIn('daily_comparison', summary)
        self.assertEqual(summary['forecasts'], self.data['forecasts'])
        for h, row in summary['decision_review'].items():
            self.assertFalse(row['news_applied'])
            self.assertEqual(row['action'], 'NO_TRADE')
            self.assertEqual(row['exposure'], 0)
            self.assertEqual(row['mdd'], self.item['analysis']['risk'][h]['sweet']['mdd'])

    def test_corrupt_or_missing_evidence_cannot_change_core(self):
        for kw in [dict(return_value=b'{}'), dict(side_effect=FileNotFoundError)]:
            with patch.object(dc, 'DATA') as data:
                data.read_bytes.configure_mock(**kw)
                r = self.client.get(self.path).get_json()
            self.assertNotIn('decision_review', r)
            self.assertEqual(r['forecasts'], self.data['forecasts'])

    def test_historical_news_reproduction(self):
        for h, expected in [('3', .381432417024259), ('5', .4612111355361367)]:
            evidence = self.item['analysis']['news'][h]
            point = evidence['example']
            self.assertLess(point['through'], point['day'])
            self.assertAlmostEqual(dc.news_replay(point), expected, places=10)
            self.assertNotEqual(point['base'], point['adjusted'])
            self.assertFalse(evidence['active']['joint']['qualified'])
            self.assertFalse(evidence['active']['offset']['qualified'])
            self.assertRaises(ValueError, dc.news_replay, dict(point, through=point['day']))

    def test_horizon_risk_and_coverage(self):
        for h in ('3', '5'):
            v = self.item['analysis']['risk'][h]
            self.assertLessEqual(v['sweet']['fills']*int(h), v['sweet']['days'])
            self.assertEqual(v['fixed']['days'], v['vol']['days'])
            self.assertLess(v['sweet']['stress_sharpe'], v['sweet']['sharpe'])
            self.assertLess(v['sweet']['mdd'], 0)
            self.assertGreaterEqual(v['sweet']['total'], v['sweet']['mdd'])

    def test_event_normalized_replay(self):
        for h in ("3", "5"):
            row = self.item["analysis"]["news"][h]
            model = row["evidence"]
            prior = row["adaptive"]["prior"]
            self.assertEqual(dc.story_adjustment(prior, None, model), prior)
            self.assertEqual(dc.story_adjustment(prior, row["example"]["features"], None), prior)
            self.assertAlmostEqual(row["example"]["weighted"], row["adaptive"]["last"], places=10)
            self.assertLessEqual(abs(row["example"]["weighted"] - prior), .05)
            self.assertLess(row["adaptive"]["brier"], row["active"]["original"]["brier"])
            self.assertLess(row["adaptive"]["original"]["ci"][0], 0)

    def test_fee_screen_and_market_only_quote(self):
        best, choice = dc.research_quote(self.item["sweet"]["ladder"], self.item["stress_ladder"])
        self.assertIsNone(choice)
        self.assertEqual(best["price"], self.item["sweet"]["price"])
        for h in ("3", "5"):
            baseline = self.item["forecast_basis"][h]
            self.assertAlmostEqual(baseline["raw"], self.item["opening"]["h"+h]["p"])
            self.assertEqual(self.item["review"][h]["action"], "NO_TRADE")

    def test_strict_candidate_selection(self):
        q = self.item['sweet']
        self.assertEqual(len(q['ladder']), q['eligible'])
        self.assertEqual(max(q['ladder'], key=lambda row: row['both'])['price'], q['price'])
        self.assertGreaterEqual(q['penetration'], .25)
        self.assertGreaterEqual(q['ess'], 60)
