import json

from django.core.management.base import BaseCommand, CommandError

from market.services.entry_market_data import backfill_recent_institutional_flows


class Command(BaseCommand):
    help = "補入官方上市櫃三大法人最近數個交易日，供首次綜合評級建立基準。"

    def add_arguments(self, parser):
        parser.add_argument("--sessions", type=int, default=5)

    def handle(self, *args, **options):
        sessions = options["sessions"]
        if not 1 <= sessions <= 10:
            raise CommandError("sessions 必須介於 1–10。")
        result = backfill_recent_institutional_flows(trading_sessions=sessions)
        for row in result:
            self.stdout.write(json.dumps(row, ensure_ascii=False))
