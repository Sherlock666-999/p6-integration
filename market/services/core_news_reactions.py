"""Pair observed events with one verified minute source, keeping labels isolated."""
from datetime import datetime, time, timedelta
from statistics import pstdev

from market.services.core_research_windows import TAIPEI
from market.services.probabilistic_core import ObservationClock

MINUTE = timedelta(minutes=1)
HORIZONS = (5, 15, 30)


def _known(row, cutoff):
    return row.available_at is not None and ObservationClock(
        row.bar_end_at,row.available_at,row.first_seen_at,row.source,row.revision,
    ).known_at(cutoff)


def _same_tape(rows, market, symbol):
    rows=list(rows)
    if any((row.exchange,row.symbol,row.timeframe)!=(market,symbol,"1m") or
           row.bar_end_at-row.bar_start_at!=MINUTE for row in rows):
        raise ValueError("Cross-instrument or invalid minute tape")
    if len({row.source for row in rows})>1 or len({row.bar_start_at for row in rows})!=len(rows):
        raise ValueError("Expected one source and one revision per minute")
    return sorted(rows,key=lambda row:row.bar_start_at)


def _reference(rows,at):
    if at is None:
        return None
    row=next((row for row in reversed(rows) if row.bar_end_at<=at and _known(row,at)),None)
    return row if row and at-row.bar_end_at<=2*MINUTE else None


def _proof(row):
    if row is None:
        return None
    return {"close":str(row.close),"volume_shares":row.volume_shares,"bar_end_at":row.bar_end_at.isoformat(),
            "available_at":row.available_at.isoformat(),"source":row.source,"revision":row.revision}


def _contiguous(rows,start,stop,cutoff):
    expected=[]
    while start<stop:
        expected.append(start)
        start+=MINUTE
    matches=[row for row in rows if row.bar_start_at in expected and _known(row,cutoff)]
    return matches if expected and [row.bar_start_at for row in matches]==expected else []


def pair_event(event, minutes, *, outcome_as_of, observed_minutes_at=None, official_close=None,
               benchmark_tape=None, benchmark_as_of=None):
    """No training or forward ledger writes. A missing outcome is always null."""
    if outcome_as_of.utcoffset() is None:
        raise ValueError("Outcome time needs explicit timezone")
    clocks={name:datetime.fromisoformat(event[name]) if event.get(name) else None
            for name in ("published_at","received_at","analyzed_at","available_at")}
    received,analysis,available=(clocks[key] for key in ("received_at","analyzed_at","available_at"))
    if any(clock and clock.utcoffset() is None for clock in clocks.values()) or not (
        received and analysis and available and received<=analysis<=available<=outcome_as_of
    ) or (clocks["published_at"] and clocks["published_at"]>received):
        raise ValueError("Invalid event evidence clocks")
    rows=_same_tape(minutes,event["market"],event["symbol"])
    local=received.astimezone(TAIPEI)
    session_start=datetime.combine(local.date(),time(9),TAIPEI)
    session_end=datetime.combine(local.date(),time(13,25),TAIPEI)
    output={"event_id":event["event_id"],"input_hash":event["input_hash"],
            "prediction_at":available.isoformat(),"outcome_as_of":outcome_as_of.isoformat(),
            "session":local.date().isoformat(),"features":{},
            "labels":{str(h):None for h in HORIZONS},"remaining_low":None,"official_close":None,
            "benchmark_status":"unavailable_until_matched_PIT_benchmark"}
    if local.weekday()>=5 or not session_start<=received<session_end or available>=session_end:
        return dict(output,status="outside_regular_session")
    rows=[row for row in rows if session_start<=row.bar_start_at<session_end]
    def inputs_at(at):
        return _same_tape(observed_minutes_at(at),event["market"],event["symbol"]) if observed_minutes_at else rows

    anchors={key:_reference(inputs_at(clock),clock) if clock and session_start<=clock<session_end else None
             for key,clock in clocks.items()}
    output["features"]={key:_proof(row) for key,row in anchors.items()}
    base=anchors["received_at"]
    benchmark_base=None
    benchmark_rows=[]
    if benchmark_tape and benchmark_as_of:
        market,symbol,benchmark_rows=benchmark_tape
        benchmark_rows=_same_tape(benchmark_rows,market,symbol)
        benchmark_base=_reference(_same_tape(benchmark_as_of(received),market,symbol),received)
        if base and benchmark_base and base.bar_end_at==benchmark_base.bar_end_at:
            output.update(benchmark_status="matched_at_receipt")
            output["features"]["benchmark_at_receipt"]=_proof(benchmark_base)
        else:
            benchmark_base=None
    if base:
        preceding=_contiguous(inputs_at(received),base.bar_end_at-5*MINUTE,base.bar_end_at,received)
        if preceding:
            output["features"]["prior_5m_return"]=str(base.close/preceding[0].open-1)
            volumes=[row.volume_shares for row in preceding]
            output["features"]["prior_5m_volume_shares"]=sum(volumes) if all(v is not None for v in volumes) else None
            points=[preceding[0].open]+[row.close for row in preceding]
            output["features"]["prior_5m_return_volatility"]=pstdev(
                float(right/left-1) for left,right in zip(points,points[1:]))
    # Bars starting before availability cannot become labels for the later signal.
    start=available.replace(second=0,microsecond=0)
    if start<available:
        start+=MINUTE
    for horizon in HORIZONS:
        stop=(received+timedelta(minutes=horizon)).replace(second=0,microsecond=0)
        if base and start<stop<=session_end:
            observed=_contiguous(rows,start,stop,outcome_as_of)
            if observed:
                price=observed[-1]
                stock_return=price.close/base.close-1
                benchmark=_contiguous(benchmark_rows,start,stop,outcome_as_of) if benchmark_base else []
                benchmark_return=benchmark[-1].close/benchmark_base.close-1 if benchmark else None
                output["labels"][str(horizon)]={"return_from_receipt":str(stock_return),"price":_proof(price),
                    "benchmark_return":str(benchmark_return) if benchmark_return is not None else None,
                    "abnormal_return":str(stock_return-benchmark_return) if benchmark_return is not None else None}
    remaining=_contiguous(rows,start,session_end,outcome_as_of)
    if remaining:
        output["remaining_low"]=str(min(row.low for row in remaining))
    if official_close is not None and _known(official_close,outcome_as_of):
        if (official_close.exchange,official_close.symbol,official_close.timeframe)!=(event["market"],event["symbol"],"1d"):
            raise ValueError("Official close instrument mismatch")
        if official_close.bar_end_at.astimezone(TAIPEI).date()!=local.date():
            raise ValueError("Official close session mismatch")
        output["official_close"]=_proof(official_close)
    return dict(output,status="paired" if base and any(output["labels"].values()) else "insufficient_minute_evidence")
