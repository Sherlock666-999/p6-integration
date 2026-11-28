"""Audit the frozen TWSE 2330 126-session cohort against retained PIT archives."""

from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

from market.services.research_2330_capital import COMPOSITE_SOURCE, Composite2330Actions
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_companies import ResearchCompanyStore
from market.services.research_features import ResearchFeatureStore
from market.services.research_fugle_benchmark import promote_benchmark_receipt
from market.services.research_long_features import FEATURE_VERSION
from market.services.research_long_horizon import _nonoverlapping_windows
from market.services.research_long_label_journal import SELECT_RECORD, _record
from market.services.research_long_labels import ResearchLongLabelStore
from market.services.research_long_samples import long_sample_from_snapshot
from market.services.research_price_store import ResearchPriceStore, _utc
from market.services.research_return_evidence import fugle_total_return_url
from market.services.research_total_return import LABEL_VERSION, TAIPEI


IDENTITY = {"exchange": "TWSE", "symbol": "2330"}
PRICE_SOURCE = "TWSE_MI_INDEX_ALLBUT0999"
FROZEN_COHORT_SHA256 = "44a8e3ac5d808db22c2c6b2b82cc0eec0f839e6dfd1c4b7201f48f5126ff9155"
REVIEWED_CLOSURES = {
    "2024-twse-0724-closure.pdf": ("2024-07-23", "2024-07-24"),
    "2024-twse-0725-closure.pdf": ("2024-07-24", "2024-07-25"),
}
EXACT_CASH_REVISIONS = {"tsmc-common:3q22": Decimal("2.74982072"),
                        "tsmc-common:2q24": Decimal("3.99963706")}


def _label_day(label):
    return datetime.fromisoformat(label["signal_at"]).astimezone(TAIPEI).date()


def _read_json(path):
    with path.open("rb") as stream:
        raw = stream.read(1_000_001)
    if len(raw) > 1_000_000:
        raise ValueError("Historical cohort manifest exceeds byte budget")
    return json.loads(raw), sha256(raw).hexdigest()


def _verified_receipt(directory, record, *, host, published_on):
    """Bind a reviewed historical citation to its original retained response."""
    url = urlsplit(record["url"])
    filename = Path(record["file"])
    retrieved = datetime.fromisoformat(record["retrieved_at"])
    if (url.scheme, url.hostname, url.port) not in {("https", host, None), ("https", host, 443)}:
        raise ValueError("Unexpected historical receipt source")
    if (url.username or url.password or url.fragment or filename.name != str(filename)
            or date.fromisoformat(published_on) > retrieved.astimezone(TAIPEI).date()):
        raise ValueError("Invalid historical receipt name or publication date")
    _utc(retrieved)
    path = directory / filename
    if path.is_symlink() or path.resolve().parent != directory.resolve():
        raise ValueError("Historical receipt escapes its evidence directory")
    with path.open("rb") as stream:
        raw = stream.read(4_000_001)
    if len(raw) > 4_000_000 or sha256(raw).hexdigest() != record["sha256"]:
        raise ValueError("Historical receipt SHA mismatch")
    return {**record, "published_on": published_on}


def _source_receipts(directory):
    notices, _ = _read_json(directory / "historical-publication-notice-evidence.json")
    actions, _ = _read_json(directory / "historical-action-receipts.json")
    metadata, _ = _read_json(directory / "historical-announcement-metadata.json")
    by_url = {row["source_url"]: row for row in actions if row["status"] == 200}
    identity = notices["company_identity"]
    if identity["symbol"] != IDENTITY["symbol"] or identity["supports"] != "market_symbol_at_publication_date_only":
        raise ValueError("Unsupported issuer identity scope")
    receipts = {}
    for item in (identity, *metadata["manual_original_review"]):
        url = item.get("source_url") or item["source"]
        raw = by_url[url]
        if item["source_sha256"] != raw["sha256"]:
            raise ValueError("Historical announcement does not match its receipt")
        published = item.get("published_date") or datetime.fromisoformat(item["announced_at"]).date().isoformat()
        host = "pr.tsmc.com" if item is identity else "investor.tsmc.com"
        key = "issuer_identity" if item is identity else item["event_id"]
        receipt = _verified_receipt(directory, dict(url=url, file=raw["file"], sha256=raw["sha256"],
                                    retrieved_at=raw["retrieved_at"]), host=host, published_on=published)
        receipts[key] = {**receipt, **item}
    for item in notices["calendar_publication_notices"]:
        receipt = _verified_receipt(directory, dict(url=item["source_url"], file=item["body_file"],
                                    sha256=item["source_sha256"], retrieved_at=item["retrieved_at"]),
                                    host="eshop.twse.com.tw", published_on=item["dated_announcement"])
        receipts[f"calendar:{item['year']}"] = {**receipt, "scope": item["scope"]}
    additional = directory / "historical-cohort-additional-receipts.json"
    if additional.is_file():
        items, _ = _read_json(additional)
        for item in items:
            if item["status"] == 200 and item["file"] in REVIEWED_CLOSURES:
                published_on, closed_on = REVIEWED_CLOSURES[item["file"]]
                receipt = _verified_receipt(directory, dict(url=item["source_url"], file=item["file"],
                                            sha256=item["sha256"], retrieved_at=item["retrieved_at"]),
                                            host="www.twse.com.tw", published_on=published_on)
                receipts[f"closure:{closed_on}"] = {**receipt, "closed_on": closed_on}
    return receipts


