"""Train the predeclared price-only challenger from an exact local v1 cohort."""
import json,sqlite3
from pathlib import Path
from django.core.management.base import BaseCommand,CommandError
from market.services.research_2330_adaptive_training import run


class Command(BaseCommand):
    help='Compare adaptive limit scenarios using the pinned parent data vintage; no network or formal writes.'

    def add_arguments(self,p):
        p.add_argument('--root',required=True,type=Path)
        p.add_argument('--parent-version',required=True)
        p.add_argument('--horizon',required=True,type=int,choices=(3,5))
        p.add_argument('--execute',action='store_true')
        p.add_argument('--confirm-local-research-use',action='store_true')

    def handle(self,*args,**o):
        try:
            result=run(o['root'],parent_version=o['parent_version'],horizon=o['horizon'],
                       execute=o['execute'],confirmed=o['confirm_local_research_use'])
            self.stdout.write(json.dumps(result,ensure_ascii=False,allow_nan=False))
        except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,ArithmeticError) as error:
            # Safe local diagnostic: no credentials, raw responses, or HTTP requests.
            raise CommandError('Adaptive price research blocked: '+str(error)[:250]) from None
