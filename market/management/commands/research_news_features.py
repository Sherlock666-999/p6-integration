"""Inspect news feature inputs retained in a local research archive."""

import json
from datetime import datetime
from pathlib import Path

from django.core.management.base import BaseCommand
from django.utils import timezone

from market.services.research_news import ResearchNewsStore
from market.services.research_news_features import news_features


class Command(BaseCommand):
    help = "Read research-only event counts and legacy-rule news features."

    def add_arguments(self, parser):
        parser.add_argument("--archive", required=True, type=Path)
        parser.add_argument("--exchange", required=True, choices=["TWSE", "TPEX"])
        parser.add_argument("--symbols", nargs="+", required=True)
        parser.add_argument("--as-of", type=datetime.fromisoformat)

    def handle(self, *args, **options):
        store = ResearchNewsStore(options["archive"])
        cutoff = options["as_of"] or timezone.now()
        rows = [news_features(store, exchange=options["exchange"], symbol=symbol,
                              prediction_at=cutoff) for symbol in options["symbols"]]
        self.stdout.write(json.dumps({"features": rows}, ensure_ascii=True))
