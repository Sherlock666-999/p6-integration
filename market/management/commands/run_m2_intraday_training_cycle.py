"""Run a scheduled M2 research cycle without Codex or production model writes."""
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand, CommandError
from market.providers.intraday import IntradayProviderError
from market.services.research_intraday_cycle import run_training_cycle


class Command(BaseCommand):
    help = ('Plan or execute one reviewed M1 training/evaluation cycle. Default plan only; '
            'no network, production database writes, model promotion or new split generation.')

    def add_arguments(self, parser):
        parser.add_argument('--root', type=Path, required=True)
        parser.add_argument('--horizon', type=int, choices=(3, 5), required=True)
        parser.add_argument('--split-plan', type=Path, required=True)
        parser.add_argument('--expected-plan-sha256')
        parser.add_argument('--expected-runtime-sha256')
        parser.add_argument('--max-records', type=int, default=1000)
        parser.add_argument('--execute', action='store_true')

    def handle(self, *args, **options):
        try:
            result = run_training_cycle(
                options['root'], horizon=options['horizon'], plan_path=options['split_plan'],
                execute=options['execute'], expected_plan_sha256=options['expected_plan_sha256'],
                expected_runtime_sha256=options['expected_runtime_sha256'],
                max_records=options['max_records'],
            )
            self.stdout.write(json.dumps(result, ensure_ascii=False, allow_nan=False))
        except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, ArithmeticError, IntradayProviderError):
            raise CommandError('M2 research cycle blocked or failed; inspect reviewed plan and M1 job ledger') from None
