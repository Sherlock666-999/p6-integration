from datetime import date,datetime
from decimal import Decimal
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"work"))
from npa_historical_multisource import Archive, RIGHTS, next_observation
from npa_v2_alfred import make_event,monthly_values
from npa_v2_sec_revenue import revenue_facts
from run_npa_historical_bootstrap import Pair
from market.services import news_probability_adjustment as npa


def test_original_monthly_filing_values_and_units():
    row=b"""<html>TSMC May Revenue Report (Consolidated):
        (Unit:NT$ million) Period May 2024 April 2024 M-o-M % May 2023
        Y-o-Y % Net Revenue 229,620 236,021 (2.7) 176,537 30.1</html>"""
    result=revenue_facts(row,date(2024,6,7))
    assert result["reference_period"]=="2024-05-01"
    assert result["reported_month_change_pct"]=="-2.7" and result["value"]==30.1
    assert result["unit"]=="TWD_million" and result["year_ago"]=="176537"
    with pytest.raises(ValueError):
        revenue_facts(row.replace(b"NT$",b"USD"),date(2024,6,7))


def test_alfred_uses_previous_observation_from_same_vintage():
    payload=b"observation_date,PAYEMS_20240607\n2024-04-01,158271\n2024-05-01,158543\n"
    vintage=date(2024,6,7)
    values=monthly_values(payload,"PAYEMS",vintage)
    event=make_event("PAYEMS",vintage,values,{date(2024,4,1):Decimal(158200)},
                     datetime.fromisoformat("2026-12-06T00:00:00+00:00"),"fixture",payload)
    assert event["public_upper_bound"]=="2024-06-08T00:00:00-05:00"
    assert event["financial_facts"]["value"]==272
    assert event["financial_facts"]["previous_vintage_level"]=="158200"
    with pytest.raises(ValueError):
        monthly_values(payload,"PAYEMS",date(2024,7,1))


def test_historical_availability_and_context_stay_out_of_live_adapter():
    source="sec-tsm-monthly-revenue"
    dates=(date(2024,6,7),date(2024,6,11),date(2024,6,12))
    bound="2024-06-08T00:00:00-04:00"
    assert next_observation(npa.clock(bound),dates,source,0).isoformat()=="2024-06-11T08:31:00+08:00"
    event=dict(track="historical_reconstructed",source_key=source,rights_evidence=RIGHTS[source],
               event_id="a1",story_id="rev",revision_id="a1",reference_period="2024-05-01",source_sha256="a"*64,
               market="TWSE",symbol="2330",event_type="structured",published_at=None,public_upper_bound=bound,
               actual_retrieved_at="2026-12-06T08:31:00+08:00",research_eligible=True,
               feature_contract_version=npa.STRUCTURED_FEATURE_CONTRACT,
               financial_facts={"metric":"tsmc_revenue_yoy_pct","value":30})
    row=Pair("2024-06-11","2024-06-14",.42,1,"2024-06-11T08:45:00+08:00")
    archive=Archive([event],dates)
    assert archive.observe([row],"preopen/H3")[0].signal.stories==("rev",)
    assert not archive.observe([row],"preopen/H3",excluded_source=source)[0].signal.active
    assert not archive.observe([row],"preopen/H3",delay=30)[0].signal.active
    with pytest.raises(ValueError):
        npa.news_signal({"data_cutoff":row.slot},{"schema":"npa-historical-evidence-v2"})
