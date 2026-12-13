"""Run the current 2330 minute research slot only; default plan."""
import json
from pathlib import Path
import sqlite3
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from market.services.research_historical_minute_cycle import run_cycle


class Command(BaseCommand):
    help='Current clock minute acquisition/score or postclose settlement; no fitting or publication.'

    def add_arguments(self,p):
        p.add_argument('--root',type=Path,required=True)
        p.add_argument('--version-3',required=True)
        p.add_argument('--version-5',required=True)
        p.add_argument('--permission-file',type=Path,required=True)
        p.add_argument('--execute',action='store_true')
        p.add_argument('--single-m1-slot',action='store_true',
            help='Only collect for the 10:30 M1 signal; skip all other clocks and historical fetching.')

    def handle(self,*args,**o):
        try:
            if o['execute'] and not getattr(settings,'INTRADAY_READ_ONLY_CACHE',False):
                raise ValueError('Read-only settings required')
            self.stdout.write(json.dumps(run_cycle(o['root'],versions={3:o['version_3'],5:o['version_5']},
                permission_file=o['permission_file'],execute=o['execute'],single_m1_slot=o['single_m1_slot']),
                ensure_ascii=False,allow_nan=False))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
            raise CommandError('Current minute cycle failed safely; no production model published') from None
