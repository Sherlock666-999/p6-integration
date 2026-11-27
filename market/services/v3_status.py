"""Read-only V3 product status; no training, market requests, migrations or inferred forecasts."""

from datetime import datetime
from pathlib import Path
import sqlite3

from market.services.research_price_store import _utc
from market.services.research_registry import ResearchRegistry
from market.services.research_release import audit_release


class ResearchStatusUnavailable(Exception):
    pass


def registry_status(root, *, as_of):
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
            "published_models": 0, "predictive_edge_verified": False, "site_recommendation_enabled": False,
            "control_ledger":{"mode":"research_control_only","visible_events":len(visible_events),
                              "chain_head":visible_events[-1]['event_sha256'] if visible_events else None},
            "note": "尚無通過完整發布審查的V3模型；登錄與工程測試不等於預測有效。"}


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
    return _prediction_payload(instrument,horizon,kind,as_of,status,feature)


def _prediction_payload(instrument,horizon,kind,as_of,status,feature):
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
        "status":"research_only" if status["registered_artifacts"] else "unavailable",
        "validation_status":"unverified","confidence":"待驗證","model_version":None,
        **({"research_input":research_input} if kind=="long_term" else {}),
        "probability":None,"expected_net_return":None,"downside_risk":None,"recommendation":None,
        "limit_price":None,"limit_range":None,"missing":missing,"servable":False,
        "reason":"尚無通過該期間驗證及發布審查的模型，暫不提供V3買進評級或勝率。"}


def prediction_overview(root, *, instrument, as_of):
    status=registry_status(root,as_of=as_of)
    feature=latest_feature(root,exchange=instrument.exchange,symbol=instrument.symbol,as_of=as_of)
    products={key:_prediction_payload(instrument,horizon,kind,as_of,status,feature if kind=="long_term" else None)
              for key,horizon,kind in (("intraday","3d","intraday"),("next_limit","1d","next_limit"),
                  ("3d","3d","short_term"),("5d","5d","short_term"),("6m","6m","long_term"),("12m","12m","long_term"))}
    return {"symbol":instrument.symbol,"exchange":instrument.exchange,"name":instrument.name,
            "as_of":_utc(as_of),"products":products,"model_status":status,"servable":False}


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
