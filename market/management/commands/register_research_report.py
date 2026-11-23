"""Register existing chronological daily research reports with provenance."""

import hashlib
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.services.research_registry import ResearchRegistry


class Command(BaseCommand):
    help = "Archive an existing daily research evaluation JSON as research-only evidence."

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
            raise CommandError("Research report exceeds the 5 MB input limit")
        try:
            document = json.loads(raw)
            reports = document["reports"]
            selected = []
            for key in ("3", "5"):
                report = reports[key]
                if report["horizon_sessions"] != int(key):
                    raise ValueError("Report horizon mismatch")
                manifest = {
                    "report_file_sha256": hashlib.sha256(raw).hexdigest(),
                    "source_names": document["source_names"],
                    "series_adjusted": document["series_adjusted"],
                    "data_quality": document["data_quality_by_horizon"][key],
                    "cost_model_version": report["cost_model_version"],
                    "data_manifest": document.get("data_manifest"),
                    "series_provenance": document.get("series_provenance"),
                }
                selected.append((int(key), report, manifest))
        except (ValueError, KeyError, TypeError) as error:
            raise CommandError("Invalid daily research evaluation document") from error
        inserted = 0
        if options["execute"]:
            registry = ResearchRegistry(options["archive"])
            registry.initialize()
            for horizon, report, manifest in selected:
                inserted += registry.register_report(
                    model_id="daily-forecast-research", version=options["run_version"],
                    horizon=horizon, report=report, manifest=manifest,
                )
        self.stdout.write(json.dumps({
            "status": "registered" if options["execute"] else "dry_run",
            "artifact_kind": "evaluation_report", "horizons": [3, 5], "inserted": inserted,
            "production_predictions_enabled": False,
        }))
