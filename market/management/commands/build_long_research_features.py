"""Assemble immutable long-model research snapshots from explicit local journals."""

from datetime import datetime
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from market.services.research_calendar import ResearchCalendarStore
from market.services.research_companies import ResearchCompanyStore
from market.services.research_return_adapters import action_store_type
from market.services.research_features import ResearchFeatureStore
from market.services.research_fundamentals import ResearchFundamentalStore
from market.services.research_long_features import FEATURE_VERSION, build_long_features
from market.services.research_news import ResearchNewsStore
from market.services.research_price_store import ResearchPriceStore, _utc


class Command(BaseCommand):
    help = "Read local PIT inputs; default dry-run, never fetch or write MySQL."

    def add_arguments(self, parser):
        for name in ("company", "calendar", "price", "action", "fundamental", "news", "feature"):
            parser.add_argument("--"+name+"-archive", type=Path, required=True)
        parser.add_argument("--exchange", choices=["TWSE", "TPEX"], required=True)
        parser.add_argument("--symbols", nargs="+", required=True)
        parser.add_argument("--price-source", required=True)
        parser.add_argument("--action-source", required=True)
        parser.add_argument("--as-of")
        parser.add_argument("--execute", action="store_true")

    def handle(self, *args, **options):
        now = timezone.now()
        try:
            cutoff = datetime.fromisoformat(options["as_of"]) if options["as_of"] else now
            _utc(cutoff)
            if cutoff > now:
                raise ValueError("cannot assemble future decision inputs")
            symbols = sorted(set(options["symbols"]))
            if not 1 <= len(symbols) <= 100:
                raise ValueError("feature batches support 1..100 explicit stocks")
            stores = {}
            for name, cls in (("companies", ResearchCompanyStore), ("calendars", ResearchCalendarStore),
                              ("prices", ResearchPriceStore), ("actions", action_store_type(options['action_source'])),
                              ("fundamentals", ResearchFundamentalStore), ("news", ResearchNewsStore)):
                argument = {"companies": "company", "calendars": "calendar", "prices": "price",
                            "actions": "action", "fundamentals": "fundamental", "news": "news"}[name]
                path = options[argument+"_archive"]
                if not path.is_file():
                    raise ValueError(argument+" archive is missing; initialize/import it explicitly first")
                stores[name] = cls(path)
            snapshots = [build_long_features(exchange=options["exchange"], symbol=symbol,
                         prediction_at=cutoff, price_source=options["price_source"],
                         action_source=options["action_source"], **stores) for symbol in symbols]
            inserted = 0
            if options["execute"]:
                store = ResearchFeatureStore(options["feature_archive"])
                store.initialize()
                for snapshot in snapshots:
                    inserted += store.save_feature(exchange=options["exchange"], symbol=snapshot["symbol"],
                        prediction_at=cutoff, feature_version=FEATURE_VERSION,
                        input_sha256=snapshot["input_sha256"],
                        source_cutoff=datetime.fromisoformat(snapshot["source_cutoff"]) if snapshot["source_cutoff"] else None,
                        features=snapshot)
        except (ValueError, TypeError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(json.dumps({"mode": "archived" if options["execute"] else "dry_run",
                          "inserted": inserted, "source_calls": 0, "mysql_writes": 0,
                          "snapshots": snapshots}, ensure_ascii=False))
