"""Archive existing ordinary-stock minutes; no provider or formal SQL writes."""
from datetime import date
from pathlib import Path
import json,sqlite3
from django.core.management.base import BaseCommand,CommandError
from market.models import MinuteCandle,Instrument
from market.services.research_price_store import ResearchPriceStore
from market.services.research_minute_cache import preserve_minute_batch
from django.utils import timezone
from django.db import DatabaseError

class Command(BaseCommand):
    help='Default dry-run. TWSE2330 only, at most 31 days/10000 bars; actual research observation time, never historical PIT.'
    def add_arguments(self,p):
        p.add_argument('--archive',type=Path,required=True)
        p.add_argument('--since',type=date.fromisoformat,required=True);p.add_argument('--until',type=date.fromisoformat,required=True)
        mode=p.add_mutually_exclusive_group();mode.add_argument('--execute',action='store_true');mode.add_argument('--dry-run',action='store_true')
    def handle(self,*args,**o):
        now=timezone.localtime(timezone.now(),timezone.get_fixed_timezone(480))
        if o['since']>o['until'] or (o['until']-o['since']).days>31 or o['until']>now.date():
            raise CommandError('Select an ordered past/current window of at most 31 days')
        try:
            instrument=Instrument.objects.filter(exchange='TWSE',symbol='2330',asset_type='ordinary_stock',active=True).first()
            if instrument is None:raise CommandError('Reviewed ordinary TWSE2330 instrument missing')
            rows=MinuteCandle.objects.filter(instrument=instrument,trade_date__range=(o['since'],o['until'])).order_by('started_at').values(
                'started_at','trade_date','source','completed','open','high','low','close','volume_lots')
            # One server SELECT streams the local source; no original vendor receipt is invented.
            retained=list(rows[:10001].iterator(chunk_size=500))
            if len(retained)>10000:raise ValueError('Minute row budget exceeded')
            result=preserve_minute_batch(ResearchPriceStore(o['archive']),retained,exchange='TWSE',symbol='2330',
                since=o['since'],until=o['until'],execute=o['execute'])
        except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,DatabaseError):
            raise CommandError('Cached minute evidence invalid or research journal unavailable; no formal writes') from None
        self.stdout.write(json.dumps(result,ensure_ascii=False))
