"""Build and optionally persist conservative news feature snapshots."""

import json
from datetime import datetime
from pathlib import Path

from django.core.management.base import BaseCommand
from django.utils import timezone

from market.services.research_news import ResearchNewsStore
from market.services.research_news_features import news_features
from market.services.research_features import ResearchFeatureStore


class Command(BaseCommand):
    help = "Build news baseline feature snapshots from retained research versions."

    def add_arguments(self, parser):
        parser.add_argument("--archive", type=Path, required=True)
        parser.add_argument("--exchange", choices=["TWSE", "TPEX"], required=True)
        parser.add_argument("--symbols", nargs="+", required=True)
        parser.add_argument("--as-of", type=datetime.fromisoformat)
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--execute", action="store_true")
        mode.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        cutoff = options["as_of"] or timezone.now()
        news = ResearchNewsStore(options["archive"])
        rows = [news_features(news, exchange=options["exchange"], symbol=symbol,
                              prediction_at=cutoff) for symbol in dict.fromkeys(options["symbols"])]
        inserted = 0
        if options["execute"]:
            store = ResearchFeatureStore(options["archive"])
            store.initialize()
            for row in rows:
                inserted += store.save_feature(
                    exchange=row["exchange"], symbol=row["symbol"], prediction_at=cutoff,
                    feature_version=row["feature_version"], input_sha256=row["input_sha256"],
                    source_cutoff=datetime.fromisoformat(row["source_cutoff"]) if row["source_cutoff"] else None,
                    features=row,
                )
        self.stdout.write(json.dumps({
            "status": "saved" if options["execute"] else "dry_run",
            "as_of": cutoff.isoformat(), "inserted": inserted, "features": rows,
        }))
