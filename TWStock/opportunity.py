"""Research overlays. No order submission or changes to published forecasts."""
import numpy as np
from engine import grid, ceil_tick, floor_tick, buy
from validate import conditional


def evaluate(p, cut, stop, band=None):
    ids = np.array([i for i in p.trainable if i+15 <= cut])
    if len(ids)<200:
        raise ValueError("insufficient training")
    probs = conditional(p,cut,stop)
    x = np.array([p.x[i] for i in ids])
    mu,sd=x.mean(0),np.maximum(1e-7,x.std(0))
    z=np.clip((x-mu)/sd,-3,3)
    ref,low,op=p.ref[ids],p.lo[ids],p.op[ids]
    floor=np.array([ceil_tick(a*.9) for a in ref])
    payout={h:np.array([p.payout(i,h) for i in ids]) for h in (3,5)}
    for i in probs:
        if i < p.n and p.div[i]:
            continue
        lower,anchor,_=band or (p.ref[i]*.9,p.ref[i],None)
        prices=grid(anchor,lower)
        mapped=np.maximum(floor,floor_tick(prices[:,None]/anchor*ref))
        kernel=np.exp(-np.mean((z-np.clip((np.array(p.x[i])-mu)/sd,-3,3))**2,axis=1))
        w=(low<mapped)*(.5/len(ids)+.5*kernel/kernel.sum())
        hit=w.sum(1)
        eligible=np.flatnonzero((hit>=.25)&(hit**2>=60*(w*w).sum(1)))
        if not len(eligible):
            continue
        cost=buy(np.minimum(mapped,op))
        out={}
        for h,cash in payout.items():
            net=cash/cost-1
            ev=(w*net).sum(1)
            k=max(eligible,key=lambda j:(ev[j],hit[j],-prices[j]))
            out[str(h)]=dict(dynamic=probs[i][str(h)],base=float(np.mean(cash>buy(op))),
                price=float(prices[k]),penetration=float(hit[k]),mean=float(ev[k]/hit[k]),
                win_probability=float(w[k]@(net[k]>0)/hit[k]),ev=float(ev[k]),
                samples=int(np.count_nonzero(w[k])),trained_through=p.dates[ids[-1]+4])
        yield i,out


def reasons(q):
    checks=[(q["win_probability"]>.5,"穿價後獲利機率未超過 50%"),
            (q["ev"]>0,"扣費後每次掛單期望值未轉正"),
            (q["penetration"]>=.25,"穿價率不足 25%"),
            (q["samples"]>=60,"歷史樣本不足 60 筆")]
    return [reason for passed,reason in checks if not passed]
