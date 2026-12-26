from study import *
from functools import lru_cache
def signals(p,slot,delay):
 # verify the source envelope using the archived issuer; transfer only BLS and Fed public macro values
 src=[e for e in EVENTS if p.s=='2330' or e['source_key'] in ('alfred-PAYEMS','alfred-CPIAUCSL','fed-fomc-target')]
 ar=Archive(src,[dt.date.fromisoformat(d) for d in p.dates])
 when=lambda i:p.dates[i-1]+'T20:00:00+08:00' if slot=='evening' else p.dates[i]+'T08:45:00+08:00'
 ids=range(1,p.n)
 observed=ar.observe([SimpleNamespace(slot=when(i)) for i in ids],slot,delay=delay,kind='numeric')
 xx=np.zeros((p.n,4 if p.s=='2330' else 3)); stories=[()]*p.n
 for i,r in zip(ids,observed):
    if p.s!='2330': assert r.signal.macro[3]==0
    xx[i]=r.signal.macro[:xx.shape[1]]
    stories[i]=r.signal.macro_stories
 return xx,stories
def count(ids,stories):
 return len(ids),sum(bool(stories[i]) for i in ids),len({s for i in ids for s in stories[i]})
def component(y,u):
 return np.stack([(u-y)**2,-y*np.log(u)-(1-y)*np.log(1-u)],axis=-1)
@lru_cache(maxsize=8)
def starts(n):
 return np.random.default_rng(2330).integers(0,n-19,(10000,(n+19)//20))
def bootstrap(first,last,idx,x,valid):
 n=last-first+1
 arr=np.zeros((n,x.shape[1]+1))
 arr[idx[valid]-first,:-1]=x[valid]
 arr[idx[valid]-first,-1]=1
 c=np.vstack([np.zeros(arr.shape[1]),arr.cumsum(0)])
 ix=starts(n);lengths=np.minimum(20,n-np.arange(ix.shape[1])*20)
 total=np.zeros((len(ix),arr.shape[1]))
 for j,h in enumerate(lengths):total+=c[ix[:,j]+h]-c[ix[:,j]]
 assert total[:,-1].min()>0
 return np.quantile(total[:,:-1]/total[:,[-1]],[.025/256,.025,.975,1-.025/256],axis=0).T
def evaluate(p,slot,h,sigs):
 xx,stories=sigs[0]
 rec=[];train=[];tests=[]; extra={}
 for a,b in folds(p):
    ids=[i for i in p.trainable if i+5<=a-10]
    trainids=[i for i in ids if p.dates[i]>='2023-04-01' and not p.div[i]]
    active=[i for i in trainids if stories[i]]
    y=lambda i:int(p.payout(i,h)>buy(p.op[i]))
    info=count(trainids,stories)
    t=dict(year=p.dates[a][:4],counts=info,end=p.dates[max(ids)+4])
    train.append(t)
    if min(np.subtract(info,[60,20,12]))<0 or len(set(map(y,active)))<2:continue
    base=np.mean([y(i) for i in ids])
    rows=[SimpleNamespace(outcome=y(i),session=p.dates[i]) for i in active]
    core=np.full(len(rows),base)
    beta=fit_offset(rows,core,xx[active])
    bias=fit_offset(rows,core,np.ones((len(rows),1)))[0]
    t.update(base=base,beta=beta.tolist(),bias=bias)
    forbidden={s for i in active for s in stories[i]}
    for i in range(a,b):
        if p.dates[i]>'2026-10-31' or i not in p.x or p.div[i]:continue
        if set(stories[i])&forbidden:raise ValueError('train-test story leak')
        def correct(x):
            return float(sigmoid(logit(base)+x@beta)) if np.any(x) else base
        forecast=[base,float(sigmoid(logit(base)+bias)) if stories[i] else base,correct(xx[i])]
        if not stories[i]:assert forecast==[base]*3
        # Don't score before the original holding label has fully matured.
        if i+h>p.n or not p.ok[i:i+h].all():continue
        tests.append(i);rec.append([y(i)]+forecast)
        for delay in [5,15,30]:
            v,st=sigs[delay];assert not forbidden.intersection(st[i])
            extra.setdefault('delay'+str(delay),[]).append(correct(v[i]))
        for j,key in enumerate(list(npa.STRUCTURED_RELEASE_SCALES)[:len(beta)]):
            vec=xx[i].copy(); vec[j]=0
            extra.setdefault('exclude_'+key,[]).append(correct(vec))
 if not tests:return dict(folds=train,ready=False)
 idx=np.array(tests)
 mat=np.array(rec); y=mat[:,0]
 act=np.array([bool(stories[i]) for i in idx])
 losses=[component(y,u) for u in mat[:,1:].T]
 dif=np.hstack([losses[2]-losses[k] for k in [0,1]])
 report=dict(counts=count(idx,stories),folds=train,first=p.dates[idx[0]],last=p.dates[idx[-1]],
             predictions=[[p.dates[i],stories[i],r] for i,r in zip(idx,rec)])
 report['ready']=bool(min(np.subtract(report['counts'],[30,10,6]))>=0 and len(set(y[act]))==2)
 for tag,mask in [('all',np.ones(len(idx),bool)),('active',act)]:
    report[tag]=dict(scores=[v[mask].mean(0).tolist() for v in losses],delta=dif[mask].mean(0).tolist(),
      ci=bootstrap(idx[0],idx[-1],idx,dif,mask).tolist(),
      segments={k:dif[m].mean(0).tolist() for k in ['2024','2025','2026'] if (m:=mask&np.array([p.dates[i].startswith(k) for i in idx])).any()})
 report['sensitivity']={k:(component(y,np.array(v))-losses[0]).mean(0).tolist() for k,v in extra.items()}
 story_set={k for i in idx for k in stories[i]}
 report['drop_one_worst']=np.max([dif[np.array([k not in stories[i] for i in idx])].mean(0) for k in story_set],axis=0).tolist()
 report['upper_ok']=bool(report['ready'] and all(np.max(np.array(report[k]['ci'])[:,-1])<0 for k in ['all','active']))
 print(p.s,slot,h,report['counts'],report['first'],[round(z,7) for z in report['all']['delta']],report['upper_ok'],flush=True)
 return report
if __name__=='__main__':
 for s in STOCKS:
    p=load(s);res={}
    for slot in ['evening','preopen']:
        sigs={d:signals(p,slot,d) for d in [0,5,15,30]}
        for h in [3,5]:res[slot+str(h)]=evaluate(p,slot,h,sigs)
    save(s+'news.json',res)
