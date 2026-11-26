"""Audit or recover only missing completed 2330 official daily observations."""
import json,sqlite3
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from market.services.research_2330_daily_recovery import run


class Command(BaseCommand):
    help='Audit 21 completed trading sessions; explicit offline recovery with no HTTP or MySQL writes.'

    def add_arguments(self,p):
        p.add_argument('--root',type=Path,required=True)
        p.add_argument('--raw-root',type=Path)
        mode=p.add_mutually_exclusive_group()
        mode.add_argument('--dry-run',action='store_true')
        mode.add_argument('--execute',action='store_true')

    def handle(self,*args,**o):
        try:
            if o['execute'] and not getattr(settings,'INTRADAY_READ_ONLY_CACHE',False):
                raise ValueError('Read-only settings required')
            result=run(o['root'],raw_root=o['raw_root'],execute=o['execute'])
            self.stdout.write(json.dumps(result,ensure_ascii=False,allow_nan=False))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
            raise CommandError('2330 warmup recovery rejected; inspect private archives and original receipts') from None
