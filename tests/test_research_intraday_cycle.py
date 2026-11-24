"""M2 orchestration contracts, using no network, market DB or real fitting."""
from datetime import datetime, timezone
from io import StringIO
import json
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
import pytest

from market.services.research_intraday_cycle import run_training_cycle
from tests.test_research_intraday_training import split_plan

NOW = datetime(2025, 7, 1, tzinfo=timezone.utc)


def write_plan(tmp_path, horizon=3):
    path = tmp_path / 'reviewed.json'
    path.write_text(json.dumps(split_plan(horizon)), encoding='utf-8')
    return path


def run(root, path, *, clock=lambda: NOW, execute=False, **kwargs):
    return run_training_cycle(root, horizon=3, plan_path=path, clock=clock,
                              execute=execute, **kwargs)


def pins(root, path):
    plan = run(root, path)
    return dict(expected_plan_sha256=plan['plan_sha256'],
                expected_runtime_sha256=plan['runtime_sha256'])


def answer(mode, status, **kwargs):
    return dict(scope='TWSE2330', horizon=3, mode=mode, status=status,
                research_only=True, servable=False, predictive_edge_verified=False,
                independent_blind_oos_verified=False, requests=0, mysql_writes=0, **kwargs)


@patch('market.services.research_intraday_cycle.run_intraday_training')
def test_preview_has_no_fit_no_data_or_writes(mock, tmp_path):
    plan = write_plan(tmp_path)
    output = run(tmp_path, plan)
    assert output['status'] == 'plan_only'
    assert output['training'] is None and output['evaluation'] is None
    assert set(tmp_path.iterdir()) == {plan}
    mock.assert_not_called()


@patch('market.services.research_intraday_cycle.run_intraday_training')
def test_approval_pin_required_and_changed_plan_rejected(mock, tmp_path):
    plan = write_plan(tmp_path)
    approved = pins(tmp_path, plan)
    with pytest.raises(ValueError):
        run(tmp_path, plan, execute=True)
    with pytest.raises(ValueError):
        run(tmp_path, plan, execute=True, **dict(approved, expected_runtime_sha256='0' * 64))
    plan.write_text(plan.read_text(encoding='utf-8') + '\n', encoding='utf-8')
    with pytest.raises(ValueError):
        run(tmp_path, plan, execute=True, **approved)
    mock.assert_not_called()


@patch('market.services.research_intraday_cycle.run_intraday_training')
def test_future_cutoff_does_not_touch_training(mock, tmp_path):
    plan = write_plan(tmp_path)
    result = run(tmp_path, plan, execute=True, **pins(tmp_path, plan),
                 clock=lambda: datetime(2025, 2, 1, tzinfo=timezone.utc))
    assert result['status'] == 'waiting_training_calibration_cutoff'
    mock.assert_not_called()


@pytest.mark.parametrize('status, expected', [('blocked_data', 'blocked_training'), ('busy', 'busy')])
@patch('market.services.research_intraday_cycle.run_intraday_training')
def test_training_blocked_never_reads_evaluation(mock, status, expected, tmp_path):
    plan = write_plan(tmp_path)
    mock.return_value = answer('train', status)
    result = run(tmp_path, plan, execute=True, **pins(tmp_path, plan))
    assert result['status'] == expected
    assert result['evaluation'] is None
    assert [call.kwargs['mode'] for call in mock.call_args_list] == ['train']


@patch('market.services.research_intraday_cycle.run_intraday_training')
def test_model_can_train_before_evaluation_windows_close(mock, tmp_path):
    plan = write_plan(tmp_path)
    mock.return_value = answer('train', 'research_model_registered')
    result = run(tmp_path, plan, execute=True, **pins(tmp_path, plan),
                 clock=lambda: datetime(2025, 4, 12, tzinfo=timezone.utc))
    assert result['status'] == 'waiting_evaluation_cutoff'
    assert [call.kwargs['mode'] for call in mock.call_args_list] == ['train']


@pytest.mark.parametrize('training_status', ['research_model_registered', 'existing_immutable_research_model'])
@patch('market.services.research_intraday_cycle.run_intraday_training')
def test_closed_plan_delegates_train_then_evaluate(mock, training_status, tmp_path):
    plan = write_plan(tmp_path)
    mock.side_effect = [answer('train', training_status), answer('evaluate', 'research_evaluation_registered')]
    result = run(tmp_path, plan, execute=True, **pins(tmp_path, plan))
    assert result['status'] == 'research_cycle_complete'
    assert [call.kwargs['mode'] for call in mock.call_args_list] == ['train', 'evaluate']
    assert mock.call_args_list[0].kwargs['plan'] == mock.call_args_list[1].kwargs['plan']
    assert result['servable'] is False
    assert result['automatic_model_selection'] is False
    assert result['independent_blind_oos_verified'] is False


@patch('market.services.research_intraday_cycle.run_intraday_training')
def test_evaluation_blocked_is_not_reported_complete(mock, tmp_path):
    plan = write_plan(tmp_path)
    mock.side_effect = [answer('train', 'existing_immutable_research_model'), answer('evaluate', 'blocked_data')]
    assert run(tmp_path, plan, execute=True, **pins(tmp_path, plan))['status'] == 'blocked_evaluation'


@patch('market.services.research_intraday_cycle.run_intraday_training')
def test_rejects_nonresearch_adapter_result(mock, tmp_path):
    plan = write_plan(tmp_path)
    mock.return_value = dict(answer('train', 'research_model_registered'), servable=True)
    with pytest.raises(ValueError):
        run(tmp_path, plan, execute=True, **pins(tmp_path, plan))
    assert mock.call_count == 1


@patch('market.services.research_intraday_cycle.run_intraday_training')
def test_plan_change_between_phases_stops_evaluation(mock, tmp_path):
    plan = write_plan(tmp_path)
    approved = pins(tmp_path, plan)
    def changed(*args, **kwargs):
        plan.write_text(plan.read_text(encoding='utf-8') + '\n', encoding='utf-8')
        return answer('train', 'research_model_registered')
    mock.side_effect = changed
    with pytest.raises(ValueError):
        run(tmp_path, plan, execute=True, **approved)
    assert mock.call_count == 1


def test_management_command_default_and_wrong_horizon(tmp_path):
    plan = write_plan(tmp_path)
    out = StringIO()
    call_command('run_m2_intraday_training_cycle', root=tmp_path, horizon=3, split_plan=plan, stdout=out)
    assert json.loads(out.getvalue())['status'] == 'plan_only'
    with pytest.raises(CommandError):
        call_command('run_m2_intraday_training_cycle', root=tmp_path, horizon=5, split_plan=plan, stdout=out)