def _window_evidence(calendar, prices, actions, receipts, *, signal, as_of):
    day = signal.date()
    since = day - timedelta(days=200)
    calendar_scope = dict(exchange=IDENTITY["exchange"], since=since, until=day)
    native_calendar = calendar.sessions_as_of(**calendar_scope, prediction_at=signal)
    retained_calendar = calendar.sessions_as_of(**calendar_scope, prediction_at=as_of)
    sessions = retained_calendar["sessions"][-61:]
    if len(sessions) != 61 or sessions[-1] != day:
        raise ValueError("Retained feature-window calendar is incomplete or misaligned")
    start_at = datetime.combine(sessions[0], time(0), TAIPEI)
    price_scope = dict(**IDENTITY, timeframe="D", source=PRICE_SOURCE, start_at=start_at, end_at=signal)
    bars = prices.as_of(**price_scope, prediction_at=as_of)
    historical_bars = prices.as_of(**price_scope, prediction_at=signal)
    dates = [bar.bar_start_at.astimezone(TAIPEI).date() for bar in bars]
    if len(set(dates)) != len(dates):
        raise ValueError("Duplicate retained daily sessions")
    covered = set(dates)
    historical_dates = {bar.bar_start_at.astimezone(TAIPEI).date() for bar in historical_bars}
    scope = dict(**IDENTITY, source=COMPOSITE_SOURCE, starts_on=sessions[0], ends_on=day)
    now_actions = actions.actions_as_of(**scope, prediction_at=as_of)
    then_actions = actions.actions_as_of(**scope, prediction_at=signal)
    events = []
    for action in now_actions["actions"]:
        if action.effective_date == sessions[0]:
            continue
        receipt = receipts.get(action.event_id)
        verified = (receipt is not None
                    and receipt["effective_date"] == action.effective_date.isoformat()
                    and action.cash_per_old_share == EXACT_CASH_REVISIONS.get(action.event_id)
                    and action.announced_at is not None
                    and datetime.fromisoformat(receipt["announced_at"]) == action.announced_at)
        board_confirmed = (action.event_id == "tsmc-common:1q23"
                           and action.effective_date.isoformat() == "2023-09-14"
                           and action.cash_per_old_share == Decimal("3.00"))
        events.append(dict(event_id=action.event_id, kind=action.kind, effective_date=action.effective_date.isoformat(),
                           observed_available_at=_utc(action.available_at), revision=action.revision,
                           supported_announcement_at=_utc(action.announced_at) if verified else None,
                           supported_publication_date=(receipt["published_on"] if verified else
                               receipts["issuer_identity"]["published_on"] if board_confirmed else None),
                           announcement_sha256=(receipt["sha256"] if verified else
                               receipts["issuer_identity"]["sha256"] if board_confirmed else None)))
    return dict(first_session=sessions[0].isoformat(), session_count=len(sessions),
                native_calendar_status=native_calendar["status"],
                retained_calendar_revisions={str(row["year"]): row["revision"] for row in retained_calendar["sources"]},
                calendar_notice_years=[year for year in sorted({session.year for session in sessions})
                                       if f"calendar:{year}" in receipts],
                missing_price_dates=sorted(map(str, set(sessions) - covered)),
                unexpected_price_dates=sorted(map(str, covered - set(sessions))),
                observed_price_count=len(historical_dates.intersection(sessions)),
                historical_action_coverage=then_actions["coverage_status"],
                retained_action_coverage=now_actions["coverage_status"],
                action_events=events)


