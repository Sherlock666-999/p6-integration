"""Register complete local JSON fold models after schema and hash validation."""

import hashlib
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.services.research_registry import ResearchRegistry


class Command(BaseCommand):
    help = "Register exported chronological fold model parameters as research-only artifacts."

    def add_arguments(self, parser):
        parser.add_argument("--archive", type=Path, required=True)
        parser.add_argument("--report", type=Path, required=True)
        parser.add_argument("--run-version", required=True)
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--execute", action="store_true")
        mode.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        with options["report"].open("rb") as handle:
            raw = handle.read(5_000_001)
        if len(raw) > 5_000_000:
            raise CommandError("Model export exceeds the 5 MB input limit")
        document = json.loads(raw)
        if not document.get("data_manifest"):
            raise CommandError("Model export requires its source data manifest")
        entries = []
        for report in document["reports"].values():
            for artifact in report.get("model_artifacts", []):
                entries.append({
                    "model_id": "daily-fold-" + artifact["test_from"],
                    "version": options["run_version"], "horizon": artifact["horizon"],
                    "artifact": artifact,
                    "manifest": {
                        "export_sha256": hashlib.sha256(raw).hexdigest(),
                        "data_manifest": document["data_manifest"],
                        "series_provenance": document.get("series_provenance", []),
                        "evaluation_probability_gate": report.get("probability_gate"),
                    },
                })
        if not entries:
            raise CommandError("No completed fold models exist in the export")
        try:
            for entry in entries:
                ResearchRegistry.validate_model_artifact(entry["artifact"], entry["horizon"])
        except (KeyError, TypeError, ValueError) as error:
            raise CommandError("Invalid fold model artifact") from error
        inserted = 0
        if options["execute"]:
            registry = ResearchRegistry(options["archive"])
            registry.initialize()
            for entry in entries:
                inserted += registry.register_model(**entry)
        self.stdout.write(json.dumps({
            "status": "registered" if options["execute"] else "dry_run",
            "artifact_kind": "fold_model_json", "models": len(entries), "inserted": inserted,
            "servable": False,
        }))
