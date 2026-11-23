import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from io import StringIO
from zoneinfo import ZoneInfo

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from market.services.research_price_store import PriceObservation, ResearchPriceStore


START = datetime(2026, 11, 19, 10, 29, tzinfo=ZoneInfo("Asia/Taipei"))
END = START + timedelta(minutes=1)
SEEN = END + timedelta(seconds=2)


@pytest.fixture
def archive(tmp_path):
    store = ResearchPriceStore(tmp_path / "research.sqlite3")
    store.initialize()
    return store


def bar(**changes):
    return replace(PriceObservation(
        "TWSE", "0050", "1m", "fixture", START, END, SEEN, SEEN, "r1",
        Decimal("100"), Decimal("102"), Decimal("99"), Decimal("101"), 400,
    ), **changes)


def read(archive, cutoff):
    return archive.as_of(
        exchange="TWSE", symbol="0050", timeframe="1m", source="fixture",
        start_at=START, prediction_at=cutoff,
    )


def test_archive_excludes_unseen_bars_and_preserves_visible_revisions(archive):
    revision_time = SEEN + timedelta(minutes=4)
    archive.append([
        bar(),
        bar(revision="r2", close=Decimal("100.50"),
            first_seen_at=revision_time, available_at=revision_time),
        bar(revision="unknown", available_at=None),
        bar(source="other"),
        bar(exchange="TPEX"),
        bar(symbol="50"),
    ])
    assert read(archive, END) == []
    first, = read(archive, SEEN)
    assert first.revision == "r1"
    assert first.symbol == "0050"
    assert first.available_at == SEEN.astimezone(timezone.utc)
    revised, = read(archive, revision_time)
    assert revised.revision == "r2"
    assert revised.close == Decimal("100.50")


def test_retries_preserve_first_observation_and_conflict_rolls_back_batch(archive):
    assert archive.append([bar()]) == 1
    later = SEEN + timedelta(hours=1)
    assert archive.append([bar(first_seen_at=later, available_at=later)]) == 0
    assert read(archive, SEEN)[0].first_seen_at == SEEN
    with pytest.raises(ValueError, match="conflicts"):
        archive.append([
            bar(revision="r2", first_seen_at=later, available_at=later),
            bar(close=Decimal("102")),
        ])
    assert read(archive, later)[0].revision == "r1"


@pytest.mark.parametrize("changes", [
    {"bar_start_at": START.replace(tzinfo=None)},
    {"bar_end_at": END + timedelta(seconds=1)},
    {"first_seen_at": START},
    {"available_at": END},
    {"open": 100.0},
    {"close": Decimal("NaN")},
    {"low": Decimal("102")},
    {"volume_shares": True},
    {"volume_shares": -1},
])
def test_invalid_observations_never_reach_archive(archive, changes):
    with pytest.raises(ValueError):
        archive.append([bar(), bar(**changes)])
    assert read(archive, SEEN) == []


def test_reading_uninitialized_archive_does_not_create_database(tmp_path):
    path = tmp_path / "missing.sqlite3"
    with pytest.raises(sqlite3.OperationalError, match="unable to open database"):
        read(ResearchPriceStore(path), SEEN)
    assert not path.exists()


def test_coverage_command_distinguishes_bars_from_revisions(archive):
    output = StringIO()
    call_command("audit_research_coverage", archive=archive.path, stdout=output)
    assert json.loads(output.getvalue())["status"] == "empty"
    archive.append([bar(), bar(revision="unknown", available_at=None)])
    output = StringIO()
    call_command("audit_research_coverage", archive=archive.path, stdout=output)
    series, = json.loads(output.getvalue())["series"]
    assert series["symbol"] == "0050"
    assert series["revisions"] == 2
    assert series["observed_bars"] == series["replayable_bars"] == 1
    assert series["unknown_availability_revisions"] == 1


def test_coverage_command_fails_without_creating_an_archive(tmp_path):
    path = tmp_path / "absent.sqlite3"
    with pytest.raises(CommandError, match="missing or unreadable"):
        call_command("audit_research_coverage", archive=path)
    assert not path.exists()


