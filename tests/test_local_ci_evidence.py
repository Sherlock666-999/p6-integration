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


def test_javascript_check_records_node_version_and_command_outcomes(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "BASE", tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runner, "git_identity", lambda _: ("abc12345", False))
    calls = []

    def invoke(args, **kwargs):
        assert kwargs["cwd"] == tmp_path
        assert "NODE_OPTIONS" not in runner.os.environ
        pending, = evidence.read_records(tmp_path)["runs"]
        assert pending["kind"] == "javascript" and pending["state"] == "running"
        calls.append(args)
        if args == ["node", "--version"]:
            assert pending["node"] is None
            return SimpleNamespace(stdout="v22.7.0\n", returncode=0)
        assert pending["node"] == "22.7.0"
        # A failed first syntax check must not hide later suite outcomes.
        return SimpleNamespace(returncode=7 if len(calls) == 2 else 0)

    with patch.dict(runner.os.environ, {"NODE_OPTIONS": "never inherit"}), patch.object(
        runner.subprocess, "run", side_effect=invoke,
    ):
        assert runner.main(["--scope", "javascript"]) == 7
    final, = evidence.read_records(tmp_path)["runs"]
    assert calls == [["node", "--version"], *[["node", *args] for args in runner.JS_CHECKS]]
    assert final["state"] == "failure" and final["node"] == "22.7.0"
    assert "python" not in final
    assert final["counts"]["passed"] == 3 and final["counts"]["failed"] == 1


def test_missing_node_never_appears_as_a_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "BASE", tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runner, "git_identity", lambda _: (None, None))
    with patch.dict(runner.os.environ), patch.object(runner.subprocess, "run", side_effect=FileNotFoundError):
        assert runner.main(["--scope", "javascript"]) == 4
    final, = evidence.read_records(tmp_path)["runs"]
    assert final["state"] == "unavailable" and final["node"] is None
    assert final["counts"] is None


def test_javascript_version_is_required_for_completed_pass(tmp_path):
    evidence.write_record(tmp_path, "a" * 32, row(kind="javascript", node=None))
    evidence.write_record(tmp_path, "b" * 32, row(kind="javascript", node="22.7.0"))
    final, = evidence.read_records(tmp_path)["runs"]
    assert final["id"] == "b" * 32 and final["node"] == "22.7.0"


def test_python_results_do_not_claim_start_revision_if_checkout_moves(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "BASE", tmp_path)
    monkeypatch.chdir(tmp_path)
    states = iter([("abc12345", False), ("def67890", False)])
    monkeypatch.setattr(runner, "git_identity", lambda _: next(states))

    def invoke(args, plugins):
        running, = evidence.read_records(tmp_path)["runs"]
        assert running["sha"] == "abc12345"
        plugins[0].pytest_runtest_logreport(
            SimpleNamespace(nodeid="test", when="call", passed=True, skipped=False, failed=False)
        )
        return 0

    with patch.dict(runner.os.environ), patch("pytest.main", side_effect=invoke):
        assert runner.main(["--scope", "frontend"]) == 0
    final, = evidence.read_records(tmp_path)["runs"]
    assert final["state"] == "success" and final["counts"]["passed"] == 1
    assert final["sha"] is None and final["dirty"] is None


def test_javascript_results_do_not_claim_clean_revision_if_worktree_is_edited(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "BASE", tmp_path)
    monkeypatch.chdir(tmp_path)
    states = iter([("abc12345", False), ("abc12345", True)])
    monkeypatch.setattr(runner, "git_identity", lambda _: next(states))
    with patch.dict(runner.os.environ), patch.object(
        runner.subprocess, "run", return_value=SimpleNamespace(stdout="v22.7.0\n", returncode=0)
    ):
        assert runner.main(["--scope", "javascript"]) == 0
    final, = evidence.read_records(tmp_path)["runs"]
    assert final["state"] == "success" and final["counts"]["passed"] == 4
    assert final["sha"] is None and final["dirty"] is None


def test_result_git_identity_withholds_unverified_tags():
    start = {"sha": "abc12345", "dirty": False}
    with patch.object(runner, "git_identity", return_value=("abc12345", False)):
        assert runner.completed_git_identity(None, ("abc12345", False)) == start
    with patch.object(runner, "git_identity", return_value=(None, None)):
        assert runner.completed_git_identity(None, ("abc12345", False)) == {"sha": None, "dirty": None}
    dirty = {"sha": "abc12345", "dirty": True}
    with patch.object(runner, "git_identity", return_value=("abc12345", True)):
        assert runner.completed_git_identity(None, ("abc12345", True)) == dirty


def test_full_git_revision_is_compared_before_display_truncation():
    prefix = "abc12345"
    with patch.object(runner, "git_identity", return_value=(prefix + "d" * 32, False)):
        assert runner.completed_git_identity(None, (prefix + "c" * 32, False)) == {
            "sha": None, "dirty": None,
        }
