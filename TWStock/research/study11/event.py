from pathlib import Path
import sys,datetime as date
P=Path(__file__).resolve().parent
sys.path.insert(0,str(P.parent/'study10'))
from rank import *
HERE=P.parent/'study4'
def balance(p):
 data=json.loads((HERE/(p.s+'-margin')).read_bytes())['data']
 series={r['date']:np.array([r[k+'TodayBalance'] for k in ['MarginPurchase','ShortSale']],float) for r in data if r['stock_id']==p.s}
 assert len(series)==len(data)
 z={}
 for i in range(7,p.n):
    d0,d1=p.dates[i-7],p.dates[i-2]
    if d0 not in series or d1 not in series or not p.ok[i-7:i-1].all():continue
    vol=sum(v['Trading_Volume'] for v in p.b[i-6:i-1])/1000
    z[i]=np.r_[series[d1],series[d1]-series[d0]]/vol
 return z

import csv
def inputs(s,slot):
 p=Panel(s,slot=='preopen');p.market=np.array([p.mkt[d] for d in p.dates])
 z=balance(p);x=np.array([p.x.get(i,[np.nan]*16) for i in range(p.n)])
 assert x.shape[1]==16
 macro,_=signals(p,slot,0)
 news=np.zeros((p.n,2))
 data=json.loads((P/(s+'-monthly')).read_bytes())['data']
 rev={(r['revenue_year'],r['revenue_month']):r['revenue'] for r in data}
 assert len(rev)==len(data)
 n=[0,0]
 for r in data:
    t=r['create_time'];v=rev.get((r['revenue_year']-1,r['revenue_month']))
    if not t or not v or t<r['date'] or t>p.dates[-1]:continue
    d=date.date.fromisoformat(t)+date.timedelta(days=2)
    j=bisect_left(p.dates,d.isoformat())+int(slot=='evening')
    if j>=p.n:continue
    month=r['revenue_month']-1 or 12
    year=r['revenue_year']-int(month==12)
    prior=next((q for q in data if q['revenue_month']==month and q['revenue_year']==year),None)
    if not prior or not prior['create_time'] or prior['create_time']>=t or not rev.get((year-1,month)):continue
    a=r['revenue']/v-prior['revenue']/rev[year-1,month]
    n[int(a<0)]+=1
    for i in range(j,min(j+5,p.n)):
        assert p.dates[i-int(slot=='evening')]>t
        news[i,int(a<0)]=a*2**(-(i-j)/2)
 print(s,slot,n,flush=True)
 m=p.market
 regime=np.zeros((p.n,6))
 for i in range(21,p.n):
    ret=m[i-20:i]/m[i-21:i-1]-1
    trend=ret.sum();vol=ret.std()
    regime[i]=[trend,vol,trend*x[i,4],vol*x[i,3],x[i,4]-ret[-5:].sum(),x[i,-3]*x[i,4]]
 flow=np.array([z.get(i,[np.nan]*4) for i in range(p.n)])
 if s in ['2303','2330']:
    sec=(revenue if s=='2303' else signals)(p,slot,0)[0][:,3]
    print('issuer',s,(sec>0).sum(),(sec<0).sum())
    news=np.c_[news,sec.clip(0),sec.clip(max=0)]
 else:news=np.c_[news,np.zeros((p.n,2))]
 return p,x,np.c_[x,regime,flow,flow[:,2]*x[:,12]],np.c_[macro[:,:3],news]
def predict_amount(x,y,t):
 mu=x.mean(0);sd=x.std(0).clip(1e-7)
 norm=lambda a:np.clip((a-mu)/sd,-3,3)
 a=norm(x)
 return y.mean(0)+norm(t)@np.linalg.solve(a.T@a+np.eye(a.shape[1])*.35*len(y),a.T@(y-y.mean(0)))
