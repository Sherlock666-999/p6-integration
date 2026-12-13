"""Read-only V3 product status; no training, market requests, migrations or inferred forecasts."""

from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from market.services.research_price_store import _utc
from market.services.research_registry import ResearchRegistry
from market.services.research_release import audit_release


class ResearchStatusUnavailable(Exception):
    pass


def _long_price_candidate(root, *, instrument, as_of):
    """Expose only the reviewed local research artifact and its frozen diagnosis."""
    if ((instrument.exchange, instrument.symbol) != ("TWSE", "2330")
            or as_of < datetime.fromisoformat("2026-11-28T05:16:52+00:00")):
        return None
    folder = Path(root) / "p5-126-price-candidate-20261128"

    def checked_json(name, expected):
        with (folder / name).open("rb") as stream:
            raw = stream.read(1_000_001)
        if sha256(raw).hexdigest() != expected:
            raise ValueError("Research artifact checksum differs")
        return json.loads(raw)

    try:
        fit = checked_json("frozen-model.json", "b0a409c16b53b985b2e56b8e595a3e6a85f04b0ad3cfb5038440c560bbc8bbfd")
        replay = checked_json("historical-replay.json", "ce3eb22dcc3394f9387d65351a1e4337cf51af9ca53f2266fc3903bdd4f5a3be")
    except (OSError, ValueError):
        return None
    return {
        "status": "fitted_research_candidate", "version": fit["schema"],
        "trained_at": fit["training_as_of"], "training_samples": fit["selected"],
        "nonoverlapping_windows": fit["nonoverlapping_windows"], "fit_calls": fit["fit_calls"],
        "independent_oos_samples": replay["qualified_independent_oos"], "servable": False,
        "historical_diagnostic": {key: replay[key] for key in (
            "sample_count", "signal", "absolute_error", "constant_baseline_absolute_error",
            "zero_baseline_absolute_error")},
    }


def registry_status(root, *, as_of, include_cash_results=False):
    path = Path(root)/"v3-model-registry.sqlite3"
    runs = []
    if path.is_file():
        if path.stat().st_size>25_000_000:
            raise ResearchStatusUnavailable()
        try:
            runs = ResearchRegistry(path).status(prediction_at=as_of)
        except (sqlite3.Error, ValueError, KeyError, TypeError):
            raise ResearchStatusUnavailable() from None
    try:
        models = [audit_release(run) for run in runs]
        control_path=Path(root)/'v3-model-governance.sqlite3'
        visible_events=[]
        if control_path.is_file():
            if control_path.stat().st_size>25_000_000:
                raise ResearchStatusUnavailable()
            from market.services.research_governance import ResearchGovernance, key_of
            visible_events=[row for row in ResearchGovernance(control_path).history()
                            if row['recorded_at']<=_utc(as_of)]
            heads={key_of(row['intent']['identity']):row for row in visible_events}
            available={key_of(row):row for row in runs}
            for identity,event in heads.items():
                run=available[identity]
                if (event['artifact_sha256']!=run['artifact_sha256']
                        or event['manifest_sha256']!=run['manifest_sha256']):
                    raise ValueError('Governance artifact binding is inconsistent')
            for model in models:
                event=heads.get(key_of(model))
                if event:
                    model['control_review']={
                        'state':event['state'],'revision':event['revision'],
                        'recorded_at':event['recorded_at'],'event_sha256':event['event_sha256'],
                        'reason_code':event['intent']['reason_code'],
                    }
    except (sqlite3.Error,OSError,ValueError,KeyError,TypeError,AttributeError):
        raise ResearchStatusUnavailable() from None
    return {"as_of": _utc(as_of), "status": "research_only" if runs else "unavailable",
            "models": models, "registered_artifacts": len(runs),
            **({"historical_cash_results": _historical_cash_results(runs)} if include_cash_results else {}),
            "published_models": 0, "predictive_edge_verified": False, "site_recommendation_enabled": False,
            "control_ledger":{"mode":"research_control_only","visible_events":len(visible_events),
                              "chain_head":visible_events[-1]['event_sha256'] if visible_events else None},
            "note": "尚無通過完整發布審查的V3模型；登錄與工程測試不等於預測有效。"}


def _historical_cash_results(runs):
    from market.services.research_2330_results import MODEL_ID

    results = {}
    for run in sorted(runs, key=lambda row: row["created_at"]):
        if run["model_id"] != MODEL_ID or run["horizon"] not in (3, 5) or run["artifact_kind"] != "evaluation_report":
            continue
        report = run["report"]
        metric = report.get("metrics", {}).get("test", {}).get("logistic", {})
        period = report.get("periods", {}).get("test", {})
        count, positive = metric.get("count"), metric.get("positive_count")
        if type(count) is not int or type(positive) is not int or not 0 <= positive <= count or count == 0:
            continue
        results[f"{run['horizon']}d"] = {
            "count": count, "positive_count": positive, "since": period.get("first"), "until": period.get("last"),
            "oos_status": report.get("oos_status"), "strategy_win_rate": None,
        }
    return results


