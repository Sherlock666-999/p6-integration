"""Run the file-backed news collector without an ORM write path."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import partial
import json
from pathlib import Path
from time import sleep

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from market.services.core_research_windows import TAIPEI, news_window, trading_session
from market.services.news_intelligence import (
    SCHEMA, WorkerBusy, confirm_publications, connect, fetch, heartbeat, quarantine_legacy_directions, sync_source,
    stamp, utc_now, worker_lock,
)
from market.services.news_intelligence_sources import SOURCES
from market.services.news_release_calendar import earlier_check, release_plan
from market.services.sec_edgar_facts import EdgarAccess, approved_agent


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
        now=utc_now()
        window=news_window(now)
        if stop.exists() or not window:
            self.stdout.write('{"status":"outside_news_window_or_disabled","requests":0}')
            return
        session=trading_session(path.parent/"v3-calendar-observations.sqlite3",now)
        if session!="open":
            self.stdout.write(json.dumps({"status":session,"requests":0}))
            return
        session_date=now.astimezone(TAIPEI).date()

        def in_active_window(*, margin=0):
            at=utc_now()
            return at.astimezone(TAIPEI).date()==session_date and news_window(at,request_margin=margin)==window

        try:
            with worker_lock(path.with_suffix(".lock")), closing(connect(path)) as connection:
                connection.executescript(SCHEMA)
                connection.execute("PRAGMA journal_mode=WAL")
                with connection:
                    connection.execute("""UPDATE source_run SET status='interrupted',finished_at=?
                        WHERE status='checking'""",(utc_now().isoformat(),))
                    connection.execute("UPDATE source_state SET status='interrupted' WHERE status='checking'")
                revised=quarantine_legacy_directions(connection,utc_now())
                confirm_publications(connection)
                if revised:
                    self.stdout.write(json.dumps({"status":"analysis_revisions","revised_events":revised}))
                edgar_agent=approved_agent(path.parent/"sec-edgar-contact.json")
                if edgar_agent is None:
                    self.stdout.write(json.dumps({"source":"sec-edgar","status":"local_contact_not_configured",
                                                  "requests":0}))
                transport=partial(fetch,edgar_agent=edgar_agent)
                edgar=EdgarAccess()
                releases=release_plan(path.parent/"core-v2"/"event-calendar-reviewed.json",now)
                sources=sorted((source for source in SOURCES if (not source.windows or window in source.windows)
                                and (source.kind!="edgar_submissions" or edgar_agent)),
                               key=lambda source:source.feed.interval_seconds)

                def check_source(source):
                    if stop.exists() or not in_active_window(margin=15):
                        return None
                    adapter=partial(edgar.request,transport) if source.kind=="edgar_submissions" else transport
                    with closing(connect(path)) as source_db:
                        return sync_source(source_db,source,transport=adapter,scheduled=releases.get(source.feed.key,()))

                def report(future):
                    status=future.result()
                    if status:
                        self.stdout.write(json.dumps(status)+"\n",ending="")

                try:
                    with ThreadPoolExecutor(max_workers=3) as pool:
                        if not options["loop"]:
                            pending=[]
                            for source in sources:
                                if source.enabled and source.kind!="edgar_submissions" and in_active_window(margin=15):
                                    pending.append(pool.submit(check_source,source))
                            for future in pending:
                                report(future)
                            for source in sources:
                                if source.kind=="edgar_submissions" and edgar.ready():
                                    report(pool.submit(check_source,source))
                            return
                        pending={}
                        while not stop.exists() and in_active_window():
                            for key,future in list(pending.items()):
                                if future.done():
                                    report(future)
                                    del pending[key]
                            heartbeat(connection,"running",utc_now())
                            observed=utc_now()
                            cutoff=stamp(observed)
                            state={row["source"]:dict(row) for row in connection.execute(
                                "SELECT source,next_at,status,last_success_at FROM source_state")}
                            for source in sources:
                                if len(pending)>=3 or stop.exists() or not in_active_window(margin=15):
                                    break
                                key=source.feed.key
                                known=state.get(key)
                                if source.kind=="edgar_submissions" and (not edgar.ready()
                                        or any(k.startswith("edgar-") for k in pending)):
                                    continue
                                due=(known is None or (known["status"]!="permission_blocked" and
                                    (known["next_at"]<=cutoff or earlier_check(known,releases.get(key,()),observed))))
                                if source.enabled and key not in pending and due:
                                    pending[key]=pool.submit(check_source,source)
                            if stop.exists():
                                break
                            sleep(3)
                        for future in pending.values():
                            report(future)
                except KeyboardInterrupt:
                    pass
                finally:
                    heartbeat(connection,"stopped",utc_now())
        except WorkerBusy:
            self.stdout.write('{"status":"worker_already_running"}')
        except PermissionError as error:
            raise CommandError("News lock or local cache is unavailable") from error
