"""Read-only review of registered research evidence; never publishes a model."""

from datetime import datetime
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from market.services.research_registry import ResearchRegistry
from market.services.research_release import audit_release
from market.services.research_price_store import _utc


class Command(BaseCommand):
    help="Re-evaluate reported research gates and list unproven production prerequisites."

    def add_arguments(self,parser):
        parser.add_argument("--registry",type=Path,required=True)
        parser.add_argument("--as-of")

    def handle(self,*args,**options):
        try:
            now=timezone.now()
            as_of=datetime.fromisoformat(options["as_of"]) if options["as_of"] else now
            _utc(as_of)
            if as_of>now:
                raise ValueError("future review cutoff")
            audits=[audit_release(run) for run in ResearchRegistry(options["registry"]).status(prediction_at=as_of)]
        except (sqlite3.Error,ValueError,KeyError,TypeError,AttributeError) as error:
            raise CommandError("Research registry review unavailable or invalid; no model published") from error
        self.stdout.write(json.dumps({"as_of":_utc(as_of),"mode":"read_only_release_audit",
            "candidates":audits,"published_models":0,"production_predictions_enabled":False},ensure_ascii=False))
