import json
from hashlib import sha256
from unittest.mock import patch
from urllib.error import URLError

import pytest
from django.conf import settings
from django.test import Client, override_settings

from market.services import ci_status

ROW = {
    "id": 45851031097,
    "name": "PR read-only quality gate",
    "head_branch": "main",
    "head_sha": "a" * 40,
    "status": "completed",
    "conclusion": "success",
    "updated_at": "2026-11-26T15:48:52Z",
    "html_url": "https://example.net/never-follow-this",
}


@pytest.mark.parametrize(("status", "conclusion", "expected"), [
    ("completed", "success", "success"),
    ("completed", "failure", "failure"),
    ("completed", "timed_out", "failure"),
    ("completed", "skipped", "skipped"),
    ("completed", "cancelled", "cancelled"),
    ("completed", None, "unknown"),
    ("in_progress", None, "running"),
    ("queued", None, "queued"),
    ("future_status", None, "unknown"),
])
def test_run_status_is_not_inferred_from_an_unfinished_run(status, conclusion, expected):
    row = {**ROW, "status": status, "conclusion": conclusion}
    with patch.object(ci_status, "build_opener") as opener:
        opener.return_value.open.return_value.__enter__.return_value.read.return_value = (
            json.dumps({"workflow_runs": [row]}).encode()
        )
        (run,) = ci_status.read_runs("test-secret")
        request = opener.return_value.open.call_args.args[0]
        assert request.full_url == ci_status.API_URL
        assert request.get_header("Authorization") == "Bearer test-secret"
        assert opener.return_value.open.call_args.kwargs == {"timeout": 3}
        assert run == {
            "id": "45851031097", "branch": "main", "workflow": ROW["name"],
            "sha": "aaaaaaaa", "state": expected, "updated_at": "2026-11-26T15:48:52+00:00",
        }


def test_malformed_payload_fails_without_becoming_a_successful_empty_snapshot():
    with patch.object(ci_status, "build_opener") as opener:
        opener.return_value.open.return_value.__enter__.return_value.read.return_value = (
            b'{"workflow_runs":[{"id":true}]}'
        )
        with pytest.raises(ValueError):
            ci_status.read_runs("test-secret")


def test_cache_honors_refresh_retry_and_stale_deadlines():
    snapshot = ci_status.WorkflowSnapshot()
    clock = [10]
    with (
        patch.object(ci_status, "monotonic", side_effect=lambda: clock[0]),
        patch.object(ci_status, "read_runs", side_effect=[[], URLError("offline"), []]) as fetch,
    ):
        first = snapshot.get("test-secret")
        assert first["state"] == "live"
        assert first["checked_at"]
        clock[0] += ci_status.TTL - 1
        assert snapshot.get("test-secret") == first
        assert fetch.call_count == 1
        clock[0] += 1
        stale = snapshot.get("test-secret")
        assert stale["state"] == "stale"
        assert stale["checked_at"] == first["checked_at"]
        assert snapshot.get("test-secret") == stale
        assert fetch.call_count == 2
        clock[0] += ci_status.MAX_STALE
        assert snapshot.get("test-secret")["state"] == "live"
        assert fetch.call_count == 3


def test_busy_reader_does_not_issue_a_second_http_call():
    snapshot = ci_status.WorkflowSnapshot()
    with snapshot.lock, patch.object(ci_status, "read_runs") as fetch:
        assert snapshot.get("test-secret")["state"] == "loading"
        fetch.assert_not_called()


@override_settings(LOCAL_CI_STATUS_ENABLED=False, LOCAL_CI_STATUS_TOKEN="test-secret")
def test_disabled_status_never_calls_github_and_home_has_versioned_asset():
    c = Client(HTTP_HOST="127.0.0.1:8125")
    with patch("market.page_views.snapshot.get") as query:
        page = c.get("/")
        response = c.get("/local/ci-status/")
        query.assert_not_called()
    assert response.json()["state"] == "disabled"
    assert response.json()["runs"] == []
    assert "local_results" in response.json()
    assert response["Cache-Control"] == "no-store"
    assert page.status_code == 200
    assert "測試紀錄" in page.content.decode()
    assert b"test-secret" not in page.content
    assert b"test-secret" not in response.content
    source = settings.BASE_DIR / "market/static/market/js/ci-status.js"
    digest = sha256(source.read_bytes()).hexdigest()[:16]
    assert f"/static/market/js/ci-status.js?v={digest}".encode() in page.content


@override_settings(
    ALLOWED_HOSTS=["127.0.0.1", "localhost", "[::1]", "example.net"],
    LOCAL_CI_STATUS_ENABLED=True,
    LOCAL_CI_STATUS_TOKEN="test-secret",
)
@pytest.mark.parametrize("extra", [
    {"REMOTE_ADDR": "203.0.113.3"},
    {"REMOTE_ADDR": "127.0.0.1", "HTTP_HOST": "example.net"},
    {"HTTP_X_FORWARDED_FOR": "203.0.113.3"},
    {"HTTP_FORWARDED": "for=203.0.113.3"},
])
def test_private_metadata_does_not_appear_to_nonlocal_or_forwarded_clients(extra):
    c = Client()
    extra = {"HTTP_HOST": "127.0.0.1:8125", **extra}
    with patch("market.page_views.snapshot.get") as query:
        assert b"ci-status-panel" not in c.get("/", **extra).content
        assert c.get("/local/ci-status/", **extra).status_code == 404
        query.assert_not_called()


@override_settings(LOCAL_CI_STATUS_ENABLED=True, LOCAL_CI_STATUS_TOKEN="")
def test_missing_credential_is_explicit():
    c = Client(HTTP_HOST="localhost:8125")
    with patch("market.page_views.snapshot.get") as query:
        assert c.get("/local/ci-status/").json()["state"] == "not_configured"
        query.assert_not_called()


@override_settings(LOCAL_CI_STATUS_ENABLED=True, LOCAL_CI_STATUS_TOKEN="test-secret")
def test_local_json_is_derived_from_snapshot_only():
    c = Client(HTTP_HOST="localhost:8125")
    data = {"state": "live", "checked_at": "2026-11-26T15:48:52+00:00", "runs": []}
    with patch("market.page_views.snapshot.get", return_value=data) as query:
        assert {k: v for k, v in c.get("/local/ci-status/").json().items() if k != "local_results"} == data
        query.assert_called_once_with("test-secret")
        assert c.post("/local/ci-status/").status_code == 405
