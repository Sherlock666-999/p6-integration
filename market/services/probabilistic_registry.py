"""Isolated append-only forecast ledger shared by both product engines."""
import hashlib
import json
import logging
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
from itertools import groupby
from math import ceil, isfinite, log
from pathlib import Path
from statistics import correlation, mean, median

from market.services.probabilistic_core import SCHEMA

TYPES = frozenset(("opening","intraday"))
TRACKS = frozenset(("prospective","historical_reconstructed_development"))


def canonical(document):
    return json.dumps(document,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def digest(document):
    return hashlib.sha256(canonical(document).encode()).hexdigest()


def verified_payload(ident,raw):
    payload=json.loads(raw)
    if not isinstance(payload,dict) or payload.pop("forecast_id",None)!=ident or digest(payload)!=ident:
        raise ValueError("Stored forecast integrity mismatch")
    return dict(payload,forecast_id=ident)


def utc_iso(value):
    if not isinstance(value,datetime) or value.utcoffset() is None:
        raise ValueError("Clock must have a time zone")
    return value.astimezone(timezone.utc).isoformat()


def date_rank_ic(pairs):
    """Descriptive Spearman correlation with equal weight per target session."""
    by_date=defaultdict(list)
    for actual,predicted,_,day in pairs:
        if day:
            by_date[day].append((actual,predicted))
    if len(by_date)<3:
        return None

    def average_ranks(values):
        ranks=[0.0]*len(values)
        offset=0
        for _,group in groupby(sorted(range(len(values)),key=values.__getitem__),key=values.__getitem__):
            indices=list(group)
            rank=offset+(len(indices)+1)/2
            for index in indices:
                ranks[index]=rank
            offset+=len(indices)
        return ranks

    actual,predicted=([mean(row[i] for row in rows) for rows in by_date.values()] for i in (0,1))
    if len(set(actual))<2 or len(set(predicted))<2:
        return None
    return correlation(average_ranks(actual),average_ranks(predicted))


def _commit_observed_at():
    return datetime.now(timezone.utc)


def _save_publication_receipt(conn, ident):
    """Only after a successful new insert. Not proof of delivery to the browser."""
    observed_at = utc_iso(_commit_observed_at())
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS forecast_publication_v1(
          forecast_id TEXT PRIMARY KEY REFERENCES forecast(id),
          observed_at TEXT NOT NULL
        );
        CREATE TRIGGER IF NOT EXISTS lock_publication_update
        BEFORE UPDATE ON forecast_publication_v1
        BEGIN SELECT RAISE(ABORT,'immutable publication receipt'); END;
        CREATE TRIGGER IF NOT EXISTS lock_publication_delete
        BEFORE DELETE ON forecast_publication_v1
        BEGIN SELECT RAISE(ABORT,'immutable publication receipt'); END;
    """)
    conn.execute("INSERT INTO forecast_publication_v1 VALUES (?,?)", (ident, observed_at))


class ForecastRegistry:
    def __init__(self,path):
        self.path=Path(path)

    def open_writer(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        conn=sqlite3.connect(self.path)
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA recursive_triggers=ON")
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS forecast(
            id TEXT PRIMARY KEY,symbol TEXT NOT NULL,market TEXT NOT NULL,kind TEXT NOT NULL,
            track TEXT NOT NULL,cutoff TEXT NOT NULL,payload TEXT NOT NULL,
            UNIQUE(symbol,market,kind,track,cutoff)
        );
        CREATE TABLE IF NOT EXISTS settlement(
            forecast_id TEXT NOT NULL REFERENCES forecast(id), horizon TEXT NOT NULL,
            payload TEXT NOT NULL, PRIMARY KEY(forecast_id,horizon)
        );
        CREATE TABLE IF NOT EXISTS forecast_gap(
            symbol TEXT NOT NULL, market TEXT NOT NULL, kind TEXT NOT NULL,
            cutoff TEXT NOT NULL, discovered_at TEXT NOT NULL,
            PRIMARY KEY(symbol,market,kind,cutoff)
        );
        CREATE TABLE IF NOT EXISTS capture_audit(
            symbol TEXT NOT NULL, market TEXT NOT NULL, cutoff TEXT NOT NULL,
            observed_at TEXT NOT NULL, PRIMARY KEY(symbol,market,cutoff)
        );
        CREATE TRIGGER IF NOT EXISTS lock_capture_audit_update BEFORE UPDATE ON capture_audit
        BEGIN SELECT RAISE(ABORT,'immutable capture audit'); END;
        CREATE TRIGGER IF NOT EXISTS lock_capture_audit_delete BEFORE DELETE ON capture_audit
        BEGIN SELECT RAISE(ABORT,'immutable capture audit'); END;
        CREATE TRIGGER IF NOT EXISTS lock_forecast_gap_update BEFORE UPDATE ON forecast_gap
        BEGIN SELECT RAISE(ABORT,'immutable forecast gap'); END;
        CREATE TRIGGER IF NOT EXISTS lock_forecast_gap_delete BEFORE DELETE ON forecast_gap
        BEGIN SELECT RAISE(ABORT,'immutable forecast gap'); END;
        CREATE TRIGGER IF NOT EXISTS lock_forecast_update BEFORE UPDATE ON forecast
        BEGIN SELECT RAISE(ABORT,'immutable forecast'); END;
        CREATE TRIGGER IF NOT EXISTS lock_forecast_delete BEFORE DELETE ON forecast
        BEGIN SELECT RAISE(ABORT,'immutable forecast'); END;
        CREATE TRIGGER IF NOT EXISTS lock_settlement_update BEFORE UPDATE ON settlement
        BEGIN SELECT RAISE(ABORT,'immutable settlement'); END;
        CREATE TRIGGER IF NOT EXISTS lock_settlement_delete BEFORE DELETE ON settlement
        BEGIN SELECT RAISE(ABORT,'immutable settlement'); END;
        """)
        return conn

    def reader(self):
        return sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro",uri=True)

    def record_unobserved_slots(self, symbol, market, slots, observed_at):
        """Record absent elapsed slots, including neither forecasts nor blocked attempts."""
        observed = utc_iso(observed_at)
        new = []
        latest = None
        with closing(self.open_writer()) as conn, conn:
            for kind, cutoff in slots:
                key = utc_iso(cutoff)
                if kind not in TYPES or (observed_at - cutoff).total_seconds() < 120:
                    continue
                latest = max(latest or key,key)
                inserted = conn.execute("""
                    INSERT OR IGNORE INTO forecast_gap
                    SELECT ?,?,?,?,? WHERE NOT EXISTS (
                        SELECT 1 FROM forecast WHERE symbol=? AND market=? AND kind=?
                        AND track='prospective' AND cutoff=?
                    )
                """, (symbol,market,kind,key,observed,symbol,market,kind,key))
                if inserted.rowcount:
                    new.append({"kind":kind,"cutoff":key,"discovered_at":observed,
                                "reason":"no_forecast_or_blocked_attempt_recorded"})
            if latest is not None:
                conn.execute("INSERT OR IGNORE INTO capture_audit VALUES (?,?,?,?)",
                             (symbol,market,latest,observed))
        return new

    def prospective_counts(self,symbol,market):
        if not self.path.is_file():
            return {"settled":0,"pending":0,"no_assumed_entry":0,"price_only_settled":0}
        with closing(self.reader()) as conn:
            settled,pending,skipped,price_only=conn.execute("""
                WITH outcomes AS (
                    SELECT f.id,
                      sum(CASE WHEN s.horizon IN ('3','5') THEN 1 ELSE 0 END) AS completed,
                      max(CASE WHEN f.kind='intraday' AND s.horizon='touch'
                           AND json_type(s.payload,'$.strict_penetration')='false' THEN 1 ELSE 0 END) AS missed,
                      max(CASE WHEN f.kind='intraday' AND s.horizon='touch'
                           AND json_type(s.payload,'$.price_only')='true' THEN 1 ELSE 0 END) AS price_only
                    FROM forecast f LEFT JOIN settlement s ON s.forecast_id=f.id
                    WHERE f.symbol=? AND f.market=? AND f.track='prospective'
                    AND json_type(f.payload,'$.forecast')='object'
                    GROUP BY f.id
                )
                SELECT count(CASE WHEN completed=2 THEN 1 END),
                       count(CASE WHEN completed<2 AND missed=0 AND price_only=0 THEN 1 END),
                       count(CASE WHEN completed<2 AND missed=1 THEN 1 END),
                       count(CASE WHEN price_only=1 THEN 1 END)
                FROM outcomes
            """,(symbol,market)).fetchone()
        return {"settled":settled,"pending":pending,"no_assumed_entry":skipped,"price_only_settled":price_only}

    def capture_health(self, symbol, market):
        if not self.path.is_file():
            return {"blocked_attempts":0,"unobserved_slots":None,"latest_unobserved_slot":None}
        with closing(self.reader()) as conn:
            blocked,=conn.execute("""
                SELECT count(*) FROM forecast WHERE symbol=? AND market=? AND track='prospective'
                AND json_type(payload,'$.forecast')='null'
            """,(symbol,market)).fetchone()
            tables={row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            checked=conn.execute("SELECT max(cutoff) FROM capture_audit WHERE symbol=? AND market=?",
                                 (symbol,market)).fetchone()[0] if "capture_audit" in tables else None
            gaps,latest=(conn.execute("""
                SELECT count(*),max(cutoff) FROM forecast_gap WHERE symbol=? AND market=?
            """,(symbol,market)).fetchone() if "forecast_gap" in tables else (None,None))
            if not checked and not gaps:
                gaps=None
        return {"blocked_attempts":blocked,"unobserved_slots":gaps,"latest_unobserved_slot":latest}

    def prospective_quality(self,symbol,market,*,model_version=None,calibration_version=None,intraday_slot=None):
        """Score only immutable, observed outcomes, separately by target."""
        groups=defaultdict(lambda: [0,0.0,0.0])
        price_errors,relative_errors,widths=[],[],[]
        pinball=defaultdict(list)
        sessions=defaultdict(set)
        bins=defaultdict(lambda: [0,0.0,0.0,set()])
        probability_pairs=defaultdict(list)
        return_pairs=defaultdict(list)
        return_pinball=defaultdict(lambda:defaultdict(list))
        low_pairs=[]
        if self.path.is_file():
            with closing(self.reader()) as conn:
                rows=conn.execute("""
                    SELECT f.id,f.kind,f.payload,s.horizon,s.payload
                    FROM forecast f JOIN settlement s ON s.forecast_id=f.id
                    WHERE f.symbol=? AND f.market=? AND f.track='prospective'
                    AND json_type(f.payload,'$.forecast')='object'
                    AND (? IS NULL OR json_extract(f.payload,'$.model_version')=?)
                    AND (? IS NULL OR json_extract(f.payload,'$.calibration_version')=?)
                """,(symbol,market,model_version,model_version,calibration_version,calibration_version))
                for ident,kind,forecast,horizon,payload in rows:
                    record=verified_payload(ident,forecast)
                    if kind=="intraday" and intraday_slot is not None:
                        cutoff=datetime.fromisoformat(record["data_cutoff"])
                        if cutoff.astimezone(timezone(timedelta(hours=8))).strftime("%H:%M")!=intraday_slot:
                            continue
                    prediction=record["forecast"]
                    target_session=record.get("target_session")
                    outcome=json.loads(payload)
                    if kind=="opening" and horizon=="opening":
                        if "absolute_error" in outcome and isinstance(outcome.get("interval_hit"),bool):
                            score=groups["opening_price"]
                            score[0]+=1
                            score[1]+=outcome["absolute_error"]
                            score[2]+=outcome["interval_hit"]
                            error=outcome["absolute_error"]
                            price_errors.append(error)
                            reference=prediction.get("reference")
                            if reference and reference>0:
                                relative_errors.append(error/reference)
                            quantiles=prediction.get("opening_price_quantiles") or {}
                            actual=outcome.get("actual_open")
                            if actual is not None and all(quantiles.get(k) is not None for k in ("p10","p50","p90")):
                                widths.append(quantiles["p90"]-quantiles["p10"])
                                for name,tau in (("p10",.1),("p50",.5),("p90",.9)):
                                    residual=actual-quantiles[name]
                                    pinball[name].append(max(tau*residual,(tau-1)*residual))
                            if target_session:
                                sessions["opening_price"].add(target_session)
                    else:
                        if kind=="intraday" and horizon=="touch":
                            actual=outcome.get("actual_remaining_low")
                            quantiles=prediction.get("remaining_low_quantiles") or {}
                            levels=[quantiles.get(name) for name in ("p10","p50","p90")]
                            if all(type(x) in (int,float) and isfinite(x) for x in (actual,*levels)):
                                low_pairs.append((actual,levels,target_session))
                            pairs=(("intraday_touch",prediction.get("touch_probability"),outcome.get("touched")),
                                   ("intraday_penetration",prediction.get("strict_penetration_probability"),
                                    outcome.get("strict_penetration")))
                        elif horizon in ("3","5"):
                            distribution=(prediction.get("returns") or {}).get(horizon) or {}
                            p=distribution.get("win_probability")
                            pairs=((f"{kind}_win_{horizon}d",p,outcome.get("win")),)
                            net=outcome.get("net_return")
                            expected=distribution.get("mean")
                            downside=distribution.get("downside")
                            key=f"{kind}_return_{horizon}d"
                            if all(type(x) in (int,float) and isfinite(x) for x in (net,expected,downside)):
                                return_pairs[key].append((net,expected,downside,target_session))
                            if type(net) in (int,float) and isfinite(net):
                                quantiles=distribution.get("quantiles") or {}
                                for name,tau in (("p10",.1),("p50",.5),("p90",.9)):
                                    q=quantiles.get(name)
                                    if type(q) in (int,float) and isfinite(q):
                                        residual=net-q
                                        return_pinball[key][name].append(max(tau*residual,(tau-1)*residual))
                        else:
                            continue
                        for key,p,y in pairs:
                            if not (isinstance(p,(int,float)) and not isinstance(p,bool) and 0<=p<=1 and isinstance(y,bool)):
                                continue
                            score=groups[key]
                            score[0]+=1
                            score[1]+=(p-y)**2
                            probability_pairs[key].append((p,y))
                            bucket=bins[key,min(4,int(p*5))]
                            bucket[0]+=1
                            bucket[1]+=p
                            bucket[2]+=y
                            if target_session:
                                bucket[3].add(target_session)
                                sessions[key].add(target_session)
        scores={}
        for key in ("opening_price","opening_win_3d","opening_win_5d","intraday_touch","intraday_penetration",
                    "intraday_win_3d","intraday_win_5d"):
            n,total,hits=groups[key]
            scores[key]=dict(samples=n,unique_target_sessions=len(sessions[key]),
                **({"mae":total/n if n else None,"coverage80":hits/n if n else None}
                if key=="opening_price" else {"brier":total/n if n else None}))
            if key!="opening_price":
                pairs=probability_pairs[key]
                positives=sum(y for _,y in pairs)
                negatives=n-positives
                concordant=0.0
                below=0
                counts=defaultdict(lambda:[0,0])
                for p,y in pairs:
                    counts[p][int(y)]+=1
                for negative,positive in (counts[p] for p in sorted(counts)):
                    concordant+=positive*(below+negative/2)
                    below+=negative
                scores[key].update(
                    brier_skill_vs_fixed_50=1-(total/n)/.25 if n else None,
                    auc=concordant/(positives*negatives) if positives and negatives else None,
                    log_loss=mean(-log(max(1e-15,p if y else 1-p)) for p,y in pairs) if n else None,
                    mean_predicted=mean(p for p,_ in pairs) if n else None,
                    observed_rate=positives/n if n else None,
                )
                scores[key]["calibration"]=[
                    dict(lower=i/5,upper=(i+1)/5,samples=count,unique_target_sessions=len(dates),
                         predicted=predicted/count,observed=observed/count)
                    for (_,i),(count,predicted,observed,dates) in sorted(bins.items()) if _==key
                ]
        scores["opening_price"].update(
            median_absolute_error=median(price_errors) if price_errors else None,
            relative_mae=mean(relative_errors) if relative_errors else None,
            average_interval_width=mean(widths) if widths else None,
            mean_pinball={key:mean(values) for key,values in pinball.items()},
        )
        low_errors=[abs(actual-levels[1]) for actual,levels,_ in low_pairs]
        scores["intraday_remaining_low"]=dict(
            samples=len(low_pairs),unique_target_sessions=len({day for _,_,day in low_pairs if day}),
            mae=mean(low_errors) if low_errors else None,
            median_absolute_error=median(low_errors) if low_errors else None,
            coverage80=mean(levels[0]<=actual<=levels[2] for actual,levels,_ in low_pairs) if low_pairs else None,
            average_interval_width=mean(levels[2]-levels[0] for _,levels,_ in low_pairs) if low_pairs else None,
        )
        for kind in TYPES:
            for horizon in ("3","5"):
                key=f"{kind}_return_{horizon}d"
                pairs=return_pairs[key]
                nets=sorted(y for y,_,_,_ in pairs)
                scores[key]=dict(
                    samples=len(pairs),unique_target_sessions=len({day for *_,day in pairs if day}),
                    net_mae=mean(abs(y-p) for y,p,_,_ in pairs) if pairs else None,
                    downside_mae=mean(abs(max(0,-y)-d) for y,_,d,_ in pairs) if pairs else None,
                    rank_ic=date_rank_ic(pairs),
                    mean_pinball={name:mean(values) for name,values in return_pinball[key].items()},
                    pinball_samples={name:len(values) for name,values in return_pinball[key].items()},
                    observed_mean_net=mean(nets) if nets else None,
                    worst_observed_net=nets[0] if nets else None,
                    empirical_net_cvar5=mean(nets[:ceil(len(nets)*.05)]) if len(nets)>=20 else None,
                )
        return scores

    @staticmethod
    def with_settlements(conn, rows):
        output=[]
        for ident,raw in rows:
            payload=verified_payload(ident,raw)
            payload["settlements"]={h:json.loads(v) for h,v in conn.execute(
                "select horizon,payload from settlement where forecast_id=?",(ident,))}
            output.append(payload)
        return output

    def pending(self,symbol,market):
        """Find all unresolved prospective records, independent of display pagination."""
        if not self.path.is_file():
            return []
        with closing(self.reader()) as conn:
            rows=conn.execute("""
                SELECT f.id,f.payload FROM forecast f
                WHERE f.symbol=? AND f.market=? AND f.track='prospective'
                AND json_type(f.payload,'$.forecast')='object'
                AND (SELECT count(*) FROM settlement s
                     WHERE s.forecast_id=f.id AND s.horizon IN ('3','5')) < 2
                AND NOT EXISTS (
                    SELECT 1 FROM settlement s WHERE s.forecast_id=f.id
                    AND f.kind='intraday' AND s.horizon='touch'
                    AND (json_type(s.payload,'$.strict_penetration')='false' OR json_type(s.payload,'$.price_only')='true')
                )
                ORDER BY f.cutoff,f.id
            """,(symbol,market)).fetchall()
            records = self.with_settlements(conn,rows)
            # Optional receipts must not prevent settlement of legacy forecasts.
            ids = [r["forecast_id"] for r in records if r["forecast_type"] == "intraday"]
            receipts = {}
            try:
                if ids and conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='forecast_publication_v1'"
                ).fetchone():
                    for index in range(0, len(ids), 400):
                        chunk = ids[index:index + 400]
                        markers = ",".join("?" for _ in chunk)
                        receipts.update(conn.execute(
                            "SELECT forecast_id,observed_at FROM forecast_publication_v1 "
                            f"WHERE forecast_id IN ({markers})", chunk
                        ))
            except sqlite3.Error:
                receipts.clear()
                logging.getLogger(__name__).warning("Publication receipts unavailable")
            for record in records:
                record.pop("registry_commit_observed_at", None)
                if record["forecast_id"] in receipts:
                    record["registry_commit_observed_at"] = receipts[record["forecast_id"]]
            return records

    def append(self, record, *, observe_publication=False):
        payload=dict(record,forecast_schema_version=SCHEMA)
        if record["forecast_type"] not in TYPES or record["track"] not in TRACKS:
            raise ValueError("Invalid forecast scope")
        for field in ("as_of","generated_at","data_cutoff"):
            payload[field]=utc_iso(record[field])
        if not payload["data_cutoff"]<=payload["as_of"]<=payload["generated_at"]:
            raise ValueError("Inconsistent forecast clocks")
        payload["forecast_id"]=digest(payload)
        args=(payload["forecast_id"],payload["symbol"],payload["market"],payload["forecast_type"],
              payload["track"],payload["data_cutoff"],canonical(payload))
        with closing(self.open_writer()) as conn, conn:
            inserted=conn.execute("insert into forecast values(?,?,?,?,?,?,?) on conflict do nothing",args).rowcount
            stored=conn.execute("""select id,payload from forecast where symbol=? and market=?
                                 and kind=? and track=? and cutoff=?""",args[1:6]).fetchone()
            if (inserted == 1 and observe_publication and payload["forecast_type"] == "intraday"
                    and payload["track"] == "prospective" and payload.get("forecast") is not None):
                conn.commit()
                # A crash in this gap must leave an unknown timestamp, never a
                # reconstructed one. A duplicate append never creates a receipt.
                try:
                    _save_publication_receipt(conn, stored[0])
                    conn.commit()
                except sqlite3.Error:
                    conn.rollback()
                    logging.getLogger(__name__).warning("Forecast committed without publication receipt")
        return verified_payload(*stored)

    def settle(self, forecast_id, horizon, document):
        if horizon not in ("opening","touch","3","5"):
            raise ValueError("Invalid settlement target")
        with closing(self.open_writer()) as conn, conn:
            conn.execute("insert into settlement values(?,?,?) on conflict do nothing",
                         (forecast_id,horizon,canonical(document)))
            raw=conn.execute("select payload from settlement where forecast_id=? and horizon=?",
                             (forecast_id,horizon)).fetchone()
        return json.loads(raw[0])

    def list(self,symbol,market,kind=None,*,track="prospective",limit=30):
        if not self.path.is_file():
            return []
        with closing(self.reader()) as conn:
            args=[symbol,market,track]
            where="symbol=? and market=? and track=?"
            if kind is not None:
                if kind not in TYPES:
                    raise ValueError("Invalid forecast type")
                where+=" and kind=?"
                args.append(kind)
            rows=conn.execute(f"select id,payload from forecast where {where} order by cutoff desc limit ?",
                              (*args,max(1,min(limit,250)))).fetchall()
            return self.with_settlements(conn,rows)

    def by_ids(self,identifiers):
        """Read authoritative records with settlement evidence from this ledger only."""
        if not identifiers or not self.path.is_file():
            return []
        output=[]
        with closing(self.reader()) as conn, conn:
            conn.execute("BEGIN")
            for start in range(0,len(identifiers),100):
                batch=identifiers[start:start+100]
                marks=",".join("?" for _ in batch)
                rows=conn.execute(f"SELECT id,payload FROM forecast WHERE id IN ({marks})",batch)
                output.extend(self.with_settlements(conn,rows))
        return output
