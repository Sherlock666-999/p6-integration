"""Resume verified retained source batches without redownloading or formal SQL."""
from datetime import date
import json
from pathlib import Path
import re
import sqlite3

from django.core.management.base import BaseCommand,CommandError
from market.services.research_history_receipts import promote_history_receipt
from market.services.research_price_store import ResearchPriceStore
from market.services.research_calendar import ResearchCalendarStore


class Command(BaseCommand):
    help='Validate/promote retained raw historical receipts, with bounded resumable batches and no HTTP.'

    def add_arguments(self,parser):
        for name in ('archive','calendar-archive','receipt-manifest','receipt-root'):
            parser.add_argument('--'+name,type=Path,required=True)
        parser.add_argument('--max-batches',type=int,default=1)
        parser.add_argument('--execute',action='store_true')

    def handle(self,*args,**options):
        try:
            if not 1<=options['max_batches']<=10:raise ValueError('Bounded batch count required')
            root=options['receipt_root'].resolve()
            manifest=options['receipt_manifest']
            if manifest.stat().st_size>1_000_000:raise ValueError('Manifest too large')
            info=json.loads(manifest.read_text(encoding='utf-8-sig'))
            if info['source']!='FugleHistoricalProvider' or len(info['results'])>1000:
                raise ValueError('Explicit existing source manifest required')
            since,until=date.fromisoformat(info['since']),date.fromisoformat(info['until'])
            prices=ResearchPriceStore(options['archive']);calendars=ResearchCalendarStore(options['calendar_archive'])
            results=[];committed=0;paused=False
            for entry in info['results']:
                if committed>=options['max_batches']:
                    paused=True;break
                if entry['status']!='received':raise ValueError('Unsuccessful source entry cannot be promoted')
                receipt=entry['receipt'];name=receipt['file']
                if re.fullmatch(r'response-\d+\.json',name) is None:raise ValueError('Invalid receipt filename')
                path=(root/name).resolve()
                if path.parent!=root or path.stat().st_size>1_000_000:raise ValueError('Receipt escaped its root or size budget')
                result=promote_history_receipt(prices,calendars,body=path.read_bytes(),receipt=receipt,
                    exchange=entry['exchange'],symbol=entry['symbol'],since=since,until=until,
                    raw_reference=str(path),execute=options['execute'])
                results.append({k:v for k,v in result.items() if k!='input_versions'})
                if result['status']=='committed':committed+=1
                if result['status'] in {'blocked_data','source_conflict'}:break
            blocked=any(row['status'] in {'blocked_data','source_conflict'} for row in results)
            self.stdout.write(json.dumps(dict(status='blocked_data' if blocked else 'paused' if paused else 'complete',
                results=results,inserted=sum(r['inserted'] for r in results),actual_http_requests=0,
                formal_mysql_writes=0,production_predictions_enabled=False),ensure_ascii=False))
            if blocked:raise CommandError('Source batch blocked; evidence retained, no automatic retry')
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error) as error:
            raise CommandError('Historical receipt validation failed; no source or formal database fallback') from error
