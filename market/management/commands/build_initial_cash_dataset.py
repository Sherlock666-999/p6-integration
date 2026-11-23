"""Assemble the initial research dataset independently of prediction ledgers."""
from datetime import date,datetime
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand,CommandError
from market.management.commands.build_cash_training_dataset import _write_immutable
from market.services.research_initial_dataset import build_initial_cash_dataset
from market.services.research_features import ResearchFeatureStore
from market.services.research_observed_labels import ResearchObservedLabelStore


class Command(BaseCommand):
    help='Build an initial exact-cost dataset; no model or prediction archive is required.'

    def add_arguments(self,parser):
        parser.add_argument('--features',required=True,type=Path);parser.add_argument('--labels',required=True,type=Path)
        parser.add_argument('--horizon',required=True,type=int,choices=[3,5]);parser.add_argument('--as-of',type=datetime.fromisoformat)
        parser.add_argument('--since',type=date.fromisoformat);parser.add_argument('--symbols',nargs='+')
        parser.add_argument('--target-contract',type=Path);parser.add_argument('--max-records',type=int,default=1000)
        parser.add_argument('--max-bytes',type=int,default=20_000_000);parser.add_argument('--output',type=Path)
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run',action='store_true');mode.add_argument('--execute',action='store_true')

    def handle(self,*args,**options):
        try:
            features=ResearchFeatureStore(options['features']);labels=ResearchObservedLabelStore(options['labels']);target=None
            if options['target_contract']:
                with options['target_contract'].open('rb') as stream:raw=stream.read(100001)
                if len(raw)>100000:raise ValueError('Target contract limit exceeded')
                target=json.loads(raw)
            result=build_initial_cash_dataset(features,labels,horizon=options['horizon'],as_of=options['as_of'],
                target_contract=target,since=options['since'],symbols=options['symbols'],max_records=options['max_records'],max_bytes=options['max_bytes'])
            document=result.pop('document');written=False
            if options['execute'] and result['status']=='ready':
                if options['output'] is None:raise ValueError('An immutable output JSON path is required')
                output=options['output'].resolve()
                if output.suffix.lower()!='.json' or output in {features.path,labels.path}:raise ValueError('Separate output JSON required')
                raw=json.dumps(document,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')
                written=_write_immutable(output,raw)
            self.stdout.write(json.dumps(dict(result,dataset_written=written,mode='execute' if options['execute'] else 'dry_run')))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError) as error:
            raise CommandError('Initial cash dataset unavailable or invalid; no model trained') from error
