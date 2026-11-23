from dataclasses import asdict
from datetime import date
from decimal import Decimal
import json

from django.core.management.base import BaseCommand, CommandError

from market.models import HistoricalSeriesCache
from market.services.daily_forecast_research import DailyBar, observed_sessions
from market.services.research_limit_comparison import compare_limit_strategies
from market.services.research_manifest import daily_data_manifest
from market.services.trading_costs import CostProfile


class Command(BaseCommand):
    help = "Read-only daily limit-order research; strict default blocks unknown market constraints."

    def add_arguments(self, parser):
        parser.add_argument("--cutoff", type=date.fromisoformat, required=True)
        parser.add_argument("--symbols", nargs="*")
        parser.add_argument("--source")
        parser.add_argument("--cost-version", required=True)
        parser.add_argument("--valid-from", type=date.fromisoformat, required=True)
        parser.add_argument("--valid-through", type=date.fromisoformat, required=True)
        parser.add_argument("--source-reference", required=True)
        for field in ("commission-rate", "discount-tenths", "minimum-fee", "sell-tax-rate", "slippage-bps"):
            parser.add_argument("--" + field, required=True)
        parser.add_argument("--allow-unverified-constraints", action="store_true",
                            help="Explicit research scenario only; does not establish tradability or actual fills.")
        parser.add_argument("--include-samples", action="store_true")
        parser.add_argument("--selection-cutoff", type=date.fromisoformat,
                            help="Fit a frozen conditional utility selector before this later evaluation date.")

    def handle(self, *args, **options):
        if options["selection_cutoff"] is not None and options["selection_cutoff"] <= options["cutoff"]:
            raise CommandError("Selection evaluation cutoff must follow candidate fitting cutoff")
        def decimal_text(field):
            value = options[field]
            if not isinstance(value, str) or len(value) > 32 or "e" in value.lower():
                raise ValueError("cost inputs require bounded decimal text without exponents")
            return Decimal(value)
        try:
            profile = CostProfile(options["cost_version"], options["valid_from"], options["valid_through"],
                *(decimal_text(field) for field in ("commission_rate", "discount_tenths", "minimum_fee", "sell_tax_rate", "slippage_bps")),
                options["source_reference"])
        except (ValueError, ArithmeticError) as error:
            raise CommandError("Invalid cost profile: " + str(error)) from error
        series = HistoricalSeriesCache.objects.filter(status="ok", timeframe="D", adjusted=False,
            instrument__active=True, instrument__asset_type="ordinary_stock").select_related("instrument").prefetch_related("candles")
        if options["symbols"]:
            series = series.filter(instrument__symbol__in=options["symbols"])
        if options["source"]:
            series = series.filter(source=options["source"])
        bars = {}
        sources = []
        for row in series:
            key = f"{row.instrument.exchange}:{row.instrument.symbol}"
            if key in bars:
                raise CommandError("Multiple daily series require explicit source selection")
            bars[key] = [DailyBar(key, candle.trade_date, candle.open, candle.high, candle.low, candle.close, candle.volume_shares)
                         for candle in row.candles.order_by("trade_date")]
            sources.append(dict(symbol=key, source=row.source, fetched_at=row.fetched_at.isoformat() if row.fetched_at else None))
        result = compare_limit_strategies(bars, observed_sessions(bars), cutoff=options["cutoff"], profile=profile,
            allow_unverified_constraints=options["allow_unverified_constraints"])
        if options["selection_cutoff"] is not None:
            from market.services.research_limit_selection import backtest_limit_selector
            result["limit_selection"] = backtest_limit_selector(result, evaluation_cutoff=options["selection_cutoff"])
            if not options["include_samples"]:
                result["limit_selection"].pop("decisions")
        if not options["include_samples"]:
            result.pop("samples")
        result.update(command_mode="read_only_no_provider_calls", data_manifest=daily_data_manifest(bars),
                      source_provenance=sources, cost_profile=asdict(profile))
        self.stdout.write(json.dumps(result, default=str, ensure_ascii=True))
