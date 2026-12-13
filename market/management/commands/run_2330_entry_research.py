"""Actual-clock entry research inference; default is read-only."""
import json,sqlite3
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from market.services.research_2330_entry_runtime import run_current


class Command(BaseCommand):
    help='Score frozen entry candidates using saved current-clock facts. No HTTP, fit, order or formal DB write.'

    def add_arguments(self,p):
        p.add_argument('--root',type=Path,required=True)
        p.add_argument('--version-3',required=True)
        p.add_argument('--version-5',required=True)
        p.add_argument('--next-session-only',action='store_true',
                       help='Skip all intraday windows, including delayed scheduler starts.')
        p.add_argument('--execute',action='store_true')

    def handle(self,*args,**o):
        try:
            if o['execute'] and not getattr(settings,'INTRADAY_READ_ONLY_CACHE',False):
                raise ValueError('Existing read-only configuration required')
            result=run_current(o['root'],versions={3:o['version_3'],5:o['version_5']},
                               execute=o['execute'],next_session_only=o['next_session_only'])
            self.stdout.write(json.dumps(result,ensure_ascii=False,allow_nan=False))
        except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,ArithmeticError):
            raise CommandError('2330 entry inference blocked by local evidence; no formal model or order modified') from None
