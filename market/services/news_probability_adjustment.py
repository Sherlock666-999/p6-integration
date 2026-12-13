"""Isolated NPA research: no I/O, price mutation, or production promotion."""
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
import json
import math
from market.services.fed_policy_facts import METRIC as FED_METRIC

VERSION = "npa-v1"
# Predeclared research hypotheses, not estimated impact probabilities.
RELATION = {"direct": 1.0, "supply_chain": 0.5}
MATERIALITY = {"low": 0.25, "medium": 0.5, "high": 0.75, "major": 1.0}
HALF_LIFE_MINUTES = {"opening": 1440, "intraday": 60}
MAX_NEWS_AGE_MINUTES = 7 * 1440
L2_PENALTY = 0.05
FIT_STEPS = 300
MACRO_SCALE = {"cpi_mom_pct":1.0,"payroll_change_thousand":200.0}
STRUCTURED_FEATURE_CONTRACT = "npa-structured-releases-v1"
TSMC_REVENUE_METRIC = "tsmc_revenue_yoy_pct"
STRUCTURED_RELEASE_SCALES = {**MACRO_SCALE,FED_METRIC:25.0,TSMC_REVENUE_METRIC:30.0}
MACRO_MAX_AGE_MINUTES = 3 * 1440
WITHDRAWN = {"denied", "retracted", "corrected", "rumour", "negotiating", "unknown"}


def clock(value):
    result = datetime.fromisoformat(value)
    if result.utcoffset() is None:
        raise ValueError("timezone required")
    return result


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                             allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def probability(record, horizon):
    if str(horizon) not in {"3", "5"}:
        raise ValueError("unsupported horizon")
    value = (((record.get("forecast") or {}).get("returns") or {}).get(str(horizon)) or {}).get("win_probability")
    if value is not None and (not finite(value) or not 0 <= value <= 1):
        raise ValueError("invalid CORE probability")
    return value


def scope(record, horizon):
    kind = record["forecast_type"]
    if kind not in {"opening", "intraday"}:
        raise ValueError("unsupported forecast type")
    fields = (record["market"], record["symbol"], kind,
              record.get("publication_mode") or "scheduled", str(horizon),
              record["model_version"], record["calibration_version"])
    if not all(isinstance(v, str) and v for v in fields):
        raise ValueError("missing model scope")
    return fields


def evidence_scope(record, horizon, snapshot):
    original=scope(record,horizon)
    contract=snapshot.get("feature_contract")
    if contract is None:
        return original
    if contract!=STRUCTURED_FEATURE_CONTRACT:
        raise ValueError("unknown evidence feature contract")
    return original+(contract,)


@dataclass(frozen=True)
class Signal:
    positive: float
    negative: float
    stories: tuple
    input_hash: str
    macro: tuple = (0.0,0.0)
    macro_stories: tuple = ()

    @property
    def active(self):
        return self.directional or any(self.macro)

    @property
    def directional(self):
        return self.positive>0 or self.negative>0


def news_signal(record, snapshot):
    """Adapter contract: immutable, rights-reviewed, post-commit-confirmed evidence.

    A V1 export alone is NOT sufficient. The V2 adapter must supply canonical
    story identity, true confirmation clocks and reviewed coverage/materiality.
    Missing or malformed evidence fails closed; no guessing of missing fields.
    """
    cutoff = clock(record["data_cutoff"])
    if (snapshot["schema"] != "npa-evidence-v1" or snapshot["coverage"] != "usable"
            or snapshot["market"] != record["market"] or snapshot["symbol"] != record["symbol"]
            or clock(snapshot["as_of"]) != cutoff):
        raise ValueError("incompatible evidence snapshot")
    return _aggregate_signal(record,snapshot,cutoff,historical=False)


def historical_signal(record,snapshot):
    cutoff=clock(record["data_cutoff"])
    if (snapshot["schema"]!="npa-historical-evidence-v2" or snapshot["feature_contract"]!=STRUCTURED_FEATURE_CONTRACT
            or (snapshot["market"],snapshot["symbol"])!=(record["market"],record["symbol"])):
        raise ValueError("invalid historical evidence")
    return _aggregate_signal(record,snapshot,cutoff,historical=True)


