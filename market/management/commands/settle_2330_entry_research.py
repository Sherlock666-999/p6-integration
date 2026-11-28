"""Mature saved 2330 research predictions; default is read-only."""
import json,sqlite3
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from market.services.research_2330_entry_settlement import run_settlement


class Command(BaseCommand):
    help='Evaluate immutable prospective entry scores using original retained evidence only.'

    def add_arguments(self,p):
        p.add_argument('--root',type=Path,required=True)
        p.add_argument('--execute',action='store_true')
        p.add_argument('--reconcile-learning',action='store_true',
            help='Re-evaluate the bounded next-session learning cohort from retained evidence; no network.')

    def handle(self,*args,**o):
        try:
            if o['execute'] and not getattr(settings,'INTRADAY_READ_ONLY_CACHE',False):
                raise ValueError('Read-only settings required')
            result=run_settlement(o['root'],execute=o['execute'],reconcile_learning=o['reconcile_learning'])
            self.stdout.write(json.dumps(result,ensure_ascii=False,allow_nan=False))
        except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,ArithmeticError):
            raise CommandError('Entry research settlement blocked; no formal predictions or model modified') from None
