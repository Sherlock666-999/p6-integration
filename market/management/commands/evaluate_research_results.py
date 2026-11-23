"""Build real typed outcomes; no HTTP, ORM, training or production writes."""
from datetime import date
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand, CommandError
from market.services.research_result_evaluation import evaluate_results
from market.services.research_price_store import ResearchPriceStore
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_corporate_actions import ResearchActionStore
from market.services.research_return_evidence import ResearchReturnEvidenceStore
from market.services.research_features import ResearchFeatureStore
from market.services.research_shadow import ResearchShadowStore
from market.services.research_observed_labels import ResearchObservedLabelStore
from market.services.research_shadow_outcomes import ResearchShadowOutcomeStore
from market.services.research_target_contracts import decode_profile


class Command(BaseCommand):
    help='Evaluate a bounded saved cohort, preserving missing data and outcome revisions; default dry run.'

    def add_arguments(self,parser):
        for name in ('prices','calendars','actions','evidence','features','predictions','labels','outcomes'):
            parser.add_argument('--'+name,type=Path,required=True)
        parser.add_argument('--exchange',choices=['TWSE','TPEX'],required=True)
        for name in ('action-source','constraint-source','benchmark-symbol','benchmark-source'):
            parser.add_argument('--'+name,required=True)
        parser.add_argument('--benchmark-exchange',choices=['TWSE','TPEX'],required=True)
        parser.add_argument('--price-source',help='Explicit reviewed raw daily source; defaults to this market official feed.')
        parser.add_argument('--cost-profile',type=Path)
        parser.add_argument('--since',type=date.fromisoformat)
        parser.add_argument('--max-records',type=int,default=10000)
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run',action='store_true');mode.add_argument('--execute',action='store_true')

    def handle(self,*args,**options):
        try:
            profile=None
            if options['cost_profile']:
                with options['cost_profile'].open('rb') as stream:raw=stream.read(10001)
                if len(raw)>10000:raise ValueError('Cost profile exceeds input budget')
                profile=decode_profile(json.loads(raw.decode('utf-8-sig')))
            names=('prices','calendars','actions','evidence','features','predictions','labels','outcomes')
            types=(ResearchPriceStore,ResearchCalendarStore,ResearchActionStore,ResearchReturnEvidenceStore,
                   ResearchFeatureStore,ResearchShadowStore,ResearchObservedLabelStore,ResearchShadowOutcomeStore)
            from market.services.research_return_adapters import action_store_type,evidence_store_type
            types=(*types[:2],action_store_type(options['action_source']),evidence_store_type(options['constraint_source']),*types[4:])
            settings={key:options[key] for key in ('exchange','action_source','constraint_source','benchmark_exchange',
                       'benchmark_symbol','benchmark_source','price_source','since','max_records','execute')}
            result=evaluate_results(*(kind(options[name]) for kind,name in zip(types,names)),profile=profile,**settings)
            self.stdout.write(json.dumps(result,ensure_ascii=False))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError) as error:
            raise CommandError('Realized research evaluation blocked; no model trained or published') from error