def latest_feature(root, *, exchange, symbol, as_of):
    path = Path(root)/"v3-long-feature-observations.sqlite3"
    if not path.is_file():
        return None
    from market.services.research_features import ResearchFeatureStore
    from market.services.research_long_features import FEATURE_VERSION
    legacy_version = "long-pit-components-v2-diagnostics"
    try:
        store = ResearchFeatureStore(path)
        with store._connect("ro") as connection:
            row = connection.execute("""SELECT prediction_at,feature_version FROM research_feature_snapshot
                WHERE exchange=? AND symbol=? AND prediction_at<=? AND created_at<=? AND feature_version IN (?,?)
                ORDER BY (feature_version=?) DESC, prediction_at DESC LIMIT 1""",
                (exchange,symbol,_utc(as_of),_utc(as_of),FEATURE_VERSION,legacy_version,FEATURE_VERSION)).fetchone()
        if row is None:
            return None
        feature=store.load_feature(exchange=exchange,symbol=symbol,prediction_at=datetime.fromisoformat(row[0]),feature_version=row[1])
        payload=feature["features"]
        if (not isinstance(payload, dict) or payload.get("exchange")!=exchange or payload.get("symbol")!=symbol
            or payload.get("as_of")!=row[0] or payload.get("source_cutoff")!=feature["source_cutoff"]
            or (feature["source_cutoff"] and _utc(datetime.fromisoformat(feature["source_cutoff"]))>row[0])):
            raise ValueError("saved long feature identity or cutoff mismatch")
        if row[1]==FEATURE_VERSION and (payload.get("feature_version")!=FEATURE_VERSION
                or payload.get("research_only") is not True or payload.get("servable") is not False):
            raise ValueError("saved long feature is outside the current research contract")
        return feature
    except (sqlite3.Error, OSError, ValueError, KeyError, TypeError):
        raise ResearchStatusUnavailable() from None


def prediction_status(root, *, instrument, horizon, kind, as_of):
    status = registry_status(root, as_of=as_of)
    feature = latest_feature(root,exchange=instrument.exchange,symbol=instrument.symbol,as_of=as_of) if kind=="long_term" else None
    candidate = _long_price_candidate(root, instrument=instrument, as_of=as_of) if kind=="long_term" and horizon=="6m" else None
    result = _prediction_payload(instrument,horizon,kind,as_of,status,feature,candidate)
    if kind == "next_limit":
        _add_next_preview(result, root, instrument=instrument, as_of=as_of)
    return result


def _add_next_preview(product, root, *, instrument, as_of):
    if (instrument.exchange, instrument.symbol) == ("TWSE", "2330"):
        from market.services.research_2330_next_preview import (
            read_preview, read_reference_prices, read_scheduled_plan,
        )

        preview = read_preview(Path(root), as_of=as_of, show_on_target_date=True)
        prices = read_reference_prices(Path(root), preview, as_of=as_of) if preview is not None else None
        scheduled, scheduled_prices = read_scheduled_plan(Path(root), as_of=as_of)

        def display_key(plan):
            return (as_of >= datetime.fromisoformat(plan["expires_at"]), plan["target_date"])

        # Prefer a still-valid next-session plan to today's expired preview.
        # Preserve the independently frozen preview if both refer to the same
        # session; it may already be bound to a reviewed follow-up study.
        if scheduled is not None and (preview is None or display_key(scheduled) < display_key(preview)):
            preview, prices = scheduled, scheduled_prices
        if preview is not None:
            product["research_preview"] = preview
            if prices is not None:
                product["research_reference_prices"] = prices


def _prediction_payload(instrument,horizon,kind,as_of,status,feature,candidate=None):
    missing = ["no_approved_serving_model"]
    research_input = None
    if feature:
        snapshot = feature["features"]
        missing.extend(snapshot.get("missing_reasons", []))
        research_input = {"feature_version": snapshot.get("feature_version"), "status": snapshot.get("status"),
                          "snapshot_at": snapshot["as_of"], "recorded_at": feature["created_at"]}
    else:
        missing.append("no_saved_input_snapshot_for_this_product")
    return {"symbol":instrument.symbol,"exchange":instrument.exchange,"name":instrument.name,
        "horizon":horizon,"product":kind,"prediction_at":None,"evaluated_at":_utc(as_of),
        "data_as_of":feature["source_cutoff"] if feature else None,
        "status":"research_only" if status["registered_artifacts"] or candidate else "unavailable",
        "validation_status":"unverified","confidence":"待驗證","model_version":None,
        **({"research_input":research_input} if kind=="long_term" else {}),
        **({"research_candidate":candidate} if candidate else {}),
        "probability":None,"expected_net_return":None,"downside_risk":None,"recommendation":None,
        "limit_price":None,"limit_range":None,"missing":missing,"servable":False,
        "reason":"尚無通過該期間驗證及發布審查的模型，暫不提供V3買進評級或勝率。"}


