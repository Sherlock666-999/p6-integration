from pathlib import Path
import sys
HOME=Path(__file__).resolve().parent
sys.path.insert(0,str(HOME.parent/'study9'))
from design import *
from validate import conditional
from scipy.special import expit
from scipy.stats import rankdata
HASH10=hashlib.sha256((HOME/'protocol.md').read_bytes()).hexdigest()
assert HASH10=='0b393f4c3aed63c8ebc10c6225004ae87352dd1a26574b425a65d5546232c79e'
def pair_fit(p,tr,te,x,y,h):
 X=x[tr];mu=X.mean(0);sd=np.maximum(X.std(0),1e-7)
 z=np.clip((X-mu)/sd,-3,3)
 q=np.array([int(p.dates[i][:4])*4+(int(p.dates[i][5:7])-1)//3 for i in tr])
 pairs=[]
 for name in np.unique(q):
    u=np.flatnonzero((q==name)&(y[tr]==1));v=np.flatnonzero((q==name)&(y[tr]==0))
    a,b=np.where(abs(tr[u,None]-tr[v][None,:])>=h)
    pairs.append(z[u[a]]-z[v[b]])
 dif=np.vstack(pairs)
 assert len(dif)>0
 beta=np.zeros(z.shape[1]);reg=.35*len(dif)
 for j in range(25):
    v=expit(dif@beta)
    delta=np.linalg.solve((dif.T*(v*(1-v)))@dif+np.eye(z.shape[1])*reg,dif.T@(v-1)+reg*beta)
    beta-=delta
    if max(abs(delta))<1.e-9:break
 eta=z@beta
 intercept=logit(y[tr].mean())
 for j in range(20):
    r=expit(eta+intercept)
    intercept-=(r-y[tr]).sum()/(r*(1-r)).sum()
 assert abs(expit(eta+intercept).mean()-y[tr].mean())<1.e-7
 return expit(np.clip((x[te]-mu)/sd,-3,3)@beta+intercept)
def extra_features(p,x):
 out=np.zeros((p.n,8))
 for i in range(21,p.n):
    if i not in p.x:continue
    a=x[i];c=p.close[i-1];vol=max(a[5],1.e-6)
    prev=p.b[i-6:i-1];recent=p.b[i-5:i]
    trend=(sum(v['Trading_Volume'] for v in recent)/sum(v['Trading_Volume'] for v in prev)-1)
    out[i]=[a[3]/vol,a[1],p.op[i-1]/p.ref[i-1]-1,a[-4],a[4]*min(0,trend),c/p.close[i-20:i].max()-1,a[-3],a[4]+1-p.market[i-1]/p.market[i-6]]
 return out
def sc(idx,y,p):
 d=scores(idx,y,p)
 pos=p>.5
 d.update(recall=pos[y==1].mean(),precision=y[pos].mean() if pos.any() else None,n=int(pos.sum()))
 d.update(accuracy=np.mean((p>.5)==y),correct=int(((p>.5)==y).sum()))
 return d
def compare(p,h,slot,monthly):
 x=np.array([p.x.get(i,[0]*len(p.x[p.n])) for i in range(p.n)])
 alt=extra_features(p,x)
 y=np.array([float(p.payout(i,h)>buy(p.op[i]))if i+h<=p.n else np.nan for i in range(p.n)])
 books={n:{} for n in ('dynamic','rank','shape')}
 records=[];inner={};calibration=[]
 years=[i for i in range(p.n) if p.dates[i]>='2024']
 for k in sorted({p.dates[i][:7 if monthly else 4]for i in years}):
    block=[i for i in years if p.dates[i].startswith(k)]
    tr=np.array([j for j in p.trainable if j+15<=min(block)])
    te=np.array([j for j in block if j in p.x and not p.div[j] and not(p.s=='5347' and p.dates[j]=='2024-10-01')])
    if not len(te):continue
    assert tr.max()+15<=te.min()
    vals=[fit(x[tr],y[tr])(x[te]),pair_fit(p,tr,te,x,y,h),pair_fit(p,tr,te,alt,y,h)]
    previous=tr[(tr>=215)&(p.div[tr]==0)]
    quarters=np.array([p.dates[i][:4]+str((int(p.dates[i][5:7])-1)//3)for i in previous])
    for quarter in sorted(set(quarters)):
        test0=previous[quarters==quarter]
        train0=tr[tr+15<=min(test0)]
        if len(train0)<200:continue
        if quarter not in inner or len(inner[quarter][0])!=len(test0):
            assert train0.max()+15<=test0.min()
            inner[quarter]=(test0,np.stack([pair_fit(p,train0,test0,A,y,h)for A in [x,alt]]))
    if inner:
        dates=np.concatenate([v[0] for v in inner.values()])
        assert max(dates)+15<=min(te) and len(set(dates))==len(dates)
        z=np.hstack([v[1]for v in inner.values()])-.5
        penalty=np.mean(z*z,axis=1)*63
        beta=np.clip((z@(y[dates]-.5)+penalty)/np.maximum(1e-12,(z*z).sum(1)+penalty),0,1)
        calibration.append([k,p.dates[max(dates)+4],len(dates),beta.tolist()])
        for j in range(2): vals[j+1]=.5+beta[j]*(vals[j+1]-.5)
    for i,*pred in zip(te,*vals):
        for name,v in zip(books,pred):
            if v>.5:books[name][i]=(None,False)
        if i+h<=p.n and p.ok[i:i+h].all():records.append((i,y[i],y[tr].mean(),*pred))
 idx,y,*v=np.array(records).T;idx=idx.astype(int)
 masks={yr:np.array([p.dates[i].startswith(yr) for i in idx])for yr in ('2024','2025','2026')}
 out=dict(calibration=calibration,hash=HASH10,n=len(y),scores=[sc(idx,y,z)for z in v],years={k:[sc(idx[m],y[m],z[m])for z in v]for k,m in masks.items()},trading={})
 dif=np.hstack([component(y,z)-component(y,v[1]) for z in v[2:]])
 out['ci']=interval(idx,dif,idx>0)
 for key,book in books.items():
    r=sim(p,idx[0],h,book)
    r.pop('nav');r.pop('history');r['stress']=sim(p,idx[0],h,book,.001)
    out['trading'][key]=r
 out['records']=records
 return out
if __name__=='__main__':
 for s in STOCKS:
    for slot in ['evening','preopen']:
        p=Panel(s,slot=='preopen');p.market=np.array([p.mkt[d]for d in p.dates])
        for h in (3,5):
            for monthly in (False,True):
                r=compare(p,h,slot,monthly)
                name=f'{s}-{slot}-{h}-{int(monthly)}'
                (HOME/('cal-'+name+'.json')).write_text(json.dumps(r,allow_nan=False,default=float))
                print(name,[round(v['auc'],4)for v in r['scores']],flush=True)
