"""Use existing long research archives; no acquisition or formal writes."""
from pathlib import Path
from datetime import datetime
import json,sqlite3
from django.core.management.base import BaseCommand,CommandError
from market.services.research_features import ResearchFeatureStore
from market.services.research_long_labels import ResearchLongLabelStore
from market.services.research_registry import ResearchRegistry
from market.services.research_price_store import ResearchPriceStore
from market.services.research_long_training import run_long_training

class Command(BaseCommand):
    help='Default dry-run. Long training and historical evaluation are separate opt-in modes; never publish.'
    def add_arguments(self,p):
        for name in ('features','labels','registry','jobs'):p.add_argument('--'+name,type=Path,required=True)
        p.add_argument('--exchange',choices=['TWSE','TPEX'],required=True);p.add_argument('--symbols',nargs='+',required=True)
        for name in ('training-from','training-cutoff','validation-from','evaluation-as-of'):p.add_argument('--'+name,required=True)
        p.add_argument('--horizon',type=int,choices=(126,252),help='Process only this holding period. Default processes both.')
        mode=p.add_mutually_exclusive_group();mode.add_argument('--train-execute',action='store_true');mode.add_argument('--evaluate-execute',action='store_true')
    def handle(self,*args,**o):
        try:
            result=run_long_training(ResearchFeatureStore(o['features']),ResearchLongLabelStore(o['labels']),
                ResearchRegistry(o['registry']),ResearchPriceStore(o['jobs']),exchange=o['exchange'],symbols=o['symbols'],
                training_from=datetime.fromisoformat(o['training_from']),training_cutoff=datetime.fromisoformat(o['training_cutoff']),validation_from=datetime.fromisoformat(o['validation_from']),
                evaluation_as_of=datetime.fromisoformat(o['evaluation_as_of']),horizon_sessions=o['horizon'],
                mode='train' if o['train_execute'] else 'evaluate' if o['evaluate_execute'] else 'dry_run')
        except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,ArithmeticError):
            raise CommandError('Long research evidence, bounds or frozen model invalid; no formal writes or publication') from None
        self.stdout.write(json.dumps(result,ensure_ascii=False,default=str))
