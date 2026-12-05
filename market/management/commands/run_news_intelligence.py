"""Run the file-backed news collector without an ORM write path."""
from contextlib import closing
import json
from pathlib import Path
from time import sleep

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from market.services.news_intelligence import (
    SCHEMA, WorkerBusy, connect, heartbeat, quarantine_legacy_directions, sync_source, utc_now, worker_lock,
)
from market.services.news_intelligence_sources import SOURCES


class Command(BaseCommand):
    help = "Refresh due independent news feeds in the local SQLite cache."
    requires_system_checks = []

    def add_arguments(self,parser):
        parser.add_argument("--loop",action="store_true")

    def handle(self,*args,**options):
        if not getattr(settings,"INTRADAY_READ_ONLY_CACHE",False):
            raise CommandError("Use the local read-only site settings")
        path=Path(settings.BASE_DIR)/"work"/"news-intelligence-v1.sqlite3"
        stop=path.with_suffix(".stop")
        if options["loop"] and stop.exists():
            return
        try:
            with worker_lock(path.with_suffix(".lock")), closing(connect(path)) as connection:
                connection.executescript(SCHEMA)
                connection.execute("PRAGMA journal_mode=WAL")
                with connection:
                    connection.execute("""UPDATE source_run SET status='interrupted',finished_at=?
                        WHERE status='checking'""",(utc_now().isoformat(),))
                    connection.execute("UPDATE source_state SET status='interrupted' WHERE status='checking'")
                revised=quarantine_legacy_directions(connection,utc_now())
                if revised:
                    self.stdout.write(json.dumps({"status":"analysis_revisions","revised_events":revised}))
                try:
                    while not (options["loop"] and stop.exists()):
                        for source in SOURCES:
                            if options["loop"] and stop.exists():
                                break
                            heartbeat(connection,"running",utc_now())
                            status=sync_source(connection,source)
                            if status:
                                self.stdout.write(json.dumps(status)+"\n",ending="")
                        if not options["loop"] or stop.exists():
                            break
                        sleep(20)
                except KeyboardInterrupt:
                    pass
                finally:
                    heartbeat(connection,"stopped",utc_now())
        except WorkerBusy:
            self.stdout.write('{"status":"worker_already_running"}')
        except PermissionError as error:
            raise CommandError("News lock or local cache is unavailable") from error
