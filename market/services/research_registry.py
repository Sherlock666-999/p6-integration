"""Immutable JSON research artifacts and explicitly separate serving status."""

import hashlib
import json
import re
from datetime import date, datetime, timezone

from market.services.research_price_store import ResearchPriceStore, _utc


SCHEMA = """
CREATE TABLE IF NOT EXISTS research_model_run (
    id INTEGER PRIMARY KEY,
    model_id TEXT NOT NULL,
    version TEXT NOT NULL,
    horizon INTEGER NOT NULL,
    artifact_kind TEXT NOT NULL,
    artifact_json TEXT NOT NULL,
    artifact_sha256 TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(model_id, version, horizon)
);
"""


class ResearchRegistry(ResearchPriceStore):
    def initialize(self):
        super().initialize()
        with self._connect("rw") as connection:
            connection.executescript(SCHEMA)

    def register_report(self, *, model_id, version, horizon, report, manifest):
        return self._register(model_id=model_id, version=version, horizon=horizon,
                              report=report, manifest=manifest, kind="evaluation_report")

    @staticmethod
    def validate_model_artifact(artifact, horizon):
        from market.services.research_model_artifacts import predict_fold_artifact
        from market.services.daily_forecast_research import FEATURE_NAMES

        for key in ("training_manifest", "calibration_manifest", "test_manifest"):
            item = artifact.get(key, {})
            if (type(item.get("count")) is not int or item["count"] <= 0
                    or re.fullmatch("[a-f0-9]{64}", item.get("input_sha256", "")) is None):
                raise ValueError("Model artifact requires complete sample manifests")
        if artifact.get("horizon") != horizon:
            raise ValueError("Model artifact horizon mismatch")
        predict_fold_artifact(
            artifact, features=dict.fromkeys(FEATURE_NAMES, 0),
            signal_date=date.fromisoformat(artifact["test_from"]),
        )
    def register_model(self, *, model_id, version, horizon, artifact, manifest):
        self.validate_model_artifact(artifact, horizon)
        return self._register(model_id=model_id, version=version, horizon=horizon,
                              report=artifact, manifest=manifest, kind="fold_model_json")

    @staticmethod
    def validate_limit_selector_artifact(artifact):
        from market.services.research_limit_selection import validate_selector_integrity

        validate_selector_integrity(artifact)
        if type(artifact.get("training_signals")) is not int or artifact["training_signals"] <= 0 or not artifact.get("groups"):
            raise ValueError("Limit selector requires nonempty historical training evidence")
        for key in ("training_sha256", "candidate_fits_sha256"):
            if re.fullmatch("[a-f0-9]{64}", artifact.get(key, "")) is None:
                raise ValueError("Limit selector requires training manifests")
        return json.loads(json.dumps(artifact, default=str, allow_nan=False))

    def register_limit_selector(self, *, model_id, version, artifact, manifest):
        canonical = self.validate_limit_selector_artifact(artifact)
        return self._register(model_id=model_id, version=version, horizon=1,
                              report=canonical, manifest=manifest, kind="limit_selector_json")

    def register_shadow_model(self, *, model_id, version, horizon, artifact, manifest):
        from market.services.research_shadow_models import validate_shadow_model, timestamp
        validate_shadow_model(artifact)
        if timestamp(artifact['trained_at'])>datetime.now(timezone.utc):
            raise ValueError('Prospective shadow model training time is in the future')
        if type(horizon) is not int or artifact['horizon']!=horizon:
            raise ValueError('Prospective shadow horizon mismatch')
        return self._register(model_id=model_id,version=version,horizon=horizon,
                              report=artifact,manifest=manifest,kind='shadow_model_json')

    def load_shadow_run(self, *, model_id, version, horizon, signal_at):
        from market.services.research_shadow_models import validate_shadow_model
        if type(horizon) is not int or horizon not in {3,5}:
            raise ValueError('Unsupported prospective shadow horizon')
        for run in self.status(prediction_at=signal_at):
            if (run['model_id'],run['version'],run['horizon'])==(model_id,version,horizon):
                if run['artifact_kind']!='shadow_model_json':
                    raise ValueError('Historical fold/report is not a prospective shadow model')
                validate_shadow_model(run['report'])
                return run
        raise ValueError('Prospective shadow model was not registered before the signal')

    def _register(self, *, model_id, version, horizon, report, manifest, kind):
        if not all(isinstance(value, str) and value.strip() for value in (model_id, version)):
            raise ValueError("Model identity and version are required")
        if type(horizon) is not int or horizon not in {1, 3, 5, 126, 252}:
            raise ValueError("Unsupported research horizon")
        if not isinstance(report, dict) or not isinstance(manifest, dict) or not manifest:
            raise ValueError("Research report and data manifest are required")
        encoded = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
        source = json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=False)
        artifact_hash = hashlib.sha256(encoded.encode()).hexdigest()
        manifest_hash = hashlib.sha256(source.encode()).hexdigest()
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            previous = connection.execute("""
                SELECT artifact_kind, artifact_json, manifest_json FROM research_model_run
                WHERE model_id=? AND version=? AND horizon=?
            """, (model_id, version, horizon)).fetchone()
            if previous:
                if previous != (kind, encoded, source):
                    raise ValueError("Research run version already contains different evidence")
                return False
            connection.execute("""
                INSERT INTO research_model_run (
                    model_id, version, horizon, artifact_kind, artifact_json,
                    artifact_sha256, manifest_json, manifest_sha256, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'research_only', ?)
            """, (model_id, version, horizon, kind, encoded, artifact_hash, source,
                  manifest_hash, _utc(datetime.now(timezone.utc))))
        return True

    def load_model(self, *, model_id, version, horizon):
        for run in self.status():
            if (run["model_id"], run["version"], run["horizon"]) == (model_id, version, horizon):
                if run["artifact_kind"] != "fold_model_json":
                    raise ValueError("Requested registry entry is an evaluation report or another model kind")
                return run["report"]
        raise ValueError("Requested model artifact is unavailable")

    def load_limit_selector(self, *, model_id, version):
        from market.services.research_limit_selection import validate_selector_integrity

        for run in self.status():
            if (run["model_id"], run["version"], run["horizon"]) == (model_id, version, 1):
                if run["artifact_kind"] != "limit_selector_json":
                    raise ValueError("Requested registry entry is not a limit selector")
                validate_selector_integrity(run["report"])
                return run["report"]
        raise ValueError("Requested limit selector artifact is unavailable")

    def status(self, *, prediction_at=None):
        with self._connect("ro") as connection:
            connection.execute("BEGIN")
            cutoff = None if prediction_at is None else _utc(prediction_at)
            count,size=connection.execute("""SELECT COUNT(*),COALESCE(SUM(LENGTH(artifact_json)+LENGTH(manifest_json)),0)
                FROM research_model_run WHERE (? IS NULL OR created_at<=?)""",(cutoff,cutoff)).fetchone()
            if count>200 or size>10_000_000:
                raise ValueError("Research registry status exceeds the bounded inspection budget")
            rows = connection.execute("""
                SELECT model_id, version, horizon, artifact_kind, artifact_json,
                       artifact_sha256, manifest_json, manifest_sha256, status, created_at
                FROM research_model_run WHERE (? IS NULL OR created_at<=?)
                ORDER BY model_id, version, horizon LIMIT 201
            """, (cutoff,cutoff)).fetchall()
        reports = []
        for row in rows:
            if (hashlib.sha256(row[4].encode()).hexdigest() != row[5]
                    or hashlib.sha256(row[6].encode()).hexdigest() != row[7]):
                raise ValueError("Research registry artifact integrity check failed")
            reports.append({
                "model_id": row[0], "version": row[1], "horizon": row[2],
                "artifact_kind": row[3], "artifact_sha256": row[5], "manifest_sha256": row[7],
                "status": row[8], "created_at": row[9],
                "report": json.loads(row[4]), "manifest": json.loads(row[6]),
                "servable": False,
            })
        return reports