def _aggregate_signal(record,snapshot,cutoff,*,historical):
    half_life = HALF_LIFE_MINUTES[record["forecast_type"]]
    latest = {}
    for event in snapshot["events"]:
        if (event["market"], event["symbol"]) != (record["market"], record["symbol"]):
            raise ValueError("cross-instrument evidence")
        received,available,confirmed=event_clocks(event,historical)
        if not received <= available <= confirmed <= cutoff:
            raise ValueError("evidence not available at cutoff")
        key = (event["source_key"], event["event_id"])
        story = event["story_id"]
        if not all(isinstance(v, str) and v for v in (*key, story)):
            raise ValueError("missing event identity")
        old = latest.get(key)
        if old and confirmed == old[0] and event != old[1]:
            raise ValueError("ambiguous revision")
        if old is None or confirmed > old[0]:
            latest[key] = (confirmed, event)
    groups = {}
    for _, event in latest.values():
        groups.setdefault(event["story_id"], []).append(event)
    positive = negative = 0.0
    active = []
    for story, events in sorted(groups.items()):
        # A withdrawal suppresses the entire story until the adapter resolves it.
        if any(e.get("claim_status") in WITHDRAWN for e in events):
            continue
        scores = []
        for e in events:
            score = e.get("direction_score")
            if (e.get("claim_status") not in {"reported", "confirmed", "outlook"}
                    or e.get("research_eligible") is not True or e.get("identity_verified") is not True
                    or e.get("novel_information") is not True or e.get("evidence_strength") not in {"strong", "medium"}
                    or e.get("relation") not in RELATION or e.get("materiality") not in MATERIALITY
                    or not finite(score) or not -1 <= score <= 1 or not e.get("published_at")):
                continue
            published = clock(e["published_at"])
            if published > event_clocks(e,historical)[0]:
                raise ValueError("future publication")
            age = (cutoff - published).total_seconds() / 60
            if age > MAX_NEWS_AGE_MINUTES or score == 0:
                continue
            weight = RELATION[e["relation"]] * MATERIALITY[e["materiality"]] * 2 ** (-age / half_life)
            scores.append(weight * score)
        if not scores or min(scores) < 0 < max(scores):
            continue
        selected = max(scores, key=abs)
        positive += max(selected, 0)
        negative += max(-selected, 0)
        active.append(story)
    macro={}
    scales=STRUCTURED_RELEASE_SCALES if snapshot.get("feature_contract")==STRUCTURED_FEATURE_CONTRACT else MACRO_SCALE
    for event in snapshot.get("macro",[]):
        metric=event["metric"]
        seen,_,confirmed=event_clocks(event,historical,macro=True)
        if not seen<=confirmed<=cutoff or metric not in scales or not finite(event["value"]):
            raise ValueError("Invalid government series observation")
        anchor=clock(event["published_at"]) if metric==FED_METRIC else seen
        if anchor>seen:
            raise ValueError("future macro publication")
        scaled=release_value(metric,event["value"],anchor,cutoff,scales)
        if scaled is None:
            continue
        old=macro.get(metric)
        if old is None or confirmed>old[0]:
            macro[metric]=(confirmed,scaled,event["story_id"])
    macro_stories=tuple(sorted({value[2] for value in macro.values() if value[1]}))
    active.extend(macro_stories)
    return Signal(math.log1p(positive),math.log1p(negative),tuple(sorted(set(active))),fingerprint(snapshot),
                  tuple(macro.get(metric,(None,0))[1] for metric in scales),macro_stories)


def event_clocks(event,historical,*,macro=False):
    if historical:
        observed=clock(event["historical_simulated_available_at"])
        return observed,observed,observed
    received=clock(event["received_at"])
    confirmed=clock(event["confirmed_at"])
    return received,received if macro else clock(event["available_at"]),confirmed


def release_value(metric,value,anchor,cutoff,scales):
    age=(cutoff-anchor).total_seconds()/60
    if not 0<=age<=MACRO_MAX_AGE_MINUTES:
        return None
    return max(-3.0,min(3.0,value/scales[metric]))*2**(-age/1440)


