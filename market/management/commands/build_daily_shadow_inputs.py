"""Build a bounded PIT price snapshot without upstream calls or Django DB use."""
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone

from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_features import ResearchFeatureStore
from market.services.research_shadow_inputs import build_shadow_input,FEATURE_VERSION


class Command(BaseCommand):
    help='Audit or retain completed as-of daily input snapshots; no training or source synchronization.'

    def add_arguments(self,parser):
        parser.add_argument('--prices',type=Path,required=True)
        parser.add_argument('--calendars',type=Path,required=True)
        parser.add_argument('--features',type=Path,required=True)
        parser.add_argument('--exchange',choices=['TWSE','TPEX'],required=True)
        parser.add_argument('--symbols',nargs='+',required=True)
        parser.add_argument('--source',required=True)
        parser.add_argument('--signal-at',type=datetime.fromisoformat,required=True)
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run',action='store_true')
        mode.add_argument('--execute',action='store_true')

    def handle(self,*args,**options):
        try:
            signal=options['signal_at'];_utc(signal)
            if signal>timezone.now() or not 1<=len(options['symbols'])<=50:
                raise ValueError('Future input cutoffs or excessive batches are unavailable')
            prices=ResearchPriceStore(options['prices']);calendars=ResearchCalendarStore(options['calendars'])
            store=ResearchFeatureStore(options['features'])
            if store.path in {prices.path,calendars.path}:
                raise ValueError('Daily features must use a separate archive')
            rows=[build_shadow_input(prices,calendars,exchange=options['exchange'],symbol=symbol,
                                    source=options['source'],signal_at=signal)
                  for symbol in dict.fromkeys(options['symbols'])]
            ready=[row for row in rows if row['status']=='ready']
            inserted=0
            if options['execute'] and ready:
                store.initialize()
                for row in ready:
                    inserted+=store.save_feature(exchange=row['exchange'],symbol=row['symbol'],prediction_at=signal,
                        feature_version=FEATURE_VERSION,input_sha256=row['input_sha256'],
                        source_cutoff=datetime.fromisoformat(row['source_cutoff']),features=row)
            summaries=[{key:value for key,value in row.items() if key!='provenance'} for row in rows]
            self.stdout.write(json.dumps(dict(mode='saved_inputs' if options['execute'] else 'dry_run',
                ready=len(ready),inserted=inserted,inputs=summaries,production_predictions_enabled=False)))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error) as error:
            raise CommandError('Daily shadow inputs unavailable or invalid; no prediction generated') from error
