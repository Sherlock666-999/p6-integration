"""Offline recovery of the retained official daily response; default no writes."""
import json
from pathlib import Path
import sqlite3
from django.core.management.base import BaseCommand, CommandError
from market.services.research_public_feeds import ResearchPublicFeedStore
from market.services.research_receipt_reparse import reprocess_daily_receipt


class Command(BaseCommand):
    help='Reparse a journal-verified private receipt with zero HTTP requests; default dry-run.'

    def add_arguments(self,parser):
        parser.add_argument('--archive',required=True,type=Path)
        parser.add_argument('--receipt',required=True,type=Path)
        parser.add_argument('--evidence',required=True,type=Path)
        parser.add_argument('--execute',action='store_true')

    def handle(self,*args,**options):
        try:
            result=reprocess_daily_receipt(ResearchPublicFeedStore(options['archive']),options['receipt'],
                options['evidence'],execute=options['execute'])
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError) as error:
            raise CommandError('Retained receipt rejected; no HTTP request made') from error
        self.stdout.write(json.dumps(result,ensure_ascii=False))
