"""Bounded opt-in acquisition of reviewed free public feeds into research SQLite."""

from collections import Counter
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.providers.research_official import OfficialResearchProvider, SOURCES
from market.services.research_public_feeds import ResearchPublicFeedStore, sync_official_feed


class Command(BaseCommand):
    help = "Default dry-run. At most four requests; no credentials or MySQL writes."

    def add_arguments(self, parser):
        parser.add_argument("--archive", type=Path, required=True)
        parser.add_argument("--sources", nargs="+", choices=sorted(SOURCES), required=True)
        parser.add_argument("--fetch-execute", action="store_true")

    def handle(self, *args, **options):
        keys = sorted(set(options["sources"]))
        if len(keys)>4:raise CommandError('At most four reviewed source requests per invocation')
        report = {"mode": "dry_run", "plan": [{"source_key": key, **SOURCES[key]} for key in keys],
                  "request_budget": len(keys), "mysql_writes": 0, "results": []}
        if options["fetch_execute"]:
            store = ResearchPublicFeedStore(options["archive"])
            store.initialize()
            provider = OfficialResearchProvider()
            report["mode"] = "research_acquisition"
            for key in keys:
                try:
                    report["results"].append(sync_official_feed(store, source_key=key, provider=provider))
                except (ValueError, TypeError, KeyError) as error:
                    raise CommandError("Official research input or commit rejected; prior data retained") from error
            report["source_status"] = store.status()
        report["outcome_counts"] = dict(Counter(row["status"] for row in report["results"]))
        self.stdout.write(json.dumps(report, ensure_ascii=False))
        if any(row["status"] == "failed" for row in report["results"]):
            raise CommandError("One or more official sources failed; see sanitized result and retry state")
