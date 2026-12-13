from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.db import DatabaseError
from django.test import Client, override_settings
import pytest

from market.middleware import _requests
from market.services.research_registry import ResearchRegistry
from market.services.research_release import audit_release


NOW = datetime(2026,11,20,8,tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def isolated_rate_budget():
    _requests.clear()
    yield
    _requests.clear()


def registry(root):
    store=ResearchRegistry(root/"v3-model-registry.sqlite3")
    store.initialize()
    store.register_report(model_id="fixture",version="v1",horizon=3,report={"oos":{}},manifest={"fixture":True})
    return store


def review_candidate(root):
    from market.services.research_governance import ResearchGovernance
    from uuid import uuid4
    store=registry(root)
    ledger=ResearchGovernance(root/'v3-model-governance.sqlite3')
    ledger.initialize()
    identity=dict(model_id='fixture',version='v1',horizon=3)
    for revision,action in enumerate(['register','review']):
        ledger.transition(store,identity=identity,action=action,expected_revision=revision,request_id=uuid4().hex)
    return store,ledger


def test_control_review_is_visible_read_only_and_never_publishes(tmp_path):
    store,ledger=review_candidate(tmp_path)
    before=(store.path.read_bytes(),ledger.path.read_bytes())
    with override_settings(V3_RESEARCH_ROOT=tmp_path):
        response=Client().get('/api/v3/model-status/')
    data=response.json()
    assert response.status_code==200
    assert data['models'][0]['control_review']['state']=='rejected'
    assert data['control_ledger']['visible_events']==2
    assert data['published_models']==0 and data['site_recommendation_enabled'] is False
    assert data['models'][0]['servable'] is False
    assert 'local_review' not in response.content.decode() and str(tmp_path) not in response.content.decode()
    assert (store.path.read_bytes(),ledger.path.read_bytes())==before


def test_control_review_after_asof_is_not_exposed(tmp_path):
    store,ledger=review_candidate(tmp_path)
    from market.services.v3_status import registry_status
    first=ledger.history()[0]
    cutoff=datetime.fromisoformat(first['recorded_at'])-timedelta(microseconds=1)
    data=registry_status(tmp_path,as_of=cutoff)
    assert data['registered_artifacts']==1
    assert data['control_ledger']['visible_events']==0
    assert 'control_review' not in data['models'][0]


def test_corrupt_control_ledger_fails_closed_without_exposing_content(tmp_path):
    _,ledger=review_candidate(tmp_path)
    with ledger._connect('rw') as connection:
        connection.execute("UPDATE research_lifecycle_event SET event_json='private-token-payload'")
    with override_settings(V3_RESEARCH_ROOT=tmp_path):
        response=Client().get('/api/v3/model-status/')
    assert response.status_code==503
    assert 'private-token' not in response.content.decode()


def instrument():
    return SimpleNamespace(symbol="2330",exchange="TWSE",name="fixture issuer")


def test_absent_archive_returns_unavailable_without_creating_files(tmp_path):
    with override_settings(V3_RESEARCH_ROOT=tmp_path):
        result=Client().get("/api/v3/model-status/")
    assert result.status_code==200
    assert result.json()["published_models"]==0
    assert result.json()["status"]=="unavailable"
    assert list(tmp_path.iterdir())==[]


def test_real_registry_metadata_not_parameters_or_filesystem_paths(tmp_path):
    store=registry(tmp_path)
    before=store.path.read_bytes()
    with override_settings(V3_RESEARCH_ROOT=tmp_path):
        response=Client().get("/api/v3/model-status/")
    data=response.json()
    assert data["registered_artifacts"]==1
    assert data["models"][0]["reported_statistical_gate_passed"] is False
    assert data["models"][0]["servable"] is False
    assert "report" not in data["models"][0]
    assert str(tmp_path) not in response.content.decode()
    assert store.path.read_bytes()==before


@pytest.mark.parametrize("path,horizon",[("predictions","3d"),("intraday-entry","5d"),("next-limit","1d"),("long-term","6m"),("long-term","12m")])
def test_stock_contract_has_null_predictions_and_no_computation(tmp_path,path,horizon):
    with override_settings(V3_RESEARCH_ROOT=tmp_path), patch("market.v3_views.Instrument.objects.filter") as query:
        query.return_value.order_by.return_value.first.return_value=instrument()
        response=Client().get(f"/api/v3/{path}/2330/?horizon={horizon}")
    data=response.json()
    assert response.status_code==200
    assert data["symbol"]=="2330" and data["exchange"]=="TWSE"
    assert data["horizon"]==horizon
    for key in ("probability","expected_net_return","downside_risk","recommendation","prediction_at"):
        assert data[key] is None
    assert "no_approved_serving_model" in data["missing"]
    assert list(tmp_path.iterdir())==[]


@pytest.mark.parametrize("query",["horizon=6m","market=bad","as_of=2999-01-01T00:00:00%2B00:00","as_of=2026-01-01T00:00:00","path=C:/private","horizon=3d&horizon=5d"])
def test_invalid_queries_rejected_before_database(query):
    with patch("market.v3_views.Instrument.objects.filter") as model:
        response=Client().get("/api/v3/predictions/2330/?"+query)
    assert response.status_code==400
    model.assert_not_called()


def test_unknown_stock_database_errors_and_method_contract():
    with patch("market.v3_views.Instrument.objects.filter") as query:
        query.return_value.order_by.return_value.first.return_value=None
        assert Client().get("/api/v3/predictions/9999/").status_code==404
        query.side_effect=DatabaseError("private database password")
        response=Client().get("/api/v3/predictions/2330/")
        assert response.status_code==503
        assert "password" not in response.content.decode()
    response=Client().post("/api/v3/model-status/")
    assert response.status_code==405 and response.headers["Allow"]=="GET"
    assert Client().get("/api/v3/unknown/").json()["error"]["code"]=="NOT_FOUND"


def test_corrupt_registry_fails_closed_without_secrets(tmp_path):
    store=registry(tmp_path)
    with store._connect("rw") as connection:
        connection.execute("UPDATE research_model_run SET artifact_json='private payload'")
    with override_settings(V3_RESEARCH_ROOT=tmp_path):
        response=Client().get("/api/v3/model-status/")
    assert response.status_code==503
    assert "payload" not in response.content.decode()


def test_research_and_market_have_independent_rate_limits(tmp_path):
    client = Client()
    with override_settings(API_RATE_LIMIT_COUNT=1, API_RATE_LIMIT_WINDOW_SECONDS=60, V3_RESEARCH_ROOT=tmp_path):
        research = "/api/v3/model-status/"
        market = "/api/v1/instruments/?q="
        assert client.get(research).status_code == 200
        assert client.get(research).status_code == 429
        assert client.get(market).status_code == 200
        assert client.get(market).status_code == 429


def test_past_status_does_not_reveal_later_registered_models(tmp_path):
    registry(tmp_path)
    with override_settings(V3_RESEARCH_ROOT=tmp_path):
        response=Client().get("/api/v3/model-status/?as_of=2020-01-01T00:00:00%2B00:00")
    assert response.json()["registered_artifacts"]==0


def test_report_boolean_flags_cannot_override_failed_raw_metrics(tmp_path):
    store=registry(tmp_path)
    run=store.status()[0]
    run["report"]["probability_gate"]={"meets_statistical_gate":True,"can_publish_probability":True}
    assert audit_release(run)["reported_statistical_gate_passed"] is False
    assert audit_release(run)["site_recommendation_enabled"] is False


def test_reported_statistical_pass_still_cannot_authorize_production(tmp_path):
    store=registry(tmp_path)
    run=store.status()[0]
    run["report"]={"oos_sample_count":600,"oos_signal_dates":70,
        "folds":[{"status":"calibrated"}]*3,
        "oos":{"count":600,"brier_score":0.1,"ece_10_bins":0.01,
               "mean_net_return_moving_block_bootstrap_95":[0.001,0.02],
               "selected_probability_ge_0_60":{"count":300}},
        "baselines":{"training_base_rate":{"count":600,"brier_score":0.2}}}
    result=audit_release(run)
    assert result["reported_statistical_gate_passed"] is True
    assert result["predictive_edge_verified"] is False
    assert "sealed_final_holdout_not_certified" in result["blockers"]
    run["report"]["oos"]["brier_score"]=float("nan")
    assert audit_release(run)["reported_statistical_gate_passed"] is False


def test_tpex_market_is_scoped_in_query(tmp_path):
    stock=SimpleNamespace(symbol="6488",exchange="TPEX",name="fixture issuer")
    with override_settings(V3_RESEARCH_ROOT=tmp_path), patch("market.v3_views.Instrument.objects.filter") as query:
        query.return_value.order_by.return_value.first.return_value=stock
        response=Client().get("/api/v3/long-term/6488/?market=TPEX")
        assert query.call_args.kwargs["exchange"]=="TPEX"
    assert response.json()["exchange"]=="TPEX"


def test_long_feature_identity_and_recording_time_are_verified(tmp_path):
    from market.services.research_features import ResearchFeatureStore
    from market.services.research_price_store import _utc
    from market.services.v3_status import latest_feature, ResearchStatusUnavailable
    from django.utils import timezone as django_timezone
    now=django_timezone.now()
    before=now-timedelta(minutes=1)
    store=ResearchFeatureStore(tmp_path/"v3-long-feature-observations.sqlite3")
    store.initialize()
    payload={"exchange":"TWSE","symbol":"2330","as_of":_utc(before),"source_cutoff":_utc(before),
             "missing_reasons":["corporate_action_coverage_not_complete"]}
    store.save_feature(exchange="TWSE",symbol="2330",prediction_at=before,
        feature_version="long-pit-components-v2-diagnostics",input_sha256="a"*64,source_cutoff=before,features=payload)
    # Read after the commit, not at a guessed one-second I/O deadline. The
    # product still hides records created after the requested as-of boundary.
    after_commit=django_timezone.now()
    assert latest_feature(tmp_path,exchange="TWSE",symbol="2330",as_of=before) is None
    assert latest_feature(tmp_path,exchange="TWSE",symbol="2330",as_of=after_commit) is not None
    with override_settings(V3_RESEARCH_ROOT=tmp_path),patch("market.v3_views.Instrument.objects.filter") as query:
        query.return_value.order_by.return_value.first.return_value=instrument()
        long=Client().get("/api/v3/long-term/2330/").json()
        short=Client().get("/api/v3/predictions/2330/").json()
    assert "corporate_action_coverage_not_complete" in long["missing"]
    assert short["data_as_of"] is None  # A long-model snapshot is not an intraday/short-model input.
    with store._connect("rw") as connection:
        connection.execute("UPDATE research_feature_snapshot SET source_cutoff=?",(_utc(now+timedelta(days=1)),))
    with pytest.raises(ResearchStatusUnavailable):
        latest_feature(tmp_path,exchange="TWSE",symbol="2330",as_of=after_commit)


def test_long_api_reads_current_feature_without_enabling_recommendation(tmp_path):
    from django.utils import timezone as django_timezone
    from market.services.research_features import ResearchFeatureStore
    from market.services.research_long_features import FEATURE_VERSION
    from market.services.research_price_store import _utc

    store = ResearchFeatureStore(tmp_path/"v3-long-feature-observations.sqlite3")
    store.initialize()
    now = django_timezone.now()
    current = now-timedelta(minutes=2)
    for signal, version, reason in (
        (now-timedelta(minutes=1), "long-pit-components-v2-diagnostics", "legacy_blocker"),
        (current, FEATURE_VERSION, "corporate_action_coverage_not_complete"),
    ):
        payload = dict(exchange="TWSE",symbol="2330",as_of=_utc(signal),source_cutoff=_utc(signal),
            feature_version=version,missing_reasons=[reason],status="blocked_data",research_only=True,servable=False)
        store.save_feature(exchange="TWSE",symbol="2330",prediction_at=signal,feature_version=version,
            input_sha256="a"*64,source_cutoff=signal,features=payload)

    with override_settings(V3_RESEARCH_ROOT=tmp_path),patch("market.v3_views.Instrument.objects.filter") as query:
        query.return_value.order_by.return_value.first.return_value=instrument()
        response = Client().get("/api/v3/long-term/2330/?horizon=12m")

    assert response.status_code == 200
    payload = response.json()
    assert payload["research_input"]["feature_version"] == FEATURE_VERSION
    assert payload["research_input"]["snapshot_at"] == _utc(current)
    assert payload["missing"] == ["no_approved_serving_model", "corporate_action_coverage_not_complete"]
    assert payload["recommendation"] is None and payload["servable"] is False


def test_coverage_reports_versions_as_partial_not_prediction_samples(tmp_path):
    from market.services.research_companies import ResearchCompanyStore
    store=ResearchCompanyStore(tmp_path/"v3-company-observations.sqlite3")
    store.initialize()
    with override_settings(V3_RESEARCH_ROOT=tmp_path):
        response=Client().get("/api/v3/data-coverage/")
    assert response.status_code==200
    data=response.json()
    assert data["status"]=="partial"
    assert data["research_archives"]["companies"]["known_version_rows"]==0
    assert data["research_archives"]["prices"]["known_version_rows"] is None


def test_release_audit_command_is_read_only(tmp_path):
    from io import StringIO
    import json
    from django.core.management import call_command
    store=registry(tmp_path)
    before=store.path.read_bytes()
    output=StringIO()
    call_command("audit_release_candidates",registry=store.path,stdout=output)
    result=json.loads(output.getvalue())
    assert result["published_models"]==0
    assert result["candidates"][0]["servable"] is False
    assert store.path.read_bytes()==before


def test_overview_combines_six_products_with_one_registry_and_feature_read(tmp_path):
    with override_settings(V3_RESEARCH_ROOT=tmp_path),patch("market.v3_views.Instrument.objects.filter") as query:
        query.return_value.order_by.return_value.first.return_value=instrument()
        with (patch("market.services.v3_status.registry_status",return_value={"registered_artifacts":0,"models":[]}) as registry_read,
              patch("market.services.v3_status.latest_feature",return_value=None) as feature_read):
            response=Client().get("/api/v3/overview/2330/?market=TWSE")
    assert response.status_code==200
    assert set(response.json()["products"])=={"intraday","next_limit","3d","5d","6m","12m"}
    assert registry_read.call_count==1 and feature_read.call_count==1
    assert all(row["probability"] is None for row in response.json()["products"].values())
    with patch("market.v3_views.Instrument.objects.filter") as query:
        assert Client().get("/api/v3/overview/2330/?horizon=3d").status_code==400
        query.assert_not_called()


def test_current_windows_schedule_and_permissions_are_omitted_from_historical_queries(tmp_path):
    with (override_settings(V3_RESEARCH_ROOT=tmp_path, INTRADAY_READ_ONLY_CACHE=True),
          patch("market.v3_views.Instrument.objects.filter") as query,
          patch("market.services.research_2330_schedule_status.read_fixed_schedule",
                return_value={"status": "disabled"}) as schedule,
          patch("market.services.fugle_minute_permission.minute_permission_status",
                return_value={"daily": {"status": "unverified"}}) as grants):
        query.return_value.order_by.return_value.first.return_value = instrument()
        endpoint = "/api/v3/overview/2330/"
        current = Client().get(endpoint).json()
        past = Client().get(endpoint, {"as_of": "2026-11-20T08:00:00Z"}).json()
    assert current["evening_schedule"] == {"status": "disabled"}
    assert current["minute_permissions"] == {"daily": {"status": "unverified"}}
    assert {"evening_schedule", "minute_permissions"}.isdisjoint(past)
    assert schedule.call_count == grants.call_count == 1


def test_research_result_uses_observed_counts_and_never_claims_strategy_win_rate():
    from market.services.research_2330_results import MODEL_ID
    from market.services.v3_status import _historical_cash_results

    run = dict(model_id=MODEL_ID, horizon=3, artifact_kind="evaluation_report", created_at="2026-11-28",
               report={"metrics": {"test": {"logistic": {"count": 168, "positive_count": 85}}},
                       "periods": {"test": {"first": "2026-01-02", "last": "2026-10-19"}},
                       "oos_status": "historical_2026_evaluation_already_exposed_not_new_blind_holdout"})
    result = _historical_cash_results([run, dict(run, model_id="unrelated")])
    assert set(result) == {"3d"}
    assert result["3d"]["positive_count"] == 85 and result["3d"]["count"] == 168
    assert result["3d"]["strategy_win_rate"] is None
