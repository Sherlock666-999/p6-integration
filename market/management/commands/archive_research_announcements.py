"""Read existing official announcements into the independent news archive."""

import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from hashlib import sha256

from django.core.management.base import BaseCommand
from django.utils import timezone

from market.models import CompanyAnnouncement
from market.services.research_announcements import announcement_observation, analysis_version
from market.services.research_news import ResearchNewsStore


class Command(BaseCommand):
    help = "Plan or archive cached official announcement metadata using existing evidence rules."

    def add_arguments(self, parser):
        parser.add_argument("--archive", type=Path, required=True)
        parser.add_argument("--exchange", choices=["TWSE", "TPEX"], required=True)
        parser.add_argument("--symbols", nargs="+", required=True)
        parser.add_argument("--days", type=int, choices=range(1, 31), default=7)
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--execute", action="store_true")
        mode.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        now = timezone.now()
        rows = CompanyAnnouncement.objects.filter(
            exchange=options["exchange"], symbol__in=options["symbols"],
            published_at__gte=now-timedelta(days=options["days"]), published_at__lte=now,
        ).order_by("published_at", "pk")
        version = analysis_version()
        observations = [announcement_observation(row, observed_at=now, version=version) for row in rows]
        inserted = 0
        if options["execute"]:
            store = ResearchNewsStore(options["archive"])
            store.initialize()
            existing = {}
            for symbol in set(options["symbols"]):
                for item in store.news_as_of(exchange=options["exchange"], symbol=symbol, prediction_at=now):
                    existing[(symbol, item["event_id"], item["source"])] = item
            revised = []
            for item in observations:
                prior = existing.get((item.symbol, item.event_id, item.source))
                if prior:
                    unchanged = all(prior[key] == item.metadata()[key] for key in (
                        "evidence_sha256", "analysis_version", "claim_status",
                        "evidence_level", "baseline_score", "published_at", "source_url_sha256",
                    ))
                    revision = prior["revision"] if unchanged else (
                        item.revision + "." + sha256(prior["revision"].encode()).hexdigest())
                    item = replace(item, revision=revision)
                revised.append(item)
            inserted = store.append_news(revised)
        self.stdout.write(json.dumps({
            "status": "archived" if options["execute"] else "dry_run",
            "observed_at": now.isoformat(), "events": len(observations),
            "inserted": inserted, "analysis_version": version,
            "directional_events": sum(item.baseline_score is not None for item in observations),
            "evidence_levels": {
                level: sum(item.evidence_level == level for item in observations)
                for level in ("strong", "medium", "weak", "insufficient")
            },
        }))