@dataclass(frozen=True)
class Pair:
    scope: tuple
    forecast_id: str
    cutoff: datetime
    session: date
    exit_session: date
    settled_at: datetime
    base: float
    signal: Signal
    outcome: int


def matched_pair(record, snapshot, horizon, *, as_of, verified_signal=None):
    """Use only immutable prospective CORE outcomes, not synthetic or missed entries."""
    p = probability(record, horizon)
    if (p is None or record.get("track") != "prospective"
            or record.get("data_quality_status") != "inputs_verified"):
        raise ValueError("unusable forecast")
    cutoff = clock(record["data_cutoff"])
    generated = clock(record["generated_at"])
    session = date.fromisoformat(record["target_session"])
    settlements = record.get("settlements") or {}
    result = settlements[str(horizon)]
    settled = clock(result["settled_at"])
    exit_session = date.fromisoformat(result["exit_session"])
    if (as_of.utcoffset() is None or not cutoff <= generated < settled <= as_of
            or result["entry_session"] != session.isoformat() or exit_session < session
            or not result.get("sources_sha256") or not finite(result["net_return"])
            or type(result["win"]) is not bool or result["win"] != (result["net_return"] > 0)):
        raise ValueError("unverified or immature label")
    if record["forecast_type"] == "intraday":
        touch = settlements.get("touch") or {}
        if touch.get("strict_penetration") is not True or touch.get("price_only") is True:
            raise ValueError("no assumed strict entry")
        entry = record["forecast"]["reference_buy"]
    else:
        entry = settlements["opening"]["actual_open"]
    if not finite(entry) or entry <= 0 or result["assumed_entry"] != entry:
        raise ValueError("entry price mismatch")
    signal=news_signal(record,snapshot) if verified_signal is None else verified_signal
    return Pair(evidence_scope(record, horizon, snapshot), record["forecast_id"], cutoff, session, exit_session,
                settled, p, signal, int(result["win"]))


def logit(p):
    p = min(1 - 1e-6, max(1e-6, p))
    return math.log(p / (1 - p))


def sigmoid(x):
    return 1 / (1 + math.exp(-x)) if x >= 0 else math.exp(x) / (1 + math.exp(x))


def vector(signal, news, *, include_macro=False):
    if not news:
        return (1.0,)
    initial=(1.0, signal.positive, signal.negative)
    return initial+signal.macro if include_macro else initial


def weights(rows):
    counts = Counter(row.session for row in rows)
    return [1 / (len(counts) * counts[row.session]) for row in rows]


def estimate(rows, *, news, include_macro=False):
    """Deterministic L2 logistic offset fit; fixed penalty and bounded steps."""
    xs = [vector(row.signal,news,include_macro=include_macro) for row in rows]
    ws = weights(rows)
    offsets = [logit(row.base) for row in rows]
    penalty = L2_PENALTY
    coef = [0.0] * len(xs[0])
    step = 1 / (penalty + 0.25 * max(sum(x * x for x in row) for row in xs))
    for _ in range(FIT_STEPS):
        gradient = [penalty * c for c in coef]
        for row, x, w, offset in zip(rows, xs, ws, offsets):
            error = sigmoid(offset + sum(a * b for a, b in zip(coef, x))) - row.outcome
            for j, value in enumerate(x):
                gradient[j] += w * error * value
        coef = [c - step * g for c, g in zip(coef, gradient)]
    return tuple(coef)


def candidate_probability(base, signal, coefficients):
    if base is None or not signal.active or (len(coefficients)==3 and not signal.directional):
        return base
    features=vector(signal,len(coefficients)>1,include_macro=len(coefficients)>3)
    if len(features)!=len(coefficients):
        raise ValueError("coefficient feature contract mismatch")
    return sigmoid(logit(base) + sum(a * b for a, b in zip(coefficients,features)))


