"""Read existing Django snapshots and archive newly observed financial versions."""

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.utils import timezone

from market.models import CompanyFundamentalSnapshot
from market.services.research_fundamentals import ResearchFundamentalStore
from market.services.research_snapshot_import import snapshot_releases


class Command(BaseCommand):
    help = "Read cached fundamentals and plan or archive conservative new observations."

    def add_arguments(self, parser):
        parser.add_argument("--archive", required=True, type=Path)
        parser.add_argument("--exchange", required=True, choices=["TWSE", "TPEX"])
        parser.add_argument("--symbols", required=True, nargs="+")
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--execute", action="store_true")
        mode.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        observed_at = timezone.now()
        snapshots = CompanyFundamentalSnapshot.objects.filter(
            instrument__exchange=options["exchange"],
            instrument__symbol__in=options["symbols"], status="ready",
        ).select_related("instrument").order_by("instrument__symbol")
        releases, summary = [], []
        for snapshot in snapshots:
            rows, missing = snapshot_releases(snapshot, observed_at=observed_at)
            releases.extend(rows)
            summary.append({
                "symbol": snapshot.instrument.symbol, "release_rows": len(rows),
                "missing": missing,
                "snapshot_fetched_at": snapshot.fetched_at.isoformat() if snapshot.fetched_at else None,
            })
        inserted = 0
        if options["execute"]:
            archive = ResearchFundamentalStore(options["archive"])
            archive.initialize()
            inserted = archive.append_releases(releases)
        found = {row["symbol"] for row in summary}
        self.stdout.write(json.dumps({
            "status": "archived" if options["execute"] else "dry_run",
            "observed_at": observed_at.isoformat(), "inserted": inserted,
            "symbols": summary, "missing_symbols": sorted(set(options["symbols"]) - found),
            "announcement_time_status": "unknown",
        }, ensure_ascii=True))
