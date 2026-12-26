from news12 import *
import sys,csv
sys.path.insert(0,str(P.parent/'study10'))
from rank import Panel,sim,sc,interval,component,np,expit,bisect_left
for text,y in [('聯電營收年增',1),('聯電營收年減',-1),('聯電否認砍單',0),('聯電營收年增但低於預期',0),('聯電台積電下修',0),('聯電股價上漲',0)]:
 assert side(text,'2303')==y
import runpy
mod=runpy.run_path(str(P/"daily.py"))
connect,plan=mod["connect"],mod["plan"]
db=connect()
a=[json.loads(r[0]) for r in db.execute('select r from days order by s,d')]
assert len(a)==len(set((r['s'],r['d']) for r in a))
print('coverage',len(a),len(list(plan())))
for r in a:
 assert all(stamp[:10]==r['d'] and direction in (-1,0,1) for stamp,direction,keys in r['events'])
from blind_audit import audit
audit(a)
rows=[]
for s in companies:
 data=[r for r in a if r['s']==s]
 c=[e[1]for r in data for e in r['events']]
 print(s,len(c),c.count(1),c.count(-1))
 for slot in ['evening','preopen']:
    p=Panel(s,slot=='preopen');p.market=np.array([p.mkt[d] for d in p.dates])
    for h in (3,5):
        raw=np.array(json.loads((P.parent/'study11'/f'event-{s}-{slot}-{h}.json').read_text()))
        idx=raw[:,0].astype(int);y=raw[:,1];base=raw[:,4]
        for lag in (0,1):
            z=np.zeros(p.n)
            for r in data:
                signed=set(e[1] for e in r['events'])-{0}
                if len(signed)!=1 or r['d']<'2021-12-25':continue
                j=bisect_left(p.dates,(dt.date.fromisoformat(r['d'])+dt.timedelta(days=2)).isoformat())+int(slot=='evening')+lag
                for i in range(j,min(j+3,p.n)):
                    assert p.dates[i-int(slot=='evening')]>r['d']
                    z[i]+=next(iter(signed))*2**(-(i-j))
            z=np.clip(z,-1,1)
            b=np.where(z[idx]!=0,expit(np.log(base/(1-base))+.1*z[idx]),base)
            assert np.array_equal(b[z[idx]==0],base[z[idx]==0])
            ci=interval(idx,component(y,b)-component(y,base),idx>0)[0]
            for model,v in [('pool',base),('headline',b)]:
                t=sim(p,idx[0],h,{int(i):(None,False) for i,q in zip(idx,v) if q>.5})
                m=sc(idx,y,v)
                rows.append([s,slot,h,lag,model,len(y),sum(z[idx]!=0),*[m[k]for k in ('auc','recall','accuracy','precision')],*m['loss'],*ci,*[t[k] for k in 'trades sharpe sortino calmar pf mdd ev alpha passes'.split()]])
now=dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
out=P/'checks'
out.mkdir(exist_ok=True)
f=out/f'coverage-{len(a)}.csv'
if f.exists():print('already evaluated',f);sys.exit()
with f.open('x',encoding='utf-8-sig',newline='')as w:
 c=csv.writer(w);c.writerow('stock slot hold lag model n affected auc recall accuracy precision brier logloss loAdj lo hi hiAdj trades sharpe sortino calmar pf mdd ev alpha passes'.split());c.writerows(rows)
print(f)
for lag in (0,1):
 pairs=[(a,b)for a,b in zip(rows[::2],rows[1::2])if a[3]==lag]
 print(lag,sum(a[6]>0 for a,b in pairs),sum(b[7]>a[7] for a,b in pairs),sum(b[11]<a[11] for a,b in pairs),sum(all(b[i]>a[i] for i in range(7,11)) and b[11]<a[11]for a,b in pairs),sum(b[-1] for a,b in pairs),np.mean([np.array(b[7:12])-a[7:12]for a,b in pairs],0))
