from datetime import datetime
import re

from .config import STOCKS
from .news_sources import title_key

DIRECTIONS = ["強烈偏多", "偏多", "中性", "偏空", "強烈偏空", "資料不足"]
CLASSIFICATIONS = ["CONFIRMED_FACT", "REPORTED_EXPECTATION", "UNVERIFIED", "AI_INFERENCE"]
STRING = {"type": "string"}


def obj(**properties):
    return dict(type="object", properties=properties, required=list(properties),
                additionalProperties=False)


def array(items):
    return dict(type="array", items=items)


def choice(values):
    return dict(type="string", enum=list(values))


REFS = array(STRING)
CONFIDENCE = ["高", "中", "低", "無法評估"]
SENTIMENT_INDEX = dict(zip(DIRECTIONS, (90, 70, 50, 30, 10, None)))
SIGNAL = obj(direction=choice(DIRECTIONS), confidence=choice(CONFIDENCE), reason=STRING, source_ids=REFS)
FACTOR = obj(text=STRING, source_ids=REFS)
SECTION = obj(text=STRING, source_ids=REFS)
STOCK = obj(sentiment=SIGNAL, positive=array(FACTOR), negative=array(FACTOR),
            relation=choice(["直接", "間接", "資料不足"]), transmission=STRING,
            horizon=STRING, uncertainties=array(FACTOR))
EVENT = obj(title=STRING, summary=STRING, direction=choice(DIRECTIONS),
            scope=choice(["全球", "美國", "台灣", "半導體", "個股"]), stocks=array(choice(STOCKS)),
            source_ids=REFS, evidence_strength=choice(["強", "中", "弱"]),
            classification=choice(CLASSIFICATIONS), event_key=STRING)
ANALYSIS = obj(market_summary=SECTION, global_sentiment=SIGNAL, us_sentiment=SIGNAL, taiwan_sentiment=SIGNAL,
               semiconductor_sentiment=SIGNAL, key_events=array(EVENT), bullish_factors=array(FACTOR),
               bearish_factors=array(FACTOR), risk_factors=array(FACTOR), watchlist_events=array(FACTOR),
               stock_analysis=obj(**{s: STOCK for s in STOCKS}), evidence_limitations=array(STRING),
               deep_sections=obj(macro=SECTION, asia_us=SECTION, taiwan=SECTION, supply_chain=SECTION,
                                 changes=SECTION, upcoming=SECTION))


def isolate_conclusions(data, index):
    def supported(item, allowed):
        refs = item["source_ids"]
        return bool(refs) and all(allowed(index[ref]) for ref in refs)

    def unavailable(reason):
        return dict(direction="資料不足", confidence="無法評估", reason=reason, source_ids=[])

    for symbol, stock in data["stock_analysis"].items():
        def belongs(row):
            return row.get("stock") == symbol

        if not supported(stock["sentiment"], belongs):
            stock.update(sentiment=unavailable(f"{symbol} 本次缺乏可支持個股判斷的專屬引用。"),
                         relation="資料不足", transmission="", horizon="",
                         positive=[], negative=[], uncertainties=[])
        else:
            for name in ("positive", "negative", "uncertainties"):
                stock[name] = [item for item in stock[name] if supported(item, belongs)]

    sector = data["semiconductor_sentiment"]
    def is_sector(row):
        return row.get("research_scope") == "sector"

    if (not supported(sector, is_sector)
            or not any(index[ref].get("sector_evidence") for ref in sector["source_ids"])):
        data["semiconductor_sentiment"] = unavailable("本次缺乏可支持半導體市場方向的獨立產業引用。")


def validate_analysis(data, sources, cutoff, *, isolate_stocks=False):
    from jsonschema import validate

    validate(data, ANALYSIS)
    index = {row["id"]: row for row in sources}
    if len(data["key_events"]) > 10:
        raise ValueError("too many events")

    def check(value):
        if isinstance(value, dict):
            if "source_ids" in value:
                refs = value["source_ids"]
                if len(refs) != len(set(refs)) or not set(refs) <= index.keys():
                    raise ValueError("invalid source references")
                if value.get("direction") not in (None, "資料不足") and not refs:
                    raise ValueError("missing sentiment evidence")
                if value.get("text") and not refs:
                    raise ValueError("missing section evidence")
            for item in value.values():
                check(item)
        elif isinstance(value, list):
            for item in value:
                check(item)
        elif isinstance(value, str) and (len(value) > 2500 or re.search(r"https?://", value, re.I)):
            raise ValueError("unsupported inline URL or length")

    check(data)
    if isolate_stocks:
        isolate_conclusions(data, index)
    for row in sources:
        if row["published_at"] and datetime.fromisoformat(row["published_at"]) > cutoff:
            raise ValueError("future evidence")
    signals = [data[k] for k in ("global_sentiment", "us_sentiment", "taiwan_sentiment", "semiconductor_sentiment")]
    signals.extend(row["sentiment"] for row in data["stock_analysis"].values())
    for signal in signals:
        if not signal["reason"].strip():
            raise ValueError("missing evidence interpretation")
        direction = signal["direction"]
        recent = [index[r] for r in signal["source_ids"] if index[r]["freshness"] in ("24h", "72h")]
        if direction == "資料不足":
            signal["confidence"] = "無法評估"
        elif not recent or signal["confidence"] == "無法評估":
            signal["confidence"] = "低"
        elif signal["confidence"] == "高" and len({r["provider"] for r in recent}) < 2:
            signal["confidence"] = "中"
        signal["sentiment_index"] = SENTIMENT_INDEX[direction]
    titles, keys = set(), set()
    for event in data["key_events"]:
        title, key = title_key(event["title"]), title_key(event["event_key"])
        if not title or not key or title in titles or key in keys or not event["source_ids"]:
            raise ValueError("missing or duplicated event")
        titles.add(title)
        keys.add(key)
        dates = [index[r]["published_at"] for r in event["source_ids"] if index[r]["published_at"]]
        if any(datetime.fromisoformat(d) > cutoff for d in dates):
            raise ValueError("future evidence")
        event["published_at"] = max(dates, default=None)

    reasons = [row["sentiment"]["reason"] for row in data["stock_analysis"].values()
               if row["sentiment"]["direction"] != "資料不足"]
    if len(reasons) != len(set(reasons)):
        raise ValueError("copied stock analysis")
    if not data["key_events"] or not re.search(r"[\u3400-\u9fff]", data["market_summary"]["text"]):
        raise ValueError("missing Chinese summary or events")
