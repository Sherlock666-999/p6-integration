"""Append bounded long research labels from explicit retained source archives."""
from datetime import date, datetime
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand, CommandError
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_long_label_producer import run_long_label_producer
from market.services.research_long_labels import ResearchLongLabelStore
from market.services.research_price_store import ResearchPriceStore
from market.services.research_return_adapters import action_store_type, evidence_store_type
from market.services.research_target_contracts import decode_profile


class Command(BaseCommand):
    help="Default dry-run; fixed TWSE:2330, 126/252 sessions and 1000 shares. Read retained evidence only; never fetch, fit or publish."

    def add_arguments(self, parser):
        for name in ("price","calendar","action","evidence","label"):
            parser.add_argument("--"+name+"-archive",type=Path,required=True,help="Explicit independent retained SQLite archive")
        parser.add_argument("--signal-dates",nargs="+",required=True,help="1..200 distinct YYYY-MM-DD decision dates (20:00 Taipei)")
        parser.add_argument("--as-of",required=True,help="Timezone-aware source knowledge cutoff; cannot be in the future")
        parser.add_argument("--horizon",type=int,choices=(126,252),help="Process only this holding period. Default processes both.")
        for name in ("price-source","action-source","constraint-source","benchmark-symbol","benchmark-source"):
            parser.add_argument("--"+name,required=True,help="Exact retained source/identity; no provider substitution or network fallback")
        parser.add_argument("--benchmark-exchange",choices=["TWSE","TPEX"],required=True)
        parser.add_argument("--cost-profile",type=Path,required=True,
            help="JSON CostProfile with explicit version, validity, fees, taxes, slippage, source_reference, ordinary trade type and reviewed tick_rule_version")
        parser.add_argument("--execute",action="store_true",help="Append ready labels and blocked/restored states under one frozen archive contract")

    def handle(self,*args,**options):
        try:
            if options["cost_profile"].stat().st_size>20_000:
                raise ValueError("Cost profile exceeds the explicit input budget")
            profile=decode_profile(json.loads(options["cost_profile"].read_text(encoding="utf-8")))
            result=run_long_label_producer(ResearchPriceStore(options["price_archive"]),
                ResearchCalendarStore(options["calendar_archive"]),
                action_store_type(options["action_source"])(options["action_archive"]),
                evidence_store_type(options["constraint_source"])(options["evidence_archive"]),
                ResearchLongLabelStore(options["label_archive"]),
                signal_dates=[date.fromisoformat(value) for value in options["signal_dates"]],
                as_of=datetime.fromisoformat(options["as_of"]),profile=profile,
                horizon_sessions=options["horizon"],execute=options["execute"],
                **{key:options[key] for key in ("price_source","action_source","constraint_source","benchmark_exchange",
                                               "benchmark_symbol","benchmark_source")})
        except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,ArithmeticError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(json.dumps(result,ensure_ascii=False))
