from decimal import Decimal
import pytest
from market.services.research_warmup import indicators


def test_exact_warmup_boundaries_and_independent_trend_answers():
    assert indicators([Decimal(1)]*199)['ma200'] is None
    result=indicators([Decimal(i) for i in range(1,245)])
    assert result['ma200']==Decimal('144.5') # mean45..244
    assert result['rsi14']==100
    assert abs(result['macd']-Decimal(7))<Decimal('0.000001')
    assert abs(result['macd_signal']-Decimal(7))<Decimal('0.000001')
    assert indicators([Decimal(10)]*14)['rsi14'] is None
    assert indicators([Decimal(10)]*33)['macd_signal'] is None
    assert indicators([Decimal(10)]*34)['macd_signal']==0
    assert indicators([Decimal(10)]*244)['rsi14']==50
    assert indicators([Decimal(i) for i in range(244,0,-1)])['rsi14']==0


def test_non_decimal_and_nonpositive_are_not_coerced():
    for value in (1.2,True,Decimal(0),Decimal('NaN')):
        with pytest.raises(ValueError):indicators([value])
