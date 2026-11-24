"""Settle retained minute scores, separately from M1 cash labels."""
import json
from pathlib import Path
import sqlite3
from django.core.management.base import BaseCommand,CommandError
from market.services.research_historical_minute_settlement import run_settlement


class Command(BaseCommand):
    help='Audit/append historical minute proxy outcomes; no API calls or model fits.'

    def add_arguments(self,p):
        p.add_argument('--root',type=Path,required=True)
        p.add_argument('--execute',action='store_true')

    def handle(self,*args,**o):
        try:
            self.stdout.write(json.dumps(run_settlement(o['root'],execute=o['execute']),ensure_ascii=False,allow_nan=False))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
            raise CommandError('Minute proxy settlement unavailable; no production model changed') from None