def metrics(rows, coefficients=None):
    scores = [r.base if coefficients is None else candidate_probability(r.base, r.signal, coefficients) for r in rows]
    ws = weights(rows)
    return {"brier": sum(w * (p - r.outcome) ** 2 for p, r, w in zip(scores, rows, ws)),
            "log_loss": -sum(w * (r.outcome * math.log(max(p, 1e-15)) + (1-r.outcome) * math.log(max(1-p, 1e-15)))
                             for p, r, w in zip(scores, rows, ws))}


def evaluate(pairs, *, validation_start, as_of):
    """One predeclared chronological split; conservative research readiness only."""
    rows = list(pairs)
    if as_of.utcoffset() is None or not isinstance(validation_start, date):
        raise ValueError("invalid evaluation clock")
    if not rows:
        return {"status": "insufficient_pairs", "coefficients": None, "pairs": 0}
    if len({r.scope for r in rows}) != 1 or len({r.forecast_id for r in rows}) != len(rows):
        raise ValueError("mixed model scope or duplicate forecast")
    if any(r.settled_at > as_of for r in rows):
        raise ValueError("future label")
    valid = [r for r in rows if r.session >= validation_start]
    stories = {s for r in valid for s in r.signal.stories}
    first_cutoff = min((r.cutoff for r in valid), default=as_of)
    train = [r for r in rows if r.exit_session < validation_start and r.settled_at < first_cutoff
             and not stories.intersection(r.signal.stories)]
    train_news = [r for r in train if r.signal.active]
    valid_news = [r for r in valid if r.signal.active]
    counts = {"train_days": len({r.session for r in train}), "validation_days": len({r.session for r in valid}),
              "train_news_days": len({r.session for r in train_news}), "validation_news_days": len({r.session for r in valid_news})}
    report = {"version": VERSION, "status": "insufficient_pairs", "coefficients": None,
              "pairs": len(rows), "counts": counts, "scope": rows[0].scope,
              "validation_start": validation_start.isoformat(), "as_of": as_of.isoformat()}
    # Readiness minima are predeclared engineering choices, not proof of efficacy.
    if (counts["train_days"] < 60 or counts["validation_days"] < 30
            or counts["train_news_days"] < 20 or counts["validation_news_days"] < 10
            or {r.outcome for r in train_news} != {0, 1} or {r.outcome for r in valid_news} != {0, 1}):
        return report
    calibration = estimate(train_news, news=False)
    candidate = estimate(train_news, news=True)
    report.update(status="research_only", coefficients=candidate, calibration=calibration,
                  all_validation={"core": metrics(valid), "calibration": metrics(valid, calibration), "news": metrics(valid, candidate)},
                  active_news_validation={"core": metrics(valid_news), "calibration": metrics(valid_news, calibration),
                                          "news": metrics(valid_news, candidate)})
    return report


def research_preview(record, snapshot, horizon, *, report=None):
    """Expose baseline intact; candidate fitting is never a production promotion."""
    p = probability(record, horizon)
    result = {"win_probability": p, "candidate_win_probability": None, "status": "baseline_only"}
    if p is None:
        return result
    try:
        signal = news_signal(record, snapshot)
    except (KeyError, TypeError, ValueError, OverflowError):
        return dict(result, status="news_unavailable")
    result.update(status="research_pending" if signal.active else "no_effective_news",
                  signal_hash=signal.input_hash, effective_stories=len(signal.stories))
    if not signal.active or report is None:
        return result
    try:
        coefficients = report["coefficients"]
        if (report["version"] != VERSION or report["status"] != "research_only"
                or tuple(report["scope"]) != evidence_scope(record, horizon, snapshot)
                or clock(report["as_of"]) >= clock(record["data_cutoff"])
                or len(coefficients) not in ({7} if snapshot.get("feature_contract")==STRUCTURED_FEATURE_CONTRACT else {3,5})
                or not all(finite(c) for c in coefficients)):
            raise ValueError("unusable candidate")
        return dict(result, status="research_only", candidate_win_probability=candidate_probability(p, signal, coefficients),
                    candidate_hash=fingerprint(report))
    except (KeyError, TypeError, ValueError, OverflowError):
        return dict(result, status="candidate_unavailable")
