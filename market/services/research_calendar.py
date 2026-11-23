"""Versioned annual official-calendar observations for point-in-time features."""

from datetime import date,datetime,timedelta
import hashlib
import json
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from market.services.research_price_store import ResearchPriceStore,_utc


SCHEMA="""
CREATE TABLE IF NOT EXISTS research_calendar_observation (
    id INTEGER PRIMARY KEY,exchange TEXT NOT NULL,year INTEGER NOT NULL,
    revision TEXT NOT NULL,available_at TEXT NOT NULL,payload_json TEXT NOT NULL,payload_sha256 TEXT NOT NULL,
    UNIQUE(exchange,year,revision)
);
CREATE INDEX IF NOT EXISTS ix_research_calendar_asof
ON research_calendar_observation(exchange,year,available_at);
"""


def validate_calendar_supplements(source, *, as_of):
    """Validate retained, independently cited full-session closure evidence.

    This validates provenance contracts, not the truth of arbitrary web content.
    Acquisition must separately verify the original body/SHA and announcement.
    No supplement means the legacy annual payload/hash remains unchanged.
    """
    supplements=source.get('supplemental_closures',[])
    if not isinstance(supplements,list) or len(supplements)>30:
        raise ValueError('Bounded explicit closure evidence required')
    observed=_utc(as_of)
    source_cutoff=_utc(datetime.fromisoformat(source.get('available_at',observed)))
    if source_cutoff>observed:raise ValueError('Calendar evidence is not yet available')
    expected=({'www.twse.com.tw','wwwc.twse.com.tw','investoredu.twse.com.tw'} if source['exchange']=='TWSE'
              else {'www.tpex.org.tw'})
    required={'exchange','closed_date','source_url','body_sha256','retrieved_at',
              'source_published_on','closure_scope','verification_version'}
    seen=set()
    for item in supplements:
        if not isinstance(item,dict) or set(item)!=required:
            raise ValueError('Incomplete emergency closure provenance')
        if any(type(value) is not str for value in item.values()):
            raise ValueError('Closure proof fields must be explicit text')
        url=urlsplit(item['source_url'])
        day=date.fromisoformat(item['closed_date'])
        received=_utc(datetime.fromisoformat(item['retrieved_at']))
        received_day=datetime.fromisoformat(received).astimezone(ZoneInfo('Asia/Taipei')).date()
        published=date.fromisoformat(item['source_published_on'])
        post_event=(source['exchange']=='TWSE' and item['verification_version']=='market-association-post-event-reviewed-v1'
                    and url.hostname=='www.twsa.org.tw' and url.path=='/F01/F011.html')
        if (item['exchange']!=source['exchange'] or day.year!=source['year']
                or item['closed_date'] not in source['closed_dates']
                or url.scheme!='https' or (url.hostname not in expected and not post_event) or url.port not in (None,443)
                or url.username or url.password or url.fragment
                or not re.fullmatch('[0-9a-f]{64}',item['body_sha256'])
                or item['closure_scope']!='full_session'
                or (item['verification_version']!='official-body-reviewed-v1' and not post_event)
                or (published>day and not post_event) or published>received_day or received>source_cutoff):
            raise ValueError('Invalid market, source, SHA or closure availability')
        identity=(item['closed_date'],item['source_url'],item['body_sha256'])
        if identity in seen:raise ValueError('Duplicate closure evidence')
        seen.add(identity)
    return sorted(supplements,key=lambda item:(item['closed_date'],item['source_url'],item['body_sha256']))