def test_cursor_and_price_batch_resume_together_after_failure(archive):
    job = "TWSE/0050/1m/fixture"
    assert archive.checkpoint(job) is None
    archive.append([bar()], job_key=job, checkpoint="batch-1")
    assert archive.checkpoint(job) == "batch-1"
    with pytest.raises(ValueError, match="conflicts"):
        archive.append([bar(close=Decimal("102"))], job_key=job,
                       expected_checkpoint="batch-1", checkpoint="batch-2")
    assert archive.checkpoint(job) == "batch-1"
    archive.append([bar()], job_key=job,
                   expected_checkpoint="batch-1", checkpoint="batch-2")
    assert archive.checkpoint(job) == "batch-2"
    assert archive.coverage()[0]["revisions"] == 1
    output = StringIO()
    call_command("research_job_status", archive=archive.path, stdout=output)
    assert json.loads(output.getvalue())["jobs"] == [
        {"job_key": job, "checkpoint": "batch-2", "committed_batches": 2},
    ]
    with pytest.raises(ValueError, match="changed"):
        archive.append([bar(revision="stale")], job_key=job,
                       expected_checkpoint="batch-1", checkpoint="batch-3")
    assert archive.coverage()[0]["revisions"] == 1


def test_two_workers_cannot_commit_the_same_checkpoint(archive):
    barrier = Barrier(2)

    def worker(revision):
        barrier.wait(timeout=5)
        try:
            archive.append([bar(revision=revision)], job_key="shared", checkpoint=revision)
        except ValueError as error:
            assert "checkpoint changed" in str(error)
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(worker, ("worker-a", "worker-b")))
    assert sorted(outcomes) == [False, True]
    assert archive.coverage()[0]["revisions"] == 1
    assert archive.checkpoint("shared") in {"worker-a", "worker-b"}


def test_expired_lease_fences_old_worker_and_release_cannot_unlock_new_owner(archive):
    first = archive.claim_job("job", now=SEEN, seconds=1)
    assert first
    assert archive.claim_job("job", now=SEEN) is None
    later = SEEN + timedelta(seconds=2)
    second = archive.claim_job("job", now=later)
    assert second and second != first
    archive.release_job("job", first)
    assert archive.claim_job("job", now=later) is None
    with pytest.raises(ValueError, match="lease expired or changed"):
        archive.append([bar()], job_key="job", checkpoint="1", lease_token=first, now=later)
    assert archive.coverage() == []
    archive.append([bar()], job_key="job", checkpoint="1", lease_token=second, now=later)
    archive.release_job("job", second)
    assert archive.claim_job("job", now=later)


def test_missing_run_rolls_back_prices_and_checkpoint_together(archive):
    with pytest.raises(ValueError, match="run is missing"):
        archive.append([bar()], job_key="job", checkpoint="1", now=SEEN,
                       run_id="missing", run_result={})
    assert archive.coverage() == []
    assert archive.checkpoint("job") is None


def test_reclaim_marks_old_running_run_interrupted_without_moving_cursor(archive):
    token = archive.claim_job("job", now=SEEN, seconds=1)
    run_id = archive.start_run("job", {"source": "fixture"}, now=SEEN, lease_token=token)
    assert archive.claim_job("job", now=SEEN) is None
    assert archive.runs()[0]["status"] == "running"
    later = SEEN + timedelta(seconds=2)
    replacement = archive.claim_job("job", now=later)
    saved, = archive.runs()
    assert saved["run_id"] == run_id
    assert saved["status"] == "interrupted"
    assert saved["result"]["error_code"] == "LEASE_RECLAIMED"
    assert archive.checkpoint("job") is None
    with pytest.raises(ValueError, match="lease expired"):
        archive.start_run("job", {}, now=later, lease_token=token)
    archive.start_run("job", {}, now=later, lease_token=replacement)
    assert len(archive.runs()) == 2


def test_overlapping_batches_cannot_commit_against_a_stale_price_version(archive):
    archive.append([bar()], expected_revisions=[None])
    archive.append([bar(revision="r2")], expected_revisions=["r1"])
    with pytest.raises(ValueError, match="Price revision changed"):
        archive.append([bar(revision="r3")], expected_revisions=["r1"])
    assert archive.coverage()[0]["revisions"] == 2


def test_failure_while_streaming_rolls_back_data_and_cursor(archive):
    def interrupted():
        yield bar()
        raise RuntimeError("source interrupted")

    with pytest.raises(RuntimeError, match="source interrupted"):
        archive.append(interrupted(), job_key="interrupted", checkpoint="page-1")
    assert archive.checkpoint("interrupted") is None
    assert archive.coverage() == []


@pytest.mark.parametrize("options", [
    {"checkpoint": "orphan"},
    {"job_key": "", "checkpoint": "page-1"},
    {"job_key": "job"},
    {"job_key": "job", "expected_checkpoint": "same", "checkpoint": "same"},
])
def test_invalid_cursor_options_cannot_save_a_batch(archive, options):
    with pytest.raises(ValueError):
        archive.append([bar()], **options)
    assert archive.coverage() == []
