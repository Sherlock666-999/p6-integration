"""Offline verification/import of a retained official ordinary-share receipt."""
import hashlib,json
from pathlib import Path
from django.core.management.base import BaseCommand,CommandError
from market.services.research_corporate_actions import ResearchActionStore
from market.services.research_tsmc_dividends import parse_common_dividends,import_verified_dividends


class Command(BaseCommand):
    help='Import verified TWSE2330 ordinary TWD dividends into the existing research CorporateAction store only.'
    def add_arguments(self,parser):
        for name in ('html','receipt','archive','report'):
            parser.add_argument('--'+name,type=Path,required=True)
        parser.add_argument('--expected',type=Path)
        parser.add_argument('--board-evidence',type=Path)
        parser.add_argument('--execute',action='store_true')
    def handle(self,*args,**options):
        if options['report'].exists():raise CommandError('Choose a new immutable report output')
        try:
            raw=options['html'].read_bytes()
            receipt=json.loads(options['receipt'].read_text(encoding='utf-8-sig'))
            if len(raw)>2_000_000 or hashlib.sha256(raw).hexdigest()!=receipt['body_sha256']:
                raise ValueError('Original official receipt SHA mismatch')
            records,excluded=parse_common_dividends(raw.decode('utf-8'))
            if options['expected']:
                expected=json.loads(options['expected'].read_text(encoding='utf-8-sig'))
                fields=('period','ex_date','cash_dividend_twd_per_share','record_date','payment_date')
                observed=[{k:r[k] for k in fields} for r in records]
                if sorted(observed,key=lambda r:r['ex_date'])!=sorted(expected,key=lambda r:r['ex_date']):
                    raise ValueError('User-supplied table differs from the independently parsed issuer table')
            announcements=(json.loads(options['board_evidence'].read_text(encoding='utf-8'))['board_date_evidence']
                if options['board_evidence'] else {})
            result=import_verified_dividends(ResearchActionStore(options['archive']),records,receipt,
                announcements=announcements,execute=options['execute'])
            result.update(verified_events=len(records),excluded_out_of_scope=excluded,records=records,
                board_dates_verified=len(announcements),
                exact_historical_announcement_times_missing=len(records),formal_mysql_writes=0,training_performed=False)
            with options['report'].open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
            self.stdout.write(json.dumps({k:v for k,v in result.items() if k!='records'},ensure_ascii=False))
        except (ValueError,KeyError,OSError) as error:
            raise CommandError('Official dividend verification failed; no source or database fallback') from error