class ResearchCalendarStore(ResearchPriceStore):
    def initialize(self):
        super().initialize()
        with self._connect("rw") as connection:
            connection.executescript(SCHEMA)

    def append_calendar(self,schedule,*,observed_at):
        exchange,year=schedule["exchange"],schedule["year"]
        if exchange not in {"TWSE","TPEX"} or type(year) is not int or not 2000<=year<=2100:
            raise ValueError("invalid annual calendar identity")
        parsed=urlsplit(schedule["source_url"])
        expected="www.twse.com.tw" if exchange=="TWSE" else "www.tpex.org.tw"
        if parsed.scheme!="https" or parsed.hostname!=expected or parsed.username or parsed.password:
            raise ValueError("calendar source is not the expected official HTTPS origin")
        closures=sorted(set(schedule["closed_dates"]))
        if any(date.fromisoformat(day).year!=year for day in closures):
            raise ValueError("calendar closure belongs to another year")
        available=_utc(observed_at)
        fetched=_utc(datetime.fromisoformat(schedule["fetched_at"]))
        if fetched>available:
            raise ValueError("calendar cannot be observed before provider acquisition")
        contents={"exchange":exchange,"year":year,"source_url":schedule["source_url"],"closed_dates":closures}
        supplements=validate_calendar_supplements({**schedule,'available_at':available},as_of=observed_at)
        if supplements:contents['supplemental_closures']=supplements
        content_sha=hashlib.sha256(json.dumps(contents,sort_keys=True).encode()).hexdigest()
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            prior=connection.execute("""SELECT revision,payload_json,available_at FROM research_calendar_observation
                WHERE exchange=? AND year=? ORDER BY available_at DESC,id DESC LIMIT 1""",(exchange,year)).fetchone()
            if prior and json.loads(prior[1])["content_sha256"]==content_sha:
                return False
            if prior and available<=prior[2]:
                raise ValueError("calendar corrections require a later observation timestamp")
            revision=content_sha+("."+hashlib.sha256(prior[0].encode()).hexdigest() if prior else "")
            payload={**contents,"content_sha256":content_sha,"provider_fetched_at":fetched,
                     "first_seen_at":available,"available_at":available,"revision":revision,
                     "calendar_scope":"official_annual_schedule_not_a_claim_of_emergency_closure_completeness"}
            if supplements:
                payload['calendar_scope']='official_annual_plus_cited_emergency_closures_not_complete_certification'
                if any(s['verification_version']=='market-association-post-event-reviewed-v1' for s in supplements):
                    payload['calendar_scope']='official_annual_plus_association_post_event_reconstruction_not_original_announcement_archive'
            encoded=json.dumps(payload,sort_keys=True,separators=(",",":"))
            connection.execute("""INSERT INTO research_calendar_observation
                (exchange,year,revision,available_at,payload_json,payload_sha256) VALUES (?,?,?,?,?,?)""",
                (exchange,year,revision,available,encoded,hashlib.sha256(encoded.encode()).hexdigest()))
        return True

    def calendar_as_of(self,*,exchange,year,prediction_at):
        with self._connect("ro") as connection:
            row=connection.execute("""SELECT payload_json,payload_sha256 FROM research_calendar_observation
                WHERE exchange=? AND year=? AND available_at<=? ORDER BY available_at DESC,id DESC LIMIT 1""",
                (exchange,year,_utc(prediction_at))).fetchone()
        if row is None:
            return None
        if hashlib.sha256(row[0].encode()).hexdigest()!=row[1]:
            raise ValueError("calendar observation integrity failure")
        return json.loads(row[0])

    def sessions_as_of(self,*,exchange,since,until,prediction_at):
        if type(since) is not date or type(until) is not date or since>until or (until-since).days>730:
            raise ValueError("calendar interval requires an ordered range within 730 days")
        schedules=[]
        for year in range(since.year,until.year+1):
            value=self.calendar_as_of(exchange=exchange,year=year,prediction_at=prediction_at)
            if value is None:
                return {"status":"missing","missing_year":year,"sessions":[],"sources":schedules}
            schedules.append(value)
        closed={date.fromisoformat(day) for value in schedules for day in value["closed_dates"]}
        sessions=[]
        current=since
        while current<=until:
            if current.weekday()<5 and current not in closed:
                sessions.append(current)
            current+=timedelta(days=1)
        return {"status":"available","sessions":sessions,"sources":schedules,
                "available_at":max(value["available_at"] for value in schedules)}
