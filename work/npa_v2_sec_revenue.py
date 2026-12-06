"""One-time collection of original issuer revenue disclosures from SEC EDGAR."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from time import sleep
from urllib.error import HTTPError
from urllib.request import Request, build_opener
from zoneinfo import ZoneInfo

WORK=Path(__file__).resolve().parent
sys.path.insert(0,str(WORK.parent))
from market.providers.global_news import _text
from market.services.news_probability_adjustment import STRUCTURED_FEATURE_CONTRACT
from market.services.sec_edgar_facts import approved_agent
from work.npa_historical_fed import NoRedirect

ROOT=WORK/"npa-historical-bootstrap"
RIGHTS="https://www.sec.gov/about/webmaster-frequently-asked-questions"
FILING_CLOCK="https://www.sec.gov/submit-filings/filer-support-resources/how-i-guides/determine-status-my-filing"
INDEX="https://data.sec.gov/submissions/CIK0001046179.json"
ET=ZoneInfo("America/New_York")
MONTHS="January February March April May June July August September October November December".split()
MONTH="("+"|".join(MONTHS)+")"
AMOUNT=r"(\d[\d,]*(?:\.\d+)?)"
PERCENT=r"(\(?-?\d+(?:\.\d+)?\)?)"
PERIOD=re.compile(r"\bTSMC "+MONTH+r" Revenue Report\s*\(Consolidated\)",re.I)
ROW=re.compile(r"\bNet Revenue\s+"+AMOUNT+r"\s+"+AMOUNT+r"\s+"+PERCENT+r"\s+"+AMOUNT+r"\s+"+PERCENT)


def parsed_percent(value):
    return -Decimal(value[1:-1]) if value.startswith("(") and value.endswith(")") else Decimal(value)


def revenue_facts(body,filing):
    text=_text(body.decode("utf-8"))
    candidate=PERIOD.search(text)
    if candidate is None:
        raise ValueError("missing_consolidated_monthly_table")
    section=text[candidate.end():candidate.end()+1300]
    units=re.search(r"\(Unit:\s*NT\$\s*million\s*\)",section,re.I)
    row=ROW.search(section)
    if not units or not row or row.start()<units.end():
        raise ValueError("incompatible_revenue_table")
    month=MONTHS.index(candidate[1].title())+1
    header=section[:row.start()]
    first=(filing.replace(day=1)-timedelta(days=1)).replace(day=1)
    previous=(first-timedelta(days=1)).replace(day=1)
    if (first.month!=month or not re.search(fr"\b{MONTHS[month-1]}\s+{first.year}\b",header,re.I)
            or not re.search(fr"\b{MONTHS[previous.month-1]}\s+{previous.year}\b",header,re.I)
            or not re.search(fr"\b{MONTHS[month-1]}\s+{first.year-1}\b",header,re.I)):
        raise ValueError("inconsistent_reference_period")
    current,prev,yoy_prior=(Decimal(row[i].replace(",","")) for i in (1,2,4))
    mom,yoy=(parsed_percent(row[i]) for i in (3,5))
    if min(current,prev,yoy_prior)<=0 or any(abs(given-(current/base-1)*100)>Decimal(".12")
            for given,base in ((mom,prev),(yoy,yoy_prior))):
        raise ValueError("inconsistent_revenue_totals")
    return dict(reference_period=first.isoformat(),current=str(current),previous=str(prev),year_ago=str(yoy_prior),
                reported_month_change_pct=str(mom),value=float(yoy),metric="tsmc_revenue_yoy_pct",
                unit="TWD_million",basis="consolidated")


def request(url,agent):
    with build_opener(NoRedirect).open(Request(url,headers={"User-Agent":agent}),timeout=12) as response:
        data=response.read(3_000_001)
        if len(data)>3_000_000:
            raise ValueError("document_exceeds_cap")
    return data,datetime.now(timezone.utc)


def source_candidates(index):
    recent=index["filings"]["recent"]
    if str(index["cik"]).lstrip("0")!="1046179":
        raise ValueError("CIK mismatch")
    columns=("form","filingDate","accessionNumber","primaryDocument","primaryDocDescription","acceptanceDateTime")
    for form,filed,accession,filename,description,accepted in zip(*(recent[x] for x in columns),strict=True):
        if (form not in {"6-K","6-K/A"} or not "2023-05-01"<=filed<="2026-11-09"
                or "revenu" not in (filename+" "+description).casefold()):
            continue
        if not re.fullmatch(r"\d{10}-\d\d-\d{6}",accession) or not re.fullmatch(r"[a-zA-Z0-9_.-]+\.html?",filename):
            raise ValueError("unexpected SEC archive identifier")
        yield form,date.fromisoformat(filed),accession,filename,accepted


def main():
    dest=ROOT/"sec-revenue-v2.json"
    if dest.exists():
        raise SystemExit("Existing SEC archive retained.")
    agent=approved_agent(WORK/"sec-edgar-contact.json")
    if not agent:
        raise SystemExit("No verified local SEC contact.")
    raw,retrieved=request(INDEX,agent)
    index=json.loads(raw)
    candidates=list(source_candidates(index))
    outcomes=[]
    events=[]
    for form,filed,accession,filename,accepted in reversed(candidates):
        url=f"https://www.sec.gov/Archives/edgar/data/1046179/{accession.replace('-','')}/{filename}"
        sleep(.45)
        evidence=dict(accession=accession,source_url=url,form=form)
        try:
            body,at=request(url,agent)
            evidence.update(bytes=len(body),http=200,source_sha256=sha256(body).hexdigest())
            facts=revenue_facts(body,filed)
            if form.endswith("/A"):
                raise ValueError("unlinked_amendment")
            bound=datetime.combine(filed+timedelta(days=1),time(),ET)
            events.append(dict(track="historical_reconstructed",source_key="sec-tsm-monthly-revenue",
                event_id=accession,story_id=f"TWSE:2330:monthly_revenue:{facts['reference_period']}",
                market="TWSE",symbol="2330",event_type="structured",reference_period=facts["reference_period"],
                published_at=None,public_upper_bound=bound.isoformat(),actual_retrieved_at=at.isoformat(),
                accepted_at=accepted,revision_id=accession,source_url=url,source_sha256=evidence["source_sha256"],
                financial_facts=facts,research_eligible=True,rights_evidence=RIGHTS,
                clock_evidence=FILING_CLOCK,feature_contract_version=STRUCTURED_FEATURE_CONTRACT))
        except HTTPError as error:
            evidence.update(http=error.code,excluded="request_denied")
            if error.code in {401,403,429}:
                outcomes.append(evidence)
                break
        except (OSError,ValueError) as error:
            evidence["excluded"]=str(error) if type(error) is ValueError else type(error).__name__
        outcomes.append(evidence)
    duplicates={item["story_id"] for item in events if sum(other["story_id"]==item["story_id"] for other in events)>1}
    for event in events:
        if event["story_id"] in duplicates:
            event["research_eligible"]=False
    summary=dict(candidates=len(candidates),index_sha256=sha256(raw).hexdigest(),
                 index_retrieved_at=retrieved.isoformat(),requests=1+len(outcomes),
                 bytes=len(raw)+sum(item.get("bytes",0) for item in outcomes),events=events,outcomes=outcomes)
    with dest.open("x",encoding="utf-8") as handle:
        json.dump(summary,handle,indent=2,ensure_ascii=False)
    print({key:value for key,value in summary.items() if key not in {"events","outcomes"}})
    print(f"eligible months: {sum(row['research_eligible'] for row in events)}")


if __name__=="__main__":
    main()
