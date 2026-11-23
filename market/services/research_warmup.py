"""Versioned finite-history indicators; never a forecast or PIT certification."""
from decimal import Decimal,localcontext

VERSION='warmup-sma200-wilder14-sma-seeded-macd12-26-9-v1'


def indicators(closes):
    values=list(closes)
    if any(type(v) is not Decimal or not v.is_finite() or v<=0 for v in values):
        raise ValueError('Positive Decimal closes required')
    with localcontext() as context:
        context.prec=34
        ma=sum(values[-200:])/200 if len(values)>=200 else None
        rsi=None
        if len(values)>=15:
            changes=[b-a for a,b in zip(values,values[1:])]
            gain=sum(max(v,Decimal(0)) for v in changes[:14])/14
            loss=sum(max(-v,Decimal(0)) for v in changes[:14])/14
            for delta in changes[14:]:
                gain=(gain*13+max(delta,Decimal(0)))/14
                loss=(loss*13+max(-delta,Decimal(0)))/14
            # Explicit flat-series convention: neutral, not guaranteed upward.
            rsi=(Decimal(50) if gain==loss==0 else Decimal(100) if loss==0
                 else Decimal(100)-Decimal(100)/(1+gain/loss))
        def ema(period):
            result=[None]*len(values)
            if len(values)<period:return result
            result[period-1]=sum(values[:period])/period
            alpha=Decimal(2)/(period+1)
            for i in range(period,len(values)):
                result[i]=result[i-1]+alpha*(values[i]-result[i-1])
            return result
        fast,slow=ema(12),ema(26)
        diffs=[a-b for a,b in zip(fast,slow) if a is not None and b is not None]
        signal=None
        if len(diffs)>=9:
            signal=sum(diffs[:9])/9
            for value in diffs[9:]:signal+=(value-signal)/5
        diff=diffs[-1] if diffs else None
        return dict(version=VERSION,observations=len(values),ma200=ma,rsi14=rsi,
                    macd=diff,macd_signal=signal,
                    macd_histogram=diff-signal if signal is not None else None)
