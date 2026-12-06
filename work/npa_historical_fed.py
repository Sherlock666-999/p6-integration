"""Collect official FOMC facts into an isolated, retrospective evidence file."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
from time import perf_counter, sleep
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPRedirectHandler
from zoneinfo import ZoneInfo

WORK=Path(__file__).resolve().parent
sys.path.insert(0,str(WORK.parent))
from market.providers.global_news import _text
from market.services.fed_policy_facts import parse_statement

ORIGIN="https://www.federalreserve.gov"
INDEX=ORIGIN+"/monetarypolicy/fomccalendars.htm"
RIGHTS=ORIGIN+"/disclaimer.htm"
ROOT=WORK/"npa-historical-bootstrap"
DEST=ROOT/"fed-v2.json"
LINK=re.compile(r'href="(/newsevents/pressreleases/monetary(\d{8})[a-z]\.htm)"',re.I)
RELEASE=re.compile(r"For release at (\d{1,2}:\d{2}) ([ap])\.m\. (EDT|EST)",re.I)
ET=ZoneInfo("America/New_York")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def fetch(url):
    request=Request(url,headers={"User-Agent":"TWStock CORE historical economic research"})
    with build_opener(NoRedirect).open(request,timeout=12) as response:
        data=response.read(2_000_001)
        if len(data)>2_000_000:
            raise ValueError("unexpected_response_size")
    return data,datetime.now(timezone.utc)


def parse_event(body,key,url,actual):
    page=_text(body.decode("utf-8"))
    if "Federal Reserve issues FOMC statement" not in page:
        raise ValueError("not_primary_fomc_statement")
    matches={m.groups() for m in RELEASE.finditer(page)}
    if len(matches)!=1:
        raise ValueError("unverified_release_clock")
    clock,half,zone=next(iter(matches))
    announced=datetime.strptime(f"{key} {clock} {half.upper()}M","%Y%m%d %I:%M %p").replace(tzinfo=ET)
    if announced.tzname()!=zone.upper() or announced>actual:
        raise ValueError("inconsistent_release_clock")
    facts=parse_statement(body)
    if facts["value"] is None:
        raise ValueError("unverified_explicit_rate_change")
    return dict(track="historical_reconstructed",market="TWSE",symbol="2330",
                event_id=key,story_id=f"fomc:{key}",document=url,license=RIGHTS,
                published_at=announced.isoformat(),first_public_date=announced.date().isoformat(),
                precision="minute",release_timezone=ET.key,actual_fetched_at=actual.isoformat(),
                vintage="official_statement_archive",revision_at=None,unit="basis_point",
                source_sha256=hashlib.sha256(body).hexdigest(),facts=facts)


def main():
    if DEST.exists():
        raise SystemExit("Archive exists; use the original evidence file.")
    started=perf_counter()
    earlier=ROOT/"fed-v1.json"
    prior=json.loads(earlier.read_bytes()) if earlier.exists() else None
    if prior:
        pages={row["url"].removeprefix(ORIGIN):LINK.fullmatch(
            f'href="{row["url"].removeprefix(ORIGIN)}"')[2]
               for row in prior["audit"] if row.get("excluded")}
        index_bytes=0
        index_fields={k:prior[k] for k in ("index_sha256","index_fetched_at","index_documents")}
        events=list(prior["events"])
    else:
        body,actual=fetch(INDEX)
        pages={path:key for path,key in LINK.findall(body.decode("utf-8")) if "20230501"<=key<="20261109"}
        index_bytes=len(body)
        index_fields=dict(index_sha256=hashlib.sha256(body).hexdigest(),index_fetched_at=actual.isoformat(),
                          index_documents=len(pages))
        events=[]
    if not pages:
        raise ValueError("empty_official_archive_index")
    audit=[]
    for path,key in sorted(pages.items(),key=lambda item:item[1]):
        sleep(.35)
        url=ORIGIN+path
        try:
            raw,captured=fetch(url)
            entry=dict(url=url,http=200,bytes=len(raw))
            try:
                events.append(parse_event(raw,key,url,captured))
            except ValueError as exc:
                entry["excluded"]=str(exc)
        except HTTPError as exc:
            entry=dict(url=url,http=exc.code,excluded="fetch_rejected",bytes=0)
            audit.append(entry)
            if exc.code in (401,403,429):
                break
            continue
        except OSError as exc:
            entry=dict(url=url,http=None,excluded=type(exc).__name__,bytes=0)
        audit.append(entry)
    ids={event["story_id"] for event in events}
    if len(ids)!=len(events):
        raise ValueError("ambiguous_official_story_identity")
    payload=dict(index=INDEX,**index_fields,requests=int(prior is None)+len(audit),
                 bytes=index_bytes+sum(item["bytes"] for item in audit),seconds=perf_counter()-started,
                 events=events,audit=audit)
    DEST.parent.mkdir(parents=True,exist_ok=True)
    with DEST.open("x",encoding="utf-8") as f:
        json.dump(payload,f,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in payload.items() if k not in {"events","audit"}}))
    print(f"Typed events: {len(events)}; nonzero decisions: {sum(row['facts']['value']!=0 for row in events)}")


if __name__=="__main__":
    main()
