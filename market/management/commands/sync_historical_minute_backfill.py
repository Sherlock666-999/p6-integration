"""Controlled historical minute acquisition; default no network or writes."""
from datetime import date, datetime, timezone
import json
from pathlib import Path
import sqlite3

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test.utils import override_settings
from market.providers.minute_candles import FugleMinuteCandleProvider
from market.services.fugle_minute_permission import reviewed_minute_permission, record_historical_permission
from market.services.fugle_readonly_control import configured_control
from market.services.research_historical_minute_backfill import root_path,run_backfill


class Command(BaseCommand):
    help='Plan/fetch missing historical 2330 minute sessions under the existing account ledger.'

    def add_arguments(self,p):
        p.add_argument('--root',type=Path,required=True)
        p.add_argument('--since',type=date.fromisoformat,required=True)
        p.add_argument('--until',type=date.fromisoformat,required=True)
        p.add_argument('--permission-file',type=Path)
        p.add_argument('--existing-minute-permission',type=Path)
        p.add_argument('--confirm-reviewed-historical-use',action='store_true')
        p.add_argument('--max-requests',type=int,default=8)
        p.add_argument('--execute',action='store_true')

    def handle(self,*args,**o):
        try:
            root=root_path(o['root'])
            kwargs=dict(first=o['since'],last=o['until'],max_requests=o['max_requests'])
            if not o['execute']:
                result=run_backfill(root,**kwargs)
            else:
                if not getattr(settings,'INTRADAY_READ_ONLY_CACHE',False):
                    raise ValueError('Existing read-only settings required')
                grant=o['permission_file'] or root/'v3-historical-minute-permission.reviewed.json'
                if grant.parent.resolve()!=root:
                    raise ValueError('Keep reviewed scope inside the private root')
                now=datetime.now(timezone.utc)
                api_key=settings.FUGLE_API_KEY
                control=configured_control(api_key)
                if control is None or not control.path.is_file():
                    raise ValueError('Existing account ledger required')
                # Recording a new scope is a separate explicit operator action;
                # subsequent runs reuse it and cannot silently renew it.
                if o['confirm_reviewed_historical_use']:
                    existing=o['existing_minute_permission'] or root/'v3-m1-minute-permission.reviewed.json'
                    permission=record_historical_permission(api_key,existing,grant,confirmed=True,now=now)
                else:
                    permission=reviewed_minute_permission(api_key,grant,now=now,historical=True)
                with override_settings(FUGLE_HISTORICAL_MINUTE_PERMISSION_FILE=grant):
                    result=run_backfill(root,**kwargs,execute=True,
                        provider=FugleMinuteCandleProvider(api_key),permission_sha256=permission['sha256'],
                        spacing=control.options['spacing_seconds'])
            self.stdout.write(json.dumps(result,ensure_ascii=False,allow_nan=False))
        except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,ArithmeticError):
            raise CommandError('Historical backfill blocked by local scope, source, or calendar evidence; no production writes') from None
