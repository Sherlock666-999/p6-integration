"""Bounded, non-serving capture of licensed daily reference closes."""
from datetime import date,datetime,time,timedelta
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

WORK=Path(__file__).resolve().parent
V4=WORK/"2330-v4-cross-market-20261203"
sys.path.insert(0,str(WORK.parent))
sys.path.insert(0,str(V4))
from market.services.core_research_windows import TAIPEI, trading_session

NY=ZoneInfo("America/New_York")
LICENSE_RECEIPTS=V4/"source-capture-20261203T011459361082Z"
US={"TSM_ADR":"TSM","PHLX_SOX":"^SOX","Nasdaq_Composite":"^IXIC","NVDA":"NVDA"}
NAMES=(*US,"USD/TWD")
US_CLOSED={
    2026:frozenset(("01-01","01-19","02-16","04-03","05-25","06-19","07-03","09-07","11-26","12-25")),
    2027:frozenset(("01-01","01-18","02-15","03-26","05-31","06-18","07-05","09-06","11-25","12-24")),
}
EARLY=frozenset(("2026-11-27","2026-12-24","2027-11-26"))
CALENDAR_EVIDENCE="https://www.nyse.com/trade/hours-calendars"


def regular_closes(cutoff):
    closes=[]
    local=cutoff.astimezone(NY)
    for offset in range(14):
        day=local.date()-timedelta(days=offset)
        closed=US_CLOSED.get(day.year)
        if closed is None:
            return []
        if day.weekday()>=5 or day.strftime("%m-%d") in closed:
            continue
        timestamp=datetime.combine(day,time(13 if day.isoformat() in EARLY else 16),NY)
        if timestamp<=cutoff:
            closes.append(timestamp)
        if len(closes)==2:
            return closes
    return []


def sha(body):
    return hashlib.sha256(body).hexdigest()


def licenses():
    return {name:sha((LICENSE_RECEIPTS/f"permission-receipt-{name}.json").read_bytes())
            for name in ("finmind","cbc")}


def blob_path(folder,instrument):
    return folder/f"{instrument.replace('/','-')}.json"


def capture(now):
    local=now.astimezone(TAIPEI)
    bound=datetime.combine(local.date(),time(8,45),TAIPEI)
    if not time(8,35)<=local.time()<time(8,37):
        return {"status":"outside_capture_window","network_requests":0}
    if trading_session(WORK/"v3-calendar-observations.sqlite3",now)!="open":
        return {"status":"no_certified_taiwan_session","network_requests":0}
    expected=regular_closes(bound)
    if not expected:
        return {"status":"us_calendar_unavailable","network_requests":0}
    # Timing and previously captured receipts are usable on their own. A
    # fresh capture requires both the private permissions and its adapter.
    try:
        authorization=licenses()
    except OSError:
        return {"status":"source_permission_unavailable","network_requests":0}
    try:
        from capture_v4_cross_market_sources import CBC_API, FINMIND_API, get, read_cbc, read_finmind
    except ImportError:
        return {"status":"source_adapter_unavailable","network_requests":0}
    folder=WORK/"core-v2"/"overnight"/local.date().isoformat()
    try:
        folder.mkdir(parents=True,exist_ok=False)
    except FileExistsError:
        return {"status":"same_day_attempt_exists","network_requests":0}
    output={"session":local.date().isoformat(),"permission_receipt_sha256":authorization,
            "us_calendar_evidence":CALENDAR_EVIDENCE,"observations":{},"network_requests":0}
    for name in NAMES:
        if datetime.now(TAIPEI)>=bound-timedelta(seconds=70):
            break
        started=datetime.now(TAIPEI)
        if name=="USD/TWD":
            url=CBC_API
        else:
            params=dict(dataset="USStockPrice",data_id=US[name],start_date=expected[-1].date().isoformat(),
                        end_date=expected[0].date().isoformat())
            url=FINMIND_API+"?"+urlencode(params)
        output["network_requests"]+=1
        try:
            raw=get(url)
            received=datetime.now(TAIPEI)
            if name=="USD/TWD":
                rows=read_cbc(raw)
                rows=[row for row in rows if date.fromisoformat(row["date"])<local.date()]
                if not rows:
                    raise ValueError("No prior FX close")
                amount=rows[-1]["close"]
                event=datetime.combine(date.fromisoformat(rows[-1]["date"]),time(17),TAIPEI)
                if local.date()-event.date()>timedelta(days=4):
                    raise ValueError("Stale FX close")
            else:
                rows=read_finmind(raw,US[name])
                by_day={row["date"]:Decimal(str(row["Close"])) for row in rows}
                event=expected[0]
                close,prior=(by_day[clock.date().isoformat()] for clock in expected)
                if not all(value.is_finite() and value>0 for value in (close,prior)):
                    raise ValueError("Invalid close")
                amount=close/prior-1
            with blob_path(folder,name).open("xb") as stream:
                stream.write(raw)
            output["observations"][name]={"status":"captured","request_started_at":started.isoformat(),
                "first_seen_at":received.isoformat(),"market_event_at":event.isoformat(),
                "value":str(amount),"sha256":sha(raw)}
        except (OSError,ValueError,KeyError,RuntimeError,ArithmeticError) as error:
            output["observations"][name]={"status":"unavailable","error_type":type(error).__name__}
    output["confirmed_at"]=datetime.now(TAIPEI).isoformat()
    # Atomic visibility. A crashed capture stays absent and cannot be replayed into this cutoff.
    temporary=folder/"receipt.tmp"
    temporary.write_text(json.dumps(output,sort_keys=True,allow_nan=False),encoding="utf-8")
    temporary.rename(folder/"receipt.json")
    return {"status":"capture_completed","network_requests":output["network_requests"],
            "captured":[name for name,row in output["observations"].items() if row["status"]=="captured"]}


def snapshot(target,cutoff):
    values=dict.fromkeys(NAMES)
    folder=WORK/"core-v2"/"overnight"/target.isoformat()
    try:
        scope=json.loads((folder/"receipt.json").read_bytes())
        confirmed=datetime.fromisoformat(scope["confirmed_at"])
        if scope["session"]!=target.isoformat() or not confirmed<=cutoff or scope["permission_receipt_sha256"]!=licenses():
            return values
        expected=regular_closes(cutoff)
        for name,row in scope["observations"].items():
            if name not in values or row["status"]!="captured":
                continue
            event=datetime.fromisoformat(row["market_event_at"])
            seen=datetime.fromisoformat(row["first_seen_at"])
            if not event<=seen<=confirmed or not seen.astimezone(TAIPEI).date()==target:
                continue
            if name in US and (not expected or event!=expected[0]):
                continue
            if sha(blob_path(folder,name).read_bytes())!=row["sha256"]:
                continue
            values[name]=dict(row,available_at=scope["confirmed_at"])
    except (OSError,ValueError,TypeError,KeyError):
        return dict.fromkeys(NAMES)
    return values


if __name__=="__main__":
    print(json.dumps(capture(datetime.now(TAIPEI)),ensure_ascii=True))
