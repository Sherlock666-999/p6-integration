"""Audit candidate lifecycle in a separate ledger; defaults to read-only planning."""
import json
import re
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand, CommandError

from market.services.research_registry import ResearchRegistry
from market.services.research_governance import ResearchGovernance, ACTION_REASONS


class Command(BaseCommand):
    help = 'Plan/audit immutable model review, rejection and safe disable; never approve a production model.'

    def add_arguments(self, parser):
        parser.add_argument('--registry', type=Path, required=True)
        parser.add_argument('--ledger', type=Path, required=True)
        parser.add_argument('--action', choices=['status',*ACTION_REASONS], default='status')
        parser.add_argument('--model-id')
        parser.add_argument('--model-version')
        parser.add_argument('--horizon', type=int, choices=[1,3,5,126,252])
        parser.add_argument('--expected-revision', type=int, default=0)
        parser.add_argument('--request-id')
        parser.add_argument('--actor', default='operator')
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run', action='store_true')
        mode.add_argument('--execute', action='store_true')

    def handle(self, *args, **options):
        try:
            ledger=ResearchGovernance(options['ledger'])
            registry=ResearchRegistry(options['registry'])
            if ledger.path == registry.path:
                raise ValueError('Governance ledger must be separate from model registry')
            if options['action'] == 'status':
                if options['execute']:
                    raise ValueError('Status is read only')
                events=ledger.history()
                runs={(row['model_id'],row['version'],row['horizon']):row for row in registry.status()}
                heads={}
                for event in events:
                    identity=event['intent']['identity']
                    run=runs[(identity['model_id'],identity['version'],identity['horizon'])]
                    if (run['artifact_sha256'] != event['artifact_sha256']
                            or run['manifest_sha256'] != event['manifest_sha256']):
                        raise ValueError('Reviewed artifact changed')
                    heads[(identity['model_id'],identity['version'],identity['horizon'])]=event
                result=dict(status='read_only',events=len(events),heads=list(heads.values()),
                            chain_head=events[-1]['event_sha256'] if events else None,
                            production_predictions_enabled=False)
            else:
                parameters=dict(identity=dict(model_id=options['model_id'],version=options['model_version'],
                                              horizon=options['horizon']),
                                action=options['action'],expected_revision=options['expected_revision'],
                                actor=options['actor'])
                if not options['execute']:
                    result=ledger.plan(registry,**parameters)
                else:
                    # Check before initializing; an unapproved action must not
                    # create a ledger or mutate registry/production state.
                    if not options['request_id'] or re.fullmatch('[a-f0-9]{32}',options['request_id']) is None:
                        raise ValueError('Execution requires --request-id')
                    if not ledger.path.exists():
                        plan=ledger.plan(registry,**parameters)
                        if not plan['allowed']:
                            raise ValueError('Governance action blocked: ' + ','.join(plan['blockers']))
                        ledger.initialize()
                    changed,event=ledger.transition(registry,request_id=options['request_id'],**parameters)
                    result=dict(status='recorded',changed=changed,event=event,production_predictions_enabled=False)
        except (sqlite3.Error,ValueError,KeyError,TypeError,AttributeError,OSError) as error:
            # Fixed-format exceptions only; never print arbitrary input/JSON.
            raise CommandError('Model lifecycle action unavailable, invalid or blocked; no model published') from error
        self.stdout.write(json.dumps(result,ensure_ascii=False))
