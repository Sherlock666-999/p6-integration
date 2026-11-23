import json
import time

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from market.models import Instrument, MinuteCandleSyncState
from market.services.minute_candles import _provider, _refresh_symbol, build_entry_evaluation
from market.services.stock_evaluations import process_stock_evaluations


class Command(BaseCommand):
    help = "以 Fugle 已公布的一分鐘歷史K建立保存資料並輸出時間向前回測摘要。"

    def add_arguments(self, parser):
        parser.add_argument("--symbols", nargs="+", default=["2330:TWSE", "6488:TPEX"])

    def handle(self, *args, **options):
        provider, error = _provider()
        if error:
            raise CommandError("分鐘K來源不可用：" + error)
        records = []
        for item in options["symbols"]:
            try:
                symbol, exchange = item.split(":", 1)
            except ValueError:
                raise CommandError("股票必須使用代號:市場格式，例如 2330:TWSE。") from None
            instrument = Instrument.objects.filter(
                symbol=symbol, exchange=exchange, active=True,
                asset_type=Instrument.AssetType.ORDINARY_STOCK,
            ).first()
            if instrument is None:
                raise CommandError(f"網站普通股清單找不到 {item}。")
            state, _ = MinuteCandleSyncState.objects.get_or_create(instrument=instrument)
            # Explicit operator invocation requests a fresh 90-calendar-day history pull.
            state.historical_fetched_at = None
            state.next_attempt_at = None
            state.save(update_fields=["historical_fetched_at", "next_attempt_at", "updated_at"])
            started = timezone.now()
            _refresh_symbol(instrument, provider=provider, now=started)
            state.refresh_from_db()
            if not state.historical_fetched_at:
                raise CommandError(f"{item} 分鐘歷史同步失敗：{state.last_error_code or '尚未取得資料'}。")
            result, data_as_of, _input_hash = build_entry_evaluation(instrument)
            process_stock_evaluations(limit=20)
            backtest = result.get("backtest", {})
            records.append({
                "symbol": symbol,
                "market": exchange,
                "history": {
                    "from": state.history_data_start.isoformat() if state.history_data_start else None,
                    "to": state.history_data_end.isoformat() if state.history_data_end else None,
                    "bars": state.row_count,
                },
                "latest_completed_bar": data_as_of.isoformat() if data_as_of else None,
                "result_status": result.get("status"),
                "current_rating": result.get("rating"),
                "last_session_rating": result.get("last_session_rating"),
                "confidence": result.get("confidence"),
                "missing": result.get("missing", []),
                "backtest": {
                    "rules_version": backtest.get("rules_version"),
                    "training_period": backtest.get("training_period"),
                    "out_of_sample_period": backtest.get("out_of_sample_period"),
                    "training_count": backtest.get("training_count", 0),
                    "out_of_sample_count": backtest.get("out_of_sample_count", 0),
                    "levels": backtest.get("levels", {}),
                },
            })
            time.sleep(2.1)
        self.stdout.write(json.dumps(records, ensure_ascii=False, separators=(",", ":")))
