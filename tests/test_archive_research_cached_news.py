from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command

from market.services.research_news import ResearchNewsStore
from market.services.research_news_features import news_features


NOW = datetime(2026, 11, 19, tzinfo=timezone.utc)
URL = "https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.fixture.en.html"


def test_command_reads_existing_cache_and_atomic_links_without_source_or_database_writes(tmp_path):
    path = tmp_path / "research.sqlite3"
    instrument = SimpleNamespace(exchange="TWSE", symbol="2330", name="台積電")
    yahoo = SimpleNamespace(instrument=instrument, item_key="b"*64, original_url=URL,
        published_at=NOW-timedelta(days=1), first_seen_at=NOW-timedelta(hours=2), fetched_at=NOW-timedelta(hours=1))
    global_article = SimpleNamespace(source_key="ecb", url_sha256="a"*64, original_url=URL, title="公司財報數據",
        source_text="台積電公司公告2026年第三季營收年增20%，依財報顯示客戶需求與出貨成長，以上數字由正式公司公告確認。",
        published_at=NOW-timedelta(days=1), fetched_at=NOW-timedelta(hours=1), event=None)
    base = "market.management.commands.archive_research_cached_news."
    with ExitStack() as stack:
        stack.enter_context(patch(base+"timezone.now", return_value=NOW))
        instruments = stack.enter_context(patch(base+"Instrument.objects"))
        instruments.filter.return_value = [instrument]
        profiles = stack.enter_context(patch(base+"CompanyProfile.objects"))
        profiles.filter.return_value = []
        profiles.all.return_value.values_list.return_value = [("台積電", "台灣積體電路", "TSMC")]
        announcements = stack.enter_context(patch(base+"CompanyAnnouncement.objects"))
        announcements.filter.return_value.order_by.return_value = []
        yahoo_manager = stack.enter_context(patch(base+"YahooStockNewsArticle.objects"))
        yahoo_manager.filter.return_value.select_related.return_value.only.return_value = [yahoo]
        global_manager = stack.enter_context(patch(base+"GlobalNewsArticle.objects"))
        global_manager.filter.return_value.select_related.return_value.defer.return_value.order_by.return_value = [global_article]
        args = dict(archive=path, exchange="TWSE", symbols=["2330"])
        output = StringIO()
        call_command("archive_research_cached_news", **args, stdout=output)
        assert not path.exists()
        assert json.loads(output.getvalue())["events"] == 2
        for inserted in (2, 0):
            output = StringIO()
            call_command("archive_research_cached_news", **args, execute=True, stdout=output)
            assert json.loads(output.getvalue())["inserted"] == inserted
        before = ResearchNewsStore(path).news_as_of(exchange="TWSE", symbol="2330", prediction_at=NOW, resolve_stories=False)
        second_instrument = SimpleNamespace(exchange="TWSE", symbol="2881", name="富邦金")
        instruments.filter.return_value = [instrument, second_instrument]
        output = StringIO()
        call_command("archive_research_cached_news", archive=path, exchange="TWSE", symbols=["2330", "2881"],
                     execute=True, stdout=output)
        assert json.loads(output.getvalue())["inserted"] == 1
        after = ResearchNewsStore(path).news_as_of(exchange="TWSE", symbol="2330", prediction_at=NOW, resolve_stories=False)
        assert after == before  # Batch membership cannot create a new assessment of unchanged stock inputs.
        for manager in (instruments, profiles, announcements, yahoo_manager, global_manager):
            manager.create.assert_not_called()
            manager.update.assert_not_called()
        assert "summary" not in yahoo_manager.filter.return_value.select_related.return_value.only.call_args.args
    result = news_features(ResearchNewsStore(path), exchange="TWSE", symbol="2330", prediction_at=NOW)
    assert result["independent_events"] == 1
    assert result["candidate_story_groups"] == 1
    assert result["source_count"] == 2
    assert result["eligible_events"] == 1
