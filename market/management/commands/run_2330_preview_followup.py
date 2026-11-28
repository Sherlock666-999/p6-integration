"""Bounded follow-up of the pre-open 11/30 research comparison."""
from datetime import date, datetime, time, timezone
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test.utils import override_settings

from market.providers.intraday import IntradayProviderError
from market.providers.minute_candles import FugleMinuteCandleProvider
from market.services.fugle_minute_permission import reviewed_minute_permission
from market.services.fugle_readonly_control import configured_control
from market.services.research_2330_entry_runtime import context_for_horizon
from market.services.research_2330_entry_settlement import _day_minutes, evaluate
from market.services.research_2330_next_preview import read_preview, read_reference_prices
from market.services.research_minute_source import ResearchMinuteSourceStore, validate_packet
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI

ENTRY = date(2026, 11, 30)
ENDPOINTS = (ENTRY, date(2026, 12, 2), date(2026, 12, 4))
GRANT = "v3-2330-preview-followup-permission.reviewed.json"


class Command(BaseCommand):
    help = "Check or run the three authorized after-close 2330 research follow-up dates."

    def add_arguments(self, parser):
        parser.add_argument("--root", type=Path, required=True)
        parser.add_argument("--execute", action="store_true")

    def handle(self, *args, **options):
        root = options["root"].resolve()
        now = datetime.now(timezone.utc)
        local = now.astimezone(TAIPEI)
        if not getattr(settings, "INTRADAY_READ_ONLY_CACHE", False):
            raise CommandError("Read-only acceptance settings required")
        grant = root / GRANT
        result = dict(research_only=True, servable=False, date=local.date().isoformat(), requests=0, outcomes=[])
        if options["execute"] and (local.date() not in ENDPOINTS or local.time() < time(19, 55)):
            self.stdout.write(json.dumps(dict(result, status="outside_authorized_window")))
            return
        try:
            permission = reviewed_minute_permission(settings.FUGLE_API_KEY, grant, now=now)
            control = configured_control(settings.FUGLE_API_KEY)
            if control is None or not control.path.is_file():
                raise ValueError("Shared account ledger missing")
        except (OSError, ValueError, TypeError, KeyError):
            self.stdout.write(json.dumps(dict(result, status="blocked_source_permission")))
            return
        # Read the frozen pre-open artifacts as of their original research window.
        reference_cutoff = datetime.combine(ENTRY, time(8, 59), TAIPEI)
        preview = read_preview(root, as_of=reference_cutoff)
        references = read_reference_prices(root, preview, as_of=reference_cutoff) if preview else None
        if not preview or not references or preview["target_date"] != ENTRY.isoformat():
            raise CommandError("Frozen pre-open evidence missing or changed")
        if not options["execute"]:
            self.stdout.write(json.dumps(dict(result, status="ready_to_schedule", endpoints=list(map(str, ENDPOINTS)))))
            return
        day = local.date()
        try:
            _, bars, _ = _day_minutes(root, day, now)
        except (OSError, ValueError, KeyError, TypeError):
            bars = []
        result["source_status"] = "original_minutes_already_present"
        if not bars:
            attempt = root / f"v3-2330-preview-minute-attempt-{day}.json"
            try:
                with attempt.open("x", encoding="utf-8") as stream:
                    json.dump({"attempted_at": now.isoformat(), "market_date": day.isoformat()}, stream)
            except FileExistsError:
                result["source_status"] = "already_attempted_today"
            else:
                try:
                    with override_settings(FUGLE_M1_MINUTE_PERMISSION_FILE=grant):
                        receipt = FugleMinuteCandleProvider(settings.FUGLE_API_KEY).fetch_intraday_receipt()
                    result["requests"] = 1
                    market_day, _, complete = validate_packet(receipt, now=datetime.now(timezone.utc))
                    if market_day != day:
                        raise ValueError("Fugle market date differs from target date")
                    result["source"] = ResearchMinuteSourceStore(root / "v3-cached-minute-observations.sqlite3").ingest(
                        receipt, permission_sha256=permission["sha256"])
                    result["source_status"] = "received_266_bars" if len(complete) == 266 else "received_incomplete_session"
                except IntradayProviderError as error:
                    result.update(source_status=error.code, retry_after_seconds=error.retry_after_seconds,
                                  requests=int(bool(getattr(error, "fugle_request_attempted", False))))
                except (OSError, ValueError, KeyError, TypeError):
                    result["source_status"] = "invalid_or_unavailable_original_receipt"
        cutoff = datetime.now(timezone.utc)
        signal = datetime.fromisoformat(preview["created_at"])
        anchor = date.fromisoformat(preview["price_session"])
        cache = {}
        for row in references["rows"]:
            h = row["horizon"]
            context = context_for_horizon(root, "next_session", signal, h, price_session=anchor)
            if context["entry_date"] != ENTRY.isoformat() or context["exit_date"] != row["exit_date"]:
                raise CommandError("Frozen holding period changed")
            for scenario, price in (("frozen_wait", None), ("exploratory", row["exploratory_price"]),
                                    ("fixed_discount", row["fixed_discount_price"])):
                if scenario != "frozen_wait" and price is None:
                    continue
                record = dict(signal_at=preview["created_at"], created_at=preview["created_at"], horizon=h,
                              slot="next_session", input_sha256=preview["input_sha256"], context=context,
                              output={"limit_scenario": dict(status="research_candidate" if price else "wait",
                                       candidate_price=price, strategy="2330-adaptive-price-policy-v2")})
                outcome = evaluate(root, record, cutoff, cache, price_session=anchor)
                result["outcomes"].append(dict(horizon=h, scenario=scenario, price=price, outcome=outcome))
        result.update(status="followup_checked", checked_at=cutoff.isoformat(), preview_sha256=sha(preview))
        path = root / f"v3-2330-preview-followup-{cutoff.strftime('%Y%m%dT%H%M%S%f')}.json"
        with path.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        self.stdout.write(json.dumps(result, ensure_ascii=False, allow_nan=False))
