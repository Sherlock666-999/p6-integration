"""Point-in-time company metadata; current directory facts are never backdated."""

from dataclasses import asdict,dataclass
from datetime import date,datetime,timedelta,timezone
import hashlib
import json

from market.services.research_price_store import ResearchPriceStore,_utc


SCHEMA="""
CREATE TABLE IF NOT EXISTS research_company_observation (
    id INTEGER PRIMARY KEY,exchange TEXT NOT NULL,symbol TEXT NOT NULL,
    revision TEXT NOT NULL,available_at TEXT NOT NULL,payload_json TEXT NOT NULL,payload_sha256 TEXT NOT NULL,
    UNIQUE(exchange,symbol,revision)
);
CREATE INDEX IF NOT EXISTS ix_research_company_asof
ON research_company_observation(exchange,symbol,available_at);
"""


@dataclass(frozen=True)
class CompanyObservation:
    exchange:str
    symbol:str
    name:str
    aliases:tuple[str,...]
    industry_code:str
    active:bool
    currency:str
    lot_size:int
    source:str
    source_date:date|None
    first_seen_at:datetime
    available_at:datetime
    revision:str

    def metadata(self):
        if self.exchange not in {"TWSE","TPEX"} or any(not isinstance(value,str) or not value.strip()
            for value in (self.symbol,self.name,self.source,self.revision)):
            raise ValueError("company metadata requires market, stock and source identity")
        if (not isinstance(self.industry_code,str) or not isinstance(self.aliases,tuple)
            or any(not isinstance(value,str) or not value for value in self.aliases)):
            raise ValueError("company industry and aliases must be text")
        if type(self.active) is not bool or self.currency!="TWD" or type(self.lot_size) is not int or self.lot_size!=1000:
            raise ValueError("company metadata requires explicit ordinary-stock eligibility")
        if self.source_date is not None and type(self.source_date) is not date:
            raise ValueError("invalid company source date")
        seen,available=_utc(self.first_seen_at),_utc(self.available_at)
        if self.source_date is not None and self.source_date>self.available_at.astimezone(timezone(timedelta(hours=8))).date():
            raise ValueError("company source date exceeds observation availability")
        if available<seen:
            raise ValueError("company availability precedes observation")
        result=asdict(self)
        result.update(first_seen_at=seen,available_at=available,
                      source_date=self.source_date.isoformat() if self.source_date else None,aliases=list(self.aliases))
        return result


class ResearchCompanyStore(ResearchPriceStore):
    def universe_as_of(self,*,exchange,prediction_at):
        if exchange not in {'TWSE','TPEX'}:raise ValueError('Unsupported company market')
        with self._connect('ro') as connection:
            rows=connection.execute('''SELECT payload_json,payload_sha256 FROM (
                SELECT *,ROW_NUMBER() OVER(PARTITION BY symbol ORDER BY available_at DESC,id DESC) AS rank
                FROM research_company_observation WHERE exchange=? AND available_at<=?
                ) WHERE rank=1 ORDER BY symbol''',(exchange,_utc(prediction_at))).fetchall()
        output=[]
        for raw,digest in rows:
            if hashlib.sha256(raw.encode()).hexdigest()!=digest:raise ValueError('Company universe integrity failure')
            output.append(json.loads(raw))
        return output

    def initialize(self):
        super().initialize()
        with self._connect("rw") as connection:
            connection.executescript(SCHEMA)

    def append_companies(self,observations):
        inserted=0
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            for observation in observations:
                payload=observation.metadata()
                encoded=json.dumps(payload,sort_keys=True,separators=(",",":"))
                prior=connection.execute("""SELECT payload_json FROM research_company_observation
                    WHERE exchange=? AND symbol=? AND revision=?""",
                    (observation.exchange,observation.symbol,observation.revision)).fetchone()
                if prior:
                    previous=json.loads(prior[0])
                    if ({key:value for key,value in previous.items() if key not in {"first_seen_at","available_at"}}
                        !={key:value for key,value in payload.items() if key not in {"first_seen_at","available_at"}}):
                        raise ValueError("company revision conflicts with saved metadata")
                    continue
                connection.execute("""INSERT INTO research_company_observation
                    (exchange,symbol,revision,available_at,payload_json,payload_sha256) VALUES (?,?,?,?,?,?)""",
                    (observation.exchange,observation.symbol,observation.revision,payload["available_at"],encoded,
                     hashlib.sha256(encoded.encode()).hexdigest()))
                inserted+=1
        return inserted

    def company_as_of(self,*,exchange,symbol,prediction_at):
        with self._connect("ro") as connection:
            row=connection.execute("""SELECT payload_json,payload_sha256 FROM research_company_observation
                WHERE exchange=? AND symbol=? AND available_at<=? ORDER BY available_at DESC,id DESC LIMIT 1""",
                (exchange,symbol,_utc(prediction_at))).fetchone()
        if row is None:
            return None
        if hashlib.sha256(row[0].encode()).hexdigest()!=row[1]:
            raise ValueError("company observation integrity failure")
        return json.loads(row[0])
