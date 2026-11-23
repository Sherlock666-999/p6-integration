"""Immutable historical replay records using registered research fold models."""

from datetime import datetime, time, timezone
import hashlib
import json
from zoneinfo import ZoneInfo

from market.services.research_price_store import ResearchPriceStore, _utc
from market.services.research_model_artifacts import predict_fold_artifact


SCHEMA = """
CREATE TABLE IF NOT EXISTS research_prediction_record (
    id INTEGER PRIMARY KEY,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    model_id TEXT NOT NULL,
    model_version TEXT NOT NULL,
    horizon INTEGER NOT NULL,
    prediction_at TEXT NOT NULL,
    mode TEXT NOT NULL,
    record_json TEXT NOT NULL,
    record_sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(exchange, symbol, model_id, model_version, horizon, prediction_at, mode)
);
"""


def replay_prediction(registry, *, exchange, symbol, model_id, version, horizon,
                      signal_date, features):
    if exchange not in {"TWSE", "TPEX"} or not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("Replay instrument is required")
    artifact = registry.load_model(model_id=model_id, version=version, horizon=horizon)
    output = predict_fold_artifact(artifact, features=features, signal_date=signal_date)
    prediction_at = datetime.combine(signal_date, time(20), ZoneInfo("Asia/Taipei"))
    if prediction_at > datetime.now(timezone.utc):
        raise ValueError("Historical replay time is in the future")
    encoded_model = json.dumps(artifact, sort_keys=True, separators=(",", ":"), allow_nan=False)
    encoded_input = json.dumps(features, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return {
        "exchange": exchange, "symbol": symbol, "model_id": model_id, "model_version": version,
        "horizon": horizon, "prediction_at": _utc(prediction_at), "mode": "historical_replay",
        "model_artifact_sha256": hashlib.sha256(encoded_model.encode()).hexdigest(),
        "input_sha256": hashlib.sha256(encoded_input.encode()).hexdigest(), "features": features,
        "input_availability_status": "historical_availability_unverified",
        "output": {key: str(value) if type(value) is float else value for key, value in output.items()},
        "validation_status": "research_only", "servable": False,
    }


class ResearchPredictionStore(ResearchPriceStore):
    def initialize(self):
        super().initialize()
        with self._connect("rw") as connection:
            connection.executescript(SCHEMA)

    def save_replay(self, registry, **options):
        record = replay_prediction(registry, **options)
        return self._save_record(record)

    def save_report_replay(self,registry,*,model_id,version,horizon,signal_at):
        """Replay a retained evaluation row, never backdate prospective inference."""
        runs=[r for r in registry.status() if (r['model_id'],r['version'],r['horizon'])==(model_id,version,horizon)]
        if len(runs)!=1 or runs[0]['artifact_kind']!='evaluation_report':raise ValueError('Unique retained evaluation required')
        run=runs[0];report=run['report']
        if report.get('probability_method')!='raw_probability' or report.get('servable') is not False:
            raise ValueError('Explicit raw research evaluation required')
        rows=[r for r in report['predictions'] if datetime.fromisoformat(r['historical_signal_at'])==signal_at]
        if len(rows)!=1:raise ValueError('Retained historical evaluation row unavailable')
        row=rows[0]
        record=dict(exchange='TWSE',symbol=row['symbol'],model_id=model_id,model_version=version,horizon=horizon,
            prediction_at=_utc(signal_at),signal_at=_utc(signal_at),mode='historical_replay',
            model_artifact_sha256=run['artifact_sha256'],input_sha256=row['feature_input_sha256'],
            input_availability_status='reviewed_historical_public_price_reconstruction_not_original_live_observation',
            target_contract=report['target_contract'],historical_label_input_sha256=row['label_input_sha256'],
            output=dict(probability=row['raw_probability'],probability_method='raw_probability',
                expected_net_return=row['expected_conditional_net_return']),
            not_original_live_prediction=True,validation_status='research_only',servable=False)
        return self._save_record(record)

    def _save_record(self,record):
        encoded = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
        digest = hashlib.sha256(encoded.encode()).hexdigest()
        key = tuple(record[field] for field in (
            "exchange", "symbol", "model_id", "model_version", "horizon", "prediction_at", "mode",
        ))
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            old = connection.execute("""
                SELECT record_json, record_sha256 FROM research_prediction_record
                WHERE exchange=? AND symbol=? AND model_id=? AND model_version=?
                  AND horizon=? AND prediction_at=? AND mode=?
            """, key).fetchone()
            if old:
                if old != (encoded, digest):
                    raise ValueError("Replay identity already has different input or model evidence")
                return False, record
            connection.execute("""
                INSERT INTO research_prediction_record (
                    exchange, symbol, model_id, model_version, horizon, prediction_at, mode,
                    record_json, record_sha256, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (*key, encoded, digest, _utc(datetime.now(timezone.utc))))
        return True, record

    def prediction_by_sha(self,checksum,*,as_of):
        """Read explicit historical mode for opt-in settlement, not shadow inference."""
        if not isinstance(checksum,str) or len(checksum)!=64:raise ValueError('Replay checksum required')
        with self._connect('ro') as connection:
            rows=connection.execute('SELECT record_json,created_at FROM research_prediction_record WHERE record_sha256=? AND created_at<=? LIMIT 2',
                (checksum,_utc(as_of))).fetchall()
        if len(rows)!=1 or hashlib.sha256(rows[0][0].encode()).hexdigest()!=checksum:raise ValueError('Replay integrity failure')
        record=json.loads(rows[0][0])
        if record['mode']!='historical_replay' or record['servable'] is not False:raise ValueError('Replay mode mismatch')
        return dict(record=record,record_sha256=checksum,created_at=rows[0][1])

    def replays(self, limit=20):
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("Replay count must be 1..1000")
        with self._connect("ro") as connection:
            rows = connection.execute("""
                SELECT record_json, record_sha256, created_at FROM research_prediction_record
                ORDER BY id DESC LIMIT ?
            """, (limit,)).fetchall()
        results = []
        for encoded, digest, created in rows:
            if hashlib.sha256(encoded.encode()).hexdigest() != digest:
                raise ValueError("Replay record checksum mismatch")
            results.append({"record": json.loads(encoded), "record_sha256": digest, "created_at": created})
        return results

    def history(self, *, exchange, symbol, horizon, prediction_at, limit=100):
        if exchange not in {"TWSE","TPEX"} or type(horizon) is not int or horizon not in {3,5}:
            raise ValueError("Invalid historical research identity")
        if type(limit) is not int or not 1<=limit<=100:
            raise ValueError("History limit must be 1..100")
        with self._connect("ro") as connection:
            rows=connection.execute("""SELECT record_json,record_sha256,created_at FROM research_prediction_record
                WHERE exchange=? AND symbol=? AND horizon=? AND prediction_at<=? AND created_at<=?
                ORDER BY prediction_at DESC,id DESC LIMIT ?""",
                (exchange,symbol,horizon,_utc(prediction_at),_utc(prediction_at),limit)).fetchall()
        result=[]
        for encoded,digest,created in rows:
            if len(encoded)>100_000 or hashlib.sha256(encoded.encode()).hexdigest()!=digest:
                raise ValueError("Replay history integrity or size check failed")
            result.append({"record":json.loads(encoded),"record_sha256":digest,"created_at":created})
        return result
