import json

from django.core.management.base import BaseCommand

from market.models import HistoricalSeriesCache
from market.services.next_day_range_model import (
    DailyBar,
    build_range_samples,
    walk_forward_range_backtest,
)
from market.services.next_day_range_research import (
    aggregate_range_reports,
    moving_block_range_intervals,
)


class Command(BaseCommand):
    help = "以既有未調整日 K 唯讀回放 next-session-zone-v1；不抓取、不寫資料庫。"

    def add_arguments(self, parser):
        parser.add_argument("--symbols", nargs="*", help="限定股票代號；預設使用所有有日 K 的普通股。")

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
        rows = []
        all_sessions = set()
        for cache in series:
            instrument = cache.instrument
            bars = {
                candle.trade_date: DailyBar(
                    trade_date=candle.trade_date,
                    open=candle.open,
                    high=candle.high,
                    low=candle.low,
                    close=candle.close,
                )
                for candle in cache.candles.order_by("trade_date")
            }
            all_sessions.update(bars)
            rows.append((f"{instrument.exchange}:{instrument.symbol}", bars))
        sessions = sorted(all_sessions)
        cutoff = sessions[int(len(sessions) * 0.7)] if len(sessions) >= 2 else None
        reports = []
        oos_samples = []
        for symbol, bars in rows:
            report = walk_forward_range_backtest(
                bars,
                sessions,
                out_of_sample_start=cutoff,
            )
            reports.append((symbol, report))
            if cutoff is not None:
                samples, _missing = build_range_samples(bars, sessions)
                oos_samples.extend(
                    sample for sample in samples if sample["signal_date"] >= cutoff
                )
        aggregate = aggregate_range_reports(reports)
        aggregate["shared_oos_cutoff"] = cutoff.isoformat() if cutoff else None
        aggregate["uncertainty_95_moving_10_session_blocks"] = moving_block_range_intervals(oos_samples)
        output = {
            "command_mode": "read_only_no_provider_calls",
            "source_names": sorted({cache.source for cache in series}),
            "series_adjusted": False,
            "observed_sessions": len(sessions),
            "data_from": sessions[0].isoformat() if sessions else None,
            "data_to": sessions[-1].isoformat() if sessions else None,
            "aggregate": aggregate,
        }
        self.stdout.write(json.dumps(output, ensure_ascii=True, separators=(",", ":"), default=str))
