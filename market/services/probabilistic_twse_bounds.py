"""Validate a retained public TWSE IIH observation without fetching data."""
import hashlib
import json
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo


TAIPEI = ZoneInfo("Asia/Taipei")


def validate_twse_dated_bounds(raw, receipt, *, symbol, trade_date, cutoff, tick):
    """Check a retained date-labelled report, including advance publication."""
    url=urlsplit(receipt["source_url"])
    received=datetime.fromisoformat(receipt["received_at"])
    if (url.scheme!="https" or url.netloc!="www.twse.com.tw" or url.fragment
            or url.path!="/rwd/zh/variation/TWT84U" or receipt["status"]!=200
            or hashlib.sha256(raw).hexdigest()!=receipt["sha256"]
            or received.utcoffset() is None or cutoff.utcoffset() is None or received>cutoff):
        raise ValueError("Dated TWSE report receipt is invalid or late")
    document=json.loads(raw)
    if not isinstance(document,dict) or not isinstance(document.get("fields"),list) or not isinstance(document.get("data"),list):
        raise ValueError("Dated TWSE report schema mismatch")
    fields=document["fields"]
    if any(not isinstance(row,list) or len(row)!=len(fields) for row in document["data"]):
        raise ValueError("Dated TWSE report row shape mismatch")
    rows=[row for row in document["data"] if row and row[0]==symbol]
    if (document["stat"]!="OK" or document["date"]!=trade_date.strftime("%Y%m%d")
            or fields[:5]!=["證券代號","證券名稱","漲停價","開盤競價基準","跌停價"] or len(rows)!=1):
        raise ValueError("Dated TWSE report date, fields, or symbol mismatch")
    try:
        upper,reference,lower=(Decimal(value.replace(",","")) for value in rows[0][2:5])
        if not all(value.is_finite() and value>0 for value in (lower,reference,upper)):
            raise ValueError("Invalid TWSE report prices")
        if not lower<reference<upper or lower%tick(lower) or upper%tick(upper):
            raise ValueError("Invalid TWSE report price bounds")
    except (InvalidOperation,TypeError,AttributeError):
        raise ValueError("Invalid TWSE report prices") from None
    return lower,reference,upper


def validate_twse_iih_bounds(raw, receipt, *, symbol, trade_date, cutoff, tick):
    source = urlsplit(receipt["source_url"])
    if (source.scheme != "https" or source.netloc != "www.twse.com.tw" or source.fragment
            or source.path != "/rwd/zh/IIH/company/overview"
            or parse_qs(source.query).get("code") != [symbol] or receipt["status"] != 200
            or hashlib.sha256(raw).hexdigest() != receipt["sha256"]):
        raise ValueError("TWSE IIH receipt identity or hash mismatch")
    received = datetime.fromisoformat(receipt["received_at"])
    if cutoff.utcoffset() is None or received.utcoffset() is None or received > cutoff:
        raise ValueError("TWSE IIH observation was unavailable at cutoff")
    document = json.loads(raw)
    info = document["info"]
    intra = document["intra"]
    items = intra["items"]
    if (info["status"] != "success" or info["data"]["code"] != symbol
            or intra["api_name"] != "query_intra_stock_info" or len(items) != 1
            or items[0]["stock_no"] != symbol):
        raise ValueError("TWSE IIH returned a different instrument or response type")
    row = items[0]
    event = datetime.strptime(row["trn_date"], "%Y%m%d%H%M%S").replace(tzinfo=TAIPEI)
    if event.date() != trade_date or received.astimezone(TAIPEI).date() != trade_date or event > received:
        raise ValueError("TWSE IIH row is not an observed same-session record")
    try:
        lower, upper = (Decimal(row[field]) for field in ("down_price", "up_price"))
        legal = all(value.is_finite() and value > 0 and value % tick(value) == 0 for value in (lower,upper))
    except (InvalidOperation, TypeError):
        raise ValueError("TWSE IIH bounds are invalid") from None
    if not legal or lower >= upper:
        raise ValueError("TWSE IIH bounds are invalid")
    return lower, upper


def capture_twse_dated_bounds(root, *, day, tick, clock, opener=None):
    """Retain one dated, official 2330 report at its true acquisition time."""
    from urllib.request import Request, urlopen
    from .research_return_evidence import twse_price_bands_url

    before = clock()
    if before.utcoffset() is None or before.astimezone(TAIPEI).date() != day:
        raise ValueError("Capture is not in the requested session")
    root.mkdir(parents=True, exist_ok=True)
    stamp = day.strftime("%Y%m%d")
    suffix = ".receipt.json"
    for previous in root.glob(f"twse-dated-bounds-{stamp}-*{suffix}"):
        body = previous.with_name(previous.name.removesuffix(suffix) + ".json")
        try:
            if previous.stat().st_size > 8192 or body.stat().st_size > 2_000_000:
                continue
            validate_twse_dated_bounds(body.read_bytes(), json.loads(previous.read_bytes()),
                                       symbol="2330", trade_date=day, cutoff=before, tick=tick)
        except (OSError, ValueError, TypeError, KeyError):
            continue
        return "official_bounds_already_present"

    url = twse_price_bands_url(day)
    with (opener or urlopen)(Request(url, headers={"Accept": "application/json",
                                                  "User-Agent": "Mozilla/5.0"}), timeout=5) as response:
        if response.geturl() != url:
            raise ValueError("Unexpected official report redirect")
        raw = response.read(2_000_001)
        status = response.status
    received = clock()
    if len(raw) > 2_000_000 or not before <= received or received.astimezone(TAIPEI).date() != day:
        raise ValueError("Invalid report size or receipt time")
    receipt = {"source_url": url, "status": status, "received_at": received.isoformat(),
               "sha256": hashlib.sha256(raw).hexdigest()}
    validate_twse_dated_bounds(raw, receipt, symbol="2330", trade_date=day, cutoff=received, tick=tick)
    key = f"twse-dated-bounds-{stamp}-{received.strftime('%H%M%S%f')}"
    with (root / (key + ".json")).open("xb") as file:
        file.write(raw)
    with (root / (key + suffix)).open("x", encoding="utf-8") as file:
        json.dump(receipt, file)
    return "official_bounds_saved"
