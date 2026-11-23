"""Build research evidence from local archives without fitting or networking."""
from datetime import date,datetime
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

from django.core.management.base import BaseCommand,CommandError
from market.services.research_cash_dataset import build_cash_dataset
from market.services.research_features import ResearchFeatureStore
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_shadow import ResearchShadowStore
from market.services.research_shadow_outcomes import ResearchShadowOutcomeStore


def _write_immutable(path,data):
    def same():
        with path.open('rb') as stream:existing=stream.read(5_000_001)
        if existing!=data:raise ValueError('Dataset path already contains a different version')
    if path.exists():same();return False
    path.parent.mkdir(parents=True,exist_ok=True)
    scratch=path.parent/('.cash-dataset-'+uuid4().hex+'.tmp')
    try:
        with scratch.open('xb') as stream:
            stream.write(data);stream.flush();os.fsync(stream.fileno())
        try:os.link(scratch,path)
        except FileExistsError:same();return False
        return True
    finally:
        scratch.unlink(missing_ok=True)


class Command(BaseCommand):
    help='Assemble exact-cost research rows; default dry-run, no training or production changes.'

    def add_arguments(self,parser):
        for name in ('features','calendars','shadows','outcomes'):parser.add_argument('--'+name,type=Path,required=True)
        parser.add_argument('--horizon',type=int,choices=[3,5],required=True)
        parser.add_argument('--as-of',type=datetime.fromisoformat)
        parser.add_argument('--since',type=date.fromisoformat)
        parser.add_argument('--symbols',nargs='+')
        parser.add_argument('--max-outcomes',type=int,default=1000)
        parser.add_argument('--max-bytes',type=int,default=20_000_000)
        parser.add_argument('--target-contract',type=Path)
        parser.add_argument('--output',type=Path)
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument('--execute',action='store_true');mode.add_argument('--dry-run',action='store_true')

    def handle(self,*args,**options):
        try:
            stores=dict(features=ResearchFeatureStore(options['features']),calendars=ResearchCalendarStore(options['calendars']),
                shadows=ResearchShadowStore(options['shadows']),outcomes=ResearchShadowOutcomeStore(options['outcomes']))
            target=None
            if options['target_contract']:
                with options['target_contract'].open('rb') as stream:raw=stream.read(100001)
                if len(raw)>100000:raise ValueError('Target contract limit exceeded')
                target=json.loads(raw)
            result=build_cash_dataset(**stores,horizon=options['horizon'],as_of=options['as_of'],target_contract=target,
                max_outcomes=options['max_outcomes'],max_bytes=options['max_bytes'],since=options['since'],symbols=options['symbols'])
            document=result.pop('document');written=False
            if options['execute'] and result['status']=='ready':
                if options['output'] is None:raise ValueError('An immutable output JSON path is required')
                path=options['output'].resolve()
                if path.suffix.lower()!='.json' or path in {store.path for store in stores.values()}:
                    raise ValueError('Output must be a separate JSON file')
                raw=json.dumps(document,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')
                written=_write_immutable(path,raw)
            self.stdout.write(json.dumps(dict(result,dataset_written=written,mode='execute' if options['execute'] else 'dry_run')))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError) as error:
            raise CommandError('Cash dataset unavailable, invalid, or over limit; no training performed') from error
