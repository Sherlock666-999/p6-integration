"""Persist one immutable weekly evidence report; default is read-only preflight."""
import json
from pathlib import Path
import sqlite3
from django.core.management.base import BaseCommand,CommandError
from market.services.research_weekly_monitor import run_weekly_monitor


class Command(BaseCommand):
    help='Weekly research evidence report, no market requests, training, ORM writes or publication.'

    def add_arguments(self,parser):
        parser.add_argument('--root',type=Path,required=True)
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run',action='store_true');mode.add_argument('--execute',action='store_true')

    def handle(self,*args,**options):
        try:result=run_weekly_monitor(options['root'],execute=options['execute'])
        except (OSError,ValueError,TypeError,sqlite3.Error):
            raise CommandError('Weekly monitor root, job archive or input budget invalid') from None
        self.stdout.write(json.dumps(result,ensure_ascii=False))
        if result['status']=='failed':raise CommandError('Weekly monitor failed; prior reports retained')
