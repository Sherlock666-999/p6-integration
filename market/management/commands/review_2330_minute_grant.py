"""Install only an independently reviewed local permission record."""
import json
from pathlib import Path
import sqlite3

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from market.services.fugle_minute_grant_review import FILENAMES, record_grant
from market.services.fugle_readonly_control import configured_control


class Command(BaseCommand):
    help = 'Offline account/retention review and scoped grant install. Default is dry-run; never sends HTTP.'

    def add_arguments(self, parser):
        parser.add_argument('--scope', required=True, choices=tuple(FILENAMES))
        parser.add_argument('--review-file', required=True,
                            help='Reviewed private JSON basename in project work/; not a copied grant.')
        parser.add_argument('--execute', action='store_true')

    def handle(self, *args, **options):
        if not getattr(settings, 'INTRADAY_READ_ONLY_CACHE', False):
            raise CommandError('Read-only acceptance settings required')
        try:
            root = Path(settings.BASE_DIR) / 'work'
            if root.is_symlink():
                raise ValueError('Private root alias forbidden')
            result = record_grant(root, settings.FUGLE_API_KEY, scope=options['scope'],
                review_name=options['review_file'], control=configured_control(settings.FUGLE_API_KEY),
                execute=options['execute'])
        except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
            raise CommandError('Scoped review, evidence, expiry or account ledger unavailable; no source request made') from None
        self.stdout.write(json.dumps(result, ensure_ascii=False, allow_nan=False))
