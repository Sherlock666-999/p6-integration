"""Current-clock inference, integrity, no historical score backdating."""
from datetime import date,datetime,time,timedelta,timezone
from market.services import research_2330_entry_policy as policy
from market.services import research_2330_entry_runtime as runtime
from market.services import research_2330_entry_training as training
from market.services.research_price_store import _utc
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI


def test_slot_deadlines_and_missing_registry(tmp_path):
    signal=datetime.combine(date(2026,11,24),time(10,30),TAIPEI)
    assert runtime.slot_at(signal+timedelta(seconds=45))[0]=='10:30'
    assert runtime.slot_at(signal+timedelta(seconds=46))[0] is None
    assert runtime.slot_at(signal-timedelta(seconds=1))[0] is None
    assert runtime.slot_at(signal.replace(hour=20,minute=3))[0]=='next_session'
    out=runtime.run_current(tmp_path,versions={3:'a'*64,5:'b'*64},execute=True,clock=lambda:signal)
    assert out['status']=='blocked_models' and not list(tmp_path.iterdir())


def test_current_score_idempotent_and_uses_separate_price_target(tmp_path,monkeypatch):
    signal=datetime.combine(date(2026,11,24),time(10,30),TAIPEI)
    actual=signal+timedelta(seconds=15)
    versions={3:'a'*64,5:'b'*64}
    features=dict.fromkeys(policy.FAMILY['fused'],0.)
    evidence=dict(signal_at=_utc(signal),source_cutoff=_utc(signal-timedelta(seconds=10)),
        features_sha256=sha(features),reference_price='1000')
    payload=dict(status='ready',features=features,reference_price='1000',
        evidence=evidence,input_sha256=sha(evidence))
    def estimator(names):
        return dict(names=list(names),means=[0.]*len(names),scales=[1.]*len(names),
            logistic=[0.]*(len(names)+1),ridge=[0.]*(len(names)+1),
            baseline_probability=.5,baseline_return=0.)
    empty={str(d):dict(adequate=False,eligible=False) for d in policy.DISCOUNTS}
    artifact=dict(next_session_model=estimator(policy.FAMILY['daily']),
        intraday_models={key:estimator(names) for key,names in policy.FAMILY.items()},
        policies={slot:{key:empty for key in ('all','up','down')} for slot in policy.SLOTS})
    runs={(h,v):dict(report=artifact,artifact_sha256='c'*64,
                        created_at=_utc(signal-timedelta(days=1))) for h,v in versions.items()}
    monkeypatch.setattr(runtime,'model_runs',lambda *a:runs)
    def unexpected_intraday_input(*args):
        raise AssertionError('Evening-only run must not read intraday inputs')
    monkeypatch.setattr(runtime,'live_input',unexpected_intraday_input)
    evening_only=runtime.run_current(tmp_path,versions=versions,execute=True,
        next_session_only=True,clock=lambda:actual)
    assert evening_only['status']=='idle_outside_live_clock' and not list(tmp_path.iterdir())
    monkeypatch.setattr(runtime,'live_input',lambda *a:payload)
    monkeypatch.setattr(runtime,'context_for_horizon',lambda *a:dict(status='ready'))
    before=runtime.run_current(tmp_path,versions=versions,clock=lambda:actual)
    assert before['status']=='ready_research_scores' and not list(tmp_path.iterdir())
    first=runtime.run_current(tmp_path,versions=versions,execute=True,clock=lambda:actual)
    assert first['status']=='entry_scores_saved' and first['inserted']==2
    assert first['records'][0]['output']['immediate_entry_scores']['fused']['raw_probability']==.5
    assert first['records'][0]['output']['limit_scenario']['candidate_price'] is None
    second=runtime.run_current(tmp_path,versions=versions,execute=True,clock=lambda:actual+timedelta(seconds=1))
    assert second['inserted']==0
    assert runtime.run_current(tmp_path,versions=versions,execute=True,
        clock=lambda:signal+timedelta(minutes=1))['status']=='idle_outside_live_clock'


def test_missing_training_archives_fail_closed(tmp_path):
    result=training.run_training(tmp_path,since=date(2024,11,21),until=date(2026,11,20),
        as_of=datetime(2026,11,24,tzinfo=timezone.utc),horizon=3)
    assert result['status']=='blocked_data' and result['fit_calls']==0
    assert not list(tmp_path.iterdir())


def test_entry_day_one_and_january_rollover_block_unverified_costs(tmp_path):
    """Synthetic closure dates; no new cost review, registrations or executions."""
    from market.services import research_2330_entry_settlement as settlement
    from market.services.research_calendar import ResearchCalendarStore

    calendar = ResearchCalendarStore(tmp_path / training.CALENDAR)
    calendar.initialize()
    observed = datetime(2026, 12, 1, tzinfo=timezone.utc)
    for year, closed in [(2026, '2026-12-25'), (2027, '2027-01-01')]:
        calendar.append_calendar(dict(exchange='TWSE', year=year, closed_dates=[closed],
            source_url='https://www.twse.com.tw/synthetic-calendar', fetched_at=_utc(observed)),
            observed_at=observed)
    for slot, signal_day, horizon, entry in [('next_session', 24, 5, 28), ('next_session', 29, 3, 30),
                                              ('10:30', 28, 5, 28), ('10:30', 30, 3, 30)]:
        signal = datetime.combine(date(2026, 12, signal_day),
                                  time(20) if slot == 'next_session' else time(10, 30), TAIPEI)
        context = runtime.context_for_horizon(tmp_path, slot, signal, horizon)
        assert context['entry_date'] == date(2026, 12, entry).isoformat()
        assert context['exit_date'] == '2027-01-04'
        assert context['status'] == 'blocked_cost_window'
        record = dict(slot=slot, signal_at=_utc(signal), created_at=_utc(signal+timedelta(seconds=1)),
                      horizon=horizon, context=context)
        days, _ = settlement._schedule(calendar, record, signal)
        assert len(days) == horizon and str(days[0]) == context['entry_date']
        assert str(days[-1]) == context['exit_date']
        result = settlement.evaluate(tmp_path, record, datetime(2027, 1, 4, 20, tzinfo=TAIPEI))
        assert result['status'] == 'blocked_data' and result['immediate'] is None
        assert result['limit_scenario']['net_per_signal'] is None
    assert not (tmp_path / settlement.COST_REVIEW).exists()
    assert not (tmp_path / runtime.ARCHIVE).exists()
