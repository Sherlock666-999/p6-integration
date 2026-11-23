import hashlib
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.services.research_limit_selection import validate_saved_selector_report
from market.services.research_registry import ResearchRegistry


class Command(BaseCommand):
    help = "Recompute and immutably register a research limit selector in local SQLite; never publish."

    def add_arguments(self, parser):
        parser.add_argument("--archive", type=Path, required=True)
        parser.add_argument("--report", type=Path, required=True)
        parser.add_argument("--model-id", required=True)
        parser.add_argument("--run-version", required=True)
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--execute", action="store_true")
        mode.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        with options["report"].open("rb") as handle:
            raw = handle.read(64_000_001)
        if len(raw) > 64_000_000:
            raise CommandError("Selector report exceeds 64 MB research limit")
        try:
            report = json.loads(raw)
            verified = validate_saved_selector_report(report, recompute=True)
            artifact = report["limit_selection"]["model"]
            ResearchRegistry.validate_limit_selector_artifact(artifact)
            manifest = {"data_manifest": report["data_manifest"], "source_report_sha256": hashlib.sha256(raw).hexdigest(),
                        "training_sha256": artifact["training_sha256"], "candidate_fits_sha256": artifact["candidate_fits_sha256"],
                        "evaluation_cutoff": artifact["evaluation_cutoff"], "reproducibility_verified": True}
            inserted = False
            if options["execute"]:
                registry = ResearchRegistry(options["archive"])
                registry.initialize()
                inserted = registry.register_limit_selector(model_id=options["model_id"], version=options["run_version"],
                                                             artifact=artifact, manifest=manifest)
        except (KeyError, ValueError, TypeError, ArithmeticError) as error:
            raise CommandError("Invalid limit selector registration: " + str(error)) from error
        self.stdout.write(json.dumps({"mode": "registered" if options["execute"] else "dry_run", "inserted": inserted,
            "artifact_kind": "limit_selector_json", "horizon": 1, "model_sha256": verified["model_sha256"],
            "recomputed_model_verified": True, "servable": False, "production_predictions_enabled": False}))
