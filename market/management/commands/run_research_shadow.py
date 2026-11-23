"""Explicit bounded prospective inference; no provider calls or publication."""
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand,CommandError
from market.services.research_registry import ResearchRegistry
from market.services.research_features import ResearchFeatureStore
from market.services.research_governance import ResearchGovernance
from market.services.research_shadow import ResearchShadowStore


class Command(BaseCommand):
    help='Plan or save a prospective research prediction; missed historical signals are never backfilled.'

    def add_arguments(self,parser):
        for field in ('registry','features','governance','archive'):
            parser.add_argument('--'+field,type=Path,required=True)
        parser.add_argument('--exchange',choices=['TWSE','TPEX'],required=True)
        parser.add_argument('--symbol',required=True)
        parser.add_argument('--model-id',required=True)
        parser.add_argument('--model-version',required=True)
        parser.add_argument('--horizon',type=int,choices=[3,5],required=True)
        parser.add_argument('--signal-at',type=datetime.fromisoformat,required=True)
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run',action='store_true')
        mode.add_argument('--execute',action='store_true')

    def handle(self,*args,**options):
        try:
            registry=ResearchRegistry(options['registry']);features=ResearchFeatureStore(options['features'])
            governance=ResearchGovernance(options['governance']);store=ResearchShadowStore(options['archive'])
            arguments=dict(exchange=options['exchange'],symbol=options['symbol'],model_id=options['model_id'],
                version=options['model_version'],horizon=options['horizon'],signal_at=options['signal_at'])
            result=store.plan(registry,features,governance,**arguments)
            if options['execute']:
                store.initialize()
                inserted,record=store.save(registry,features,governance,**arguments)
                result=dict(mode='saved_prospective_shadow',inserted=inserted,record=record)
            self.stdout.write(json.dumps(dict(result,production_predictions_enabled=False)))
        except (ValueError,KeyError,TypeError,AttributeError,OSError,sqlite3.Error,ArithmeticError) as error:
            raise CommandError('Prospective research prediction unavailable or blocked; no production model enabled') from error
