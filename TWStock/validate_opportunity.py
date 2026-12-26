"""Annual walk-forward audit, no threshold sweep. Output isolated from live ledgers."""
from opportunity import evaluate,reasons
from engine import Panel,buy,digest
from sources import STOCKS,DATA
from validate import metrics
import json,numpy as np

def audit(s,pre):
    p=Panel(s,pre)
    records=[]
    for year in ('2024','2025','2026'):
        ids=[i for i,d in enumerate(p.dates) if d.startswith(year)]
        for i,r in evaluate(p,ids[0],ids[-1]+1):
            assert p.dates.index(r['3']['trained_through'])+10<i
            records.append((i,r))
    result={}
    for h in (3,5):
        rows=[];signals=[];trades=[];busy=-1;miss=0;hit=0;invalid=0
        for i,r in records:
            q=r[str(h)]
            if i+h>p.n or not p.ok[i:i+h].all():
                invalid+=1
                continue
            up=int(p.payout(i,h)>buy(p.op[i]))
            rows.append((i,q['base'],q['dynamic'],up))
            offer=not reasons(q)
            if offer:signals.append(i)
            if p.lo[i]<q['price']:
                net=p.payout(i,h)/buy(min(q['price'],p.op[i]))-1
                if offer:
                    hit+=1
                    if i>busy:
                        trades.append(net);busy=i+h-1
                elif net>0:miss+=1
        idx,orig,dyn,y=np.array(rows).T
        def scores(a):
            return dict(recall=float(np.mean(a[y==1]>=.5)),brier=float(np.mean((a-y)**2)),
                        signals=int(sum(a>=.5)),precision=float(y[a>=.5].mean()) if any(a>=.5) else None)
        diff=(dyn-y)**2-(orig-y)**2
        dates=idx.astype(int)
        years=[p.dates[i][:4]for i in dates]
        annual=[float(diff[np.array(years)==yr].mean())for yr in sorted(set(years))]
        n=dates[-1]-dates[0]+1
        daily=np.zeros((n,2));daily[dates-dates[0]]=np.c_[diff,np.ones(len(diff))]
        c=np.vstack([np.zeros(2),daily.cumsum(0)])
        rng=np.random.default_rng(2330);z=np.zeros((10000,2))
        for j in range(0,n,20):
            left=rng.integers(0,n-19,size=len(z));z+=c[left+min(20,n-j)]-c[left]
        ci=np.quantile(z[:,0]/z[:,1],[.025/16,1-.025/16])
        result[str(h)]=dict(days=len(rows),excluded=invalid,base=scores(orig),dynamic=scores(dyn),
            yearly_delta=annual,ci=ci.tolist(),stable=bool(max(annual)<0 and ci[1]<0 and scores(dyn)['recall']>scores(orig)['recall']),
            signals=len(signals),hit=hit,miss=miss,wait=float(np.mean(np.diff(signals)))if len(signals)>1 else None,
            trades=len(trades),win=float(np.mean(np.array(trades)>0))if trades else None,
            ev=float(np.mean(trades))if trades else None)
        print(s,pre,h,len(rows),round(scores(dyn)['recall'],3),round(diff.mean(),5),len(signals),len(trades),miss,result[str(h)]['stable'],flush=True)
    return result

if __name__=='__main__':
    for s in STOCKS:
        for k in ('evening','preopen'):
            data=audit(s,k=='preopen')
            (DATA/'opportunity'/(s+'-'+k+'.json')).write_text(json.dumps(data,allow_nan=False))
