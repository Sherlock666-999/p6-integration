from dataclasses import replace
from datetime import date,datetime,timedelta,time
from decimal import Decimal as D
import json

import pytest

from market.services.research_long_horizon import LongSample,fit_long_ridge,predict_long_ridge,evaluate_long_ridge
from market.services.research_total_return import TAIPEI


TRAIN=datetime(2020,1,1,20,tzinfo=TAIPEI)
VALIDATE=TRAIN+timedelta(days=7)
AS_OF=datetime(2026,11,20,20,tzinfo=TAIPEI)


def samples(horizon=126,sector="nonfinancial"):
    rows=[]
    for index in range(200):
        day=date(2010,1,1)+timedelta(days=30*index)
        signal=datetime.combine(day,time(20),TAIPEI)
        exit_at=signal+timedelta(days=horizon*3//2)
        momentum=(index%12)/100
        revenue=((index%7)-3)/100
        margin=0.1+(index%5)/100 if sector=="nonfinancial" else 0.0
        label=D("0.02")+D(index%12)/D("200")-D((index%7)-3)/D("1000")
        rows.append(LongSample("TWSE","2330" if sector=="nonfinancial" else "2881",sector,horizon,
            signal,signal-timedelta(hours=1),exit_at+timedelta(days=1),exit_at,
            (momentum,revenue,margin,float(sector=="financial"),0.0,float(sector=="financial")),
            label,-D("0.1")-D(index%5)/D("1000"),"a"*64,"b"*64,"isolated-cost-fixture","isolated-label-fixture"))
    return rows


@pytest.mark.parametrize("horizon",[126,252])
def test_separate_long_models_purge_unmatured_training_labels_and_reload(horizon):
    rows=samples(horizon)
    model=fit_long_ridge(rows,horizon_sessions=horizon,sector_group="nonfinancial",training_cutoff=TRAIN,validation_from=VALIDATE)
    assert model["status"]=="research_only"
    assert datetime.fromisoformat(model["training_labels_end"])<TRAIN
    assert model["nonoverlapping_time_windows"]>=3
    eligible=next(row for row in rows if row.signal_at>=VALIDATE)
    request=dict(features=eligible.features,signal_at=eligible.signal_at,feature_available_at=eligible.feature_available_at)
    first=predict_long_ridge(model,**request)
    loaded=json.loads(json.dumps(model))
    assert predict_long_ridge(loaded,**request)==first
    assert first["profit_probability"] is None
    assert first["entry_confidence"]=="待驗證"
    report=evaluate_long_ridge(loaded,rows,evaluation_as_of=AS_OF)
    assert report["evaluated_samples"]>0
    assert report["status"]=="research_only"
    assert report["servable"] is False
    with pytest.raises(ValueError,match="duplicate"):
        evaluate_long_ridge(model,[*rows,eligible],evaluation_as_of=AS_OF)


def test_future_labels_and_scaler_inputs_cannot_change_frozen_training():
    original=samples()
    changed=[replace(row,net_excess_return=D("-0.9"),features=(10.0,*row.features[1:]))
             if row.signal_at>=VALIDATE else row for row in original]
    options=dict(horizon_sessions=126,sector_group="nonfinancial",training_cutoff=TRAIN,validation_from=VALIDATE)
    first=fit_long_ridge(original,**options)
    second=fit_long_ridge(changed,**options)
    assert first==second
    late=replace(original[0],label_available_at=TRAIN+timedelta(days=1))
    revised=fit_long_ridge([late,*original[1:]],**options)
    assert revised["training_samples"]==first["training_samples"]-1
    assert revised["training_sha256"]!=first["training_sha256"]
    validation_row=next(row for row in original if row.signal_at>=VALIDATE)
    with pytest.raises(ValueError,match="nonfinite"):
        evaluate_long_ridge(first,[replace(validation_row,net_excess_return=D("1e300"))],evaluation_as_of=AS_OF)


def test_overlapping_cross_section_cannot_fake_independent_temporal_history():
    first=samples()[0]
    many=[replace(first,symbol=str(1000+index)) for index in range(200)]
    model=fit_long_ridge(many,horizon_sessions=126,sector_group="nonfinancial",training_cutoff=TRAIN,validation_from=VALIDATE)
    assert model["status"]=="blocked_data"
    assert model["nonoverlapping_time_windows"]==1
    assert "return_parameters" not in model


def test_financial_industry_cannot_reuse_manufacturing_margin_or_other_horizon():
    rows=samples(sector="financial")
    options=dict(horizon_sessions=126,sector_group="financial",training_cutoff=TRAIN,validation_from=VALIDATE)
    model=fit_long_ridge(rows,**options)
    assert model["sector_group"]=="financial"
    with pytest.raises(ValueError,match="financial sector"):
        fit_long_ridge([replace(rows[0],features=(0.1,0.1,0.2,1.0,0.0,0.0)),*rows[1:]],**options)
    no_data=fit_long_ridge(rows,horizon_sessions=252,sector_group="financial",training_cutoff=TRAIN,validation_from=VALIDATE)
    assert no_data["status"]=="blocked_data"


def test_timing_schema_and_integrity_guards():
    rows=samples()
    options=dict(horizon_sessions=126,sector_group="nonfinancial",training_cutoff=TRAIN,validation_from=VALIDATE)
    for invalid in (replace(rows[0],feature_available_at=rows[0].signal_at+timedelta(seconds=1)),
                    replace(rows[0],exit_at=rows[0].signal_at+timedelta(days=5))):
        with pytest.raises(ValueError):
            fit_long_ridge([invalid,*rows[1:]],**options)
    with pytest.raises(ValueError,match="embargo"):
        fit_long_ridge(rows,**dict(options,validation_from=TRAIN))
    with pytest.raises(ValueError,match="policy versions"):
        fit_long_ridge([replace(rows[0],cost_profile_version="other-cost-policy"),*rows[1:]],**options)
    model=fit_long_ridge(rows,**options)
    selected=next(row for row in rows if row.signal_at>=VALIDATE)
    model["return_parameters"]["intercept"]+=0.5
    with pytest.raises(ValueError,match="integrity"):
        predict_long_ridge(model,features=selected.features,signal_at=selected.signal_at,feature_available_at=selected.feature_available_at)
