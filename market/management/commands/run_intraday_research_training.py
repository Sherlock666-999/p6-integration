"""Explicit M1 training/evaluation from original retained evidence only."""
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand, CommandError
from market.services.research_intraday_training import run_intraday_training
from market.providers.intraday import IntradayProviderError


class Command(BaseCommand):
    help = ('Audit frozen M1 training/calibration/validation/test splits. Default read only; '
            'explicit training/evaluation writes independent research artifacts, never daily models.')

    def add_arguments(self, parser):
        parser.add_argument('--root', type=Path, required=True)
        parser.add_argument('--horizon', type=int, choices=(3, 5), required=True)
        parser.add_argument('--split-plan', type=Path, required=True)
        parser.add_argument('--max-records', type=int, default=1000)
        modes = parser.add_mutually_exclusive_group()
        modes.add_argument('--dry-run', action='store_true')
        modes.add_argument('--train-execute', action='store_true')
        modes.add_argument('--evaluate-execute', action='store_true')

    def handle(self, *args, **options):
        try:
            with options['split_plan'].open('rb') as stream:
                raw = stream.read(16385)
            if len(raw) > 16384:
                raise ValueError('M1 split plan exceeds its input budget')
            plan = json.loads(raw.decode('utf-8-sig'))
            mode = 'train' if options['train_execute'] else 'evaluate' if options['evaluate_execute'] else 'dry_run'
            result = run_intraday_training(options['root'], horizon=options['horizon'], plan=plan,
                                           mode=mode, max_records=options['max_records'])
            self.stdout.write(json.dumps(result, ensure_ascii=False, allow_nan=False))
        except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, ArithmeticError, IntradayProviderError):
            raise CommandError('M1 training evidence invalid/unavailable; no daily model or live prediction modified') from None
