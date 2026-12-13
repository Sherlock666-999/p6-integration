"""Isolated job execution, never evidence of real model performance."""
from datetime import datetime,timezone
from pathlib import Path
import shutil

import pytest
from io import StringIO
import json
from django.core.management import call_command

from tests.test_research_observed_labels import seed,archives,cash_datasets
from market.services.research_price_store import ResearchPriceStore
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_corporate_actions import ResearchActionStore
from market.services.research_return_evidence import ResearchReturnEvidenceStore
from market.services.research_features import ResearchFeatureStore
from market.services.research_shadow import ResearchShadowStore
from market.services.research_observed_labels import ResearchObservedLabelStore
from market.services.research_shadow_outcomes import ResearchShadowOutcomeStore
from market.services.research_registry import ResearchRegistry
from market.services.research_maintenance import run_maintenance


def stores(root):
    return tuple(kind(root/(name+'.sqlite3')) for name,kind in zip(
        ('prices','calendars','actions','evidence','features','predictions','labels','outcomes','registry','jobs'),
        (ResearchPriceStore,ResearchCalendarStore,ResearchActionStore,ResearchReturnEvidenceStore,
         ResearchFeatureStore,ResearchShadowStore,ResearchObservedLabelStore,ResearchShadowOutcomeStore,ResearchRegistry,ResearchPriceStore)))


def test_dry_run_has_no_archive_side_effects(tmp_path):
    result=run_maintenance(*stores(tmp_path),job_kind='retrain',exchange='TWSE',symbols=['2330'])
    assert result['status']=='blocked_data' and result['models_trained']==0
    assert not list(tmp_path.iterdir())


def test_command_defaults_to_read_only_preflight(tmp_path):
    stream=StringIO()
    call_command('run_research_maintenance',root=tmp_path,job_kind='retrain',exchange='TPEX',symbols=['6488'],stdout=stream)
    assert json.loads(stream.getvalue())['status']=='blocked_data' and not list(tmp_path.iterdir())


@pytest.mark.parametrize('kind,expected',[('evaluate','no_inputs'),('retrain','blocked_data')])
def test_empty_jobs_record_once_without_fabricated_input_or_registry(tmp_path,kind,expected):
    sources=stores(tmp_path)
    first=run_maintenance(*sources,job_kind=kind,exchange='TWSE',symbols=['2330'],execute=True)
    again=run_maintenance(*sources,job_kind=kind,exchange='TWSE',symbols=['2330'],execute=True)
    assert first['status']==expected and again['status']=='unchanged_inputs'
    assert len(sources[-1].runs())==1 and first['models_trained']==again['models_trained']==0
    assert [p.name for p in tmp_path.iterdir()]==['jobs.sqlite3']


def test_existing_lease_prevents_competing_job(tmp_path):
    sources=stores(tmp_path);jobs=sources[-1];jobs.initialize()
    jobs.claim_job('maintenance:evaluate:TWSE',now=datetime.now(timezone.utc),seconds=600)
    result=run_maintenance(*sources,job_kind='evaluate',exchange='TWSE',execute=True)
    assert result['status']=='busy' and not jobs.runs()


def test_failure_records_generic_error_releases_lease_and_retries(tmp_path,monkeypatch):
    import market.services.research_maintenance as module
    sources=stores(tmp_path);original=module.evaluate_results
    def fail(*args,**kwargs):raise RuntimeError('sensitive exception must not appear')
    monkeypatch.setattr(module,'evaluate_results',fail)
    failed=run_maintenance(*sources,job_kind='evaluate',exchange='TWSE',execute=True)
    assert failed['status']=='failed' and 'sensitive' not in str(sources[-1].runs())
    monkeypatch.setattr(module,'evaluate_results',original)
    assert run_maintenance(*sources,job_kind='evaluate',exchange='TWSE',execute=True)['status']=='no_inputs'


def test_unreadable_training_evidence_is_not_checkpointed_as_unchanged(tmp_path, monkeypatch):
    from market.services import research_maintenance as module
    sources = stores(tmp_path)

    def unreadable(*args, **kwargs):
        raise OSError('isolated training archive fault')

    monkeypatch.setattr(module, 'build_initial_cash_dataset', unreadable)
    for _ in range(2):
        report = run_maintenance(*sources, job_kind='retrain', exchange='TWSE', symbols=['2330'], execute=True)
        assert report['status'] == 'blocked_data' and report['models_trained'] == 0
        assert report['horizons']['3']['missing'] == ['invalid_retained_training_evidence']
    assert sources[-1].checkpoint('maintenance:retrain:TWSE') is None
    assert len(sources[-1].runs()) == 2 and not sources[8].path.exists()


