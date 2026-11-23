from datetime import date,timedelta
from decimal import Decimal
import pytest
from market.services.daily_forecast_research import ForecastSample,_fit_logistic,_fit_ridge,_standardizer
from market.services.research_bounded_comparison import fold_membership,paired_intervals


def rows():
    days=[date(2022,1,3)+timedelta(days=i) for i in range(240)]
    result=[]
    for i,d in enumerate(days[:-5]):
        s=ForecastSample('isolated',d,days[i+1],days[i+3],tuple(float((i+j)%7)/100 for j in range(7)),
            Decimal('.01') if i%2 else Decimal('-.02'),Decimal('.02'),Decimal('-.03'))
        result.append(dict(signal_date=d,exit_date=s.exit_date,sample=s))
    return result,days


def test_defaults_exactly_match_explicit_original_penalties():
    records,_=rows();train=[r['sample'] for r in records[:120]];means,scales=_standardizer(train)
    assert _fit_logistic(train,means,scales)==_fit_logistic(train,means,scales,penalty=.5)
    assert _fit_ridge(train,means,scales,'net_return')==_fit_ridge(train,means,scales,'net_return',penalty=1)
    for penalty in (-1,True,float('nan')):
        with pytest.raises(ValueError):_fit_logistic(train,means,scales,penalty=penalty)


def test_explicit_label_end_purge_and_embargo():
    records,days=rows();train,test,cutoff=fold_membership(records,days,test_from=days[150],test_until=days[200])
    assert cutoff==days[145]
    assert all(r['exit_date']<cutoff for r in train)
    assert all(r['exit_date']<=days[200] for r in test)


def test_paired_bootstrap_zero_change_and_mismatched_dates():
    rows=[dict(date=str(i),probability=.4,win=i%2) for i in range(30)]
    result=paired_intervals([(rows,rows)])
    assert all(r['delta_challenger_minus_control']==0 and r['block95']==[0,0] for r in result.values())
    with pytest.raises(ValueError):paired_intervals([(rows,rows[::-1])])