def run(slot,h,panels):
 models=['core','local','pool','macro','direction','quality']
 rows=[]
 for s,(p,x,f,w) in panels.items():
    mask=np.isfinite(f).all(1)
    y=np.array([p.payout(i,h)/buy(p.op[i])-1 if i+h<=p.n and p.op[i]>0 else np.nan for i in range(p.n)])
    p.ret=y
    p.keep=np.array([i for i in p.trainable if mask[i] and not p.div[i] and np.isfinite(y[i])])
    p.states=np.c_[f,np.eye(4)[np.full(p.n,list(panels).index(s))],w]
    p.book={k:{} for k in models};p.rec=[]
 for yr in ['2024','2025','2026']:
    pool=[];target=[]
    for p,x,f,w in panels.values():
        a=bisect_left(p.dates,yr)
        p.tr=p.keep[p.keep+15<=a]
        assert p.dates[max(p.tr)+14]<yr
        pool.append(p.states[p.tr]);target.append(p.ret[p.tr])
    u=np.vstack(pool);v=np.concatenate(target)
    fits=[fit(u[:,:k],(v>0)*1.) for k in (-7,-4,None)]
    for s,(p,x,f,w) in panels.items():
        te=np.array([i for i,d in enumerate(p.dates) if d.startswith(yr) and np.isfinite(f[i]).all() and not p.div[i] and not(s=='5347' and d=='2024-10-01')])
        old=np.array([i for i in p.trainable if i+15<=bisect_left(p.dates,yr)])
        pred=[fit(x[old],(p.ret[old]>0)*1.)(x[te]),fit(f[p.tr],(p.ret[p.tr]>0)*1.)(f[te])]
        pred.extend(fn(p.states[te,:k]) for fn,k in zip(fits,(-7,-4,None)))
        active=np.any(w[te,3:]!=0,axis=1)
        pred[-1]=np.where(active,pred[-1],pred[-2])
        assert np.array_equal(pred[-1][~active],pred[-2][~active])
        amounts=predict_amount(u,np.c_[v.clip(0),(-v).clip(0)],p.states[te]).clip(0)
        for j,i in enumerate(te):
            q=[z[j] for z in pred]
            for k,b in zip(models,q+[q[-1]]):
                if b>.5 and (k!='quality' or amounts[j,0]>amounts[j,1]):p.book[k][i]=(None,False)
            if i+h<=p.n and p.ok[i:i+h].all():
                p.rec.append([i,int(p.ret[i]>0),*q,*amounts[j]])
 for s,(p,x,f,w) in panels.items():
    ix,y,*v=np.array(p.rec).T;ix=ix.astype(int);v=v[:5]
    assert len(np.unique(ix))==len(ix)
    (P/f'event-{s}-{slot}-{h}.json').write_text(json.dumps(p.rec,default=float))
    for j,k in enumerate(models):
        a=v[min(j,4)]
        b=v[3] if k=='direction' else v[0]
        ci=interval(ix,component(y,a)-component(y,b),ix>0)[0]
        t=sim(p,ix[0],h,p.book[k])
        for yr in ['all','2024','2025','2026']:
            m=np.array([yr=='all' or p.dates[i].startswith(yr) for i in ix])
            scores1=sc(ix[m],y[m],a[m])
            rows.append([s,slot,h,k,yr,m.sum(),*[scores1[l] for l in ['auc','recall','accuracy','precision']],*scores1['loss'],int(np.sum(m&(a!=b))),*(list(ci)+[t[l] for l in 'trades sharpe sortino calmar pf mdd ev alpha passes after_top5'.split()] if yr=='all' else [])])
 return rows
if __name__=='__main__':
 rows=[]
 for sl in ['evening','preopen']:
    panels={s:inputs(s,sl) for s in STOCKS}
    for h in (3,5):rows.extend(run(sl,h,panels))
 with (P/'event.csv').open('x',encoding='utf-8-sig',newline='') as fp:
    out=csv.writer(fp);out.writerow('stock slot horizon model period n auc recall accuracy precision brier logloss changed loAdj lo hi hiAdj trades sharpe sortino calmar pf mdd ev alpha passes afterTop5'.split());out.writerows(rows)
