"""Read the independent news evidence as it was available at a real cutoff."""
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from market.services.news_intelligence import research_snapshot, utc_now


class Command(BaseCommand):
    help = "Export research-eligible local news and observed coverage at an explicit cutoff."
    requires_system_checks = []

    def add_arguments(self,parser):
        parser.add_argument("--symbol",required=True)
        parser.add_argument("--market",choices=("TWSE","TPEX"),required=True)
        parser.add_argument("--as-of",required=True)
        parser.add_argument("--days",choices=(1,3,7,14,30),type=int,default=7)

    def handle(self,*args,**options):
        symbol=options["symbol"].upper()
        if not re.fullmatch(r"[A-Z0-9.-]{1,12}",symbol):
            raise CommandError("Invalid symbol")
        try:
            cutoff=datetime.fromisoformat(options["as_of"])
            if cutoff.utcoffset() is None or cutoff>utc_now():
                raise ValueError("Expected a real cutoff with an explicit timezone")
            path=Path(settings.BASE_DIR)/"work"/"news-intelligence-v1.sqlite3"
            result=research_snapshot(path,options["market"],symbol,cutoff,days=options["days"])
        except (OSError,ValueError,sqlite3.Error) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(json.dumps(result,ensure_ascii=False))
