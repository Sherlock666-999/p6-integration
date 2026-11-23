"""Synthetic timing/SQLite races; no live forecasts, provider calls or DB access."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
import sqlite3
from threading import Event, current_thread
from uuid import uuid4

import pytest

from market.services.research_price_store import _utc
from tests.test_research_shadow import artifact, inputs, system, save, SIGNAL


def options():
    return dict(exchange='TWSE',symbol='2330',model_id='synthetic-shadow',
                version='v1',horizon=3,signal_at=SIGNAL)


def count(predictions):
    with predictions._connect('ro') as connection:
        return connection.execute('SELECT COUNT(*) FROM research_shadow_prediction').fetchone()[0]


class ConnectionHook:
    def __init__(self,connection,before=lambda sql:None,after=lambda sql:None):
        self.connection=connection;self.before=before;self.after=after

    def execute(self,sql,*args):
        self.before(sql)
        result=self.connection.execute(sql,*args)
        self.after(sql)
        return result

    def __getattr__(self,name):
        return getattr(self.connection,name)


def connection_hook(monkeypatch,store,*,before=lambda sql:None,after=lambda sql:None):
    original=store._connect
    @contextmanager
    def connect(mode):
        with original(mode) as connection:
            yield ConnectionHook(connection,before,after)
    monkeypatch.setattr(store,'_connect',connect)


def test_snapshot_read_delay_cannot_backdate_new_inference(system,monkeypatch):
    _,features,_,predictions,clock=system;load=features.load_feature
    def delayed(*args,**kwargs):
        snapshot=load(*args,**kwargs)
        clock.current=SIGNAL+timedelta(minutes=6)
        return snapshot
    monkeypatch.setattr(features,'load_feature',delayed)
    with pytest.raises(ValueError,match='Missed|future signal'):
        save(system)
    assert count(predictions)==0


@pytest.mark.parametrize('blocker_kind',['writer','reader'])
def test_prediction_write_lock_wait_cannot_cross_deadline(system,monkeypatch,blocker_kind):
    predictions=system[3];clock=system[4];waiting=Event()
    connection_hook(monkeypatch,predictions,
        before=lambda sql:waiting.set() if sql in {'BEGIN IMMEDIATE','BEGIN EXCLUSIVE'} else None)
    # A rollback-journal reader must also finish before inference, rather than
    # delaying the final commit after the deadline checks have already passed.
    blocker=sqlite3.connect(str(predictions.path),timeout=1)
    blocker.execute('BEGIN IMMEDIATE' if blocker_kind=='writer' else 'BEGIN')
    blocker.execute('SELECT COUNT(*) FROM research_shadow_prediction').fetchone()
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending=pool.submit(save,system)
            assert waiting.wait(2),'Worker did not reach its prediction write lock'
            clock.current=SIGNAL+timedelta(minutes=6)
            blocker.rollback()
            with pytest.raises(ValueError,match='Missed|future signal'):
                pending.result(timeout=3)
    finally:
        blocker.close()
    assert count(predictions)==0


@pytest.mark.parametrize('stage',['inference','post_insert'])
def test_new_prediction_is_rolled_back_if_completion_passes_deadline(system,monkeypatch,stage):
    from market.services import research_shadow as shadow
    predictions=system[3];clock=system[4]
    if stage=='inference':
        original=shadow.predict_shadow_model
        def delayed(*args,**kwargs):
            output=original(*args,**kwargs)
            clock.current=SIGNAL+timedelta(minutes=6)
            return output
        monkeypatch.setattr(shadow,'predict_shadow_model',delayed)
    else:
        def after(sql):
            if 'INSERT INTO research_shadow_prediction' in sql:
                clock.current=SIGNAL+timedelta(minutes=6)
        connection_hook(monkeypatch,predictions,after=after)
    with pytest.raises(ValueError,match='Missed|future signal'):
        save(system)
    assert count(predictions)==0


@pytest.mark.parametrize('future_control_clock',[False,True])
def test_disable_committed_during_input_read_is_never_ignored(system,monkeypatch,future_control_clock):
    registry,features,governance,predictions,clock=system;load=features.load_feature
    def disabled(*args,**kwargs):
        snapshot=load(*args,**kwargs)
        clock.current=SIGNAL+timedelta(seconds=11)
        governance.transition(registry,identity=dict(model_id='synthetic-shadow',version='v1',horizon=3),
            action='disable',expected_revision=2,request_id=uuid4().hex)
        if future_control_clock:clock.current=SIGNAL+timedelta(seconds=10)
        return snapshot
    monkeypatch.setattr(features,'load_feature',disabled)
    with pytest.raises(ValueError,match='not active|clock|future'):
        save(system)
    assert governance.history()[-1]['state']=='disabled'
    assert count(predictions)==0


def test_prediction_time_is_actual_inference_completion_not_context_start(system,monkeypatch):
    from market.services import research_shadow as shadow
    features=system[1];clock=system[4];load=features.load_feature;predict=shadow.predict_shadow_model
    def delayed_load(*args,**kwargs):
        snapshot=load(*args,**kwargs);clock.current=SIGNAL+timedelta(seconds=15)
        return snapshot
    def observed_predict(*args,**kwargs):
        assert clock.current==SIGNAL+timedelta(seconds=15)
        result=predict(*args,**kwargs);clock.current=SIGNAL+timedelta(seconds=25)
        return result
    monkeypatch.setattr(features,'load_feature',delayed_load)
    monkeypatch.setattr(shadow,'predict_shadow_model',observed_predict)
    changed,record=save(system)
    assert changed and record['prediction_at']==_utc(SIGNAL+timedelta(seconds=25))
    saved=system[3].history(as_of=clock.current)[0]
    assert saved['created_at']==record['prediction_at']


@pytest.mark.parametrize('stage',['snapshot','inference','post_insert'])
def test_backwards_clock_during_new_prediction_fails_closed(system,monkeypatch,stage):
    from market.services import research_shadow as shadow
    features=system[1];predictions=system[3];clock=system[4]
    if stage=='snapshot':
        original=features.load_feature
        def backwards(*args,**kwargs):
            value=original(*args,**kwargs);clock.current=SIGNAL+timedelta(seconds=9)
            return value
        monkeypatch.setattr(features,'load_feature',backwards)
    elif stage=='inference':
        original=shadow.predict_shadow_model
        def backwards(*args,**kwargs):
            value=original(*args,**kwargs);clock.current=SIGNAL+timedelta(seconds=9)
            return value
        monkeypatch.setattr(shadow,'predict_shadow_model',backwards)
    else:
        def backwards(sql):
            if 'INSERT INTO research_shadow_prediction' in sql:
                clock.current=SIGNAL+timedelta(seconds=9)
        connection_hook(monkeypatch,predictions,after=backwards)
    with pytest.raises(ValueError,match='clock|backwards'):
        save(system)
    assert count(predictions)==0


@pytest.mark.parametrize('journal_mode',['DELETE','WAL'])
@pytest.mark.parametrize('inference_fails',[False,True])
def test_control_writer_waits_until_prediction_commit_or_rollback(system,monkeypatch,journal_mode,inference_fails):
    from market.services import research_shadow as shadow
    registry,_,governance,predictions,_=system
    for store in (governance,predictions):
        with store._connect('rw') as connection:
            assert connection.execute('PRAGMA journal_mode='+journal_mode).fetchone()[0].upper()==journal_mode
    writer_waiting=Event();writer_finished=Event();main_thread=current_thread()
    def before(sql):
        if current_thread() is not main_thread and sql=='BEGIN IMMEDIATE':writer_waiting.set()
    connection_hook(monkeypatch,governance,before=before)
    def disable():
        governance.transition(registry,identity=dict(model_id='synthetic-shadow',version='v1',horizon=3),
            action='disable',expected_revision=2,request_id=uuid4().hex)
        writer_finished.set()  # Observe governance commit before any blocked reader.
        return count(predictions)
    original=shadow.predict_shadow_model;pending=[]
    with ThreadPoolExecutor(max_workers=1) as pool:
        def predict(*args,**kwargs):
            pending.append(pool.submit(disable))
            assert writer_waiting.wait(2),'Control writer never attempted its transaction'
            assert not writer_finished.wait(.1),'Disable committed before prediction finished'
            if inference_fails:raise ValueError('isolated inference failure')
            return original(*args,**kwargs)
        monkeypatch.setattr(shadow,'predict_shadow_model',predict)
        if inference_fails:
            with pytest.raises(ValueError,match='isolated inference failure'):save(system)
        else:
            assert save(system)[0]
        assert pending[0].result(timeout=3)==(0 if inference_fails else 1)
    assert governance.history()[-1]['state']=='disabled'


@pytest.mark.parametrize('damage',['missing','corrupt','disabled'])
def test_existing_prediction_remains_immutable_after_expiry_and_control_loss(system,monkeypatch,damage):
    from market.services import research_shadow as shadow
    registry,_,governance,predictions,clock=system
    changed,record=save(system);before=predictions.path.read_bytes();assert changed
    if damage=='missing':governance.path.unlink()
    elif damage=='disabled':
        governance.transition(registry,identity=dict(model_id='synthetic-shadow',version='v1',horizon=3),
            action='disable',expected_revision=2,request_id=uuid4().hex)
    else:
        with governance._connect('rw') as connection:
            connection.execute("UPDATE research_lifecycle_event SET event_json='{}'")
    clock.current=SIGNAL+timedelta(days=8)
    monkeypatch.setattr(shadow,'predict_shadow_model',lambda *a,**k:pytest.fail('Immutable retry ran inference'))
    assert save(system)==(False,record)
    assert predictions.path.read_bytes()==before


def test_plan_remains_read_only_and_uses_time_after_its_reads(system,monkeypatch):
    registry,features,governance,predictions,clock=system;history=governance.history
    before={store.path:store.path.read_bytes() for store in (registry,features,governance,predictions)}
    def delayed_history():
        events=history();clock.current=SIGNAL+timedelta(minutes=6)
        return events
    monkeypatch.setattr(governance,'history',delayed_history)
    with pytest.raises(ValueError,match='Missed|future signal'):
        predictions.plan(registry,features,governance,**options())
    assert all(path.read_bytes()==raw for path,raw in before.items())
