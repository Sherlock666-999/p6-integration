from pathlib import Path
import sys
W=Path(__file__).resolve().parent
sys.path.insert(0,str(W.parent/'study5'))
from finance import *
from news import starts
from sklearn.metrics import roc_auc_score
H=hashlib.sha256((W/'protocol.md').read_bytes()).hexdigest()
assert H=='b000b3c079e5018dfeecfffe6339fe3b6e8c03c302cefe786cc7a00455369616'
def loadus(k):
 raw=(W/k).read_bytes()
 assert any(json.loads(t)[2]==hashlib.sha256(raw).hexdigest()for t in (W/'manifest.jsonl').read_text().splitlines())
 return {v['date']:v for v in json.loads(raw)['data'] if v['stock_id']==k}
V=loadus('^VIX');S=loadus('SMH');dates=sorted(V.keys()&S.keys())
def market(p,i,slot):
 cutoff=p.dates[i-(slot=='evening')]
 j=bisect_left(dates,cutoff)-1
 assert j>=5 and dates[j]<cutoff
 v=V[dates[j]]['Close'];t=S[dates[j]]
 return [np.log(v),v/V[dates[j-5]]['Close']-1,(t['Close']-t['Open'])/max(.00001,t['High']-t['Low']),t['High']/t['Low']-1]
def fit(x,y):
 m=x.mean(0);sd=np.maximum(x.std(0),1e-7)
 design=lambda x:np.column_stack([np.ones(len(x)),np.clip((x-m)/sd,-3,3)])
 z=design(x);reg=np.eye(z.shape[1])*.35*len(y);reg[0,0]=0
 beta=np.zeros(z.shape[1])
 for _ in range(30):
    a=sigmoid(z@beta)
    step=np.linalg.solve((z.T*(a*(1-a)))@z+reg,z.T@(a-y)+reg@beta)
    beta-=step
    if abs(step).max()<1e-9:break
 return lambda x:sigmoid(design(x)@beta)
def interval(idx,x,mask):
 n=idx[-1]-idx[0]+1;arr=np.zeros((n,x.shape[1]+1));arr[idx[mask]-idx[0],:-1]=x[mask];arr[idx[mask]-idx[0],-1]=1
 c=np.vstack([np.zeros(arr.shape[1]),arr.cumsum(0)])
 ix=starts(n);total=np.zeros((len(ix),arr.shape[1]))
 for j in range(ix.shape[1]):
    l=ix[:,j];total+=c[l+min(20,n-20*j)]-c[l]
 assert total[:,-1].min()>0
 return np.quantile(total[:,:-1]/total[:,[-1]],[.025/1024,.025,.975,1-.025/1024],axis=0).T.tolist()
def scores(idx,y,p):
 pos=p>=.5
 return dict(recall=pos[y>0].mean(),precision=y[pos].mean()if pos.any()else None,n=int(pos.sum()),auc=roc_auc_score(y,p),loss=component(y,p).mean(0).tolist(),bias=float(p.mean()-y.mean()))
