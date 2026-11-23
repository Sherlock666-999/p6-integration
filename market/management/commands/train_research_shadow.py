"""Explicitly fit PIT-row research models, separate from validation/publication."""
from datetime import date,datetime,timedelta
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone

from market.services.daily_forecast_research import ForecastSample
from market.services.research_shadow_models import ObservedTrainingRow,audit_shadow_training,train_shadow_model,validate_shadow_model
from market.services.research_registry import ResearchRegistry


def parse_row(row):
    values=row['sample']
    if any(type(values[name]) is not str for name in ('net_return','raw_return','max_adverse')):
        raise ValueError('Return labels require Decimal text, never JSON float')
    sample=ForecastSample(values['symbol'],*map(date.fromisoformat,
        (values['signal_date'],values['entry_date'],values['exit_date'])),tuple(values['features']),
        *[Decimal(values[name]) for name in ('net_return','raw_return','max_adverse')])
    return ObservedTrainingRow(sample,datetime.fromisoformat(row['feature_available_at']),
        datetime.fromisoformat(row['label_available_at']),row['input_sha256'],row['label_sha256'],
        row['calendar_sha256'],tuple(map(date.fromisoformat,row['holding_sessions'])))


class Command(BaseCommand):
    help='Audit or fit a separate prospective research model; never run final holdout or publish.'

    def add_arguments(self,parser):
        parser.add_argument('--dataset',type=Path,required=True)
        parser.add_argument('--registry',type=Path,required=True)
        parser.add_argument('--model-id',required=True)
        parser.add_argument('--model-version',required=True)
        parser.add_argument('--horizon',type=int,choices=[3,5],required=True)
        parser.add_argument('--valid-from',type=datetime.fromisoformat,required=True)
        parser.add_argument('--expires-at',type=datetime.fromisoformat)
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run',action='store_true')
        mode.add_argument('--execute',action='store_true')

    def handle(self,*args,**options):
        try:
            with options['dataset'].open('rb') as handle:
                raw=handle.read(5_000_001)
            if len(raw)>5_000_000:
                raise ValueError('Training dataset exceeds the bounded input budget')
            document=json.loads(raw)
            if document.get('schema') not in {'observed-shadow-training-v1','observed-shadow-training-cash-v1'}:
                raise ValueError('Unrecognized observed training contract')
            registry=ResearchRegistry(options['registry'])
            dataset_sha=hashlib.sha256(raw).hexdigest()
            expires=options['expires_at'] or options['valid_from']+timedelta(days=7)
            previous=[run for run in registry.status()
                      if (run['model_id'],run['version'],run['horizon'])==
                         (options['model_id'],options['model_version'],options['horizon'])] if registry.path.exists() else []
            if previous:
                run=previous[0];artifact=run['report']
                validate_shadow_model(artifact)
                if (run['artifact_kind']!='shadow_model_json' or run['manifest']['dataset_sha256']!=dataset_sha
                        or datetime.fromisoformat(artifact['valid_from'])!=options['valid_from']
                        or datetime.fromisoformat(artifact['expires_at'])!=expires):
                    raise ValueError('Immutable shadow version already has different training intent')
                self.stdout.write(json.dumps(dict(mode='existing_immutable_artifact',fitted=False,inserted=False,
                    training_manifest=artifact['training_manifest'],calibration_manifest=artifact['calibration_manifest'],
                    trained_at=artifact['trained_at'],valid_from=artifact['valid_from'],expires_at=artifact['expires_at'],
                    servable=False,production_predictions_enabled=False)))
                return
            parser=parse_row
            if document['schema']=='observed-shadow-training-cash-v1':
                from market.services.research_cash_training import parse_cash_row
                parser=parse_cash_row
            training=[parser(row) for row in document['training']]
            calibration=[parser(row) for row in document['calibration']]
            parameters=dict(horizon=options['horizon'],trained_at=timezone.now(),
                valid_from=options['valid_from'],expires_at=expires)
            result=audit_shadow_training(training,calibration,**parameters)
            inserted=False
            if options['execute']:
                artifact=train_shadow_model(training,calibration,**parameters)
                registry.initialize()
                inserted=registry.register_shadow_model(model_id=options['model_id'],version=options['model_version'],
                    horizon=options['horizon'],artifact=artifact,
                    manifest=dict(dataset_sha256=dataset_sha,schema=document['schema'],
                        evidence_scope='row_timestamps_and_hashes_checked_not_source_certification'))
            self.stdout.write(json.dumps(dict(result,mode='registered' if options['execute'] else 'dry_run',
                fitted=bool(options['execute']),inserted=inserted,production_predictions_enabled=False)))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError) as error:
            raise CommandError('Observed shadow training unavailable or invalid; no model published') from error
