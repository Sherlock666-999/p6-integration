"""Offline, known-history reconstruction. No live ledger or provider writes."""
import json
import sqlite3
from collections import defaultdict
from bisect import bisect_right
from npa_historical_multisource import Archive
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import numpy as np
import run_core_v2_intraday as five
import run_npa_information_v3 as v3
from train_probabilistic_core_v1 import (
    CHECKPOINTS, WORK, PRIOR, InstrumentConfig, research_adapter, make_sets, historical_sale_cash,
    historical_buy_cash, opening_forecast, intraday_forecast, transported_limit, ordinary_band,
)
from npa_historical_multisource import ROOT, TW, BLOCKS, Pair, counts, enough, npa, load_archive

OUT = WORK / "historical-blind-replay-v1"
FIRST, LAST = BLOCKS[-1]
MODES = ("fixed", "expanding")


def encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, default=str, separators=(",", ":"))


def digest(obj):
    return sha256(encode(obj).encode()).hexdigest()


def at(day, stamp):
    return datetime.combine(day, time.fromisoformat(stamp), TW)


class Clock:
    def __init__(self, db):
        self.db = db
        self.now = None

    def advance(self, stamp):
        if stamp.utcoffset() is None or (self.now and stamp < self.now):
            raise ValueError("Invalid time")
        self.db.commit()
        self.now = stamp

    def require(self, available):
        if not self.now or available > self.now:
            raise ValueError("Not available yet")

    def current(self, bars):
        key = self.now.replace(second=0, microsecond=0) - timedelta(minutes=1)
        self.require(key + timedelta(minutes=1))
        return bars[key].close if key in bars else None

    def news(self, archive, slot):
        # Bound the input to D2 as well: later revisions cannot shadow earlier releases.
        times, events = archive.timed(0)
        end = bisect_right(times,self.now)
        visible = Archive((),archive.sessions)
        visible.cache[0,None] = (times[:end],events[:end])
        pair = Pair(str(self.now.date()),None,None,None,self.now.isoformat())
        observed = visible.observe([pair],slot)
        return observed[0].signal, v3.available_changes(visible,observed)[0].tolist()

    def reference(self, sessions, pos, daily, cash):
        self.require(at(sessions[pos-1],"19:50"))
        close = daily[sessions[pos-1]].close
        regime = "up" if close>daily[sessions[pos-6]].close else "flat_down"
        action = cash.get(sessions[pos])
        # Future knowledge must not suppress an otherwise eligible quote.
        # A late/undated adjustment is excluded only when assessing its label.
        if action and action.announced_at and action.announced_at <= self.now:
            close -= action.cash_per_old_share
        return close, regime

    def mature(self, row, floor):
        return row["session"] < floor and at(datetime.fromisoformat(row["exit_session"]).date(),
                                            "20:07") <= self.now


def database(path):
    path.touch(exist_ok=False)
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE forecast(id INTEGER PRIMARY KEY, hash TEXT UNIQUE, body TEXT)")
    db.execute("CREATE TABLE settlement(id INTEGER PRIMARY KEY, body TEXT)")
    db.execute("CREATE TABLE freeze(hash TEXT PRIMARY KEY, body TEXT)")
    for table in ("forecast", "settlement", "freeze"):
        for op in ("UPDATE", "DELETE"):
            db.execute(f"""CREATE TRIGGER protect_{table}_{op} BEFORE {op} ON {table}
                       BEGIN SELECT RAISE(ABORT,'immutable'); END""")
    return db


def vector_fit(active, structured):
    """Same L2, date weights, step size and iterations as the original NPA."""
    design = np.asarray([npa.vector(r.signal, structured, include_macro=structured) for r in active])
    w = np.asarray(npa.weights(active))
    offsets = np.asarray([npa.logit(r.base) for r in active])
    y = np.asarray([r.outcome for r in active])
    coef = np.zeros(design.shape[1])
    penalty = npa.L2_PENALTY
    step = 1 / (penalty + .25 * np.max(np.sum(design**2, axis=1)))
    for _ in range(npa.FIT_STEPS):
        prob = 1 / (1 + np.exp(-(offsets + design @ coef)))
        coef -= step * (penalty * coef + design.T @ (w * (prob-y)))
    return coef.tolist()


