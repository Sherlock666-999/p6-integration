import json

from django.core.management.base import BaseCommand

from market.models import Instrument
from market.services.company_fundamentals import sync_fundamentals


class Command(BaseCommand):
    help = "同步上市櫃普通股的官方營收、損益、估值與股利快照。"

    def add_arguments(self, parser):
        parser.add_argument("--exchange", choices=["TWSE", "TPEX"])
        parser.add_argument("--force", action="store_true")

    def handle(self, *args, **options):
        output = sync_fundamentals(
            exchange=options["exchange"], force=options["force"],
        )
        for record in output:
            self.stdout.write(json.dumps(record, ensure_ascii=False, sort_keys=True))
