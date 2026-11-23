"""Read-only long-research readiness diagnostics; never turns raw paths into labels."""

from datetime import datetime,time,timezone as dt_timezone
import json
from pathlib import Path
import sqlite3,re

from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone

from market.services.research_return_adapters import action_store_type
from market.services.research_fundamentals import ResearchFundamentalStore
from market.services.research_price_store import ResearchPriceStore
from market.services.research_total_return import TAIPEI
from market.services.research_public_feeds import ResearchPublicFeedStore,official_input_readiness


class Command(BaseCommand):
    help="Audit research long-horizon inputs only; no fitting, sources, database writes or recommendations."

    def add_arguments(self,parser):
        parser.add_argument("--price-archive",type=Path,required=True)
        parser.add_argument("--fundamental-archive",type=Path)
        parser.add_argument("--action-archive",type=Path)
        parser.add_argument("--action-source")
        parser.add_argument("--public-feed-archive",type=Path)
        parser.add_argument('--exchange',choices=['TWSE','TPEX'])
        parser.add_argument('--symbols',nargs='+')
        parser.add_argument('--price-source')

    def handle(self,*args,**options):
        if bool(options["action_archive"])!=bool(options["action_source"]):
            raise CommandError("action archive and source must be specified together")
        current=timezone.now()
        symbols=options['symbols'] or []
        if (len(symbols)>10 or len(set(symbols))!=len(symbols) or any(re.fullmatch('[A-Za-z0-9._-]{1,12}',s) is None for s in symbols)):
            raise CommandError('Use at most ten fixed distinct symbols')
        def selected(row):return (not options['exchange'] or row['exchange']==options['exchange']) and (not symbols or row['symbol'] in symbols)
        try:
            store=ResearchPriceStore(options["price_archive"])
            coverage=[row for row in store.coverage() if row["timeframe"]=="D" and selected(row)
                and (not options['price_source'] or row['source']==options['price_source'])]
            if len(coverage)>100 or any(r['observed_bars']>5000 for r in coverage) or sum(r['observed_bars'] for r in coverage)>100000:
                raise CommandError('Long audit exceeds series/bar budget; select a fixed stock cohort and source')
            bars={}
            for row in coverage:
                key=(row["exchange"],row["symbol"],row["source"])
                bars[key]=store.as_of(exchange=key[0],symbol=key[1],source=key[2],timeframe="D",
                    start_at=datetime(1900,1,1,tzinfo=dt_timezone.utc),prediction_at=current)
        except sqlite3.Error as error:
            raise CommandError("Price research journal is missing or unreadable") from error
        sessions=sorted({bar.bar_start_at.astimezone(TAIPEI).date() for rows in bars.values() for bar in rows})
        results=[]
        maturity_windows={126:set(),252:set()}
        for (exchange,symbol,source),rows in sorted(bars.items()):
            by_date={row.bar_start_at.astimezone(TAIPEI).date():row for row in rows}
            counts={str(horizon):{"nominal_complete_price_paths":0,"pit_signal_windows":0,"calendar_not_matured":0,
                                  "missing_price_or_lookback_window":0} for horizon in (126,252)}
            for index in range(60,len(sessions)):
                signal=sessions[index]
                for horizon in (126,252):
                    entry=counts[str(horizon)]
                    if index+horizon>=len(sessions):
                        entry["calendar_not_matured"]+=1
                        continue
                    needed=sessions[index-60:index+horizon+1]
                    if any(day not in by_date for day in needed):
                        entry["missing_price_or_lookback_window"]+=1
                        continue
                    entry["nominal_complete_price_paths"]+=1
                    maturity_windows[horizon].add((signal,sessions[index+horizon]))
                    signal_at=datetime.combine(signal,time(20),TAIPEI)
                    if all(by_date[day].available_at is not None and by_date[day].available_at<=signal_at
                           for day in sessions[index-60:index+1]):
                        entry["pit_signal_windows"]+=1
            action_status="not_supplied"
            if options["action_archive"] and by_date:
                try:
                    action=action_store_type(options['action_source'])(options["action_archive"]).actions_as_of(exchange=exchange,symbol=symbol,
                        source=options["action_source"],starts_on=min(by_date),ends_on=max(by_date),prediction_at=current)
                    action_status=action["coverage_status"]
                except sqlite3.Error as error:
                    raise CommandError("Corporate-action journal is missing or unreadable") from error
            results.append({"exchange":exchange,"symbol":symbol,"source":source,"observed_bars":len(rows),
                "from":min(by_date).isoformat() if by_date else None,"to":max(by_date).isoformat() if by_date else None,
                "action_coverage":action_status,"horizons":counts})
        financial=[]
        financial_timestamps=None
        if options["fundamental_archive"]:
            try:
                financial=[r for r in ResearchFundamentalStore(options["fundamental_archive"]).release_coverage() if selected(r)]
                with ResearchFundamentalStore(options["fundamental_archive"])._connect("ro") as connection:
                    clauses=[];params=[]
                    if options['exchange']:clauses.append('exchange=?');params.append(options['exchange'])
                    if symbols:clauses.append('symbol IN ('+','.join('?' for _ in symbols)+')');params.extend(symbols)
                    row=connection.execute("""SELECT COUNT(*),SUM(announced_at IS NULL),MIN(first_seen_at),MAX(first_seen_at)
                        FROM research_fundamental_release"""+(' WHERE '+' AND '.join(clauses) if clauses else ''),params).fetchone()
                    financial_timestamps=dict(zip(("release_rows","unknown_announcement_rows","first_observed_at","last_observed_at"),row))
            except sqlite3.Error as error:
                raise CommandError("Financial journal is missing or unreadable") from error
        totals={str(h):{field:sum(row["horizons"][str(h)][field] for row in results)
                       for field in ("nominal_complete_price_paths","pit_signal_windows")} for h in (126,252)}
        for horizon,windows in maturity_windows.items():
            end=None
            count=0
            for start,finish in sorted(windows):
                if end is None or start>end:
                    count+=1
                    end=finish
            totals[str(horizon)]["nominal_nonoverlapping_time_windows"]=count
        official=None
        if options["public_feed_archive"]:
            try:
                official=official_input_readiness(ResearchPublicFeedStore(options["public_feed_archive"]),prediction_at=current)
            except sqlite3.Error as error:
                raise CommandError("Public official feed journal is missing or unreadable") from error
        self.stdout.write(json.dumps({"mode":"read_only_readiness_audit","as_of":current.isoformat(),
            "status":"blocked_data","servable":False,"scope":{"exchange":options['exchange'],"symbols":symbols,"price_source":options['price_source']},"price_series":len(results),"observed_session_count":len(sessions),
            "session_calendar_status":"observed_union_not_verified_official_calendar","series":results,
            "horizon_totals":totals,"financial_coverage":financial,"financial_timestamps":financial_timestamps,
            "public_official_inputs":official,
            "missing":["execution_aligned_total_return_benchmark_levels","sufficient_verified_long_PIT_feature_history",
                       "historical_action_coverage_and_execution_constraints","mature_independent_long_validation_history"],
            "actual_trained_models":0,"actual_long_backtest_results":None,
            "note":"Nominal price paths are not executable total-return labels or independent samples."}))
