"""Run isolated result evaluation or candidate retraining from retained archives."""
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand,CommandError
from market.services.research_maintenance import run_maintenance
from market.services.research_price_store import ResearchPriceStore
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_corporate_actions import ResearchActionStore
from market.services.research_return_evidence import ResearchReturnEvidenceStore
from market.services.research_features import ResearchFeatureStore
from market.services.research_shadow import ResearchShadowStore
from market.services.research_observed_labels import ResearchObservedLabelStore
from market.services.research_shadow_outcomes import ResearchShadowOutcomeStore
from market.services.research_registry import ResearchRegistry
from market.services.research_target_contracts import decode_profile


class Command(BaseCommand):
    help='Local evaluate/retrain job with lease and input checkpoints; no network or publication. Default dry run.'

    def add_arguments(self,parser):
        parser.add_argument('--root',type=Path,required=True)
        parser.add_argument('--job-kind',choices=['evaluate','retrain'],required=True)
        parser.add_argument('--exchange',choices=['TWSE','TPEX'],required=True)
        parser.add_argument('--symbols',nargs='+',default=[])
        parser.add_argument('--cost-profile',type=Path)
        for name in ('action-source','constraint-source','benchmark-symbol','benchmark-source'):
            parser.add_argument('--'+name,default='not_configured')
        parser.add_argument('--benchmark-exchange',choices=['TWSE','TPEX'])
        parser.add_argument('--price-source')
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run',action='store_true');mode.add_argument('--execute',action='store_true')

    def handle(self,*args,**options):
        try:
            root=options['root'].resolve()
            from market.services.research_return_adapters import action_store_type,evidence_store_type
            if not root.is_dir():raise ValueError('Existing isolated research root required')
            pairs=(('v3-cached-price-observations.sqlite3',ResearchPriceStore),('v3-calendar-observations.sqlite3',ResearchCalendarStore),
                ('v3-corporate-actions.sqlite3',action_store_type(options['action_source'])),('v3-return-evidence.sqlite3',evidence_store_type(options['constraint_source'])),
                ('v3-daily-feature-observations.sqlite3',ResearchFeatureStore),('v3-prospective-predictions.sqlite3',ResearchShadowStore),
                ('v3-observed-cash-labels.sqlite3',ResearchObservedLabelStore),('v3-shadow-outcomes.sqlite3',ResearchShadowOutcomeStore),
                ('v3-model-registry.sqlite3',ResearchRegistry),('v3-maintenance-jobs.sqlite3',ResearchPriceStore))
            if any((root/name).resolve().parent!=root for name,_ in pairs):raise ValueError('Archive root alias changed')
            profile=None
            if options['cost_profile']:
                with options['cost_profile'].open('rb') as stream:raw=stream.read(10001)
                if len(raw)>10000:raise ValueError('Cost profile exceeds input budget')
                profile=decode_profile(json.loads(raw.decode('utf-8-sig')))
            evaluation={key:options[key] for key in ('action_source','constraint_source','benchmark_symbol','benchmark_source','price_source')}
            evaluation.update(benchmark_exchange=options['benchmark_exchange'] or options['exchange'],profile=profile)
            result=run_maintenance(*(kind(root/name) for name,kind in pairs),job_kind=options['job_kind'],
                exchange=options['exchange'],symbols=options['symbols'],evaluation_options=evaluation,execute=options['execute'])
            self.stdout.write(json.dumps(result,ensure_ascii=False))
            if result['status']=='failed':raise CommandError('Maintenance job failed; inspect generic local job status')
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
            raise CommandError('Maintenance input unavailable or invalid; no model published') from None
