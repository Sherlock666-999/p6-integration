"""Run isolated result evaluation or candidate retraining from retained archives."""
import json
from pathlib import Path
import sqlite3

from django.conf import settings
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
        parser.add_argument('--settle-entry-research',action='store_true',help='Also evaluate saved 2330 entry scores; no new source request.')
        parser.add_argument('--retrain-ready',action='store_true',
            help='After approved evaluation, check and fit qualified cash and forward adaptive research candidates; no model promotion.')
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run',action='store_true');mode.add_argument('--execute',action='store_true')

    def handle(self,*args,**options):
        try:
            if options['retrain_ready'] and not options['settle_entry_research']:
                raise ValueError('Daily training requires the approved 2330 evaluation scope')
            if options['settle_entry_research'] and (
                options['job_kind']!='evaluate' or options['exchange']!='TWSE'
                or options['symbols']!=['2330'] or
                options['execute'] and not getattr(settings,'INTRADAY_READ_ONLY_CACHE',False)):
                raise ValueError('Entry settlement limited to the approved read-only 2330 evaluation job')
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
            def maintenance(kind):
                return run_maintenance(*(store(root/name) for name,store in pairs),job_kind=kind,
                    exchange=options['exchange'],symbols=options['symbols'],evaluation_options=evaluation,execute=options['execute'])
            try:
                result=maintenance(options['job_kind'])
            except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
                if not options['settle_entry_research']:raise
                # Even when the cash-label path is blocked, the distinct
                # immutable entry-price archive must still be evaluated.
                result=dict(status='failed',error_code='CASH_EVALUATION_UNAVAILABLE',
                    requests=0,mysql_writes=0,models_trained=0,servable=False)
            if options['settle_entry_research']:
                from market.services.research_2330_entry_settlement import run_settlement
                try:
                    result['entry_research_settlement']=run_settlement(root,execute=options['execute'],
                        reconcile_learning=options['retrain_ready'])
                except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
                    result['entry_research_settlement']=dict(status='blocked_data',
                        missing=['entry_outcome_evidence_invalid'],requests=0,mysql_writes=0,fit_calls=0)
                # Review after the independent settlement step. Missing config,
                # model data or mature evidence never changes task pins.
                from market.services.research_2330_entry_governance import run as review_entry
                try:
                    result['entry_research_governance']=review_entry(root,execute=options['execute'])
                except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
                    result['entry_research_governance']=dict(status='blocked_evidence',
                        reasons=['entry_governance_input_unavailable'],requests=0,mysql_writes=0,fit_calls=0)

            if options['retrain_ready']:
                if result['status'] in {'evaluated_research_only','unchanged_inputs','no_inputs'}:
                    try:
                        result['daily_cash_candidate_training']=maintenance('retrain')
                    except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
                        result['daily_cash_candidate_training']=dict(status='blocked_data',
                            missing=['cash_training_evidence_unavailable'],models_trained=0,servable=False)
                else:
                    result['daily_cash_candidate_training']=dict(status='deferred_evaluation_not_complete',
                        models_trained=0,servable=False)
                # Entry-price learning is a separate target, archive and gate.
                # A cash-label failure does not invalidate retained price outcomes.
                if result['entry_research_settlement']['status'] in {'evaluated_research_only','no_forward_scores'}:
                    from market.services.research_2330_forward_adaptive_learning import run_forward_learning
                    try:
                        result['daily_adaptive_candidate_training']=run_forward_learning(root,execute=options['execute'])
                    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error,ArithmeticError):
                        result['daily_adaptive_candidate_training']=dict(status='blocked_data',fit_calls=0,
                            missing=['forward_learning_evidence_unavailable'],servable=False)
                else:
                    result['daily_adaptive_candidate_training']=dict(status='deferred_entry_settlement_not_complete',
                        fit_calls=0,servable=False)
            self.stdout.write(json.dumps(result,ensure_ascii=False))
            if result['status']=='failed':raise CommandError('Maintenance job failed; inspect generic local job status')
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
            raise CommandError('Maintenance input unavailable or invalid; no model published') from None