def test_qualified_fixture_fits_candidate_only_and_existing_input_never_refits(archives,tmp_path):
    sources=stores(tmp_path/'job');sources[-1].path.parent.mkdir()
    shutil.copy2(archives[0].path,sources[4].path);shutil.copy2(archives[2].path,sources[6].path)
    dry=run_maintenance(*sources,job_kind='retrain',exchange='TWSE',symbols=['2330'])
    assert dry['status']=='ready_to_retrain' and dry['models_trained']==0
    done=run_maintenance(*sources,job_kind='retrain',exchange='TWSE',symbols=['2330'],execute=True)
    assert done['models_trained']==1 and done['production_predictions_enabled'] is False
    assert done['independent_oos_performed'] is False
    runs=sources[8].status();assert len(runs)==1 and runs[0]['servable'] is False
    assert runs[0]['manifest']['dataset_sha256']==done['horizons']['3']['dataset_sha256']
    assert run_maintenance(*sources,job_kind='retrain',exchange='TWSE',symbols=['2330'],execute=True)['models_trained']==0
    # A lost checkpoint must reuse the immutable candidate, not refit it.
    with sources[-1]._connect('rw') as connection:connection.execute('DELETE FROM research_sync_cursor')
    reused=run_maintenance(*sources,job_kind='retrain',exchange='TWSE',symbols=['2330'],execute=True)
    assert reused['models_trained']==0 and reused['horizons']['3']['status']=='existing_research_candidate'


def test_source_update_during_fit_discards_candidate(archives,tmp_path,monkeypatch):
    import market.services.research_maintenance as module
    sources=stores(tmp_path/'changed');sources[-1].path.parent.mkdir()
    shutil.copy2(archives[0].path,sources[4].path);shutil.copy2(archives[2].path,sources[6].path)
    original=module.train_shadow_model
    def changed(*args,**kwargs):
        artifact=original(*args,**kwargs)
        # Independent writer changes the source during training in this isolated DB.
        with sources[6]._connect('rw') as connection:connection.execute('PRAGMA user_version=1')
        return artifact
    monkeypatch.setattr(module,'train_shadow_model',changed)
    result=run_maintenance(*sources,job_kind='retrain',exchange='TWSE',symbols=['2330'],execute=True)
    assert result['models_trained']==0 and result['horizons']['3']['status']=='blocked_data'
    assert not sources[8].path.exists()


def test_approved_evaluation_runs_distinct_entry_settlement_and_cash_training(tmp_path,monkeypatch):
    from django.test import override_settings
    from market.management.commands import run_research_maintenance as cmd
    from market.services import research_2330_entry_settlement as settlement
    from market.services import research_2330_entry_governance as governance
    calls=[]
    def maintenance(*stores,**kwargs):
        calls.append(kwargs['job_kind'])
        return dict(status='evaluated_research_only' if kwargs['job_kind']=='evaluate' else 'blocked_data',
                    models_trained=0,servable=False)
    def entry(*args,**kwargs):
        assert kwargs['reconcile_learning'] is True
        calls.append('entry_settlement')
        return dict(status='no_forward_scores',settlement_complete=False)
    def review(*args,**kwargs):
        calls.append('entry_governance')
        return dict(status='blocked_evidence',fit_calls=0)
    monkeypatch.setattr(governance,'run',review)
    monkeypatch.setattr(cmd,'run_maintenance',maintenance)
    monkeypatch.setattr(settlement,'run_settlement',entry)
    stream=StringIO()
    with override_settings(INTRADAY_READ_ONLY_CACHE=True):
        call_command('run_research_maintenance',root=tmp_path,job_kind='evaluate',exchange='TWSE',
            symbols=['2330'],settle_entry_research=True,retrain_ready=True,execute=True,stdout=stream)
    data=json.loads(stream.getvalue())
    assert calls==['evaluate','entry_settlement','entry_governance','retrain']
    assert data['entry_research_governance']['status']=='blocked_evidence'
    assert data['daily_cash_candidate_training']['models_trained']==0
    assert data['entry_research_settlement']['status']=='no_forward_scores'
    assert data['daily_adaptive_candidate_training']['status']=='accumulating_mature_candidate_outcomes'
    assert data['daily_adaptive_candidate_training']['fit_calls']==0


def test_cash_evaluation_failure_does_not_prevent_entry_settlement(tmp_path,monkeypatch):
    from django.test import override_settings
    from django.core.management.base import CommandError
    from market.management.commands import run_research_maintenance as cmd
    from market.services import research_2330_entry_settlement as settlement
    calls=[]
    def fail(*args,**kwargs):
        calls.append(kwargs['job_kind'])
        raise ValueError('isolated invalid cash inputs')
    def entry(*args,**kwargs):
        calls.append('entry_settlement')
        return dict(status='no_forward_scores',settlement_complete=False)
    monkeypatch.setattr(cmd,'run_maintenance',fail)
    monkeypatch.setattr(settlement,'run_settlement',entry)
    stream=StringIO()
    with override_settings(INTRADAY_READ_ONLY_CACHE=True),pytest.raises(CommandError):
        call_command('run_research_maintenance',root=tmp_path,job_kind='evaluate',exchange='TWSE',
            symbols=['2330'],settle_entry_research=True,retrain_ready=True,execute=True,stdout=stream)
    data=json.loads(stream.getvalue())
    assert calls==['evaluate','entry_settlement']
    assert data['status']=='failed'
    assert data['daily_cash_candidate_training']['status']=='deferred_evaluation_not_complete'


def test_daily_retrain_flag_cannot_expand_scope(tmp_path):
    from django.core.management.base import CommandError
    from django.test import override_settings
    with override_settings(INTRADAY_READ_ONLY_CACHE=True),pytest.raises(CommandError):
        call_command('run_research_maintenance',root=tmp_path,job_kind='evaluate',exchange='TPEX',
            symbols=['6488'],retrain_ready=True,execute=True,stdout=StringIO())
    assert not list(tmp_path.iterdir())
