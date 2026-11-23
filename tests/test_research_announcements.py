from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from io import StringIO
import json

from django.core.management import call_command

from market.services.research_announcements import announcement_observation
from market.management.commands import archive_research_announcements as command


NOW = datetime(2026, 11, 19, 13, tzinfo=timezone.utc)


def announcement(body=None, title="公司營運公告"):
    return SimpleNamespace(
        exchange="TWSE", symbol="2330", event_key="official-event",
        source_url="https://mopsfin.twse.com.tw/opendata/t187ap04_L.csv",
        published_at=NOW-timedelta(days=1), title=title,
        description=body or "本公司公告2026年10月營收年增20%，主要產品出貨增加，相關數字已經公司確認並依規定揭露。",
    )


def test_existing_rules_grade_official_fact_and_title_framing_does_not_change_direction():
    results = [announcement_observation(announcement(title=title), observed_at=NOW, version="fixture")
               for title in ("公司營運公告", "驚天利多！", "真的大爆發？")]
    assert {row.evidence_level for row in results} == {"strong"}
    assert len({row.baseline_score for row in results}) == 1
    assert results[0].baseline_score is not None
    assert len({row.revision for row in results}) == 1


def test_denial_removes_direction_and_archive_contains_no_article_text():
    item = announcement_observation(
        announcement("本公司否認外界所稱已取得訂單的傳聞，該消息並非事實，特此澄清。"),
        observed_at=NOW, version="fixture",
    )
    assert item.claim_status == "denied"
    assert item.baseline_score is None
    assert "傳聞" not in json.dumps(item.metadata(), ensure_ascii=False)


def test_real_command_path_archives_and_retries_cached_metadata(tmp_path, monkeypatch):
    class Query:
        def order_by(self, *args):
            return [announcement()]
    monkeypatch.setattr(command.CompanyAnnouncement.objects, "filter", lambda **kwargs: Query())
    monkeypatch.setattr(command.timezone, "now", lambda: NOW)
    path = tmp_path / "research.sqlite3"
    for execute, expected in ((False, 0), (True, 1), (True, 0)):
        output = StringIO()
        call_command("archive_research_announcements", archive=path, exchange="TWSE",
                     symbols=["2330"], execute=execute, stdout=output)
        assert json.loads(output.getvalue())["inserted"] == expected
        if not execute:
            assert not path.exists()
