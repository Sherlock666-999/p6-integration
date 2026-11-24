"""Fit separate frozen 2330 entry research candidates, never the formal registry."""
from datetime import date,datetime
import json,sqlite3
from pathlib import Path
from django.core.management.base import BaseCommand,CommandError
from market.services.research_2330_entry_training import run_training


class Command(BaseCommand):
    help='Read-only preflight or explicit offline matched-cohort research fit; no HTTP or production writes.'

    def add_arguments(self,p):
        p.add_argument('--root',type=Path,required=True)
        p.add_argument('--since',type=date.fromisoformat,required=True)
        p.add_argument('--until',type=date.fromisoformat,required=True)
        p.add_argument('--as-of',type=datetime.fromisoformat,required=True)
        p.add_argument('--horizon',type=int,choices=(3,5),required=True)
        p.add_argument('--execute',action='store_true')
        p.add_argument('--confirm-local-research-use',action='store_true')

    def handle(self,*args,**o):
        try:
            result=run_training(o['root'],since=o['since'],until=o['until'],as_of=o['as_of'],
                horizon=o['horizon'],execute=o['execute'],confirmed=o['confirm_local_research_use'])
            self.stdout.write(json.dumps(result,ensure_ascii=False,allow_nan=False))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
            raise CommandError('2330 entry research blocked by local data or validation; no formal model modified') from None