def _label_lineage(store, label, as_of):
    with store._connect("ro") as connection:
        row = connection.execute("SELECT " + SELECT_RECORD + " FROM research_long_label_observation "
            "WHERE exchange=? AND symbol=? AND horizon_sessions=? AND signal_at=? AND label_version=? "
            "AND as_of<=? ORDER BY as_of DESC,computed_at DESC,revision DESC LIMIT 1",
            (IDENTITY["exchange"], IDENTITY["symbol"], 126,
             _utc(datetime.fromisoformat(label["signal_at"])), LABEL_VERSION, _utc(as_of))).fetchone()
    if row is None:
        raise ValueError("Retained cohort label has no source observation")
    record = _record(row)
    if record["label"] != label:
        raise ValueError("Retained cohort label differs from its source observation")
    manifest = record["input_manifest"]
    endpoints = ({key: item[key] for key in ("trade_date", "source_url", "document_sha256", "first_seen_at", "available_at")}
                 for item in manifest["benchmarks"])
    return dict(computed_at=record["computed_at"], observation_as_of=record["as_of"],
                benchmarks=list(endpoints), input_manifest_sha256=sha256(json.dumps(manifest, sort_keys=True,
                    separators=(",", ":"), allow_nan=False).encode()).hexdigest())


def _benchmark_receipt(directory, trade_date):
    name = trade_date.strftime("%Y%m%d") + "-fugle-ir0001"
    candidates = [directory / scope / name for scope in ("training-anchors", "training-result-cohort")]
    bases = [base for base in candidates if base.with_name(name + "-http.json").is_file()]
    if len(bases) != 1:
        raise ValueError("Missing or ambiguous original IR0001 endpoint receipt")
    base = bases[0]
    receipt_path, body_path = base.with_name(name + "-http.json"), base.with_suffix(".body")
    if any(path.is_symlink() or not path.resolve().is_relative_to(directory.resolve())
           for path in (receipt_path, body_path)):
        raise ValueError("IR0001 receipt escapes its evidence directory")
    receipt, _ = _read_json(receipt_path)
    if (receipt["http_status"] != 200 or receipt["day"] != trade_date.isoformat()
            or receipt["source_url"] != fugle_total_return_url(trade_date)):
        raise ValueError("Original IR0001 receipt market, period or status mismatch")
    with body_path.open("rb") as stream:
        body = stream.read(5_000_001)
    verified = promote_benchmark_receipt(None, body=body, trade_date=trade_date,
                                        fetched_at=datetime.fromisoformat(receipt["received_at"]))
    if verified["document_sha256"] != receipt["body_sha256"]:
        raise ValueError("Original IR0001 receipt SHA mismatch")
    return verified