def fit_news(rows, group, archive, previous):
    observed = archive.observe(rows, group)
    active = [r for r in observed if r.signal.active]
    c = counts(observed)
    coef = {}
    if c["days"] >= 60 and {r.outcome for r in rows} == {0, 1}:
        for key in ("B0-I", "B0-S"):
            coef[key] = v3.calibration(rows, slope=key == "B0-S")
    if enough(c, True):
        for key in ("B", "D"):
            coef[key] = vector_fit(active, key == "D")
    if previous:
        for key, saved in previous.items():
            if key in coef and not np.allclose(coef[key], saved, atol=1e-10, rtol=0):
                raise ValueError(f"prior fit mismatch {group} {key}")
            if key in coef or key in ("D2", "F"):
                coef[key] = saved
    return dict(coefficients=coef, counts=c, data=digest([(r.pair, r.signal) for r in observed]),
                first=min(r.session for r in rows), last=max(r.exit_session for r in rows))


def predict(p, fit, signal, extra):
    out = {"A": p}
    if p is None:
        return out
    if set(signal.stories).intersection(fit["counts"]["stories"]):
        raise ValueError("Cross-period event")
    for k, c in fit["coefficients"].items():
        if k.startswith("B0"):
            out[k] = npa.sigmoid(c[0] + c[1] * npa.logit(p))
        elif k in ("B", "D"):
            out[k] = npa.candidate_probability(p, signal, c)
        else:
            base = p if k == "D2" else out["B0-S"]
            x = [1, *signal.macro, *(extra if k == "D2" else ())]
            out[k] = npa.sigmoid(npa.logit(base) + sum(a*b for a,b in zip(c,x,strict=True))) if signal.active else base
    return out


def prepare():
    old = research_adapter()
    raw = (ROOT/"core-replay-v1.json").read_bytes()
    prior = json.loads(raw)
    dates = prior["sessions"]
    archive, receipts = load_archive(dates)
    saved = defaultdict(dict)
    for file, keys in [("evaluation-v2", {"B":"B","D":"D"}),
                       ("information-v3", {"B0_intercept":"B0-I","B0_slope":"B0-S","D2_both":"D2","F":"F"})]:
        data = json.loads((ROOT/(file+".json")).read_bytes())
        if data["source_receipts"] != receipts or data["core_sha256"] != sha256(raw).hexdigest():
            raise ValueError("Archive mismatch")
        for group, item in data["groups"].items():
            block = item["blocks"][-1]
            if tuple(block["period"]) != BLOCKS[-1]:
                raise ValueError("Wrong fold")
            for key, alias in keys.items():
                coef = block["models"].get(key, {}).get("coefficients")
                if coef:
                    saved[group][alias] = coef
    adapter = old.MARKET
    now = datetime.now(timezone.utc)
    sessions, daily, minutes, index, _, proof = adapter.load_market(old.archive.OOS_DATA_END, now)
    for key in ("calendar_sha256","daily_sha256","minute_sha256","corporate_action_coverage_sha256"):
        if proof[key] != prior["proof"][key]:
            raise ValueError(key)
    if list(map(str, sessions)) != dates:
        raise ValueError("Calendar mismatch")
    cash, unknown = adapter.load_actions(sessions, now)
    cohort = old.cohort(adapter,sessions,daily,minutes,index,cash,unknown,[])
    config = InstrumentConfig(adapter.stock_id,"TWSE",price_band=ordinary_band)
    buy,sell = old.archive.policy.BUY_PROFILE,old.archive.PROFILE
    opening, slots = make_sets(config,adapter,cohort,sessions,daily,minutes,cash,buy,sell)
    history = {}
    paths = five.minute_paths(adapter,cohort,sessions,daily,minutes,cash,research_paths=history)
    print("sources",len(cohort),len(paths),len(prior["rows"]),len(archive.events),flush=True)
    if len(cohort)!=prior["cohort_days"] or len(paths)!=prior["five_minute_days"]:
        raise ValueError("Historical coverage changed")
    return dict(sessions=sessions, dates=dates, daily=daily, minutes=minutes, config=config,
                prior=prior, history=history, cash=cash, cohort=cohort, buy=buy, sell=sell,
                receipts=receipts, archive=archive, paths=paths, slots=slots, opening=opening, saved=saved)


