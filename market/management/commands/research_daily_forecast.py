import json

from django.core.management.base import BaseCommand, CommandError

from market.models import HistoricalSeriesCache
from market.services.daily_forecast_research import (
    DailyBar,
    build_samples,
    observed_sessions,
    walk_forward_evaluate,
)
from market.services.research_manifest import daily_data_manifest


class Command(BaseCommand):
    help = "以本機已保存日 K 執行唯讀 3/5 日研究回測；不抓取、不寫入資料庫。"

    def add_arguments(self, parser):
        parser.add_argument("--horizons", nargs="+", type=int, choices=[3, 5], default=[3, 5])
        parser.add_argument("--symbols", nargs="*", help="只研究指定代號；預設使用所有有日 K 的股票。")
        parser.add_argument("--include-artifacts", action="store_true")
        parser.add_argument("--source", help="Select one historical provider when multiple sources exist.")

    def handle(self, *args, **options):
        series = HistoricalSeriesCache.objects.filter(
            status=HistoricalSeriesCache.Status.OK,
            timeframe="D",
            adjusted=False,
            instrument__active=True,
            instrument__asset_type="ordinary_stock",
        ).select_related("instrument").prefetch_related("candles")
        if options["symbols"]:
            series = series.filter(instrument__symbol__in=options["symbols"])
        if options["source"]:
            series = series.filter(source=options["source"])

        bars_by_symbol = {}
        sources = set()
        provenance = []
        for row in series:
            instrument = row.instrument
            key = f"{instrument.exchange}:{instrument.symbol}"
            if key in bars_by_symbol:
                raise CommandError("Multiple eligible daily series require explicit source selection")
            sources.add(row.source)
            provenance.append({
                "symbol": key, "source": row.source, "series_id": row.pk,
                "fetched_at": row.fetched_at.isoformat() if row.fetched_at else None,
            })
            bars_by_symbol[key] = [
                DailyBar(
                    symbol=key,
                    trade_date=candle.trade_date,
                    open=candle.open,
                    high=candle.high,
                    low=candle.low,
                    close=candle.close,
                    volume_shares=candle.volume_shares,
                )
                for candle in row.candles.order_by("trade_date")
            ]

        reports = {}
        data_quality = {}
        for horizon in options["horizons"]:
            samples, quality = build_samples(bars_by_symbol, horizon=horizon)
            data_quality[str(horizon)] = quality
            result = walk_forward_evaluate(samples, observed_sessions(bars_by_symbol), horizon=horizon,
                                          include_artifacts=options["include_artifacts"])
            reports[str(horizon)] = result
        output = {
            "command_mode": "read_only_no_provider_calls",
            "source_names": sorted(sources),
            "series_adjusted": False,
            "data_manifest": daily_data_manifest(bars_by_symbol),
            "series_provenance": sorted(provenance, key=lambda row: row["symbol"]),
            "data_quality_by_horizon": data_quality,
            "reports": reports,
        }
        self.stdout.write(json.dumps(output, ensure_ascii=True, separators=(",", ":"), default=str))
