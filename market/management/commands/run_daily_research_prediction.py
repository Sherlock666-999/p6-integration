"""Daily research controller; default is a no-write preflight."""
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand, CommandError
from market.services.research_daily_prediction import run_daily_prediction
from market.services.research_price_store import ResearchPriceStore
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_companies import ResearchCompanyStore
from market.services.research_features import ResearchFeatureStore
from market.services.research_registry import ResearchRegistry
from market.services.research_governance import ResearchGovernance
from market.services.research_shadow import ResearchShadowStore


class Command(BaseCommand):
    help = 'Run current-day research work only; no network, training, MySQL writes or publication.'

    def add_arguments(self, parser):
        for name in ('prices', 'calendars', 'companies', 'features', 'registry', 'governance', 'predictions', 'jobs'):
            parser.add_argument('--' + name, type=Path, required=True)
        parser.add_argument('--exchange', choices=['TWSE', 'TPEX'], required=True)
        parser.add_argument('--models-json', default='[]', help='At most two explicit model identities; no automatic selection.')
        parser.add_argument('--models-file', type=Path, help='Read the models list from a reviewed local JSON configuration.')
        parser.add_argument('--price-source', choices=['TWSEOfficialDailyOpenData','TPEXOfficialDailyOpenData','FugleHistoricalProvider'])
        parser.add_argument('--symbols', nargs='+', default=[])
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run', action='store_true')
        mode.add_argument('--execute', action='store_true')

    def handle(self, *args, **options):
        try:
            if len(options['models_json']) > 2048:
                raise ValueError('Model selection exceeds input budget')
            if options['models_file'] is not None:
                path=options['models_file']
                if options['models_json']!='[]' or not path.is_file() or path.stat().st_size>16384:
                    raise ValueError('One bounded explicit model selection required')
                models=json.loads(path.read_text(encoding='utf-8-sig'))['models']
            else:models = json.loads(options['models_json'])
            if not isinstance(models, list): raise ValueError('Explicit model list required')
            types = (ResearchPriceStore, ResearchCalendarStore, ResearchCompanyStore, ResearchFeatureStore,
                     ResearchRegistry, ResearchGovernance, ResearchShadowStore, ResearchPriceStore)
            names = ('prices', 'calendars', 'companies', 'features', 'registry', 'governance', 'predictions', 'jobs')
            result = run_daily_prediction(*(kind(options[name]) for kind, name in zip(types, names)),
                exchange=options['exchange'], models=models, execute=options['execute'],
                price_source=options['price_source'], symbols=options['symbols'])
            self.stdout.write(json.dumps(result, ensure_ascii=False))
        except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, ArithmeticError) as error:
            raise CommandError('Daily research job unavailable; no production prediction enabled') from error
