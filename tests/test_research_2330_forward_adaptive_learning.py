"""Isolated engineering tests for future forward-only research candidates."""
from datetime import datetime, date, timedelta, timezone
from pathlib import Path

from market.services import research_2330_forward_adaptive_learning as learning
from market.services import research_2330_adaptive_price as adaptive
from market.services.research_registry import ResearchRegistry
from market.services.research_shadow_models import sha


def test_empty_archive_never_fits_or_creates_registry(tmp_path):
    out=learning.run_forward_learning(tmp_path,execute=True)
    assert out['status']=='accumulating_mature_candidate_outcomes'
    assert out['registered_models']==out['fit_calls']==0
    assert not list(tmp_path.iterdir())


def synthetic_rows(h=3):
    # Synthetic trading-session indices test the split, never real performance.
    sessions=[(date(2025,1,1)+timedelta(days=i)).isoformat() for i in range(180)]
    rows=[]
    for i in range(140):
        matrix={a:dict(limit='1000',net=.02 if i%2 else -.005,risk=.005,
                      assumed_fill=True,whole_day_risk_fallback=False) for a in adaptive.ACTIONS}
        rows.append(dict(slot=learning.SLOT, entry_date=sessions[i], exit_date=sessions[i+h-1],
                         signal_at=sessions[i]+'T12:00:00+00:00',reference='1000',
                         features=dict.fromkeys(adaptive.names(learning.SLOT),0.),
                         adaptive_limits=matrix,original_selected=None,original_exploratory='fixed_50',
                         score_sha256=sha([i,h,'score']),outcome_sha256=sha([i,h,'outcome'])))
    return rows,{day:i for i,day in enumerate(sessions)}


def test_partition_reserves_latest_dates_and_purges_overlapping_holding():
    rows,index=synthetic_rows()
    training,holdout,missing=learning._partition(rows,index)
    assert not missing
    assert len(holdout)==30 and holdout==rows[-30:]
    assert max(index[r['exit_date']] for r in training)<index[holdout[0]['entry_date']]-learning.policy.EMBARGO
    assert learning._partition(rows[:55],index)[2]
    for row in rows[-5:]:row['adaptive_limits']=None
    assert 'holdout_minimum_or_coverage_or_fills' in learning._partition(rows,index)[2]


def test_candidate_fit_is_separate_and_reused(tmp_path,monkeypatch):
    rows,index=synthetic_rows()
    training,holdout,missing=learning._partition(rows,index)
    assert not missing
    manifest=dict(schema=learning.SCHEMA,training_sha256=sha(training),holdout_sha256=sha(holdout))
    version=sha(manifest)
    def prepare(root,h,now,*,verify=False):
        if h==5:return dict(status='accumulating_mature_candidate_outcomes',fit_calls=0),None
        return dict(status='ready_forward_adaptive_research',fit_calls=0,version=version),(
            training,holdout,index,manifest)
    monkeypatch.setattr(learning,'_prepare',prepare)
    dry=learning.run_forward_learning(tmp_path)
    assert dry['status']=='ready_to_train' and not list(tmp_path.iterdir())
    first=learning.run_forward_learning(tmp_path,execute=True)
    assert first['registered_models']==1 and first['fit_calls']==adaptive.FOLDS+1
    assert first['horizons']['3']['holdout_comparison']['saved_gated']['assumed_fills']==0
    saved=ResearchRegistry(tmp_path/learning.REGISTRY).status()
    assert len(saved)==1 and saved[0]['servable'] is False
    assert saved[0]['report']['independent_blind_oos_verified'] is False
    assert not (tmp_path/learning.runtime.REGISTRY).exists()
    again=learning.run_forward_learning(tmp_path,execute=True)
    assert again['fit_calls']==again['registered_models']==0
    assert again['horizons']['3']['status']=='existing_forward_adaptive_candidate'


def test_changed_evidence_discards_candidate(tmp_path,monkeypatch):
    rows,index=synthetic_rows()
    training,holdout,missing=learning._partition(rows,index)
    manifest=dict(schema=learning.SCHEMA,training_sha256=sha(training),holdout_sha256=sha(holdout))
    calls=[]
    def prepare(root,h,now,*,verify=False):
        if h==5:return dict(status='accumulating_mature_candidate_outcomes',fit_calls=0),None
        calls.append(verify)
        if len(calls)==3:return dict(status='blocked_data',missing=['outcomes_require_reconciliation']),None
        return dict(status='ready_forward_adaptive_research',fit_calls=0,version=sha(manifest)),(
            training,holdout,index,manifest)
    monkeypatch.setattr(learning,'_prepare',prepare)
    out=learning.run_forward_learning(tmp_path,execute=True)
    assert out['registered_models']==0 and out['fit_calls']==adaptive.FOLDS+1
    assert out['horizons']['3']['missing']==['training_evidence_changed_discarded']
    assert ResearchRegistry(tmp_path/learning.REGISTRY).status()==[]
