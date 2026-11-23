from datetime import date
from decimal import Decimal as D
from io import StringIO
import json

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from market.services.research_cost_sensitivity import compare_cost_scenarios
from market.services.trading_costs import CostProfile


def test_paired_exclusions_and_no_double_counted_inputs():
    profiles = [CostProfile("example", date(2026, 1, 1), date(2026, 12, 31),
                           D("0.001425"), D("10"), D("20"), D("0.003"), D("0"), "test assumptions")]
    trade = dict(symbol="TWSE:2330", entry_date=date(2026, 6, 1), exit_date=date(2026, 6, 4),
                 entry_price=D("100"), exit_price=D("100"), shares=1000, unit="board")
    report = compare_cost_scenarios([trade, dict(trade, symbol="TWSE:2882", entry_price=D("100.1"))], profiles)
    assert report["accepted"] == 1
    assert len(report["rejected"]) == 1
    assert report["scenarios"]["example"]["positive_count"] == 0
    assert report["legacy_proportional_baseline"]["count"] == 1
    assert report["servable"] is False
    with pytest.raises(ValueError, match="duplicate"):
        compare_cost_scenarios([trade, trade], profiles)
    with pytest.raises(ValueError, match="distinct"):
        compare_cost_scenarios([trade], profiles * 2)


def test_command_uses_decimal_text_and_does_not_need_database(tmp_path):
    payload = {"profiles": [dict(version="test", valid_from="2026-01-01", valid_through="2026-12-31",
        commission_rate="0.001425", discount_tenths="10", minimum_fee="20", sell_tax_rate="0.003",
        slippage_bps="0", source_reference="test assumptions")], "trades": [dict(symbol="TWSE:2330",
        entry_date="2026-06-01", exit_date="2026-06-04", entry_price="100", exit_price="100", shares=1000, unit="board")]}
    path = tmp_path / "cost.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    output = StringIO()
    call_command("research_cost_sensitivity", input=path, stdout=output)
    result = json.loads(output.getvalue())
    assert result["accepted"] == 1
    assert len(result["input_sha256"]) == 64
    payload["trades"][0]["entry_price"] = 100.0
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CommandError, match="decimal text"):
        call_command("research_cost_sensitivity", input=path, stdout=StringIO())
