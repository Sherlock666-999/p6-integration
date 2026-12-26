from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'study3'))
from issuer import *
from news import bootstrap,component
HASH=hashlib.sha256((HERE/'protocol.md').read_bytes()).hexdigest()
assert HASH=='bfee02dd05ba15359f6653ff768587e04914557f9736576cf2f93c1c6d58f138'
def balance(p):
 data=json.loads((HERE.parent/'study4'/(p.s+'-margin')).read_bytes())['data']
 series={r['date']:np.array([r[k+'TodayBalance'] for k in ['MarginPurchase','ShortSale']],float) for r in data if r['stock_id']==p.s}
 assert len(series)==len(data)
 z={}
 for i in range(7,p.n):
    d0,d1=p.dates[i-7],p.dates[i-2]
    if d0 not in series or d1 not in series or not p.ok[i-7:i-1].all():continue
    vol=sum(v['Trading_Volume'] for v in p.b[i-6:i-1])/1000
    z[i]=np.r_[series[d1],series[d1]-series[d0]]/vol
 return z
def rights(p):
 if p.s=='5347':
    i=p.dates.index('2024-10-01')
    assert not p.ok[i] and p.div[i]==0 and p.close[i]==105 and p.ref[i]==103.5
    assert p.op[i]==102 and p.b[i]['Trading_Volume']==7550725
    # No subscription. Keep ex-right date out of entry/feature construction.
    p.ok[i]=True
 return p
def train_set(p,lev):
 books={h:{'direct':{},'pressure':{},'residual':{}}for h in (3,5)}
 first=None;windows=[]
 for yr in range(2017,2027):
    a,b=[bisect_left(p.dates,str(y))for y in (yr,yr+1)]
    potential=[i for i in p.trainable if i>=61 and not p.div[i] and i in lev and p.dates[i]!='2024-10-01'] if p.s=='5347' else [i for i in p.trainable if i>=61 and not p.div[i] and i in lev]
    if len(potential)<400:continue
    a=max(a,potential[399]+15)
    if a>=b: continue
    ids=[i for i in potential if i+15<=a]
    if len(ids)<400:continue
    if first==None:first=a
    test=[i for i in range(a,b)if i in p.x and not p.div[i] and i in lev and not (p.s=='5347' and p.dates[i]=='2024-10-01')]
    if not test:continue
    assert max(ids)+5<=min(test)-10
    windows.append((p.dates[max(ids)+4],p.dates[test[0]],len(ids),len(test)))
    for h in (3,5):
        y=np.array([p.payout(i,h)/buy(p.op[i])-1 for i in ids])
        for method in books[h]:
            x=lambda rows:[p.x[i]+extra(p,i)+(lev[i].tolist() if method=='pressure' else [])for i in rows]
            target=y
            if method=='residual':
                def row(i):
                    f=p.x[i];sigma=max(1.e-7,f[5]);g=extra(p,i)
                    return [f[3]/sigma,f[-3]/sigma,g[0],g[2],f[-4],lev[i][2],lev[i][3]]
                x=lambda rows:[row(i) for i in rows]
                target=y/np.maximum([p.x[i][5] for i in ids],1.e-7)
            for i,v in zip(test,direct(x(ids),x(test),target,h)):
                if v>0:books[h][method][i]=(None,False)
 res={}
 for h in books:
    res[h]=compare(p,first,books[h],h)
    for r in res[h].values():
        assert all(u[1]<v[0]for u,v in zip(r['history'],r['history'][1:]))
        r['years']={yr:np.mean(z)for yr in sorted(set(a[:4]for a,b,v in r['history']))if(z:=[v for a,b,v in r['history']if a.startswith(yr)])}
 return dict(training=windows,policy=res)
def news_test(p,slot,h,lev,sigs):
 mat,stories=sigs[0]
 records=[];training=[]
 for a,b in folds(p):
    fit=[i for i in p.trainable if i+5<=a-10]
    tr=[i for i in fit if p.dates[i]>='2023-04-01' and not p.div[i]and i in lev]
    act=[i for i in tr if stories[i]]
    excluded={s for i in act for s in stories[i]}
    y=lambda i:int(p.payout(i,h)>buy(p.op[i]))
    if len(tr)<60 or len(act)<20 or len(excluded)<12 or len(set(map(y,act)))<2:continue
    assert max(fit)+5<=a-10
    base=np.mean([y(i)for i in fit])
    rows=[SimpleNamespace(session=p.dates[i],outcome=y(i))for i in act]
    flow=lambda i:extra(p,i)[0]
    v=np.array(list(map(flow,tr)))
    z=lambda i:np.clip((flow(i)-v.mean())/max(1e-9,v.std()),-2,2)
    design=lambda i,M:np.r_[M[i],M[i]*z(i)]
    coef=[fit_offset(rows,np.full(len(rows),base),features)for features in [np.ones((len(rows),1)),mat[act],np.array([design(i,mat)for i in act])]]
    training.append(dict(year=p.dates[a][:4],n=len(tr),active=len(act),events=len(excluded),end=p.dates[max(fit)+4],coef=[r.tolist()for r in coef]))
    def pred(beta,x):return float(sigmoid(logit(base)+x@beta))
    for i in range(a,b):
        if i not in lev or i not in p.x or p.div[i] or p.dates[i]>'2026-10-31':continue
        assert all(not excluded.intersection(st[i]) for M,st in sigs.values())
        values=[base,pred(coef[0],np.ones(1))if stories[i]else base,pred(coef[1],mat[i])]
        for M,st in sigs.values():
            values.append(pred(coef[2],design(i,M)) if st[i] else base)
        if not stories[i]:assert np.allclose(values[:4],base)
        if p.ok[i:i+h].all():records.append((i,y(i),*values))
 T=np.array(records);idx=T[:,0].astype(int);truth=T[:,1];active=np.array([bool(stories[i])for i in idx]);n_story=len({s for i in idx for s in stories[i]})
 loss=[component(truth,v) for v in T[:,2:].T]
 diff=np.hstack([loss[3]-prior for prior in loss[:3]])
 result=dict(training=training,mature=len(idx),dates=int(sum(active)),stories=n_story)
 ready=len(idx)>=30 and sum(active)>=10 and n_story>=6 and len(set(truth[active]))==2
 for k,mask in [('all',np.ones(len(idx),bool)),('active',active)]:
    ci=bootstrap(idx[0],idx[-1],idx,diff,mask)
    result[k]=dict(delta=diff[mask].mean(0).tolist(),ci=ci.tolist(),loss=[v[mask].mean(0).tolist()for v in loss],by_year={yr:diff[test].mean(0).tolist() for yr in ['2024','2025','2026'] if (test:=mask&np.array([p.dates[i].startswith(yr)for i in idx])).any()})
    ready=ready and ci[:,-1].max()<0
 result['primary']=bool(ready)
 print(p.s,slot,h,len(idx),sum(active),n_story,round(result['all']['delta'][4],7),result['primary'],flush=True)
 return result
if __name__=='__main__':
 for s in STOCKS:
    p=rights(panel(s))
    r=train_set(p,balance(p))
    stock=load(s);lev=balance(stock);levels={}
    for slot in ['evening','preopen']:
        sigs={d:(revenue if s=='2303'else signals)(stock,slot,d)for d in (0,5,15,30)}
        for h in (3,5):levels[slot+str(h)]=news_test(stock,slot,h,lev,sigs)
    (HERE/(s+'-comparison.json')).write_text(json.dumps(dict(hash=HASH,news=levels,**r),default=float,allow_nan=False))
