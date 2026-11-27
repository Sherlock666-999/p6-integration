"""Small, untracked test summaries for the direct-local development dashboard."""
import heapq
import json
import os
import re
import stat
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

SUBDIR = Path("work/local-ci-evidence")
KINDS = {"full", "frontend", "javascript"}
STATES = {"running", "success", "failure", "interrupted", "unavailable"}
COUNT_FIELDS = ("passed", "failed", "skipped", "xfail", "xpass", "collection_errors")
ID = re.compile(r"[a-f0-9]{32}")
VERSION = re.compile(r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}")
SHA = re.compile(r"[a-f0-9]{8}")
MAX_BYTES = 4096


def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def directory(base):
    return Path(base) / SUBDIR


def write_record(base, run_id, record):
    dest = directory(base)
    dest.mkdir(parents=True, exist_ok=True)
    if not ID.fullmatch(run_id):
        raise ValueError("invalid summary identifier")
    payload = json.dumps(record, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    if len(payload) > MAX_BYTES:
        raise ValueError("summary is too large")
    fd, name = tempfile.mkstemp(prefix=".pending-", dir=dest)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
        os.replace(name, dest / f"{run_id}.json")
    finally:
        Path(name).unlink(missing_ok=True)


def _timestamp(value):
    if not isinstance(value, str) or len(value) != 25 or not value.endswith("+00:00"):
        raise ValueError("invalid timestamp")
    timestamp = datetime.fromisoformat(value)
    if timestamp.tzinfo != timezone.utc:
        raise ValueError("not UTC")
    return timestamp


def _read(path, now):
    try:
        with open(path, "rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return None
        row = json.loads(raw)
        if not isinstance(row, dict) or row.get("schema") != 1:
            return None
        kind, state, sha = (row.get(k) for k in ("kind", "state", "sha"))
        runtime = "node" if kind == "javascript" else "python"
        version = row.get(runtime)
        unknown_node = runtime == "node" and version is None and state in ("running", "unavailable", "interrupted")
        if (
            not isinstance(kind, str) or kind not in KINDS
            or not isinstance(state, str) or state not in STATES
            or (not unknown_node and (not isinstance(version, str) or not VERSION.fullmatch(version)))
            or (sha is not None and (not isinstance(sha, str) or not SHA.fullmatch(sha)))
        ):
            return None
        start, update = (_timestamp(row.get(k)) for k in ("started_at", "updated_at"))
        if not start <= update <= now + timedelta(seconds=60):
            return None
        raw_counts = row.get("counts")
        counts = None
        if state in {"success", "failure"}:
            if not isinstance(raw_counts, dict):
                return None
            if any(type(raw_counts.get(k)) is not int or not 0 <= raw_counts[k] <= 1_000_000 for k in COUNT_FIELDS):
                return None
            counts = {k: raw_counts[k] for k in COUNT_FIELDS}
            if state == "success" and (counts["failed"] or counts["collection_errors"] or not counts["passed"]):
                return None
        if state == "running" and now - start > timedelta(hours=1):
            state = "unconfirmed"
        return {
            "id": path.stem, "kind": kind, "state": state, runtime: version,
            "sha": sha, "started_at": start.isoformat(), "updated_at": update.isoformat(),
            "counts": counts, "dirty": row.get("dirty") if type(row.get("dirty")) is bool else None,
        }
    except (ValueError, OSError, RecursionError):
        return None


def read_records(base):
    dest = directory(base)
    now = utc_now()

    def candidates():
        with os.scandir(dest) as entries:
            for item in entries:
                if not item.name.endswith(".json") or not ID.fullmatch(item.name[:-5]):
                    continue
                try:
                    info = item.stat(follow_symlinks=False)
                except OSError:
                    continue
                if stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX_BYTES:
                    yield info.st_mtime_ns, item.path

    try:
        recent = heapq.nlargest(24, candidates())
    except FileNotFoundError:
        return {"state": "empty", "runs": []}
    except OSError:
        return {"state": "unavailable", "runs": []}
    rows = [row for _, path in recent if (row := _read(Path(path), now)) is not None]
    rows.sort(key=lambda r: (r["started_at"], r["id"]), reverse=True)
    return {"state": ("live" if rows or not recent else "unavailable"), "runs": rows[:8]}
