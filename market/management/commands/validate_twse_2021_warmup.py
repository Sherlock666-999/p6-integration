"""Offline user-supplied history validation, never model training or ORM."""
from pathlib import Path
import json
from django.core.management.base import BaseCommand,CommandError
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_twse_csv import audit_import,warmup_saved


class Command(BaseCommand):
    help='Validate archived TWSE 2021 CSV, optionally import independent research data and test indicator warmup.'

    def add_arguments(self,parser):
        for name in ('csv','master','calendar-archive','archive','report'):
            parser.add_argument('--'+name,type=Path,required=True)
        parser.add_argument('--execute',action='store_true')
        parser.add_argument('--raw-root',type=Path)
        parser.add_argument('--max-batches',type=int,default=261)

    def handle(self,*args,**options):
        report=options['report']
        if report.exists():raise CommandError('Existing report retained; choose a new output')
        if report.resolve() in {options[k].resolve() for k in ('csv','master','archive','calendar_archive')}:
            raise CommandError('Report must be separate from inputs and archives')
        try:
            result=audit_import(options['csv'],options['master'],ResearchCalendarStore(options['calendar_archive']),
                options['archive'],raw_root=options['raw_root'],execute=options['execute'],max_batches=options['max_batches'])
            if options['execute']:result['indicator_results']=warmup_saved(options['archive'])
            with report.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2,default=str)
            self.stdout.write(json.dumps({k:v for k,v in result.items() if k not in ('daily','stocks','excluded_symbols','indicator_results')},ensure_ascii=False))
        except (ValueError,KeyError,OSError) as error:
            raise CommandError('CSV/receipt/identity validation failed; no training or formal database fallback') from error
