"""Control-state tests use isolated reports, never assert predictive quality."""
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
import json
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from market.services.research_governance import ResearchGovernance
from market.services.research_registry import ResearchRegistry
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys


IDENTITY=dict(model_id='fixture-evaluation',version='v1',horizon=3)


@pytest.fixture
def stores(tmp_path):
    registry=ResearchRegistry(tmp_path/'registry.sqlite3')
    registry.initialize()
    registry.register_report(**IDENTITY,report={'oos':{}},manifest={'data':'isolated-test'})
    ledger=ResearchGovernance(tmp_path/'governance.sqlite3')
    return registry,ledger


def transition(stores,action,revision,request=None):
    registry,ledger=stores
    ledger.initialize()
    return ledger.transition(registry,identity=IDENTITY,action=action,
                             expected_revision=revision,request_id=request or uuid4().hex)


def test_plan_does_not_create_ledger_or_modify_registry(stores):
    registry,ledger=stores
    before=registry.path.read_bytes()
    result=ledger.plan(registry,identity=IDENTITY,action='register',expected_revision=0)
    assert result['state']=='candidate' and result['allowed'] is True
    assert result['dry_run'] is True and result['changed'] is False
    assert not ledger.path.exists() and registry.path.read_bytes()==before


def test_reviews_reject_existing_unproven_formats_and_keep_history(stores):
    assert transition(stores,'register',0)[0] is True
    _,event=transition(stores,'review',1)
    assert event['state']=='rejected' and event['audit']['blockers']
    assert event['audit']['reported_statistical_gate_passed'] is False
    history=stores[1].history()
    assert [row['state'] for row in history]==['candidate','rejected']
    assert history[1]['previous_event_sha256']==history[0]['event_sha256']
    assert all(row['servable'] is False for row in history)
    assert all(row['servable'] is False for row in stores[0].status())


def test_idempotent_retry_preserves_original_event_and_changed_request_is_rejected(stores):
    request=uuid4().hex
    changed,first=transition(stores,'register',0,request)
    assert changed
    assert transition(stores,'register',0,request)==(False,first)
    with pytest.raises(ValueError,match='different governance intent'):
        transition(stores,'disable',1,request)
    assert len(stores[1].history())==1


def test_compare_and_swap_prevents_concurrent_overwrite(stores):
    transition(stores,'register',0)
    registry,ledger=stores
    def disable():
        try:
            return ResearchGovernance(ledger.path).transition(registry,identity=IDENTITY,
                action='disable',expected_revision=1,request_id=uuid4().hex)[0]
        except ValueError as error:
            assert 'revision changed' in str(error)
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _:disable(),range(2)))==[False,True]
    assert len(ledger.history())==2


def test_disable_reopen_safe_off_rollback_and_terminal_retirement(stores):
    for revision,action in enumerate(['register','disable','register','rollback','retire']):
        transition(stores,action,revision)
    history=stores[1].history()
    assert [row['state'] for row in history]==['candidate','disabled','candidate','disabled','retired']
    assert history[3]['intent']['reason_code']=='rollback_to_no_recommendation'
    with pytest.raises(ValueError,match='invalid_lifecycle_transition'):
        transition(stores,'register',5)
    assert len(stores[1].history())==5


@pytest.mark.parametrize('action',['shadow','publish'])
def test_unsafe_runtime_or_publication_is_blocked_without_writes(stores,action):
    transition(stores,'register',0)
    registry,ledger=stores
    before=ledger.path.read_bytes()
    plan=ledger.plan(registry,identity=IDENTITY,action=action,expected_revision=1)
    assert plan['allowed'] is False
    assert ('prospective_runtime_contract_not_registered' if action=='shadow'
            else 'production_serving_runtime_not_implemented') in plan['blockers']
    with pytest.raises(ValueError,match='blocked'):
        transition(stores,action,1)
    assert ledger.path.read_bytes()==before


@pytest.mark.parametrize('damage',[
    "UPDATE research_lifecycle_event SET event_json='{}' WHERE id=1",
    "UPDATE research_lifecycle_event SET request_id='changed' WHERE id=1",
    "DELETE FROM research_lifecycle_event WHERE id=1",
])
def test_tampering_or_broken_chain_fails_closed(stores,damage):
    transition(stores,'register',0)
    transition(stores,'disable',1)
    with stores[1]._connect('rw') as connection:
        connection.execute(damage)
    with pytest.raises(ValueError,match='integrity|chain'):
        stores[1].history()


@pytest.mark.parametrize('changes',[
    {'expected_revision':True},{'expected_revision':-1},{'actor':'unsafe\nvalue'},
    {'identity':{**IDENTITY,'horizon':True}},{'request_id':'bad'},
])
def test_invalid_intents_leave_empty_ledger(stores,changes):
    registry,ledger=stores
    ledger.initialize()
    arguments=dict(identity=IDENTITY,action='register',expected_revision=0,request_id=uuid4().hex)
    arguments.update(changes)
    with pytest.raises(ValueError):
        ledger.transition(registry,**arguments)
    assert ledger.history()==[]


