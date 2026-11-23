"""Reuse the existing official calendar provider; explicitly bounded acquisition."""

import json
from pathlib import Path

from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone

from market.providers.trading_calendar import official_calendar,TradingCalendarError
from market.services.research_calendar import ResearchCalendarStore


class Command(BaseCommand):
    help="Plan or archive annual calendars through the existing provider, not a new market-data fetcher."

    def add_arguments(self,parser):
        parser.add_argument("--archive",type=Path,required=True)
        parser.add_argument("--exchanges",nargs="+",choices=["TWSE","TPEX"],required=True)
        parser.add_argument("--years",nargs="+",type=int,required=True)
        parser.add_argument("--fetch-execute",action="store_true")

    def handle(self,*args,**options):
        years=sorted(set(options["years"]))
        exchanges=sorted(set(options["exchanges"]))
        if len(years)>3 or any(not 2000<=year<=2100 for year in years):
            raise CommandError("Calendar acquisition supports at most three explicit valid years")
        plan=[{"exchange":exchange,"year":year} for exchange in exchanges for year in years]
        inserted=0
        if options["fetch_execute"]:
            store=ResearchCalendarStore(options["archive"])
            store.initialize()
            for request in plan:
                try:
                    schedule=official_calendar(**request)
                    inserted+=store.append_calendar(schedule,observed_at=timezone.now())
                except (TradingCalendarError,ValueError) as error:
                    raise CommandError("Official calendar acquisition unavailable: "+str(error)) from error
        self.stdout.write(json.dumps({"mode":"archived" if options["fetch_execute"] else "dry_run",
            "plan":plan,"inserted":inserted,"provider_call_budget":len(plan),"mysql_writes":0}))
