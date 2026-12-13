"""Offline paired evening review; never writes forecasts, prices or their registry."""
import argparse
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from math import isclose

import numpy as np

from npa_historical_multisource import BLOCKS, ROOT, TW, WORK, difference_ci, load_archive
from run_npa_historical_bootstrap import Pair, Scored, counts, enough, probability
from run_npa_information_v3 import fit_offset, scores
from freeze_npa_historical_shadow import versions
from market.services import news_probability_adjustment as npa
from market.services import npa_evening_increment as g
from market.services import npa_historical_shadow as shadow

PROTOCOL = WORK.parent / "docs/v3/TWSTOCK_CORE_NPA_INCREMENT_V4.md"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def observations(archive, pairs):
    times, items = archive.timed(0)
    result = {}
    for pair in pairs:
        cutoff = npa.clock(pair.slot)
        start = bisect_left(times, cutoff - timedelta(days=7))
        stop = bisect_right(times, cutoff)
        result[pair.session] = g.releases(
            [e for e in items[start:stop] if e["event_type"] == "structured"], cutoff, historical=True)
    return result


def split(rows, dates, period, observations):
    first, last = period
    floor = dates[max(0, bisect_left(dates, first) - 10)]
    train = [p for p in rows if p.session < floor and p.exit_session < first]
    test = [p for p in rows if first <= p.session <= p.exit_session <= last]
    excluded = {r.story for p in test for r in observations[p.session].values()}
    history = [{k: v for k, v in observations[p.session].items() if v.story not in excluded} for p in train]
    centers, independent = g.training_centers(history)
    training = [Scored(p, g.signal(events, centers)) for p, events in zip(train, history, strict=True)]
    validation = [Scored(p, g.signal(observations[p.session], centers)) for p in test]
    return training, validation, centers, independent


def compare(rows, days):
    output = {}
    for name, subset in (("all", rows), ("news", [r for r in rows if r["stories"]])):
        if not subset:
            output[name] = None
            continue
        pairs = [Pair(r["session"], r["exit"], r["A"], r["outcome"], r["cutoff"]) for r in subset]
        probs = {k: [r[k] for r in subset] for k in ("A", "B", "D", "G")}
        stats = {k: scores(pairs, v) for k, v in probs.items()}
        output[name] = dict(n=len(subset), scores=stats,
                            delta_brier=stats["G"]["brier"] - stats["A"]["brier"],
                            interval=difference_ci(pairs, probs["G"], probs["A"], days))
    return output


def evaluate(group, rows, dates, archive, obs, prior):
    first, last = prior["period"]
    days = [d for d in dates if first <= d <= last]
    train, test, centers, independent = split(rows, dates, (first, last), obs)
    tc, vc = counts(train), counts(test)
    require(len(test) == prior["counts"]["validation"]["pairs"], "Different V2 cohort")
    result = dict(period=[first, last], training=tc, validation=vc, independent=independent)
    if not enough(tc, True) or not enough(vc, False):
        return dict(result, status="insufficient_training" if not enough(tc, True) else "insufficient_validation")
    original = archive.observe([r.pair for r in test], group, kind="numeric")
    probabilities = {"A": [p.base for p in original]}
    for key in ("B", "D"):
        frozen = prior["models"][key]
        require(frozen.get("coefficients") is not None, "Missing comparator")
        probabilities[key] = [probability(p, frozen["coefficients"]) for p in original]
    for key, values in probabilities.items():
        require(isclose(scores(original, values)["brier"], prior["models"][key]["all"]["brier"],
                        rel_tol=0, abs_tol=1e-10), "V2 metric mismatch " + key)
    offsets = fit_offset(train, np.array([p.base for p in train]), np.array([p.signal.macro for p in train]))
    coefficients = dict(zip(g.METRICS, offsets.tolist(), strict=True))
    predictions = []
    for i, item in enumerate(test):
        q, terms = g.predict(item.base, item.signal, coefficients)
        require(item.signal.active or q == item.base, "Unjustified adjustment")
        predictions.append(dict(session=item.session, exit=item.pair.exit_session, cutoff=item.pair.slot,
                                outcome=item.outcome, stories=item.signal.stories, log_odds=terms, G=q,
                                **{k: v[i] for k, v in probabilities.items()}))
    return dict(result, status="retrospective", model=dict(centers=centers, coefficients=coefficients),
                predictions=predictions, metrics=compare(predictions, days))


