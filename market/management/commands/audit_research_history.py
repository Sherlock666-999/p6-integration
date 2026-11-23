"""Export aggregate coverage from independent research archives, never ORM."""
from datetime import date
import json
from pathlib import Path

from django.core.management.base import BaseCommand
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_history_coverage import audit_history


class Command(BaseCommand):
    help='Read-only historical OHLCV coverage; unknown lifecycle is never labelled a source gap.'

    def add_arguments(self, parser):
        for name in ('archive','calendar-archive','output'):
            parser.add_argument('--'+name,type=Path,required=True)
        parser.add_argument('--since',type=date.fromisoformat,required=True)
        parser.add_argument('--until',type=date.fromisoformat,required=True)

    def handle(self, *args, **options):
        output=options['output'].resolve()
        if output in (options['archive'].resolve(),options['calendar_archive'].resolve()):
            raise ValueError('Audit output must be separate from input archives')
        result=audit_history(options['archive'],ResearchCalendarStore(options['calendar_archive']),
            since=options['since'],until=options['until'])
        with output.open('x',encoding='utf-8') as stream:
            json.dump(result,stream,ensure_ascii=False,indent=2)
        self.stdout.write(json.dumps({k:v for k,v in result.items() if k!='by_stock_year_source'},ensure_ascii=False))
