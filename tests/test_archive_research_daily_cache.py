from datetime import date,datetime,timedelta,timezone
from decimal import Decimal as D
from io import StringIO
import json
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command

from market.services.research_price_store import ResearchPriceStore


NOW=datetime(2026,11,20,tzinfo=timezone.utc)


def test_cached_journal_uses_current_availability_deduplicates_and_retains_revision_chain(tmp_path):
    candle=SimpleNamespace(trade_date=date(2025,1,3),open=D("100"),high=D("100"),low=D("100"),close=D("100"),volume_shares=10000)
    cache=SimpleNamespace(instrument=SimpleNamespace(exchange="TWSE",symbol="2330"),source="fixture-provider",
        fetched_at=NOW-timedelta(days=1),candles=SimpleNamespace(order_by=lambda _field:[candle]))
    path=tmp_path / "prices.sqlite3"
    base="market.management.commands.archive_research_daily_cache."
    with patch(base+"HistoricalSeriesCache.objects") as manager, patch(base+"timezone.now",return_value=NOW) as clock:
        manager.filter.return_value.select_related.return_value.prefetch_related.return_value=[cache]
        output=StringIO()
        call_command("archive_research_daily_cache",archive=path,all_cached=True,stdout=output)
        assert not path.exists()
        for expected in (1,0):
            output=StringIO()
            call_command("archive_research_daily_cache",archive=path,all_cached=True,execute=True,stdout=output)
            assert json.loads(output.getvalue())["inserted"]==expected
        store=ResearchPriceStore(path)
        query=dict(exchange="TWSE",symbol="2330",timeframe="D",source="cached-daily:fixture-provider",
            start_at=datetime(2025,1,1,tzinfo=timezone.utc))
        assert store.as_of(**query,prediction_at=NOW-timedelta(seconds=1))==[]
        first=store.as_of(**query,prediction_at=NOW)[0]
        assert first.first_seen_at==NOW
        clock.return_value=NOW+timedelta(days=1)
        candle.open=candle.high=candle.low=candle.close=D("102")
        call_command("archive_research_daily_cache",archive=path,all_cached=True,execute=True,stdout=StringIO())
        second=store.as_of(**query,prediction_at=clock.return_value)[0]
        clock.return_value=NOW+timedelta(days=2)
        candle.open=candle.high=candle.low=candle.close=D("100")
        call_command("archive_research_daily_cache",archive=path,all_cached=True,execute=True,stdout=StringIO())
        third=store.as_of(**query,prediction_at=clock.return_value)[0]
        assert len({first.revision,second.revision,third.revision})==3
        assert store.as_of(**query,prediction_at=NOW)[0].close==D("100")
        manager.create.assert_not_called()
        manager.update.assert_not_called()
