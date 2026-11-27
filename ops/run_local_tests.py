"""Run the standard isolated tests and record aggregate results for 8125."""
import argparse
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from market.services.local_ci_evidence import COUNT_FIELDS, utc_now, write_record

BASE = Path(__file__).resolve().parents[1]
JS_CHECKS = (
    ("--check", "market/static/market/js/app.js"),
    ("--check", "market/static/market/js/v3-status.js"),
    ("tests/frontend_regressions.cjs",),
    ("tests/v3_frontend_regressions.cjs",),
)
SCOPES = {
    "full": [],
    "frontend": ["tests/test_pages.py", "tests/test_ci_status.py", "tests/test_local_ci_evidence.py"],
}
ISOLATION = {
    "DJANGO_SETTINGS_MODULE": "config.settings",
    "DJANGO_DEBUG": "1",
    "DJANGO_SECRET_KEY": "isolated-local-tests-not-a-secret",
    "DJANGO_ALLOWED_HOSTS": "127.0.0.1,localhost,testserver",
    "MYSQL_DATABASE": "ci_no_production_database",
    "MYSQL_USER": "ci_unprivileged",
    "MYSQL_PASSWORD": "",
    "MYSQL_HOST": "127.0.0.1",
    "MYSQL_PORT": "65534",
    "MYSQL_CONNECT_TIMEOUT": "1",
    "MYSQL_TEST_DATABASE": "test_local_ci_unused",
    "MYSQL_TEST_ALLOW_DROP": "NO",
    "RUN_MYSQL_INTEGRATION": "NO",
    "MARKET_DATA_AUTO_REFRESH": "0",
    "INTRADAY_QUOTE_MODE": "disabled",
    "FUGLE_API_KEY": "",
    "LOCAL_CI_STATUS_ENABLED": "0",
    "LOCAL_CI_STATUS_TOKEN": "",
    "PYTEST_ADDOPTS": "",
    "PYTHON_DOTENV_DISABLED": "1",
}


class Results:
    def __init__(self):
        self.results = {}
        self.collection_errors = 0

    def pytest_runtest_logreport(self, report):
        prior = self.results.get(report.nodeid)
        if report.failed:
            self.results[report.nodeid] = "failed"
        elif prior != "failed":
            if report.skipped:
                self.results[report.nodeid] = "xfail" if hasattr(report, "wasxfail") else "skipped"
            elif report.when == "call" and report.passed:
                self.results[report.nodeid] = "xpass" if hasattr(report, "wasxfail") else "passed"

    def pytest_collectreport(self, report):
        if report.failed:
            self.collection_errors += 1

    def counts(self):
        counts = dict.fromkeys(COUNT_FIELDS, 0)
        for result in self.results.values():
            counts[result] += 1
        counts["collection_errors"] = self.collection_errors
        return counts


def git_identity(base):
    def git(*cmd):
        return subprocess.run(
            ["git", *cmd], cwd=base, check=True, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, timeout=5,
        ).stdout.strip()

    try:
        head = git("rev-parse", "HEAD")
        dirty = bool(git("status", "--short", "--untracked-files=normal"))
    except (subprocess.SubprocessError, OSError):
        return None, None
    return (head, dirty) if re.fullmatch(r"[a-f0-9]{40}", head) else (None, None)


def git_record(identity):
    head, dirty = identity
    return {"sha": head[:8] if head is not None else None, "dirty": dirty}


def completed_git_identity(base, started):
    # Keep real test results, but do not credit them to a checkout that moved.
    finished = git_identity(base)
    return git_record(started if started == finished else (None, None))


def state_from_exit(exit_code, counts):
    if exit_code == 0:
        return "success" if counts["passed"] and not counts["failed"] and not counts["collection_errors"] else "unavailable"
    if exit_code == 1 or counts["collection_errors"]:
        return "failure"
    if exit_code == 2:
        return "interrupted"
    return "unavailable"


def run_javascript(base, run_id, record, git_start):
    """Record command outcomes, not individual simulated frontend scenarios."""
    counts = dict.fromkeys(COUNT_FIELDS, 0)
    version = None
    code = 4
    state = "unavailable"
    try:
        probe = subprocess.run(
            ["node", "--version"], cwd=base, capture_output=True, text=True, timeout=5,
        )
        value = probe.stdout.strip()
        if probe.returncode or not re.fullmatch(r"v[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}", value):
            print("A standard Node.js installation is required for JavaScript checks.", file=sys.stderr)
            return code
        version = value[1:]
        write_record(base, run_id, {**record, "node": version})
        code = 0
        for args in JS_CHECKS:
            print(f"Checking: node {' '.join(args)}", flush=True)
            result = subprocess.run(["node", *args], cwd=base)
            if result.returncode < 0:
                raise KeyboardInterrupt
            counts["failed" if result.returncode else "passed"] += 1
            code = code or result.returncode
        state = "failure" if code else "success"
    except KeyboardInterrupt:
        code, state = 2, "interrupted"
    except (OSError, subprocess.TimeoutExpired):
        print("Could not launch Node.js checks. Check that Node.js is available on PATH.", file=sys.stderr)
        code = 4
    finally:
        write_record(base, run_id, {
            **record, **completed_git_identity(base, git_start),
            "node": version, "state": state, "counts": counts,
            "updated_at": utc_now().isoformat(),
        })
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=[*SCOPES, "javascript"], default="full")
    args = parser.parse_args(argv)
    os.chdir(BASE)
    # Match CI isolation without inheriting live provider credentials or a project .env.
    kept = {
        "PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
        "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "HOMEDRIVE", "HOMEPATH",
        "SYSTEMDRIVE", "LANG", "LC_ALL", "TERM", "TZ",
    }
    inherited = {k: v for k, v in os.environ.items() if k.upper() in kept}
    os.environ.clear()
    os.environ.update(inherited)
    os.environ.update(ISOLATION)
    run_id = uuid4().hex
    if args.scope != "javascript":
        # Pytest may clear --basetemp before tests; use a fresh controlled path.
        temp = BASE / "work" / "local-ci-tmp" / run_id
        temp.parent.mkdir(parents=True, exist_ok=True)
        if temp.exists():
            parser.error("disposable directory already exists")
    git_start = git_identity(BASE)
    started = utc_now().isoformat()
    record = {
        "schema": 1, "kind": args.scope, "state": "running",
        **({"node": None} if args.scope == "javascript" else {"python": platform.python_version()}),
        **git_record(git_start),
        "started_at": started, "updated_at": started, "counts": None,
    }
    write_record(BASE, run_id, record)
    if args.scope == "javascript":
        return run_javascript(BASE, run_id, record, git_start)
    results = Results()
    try:
        import pytest
        code = int(pytest.main(["-q", "--basetemp", str(temp), *SCOPES[args.scope]], plugins=[results]))
    except KeyboardInterrupt:
        code = 2
    except ImportError:
        print("Isolated test dependencies are unavailable; install requirements-test.txt.", file=sys.stderr)
        code = 4
    finally:
        if "code" in locals():
            counts = results.counts()
            state = state_from_exit(code, counts)
            write_record(BASE, run_id, {
                **record, **completed_git_identity(BASE, git_start),
                "state": state, "counts": counts,
                "updated_at": utc_now().isoformat(),
            })
    return code


if __name__ == "__main__":
    sys.exit(main())
