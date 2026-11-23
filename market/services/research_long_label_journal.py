"""Append-only producer state; source availability stays distinct from computation."""
from datetime import datetime, time
import hashlib
import json

from market.services.research_price_store import _utc
from market.services.research_total_return import LABEL_VERSION, TAIPEI


SCHEMA = """
CREATE TABLE IF NOT EXISTS research_long_label_producer (
 id INTEGER PRIMARY KEY CHECK (id=1), contract_json TEXT NOT NULL, contract_sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS research_long_label_observation (
 id INTEGER PRIMARY KEY, exchange TEXT NOT NULL, symbol TEXT NOT NULL,
 horizon_sessions INTEGER NOT NULL, signal_at TEXT NOT NULL, label_version TEXT NOT NULL,
 as_of TEXT NOT NULL, computed_at TEXT NOT NULL, revision INTEGER NOT NULL,
 status TEXT NOT NULL, evidence_key TEXT NOT NULL, record_json TEXT NOT NULL, record_sha256 TEXT NOT NULL,
 UNIQUE(exchange,symbol,horizon_sessions,signal_at,label_version,revision)
);
CREATE INDEX IF NOT EXISTS ix_long_label_observation_asof
ON research_long_label_observation(exchange,symbol,horizon_sessions,label_version,as_of,signal_at);
"""
IDENTITY = ("exchange", "symbol", "horizon_sessions", "signal_at", "label_version")
METADATA = (*IDENTITY, "as_of", "computed_at", "revision", "status", "evidence_key")
SELECT_RECORD = "SUBSTR(record_json,1,1000001),record_sha256," + ",".join(METADATA)


