"""Render only aggregate offline results, never the private forecast ledger."""
import json
from pathlib import Path

from django import template
from django.conf import settings

register = template.Library()


@register.inclusion_tag("market/_replay_quality.html")
def replay_quality(symbol, market):
    if (symbol, market) != ("2330", "TWSE"):
        return {}
    root = Path(settings.BASE_DIR) / "work" / "historical-blind-replay-v1"
    try:
        path = max(root.glob("20??????-??????/metrics.json"))
        if path.is_symlink() or path.parent.is_symlink() or path.stat().st_size > 1_000_000:
            return {}
        data = json.loads(path.read_bytes())
        days = data["meta"]["days"]
        modes = []
        for key, label in (("fixed", "固定係數"), ("expanding", "逐月擴張")):
            mode = data[key]
            versions = sorted(mode["freezes"].items(), key=lambda item: item[1]["start"])
            groups = []
            for group, row in mode["groups"].items():
                scores = []
                for name, score in row["models"].items():
                    ci = row["intervals"].get(name + "/A")
                    scores.append(dict(name=name, brier=score["brier"], loss=score["logloss"],
                                       estimate=score["predicted"]*100, observed=score["observed"]*100, ci=ci))
                groups.append(dict(name=group, days=row["days"], pairs=row["pairs"], scores=scores))
            modes.append(dict(label=label, groups=groups, versions=versions))
        return dict(start=days[0], end=days[-1], modes=modes)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        return {}
