from datetime import datetime,time,timedelta
from market.services.research_historical_minute_cycle import slot_at,run_cycle
from market.services.research_total_return import TAIPEI


def test_fixed_live_window_and_after_close_only():
    day=(datetime.now(TAIPEI)-timedelta(days=1)).date()
    signal=datetime.combine(day,time(10,30),TAIPEI)
    assert slot_at(signal-timedelta(seconds=40))==('pre_signal',signal)
    assert slot_at(signal+timedelta(seconds=10))==('score_only',signal)
    assert slot_at(signal+timedelta(minutes=1))==('idle',None)
    assert slot_at(datetime.combine(day,time(15),TAIPEI))==('close',None)
    assert slot_at(datetime.combine(day,time(8,45),TAIPEI))==('warmup',None)


def test_no_calendar_or_idle_never_fetches_or_writes(tmp_path):
    day=(datetime.now(TAIPEI)-timedelta(days=1)).date()
    versions={3:'a'*64,5:'b'*64}
    def forbidden(*args):
        raise AssertionError('Unexpected network call')
    args=dict(versions=versions,permission_file=tmp_path/'private.json',execute=True,collector=forbidden)
    idle=run_cycle(tmp_path,clock=lambda:datetime.combine(day,time(10,40),TAIPEI),**args)
    assert idle['status']=='idle_outside_live_clock'
    blocked=run_cycle(tmp_path,clock=lambda:datetime.combine(day,time(10,29,20),TAIPEI),**args)
    assert blocked['status']=='blocked_calendar'
    assert not list(tmp_path.iterdir())


def test_single_m1_task_rejects_other_slots_before_using_network(tmp_path):
    day=(datetime.now(TAIPEI)-timedelta(days=1)).date()
    def forbidden(*args):
        raise AssertionError('Unexpected source call')
    for clock in (time(8,45),time(11,29,20),time(12,30),time(13,32),time(20)):
        result=run_cycle(tmp_path,versions={3:'a'*64,5:'b'*64},permission_file=tmp_path/'private.json',
            execute=True,clock=lambda:datetime.combine(day,clock,TAIPEI),collector=forbidden,single_m1_slot=True)
        assert result['status']=='idle_outside_m1_clock' and result['requests']==0
