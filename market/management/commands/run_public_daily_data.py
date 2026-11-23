"""Single data-job entry point, using the existing official journal and provider."""
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand, CommandError
from market.services.research_companies import ResearchCompanyStore
from market.services.research_daily_pipeline import run_public_daily_data
from market.services.research_daily_quotes import DAILY_SOURCES
from market.services.research_price_store import ResearchPriceStore
from market.services.research_public_feeds import ResearchPublicFeedStore


class Command(BaseCommand):
    help='Default dry-run. One reviewed source request at most; research SQLite only.'

    def add_arguments(self,parser):
        parser.add_argument('--official-archive',required=True,type=Path)
        parser.add_argument('--company-archive',required=True,type=Path)
        parser.add_argument('--price-archive',required=True,type=Path)
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run',action='store_true');mode.add_argument('--execute',action='store_true')
        parser.add_argument('--source-authorized',action='store_true')
        parser.add_argument('--source-key',choices=sorted(DAILY_SOURCES),default='tpex_daily_quotes')

    def handle(self,*args,**options):
        try:
            paths=[options[name].resolve() for name in ('official_archive','company_archive','price_archive')]
            if len(set(paths))!=3 or any(path.suffix.lower()!='.sqlite3' for path in paths):
                raise ValueError('Separate research SQLite paths required')
            result=run_public_daily_data(ResearchPublicFeedStore(paths[0]),ResearchCompanyStore(paths[1]),
                ResearchPriceStore(paths[2]),execute=options['execute'],source_authorized=options['source_authorized'],source_key=options['source_key'])
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError) as error:
            raise CommandError('Official daily data job rejected; no model or MySQL writes') from error
        self.stdout.write(json.dumps(result,ensure_ascii=False))
        if result['status']=='failed':raise CommandError('Official source failed; prior data retained and retry journal preserved')