def _encoded(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return raw, hashlib.sha256(raw.encode()).hexdigest()


def _has_table(connection, table):
    return connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def producer_contract(connection):
    if not _has_table(connection, "research_long_label_producer"):
        return None
    row = connection.execute("SELECT SUBSTR(contract_json,1,100001),contract_sha256 FROM research_long_label_producer WHERE id=1").fetchone()
    if row is None:
        return None
    if len(row[0]) > 100_000 or hashlib.sha256(row[0].encode()).hexdigest() != row[1]:
        raise ValueError("Long-label producer contract integrity failure")
    return json.loads(row[0])


def _record(row):
    raw, digest, *metadata = row
    if len(raw) > 1_000_000 or hashlib.sha256(raw.encode()).hexdigest() != digest:
        raise ValueError("Long-label observation integrity failure")
    record = json.loads(raw)
    if not isinstance(record,dict) or tuple(record.get(key) for key in METADATA) != tuple(metadata):
        raise ValueError("Long-label observation indexed identity mismatch")
    for key in ("signal_at","as_of","computed_at"):
        if not isinstance(record[key],str) or _utc(datetime.fromisoformat(record[key]))!=record[key]:
            raise ValueError("Noncanonical long-label observation timestamp")
    if (record.get("schema") != "retained-long-label-observation-v1"
            or record.get("research_only") is not True or record.get("servable") is not False
            or record["status"] not in {"ready_research_label", "blocked_data", "pending_maturity"}
            or type(record["revision"]) is not int or record["revision"] < 1
            or not record["signal_at"] <= record["as_of"] <= record["computed_at"]):
        raise ValueError("Invalid long-label observation contract or chronology")
    label=record.get("label")
    if (not isinstance(label,dict) or any(label.get(key)!=record[key] for key in IDENTITY if key!="signal_at")
            or _utc(datetime.fromisoformat(label["signal_at"]))!=record["signal_at"]
            or label.get("status") not in {"ready_research_label","blocked_data"}
            or (label["status"]=="ready_research_label")!=(record["status"]=="ready_research_label")):
        raise ValueError("Long-label observation payload identity or state mismatch")
    if record["evidence_key"]!=_encoded(dict(contract_sha256=record["contract_sha256"],label=label,
            input_manifest=record["input_manifest"],status=record["status"]))[1]:
        raise ValueError("Long-label observation evidence binding mismatch")
    return record


def append_observations(store, observations, *, contract, as_of, computed_at, verify_sources):
    cutoff, computed = _utc(as_of), _utc(computed_at)
    if (cutoff > computed or not callable(verify_sources) or not isinstance(observations, list)
            or not 1 <= len(observations) <= 400 or contract.get("label_version") != LABEL_VERSION
            or contract.get("exchange") != "TWSE" or contract.get("symbol") != "2330"):
        raise ValueError("Bounded explicit long-label observations and current source contract required")
    contract_raw, contract_sha = _encoded(contract)
    prepared = []
    seen = set()
    for item in observations:
        label, manifest, status = item["label"], item["input_manifest"], item["status"]
        signal = datetime.fromisoformat(label["signal_at"])
        identity = (label["exchange"], label["symbol"], label["horizon_sessions"], _utc(signal), label["label_version"])
        if (identity[:2] != ("TWSE", "2330") or type(identity[2]) is not int or identity[2] not in (126, 252)
                or identity[4] != LABEL_VERSION or identity[3] > cutoff or signal.astimezone(TAIPEI).time() != time(20)
                or identity in seen or not isinstance(manifest, dict) or label.get("research_only") is not True
                or label.get("servable") is not False or status not in {"ready_research_label", "blocked_data", "pending_maturity"}
                or label.get("status") not in {"ready_research_label","blocked_data"}
                or (label.get("status") == "ready_research_label") != (status == "ready_research_label")):
            raise ValueError("Long-label producer scope, state or duplicate identity mismatch")
        seen.add(identity)
        values = store._label_values(label, computed_at=computed_at) if status == "ready_research_label" else None
        if values is not None and values[1] > cutoff:
            raise ValueError("Long-label source availability exceeds observation cutoff")
        evidence = dict(contract_sha256=contract_sha, label=label, input_manifest=manifest, status=status)
        raw, evidence_key = _encoded(evidence)
        if len(raw) > 900_000:
            raise ValueError("Long-label observation exceeds the per-record evidence budget")
        prepared.append((identity, values, evidence, evidence_key))
    counts = dict(labels_inserted=0, observations_inserted=0)
    with store._connect("rw") as connection:
        connection.execute("BEGIN IMMEDIATE")
        saved_contract = producer_contract(connection)
        if saved_contract is None:
            if connection.execute("SELECT 1 FROM research_long_label WHERE label_version=? LIMIT 1", (LABEL_VERSION,)).fetchone():
                raise ValueError("Existing unbound current-version labels require a separate producer archive; no records were moved")
            if connection.execute("SELECT 1 FROM research_long_label_observation LIMIT 1").fetchone():
                raise ValueError("Long-label observations have lost their producer contract")
            connection.execute("INSERT INTO research_long_label_producer VALUES (1,?,?)", (contract_raw, contract_sha))
        elif saved_contract != contract:
            raise ValueError("Long-label archive source/profile/benchmark contract is frozen; use a separate archive")
        for identity, values, evidence, evidence_key in prepared:
            previous_row = connection.execute("SELECT " + SELECT_RECORD + " FROM research_long_label_observation WHERE "
                + " AND ".join(key + "=?" for key in IDENTITY)
                + " AND as_of<=? ORDER BY as_of DESC,computed_at DESC,revision DESC LIMIT 1", (*identity, cutoff)).fetchone()
            previous = _record(previous_row) if previous_row is not None else None
            if previous is not None and previous["evidence_key"] == evidence_key:
                continue
            if values is not None:
                counts["labels_inserted"] += store._insert_label(connection, values)
            revision = connection.execute("SELECT COUNT(*) FROM research_long_label_observation WHERE "
                + " AND ".join(key + "=?" for key in IDENTITY), identity).fetchone()[0] + 1
            record = dict(zip(IDENTITY, identity))
            record.update(schema="retained-long-label-observation-v1", as_of=cutoff, computed_at=computed,
                revision=revision, status=evidence["status"], evidence_key=evidence_key,
                previous_evidence_key=previous["evidence_key"] if previous else None,
                contract_sha256=contract_sha, input_manifest=evidence["input_manifest"], label=evidence["label"],
                research_only=True, servable=False)
            raw, digest = _encoded(record)
            connection.execute("INSERT INTO research_long_label_observation (" + ",".join(METADATA)
                + ",record_json,record_sha256) VALUES (" + ",".join("?" for _ in range(len(METADATA)+2)) + ")",
                (*(record[key] for key in METADATA), raw, digest))
            counts["observations_inserted"] += 1
        # Source stability is checked inside the transaction. A failed check
        # rolls back every ready row, state transition and contract in the batch.
        verify_sources()
    return counts


def gate_observations(connection, labels, *, exchange, symbol, horizon, label_version, as_of, max_records):
    if not _has_table(connection, "research_long_label_observation"):
        return labels
    rows = connection.execute("SELECT " + SELECT_RECORD + " FROM (SELECT *,ROW_NUMBER() OVER "
        "(PARTITION BY signal_at ORDER BY as_of DESC,computed_at DESC,revision DESC) AS position "
        "FROM research_long_label_observation WHERE exchange=? AND symbol=? AND horizon_sessions=? "
        "AND label_version=? AND as_of<=?) WHERE position=1 ORDER BY signal_at LIMIT ?",
        (exchange, symbol, horizon, label_version, _utc(as_of), max_records+1)).fetchall()
    if not rows:
        return labels
    if len(rows) > max_records:
        raise ValueError("Long-label observation query exceeds record budget")
    contract = producer_contract(connection)
    if contract is None:
        raise ValueError("Long-label observation has no frozen producer contract")
    _, contract_sha = _encoded(contract)
    selected = {_utc(datetime.fromisoformat(label["signal_at"])):label for label in labels}
    used = 0
    for row in rows:
        used += len(row[0].encode())
        if used > 20_000_000:
            raise ValueError("Long-label observation query exceeds byte budget")
        record = _record(row)
        if record["contract_sha256"] != contract_sha:
            raise ValueError("Long-label observation source contract mismatch")
        signal=record["signal_at"]
        if record["status"]!="ready_research_label":
            selected.pop(signal,None)
            continue
        label=record["label"]
        raw,digest=_encoded(label)
        immutable=connection.execute("SELECT SUBSTR(payload_json,1,1000001),payload_sha256,available_at,first_computed_at "
            "FROM research_long_label WHERE exchange=? AND symbol=? AND horizon_sessions=? AND signal_at=? "
            "AND label_version=? AND input_sha256=?",(*(record[key] for key in IDENTITY),label["input_sha256"])).fetchone()
        if (immutable is None or immutable[:2]!=(raw,digest)
                or immutable[2]!=_utc(datetime.fromisoformat(label["available_at"]))
                or not signal<=immutable[2]<=record["as_of"]
                or _utc(datetime.fromisoformat(immutable[3]))<immutable[2]):
            raise ValueError("Ready long-label observation has lost its bound immutable label")
        selected[signal]=label
    # Select the latest state before filtering. A later restored ready input
    # must not revive an earlier withdrawal when querying inside that interval.
    # Ready state also pins its exact immutable input revision: after A -> B
    # -> blocked -> A, B may have a larger source availability than restored A.
    # Only signals with no applicable journal use the source-PIT fallback.
    return [selected[signal] for signal in sorted(selected)]
