"""Probability input contracts and retained-report routing; no estimator fitting."""
import math
import pytest
from django.test import Client,override_settings
from market.services.research_probability import probability_output
from market.services.research_2330_results import historical_experiment


def test_raw_logit_sigmoid_once_and_predict_proba_direct():
    assert probability_output(0,input_kind='logit')['probability']==.5
    output=probability_output(.2,input_kind='probability')
    assert output['raw_probability']==output['probability']==.2
    assert output['calibrated_probability'] is None
    assert output['servable'] is False


def test_legacy_negative_platt_is_explicit_not_silently_reversed():
    result=probability_output(2,input_kind='logit',method='platt',platt=[-.75,-.05])
    assert math.isclose(result['probability'],1/(1+math.exp(.85)))
    assert result['raw_probability']>.8


@pytest.mark.parametrize('kwargs',[dict(value=float('nan'),input_kind='logit'),dict(value=True,input_kind='logit'),
    dict(value=.01,input_kind='ridge_return'),dict(value=1.01,input_kind='probability'),
    dict(value=.2,input_kind='probability',method='platt',platt=[0,1]),
    dict(value=1,input_kind='logit',method='platt',platt=[0,float('inf')])])
def test_invalid_input_is_rejected(kwargs):
    with pytest.raises(ValueError):probability_output(**kwargs)


def test_candidate_route_readonly_pending_and_invalid_mapping(tmp_path):
    from market.middleware import _requests
    _requests.clear()
    with override_settings(V3_RESEARCH_ROOT=tmp_path):
        client=Client()
        response=client.get('/api/v3/experiments/2330/?probability_method=raw_probability')
        assert response.status_code==200 and response.json()['status']=='pending'
        assert client.get('/api/v3/experiments/2330/?probability_method=other').status_code==400
    assert not list(tmp_path.iterdir())
    _requests.clear()
