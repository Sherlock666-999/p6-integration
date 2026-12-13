"""2330 evening G shadow. No intercept, calibration, trade or publication path."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from statistics import median

from market.services import news_probability_adjustment as npa
from market.services.bls_research_facts import SERIES
from market.services.fed_policy_facts import SOURCE_KEY as FED

VERSION = "evening-first-observation-v1"
METRICS = tuple(npa.STRUCTURED_RELEASE_SCALES)
LIVE = {key: values[1] for key, values in SERIES.items()}
LIVE.update({FED: npa.FED_METRIC, "twse-monthly-revenue": npa.TSMC_REVENUE_METRIC})
ARCHIVE = {"alfred-PAYEMS": "payroll_change_thousand", "alfred-CPIAUCSL": "cpi_mom_pct",
           FED: npa.FED_METRIC, "sec-tsm-monthly-revenue": npa.TSMC_REVENUE_METRIC}
MIN_EVENTS = 6


@dataclass(frozen=True)
class Release:
    story: str
    value: float
    decay: float


def releases(events, cutoff, *, historical=False):
    """Use one observation per fact. Duplicates cannot renew its lifetime."""
    sources = ARCHIVE if historical else LIVE
    by_metric = defaultdict(list)
    for event in events:
        source = event["source_key"]
        facts = event["financial_facts"] if historical else event
        metric = facts["metric"]
        story = event["story_id"]
        if (metric not in METRICS or sources.get(source) != metric
                or not isinstance(story, str) or not story or not npa.finite(facts["value"])):
            raise ValueError("Invalid release identity or value")
        seen, _, confirmed = npa.event_clocks(event, historical, macro=True)
        first = seen if historical else npa.clock(event["first_seen_at"])
        anchor = npa.clock(event["published_at"]) if metric == npa.FED_METRIC else first
        if not anchor <= first <= seen <= confirmed <= cutoff:
            raise ValueError("Release outside evidence cutoff")
        eligible = (event.get("claim_status") in (None, "reported", "confirmed")
                    and not event.get("corrected_at") and not event.get("superseded_by")
                    and event.get("research_eligible", not historical) is True)
        by_metric[metric].append((story, confirmed, anchor, facts["value"], eligible))
    output = {}
    for metric, rows in by_metric.items():
        latest = max(row[1] for row in rows)
        stories = {row[0] for row in rows if row[1] == latest}
        if len(stories) != 1:
            continue
        story = stories.pop()
        versions = [row for row in rows if row[0] == story]
        if not all(row[4] for row in versions) or len({row[3] for row in versions}) != 1:
            continue
        age = cutoff - min(row[2] for row in versions)
        if age < timedelta(days=1):
            output[metric] = Release(story, versions[0][3], 2 ** (-age.total_seconds() / 86400))
    if len({r.story for r in output.values()}) != len(output):
        raise ValueError("Ambiguous multi-metric story")
    return output


def training_centers(observations):
    """Call only on purged training rows. Count a story once across sessions."""
    values = {metric: {} for metric in METRICS}
    for events in observations:
        for metric, item in events.items():
            if values[metric].setdefault(item.story, item.value) != item.value:
                raise ValueError("Conflicting training release")
    centers = {key: (0.0 if key == npa.FED_METRIC else median(items.values()))
               for key, items in values.items() if len(items) >= MIN_EVENTS}
    return centers, {key: len(items) for key, items in values.items()}


def signal(events, centers):
    vector, stories = [], []
    for metric in METRICS:
        x = 0.0
        if metric in events and metric in centers:
            event = events[metric]
            if not npa.finite(centers[metric]):
                raise ValueError("Invalid training center")
            shift = (event.value - centers[metric]) / npa.STRUCTURED_RELEASE_SCALES[metric]
            x = max(-3.0, min(3.0, shift)) * event.decay
            if x:
                stories.append(event.story)
        vector.append(x)
    ids = tuple(sorted(stories))
    return npa.Signal(0, 0, ids, npa.fingerprint([ids, vector]), tuple(vector), ids)


def predict(base, features, coefficients):
    if set(coefficients) != set(METRICS) or not all(npa.finite(v) for v in coefficients.values()):
        raise ValueError("Invalid G coefficients")
    terms = {key: x * coefficients[key] for key, x in zip(METRICS, features.macro, strict=True)}
    delta = sum(terms.values())
    probability = npa.sigmoid(npa.logit(base) + delta) if delta else base
    return probability, terms
