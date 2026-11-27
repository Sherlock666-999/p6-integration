from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import Client, override_settings

from market.services import local_ci_evidence as evidence
from ops import run_local_tests as runner


def row(**overrides):
    stamp = evidence.utc_now().isoformat()
    return {
        "schema": 1, "kind": "frontend", "state": "success", "python": "3.12.14",
        "sha": "abc12345", "dirty": True, "started_at": stamp, "updated_at": stamp,
        "counts": dict.fromkeys(evidence.COUNT_FIELDS, 0) | {"passed": 3, "skipped": 1},
    } | overrides


def test_latest_summary_is_atomic_and_exports_only_whitelisted_values(tmp_path):
    run_id = "a" * 32
    evidence.write_record(tmp_path, run_id, row(state="running", raw_log="DO NOT EXPOSE"))
    state = evidence.read_records(tmp_path)
    assert state["state"] == "live"
    assert state["runs"][0]["state"] == "running"
    assert state["runs"][0]["counts"] is None
    evidence.write_record(tmp_path, run_id, row(raw_log="DO NOT EXPOSE"))
    out = evidence.read_records(tmp_path)
    assert len(out["runs"]) == 1
    assert out["runs"][0]["counts"]["passed"] == 3
    assert "DO NOT EXPOSE" not in str(out)
    assert sorted(x.name for x in evidence.directory(tmp_path).iterdir()) == [run_id + ".json"]


def test_invalid_files_and_old_unfinished_records_cannot_report_success(tmp_path):
    old = (evidence.utc_now() - timedelta(hours=2)).isoformat()
    evidence.write_record(tmp_path, "a" * 32, row(state="running", started_at=old, updated_at=old))
    evidence.write_record(tmp_path, "b" * 32, row(python="<img>", counts=None))
    evidence.write_record(tmp_path, "c" * 32, row(counts=dict.fromkeys(evidence.COUNT_FIELDS, 0)))
    (evidence.directory(tmp_path) / ("d" * 32 + ".json")).write_bytes(b"{" * (evidence.MAX_BYTES + 1))
    runs = evidence.read_records(tmp_path)["runs"]
    assert [(r["id"], r["state"]) for r in runs] == [("a" * 32, "unconfirmed")]


def test_evidence_endpoint_works_without_remote_token(tmp_path):
    evidence.write_record(tmp_path, "a" * 32, row())
    with override_settings(BASE_DIR=tmp_path, LOCAL_CI_STATUS_ENABLED=False, LOCAL_CI_STATUS_TOKEN=""):
        result = Client(HTTP_HOST="127.0.0.1:8125").get("/local/ci-status/")
    assert result.json()["state"] == "disabled"
    assert result.json()["local_results"]["runs"][0]["counts"]["skipped"] == 1


def test_recorder_preserves_exit_codes_and_counts_failing_teardown_once():
    r = runner.Results()
    for nodeid, when, passed, skipped, failed in [
        ("a", "call", True, False, False),
        ("a", "teardown", False, False, True),
        ("b", "setup", False, True, False),
        ("c", "call", True, False, False),
    ]:
        r.pytest_runtest_logreport(SimpleNamespace(nodeid=nodeid, when=when, passed=passed, skipped=skipped, failed=failed))
    r.pytest_collectreport(SimpleNamespace(failed=True))
    counts = r.counts()
    assert [counts[k] for k in ("passed", "failed", "skipped", "collection_errors")] == [1, 1, 1, 1]
    assert runner.state_from_exit(1, counts) == "failure"
    assert runner.state_from_exit(2, counts) == "failure"
    assert runner.state_from_exit(2, dict.fromkeys(evidence.COUNT_FIELDS, 0)) == "interrupted"
    assert runner.state_from_exit(5, dict.fromkeys(evidence.COUNT_FIELDS, 0)) == "unavailable"


def test_cli_sets_isolation_before_pytest_and_writes_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "BASE", tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runner, "git_identity", lambda _: ("abc12345", False))

    def invoke(args, plugins):
        assert "FUGLE_API_KEY" in runner.os.environ and not runner.os.environ["FUGLE_API_KEY"]
        assert "PRIVATE_PROVIDER_TOKEN" not in runner.os.environ
        assert runner.os.environ["MYSQL_PORT"] == "65534"
        assert runner.os.environ["PYTHON_DOTENV_DISABLED"] == "1"
        running, = evidence.read_records(tmp_path)["runs"]
        assert running["state"] == "running"
        basetemp = Path(args[args.index("--basetemp") + 1])
        assert basetemp.parent.is_dir() and not basetemp.exists()
        assert args[-1] == "tests/test_local_ci_evidence.py"
        plugins[0].pytest_runtest_logreport(
            SimpleNamespace(nodeid="private_test_name", when="call", passed=True, skipped=False, failed=False)
        )
        return 0

    with patch.dict(runner.os.environ, {"PRIVATE_PROVIDER_TOKEN": "private"}), patch("pytest.main", side_effect=invoke):
        assert runner.main(["--scope", "frontend"]) == 0
    final, = evidence.read_records(tmp_path)["runs"]
    assert final["state"] == "success"
    assert final["counts"]["passed"] == 1
    assert "private_test_name" not in str(final)
