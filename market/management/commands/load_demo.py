from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from market.models import Instrument, QuoteCache
from market.providers.demo import DemoProvider


class Command(BaseCommand):
    help = "明確載入固定 DemoProvider 普通股主檔與示範報價；不建立歷史資料。"

    @transaction.atomic
    def handle(self, *args, **options):
        now = timezone.now()
        provider = DemoProvider()
        instruments = quotes = 0
        for item in provider.quotes():
            instrument, created = Instrument.objects.get_or_create(
                exchange=item["exchange"], symbol=item["symbol"],
                defaults={
                    "name": item["name"],
                    "asset_type": Instrument.AssetType.ORDINARY_STOCK,
                    "currency": "TWD",
                    "lot_size": 1000,
                    "active": True,
                },
            )
            instruments += int(created)
            _, created = QuoteCache.objects.get_or_create(
                instrument=instrument,
                source=provider.name,
                data_mode=provider.data_mode,
                defaults={
                    "price": item["price"],
                    "trade_date": None,
                    "last_trade_at": None,
                    "provider_asof": None,
                    "fetched_at": now,
                    "expires_at": None,
                    "last_attempt_at": now,
                    "status": QuoteCache.Status.OK,
                    "market_state": QuoteCache.MarketState.UNKNOWN,
                },
            )
            quotes += int(created)
        self.stdout.write(self.style.SUCCESS(
            f"DemoProvider 載入完成：新增 {instruments} 檔主檔、{quotes} 筆示範報價；未建立日歷史。"
        ))
