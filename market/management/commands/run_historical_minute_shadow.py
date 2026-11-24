"""Explicit current minute proxy scores; default dry-run."""
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from django.core.management.base import BaseCommand,CommandError
from market.services.research_historical_minute_shadow import run_score


class Command(BaseCommand):
    help='Score one pinned historical minute model from a real current original receipt or M1 snapshot; no fetch, fit or order.'

    def add_arguments(self,p):
        p.add_argument('--root',type=Path,required=True)
        p.add_argument('--horizon',type=int,choices=(3,5),required=True)
        p.add_argument('--version',required=True)
        p.add_argument('--signal-at',type=datetime.fromisoformat,required=True)
        p.add_argument('--execute',action='store_true')
        p.add_argument('--use-historical-warmup',action='store_true')

    def handle(self,*args,**o):
        try:
            result=run_score(o['root'],horizon=o['horizon'],version=o['version'],
                signal_at=o['signal_at'],execute=o['execute'],use_historical_warmup=o['use_historical_warmup'])
            self.stdout.write(json.dumps(result,ensure_ascii=False,allow_nan=False))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
            raise CommandError('Minute proxy score unavailable; no order or model published') from None
