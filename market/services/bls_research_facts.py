"""Typed public BLS series observations. The API supplies no first-release clock."""
from datetime import date
from decimal import Decimal, InvalidOperation
import json
import re

SERIES={
    "bls-cpi-research":("CUSR0000SA0","cpi_mom_pct","美國 CPI（季調月增率）"),
    "bls-payroll-research":("CES0000000001","payroll_change_thousand","美國非農就業（季調月增減）"),
}


def public_series_facts(source,body,received):
    series_id,metric,title=SERIES[source.feed.key]
    response=json.loads(body)
    if not isinstance(response,dict) or response.get("status")!="REQUEST_SUCCEEDED":
        raise ValueError("bls_series_unavailable")
    rows=response["Results"]["series"]
    if len(rows)!=1 or rows[0]["seriesID"]!=series_id:
        raise ValueError("bls_series_scope_mismatch")
    levels={}
    for row in rows[0]["data"]:
        if not re.fullmatch(r"M(?:0[1-9]|1[0-2])",row["period"]):
            continue
        day=date(int(row["year"]),int(row["period"][1:]),1)
        if row["value"] in {"","-","—","–"}:
            # Historical gaps (for example a suspended survey) do not
            # invalidate the current consecutive monthly pair.
            continue
        try:
            value=Decimal(row["value"])
        except (InvalidOperation,TypeError) as error:
            raise ValueError("bls_series_invalid_value") from error
        if day in levels or not value.is_finite() or not 0<value<10_000_000:
            raise ValueError("bls_series_invalid_value")
        levels[day]=value
    latest,prior=sorted(levels,reverse=True)[:2]
    if (latest.year*12+latest.month)-(prior.year*12+prior.month)!=1 or latest>received.date():
        raise ValueError("bls_series_nonconsecutive_period")
    now,previous=levels[latest],levels[prior]
    signal=(now/previous-1)*100 if metric=="cpi_mom_pct" else now-previous
    return {"series_id":series_id,"metric":metric,"title":title,"reference_period":latest.isoformat(),
            "previous_period":prior.isoformat(),"current_level":str(now),"prior_level":str(previous),
            "value":float(signal),"unit":"percent" if metric=="cpi_mom_pct" else "thousand_jobs",
            "release_clock":"not_provided_by_series_api","series_detail":"seasonally_adjusted"}