def assess(p,slot,h,events):
 x=np.array([p.x.get(i,[0]*len(p.x[p.n]))for i in range(p.n)])
 f=np.column_stack([x,[market(p,i,slot) if i else [0]*4 for i in range(p.n)]])
 net=np.array([p.payout(i,h)/buy(p.op[i])-1 if i+h<=p.n and p.op[i]>0 else np.nan for i in range(p.n)])
 y=(net>0).astype(float)
 data=[];books={k:{}for k in ['dynamic','risk','economic']};news=[];trains=[]
 mat,stories=events[0]
 for a,b in folds(p):
    tr=np.array([i for i in p.trainable if i+15<=a]);assert max(tr)+15<=a
    test=np.array([i for i in range(a,b)if i in p.x and not p.div[i] and not (p.s=='5347' and p.dates[i]=='2024-10-01')])
    orig=y[tr].mean();dyn=fit(x[tr],y[tr]);risk=fit(f[tr],y[tr])
    monthly=np.zeros(len(test))
    for m in sorted(set(p.dates[i][:7]for i in test)):
        loc=np.array([p.dates[i].startswith(m) for i in test])
        ids=[i for i in p.trainable if i+15<=min(test[loc])]
        monthly[loc]=fit(x[ids],y[ids])(x[test[loc]])
    d=dyn(x[test]);r=risk(f[test])
    gains=tr[y[tr]>0];loss=tr[y[tr]==0]
    gain=direct(f[gains],f[test],net[gains],h)
    downside=-direct(f[loss],f[test],net[loss],h)
    exp=r*np.maximum(0,gain)-(1-r)*np.maximum(0,downside)
    for j,i in enumerate(test):
        for k,flag in zip(books,[d[j]>.5,r[j]>.5,r[j]>.5 and exp[j]>0]):
            if flag:books[k][i]=(None,False)
        if i+h<=p.n and p.ok[i:i+h].all():data.append((i,y[i],orig,d[j],monthly[j],r[j]))
    valid=[i for i in tr if p.dates[i]>='2023-04-01' and not p.div[i]]
    act=np.array([i for i in valid if stories[i]])
    used={s for i in act for s in stories[i]}
    if len(valid)<60 or len(act)<20 or len(used)<12 or len(set(y[act]))<2:continue
    rows=[SimpleNamespace(session=p.dates[i],outcome=y[i])for i in act]
    base=np.full(len(act),orig)
    B=fit_offset(rows,base,np.ones((len(act),1)))
    D0=fit_offset(rows,base,mat[act])
    v=f[:,-4];z=np.clip((v-v[tr].mean())/v[tr].std(),-2,2)
    def design(M,st):
        seen=Counter();out=[]
        for j,t in enumerate(st):
            seen.update(set(t))
            out.append(np.r_[M[j],M[j]*z[j]]/np.sqrt(max([seen[k]for k in t]or[1])))
        return np.array(out)
    mats=[design(*e)for e in events.values()]
    C=fit_offset(rows,dyn(x[act]),mats[0][act])
    trains.append([p.dates[a],p.dates[max(tr)+4],len(valid),len(act),len(used),C.tolist()])
    for j,i in enumerate(test):
        if p.dates[i]>'2026-10-31' or not p.ok[i:i+h].all():continue
        assert all(not used.intersection(st[i]) for M,st in events.values())
        vals=[orig,sigmoid(logit(orig)+B[0])if stories[i]else orig,sigmoid(logit(orig)+mat[i]@D0),d[j]]
        vals.extend(sigmoid(logit(d[j])+M[i]@C) if st[i] else d[j] for M,(_,st)in zip(mats,events.values()))
        news.append((i,y[i],*vals))
 idx,truth,*probs=np.array(data).T;idx=idx.astype(int)
 yrs=np.array([p.dates[i][:4]for i in idx])
 result=dict(hash=H,training=trains,n=len(idx),wins=int(sum(truth)),scores=[scores(idx,truth,v)for v in probs])
 diff=np.hstack([component(truth,probs[k])-component(truth,probs[j])for k in (2,3)for j in (0,1)])
 result['price_ci']=interval(idx,diff,idx>0)
 result['annual']=[diff[yrs==yr].mean(0).tolist()for yr in sorted(set(yrs))]
 result['policy']={}
 for name,orders in books.items():
    policy=sim(p,idx[0],h,orders)
    policy['stress']=sim(p,idx[0],h,orders,.001)
    policy.pop('nav');policy.pop('history')
    result['policy'][name]=policy
 idx,truth,*pred=np.array(news).T;idx=idx.astype(int)
 active=np.array([bool(stories[i])for i in idx]);miss=(pred[3]<.5)&(truth==1)
 result.update(missed=int(miss.sum()),no_news=int(sum(miss&~active)),active=int(sum(active)),count=len(idx),events=len({s for i in idx for s in stories[i]}))
 dif=np.hstack([component(truth,pred[4])-component(truth,pred[k])for k in range(4)])
 for name,mask in [('all',idx>0),('active_only',active)]:
    result[name]=dict(ci=interval(idx,dif,mask),delta=dif[mask].mean(0).tolist(),scores=[scores(idx[mask],truth[mask],v[mask])for v in pred])
 print(p.s,slot,h,len(data),result['missed'],result['no_news'],flush=True)
 (W/f'{p.s}-{slot}-{h}.json').write_text(json.dumps(result,allow_nan=False,default=float))
if __name__=='__main__':
 for s in STOCKS:
    for slot in ('evening','preopen'):
        p=Panel(s,slot=='preopen');p.market=np.array([p.mkt[k] for k in p.dates])
        ev={d:(revenue if s=='2303'else signals)(p,slot,d)for d in [0,5,15,30]}
        for h in [3,5]:assess(p,slot,h,ev)