def audit_2330_126_cohort(root, evidence, *, as_of, training_cutoff):
    """Keep dated source corroboration, native PIT and actual label availability distinct."""
    if _utc(training_cutoff) >= _utc(as_of):
        raise ValueError("Training cutoff must precede the audit")
    cohort, cohort_sha = _read_json(evidence / "frozen-50-result-cohort.json")
    signals = cohort["signal_dates"]
    if (cohort_sha != FROZEN_COHORT_SHA256 or cohort["schema"] != "twse2330-126-result-cohort-v1" or len(signals) != 50
            or cohort["selected_count"] != len(signals)
            or cohort["selection_ignores_outcome_features_and_returns"] is not True
            or len({item["signal"] for item in signals}) != len(signals)):
        raise ValueError("Invalid frozen 2330 126-session cohort")
    receipts = _source_receipts(evidence)
    if any(datetime.fromisoformat(item["retrieved_at"]) > as_of for item in receipts.values()):
        raise ValueError("Audit cutoff precedes a reviewed source receipt")
    calendar = ResearchCalendarStore(root / "v3-calendar-observations.sqlite3")
    companies = ResearchCompanyStore(root / "v3-company-observations.sqlite3")
    prices = ResearchPriceStore(root / "v3-cached-price-observations.sqlite3")
    actions = Composite2330Actions(root / "v3-corporate-actions.sqlite3")
    features = ResearchFeatureStore(root / "v3-long-feature-observations.sqlite3")
    labels = ResearchLongLabelStore(root / "v3-long-labels.sqlite3")
    label_scope = dict(**IDENTITY, horizon_sessions=126, label_version=LABEL_VERSION)
    cut_labels = {_label_day(item): item
                  for item in labels.labels_as_of(**label_scope, prediction_at=training_cutoff)}
    retained = {_label_day(item): item
                for item in labels.labels_as_of(**label_scope, prediction_at=as_of)}
    calendar_end = max(date.fromisoformat(item["exit"]) for item in signals)
    calendar_start = min(date.fromisoformat(item["signal"]) for item in signals)
    holding_calendar = calendar.sessions_as_of(exchange="TWSE", since=calendar_start, until=calendar_end,
                                               prediction_at=as_of)
    session_indices = {day: i for i, day in enumerate(holding_calendar["sessions"])}
    baseline = companies.company_as_of(**IDENTITY, prediction_at=as_of)
    rows = []
    qualified = []
    benchmark_receipts = {}
    for item in signals:
        day, entry, exit_day = (date.fromisoformat(item[key]) for key in ("signal", "entry", "exit"))
        signal = datetime.combine(day, time(20), TAIPEI)
        end = datetime.combine(exit_day, time(13, 30), TAIPEI)
        if (not signal < end < training_cutoff or not day < entry <= exit_day
                or any(value not in session_indices for value in (day, entry, exit_day))
                or session_indices[entry] != session_indices[day] + 1
                or session_indices[exit_day] != session_indices[day] + 126):
            raise ValueError("Frozen cohort contains an out-of-period holding window")
        label = retained.get(day)
        if label and (label["entry_date"], label["exit_date"]) != (item["entry"], item["exit"]):
            raise ValueError("Retained label does not match the frozen cohort window")
        lineage = _label_lineage(labels, label, as_of) if label else None
        if lineage:
            if [row["trade_date"] for row in lineage["benchmarks"]] != [item["entry"], item["exit"]]:
                raise ValueError("Retained label benchmark dates do not match the holding window")
            for endpoint in lineage["benchmarks"]:
                endpoint_day = date.fromisoformat(endpoint["trade_date"])
                if endpoint_day not in benchmark_receipts:
                    benchmark_receipts[endpoint_day] = _benchmark_receipt(evidence, endpoint_day)
                verified = benchmark_receipts[endpoint_day]
                if any(verified[key] != value for key, value in endpoint.items()):
                    raise ValueError("Retained IR0001 endpoint differs from its original HTTP receipt")
        window = _window_evidence(calendar, prices, actions, receipts, signal=signal, as_of=as_of)
        company = companies.company_as_of(**IDENTITY, prediction_at=signal)
        snapshot = features.load_feature(**IDENTITY, prediction_at=signal, feature_version=FEATURE_VERSION)
        cutoff_label = cut_labels.get(day)
        label_at_cutoff = cutoff_label is not None and datetime.fromisoformat(cutoff_label["available_at"]) < training_cutoff
        if label_at_cutoff and (cutoff_label["entry_date"], cutoff_label["exit_date"]) != (item["entry"], item["exit"]):
            raise ValueError("Training-cutoff label does not match the frozen cohort window")
        blockers = []
        if not company:
            blockers.append("company_master_not_observed_at_signal")
        if window["native_calendar_status"] != "available":
            blockers.append("exact_calendar_version_not_observed_at_signal")
        if window["observed_price_count"] != 61 or window["missing_price_dates"] or window["unexpected_price_dates"]:
            blockers.append("complete_price_window_not_observed_at_signal")
        if window["historical_action_coverage"] != "complete":
            blockers.append("complete_action_coverage_not_observed_at_signal")
        if not snapshot or snapshot["features"]["status"] != "ready_research_features":
            blockers.append("ready_frozen_feature_snapshot_missing")
        if not label_at_cutoff:
            blockers.append("label_unavailable_before_training_cutoff")
        elif label is None:
            blockers.append("retained_label_withdrawn_since_training_cutoff")
        if not blockers:
            qualified.append(long_sample_from_snapshot(snapshot, cutoff_label))
        rows.append(dict(**item, signal_at=signal.isoformat(),
                         issuer_identity_published_before_signal=date.fromisoformat(
                             receipts["issuer_identity"]["published_on"]) < day,
                         label_window_completed_at=end.isoformat(), label_actual_available_at=label["available_at"] if label else None,
                         label_input_sha256=label["input_sha256"] if label else None, label_available_before_training_cutoff=label_at_cutoff,
                         label_lineage=lineage,
                         reviewed_closures_in_holding_window=sorted(source["closed_on"] for source in receipts.values()
                             if "closed_on" in source and item["entry"] <= source["closed_on"] <= item["exit"]),
                         window=window, blocking_gates=blockers))
    evidence_counts = Counter(reason for row in rows for reason in row["blocking_gates"])
    return dict(schema="twse2330-126-cohort-pit-audit-v1", **IDENTITY, horizon_sessions=126,
                cohort_sha256=cohort_sha, as_of=_utc(as_of), training_cutoff=_utc(training_cutoff),
                research_only=True, servable=False, checked=len(rows),
                retained_settlements=sum(row["label_input_sha256"] is not None for row in rows),
                verified_original_benchmark_receipts=len(benchmark_receipts),
                later_retained_settlements=sum(day >= training_cutoff.astimezone(TAIPEI).date() for day in retained),
                qualified_training=len(qualified),
                qualified_nonoverlapping_windows=_nonoverlapping_windows(qualified),
                blocking_counts=dict(evidence_counts), source_receipts=receipts,
                current_company_metadata=baseline, rows=rows)
