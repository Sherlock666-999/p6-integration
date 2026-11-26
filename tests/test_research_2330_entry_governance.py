"""Research-only governance: fixed samples, paired benefits and immutable reviews."""
from datetime import date,datetime,timedelta
from io import StringIO
import json,sqlite3

import pytest
from django.core.management import call_command,CommandError
from django.test import override_settings
from market.services import research_2330_entry_governance as governance
from market.services import research_2330_entry_policy as policy
from market.services import research_2330_entry_runtime as runtime
from market.services.research_price_store import _utc
from tests.test_research_2330_entry_settlement import workspace,NOW,DAY,VERSIONS


def cohort():
    models={name:dict(baseline_probability=.5,baseline_return=0.)
        for name in ('daily','minute','fused')}
    rows=[]
    for i in range(governance.N):
        y=i%2;net=.02 if y else -.02
        rows.append(dict(label_win=y,net=net,scores={
            'daily':dict(raw_probability=.6 if y else .4,net_return_score=0.),
            'minute':dict(raw_probability=.9 if y else .1,net_return_score=net*.5),
            'fused':dict(raw_probability=.7 if y else .3,net_return_score=net)}))
    return rows,models


def test_probability_and_return_preferences_independent_and_paired(monkeypatch):
    monkeypatch.setattr(governance,'DRAWS',300)
    rows,models=cohort()
    result=governance.review_complete(rows,models)
    assert result['probability_preference']=='minute'
    assert result['return_preference']=='fused'
    assert result['paired']['minute']['daily']['brier']['positive_lower_bound']
    assert result['paired']['fused']['minute']['squared_return_error']['positive_lower_bound']
    assert result['coverage']==1.
    assert governance.review_complete(rows,models)==result


def test_equal_models_missing_dates_and_one_class_do_not_force_preference(monkeypatch):
    monkeypatch.setattr(governance,'DRAWS',300)
    rows,models=cohort()
    for row in rows:
        row['scores']={k:dict(raw_probability=.5,net_return_score=0.) for k in models}
    result=governance.review_complete(rows,models)
    assert result['probability_preference'] is None and result['return_preference'] is None
    for i in range(7):rows[i]=None
    assert governance.review_complete(rows,models)['reasons']==['fixed_cohort_coverage_below_90pct']
    rows,models=cohort()
    for row in rows:row['label_win']=1
    assert governance.review_complete(rows,models)['reasons']==['fewer_than_10_labels_in_a_class']


def test_real_score_archive_waits_for_fixed_cohort_and_never_changes_models(workspace):
    root,_,_=workspace
    path=root/runtime.ARCHIVE;before=path.read_bytes()
    report=governance.run(root,versions=VERSIONS,clock=lambda:NOW)
    assert report['status']=='reviewed_research_only'
    assert len(report['reviews'])==8
    h3=next(r for r in report['reviews'] if r['horizon']==3 and r['slot']=='10:30')
    assert h3['status']=='awaiting_maturity'
    assert h3['cohort_start']==DAY.isoformat()
    assert h3['mature_scheduled_dates']==2
    assert 'current_cost_review_cannot_cover_fixed_cohort' in h3['reasons']
    assert not (root/governance.LEDGER).exists()
    actual=governance.run(root,versions=VERSIONS,execute=True,clock=lambda:NOW)
    assert actual['inserted']==8
    assert governance.run(root,versions=VERSIONS,execute=True,clock=lambda:NOW)['inserted']==0
    assert path.read_bytes()==before
    assert all(r['probability_preference'] is None and r['return_preference'] is None for r in actual['reviews'])
    # Lost archive must block, not silently use a prior stored preference.
    path.rename(root/'entry-scores-offline.sqlite3')
    blocked=governance.run(root,versions=VERSIONS,execute=True,clock=lambda:NOW+timedelta(seconds=1))
    assert blocked['status']=='no_forward_scores' and blocked['inserted']==8
    assert all(r['status']=='blocked_evidence' for r in blocked['reviews'])


def test_append_only_endpoint_withdrawal_and_idempotency(tmp_path):
    first=governance.stub(3,'a'*64,'10:30',DAY)
    preferred=dict(first,status='research_preference_review',probability_preference='minute',return_preference='fused')
    assert governance.persist(tmp_path,[preferred],as_of=NOW,clock=lambda:NOW)==1
    assert governance.persist(tmp_path,[preferred],as_of=NOW,clock=lambda:NOW)==0
    later=NOW+timedelta(seconds=1)
    withdraw=dict(preferred,probability_preference=None,reasons=['source_evidence_changed'])
    assert governance.persist(tmp_path,[withdraw],as_of=later,clock=lambda:later)==1
    with sqlite3.connect(tmp_path/governance.LEDGER) as con:
        latest=governance._latest(con,3,'a'*64,'10:30',later)
        original=governance._latest(con,3,'a'*64,'10:30',NOW)
        assert latest['previous_digest']==original['record_sha256']
        assert latest['transitions']==dict(probability='withdraw_research_preference',return='retain_research_preference')
        assert original['review']['probability_preference']=='minute'
        assert con.execute('SELECT COUNT(*) FROM entry_review').fetchone()[0]==2
    with pytest.raises(ValueError):
        governance.persist(tmp_path,[dict(withdraw,cohort_start='2026-11-24')],as_of=later,clock=lambda:later)


def test_pins_missing_execute_guard_and_config_scope(tmp_path):
    root=tmp_path/'work';root.mkdir()
    assert governance.run(root,clock=lambda:NOW)['status']=='not_configured'
    assert not list(root.iterdir())
    cfg=dict(schema='2330-entry-research-task-v1',project=str(tmp_path),python='isolated-python',
        python_sha256='C'*64,version3=VERSIONS[3],version5=VERSIONS[5],servable=False)
    path=root/governance.CONFIG;path.write_text(json.dumps(cfg))
    assert governance.configured_versions(root)==VERSIONS
    assert governance.run(root,clock=lambda:NOW)['status']=='blocked_models'
    with override_settings(INTRADAY_READ_ONLY_CACHE=False):
        with pytest.raises(CommandError):
            call_command('audit_2330_entry_governance',root=root,execute=True,stdout=StringIO())
    path.write_text(json.dumps(dict(cfg,servable=True)))
    with pytest.raises(ValueError):governance.configured_versions(root)
    assert not (root/governance.LEDGER).exists()
