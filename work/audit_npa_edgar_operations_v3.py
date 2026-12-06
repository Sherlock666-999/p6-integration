"""Review a bounded set of approved primary EDGAR filings without retaining text."""
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.request import Request,build_opener
from zoneinfo import ZoneInfo

WORK=Path(__file__).resolve().parent
sys.path.insert(0,str(WORK.parent))
from market.providers.global_news import _text
from market.services.sec_edgar_facts import EdgarAccess,ISSUERS,approved_agent
from work.npa_historical_fed import NoRedirect

RIGHTS="https://www.sec.gov/about/webmaster-frequently-asked-questions"
ET=ZoneInfo("America/New_York")
TOPICS={"advanced_packaging":r"advanced packaging|\bCoWoS\b",
        "wafer_supply":r"wafer supply|wafer fabrication|foundry services",
        "capital_expenditure":r"capital expenditures?",
        "volume_production":r"volume production|mass production",
        "export_controls":r"export controls?|export restriction",
        "supply_disruption":r"supply disruptions?|manufacturing disruptions?"}
TSM=re.compile(r"\bTSMC\b|Taiwan Semiconductor Manufacturing",re.I)


def topics(html,direct):
    text=_text(html.decode("utf-8",errors="replace"))
    context=text if direct else " ".join(text[max(0,m.start()-175):m.end()+175] for m in TSM.finditer(text))
    return [key for key,pattern in TOPICS.items() if re.search(pattern,context,re.I)]


def retrieve(url,agent):
    with build_opener(NoRedirect).open(Request(url,headers={"User-Agent":agent}),timeout=12) as response:
        body=response.read(10_000_001)
        if len(body)>10_000_000:
            raise ValueError("oversized_primary_document")
    return body


def select(body,issuer):
    payload=json.loads(body)
    if str(payload["cik"]).zfill(10)!=issuer.cik:
        raise ValueError("Issuer scope mismatch")
    recent=payload["filings"]["recent"]
    fields=("accessionNumber","form","filingDate","primaryDocument")
    role="20-F" if "20-F" in issuer.forms else "10-K"
    return next((row for row in zip(*(recent[f] for f in fields),strict=True)
                 if row[1]==role and "2024-01-01"<=row[2]<="2026-11-09"),None)


def main():
    path=WORK/"npa-historical-bootstrap"/"operations-v3.json"
    agent=approved_agent(WORK/"sec-edgar-contact.json")
    if not agent or path.exists():
        raise SystemExit("No authorized SEC settings, or study already frozen.")
    throttle=EdgarAccess()
    rows=[]
    requests=0
    downloaded=0
    for key,issuer in ISSUERS.items():
        if not throttle.ready():
            break
        index=f"https://data.sec.gov/submissions/CIK{issuer.cik}.json"
        try:
            requests+=1
            raw=throttle.request(retrieve,index,agent)
            downloaded+=len(raw)
            row=select(raw,issuer)
            if not row:
                rows.append({"issuer":key,"status":"no_primary_filing"})
                continue
            accession,form,day,filename=row
            if not re.fullmatch(r"\d{10}-\d\d-\d{6}",accession) or not re.fullmatch(r"[a-zA-Z0-9_.-]+\.html?",filename):
                raise ValueError("unsafe_edgar_document_name")
            url=f"https://www.sec.gov/Archives/edgar/data/{int(issuer.cik)}/{accession.replace('-','')}/{filename}"
            requests+=1
            body=throttle.request(retrieve,url,agent)
            downloaded+=len(body)
            upper=datetime.fromisoformat(day).replace(tzinfo=ET)+timedelta(days=1)
            rows.append(dict(issuer=key,accession=accession,form=form,reported_date=day,
                public_upper_bound=upper.isoformat(),actual_retrieved_at=datetime.now(timezone.utc).isoformat(),
                topics=topics(body,key=="tsm"),source_url=url,source_sha256=sha256(body).hexdigest(),
                rights_evidence=RIGHTS,relationship=issuer.relationship,relationship_evidence=issuer.evidence,
                research_eligible=False,status="context_only_no_verified_signed_increment",
                transmission_direction=None))
        except (OSError,ValueError,KeyError) as error:
            rows.append(dict(issuer=key,status=type(error).__name__,
                http=error.code if isinstance(error,HTTPError) else None))
    with path.open("x",encoding="utf-8") as out:
        json.dump(dict(rows=rows,requests=requests,bytes=downloaded,attachments_downloaded=0),out,indent=2)
    print(json.dumps(dict(requests=requests,bytes=downloaded,filings={row["issuer"]:row["status"] for row in rows})))


if __name__=="__main__":
    main()
