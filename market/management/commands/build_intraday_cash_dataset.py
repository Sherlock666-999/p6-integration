"""Verify mature M1 cash examples; cannot fit or silently use daily schemas."""
from pathlib import Path
import json,sqlite3
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from market.services.research_intraday_observations import ResearchIntradayObservationStore
from market.services.research_intraday_dataset import build_intraday_cash_dataset
from market.providers.intraday import IntradayProviderError


class Command(BaseCommand):
    help='Read scoped M1 observation archive and rebuild every eligible label; no data download, fitting or publication.'
    def add_arguments(self,p):
        p.add_argument('--root',type=Path,required=True)
        p.add_argument('--horizon',type=int,choices=(3,5),required=True)
        p.add_argument('--output',type=Path)
    def handle(self,*args,**o):
        try:
            root=o['root'].resolve()
            if not root.is_dir():raise ValueError('Existing research root required')
            store=ResearchIntradayObservationStore(root/'v3-intraday-cash-observations.sqlite3')
            result=build_intraday_cash_dataset(store,as_of=timezone.now(),horizon=o['horizon'])
            document=result.pop('document')
            if o['output'] and document is not None:
                output=o['output'].resolve()
                if not output.is_relative_to(root) or output.suffix!='.json':raise ValueError('Derived M1 dataset output must remain inside research root')
                with output.open('x',encoding='utf-8') as stream:json.dump(document,stream,ensure_ascii=False,indent=2)
            self.stdout.write(json.dumps(result,ensure_ascii=False))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,IntradayProviderError):
            raise CommandError('M1 dataset evidence invalid/unavailable; no model fitted or daily dataset overwritten') from None
