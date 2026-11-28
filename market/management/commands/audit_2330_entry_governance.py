"""Review pinned 2330 forward evidence; no automatic model switching."""
import json,sqlite3
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from market.services.research_2330_entry_governance import run


class Command(BaseCommand):
    help='Fixed prospective cohort review; default is read-only. Explicit execute records audit only.'

    def add_arguments(self,p):
        p.add_argument('--root',type=Path,required=True)
        p.add_argument('--version-3')
        p.add_argument('--version-5')
        p.add_argument('--execute',action='store_true')

    def handle(self,*args,**o):
        try:
            if bool(o['version_3'])!=bool(o['version_5']):
                raise ValueError('Provide both versions or use the existing pin config')
            if o['execute'] and not getattr(settings,'INTRADAY_READ_ONLY_CACHE',False):
                raise ValueError('Read-only settings required')
            versions={3:o['version_3'],5:o['version_5']} if o['version_3'] else None
            report=run(o['root'],versions=versions,execute=o['execute'])
            self.stdout.write(json.dumps(report,ensure_ascii=False,allow_nan=False))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
            raise CommandError('Entry governance audit blocked; no model or schedule changed') from None
