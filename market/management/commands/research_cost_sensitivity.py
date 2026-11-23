from dataclasses import asdict
from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.services.research_cost_sensitivity import compare_cost_scenarios
from market.services.trading_costs import CostProfile


class Command(BaseCommand):
    help = "Compare explicit cost scenarios from local assumed executions; no DB or provider calls."

    def add_arguments(self, parser):
        parser.add_argument("--input", type=Path, required=True)

    def handle(self, *args, **options):
        with options["input"].open("rb") as handle:
            raw = handle.read(20_000_001)
        if len(raw) > 20_000_000:
            raise CommandError("Cost scenario input exceeds 20 MB")

        def decimal_text(value):
            if not isinstance(value, str) or len(value) > 32 or "e" in value.lower():
                raise ValueError("financial inputs require bounded decimal text without exponents")
            return Decimal(value)

        try:
            data = json.loads(raw)
            if not 1 <= len(data["profiles"]) <= 20 or len(data["trades"]) > 50_000:
                raise ValueError("scenario or trade count exceeds research limits")
            profiles = []
            for row in data["profiles"]:
                row = dict(row)
                for field in ("commission_rate", "discount_tenths", "minimum_fee", "sell_tax_rate", "slippage_bps"):
                    row[field] = decimal_text(row[field])
                for field in ("valid_from", "valid_through"):
                    row[field] = date.fromisoformat(row[field])
                profiles.append(CostProfile(**row))
            trades = []
            for row in data["trades"]:
                row = dict(row)
                for field in ("entry_price", "exit_price"):
                    row[field] = decimal_text(row[field])
                for field in ("entry_date", "exit_date"):
                    row[field] = date.fromisoformat(row[field])
                trades.append(row)
            result = compare_cost_scenarios(trades, profiles)
        except (KeyError, ValueError, TypeError, ArithmeticError) as error:
            raise CommandError("Invalid research cost input: " + str(error)) from error
        result.update(input_sha256=hashlib.sha256(raw).hexdigest(),
                      profiles=[asdict(profile) for profile in profiles],
                      declared_input_context=data.get("context", {}))
        self.stdout.write(json.dumps(result, default=str, ensure_ascii=True))
