"""Convert locally cached financial snapshots into conservative new observations."""

import calendar
import hashlib
import json
import re
from datetime import date
from decimal import Decimal
from urllib.parse import urlsplit

from market.services.research_fundamentals import FundamentalRelease


def _period_end(text, quarterly):
    match = re.fullmatch(r"(\d{3}|\d{4})Q([1-4])" if quarterly
                         else r"(\d{3}|\d{4})(\d{2})", str(text))
    if not match:
        raise ValueError("Unrecognized financial period")
    year = int(match[1])
    year = year + 1911 if year < 1911 else year
    month = int(match[2]) * 3 if quarterly else int(match[2])
    return date(year, month, calendar.monthrange(year, month)[1])


def snapshot_releases(snapshot, *, observed_at):
    releases, missing = [], []
    groups = [
        ("monthly_revenue", [snapshot.metrics.get("monthly_revenue") or {}], False,
         (("revenue_thousand_twd", "TWD_thousand"),
          ("year_over_year_pct", "percent"), ("month_over_month_pct", "percent"))),
        ("profit", (snapshot.metrics.get("profit") or {}).get("periods") or [], True,
         (("revenue_thousand_twd", "TWD_thousand"),
          ("net_income_thousand_twd", "TWD_thousand"), ("eps_twd", "TWD_per_share"))),
    ]
    for group, periods, quarterly, fields in groups:
        source = snapshot.source_urls.get(group)
        parsed = urlsplit(source) if isinstance(source, str) else None
        if (parsed is None or parsed.scheme != "https"
                or parsed.hostname not in {"openapi.twse.com.tw", "www.tpex.org.tw", "mopsfin.twse.com.tw"}
                or parsed.username or parsed.password or parsed.query or parsed.fragment):
            missing.append({"group": group, "reason": "source_url_unverified"})
            continue
        if not periods:
            missing.append({"group": group, "reason": "periods_missing"})
        for values in periods:
            try:
                period_end = _period_end(values.get("period"), quarterly)
            except (ValueError, TypeError):
                missing.append({"group": group, "reason": "period_unknown"})
                continue
            basis = values.get("period_basis") if quarterly else "single_period"
            if basis not in {"year_to_date", "single_period"}:
                missing.append({"group": group, "reason": "period_basis_unknown"})
                continue
            revision = hashlib.sha256(json.dumps({
                "values": values, "snapshot_fetched_at": (
                    snapshot.fetched_at.isoformat() if snapshot.fetched_at else None),
            }, sort_keys=True, default=str).encode()).hexdigest()
            for metric, unit in fields:
                raw = values.get(metric)
                if isinstance(raw, bool) or (raw is not None and not isinstance(raw, (str, int, Decimal))):
                    raise ValueError("Cached financial values must be decimal text or integers")
                value = Decimal(raw) if raw is not None else None
                release = FundamentalRelease(
                    snapshot.instrument.exchange, snapshot.instrument.symbol, source, period_end,
                    group + "." + metric, unit, basis, value, None,
                    observed_at, observed_at, revision,
                )
                release.row()
                releases.append(release)
    return releases, missing