def review():
    raw = (ROOT / "core-replay-v1.json").read_bytes()
    replay = json.loads(raw)
    prior = (ROOT / "evaluation-v2.json").read_bytes()
    v2 = json.loads(prior)
    dates = replay["sessions"]
    archive, receipts = load_archive(dates)
    require(sha256(raw).hexdigest() == v2["core_sha256"] and receipts == v2["source_receipts"],
            "Unrecognized historical inputs")
    require(dates == sorted(set(dates)) and npa.L2_PENALTY == 0.05, "Contract changed")
    groups = {}
    for h in (3, 5):
        group = f"evening/H{h}"
        pairs = []
        for r in replay["rows"]:
            if r["group"] != "evening" or r["horizon"] != h:
                continue
            pos = r["position"]
            cutoff = npa.clock(r["slot"]).astimezone(TW)
            require((r["track"], r["market"], r["symbol"]) == ("historical_reconstructed", "TWSE", "2330")
                    and r["train_last_position"] < pos - 9 and 0 < pos and r["session"] == dates[pos]
                    and r["exit_session"] == dates[pos + h - 1] and r["label"] == int(r["net"] > 0)
                    and npa.finite(r["net"]) and 0 <= r["p0"] <= 1
                    and cutoff.isoformat() == dates[pos - 1] + "T20:00:00+08:00", "Bad replay clock or label")
            pairs.append(Pair(r["session"], r["exit_session"], r["p0"], r["label"], r["slot"]))
        require(len(pairs) == len({p.session for p in pairs}), "Duplicate forecast")
        obs = observations(archive, pairs)
        old = v2["groups"][group]["blocks"]
        require([tuple(b["period"]) for b in old] == list(BLOCKS), "Frozen block mismatch")
        blocks = [evaluate(group, pairs, dates, archive, obs, b) for b in old]
        pooled = [r for b in blocks for r in b.get("predictions", ())]
        calendar = [d for d in dates if any(b.get("model") and b["period"][0] <= d <= b["period"][1]
                                            for b in blocks)]
        groups[group] = dict(blocks=blocks, pooled=compare(pooled, calendar))
    return dict(track="historical_reconstructed", version=g.VERSION, serving=False,
                source_receipts=receipts, core_sha256=v2["core_sha256"], v2_sha256=sha256(prior).hexdigest(),
                protocol_sha256=sha256(PROTOCOL.read_bytes()).hexdigest(), groups=groups)


def save_exclusive(path, value):
    body = json.dumps(value, sort_keys=True, allow_nan=False, indent=2).encode()
    if path.exists():
        require(path.read_bytes() == body, "Refusing to replace existing research")
    else:
        with path.open("xb") as handle:
            handle.write(body)
    return sha256(body).hexdigest()


def freeze(report, checksum):
    last = {k: v["blocks"][-1] for k, v in report["groups"].items()}
    qualified = {k: b["model"] for k, b in last.items() if b["status"] == "retrospective"}
    require(qualified, "No eligible shadow coefficients")
    identity = versions()["core"]
    old = shadow.load_manifest(WORK, "D")
    require(old and old["model"]["core_versions"]["core"] == identity, "CORE changed")
    model = dict(schema=shadow.SCHEMA, kind="G", increment_version=g.VERSION, serving=False,
                 feature_contract=npa.STRUCTURED_FEATURE_CONTRACT, model_holdout=list(BLOCKS[-1]),
                 core_versions={"core": identity}, groups=qualified,
                 training={k: last[k]["training"] for k in qualified}, evaluation_sha256=checksum,
                 **{key: report[key] for key in ("core_sha256", "source_receipts", "protocol_sha256")})
    previous = shadow.load_manifest(WORK, "G")
    model["frozen_at"] = (previous["model"]["frozen_at"] if previous else datetime.now(timezone.utc).isoformat())
    save_exclusive(shadow.manifest_path(WORK, "G"), dict(model=model, sha256=npa.fingerprint(model)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze-shadow", action="store_true")
    args = parser.parse_args()
    report = review()
    sha = save_exclusive(ROOT / "evening-increment-v4.json", report)
    for group, data in report["groups"].items():
        print(group, [(b["status"], b["training"]["news_days"], b["validation"]["news_days"])
                      for b in data["blocks"]])
        for part, item in data["pooled"].items():
            if item:
                print(part, item["n"], {k: (round(v["brier"], 7), round(v["log_loss"], 7))
                                        for k, v in item["scores"].items()}, item["interval"])
    print(sha)
    if args.freeze_shadow:
        freeze(report, sha)
