"""US Federal Reserve statements and their explicitly announced target ranges."""
from datetime import timedelta
from decimal import Decimal, DecimalException
import re
from urllib.parse import urlsplit

from market.providers.global_news import _text, parse_feed


SOURCE_KEY = "fed-fomc-target"
METRIC = "fed_target_change_bps"
_ARTICLE = re.compile(r"/newsevents/pressreleases/monetary(\d{8})[a-z]\.htm")
_AMOUNT = r"(?:\d{1,2}(?:\.\d+)?(?:[- ]\d+/\d+)?|\d+/\d+)"
_RANGE = re.compile(
    rf"target range for the federal funds rate(?:[^.!?]|\.(?=\d)){{0,100}}?\b({_AMOUNT})\s*(?:percent\s*)?to\s*({_AMOUNT})\s*percent",
    re.IGNORECASE,
)
_CHANGE = re.compile(
    rf"\b(raise|lower|increase|reduce) the target range for the federal funds rate by ({_AMOUNT}) percentage points?",
    re.IGNORECASE,
)
_UNCHANGED = re.compile(r"\bmaintain the target range for the federal funds rate\b", re.IGNORECASE)
_DECISION = re.compile(
    r"\b(?:the )?committee decided to (?:raise|lower|increase|reduce|maintain) the target range "
    r"for the federal funds rate(?:[^.!?]|\.(?=\d)){0,160}\bpercent(?:age points?)?",
    re.IGNORECASE,
)


def _quantity(raw):
    if "/" not in raw:
        return Decimal(raw)
    whole, separator, fraction = raw.replace("-", " ").rpartition(" ")
    numerator, denominator = map(Decimal, (fraction if separator else raw).split("/"))
    return (Decimal(whole) if separator else Decimal(0)) + numerator / denominator


def decisions(feed, spec, received):
    for item in parse_feed(feed, spec, include_source_text=False):
        link = urlsplit(item.original_url)
        match = _ARTICLE.fullmatch(link.path)
        if (item.title.casefold() == "federal reserve issues fomc statement" and match
                and link.scheme == "https" and link.netloc == "www.federalreserve.gov"
                and not link.query and item.published_at is not None
                and received - timedelta(days=7) <= item.published_at <= received):
            yield item, match[1]


def parse_statement(page):
    """Extract actual levels and the stated move, with no inferred surprise."""
    article = _text(page.decode("utf-8"))
    # FOMC vote summaries can report different preferred rates. Where the
    # operative decision is explicit, analyze only its own clause.
    decision = _DECISION.findall(article)
    decision_text = " ".join(decision) if decision else article
    try:
        ranges = {tuple(_quantity(value) for value in match.groups()) for match in _RANGE.finditer(decision_text)}
        changes = {
            _quantity(amount) * (100 if verb.lower() in {"raise", "increase"} else -100)
            for verb, amount in _CHANGE.findall(decision_text)
        }
    except DecimalException as error:
        raise ValueError("invalid_fomc_amount") from error
    if _UNCHANGED.search(decision_text):
        changes.add(Decimal(0))
    if len(ranges) != 1 or len(changes) > 1:
        raise ValueError("unverified_fomc_target_range")
    lower, upper = next(iter(ranges))
    change = next(iter(changes), None)
    if not Decimal(0) <= lower < upper <= Decimal(25) or (change is not None and not -200 <= change <= 200):
        raise ValueError("invalid_fomc_target_range")
    return dict(metric=METRIC, value=float(change) if change is not None else None,
                target_lower_pct=float(lower), target_upper_pct=float(upper),
                expectation=None, source=SOURCE_KEY)
