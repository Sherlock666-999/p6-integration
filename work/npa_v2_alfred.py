"""Download first observed monthly BLS releases from official ALFRED graph vintages."""
import csv
from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import sys
from time import sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from zoneinfo import ZoneInfo

WORK=Path(__file__).resolve().parent
sys.path.insert(0,str(WORK.parent))
from market.services.news_probability_adjustment import STRUCTURED_FEATURE_CONTRACT
from work.npa_historical_fed import NoRedirect

ROOT=WORK/"npa-historical-bootstrap"
PUBLIC="https://alfred.stlouisfed.org"
API="https://api.stlouisfed.org/fred"
RIGHTS="https://www.bls.gov/bls/linksite.htm"
HELP="https://alfred.stlouisfed.org/help/downloaddata"
CT=ZoneInfo("America/Chicago")
SERIES={"CPIAUCSL":"cpi_mom_pct","PAYEMS":"payroll_change_thousand"}
FIRST=date(2023,4,1)
LAST=date(2026,11,9)
OPTION=re.compile(rb'<option\s+value="(\d{4}-\d\d-\d\d)"[^>]*>')


def request(url):
    req=Request(url,headers={"User-Agent":"TWStock CORE historical economic data"})
    with build_opener(NoRedirect).open(req,timeout=14) as res:
        raw=res.read(2_000_001)
        if len(raw)>2_000_000:
            raise ValueError("oversize_response")
    return raw,datetime.now(timezone.utc)


def public_vintages(raw):
    return sorted({d for value in OPTION.findall(raw) if FIRST<=(d:=date.fromisoformat(value.decode()))<=LAST})


def monthly_values(raw,series,vintage):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    header=f"{series}_{vintage:%Y%m%d}"
    if reader.fieldnames!=["observation_date",header]:
        raise ValueError("unexpected_vintage_column")
    values={}
    for row in reader:
        month=date.fromisoformat(row["observation_date"])
        value=row[header]
        if value not in ("","."):
            values[month]=Decimal(value)
    return values


def make_event(series,vintage,values,previous,at,public_url,body):
    months=sorted(values)
    if len(months)<2:
        raise ValueError("missing_monthly_pair")
    month,prior=months[-1],months[-2]
    if prior!=(month-timedelta(days=1)).replace(day=1) or month>=vintage.replace(day=1):
        raise ValueError("nonconsecutive_month")
    if previous and month<=max(previous):
        return None
    current,prior_revised=values[month],values[prior]
    if not all(value.is_finite() and value>0 for value in (current,prior_revised)):
        raise ValueError("invalid_monthly_levels")
    value=(current/prior_revised-1)*100 if series=="CPIAUCSL" else current-prior_revised
    metric=SERIES[series]
    period=month.isoformat()
    upper=datetime.combine(vintage+timedelta(days=1),time(),CT)
    return dict(track="historical_reconstructed",source_key=f"alfred-{series}",event_id=f"{series}:{vintage}",
                story_id=f"BLS:{series}:{period}",market="TWSE",symbol="2330",event_type="structured",
                reference_period=period,published_at=None,public_upper_bound=upper.isoformat(),
                actual_retrieved_at=at.isoformat(),revision_id=vintage.isoformat(),source_url=public_url,
                source_sha256=sha256(body).hexdigest(),research_eligible=True,rights_evidence=RIGHTS,
                clock_evidence=HELP,feature_contract_version=STRUCTURED_FEATURE_CONTRACT,
                financial_facts=dict(metric=metric,current_level=str(current),previous_level=str(prior_revised),
                    previous_vintage_level=str(previous[prior]) if prior in previous else None,
                    value=float(value),prior_period=prior.isoformat(),series=series,adjustment="seasonally_adjusted",
                    surprise=None,unit="percent" if series=="CPIAUCSL" else "thousand_jobs"))


def main():
    dest=ROOT/"alfred-macro-v2.json"
    if dest.exists():
        raise SystemExit("Existing vintage archive retained.")
    key=os.environ.get("FRED_API_KEY","")
    if key and not re.fullmatch("[a-z0-9]{32}",key):
        raise SystemExit("Configured FRED key has invalid format.")
    events,attempts=[],[]
    for series in SERIES:
        try:
            if key:
                endpoint=API+"/series/vintagedates"
                raw,_=request(endpoint+"?"+urlencode(dict(series_id=series,api_key=key,file_type="json")))
                vintages=sorted(d for item in json.loads(raw)["vintage_dates"] if FIRST<=(d:=date.fromisoformat(item))<=LAST)
            else:
                endpoint=f"{PUBLIC}/series/downloaddata?seid={series}"
                raw,_=request(endpoint)
                vintages=public_vintages(raw)
            attempts.append(dict(series=series,kind="vintage_index",bytes=len(raw),vintages=len(vintages)))
        except (OSError,ValueError,KeyError) as error:
            attempts.append(dict(series=series,kind="vintage_index",status=type(error).__name__,
                                 http=getattr(error,"code",None)))
            continue
        previous={}
        for vintage in vintages:
            sleep(.5)
            date_from=(vintage-timedelta(days=145)).replace(day=1).isoformat()
            public_url=PUBLIC+"/graph/alfredgraph.csv?"+urlencode(dict(id=series,vintage_date=str(vintage),
                                                                      cosd=date_from,coed=str(vintage)))
            entry=dict(series=series,vintage=str(vintage),kind="vintage")
            try:
                if key:
                    url=API+"/series/observations?"+urlencode(dict(series_id=series,api_key=key,file_type="json",
                         realtime_start=str(vintage),realtime_end=str(vintage),observation_start=date_from,
                         observation_end=str(vintage)))
                    raw,at=request(url)
                    values={date.fromisoformat(row["date"]):Decimal(row["value"])
                            for row in json.loads(raw)["observations"] if row["value"]!="."}
                else:
                    raw,at=request(public_url)
                    values=monthly_values(raw,series,vintage)
                event=make_event(series,vintage,values,previous,at,public_url,raw)
                if event:
                    events.append(event)
                previous=values
                entry.update(bytes=len(raw),status="accepted" if event else "no_new_reference_month")
            except (OSError,ValueError,KeyError,InvalidOperation) as error:
                entry.update(status=type(error).__name__,http=getattr(error,"code",None))
                if isinstance(error,HTTPError) and error.code in {401,403,429}:
                    attempts.append(entry)
                    break
            attempts.append(entry)
    with dest.open("x",encoding="utf-8") as handle:
        json.dump(dict(events=events,attempts=attempts),handle,indent=2,ensure_ascii=False)
    print({series:sum(e["financial_facts"]["series"]==series for e in events) for series in SERIES})


if __name__=="__main__":
    main()
