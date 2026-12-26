import tempfile
from datetime import timedelta
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from application import create_app
from ai_news.config import now
from ai_news.news_sources import PublicationMeta, canonical, search_sources, select_sources
from ai_news.openai_client import Blocked, call
from ai_news.repository import MAX_REQUESTS, Ledger
from ai_news.scheduler import scheduled_slot
from ai_news.schemas import ANALYSIS, validate_analysis


class IntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.ledger = Ledger(Path(self.folder.name) / "ledger.sqlite3")

    def signed_in_client(self):
        app = create_app()
        client = app.test_client()
        if app.config.get("WORKSPACE_USER"):
            with client.session_transaction() as session:
                session["workspace_user"] = app.config["WORKSPACE_USER"]
        return client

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
        client = self.signed_in_client()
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

    def test_manual_cooldown_survives_newer_scheduled_job(self):
        at = now().replace(hour=10, minute=0, second=0, microsecond=0)
        with patch("ai_news.repository.now", return_value=at):
            self.assertTrue(self.ledger.claim("manual", "manual"))
            self.assertEqual(self.ledger.manual_availability(at), ("UPDATING", None))
            self.ledger.finish("manual", "READY")
        with patch("ai_news.repository.now", return_value=at + timedelta(minutes=2)):
            self.assertTrue(self.ledger.claim("scheduled", "daily"))
            self.ledger.finish("scheduled", "READY")
        client = self.signed_in_client()
        allowed = {"Origin": "http://localhost", "Sec-Fetch-Site": "same-origin",
                   "X-TWStock-Refresh": "1"}
        with patch("application.routes.ai_news.ledger", return_value=self.ledger), patch(
                "application.routes.ai_news.credentials", return_value=("fixture", "")), patch(
                "application.routes.ai_news.now", return_value=at + timedelta(minutes=5)), patch(
                "application.routes.ai_news.CREDIT_END", "9999-12-31"), patch(
                "application.routes.ai_news.subprocess.Popen") as start:
            status = client.get("/api/v1/ai-news/status/").json
            self.assertEqual(status["manual_refresh"], {
                "state": "COOLDOWN", "available_at": (at + timedelta(minutes=30)).isoformat()})
            self.assertNotEqual(status["next_slot"], status["manual_refresh"]["available_at"])
            result = client.post("/api/v1/ai-news/refresh/", headers=allowed)
            self.assertEqual(result.status_code, 429)
            self.assertEqual(result.json["manual_refresh"], status["manual_refresh"])
            start.assert_not_called()
        self.assertEqual(self.ledger.manual_availability(at + timedelta(minutes=30)), ("AVAILABLE", None))

    def test_daily_request_limit_resets_at_taipei_midnight(self):
        at = now()
        with patch("ai_news.repository.now", return_value=at):
            for _ in range(MAX_REQUESTS):
                self.assertIsNone(self.ledger.reserve("daily", "gpt-5.4", 1)[1])
        midnight = (at + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        self.assertEqual(self.ledger.manual_availability(at), ("DAILY_LIMIT", midnight))
        self.assertEqual(self.ledger.manual_availability(midnight), ("AVAILABLE", None))

    def test_report_survives_new_repository_instance(self):
        report = dict(report_id="report1", generated_at=now().isoformat(), kind="deep")
        self.assertTrue(self.ledger.save(report, "hash1"))
        self.assertFalse(self.ledger.save(dict(report, report_id="report2"), "hash1"))
        self.assertEqual(Ledger(self.ledger.path).reports(1, kind="deep"), [report])
    def test_status_recovers_after_key_added(self):
        self.ledger.claim("old", "manual")
        self.ledger.finish("old", "NO_API_KEY")
        client = self.signed_in_client()
        with patch("application.routes.ai_news.ledger", return_value=self.ledger), patch("application.routes.ai_news.credentials", return_value=("fixture", "")), patch("application.routes.ai_news.CREDIT_END", "9999-12-31"):
            self.assertEqual(client.get("/api/v1/ai-news/status/").json["status"], "INSUFFICIENT_DATA")

    def test_hosted_search_is_live_and_not_domain_restricted(self):
        response = SimpleNamespace(status="completed", output_text="fixture", output=[],
                                   model="gpt-5.4", usage=None)
        client = SimpleNamespace(responses=SimpleNamespace(create=unittest.mock.Mock(return_value=response)))
        call(self.ledger, client, "manual", "gpt-5.4", "data", "rules", 4300, search=True)
        kwargs = client.responses.create.call_args.kwargs
        self.assertEqual(kwargs["tool_choice"], "required")
        self.assertGreater(kwargs["max_tool_calls"], 4)
        self.assertEqual(kwargs["tools"], [
            dict(type="web_search", external_web_access=True, search_context_size="high")])

    def test_media_citations_and_time_tiers(self):
        at = now()
        text = "公開市場報導 [引文]"
        cited = SimpleNamespace(type="url_citation", url="https://money.udn.com/news/one?utm_source=test",
                                title="公開報導", start_index=text.index("["), end_index=len(text))
        part = SimpleNamespace(text=text, annotations=[cited])
        response = SimpleNamespace(output=[SimpleNamespace(content=[part])])
        row, = search_sources(response, at)
        self.assertEqual(row["url"], "https://money.udn.com/news/one")
        self.assertEqual(row["fact"], "公開市場報導")
        self.assertIsNone(canonical("https://127.0.0.1/private"))
        self.assertIsNone(canonical("https://[::1]/private"))
        self.assertIsNone(canonical("https://localhost/private"))
        rows = [row]
        for age in (1, 36, 96, 240, 750):
            url = f"https://www.reuters.com/markets/{age}/"
            rows.append(dict(row, url=url, identity=url, title=str(age), provider="www.reuters.com",
                             published_at=(at - timedelta(hours=age)).isoformat()))
        selected, excluded = select_sources(rows, at)
        self.assertEqual([s["freshness"] for s in selected], ["unknown", "24h", "72h", "7d", "30d"])
        self.assertEqual(excluded[0]["reason"], "outside_publication_window")

    def test_unknown_source_time_can_support_low_confidence_with_real_reference(self):
        def blank(schema):
            if schema["type"] == "object":
                return {key: blank(prop) for key, prop in schema["properties"].items()}
            if schema["type"] == "array":
                return []
            return schema.get("enum", [""])[0]
        data = blank(ANALYSIS)
        signal = dict(direction="偏多", confidence="高", reason="有條件偏多，發布時間未核實", source_ids=["S1"])
        for key in ("global_sentiment", "us_sentiment", "taiwan_sentiment", "semiconductor_sentiment"):
            data[key] = dict(signal)
        for symbol, row in data["stock_analysis"].items():
            row["sentiment"] = dict(signal, reason=f"{symbol}間接影響")
        data["market_summary"] = dict(text="有條件偏多", source_ids=["S1"])
        data["key_events"] = [dict(title="市場事件", summary="市場因素", direction="偏多",
            scope="美國", stocks=[], source_ids=["S1"], evidence_strength="弱",
            classification="REPORTED_EXPECTATION", event_key="市場因素")]
        sources = [dict(id="S1", provider="www.reuters.com", published_at=None, freshness="unknown")]
        validate_analysis(data, sources, now())
        self.assertEqual(data["us_sentiment"]["sentiment_index"], 70)
        self.assertEqual(data["us_sentiment"]["confidence"], "低")
        self.assertIsNone(data["key_events"][0]["published_at"])
        bad = blank(ANALYSIS)
        for key in ("global_sentiment", "us_sentiment", "taiwan_sentiment", "semiconductor_sentiment"):
            bad[key] = dict(signal)
        bad["us_sentiment"] = dict(signal, source_ids=["fake"])
        with self.assertRaisesRegex(ValueError, "invalid source references|missing sentiment evidence"):
            validate_analysis(bad, sources, now())
