"""Read-only coverage check; intentionally no --execute, provider or training path."""
from datetime import date, datetime, timezone
import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from market.services.focus_readiness import audit_inputs


class Command(BaseCommand):
    help = "Inspect existing issuer-scoped evidence only; never publish or request market data."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--session", required=True, type=date.fromisoformat, help="Target TWSE date")
        parser.add_argument("--cutoff", type=datetime.fromisoformat, help="Non-future ISO timestamp with zone")

    def handle(self, *args, **options):
        now = datetime.now(timezone.utc)
        try:
            result = audit_inputs(settings.V3_RESEARCH_ROOT, session=options["session"],
                                  cutoff=options["cutoff"] or now, now=now, api_key=settings.FUGLE_API_KEY)
        except (OSError, ValueError, OverflowError):
            raise CommandError("Check the existing private work directory, dates and time zone.") from None
        self.stdout.write(json.dumps(result, ensure_ascii=False, allow_nan=False))
