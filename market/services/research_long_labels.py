"""Immutable, versioned long-horizon research label observations."""

from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal
import hashlib
import json
import re

from market.services.research_price_store import ResearchPriceStore, _utc


SCHEMA = """
CREATE TABLE IF NOT EXISTS research_long_label (
    id INTEGER PRIMARY KEY, exchange TEXT NOT NULL, symbol TEXT NOT NULL,
    horizon_sessions INTEGER NOT NULL, signal_at TEXT NOT NULL, label_version TEXT NOT NULL,
    input_sha256 TEXT NOT NULL, available_at TEXT NOT NULL, first_computed_at TEXT NOT NULL,
    payload_json TEXT NOT NULL, payload_sha256 TEXT NOT NULL,
    UNIQUE(exchange,symbol,horizon_sessions,signal_at,label_version,input_sha256)
);
CREATE INDEX IF NOT EXISTS ix_long_label_asof
ON research_long_label(exchange,symbol,horizon_sessions,available_at,signal_at);
"""


class ResearchLongLabelStore(ResearchPriceStore):
    def initialize(self):
        super().initialize()
        from market.services.research_long_label_journal import SCHEMA as JOURNAL_SCHEMA
        with self._connect("rw") as connection:
            connection.executescript(SCHEMA + JOURNAL_SCHEMA)

    def _label_values(self, label, *, computed_at=None):
        if (label.get("status")!="ready_research_label" or label.get("servable") is not False
                or label.get("research_only") is not True):
            raise ValueError("only complete research labels may be saved")
        if label.get("exchange") not in {"TWSE","TPEX"} or not label.get("symbol") or not label.get("label_version"):
            raise ValueError("label market, symbol and rule version are required")
        if type(label.get("horizon_sessions")) is not int or label["horizon_sessions"] not in {126,252}:
            raise ValueError("invalid long-label horizon")
        if re.fullmatch("[a-f0-9]{64}",label.get("input_sha256","")) is None:
            raise ValueError("label input SHA-256 is required")
        signal=_utc(datetime.fromisoformat(label["signal_at"]))
        available=_utc(datetime.fromisoformat(label["available_at"]))
        computed=_utc(computed_at or datetime.now(timezone.utc))
        if available<signal or computed<available:
            raise ValueError("label cannot be available before its signal or after computation")
        exit_date=date.fromisoformat(label["exit_date"])
        entry_date=date.fromisoformat(label["entry_date"])
        local_signal=datetime.fromisoformat(label["signal_at"]).astimezone(timezone(timedelta(hours=8)))
        exit_close=datetime.combine(exit_date,time(13,30),timezone(timedelta(hours=8)))
        if (not local_signal.date()<entry_date<=exit_date or (exit_date-local_signal.date()).days<label["horizon_sessions"]
            or available<_utc(exit_close)):
            raise ValueError("long-label maturity does not match its holding period")
        for key in ("net_total_return","net_excess_vs_frictionless_total_return_index","max_adverse_wealth_bound",
                    "gross_total_return","benchmark_total_return","cash_entitlements"):
            value=label.get(key)
            if not isinstance(value,str) or not Decimal(value).is_finite():
                raise ValueError("long-label monetary fields require finite Decimal text")
        payload=json.dumps(label,sort_keys=True,separators=(",",":"),allow_nan=False)
        digest=hashlib.sha256(payload.encode()).hexdigest()
        key=(label["exchange"],label["symbol"],label["horizon_sessions"],signal,label["label_version"],label["input_sha256"])
        return key,available,computed,payload,digest

    @staticmethod
    def _insert_label(connection, values):
        key,available,computed,payload,digest=values
        previous=connection.execute("""SELECT payload_json FROM research_long_label WHERE
            exchange=? AND symbol=? AND horizon_sessions=? AND signal_at=? AND label_version=? AND input_sha256=?""",key).fetchone()
        if previous:
            if previous[0]!=payload:
                raise ValueError("long-label input revision has conflicting output")
            return False
        connection.execute("""INSERT INTO research_long_label
            (exchange,symbol,horizon_sessions,signal_at,label_version,input_sha256,available_at,first_computed_at,payload_json,payload_sha256)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",(*key,available,computed,payload,digest))
        return True

    def append_label(self, label, *, computed_at=None):
        from market.services.research_long_label_journal import producer_contract
        values=self._label_values(label,computed_at=computed_at)
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            if producer_contract(connection) is not None:
                raise ValueError("This archive is producer-bound; append through the long-label observation journal")
            return self._insert_label(connection,values)

    def observe_batch(self, observations, *, contract, as_of, computed_at, verify_sources):
        from market.services.research_long_label_journal import append_observations
        return append_observations(self,observations,contract=contract,as_of=as_of,
                                   computed_at=computed_at,verify_sources=verify_sources)

    def labels_as_of(self, *, exchange, symbol, horizon_sessions, label_version, prediction_at,max_records=10000):
        if type(horizon_sessions) is not int or horizon_sessions not in {126,252}:
            raise ValueError("invalid long-label query horizon")
        if type(max_records) is not int or not 1<=max_records<=10000:raise ValueError('Invalid long-label record budget')
        output=[];used=0
        with self._connect("ro") as connection:
            connection.execute("BEGIN")
            rows=connection.execute("""SELECT SUBSTR(payload_json,1,1000001),payload_sha256,
                exchange,symbol,horizon_sessions,signal_at,label_version,input_sha256,available_at FROM (
                SELECT *,ROW_NUMBER() OVER (PARTITION BY signal_at ORDER BY available_at DESC,id DESC) AS rank
                FROM research_long_label WHERE exchange=? AND symbol=? AND horizon_sessions=? AND label_version=? AND available_at<=?
                ) WHERE rank=1 ORDER BY signal_at LIMIT ?""",
                (exchange,symbol,horizon_sessions,label_version,_utc(prediction_at),max_records+1))
            for index,(payload,digest,*identity) in enumerate(rows):
                if index==max_records:raise ValueError('Long-label query exceeds record budget')
                used+=len(payload.encode('utf-8'))
                if len(payload)>1000000 or used>20_000_000:raise ValueError('Long-label query exceeds byte budget')
                if hashlib.sha256(payload.encode()).hexdigest()!=digest:
                    raise ValueError("long-label integrity check failed")
                label=json.loads(payload)
                declared=[label['exchange'],label['symbol'],label['horizon_sessions'],
                    _utc(datetime.fromisoformat(label['signal_at'])),label['label_version'],label['input_sha256'],
                    _utc(datetime.fromisoformat(label['available_at']))]
                if declared!=identity:raise ValueError('long-label indexed identity mismatch')
                output.append(label)
            from market.services.research_long_label_journal import gate_observations
            output=gate_observations(connection,output,exchange=exchange,symbol=symbol,horizon=horizon_sessions,
                label_version=label_version,as_of=prediction_at,max_records=max_records)
        return output
