"""Read-only bounded snapshot of the research site's GitHub Actions runs."""
import json
import re
from datetime import datetime, timezone
from threading import Lock
from time import monotonic
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

REPO = "Sherlock666-999/p6-integration"
API_URL = f"https://api.github.com/repos/{REPO}/actions/runs?per_page=8"
MAX_BYTES = 512 * 1024
TTL = 90
RETRY_AFTER_ERROR = 120
MAX_STALE = 3600
STATES = {
    "success": "success",
    "failure": "failure",
    "timed_out": "failure",
    "startup_failure": "failure",
    "action_required": "action_required",
    "cancelled": "cancelled",
    "skipped": "skipped",
    "neutral": "neutral",
    "stale": "stale",
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _state(run):
    status = run.get("status")
    if status == "completed":
        conclusion = run.get("conclusion")
        return STATES.get(conclusion, "unknown") if isinstance(conclusion, str) else "unknown"
    if status == "in_progress":
        return "running"
    if isinstance(status, str) and status in {"queued", "requested", "waiting", "pending"}:
        return "queued"
    return "unknown"


def _timestamp(raw):
    if not isinstance(raw, str) or len(raw) != 20:
        raise ValueError("invalid workflow timestamp")
    return datetime.strptime(raw, "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=timezone.utc
    ).isoformat(timespec="seconds")


def read_runs(token):
    request = Request(API_URL, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "p6-stock-ci-status",
    })
    # Fixed HTTPS host, no redirects or inherited proxy, no user-controlled URL.
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=3) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("workflow response too large")
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("workflow_runs"), list):
        raise ValueError("invalid workflow response")
    runs = []
    for row in data["workflow_runs"][:8]:
        if not isinstance(row, dict):
            raise ValueError("invalid workflow row")
        run_id, sha, branch = (row.get(k) for k in ("id", "head_sha", "head_branch"))
        name = row.get("name")
        if (
            type(run_id) is not int or not (0 < run_id < 10**16)
            or not isinstance(sha, str) or not re.fullmatch("[a-fA-F0-9]{40}", sha)
            or (branch is not None and (not isinstance(branch, str) or len(branch) > 255))
        ):
            raise ValueError("invalid workflow metadata")
        runs.append({
            "id": str(run_id),
            "branch": branch or None,
            "workflow": name[:120] if isinstance(name, str) else None,
            "sha": sha[:8].lower(),
            "state": _state(row),
            "updated_at": _timestamp(row.get("updated_at")),
        })
    return runs


class WorkflowSnapshot:
    def __init__(self):
        self.lock = Lock()
        self.data = None
        self.stored_at = 0
        self.next_fetch = 0
        self.failed = False

    def _response(self, now, fallback):
        if self.data is None or now - self.stored_at > MAX_STALE:
            return {"state": fallback, "runs": [], "checked_at": None}
        return {**self.data, "state": "stale" if self.failed or now >= self.next_fetch else "live"}

    def get(self, token):
        if not self.lock.acquire(blocking=False):
            return self._response(monotonic(), "loading")
        try:
            if monotonic() >= self.next_fetch:
                try:
                    runs = read_runs(token)
                except (URLError, OSError, ValueError):
                    self.failed = True
                    self.next_fetch = monotonic() + RETRY_AFTER_ERROR
                else:
                    self.stored_at = monotonic()
                    self.next_fetch = self.stored_at + TTL
                    self.failed = False
                    self.data = {
                        "runs": runs,
                        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    }
            return self._response(monotonic(), "unavailable")
        finally:
            self.lock.release()


snapshot = WorkflowSnapshot()
