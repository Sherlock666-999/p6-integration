"""Train a separate historical cache bootstrap model, never M1/production."""
import json
from datetime import date, datetime
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand, CommandError
from market.services.research_historical_minute_bootstrap import run_historical_bootstrap


class Command(BaseCommand):
    help = 'Audit/fit 2330 retrospective minute-cache research only; default dry-run.'
    def add_arguments(self, parser):
        parser.add_argument('--root', type=Path, required=True)
        parser.add_argument('--since', type=date.fromisoformat, required=True)
        parser.add_argument('--until', type=date.fromisoformat, required=True)
        parser.add_argument('--as-of', type=datetime.fromisoformat, required=True)
        parser.add_argument('--horizon', type=int, choices=(3,5), required=True)
        parser.add_argument('--use-historical-backfill', action='store_true')
        parser.add_argument('--execute', action='store_true')
        parser.add_argument('--confirm-local-research-use', action='store_true')
    def handle(self, *args, **o):
        try:
            result = run_historical_bootstrap(o['root'], since=o['since'], until=o['until'],
                as_of=o['as_of'], horizon=o['horizon'], execute=o['execute'],
                local_research_use_confirmed=o['confirm_local_research_use'],
                use_historical_backfill=o['use_historical_backfill'])
            self.stdout.write(json.dumps(result, ensure_ascii=False, allow_nan=False))
        except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, ArithmeticError):
            raise CommandError('Historical research bootstrap failed; no production or M1 model modified') from None