def freeze(src, clock, pos, fixed, mode, curves, previous):
    sessions = src["sessions"]
    floor = pos-10
    clock.require(at(sessions[floor+4],"20:07"))
    train = defaultdict(list)
    for row in src["prior"]["rows"]:
        if clock.mature(row, str(sessions[floor])):
            group = row["group"]+"/H"+str(row["horizon"])
            train[group].append(Pair(row["session"],row["exit_session"],row["p0"],row["label"],row["slot"]))
    fits = {g:fit_news(r,g,src["archive"],src["saved"][g] if fixed else None) for g,r in train.items()}
    paths = [r for r in src["paths"] if r[0]<floor]
    delta = paths[previous:]
    increment = five.fit_return_curves(src["config"],delta,src["history"],sessions,src["daily"],
                                       src["cash"],src["buy"],src["sell"])
    for m, table in increment.items():
        for h, columns in table.items():
            for col, values in columns.items():
                values.extend(curves.get(m,{}).get(h,{}).get(col,[]))
                values.sort()
    aligned = [(*r[:4],src["history"][r[1]][1]) for r in paths]
    base = {k:[r for r in v if r["pos"]<floor] for k,v in {"opening":src["opening"],**src["slots"]}.items()}
    manifest = dict(mode=mode, start=str(sessions[pos]), before=str(sessions[floor]), calibration=fits,
                    frozen_at=clock.now.isoformat(), actual=datetime.now(timezone.utc).isoformat(),
                    core=digest([base,paths,increment]), sources=src["receipts"],
                    feature_scales=npa.STRUCTURED_RELEASE_SCALES, solver=[npa.FIT_STEPS,npa.L2_PENALTY], version="2330-empirical-v1",
                    contract=npa.STRUCTURED_FEATURE_CONTRACT, code=src["code"])
    key = digest(manifest)
    clock.db.execute("INSERT INTO freeze VALUES(?,?)",(key,encode(manifest)))
    print(mode, sessions[pos], len(paths), len(fits),flush=True)
    return dict(key=key, fits=fits, curves=increment, total=len(paths), base=base,
                model=five.distributions(paths), aligned=five.distributions(aligned))


def quote(config, model, slot, reference, current, m):
    if slot in ("evening","preopen"):
        value = opening_forecast(reference,model["base"]["opening"])
        return value["predicted_open"],value["returns"],None
    if current is None:
        return None,None,None
    if slot=="5m":
        value = five.forecast(config,reference,float(current),model["model"][m])
        aligned = five.forecast(config,reference,float(current),model["aligned"][m])
        if not value:
            return None,None,None
        audit = [float(value[3]),float(aligned[3]),aligned[1]] if aligned else None
        return value[1],five.conditionals(model["curves"][m],value[1],current),audit
    # Map the legal tick once per scenario and reuse it for both horizons.
    mapped = {}
    def level(row,ratio):
        mapped[row["pos"]] = transported_limit(row,ratio,config)
        return mapped[row["pos"]]
    def net(row,ratio,h):
        sale = row["sell_cash"].get(str(h))
        return None if sale is None else sale/historical_buy_cash(datetime.fromisoformat(row["entry_date"]).date(),mapped[row["pos"]],research_adapter().archive.policy.BUY_PROFILE)-1
    value = intraday_forecast(config,current,reference,model["base"][slot],net,scenario_limit=level)
    return value["reference_buy"],value["returns"],None

def settle(src, clock, pending, pos, stamp):
    sessions = src["sessions"]
    clock.advance(at(sessions[pos],stamp))
    for fid, i, slot, cutoff, price, h, audit in pending.pop((pos,stamp),[]):
        day = sessions[i]
        clock.require(at(sessions[i+h-1],"20:05"))
        labels = src["labels"].get(i,{})
        net, hit, low = None,None,None
        action = src["cash"].get(day)
        if price is None:
            status = "unquoted"
        elif action and (not action.announced_at or action.announced_at > cutoff):
            status = "missing_evidence"
        elif "net_h"+str(h) not in labels:
            status = "missing_evidence"
        elif slot in ("preopen","evening"):
            net = labels["net_h"+str(h)]
            status = "opening"
        else:
            bars = src["minutes"][day]
            lows = [b.low for b in bars if b.started_at>=cutoff and b.volume_lots>0 and
                    (slot!="5m" or b.started_at<at(day,"13:25") or b.started_at==at(day,"13:30"))]
            if not lows or (slot=="5m" and str(day) not in src["history"]):
                status = "missing_evidence"
            else:
                low = float(min(lows))
                hit = low < price
                status = "strict" if hit else "no_entry"
                if hit:
                    sale = historical_sale_cash(i,labels,sessions,src["daily"],src["cash"],src["sell"])[str(h)]
                    net = sale/historical_buy_cash(day,Decimal(str(price)),src["buy"])-1
        body = dict(status=status, net=net, strict=hit, settled_at=clock.now.isoformat(),
                    aligned_hit=low<audit[2] if audit and low is not None else None)
        clock.db.execute("INSERT INTO settlement VALUES(?,?)",(fid,encode(body)))