def prediction_overview(root, *, instrument, as_of):
    is_2330 = (instrument.exchange, instrument.symbol) == ("TWSE", "2330")
    status=registry_status(root,as_of=as_of,include_cash_results=is_2330)
    feature=latest_feature(root,exchange=instrument.exchange,symbol=instrument.symbol,as_of=as_of)
    candidate = _long_price_candidate(root, instrument=instrument, as_of=as_of)
    products={key:_prediction_payload(instrument,horizon,kind,as_of,status,feature if kind=="long_term" else None,
                                      candidate if key=="6m" else None)
              for key,horizon,kind in (("intraday","3d","intraday"),("next_limit","1d","next_limit"),
                  ("3d","3d","short_term"),("5d","5d","short_term"),("6m","6m","long_term"),("12m","12m","long_term"))}
    _add_next_preview(products["next_limit"], root, instrument=instrument, as_of=as_of)
    result = {"symbol":instrument.symbol,"exchange":instrument.exchange,"name":instrument.name,
              "as_of":_utc(as_of),"products":products,"model_status":status,"servable":False}
    if is_2330:
        from market.services.research_2330_evening_cycle import read_cycle_status

        result["evening_cycle"] = read_cycle_status(root, as_of=as_of)
    return result


def prediction_history(root, *, exchange, symbol, horizon, as_of):
    path = Path(root)/"v3-prediction-replays.sqlite3"
    if not path.is_file():
        return []
    from market.services.research_predictions import ResearchPredictionStore
    # Bounded history metadata only. Historical replay probabilities are not product forecasts.
    try:
        records = ResearchPredictionStore(path).history(exchange=exchange,symbol=symbol,horizon=horizon,prediction_at=as_of)
        result = []
        for item in records:
            row = item["record"]
            if (row["exchange"]==exchange and row["symbol"]==symbol and row["horizon"]==horizon
                and row["prediction_at"]<=_utc(as_of) and item["created_at"]<=_utc(as_of)):
                result.append({key:row[key] for key in ("prediction_at","model_id","model_version","horizon","mode","validation_status","input_availability_status")} |
                    {"recorded_at":item["created_at"],"record_sha256":item["record_sha256"],
                     "probability":None,"servable":False,"is_prospective_prediction":False})
        return result[:100]
    except (sqlite3.Error,ValueError,KeyError,TypeError):
        raise ResearchStatusUnavailable() from None


def archive_coverage(root, *, as_of):
    """Aggregate retained research versions, not trading samples or independent events."""
    specs = [
        ("prices","v3-cached-price-observations.sqlite3","research_price_bar","available_at","bar_start_at"),
        ("minute_prices","v3-cached-minute-observations.sqlite3","research_price_bar","available_at","bar_start_at"),
        ("fundamentals","v3-fundamental-observations.sqlite3","research_fundamental_release","available_at","period_end"),
        ("news","v3-news-observations.sqlite3","research_news_event","available_at",None),
        ("companies","v3-company-observations.sqlite3","research_company_observation","available_at",None),
        ("calendars","v3-calendar-observations.sqlite3","research_calendar_observation","available_at",None),
        ("corporate_actions","v3-corporate-actions.sqlite3","research_corporate_action","available_at","effective_date"),
        ("action_coverage","v3-corporate-actions.sqlite3","research_action_coverage","available_at","ends_on"),
        ("long_labels","v3-long-labels.sqlite3","research_long_label","first_computed_at",None),
        ("long_features","v3-long-feature-observations.sqlite3","research_feature_snapshot","created_at",None),
    ]
    result = {}
    from market.services.research_price_store import ResearchPriceStore
    for name,filename,table,known,date_column in specs:
        path=Path(root)/filename
        if not path.is_file():
            result[name]={"status":"unavailable","known_version_rows":None}
            continue
        try:
            # All identifiers are constants above, never request parameters.
            span=f",MIN({date_column}),MAX({date_column})" if date_column else ",NULL,NULL"
            with ResearchPriceStore(path)._connect("ro") as connection:
                row=connection.execute(f"SELECT COUNT(*),MIN({known}),MAX({known}){span} FROM {table} WHERE {known}<=?",(_utc(as_of),)).fetchone()
            result[name]={"status":"observed" if row[0] else "empty","known_version_rows":row[0],
                          "first_known_at":row[1],"last_known_at":row[2],"data_from":row[3],"data_to":row[4]}
            if name=='minute_prices':result[name].update(historical_pit_certified=False,
                acquisition_kind='legacy_cache_observed_at_research_acquisition',original_per_bar_receipt_available=False)
        except sqlite3.Error:
            result[name]={"status":"unavailable","known_version_rows":None}
    return result