def test_registry_and_ledger_must_be_separate(stores):
    registry,_=stores
    before=registry.path.read_bytes()
    with pytest.raises(ValueError,match='separate'):
        ResearchGovernance(registry.path).plan(registry,identity=IDENTITY,action='register',expected_revision=0)
    assert registry.path.read_bytes()==before


def invoke(stores,**options):
    output=StringIO()
    call_command('research_model_lifecycle',registry=stores[0].path,ledger=stores[1].path,
                 stdout=output,**options)
    return json.loads(output.getvalue())


def test_cli_default_dryrun_execute_retry_and_status(stores):
    arguments=dict(action='register',model_id=IDENTITY['model_id'],model_version='v1',horizon=3)
    assert invoke(stores,**arguments)['changed'] is False
    assert not stores[1].path.exists()
    request=uuid4().hex
    assert invoke(stores,**arguments,execute=True,request_id=request)['changed'] is True
    assert invoke(stores,**arguments,execute=True,request_id=request)['changed'] is False
    status=invoke(stores)
    assert status['events']==1 and len(status['heads'])==1
    assert status['production_predictions_enabled'] is False


def test_cli_blocked_or_missing_id_does_not_initialize_ledger(stores):
    for extra in ({},{'request_id':'bad'},{'request_id':uuid4().hex,'action':'publish'}):
        options=dict(action='register',model_id=IDENTITY['model_id'],model_version='v1',horizon=3,execute=True)
        options.update(extra)
        with pytest.raises(CommandError,match='no model published'):
            invoke(stores,**options)
        assert not stores[1].path.exists()


def test_initialization_refuses_other_archives_without_schema_change(stores):
    registry,_=stores
    before=registry.path.read_bytes()
    with pytest.raises(ValueError,match='unrelated tables'):
        ResearchGovernance(registry.path).initialize()
    assert registry.path.read_bytes()==before


def test_replay_checks_artifact_binding_even_when_registry_hash_is_recomputed(stores):
    request=uuid4().hex
    transition(stores,'register',0,request)
    registry,_=stores
    raw=json.dumps({'changed':'isolated'},sort_keys=True,separators=(',',':'))
    with registry._connect('rw') as connection:
        connection.execute('UPDATE research_model_run SET artifact_json=?,artifact_sha256=?',
                           (raw,hashlib.sha256(raw.encode()).hexdigest()))
    with pytest.raises(ValueError,match='artifact or manifest changed'):
        transition(stores,'register',0,request)


def test_history_retains_original_policy_when_current_policy_changes(stores,monkeypatch):
    transition(stores,'register',0)
    original=stores[1].history()
    monkeypatch.setattr('market.services.research_governance.POLICY',{'future_policy':'different'})
    assert stores[1].history()==original


def test_event_budget_is_checked_before_append(stores,monkeypatch):
    transition(stores,'register',0)
    monkeypatch.setattr('market.services.research_governance.MAX_EVENTS',1)
    with pytest.raises(ValueError,match='budget exceeded'):
        transition(stores,'disable',1)
    assert len(stores[1].history())==1


@pytest.mark.skipif(not shutil.which('powershell.exe'),reason='Windows PowerShell is required')
@pytest.mark.parametrize('mode',['dry-run','whatif','execute'])
def test_windows_rollback_wrapper_dryrun_whatif_and_isolated_execution(stores,mode):
    transition(stores,'register',0)
    registry,ledger=stores
    before=ledger.path.read_bytes()
    command=[shutil.which('powershell.exe'),'-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass',
             '-File',str(Path(__file__).resolve().parents[1]/'ops/v3-rollback.ps1'),
             '-ModelId',IDENTITY['model_id'],'-ModelVersion','v1','-Horizon','3',
             '-ExpectedRevision','1','-PythonPath',sys.executable,
             '-Registry',str(registry.path),'-Ledger',str(ledger.path)]
    if mode=='dry-run':
        command+=['-DryRun']
    else:
        command+=['-Execute','-RequestId',uuid4().hex]
        if mode=='whatif':
            command+=['-WhatIf']
    result=subprocess.run(command,capture_output=True,timeout=30)
    assert result.returncode==0,(result.stdout+result.stderr).decode('utf-8',errors='replace')
    if mode=='execute':
        assert ledger.history()[-1]['state']=='disabled'
        assert len(ledger.history())==2
    else:
        assert b'"dry_run": true' in result.stdout
        assert ledger.path.read_bytes()==before
    assert registry.status()[0]['servable'] is False
