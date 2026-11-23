"""Build isolated intraday inputs; never train, infer, fetch, or fabricate labels."""
from pathlib import Path
from datetime import datetime
import json,sqlite3
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_features import ResearchFeatureStore
from market.services.research_intraday_inputs import build_intraday_input,FEATURE_VERSION


class Command(BaseCommand):
    help='TWSE2330 10:30/11:30/12:30 input snapshot; default dry-run, no 3/5-day label or training claim.'
    def add_arguments(self,p):
        p.add_argument('--source',choices=['cached-minute:FugleMinuteCandleProvider','FugleMinuteCandleProvider'],default='cached-minute:FugleMinuteCandleProvider')
        for name in ('prices','calendars','features'):p.add_argument('--'+name,type=Path,required=True)
        p.add_argument('--signal-at',type=datetime.fromisoformat,required=True)
        modes=p.add_mutually_exclusive_group();modes.add_argument('--dry-run',action='store_true');modes.add_argument('--execute',action='store_true')
    def handle(self,*args,**o):
        try:
            signal=o['signal_at'];_utc(signal)
            if signal>timezone.now():raise ValueError('Future signal is not observed')
            prices=ResearchPriceStore(o['prices']);calendars=ResearchCalendarStore(o['calendars']);features=ResearchFeatureStore(o['features'])
            if len({prices.path,calendars.path,features.path})!=3:raise ValueError('Separate archives required')
            if features.path.name!='v3-intraday-feature-observations.sqlite3':raise ValueError('Dedicated intraday archive required')
            row=build_intraday_input(prices,calendars,signal_at=signal,receipt_root=prices.path.parent,source=o['source'])
            inserted=0
            if o['execute'] and row['status']=='ready_intraday_input':
                features.initialize()
                inserted=int(features.save_feature(exchange='TWSE',symbol='2330',prediction_at=signal,feature_version=FEATURE_VERSION,
                    input_sha256=row['input_sha256'],source_cutoff=datetime.fromisoformat(row['source_cutoff']),features=row))
            self.stdout.write(json.dumps(dict(mode='execute' if o['execute'] else 'dry_run',inserted=inserted,
                input={k:v for k,v in row.items() if k!='provenance'},fit_calls=0,requests=0,mysql_writes=0,servable=False),ensure_ascii=False))
        except (ValueError,TypeError,KeyError,OSError,sqlite3.Error):
            raise CommandError('Intraday research inputs invalid/unavailable; no training or prediction generated') from None
