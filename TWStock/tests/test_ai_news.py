import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from application import create_app
from ai_news.config import now
from ai_news.news_sources import PublicationMeta, canonical, select_sources
from ai_news.openai_client import Blocked, call
from ai_news.repository import Ledger
from ai_news.scheduler import scheduled_slot


class IntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.ledger = Ledger(Path(self.folder.name) / "ledger.sqlite3")

    def test_atomic_job_and_budget(self):
        with ThreadPoolExecutor(5) as pool:
            results = list(pool.map(lambda slot: self.ledger.claim(str(slot), "manual"), range(5)))
        self.assertEqual(results.count(True), 1)
        number, error = self.ledger.reserve("manual", "gpt-5.4", 1_400_000)
        self.assertIsNone(error)
        self.ledger.settle(number, "TIMEOUT")
        self.assertEqual(self.ledger.usage()["unconfirmed_reservations_usd"], 1.4)
        self.assertEqual(self.ledger.reserve("manual", "gpt-5.4", 360_000)[1], "BUDGET_EXHAUSTED")

    def test_provider_timeout_keeps_reservation(self):
        def fail(**_):
            raise TimeoutError("private exception content")
        client = SimpleNamespace(responses=SimpleNamespace(create=fail))
        with self.assertRaisesRegex(Blocked, "^API_ERROR$"):
            call(self.ledger, client, "manual", "gpt-5.4", "data", "rules", 200)
        self.assertGreater(self.ledger.usage()["unconfirmed_reservations_usd"], 0)

    def test_receipt_reconciles_actual_usage(self):
        response = SimpleNamespace(status="completed", output_text="fixture", output=[],
            model="gpt-5.4-test", _request_id="req_fixture",
            usage=SimpleNamespace(input_tokens=100, output_tokens=40,
                                  input_tokens_details=SimpleNamespace(cached_tokens=0)))
        client = SimpleNamespace(responses=SimpleNamespace(create=lambda **_: response))
        _, usage = call(self.ledger, client, "daily", "gpt-5.4", "data", "rules", 200)
        self.assertEqual(usage["request_id"], "req_fixture")
        self.assertEqual(usage["estimated_usd"], .000935)
        self.assertEqual(self.ledger.usage()["unconfirmed_reservations_usd"], 0)

    def test_source_filter_and_dedup(self):
        self.assertIsNone(canonical("https://sec.gov.attacker.invalid/test"))
        self.assertIsNone(canonical("https://user@sec.gov/test"))
        url = canonical("https://www.sec.gov/test?utm_source=x")
        self.assertEqual(url, "https://www.sec.gov/test")
        row = dict(title="Official release", provider="SEC", fact="fixture", identity="one",
                   published_at=None, url=url)
        selected, excluded = select_sources([row, dict(row, identity="two")], now())
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["freshness"], "unknown")
        self.assertEqual(excluded[0]["reason"], "duplicate")
        parser = PublicationMeta()
        parser.feed('<meta property="article:published_time" content="2026-12-25T08:30:00+08:00">')
        self.assertEqual(len(parser.dates), 1)

    def test_read_only_and_refresh_security(self):
        client = create_app().test_client()
        with patch("application.routes.ai_news.ledger", return_value=self.ledger), patch(
                "application.routes.ai_news.credentials", return_value=("", "")):
            self.assertEqual(client.get("/api/v1/ai-news/status/").json["status"], "NO_API_KEY")
            self.assertIsNone(client.get("/api/v1/ai-news/latest/").json["report"])
            self.assertEqual(client.get("/api/v1/ai-news/history/").json["reports"], [])
            self.assertFalse(self.ledger.path.exists())
            self.assertEqual(client.post("/api/v1/ai-news/refresh/").status_code, 403)
            allowed = {"Origin": "http://localhost", "Sec-Fetch-Site": "same-origin",
                       "X-TWStock-Refresh": "1"}
            self.assertEqual(client.post("/api/v1/ai-news/refresh/", headers=allowed).status_code, 409)

    def test_slot_does_not_backfill(self):
        at = now()
        self.assertEqual(scheduled_slot(at.replace(hour=20, minute=15)), "20:15")
        self.assertIsNone(scheduled_slot(at.replace(hour=20, minute=16)))

    def test_report_survives_new_repository_instance(self):
        report = dict(report_id="report1", generated_at=now().isoformat(), kind="deep")
        self.assertTrue(self.ledger.save(report, "hash1"))
        self.assertFalse(self.ledger.save(dict(report, report_id="report2"), "hash1"))
        self.assertEqual(Ledger(self.ledger.path).reports(1, kind="deep"), [report])
    def test_status_recovers_after_key_added(self):
        self.ledger.claim("old", "manual")
        self.ledger.finish("old", "NO_API_KEY")
        client = create_app().test_client()
        with patch("application.routes.ai_news.ledger", return_value=self.ledger), patch("application.routes.ai_news.credentials", return_value=("fixture", "")), patch("application.routes.ai_news.CREDIT_END", "9999-12-31"):
            self.assertEqual(client.get("/api/v1/ai-news/status/").json["status"], "INSUFFICIENT_DATA")
