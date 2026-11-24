"""Offline pin and scope preflight for the minute proxy job."""
import json,sqlite3
from pathlib import Path
from django.core.management.base import BaseCommand,CommandError
from market.services.research_historical_minute_proxy_setup import prepare


class Command(BaseCommand):
    help='Verify pinned versions and next-session warmup. Explicit confirmation may record a separate local intraday scope.'

    def add_arguments(self,p):
        p.add_argument('--root',type=Path,required=True)
        p.add_argument('--version-3',required=True)
        p.add_argument('--version-5',required=True)
        p.add_argument('--confirm-intraday-access-and-private-retention',action='store_true')

    def handle(self,*args,**o):
        try:
            result=prepare(o['root'],versions={3:o['version_3'],5:o['version_5']},
                confirm=o['confirm_intraday_access_and_private_retention'])
            self.stdout.write(json.dumps(result,ensure_ascii=False,allow_nan=False))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
            raise CommandError('Minute proxy setup blocked: verify existing historical scope, account ledger, current intraday scope and local archive; no HTTP request') from None
