"""Independent diagnostic arithmetic and isolated PIT provenance fixtures."""
from copy import deepcopy
from datetime import datetime,timedelta
import pytest
from market.services.daily_forecast_research import FEATURE_NAMES
from market.services.research_feature_monitor import standardized_diagnostics,feature_input_monitor
from market.services.research_features import ResearchFeatureStore
from market.services.research_price_store import _utc
from tests.test_research_shadow import inputs,build,SIGNAL
from tests.test_research_frozen_runtime import runtime


def test_distance_arithmetic_masks_volume_and_is_not_statistical_certification():
    reference=dict(means=[1.0]*7,scales=[2.0]*7)
    a=dict.fromkeys(FEATURE_NAMES,3.0);b=dict.fromkeys(FEATURE_NAMES,11.0)
    a['volume_ratio']=1e30;b['volume_missing']=-1e30
    result=standardized_diagnostics(reference,[a,b])
    for value in result['features'].values():
        assert value==dict(n=2,mean_standardized_distance=3,max_absolute_distance=5,above_diagnostic_distance=1)
    assert set(result['features'])==set(FEATURE_NAMES[:-2])
    assert result['diagnostic_review_required'] and not result['statistical_drift_verified']
    assert result['fit_calls']==0 and not result['production_gate']
    assert standardized_diagnostics(reference,[])['status']=='pending_prospective_inputs'


@pytest.mark.parametrize('damage',['zero_scale','nan','boolean','missing_feature','overflow','budget'])
def test_invalid_reference_or_input_rejected(damage):
    reference=dict(means=[0.0]*7,scales=[1.0]*7);rows=[dict.fromkeys(FEATURE_NAMES,0.0)]
    if damage=='zero_scale':reference['scales'][0]=0
    elif damage=='nan':rows[0][FEATURE_NAMES[0]]=float('nan')
    elif damage=='boolean':reference['means'][0]=True
    elif damage=='missing_feature':rows[0].pop(FEATURE_NAMES[0])
    elif damage=='overflow':reference['scales'][0]=1e-320;rows[0][FEATURE_NAMES[0]]=1e300
    else:rows*=101
    with pytest.raises(ValueError):standardized_diagnostics(reference,rows)


def test_observed_snapshot_recomputed_bound_and_later_or_tampered_evidence_excluded(inputs,tmp_path,monkeypatch):
    inferred=SIGNAL+timedelta(seconds=20)
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return (SIGNAL+timedelta(seconds=10)).astimezone(tz)
    monkeypatch.setattr('market.services.research_features.datetime',Clock)
    payload=build(inputs)
    store=ResearchFeatureStore(tmp_path/'v3-daily-feature-observations.sqlite3');store.initialize()
    store.save_feature(exchange='TWSE',symbol='2330',prediction_at=SIGNAL,feature_version=payload['feature_version'],
        input_sha256=payload['input_sha256'],source_cutoff=datetime.fromisoformat(payload['source_cutoff']),features=payload)
    snapshot=store.load_feature(exchange='TWSE',symbol='2330',prediction_at=SIGNAL,feature_version=payload['feature_version'])
    record=dict(exchange='TWSE',symbol='2330',signal_at=_utc(SIGNAL),prediction_at=_utc(inferred),
        feature_sha256=snapshot['feature_sha256'],input_sha256=payload['input_sha256'],
        data_as_of=payload['data_as_of'],source_cutoff=payload['source_cutoff'])
    artifact=runtime()
    good=feature_input_monitor(tmp_path,artifact,[record],as_of=inferred)
    assert good['n']==1 and good['invalid_snapshots']==0 and good['status']=='descriptive_only'
    assert feature_input_monitor(tmp_path,artifact,[dict(record,feature_sha256='0'*64)],as_of=inferred)['invalid_snapshots']==1
    assert feature_input_monitor(tmp_path,artifact,[record],as_of=SIGNAL)['n']==0
    # Even if a caller's prediction checksum matches, a corrupt retained vector
    # cannot replace the original daily price evidence.
    with store._connect('rw') as connection:
        connection.execute("UPDATE research_feature_snapshot SET feature_json='{}'")
    damaged=feature_input_monitor(tmp_path,artifact,[record],as_of=inferred)
    assert damaged['invalid_snapshots']==1 and damaged['status']=='incomplete_input_evidence'


def test_missing_archive_is_missing_not_stable_distribution(tmp_path):
    artifact=runtime()
    result=feature_input_monitor(tmp_path,artifact,[dict(signal_at=_utc(SIGNAL),prediction_at=_utc(SIGNAL))],as_of=SIGNAL)
    assert result['missing_snapshots']==1 and result['n']==0 and not result['statistical_drift_verified']
    assert not list(tmp_path.iterdir())
