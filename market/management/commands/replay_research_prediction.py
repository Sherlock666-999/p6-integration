"""Replay one frozen model with explicit features and optional audit persistence."""

from datetime import date
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.services.research_registry import ResearchRegistry
from market.services.research_predictions import ResearchPredictionStore, replay_prediction


class Command(BaseCommand):
    help = "Perform an explicitly labeled historical fold replay from a local feature JSON."

    def add_arguments(self, parser):
        parser.add_argument("--registry", type=Path, required=True)
        parser.add_argument("--archive", type=Path, required=True)
        parser.add_argument("--exchange", choices=["TWSE", "TPEX"], required=True)
        parser.add_argument("--symbol", required=True)
        parser.add_argument("--model-id", required=True)
        parser.add_argument("--run-version", required=True)
        parser.add_argument("--horizon", type=int, choices=[3, 5], required=True)
        parser.add_argument("--signal-date", type=date.fromisoformat, required=True)
        parser.add_argument("--features", type=Path, required=True)
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--execute", action="store_true")
        mode.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        with options["features"].open("rb") as handle:
            raw = handle.read(100_001)
        if len(raw) > 100_000:
            raise CommandError("Replay feature input exceeds 100 KB")
        features = json.loads(raw)
        registry = ResearchRegistry(options["registry"])
        request = dict(
            exchange=options["exchange"], symbol=options["symbol"],
            model_id=options["model_id"], version=options["run_version"],
            horizon=options["horizon"], signal_date=options["signal_date"], features=features,
        )
        record = replay_prediction(registry, **request)
        inserted = False
        if options["execute"]:
            store = ResearchPredictionStore(options["archive"])
            store.initialize()
            inserted, record = store.save_replay(registry, **request)
        self.stdout.write(json.dumps({"inserted": inserted, "record": record}))
