"""Preserve cached daily prices from now, without inventing historical arrival times."""

from collections import Counter
from dataclasses import replace
from datetime import datetime, time, timedelta, timezone as dt_timezone
from hashlib import sha256
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from market.models import HistoricalSeriesCache
from market.services.research_manifest import decimal_text
from market.services.research_price_store import PriceObservation, ResearchPriceStore


TAIPEI=dt_timezone(timedelta(hours=8))


class Command(BaseCommand):
    help="Archive existing daily cache to isolated research SQLite; no API calls or provider-control writes."

    def add_arguments(self,parser):
        parser.add_argument("--archive",required=True,type=Path)
        selection=parser.add_mutually_exclusive_group(required=True)
        selection.add_argument("--all-cached",action="store_true")
        selection.add_argument("--symbols",nargs="+")
        parser.add_argument("--source")
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument("--execute",action="store_true")
        mode.add_argument("--dry-run",action="store_true")

    def handle(self,*args,**options):
        now=timezone.now()
        series=HistoricalSeriesCache.objects.filter(status="ok",timeframe="D",adjusted=False,
            instrument__active=True,instrument__asset_type="ordinary_stock").select_related("instrument").prefetch_related("candles")
        if options["symbols"]:
            series=series.filter(instrument__symbol__in=options["symbols"])
        if options["source"]:
            series=series.filter(source=options["source"])
        rows=list(series)
        if len(rows)>50:
            raise CommandError("Cached price journal batch exceeds 50 series")
        observations=[]
        identities=set()
        skipped=Counter()
        for cache in rows:
            instrument=cache.instrument
            key=(instrument.exchange,instrument.symbol,"cached-daily:"+cache.source)
            if key in identities:
                raise CommandError("Duplicate cached price source identity")
            identities.add(key)
            if cache.fetched_at is None or cache.fetched_at>now:
                skipped["cache_acquisition_unknown_or_future"]+=1
                continue
            for candle in cache.candles.order_by("trade_date"):
                start=datetime.combine(candle.trade_date,time(9),TAIPEI)
                end=datetime.combine(candle.trade_date,time(13,30),TAIPEI)
                if end>now:
                    skipped["daily_bar_not_complete"]+=1
                    continue
                if any(getattr(candle,name) is None for name in ("open","high","low","close")):
                    skipped["incomplete_daily_OHLC"]+=1
                    continue
                digest=sha256(json.dumps([candle.trade_date.isoformat(),
                    *[decimal_text(getattr(candle,name)) for name in ("open","high","low","close")],
                    candle.volume_shares],separators=(",",":")).encode()).hexdigest()
                observation=PriceObservation(instrument.exchange,instrument.symbol,"D",key[2],start,end,now,now,digest,
                    candle.open,candle.high,candle.low,candle.close,candle.volume_shares)
                observation.row()
                observations.append(observation)
        if len(observations)>100_000:
            raise CommandError("Cached daily journal batch exceeds 100,000 bars")
        inserted=0
        if options["execute"]:
            store=ResearchPriceStore(options["archive"])
            store.initialize()
            prior={}
            for exchange,symbol,source in identities:
                existing=store.as_of(exchange=exchange,symbol=symbol,timeframe="D",source=source,
                    start_at=datetime(1900,1,1,tzinfo=dt_timezone.utc),prediction_at=now)
                prior.update({(item.exchange,item.symbol,item.source,item.bar_start_at):item for item in existing})
            revised=[]
            expected=[]
            for observation in observations:
                old=prior.get((observation.exchange,observation.symbol,observation.source,observation.bar_start_at))
                expected.append(old.revision if old else None)
                if old:
                    unchanged=all(getattr(old,name)==getattr(observation,name) for name in ("open","high","low","close","volume_shares"))
                    revision=old.revision if unchanged else observation.revision+"."+sha256(old.revision.encode()).hexdigest()
                    observation=replace(observation,revision=revision)
                revised.append(observation)
            inserted=store.append(revised,expected_revisions=expected)
        self.stdout.write(json.dumps({"mode":"archived" if options["execute"] else "dry_run","observed_at":now.isoformat(),
            "series":len(identities),"observations":len(observations),"inserted":inserted,"skipped":dict(skipped),
            "source_calls":0,"provider_control_writes":0,"mysql_writes":0,
            "availability":"actual_research_acquisition_now_not_historical_market_close"}))