def run(src, mode, path):
    db = database(path)
    clock = Clock(db)
    dates, sessions = src["dates"],src["sessions"]
    start, end = dates.index(FIRST),dates.index(LAST)
    model = None
    pending = defaultdict(list)
    for i in range(start,end+1):
        day, prev = sessions[i], sessions[i-1]
        clock.advance(at(prev,"19:50"))
        if not model or (mode=="expanding" and day.month!=prev.month):
            model = freeze(src,clock,i,not model,mode,model["curves"] if model else {},model["total"] if model else 0)
        schedule = [(at(prev,"20:00"),"evening",0),(at(day,"08:30"),"news",0),
                    (at(day,"08:35"),"overseas_unavailable",0),(at(day,"08:45"),"preopen",0)]
        schedule.extend((at(day,s),s,0) for s in CHECKPOINTS)
        schedule.extend((at(day,"09:00")+timedelta(minutes=m,seconds=24),"5m",m) for m in five.SLOTS)
        bars = {b.started_at:b for b in src["minutes"].get(day,[])}
        for stamp,slot,m in sorted(schedule):
            clock.advance(stamp)
            if slot in ("news","overseas_unavailable"):
                continue
            reference, regime = clock.reference(sessions,i,src["daily"],src["cash"])
            if reference is None:
                price,returns,audit = None,None,None
            else:
                current = None if slot in ("evening","preopen") else clock.current(bars)
                price,returns,audit = quote(src["config"],model,slot,reference,current,m)
            if stamp not in src["signals"]:
                src["signals"][stamp] = clock.news(src["archive"],slot)
            signal,extra = src["signals"][stamp]
            for h in (3,5):
                group = slot+"/H"+str(h)
                p = returns[str(h)]["win_probability"] if returns else None
                probs = predict(p,model["fits"][group],signal,extra)
                body = dict(track="historical_blind_replay",independence="known_historical_replay",
                            stock="2330",session=str(day),cutoff=stamp.isoformat(),group=group,
                            mode=mode,freeze=model["key"],p=probs,price=price,
                            price_kind="predicted_open" if slot in ("evening","preopen") else "reference_buy",
                            macro=signal.macro,extra=extra,stories=signal.stories,regime=regime,audit=audit,
                            actual=datetime.now(timezone.utc).isoformat())
                fid = db.execute("INSERT INTO forecast(hash,body) VALUES(?,?)",(digest(body),encode(body))).lastrowid
                pending[i+h-1,"20:07" if m else "20:05"].append((fid,i,slot,stamp,price,h,audit))
            if slot=="evening" and i>start:
                for t in ("20:05","20:07"):
                    settle(src,clock,pending,i-1,t)
    clock.advance(at(day,"19:50"))
    for t in ("20:05","20:07"):
        settle(src,clock,pending,end,t)
    db.commit()
    db.close()


def main():
    src = prepare()
    src["labels"] = {item["pos"]:item["labels"] for item in src["cohort"]}
    src["signals"] = {}
    src["code"] = {p.name:sha256(p.read_bytes()).hexdigest() for p in (
        Path(__file__),WORK/"train_probabilistic_core_v1.py",WORK/"run_core_v2_intraday.py",
        WORK/"run_npa_information_v3.py",WORK/"npa_historical_multisource.py",
        Path(npa.__file__),WORK.parent/"market/services/probabilistic_core.py",
        WORK.parent/"docs/v3/TWSTOCK_HISTORICAL_BLIND_REPLAY_PROTOCOL_V1.md")}
    OUT.mkdir(exist_ok=True)
    folder = OUT/datetime.now(TW).strftime("%Y%m%d-%H%M%S")
    folder.mkdir()
    print(folder,flush=True)
    for mode in MODES:
        run(src,mode,folder/(mode+".sqlite3"))
    dates = src["dates"]
    times,events = src["archive"].timed(0)
    sources = [e["source_key"] for t,e in zip(times,events) if FIRST<=str(t.date())<=LAST]
    summary = dict(observed={s:sources.count(s) for s in sorted(set(sources))},days=dates[dates.index(FIRST):dates.index(LAST)+1], events=len(src["archive"].events),
                   minutes=sum(len(v) for day,v in src["minutes"].items() if FIRST<=str(day)<=LAST),
                   code=src["code"], original=len(src["prior"]["rows"]))
    (folder/"complete.json").write_text(encode(summary),encoding="utf8")


if __name__ == "__main__":
    if not (WORK / "run_predictability_audit_v1.py").is_file():
        print(encode(dict(status="blocked_runtime_dependencies",
                          missing_adapters=["run_predictability_audit_v1"])))
        raise SystemExit(2)
    main()
