from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal as D
from io import StringIO
import json
from unittest.mock import patch

from django.core.management import call_command

from market.services.research_price_store import PriceObservation,ResearchPriceStore


def test_nominal_paths_are_not_pit_features_or_valid_long_labels(tmp_path):
    now=datetime(2026,11,20,tzinfo=timezone.utc)
    days=[]
    current=date(2025,1,2)
    while len(days)<400:
        if current.weekday()<5:
            days.append(current)
        current+=timedelta(days=1)
    store=ResearchPriceStore(tmp_path / "prices.sqlite3")
    store.initialize()
    bars=[PriceObservation("TWSE","2330","D","fixture",datetime.combine(day,time(1),timezone.utc),
        datetime.combine(day,time(5,30),timezone.utc),now,now,"v1",D("100"),D("101"),D("99"),D("100"),10000) for day in days]
    store.append(bars)
    before=store.path.read_bytes()
    output=StringIO()
    with patch("market.management.commands.audit_long_horizon_data.timezone.now",return_value=now):
        call_command("audit_long_horizon_data",price_archive=store.path,stdout=output)
    report=json.loads(output.getvalue())
    assert report["horizon_totals"]["126"]["nominal_complete_price_paths"]==214
    assert report["horizon_totals"]["252"]["nominal_complete_price_paths"]==88
    assert report["horizon_totals"]["126"]["pit_signal_windows"]==0
    assert report["horizon_totals"]["126"]["nominal_nonoverlapping_time_windows"]==2
    assert report["horizon_totals"]["252"]["nominal_nonoverlapping_time_windows"]==1
    assert report["actual_trained_models"]==0
    assert report["actual_long_backtest_results"] is None
    assert report["status"]=="blocked_data"
    assert store.path.read_bytes()==before
    scoped=StringIO()
    call_command('audit_long_horizon_data',price_archive=store.path,exchange='TWSE',symbols=['2881'],stdout=scoped)
    assert json.loads(scoped.getvalue())['price_series']==0
    assert json.loads(scoped.getvalue())['scope']['symbols']==['2881']
    selected=StringIO()
    with patch('market.management.commands.audit_long_horizon_data.timezone.now',return_value=now):
        call_command('audit_long_horizon_data',price_archive=store.path,exchange='TWSE',symbols=['2330'],price_source='fixture',stdout=selected)
    assert json.loads(selected.getvalue())['horizon_totals']==report['horizon_totals']
