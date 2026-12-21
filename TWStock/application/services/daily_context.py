"""Optional read-only research data, separate from the CORE result."""
from datetime import datetime, date
import json
import math
import hashlib
from pathlib import Path

DATA = Path(__file__).with_suffix(".json")


def comparison(symbol, opening):
    if not opening or symbol != "2330":
        return None
    try:
        raw = DATA.read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(raw).hexdigest() != "7d5ca4dc9825b0179aec395ac3927954c892bd4229f1299d69a6e72c9966df09":
            return None
        item = json.loads(raw)
        issue = datetime.fromisoformat(item["generated_at"])
        if (item["symbol"] != symbol or item["production"] is not False
                or item["track"] != "historical_reconstructed_development"
                or item["target"] != str(opening["target_session"])
                or item["day"] != str(opening["as_of"])[:10]
                or issue.utcoffset() is None or issue.date().isoformat() != item["day"]
                or issue.date() >= date.fromisoformat(item["target"])
                or issue > datetime.now().astimezone()
                or item["ref"] != opening["forecast"]["reference"]):
            return None
        card = item["sweet"]
        if not (0 < card["price"] <= item["ref"] and card["ess"] >= 60
                and .25 <= card["penetration"] <= 1):
            return None
        for h in ("3", "5"):
            if not 0 <= card["both"] <= card[h]["p"] <= 1:
                return None
            if not 0 <= item["opening"]["h"+h]["p"] <= 1:
                return None
        if not math.isfinite(item["opening"]["price"]):
            return None
        json.dumps(item, allow_nan=False)
        item["review"] = review(item)
        return item
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return None



def news_replay(point):
    """Recompute one genuine, historical out-of-fold prediction. No live promotion."""
    base = point["base"]
    if not 0 < base < 1 or not point["through"] < point["day"]:
        raise ValueError("bad split")
    if any(len(point[k]) != 4 for k in ("features", "coef", "scale")):
        raise ValueError("bad feature count")
    shift = 0.0
    for value, coef, scale in zip(point["features"], point["coef"], point["scale"]):
        if not all(map(math.isfinite, (value, coef, scale))) or scale <= 0:
            raise ValueError("invalid event evidence")
        shift += coef * min(3, max(-3, value / scale))
    if not shift:
        return base
    return 1 / (1 + (1 - base) / base * math.exp(-max(-.25, min(.25, shift))))


def story_adjustment(base, features, model):
    """One score per source. Inputs are deduplicated and decayed as of the decision."""
    if not features or not model:
        return base
    if len(features) != 4 or len(model["coef"]) != 4 or len(model["scale"]) != 4:
        raise ValueError("wrong source count")
    changes = []
    for v, factor, scale in zip(features, model["coef"], model["scale"]):
        if not all(map(math.isfinite, (v, factor, scale))) or scale <= 0:
            raise ValueError("invalid fitted source")
        if v:
            changes.append(factor * max(-1, min(1, v / scale)))
    if not changes:
        return base
    adjustment = max(-.05, min(.05, sum(changes) / len(changes)))
    return min(.999, max(.001, base + adjustment))


def research_quote(ladder, stress):
    """Recompute the ranking without event data. Do not infer an order from a quote."""
    candidates = [p for p in ladder if p["hit"] >= .25 and p["effective"] >= 60]
    score = lambda p: (p["both"], p["both"] * p["hit"], -p["price"])
    diagnostic = max(candidates, key=score)
    permitted = {p["price"] for p in stress if min(p["cost3"], p["cost5"]) > 0}
    screened = max((p for p in candidates if p["price"] in permitted), key=score, default=None)
    return diagnostic, screened


def review(item):
    result = {}
    best, screened = research_quote(item["sweet"]["ladder"], item["stress_ladder"])
    if best["price"] != item["sweet"]["price"]:
        raise ValueError("inconsistent limit")
    for term in ("3", "5"):
        basis = item["forecast_basis"][term]
        estimate = basis["base"] + item["blend"][term] * (basis["market"] - basis["base"])
        if item["news"]["used_today"] or basis["change"] != 0:
            raise ValueError("unexpected event change for this snapshot")
        if abs(estimate - item["opening"]["h" + term]["p"]) > 1e-10:
            raise ValueError("inconsistent forecast")
        item["opening"]["h" + term]["p"] = estimate
    for h in ("3", "5"):
        quote = item["sweet"][h]
        risk = item["analysis"]["risk"][h]["sweet"]
        tested = item["metrics"]["limit"+h]
        evidence = item["analysis"]["news"][h]
        example = evidence["example"]
        example["adjusted"] = news_replay(example)
        fitted = evidence["evidence"]
        original = evidence["adaptive"]["prior"]
        if fitted["through"] >= example["day"]:
            raise ValueError("unavailable coefficients")
        example["weighted"] = story_adjustment(original, example["features"], fitted)
        if abs(example["weighted"] - evidence["adaptive"]["last"]) > 1e-10:
            raise ValueError("inconsistent replay")
        # A historical snapshot is never a live order or a promotion signal.
        if quote["net"] <= 0:
            reason = "穿價後估計淨報酬為負"
        elif tested["new"]["cost10"] <= 0:
            reason = "回放多計10個基點成本後虧損"
        elif risk["sharpe"] <= 0 or risk["stress_sharpe"] <= 0:
            reason = "不重疊持倉的風險調整報酬不足"
        elif not tested["pass"] or quote["interval"][0] <= .50:
            reason = "獲利優勢未獲驗證"
        else:
            reason = "僅有歷史重建證據"
        eligible = (screened is not None and tested["pass"] and quote["interval"][0] > .50
                    and risk["sharpe"] > 0 and risk["stress_sharpe"] > 0)
        result[h] = dict(action="REVIEW_ONLY" if eligible else "NO_TRADE", reason=reason, price=best["price"],
                         mdd=risk["mdd"], news_applied=False, exposure=0)
    return result
