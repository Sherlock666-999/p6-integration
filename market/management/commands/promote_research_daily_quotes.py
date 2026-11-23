"""Filter official daily data into the separate research price archive."""
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand, CommandError
from market.services.research_companies import ResearchCompanyStore
from market.services.research_daily_quotes import promote_daily_quotes,DAILY_SOURCES
from market.services.research_price_store import ResearchPriceStore
from market.services.research_public_feeds import ResearchPublicFeedStore


class Command(BaseCommand):
    help = 'Default dry-run; no requests or MySQL writes. Only saved ordinary companies qualify.'

    def add_arguments(self, parser):
        parser.add_argument('--official-archive', required=True, type=Path)
        parser.add_argument('--company-archive', required=True, type=Path)
        parser.add_argument('--price-archive', required=True, type=Path)
        parser.add_argument('--as-of', type=datetime.fromisoformat)
        parser.add_argument('--execute', action='store_true')
        parser.add_argument('--source-key',choices=sorted(DAILY_SOURCES),default='tpex_daily_quotes')

    def handle(self, *args, **options):
        try:
            report = promote_daily_quotes(
                ResearchPublicFeedStore(options['official_archive']),
                ResearchCompanyStore(options['company_archive']),
                ResearchPriceStore(options['price_archive']),
                as_of=options['as_of'], execute=options['execute'],source_key=options['source_key'])
            report.update(mode='execute' if options['execute'] else 'dry_run', mysql_writes=0)
            self.stdout.write(json.dumps(report, ensure_ascii=False))
        except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, ArithmeticError) as error:
            raise CommandError('Official daily promotion rejected; no model trained') from error
