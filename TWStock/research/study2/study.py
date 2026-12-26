from pathlib import Path
import sys,json,datetime as dt,hashlib,collections
import numpy as np
OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]
sys.path[:0]=[str(ROOT),str(ROOT.parent/'work')]
from engine import Panel,buy,sell,digest
from sources import DATA,now,STOCKS
from validate import metrics,simulate
from npa_historical_multisource import Archive,npa,TW
from run_npa_information_v3 import fit_offset,sigmoid,logit
from types import SimpleNamespace
from bisect import bisect_left
from collections import Counter
EP=ROOT.parents[1]/'p6-integration/work/npa-historical-bootstrap/normalized-events-v2.json'
EVENTS=json.loads(EP.read_bytes())['events']
HASH=hashlib.sha256((OUT/'protocol.md').read_bytes()).hexdigest()
assert HASH=='7aaab290ea0c0204b590586d0a7259887fd2b81debf78d5c18b42a69d5e651ee'
def save(filename,items):
 (OUT/filename).write_text(json.dumps(items,ensure_ascii=False,default=float,allow_nan=False),encoding='utf8')
def folds(p):
 for year in range(2024,2027):
    a,b=[bisect_left(p.dates,str(k)+'-01-01') for k in (year,year+1)]
    yield a,b
def load(s):
 p=Panel(s,True)
 p.market=np.array([p.mkt[d] for d in p.dates])
 p.adj=np.ones(p.n)
 good=np.flatnonzero(p.ok[1:]&p.ok[:-1])+1
 p.adj[good]=(p.close[good]+p.div[good])/p.close[good-1]
 p.adj=p.adj.cumprod()
 return p
def extra(p,i):
 # Only closed sessions up through yesterday.
 c,m=p.adj[i-61:i],p.market[i-61:i]
 rel=c[-1]/c[-21]-m[-1]/m[-21]
 downside=np.sqrt(np.mean(np.minimum(np.diff(c)/c[:-1],0)**2))
 return [rel,c[-1]/c[0]-1,m[-1]/m[-21]-1,m[-1]/m[0]-1,downside,c[-1]/c.max()-1]
def direct(train,test,y,h):
 x=np.array(train)
 scale=np.maximum(1e-8,x.std(0))
 z=np.clip((x-x.mean(0))/scale,-3,3)
 t=np.clip((np.array(test)-x.mean(0))/scale,-3,3)
 u=z-z.mean(0)
 v=np.clip(y,y.mean()-3*y.std(),y.mean()+3*y.std())
 coef=np.linalg.solve(u.T@u+np.eye(u.shape[1])*.35*len(u),u.T@(v-v.mean()))
 margin=v.std()*np.sqrt(h/len(v))
 return v.mean()+(t-z.mean(0))@coef-margin
def sim(p,a,h,orders,stress=0):
 # an order is (limit or None for open, intraday boolean)
 cash=1e7; nav=[cash]; hist=[];offers=0;held=None;exceptions=[];suspensions=[];marks=[]
 for i in range(a,p.n):
    day=p.dates[i]
    if held is None and i in orders:
        lim,intra=orders[i]; offers+=1
        if intra:
            px=lim if i in p.after and p.after[i]<lim else None
        elif p.op[i]>0 and p.lo[i]>0:
            px=p.op[i] if lim is None else min(lim,p.op[i]) if p.lo[i]<lim else None
        else: px=None
        if px:
            entry=buy(px)
            assert entry<cash
            cash-=entry; held=i; dividends=0
    if held is not None:
        if not p.ok[i]:
            if p.s=='5347' and day=='2024-06-05' and p.close[i]==0:
                suspensions.append(day) # TPEx 11302014061 and 11302014131
            else:exceptions.append(day)
        if i>held:
            dividends+=1000*p.div[i];cash+=1000*p.div[i]
        if p.close[i]>0: mark=p.close[i]
        if i>=held+h-1 and p.close[i]>0:
            amount=sell(p.close[i])-entry*stress
            cash+=amount
            hist.append((p.dates[held],day,(amount+dividends)/entry-1))
            held=None
    nav.append(cash+(0 if held is None else mark*1000))
    marks.append((day,nav[-1]))
 m=metrics(nav,p.market[a:]/p.market[a-1:-1]-1,[v[-1] for v in hist],offers)
 m.update(pending=p.dates[held] if held is not None else None,unresolved=exceptions,suspensions=suspensions,
   annual_ev={y:np.mean(v) if (v:=[e for d,_,e in hist if d.startswith(y)]) else None for y in ['2024','2025','2026']},
   after_top5=np.mean(sorted(e for d,_,e in hist)[:-5]) if len(hist)>5 else None)
 if exceptions:m['passes']=False
 if not stress: m.update(history=hist,nav=marks)
 return m
def compare(p,start,orders,h):
 result={}
 for name,book in orders.items():
    m=sim(p,start,h,book)
    m['stress']=sim(p,start,h,book,.001)
    result[name]=m
    print(p.s,h,name,m['trades'],*[round(m[k],4) if m[k]!=None else '-' for k in ['sharpe','sortino','calmar','pf','mdd','ev','alpha']],m['unresolved'],flush=True)
 return result
def daily(p):
 base=Panel(p.s)
 raw={}; trained=[]; by_h={h:{k:{} for k in ['CORE','open','direct','trend']} for h in [3,5]}
 start=next(folds(p))[0]
 for a,b in folds(p):
    predict,model=base.fit(a)
    ids=[i for i in p.trainable if i>=61 and i+5<=a-10 and not p.div[i]]
    val=[i for i in range(a,b) if i in p.x and not p.div[i]]
    assert max(ids)+5<=a-10
    trained.append([p.dates[a],p.dates[max(ids)+4],len(ids),digest(model)])
    for i in val:raw[i]=predict(i)[0]
    X=lambda rows:[p.x[i]+extra(p,i) for i in rows]
    for h,book in by_h.items():
        y=np.array([p.payout(i,h)/buy(p.op[i])-1 for i in ids])
        for i,score in zip(val,direct(X(ids),X(val),y,h)):
            if raw[i][str(h)]['mean']>0:book['CORE'][i]=(raw[i]['price'],False)
            book['open'][i]=(None,False)
            if score>0:book['direct'][i]=(None,False)
            f=extra(p,i)
            if min(f[0]+f[2],f[1],f[2],f[3])>0:book['trend'][i]=(None,False)
 old=json.loads((DATA/(p.s+'-audit.json')).read_bytes())
 res={}
 for h,book in by_h.items():
    prior=simulate(base,raw,start,p.n,h,'positive')
    saved=old['policies']['positive'][str(h)]
    assert prior['trades']==saved['trades'] and abs(prior['mdd']-saved['mdd'])<1e-9
    res[h]=compare(p,start,book,h)
    res[h]['original']=prior
 save(p.s+'daily.json',dict(hash=HASH,trained=trained,policy=res))
if __name__=='__main__':
 for s in STOCKS:daily(load(s))
