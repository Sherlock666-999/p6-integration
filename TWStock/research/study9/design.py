from pathlib import Path
import sys
W=Path(__file__).resolve().parent
sys.path.insert(0,str(W.parent/'study8'))
from audit import *
W=Path(__file__).resolve().parent
H=hashlib.sha256((W/'protocol.md').read_bytes()).hexdigest()
assert H=='440b342147a2df72e718cd2831b5cae93fa5805a478eb74f9061854a5eca23e3'
def expanded(p,slot,lag):
    x,stories=(revenue if p.s=='2303'else signals)(p,slot,lag)
    stories=list(stories);flags=np.zeros((p.n,2))
    done=set()
    def add(d,kind,stamp):
        j=bisect_left(p.dates,d)
        if j==0 or j>=p.n or d<'2022-01-01':return
        i=j+int(slot=='evening' or lag>15)
        if i>=p.n:return
        assert stamp<p.dates[i-int(slot=='evening')]
        flags[i,kind]=1
        if not stories[i]:stories[i]=(p.s+'-event-'+p.dates[j],)
    import datetime as datetime
    from zoneinfo import ZoneInfo
    for s,d,form,access,cik in json.loads((W/'filings.json').read_bytes()):
        if s!=p.s:continue
        end=datetime.datetime.fromisoformat(d).replace(tzinfo=ZoneInfo('America/New_York'))+datetime.timedelta(days=1)
        t=end.astimezone(datetime.timezone(datetime.timedelta(hours=8)))
        assert t.hour>=12
        add((t.date()+datetime.timedelta(days=1)).isoformat(),1,d)
    for item in json.loads((W/(p.s+'-div')).read_bytes())['data']:
        d=item.get('AnnouncementDate')
        if item['stock_id']!=p.s or not d or not item.get('AnnouncementTime') or d in done:continue
        DT=datetime.datetime.fromisoformat(d+'T'+item['AnnouncementTime'])
        if d>item['date']:continue
        done.add(d)
        add((DT.date()+datetime.timedelta(days=1)).isoformat(),0,d)
    return np.column_stack([x,flags]),stories
def compare_models(p,slot,h):
    x=np.array([p.x.get(j,[0]*len(p.x[p.n]))for j in range(p.n)])
    sigma=np.maximum(x[:,5],1e-6)
    states=np.c_[sigma,x[:,4]/sigma,x[:,7],x[:,3]/sigma]
    aug=np.c_[x,x[:,4]*x[:,9],(.5-x[:,7])*np.exp(-np.clip(x[:,0],-3,3)),np.minimum(x[:,3],0)*x[:,-3]]
    y=np.array([float(p.payout(i,h)>buy(p.op[i]))if i+h<=p.n else 0 for i in range(p.n)])
    orders={k:{}for k in ['dynamic','kernel','interactions']}
    records=[]
    for a,b in folds(p):
        tr=np.array([i for i in p.trainable if i+15<=a])
        test=np.array([i for i in range(a,b)if i in p.x and not p.div[i] and not(p.s=='5347'and p.dates[i]=='2024-10-01')])
        assert tr.max()+15<=a
        base=y[tr].mean()
        dy=fit(x[tr],y[tr])(x[test])
        extra=fit(aug[tr],y[tr])(aug[test])
        st=states[tr]
        dev=np.maximum(1e-7,st.std(0))
        w=np.exp(-np.mean(((states[test,None,:]-st)/dev)**2,2))
        kr=.5*base+.5*(w@y[tr])/np.maximum(1.e-15,w.sum(1))
        assert min(w.sum(1))>0
        for i,d,k,r in zip(test,dy,kr,extra):
            for name,prob in zip(orders,[d,k,r]):
                if prob>.5:orders[name][i]=(None,False)
            if i+h<=p.n and p.ok[i:i+h].all():records.append((i,y[i],base,d,k,r))
    idx,y,*vals=np.array(records).T;idx=idx.astype(int)
    def stats(v):
        out=scores(idx,y,v)
        out['accuracy']=np.mean((v>=.5)==y)
        return out
    def errors(v):
        return np.c_[component(y,v),(v>=.5)!=y]
    dif=np.hstack([errors(v)-errors(vals[1])for v in vals[2:]])
    result=dict(hash=H,n=len(y),scores=list(map(stats,vals)),ci=interval(idx,dif,idx>0),years={},trading={})
    for yr in ('2024','2025','2026'):
        mask=np.array([p.dates[i].startswith(yr)for i in idx])
        result['years'][yr]=dif[mask].mean(0).tolist()
    for name,book in orders.items():
        r=sim(p,idx[0],h,book);r.pop('nav');r.pop('history')
        r['stress']=sim(p,idx[0],h,book,.001)
        result['trading'][name]=r
    return result

def news_check(p,h,slot,events):
    x=np.array([p.x.get(j,[0]*len(p.x[p.n]))for j in range(p.n)])
    y=np.array([float(p.payout(i,h)>buy(p.op[i]))if i+h<=p.n else 0 for i in range(p.n)])
    mat,stories=events[0]
    rows=[];training=[]
    for a,b in folds(p):
        tr=np.array([i for i in p.trainable if i+15<=a])
        valid=[i for i in tr if p.dates[i]>='2023-04-01'and not p.div[i]]
        act=np.array([i for i in valid if stories[i]])
        exclusions={s for i in act for s in stories[i]}
        if len(valid)<60 or len(act)<20 or len(exclusions)<12 or len(set(y[act]))<2:continue
        train=[SimpleNamespace(session=p.dates[i],outcome=y[i])for i in act]
        base=y[tr].mean();dyn=fit(x[tr],y[tr])
        seed=np.full(len(act),base);cond=dyn(x[act])
        B=fit_offset(train,seed,np.ones((len(act),1)))[0]
        old=fit_offset(train,seed,mat[act,:-2])
        plain=fit_offset(train,cond,mat[act,:-2])
        coef=fit_offset(train,cond,mat[act])
        training.append([p.dates[a],len(valid),len(act),len(exclusions),coef.tolist()])
        for i in range(a,b):
            if i not in p.x or p.div[i] or p.dates[i]>'2026-10-31'or not p.ok[i:i+h].all():continue
            assert all(not exclusions.intersection(ss[i])for _,ss in events.values())
            d=dyn(x[i:i+1])[0]
            v=[base,sigmoid(logit(base)+B)if stories[i]else base,sigmoid(logit(base)+mat[i,:-2]@old),d,sigmoid(logit(d)+mat[i,:-2]@plain)]
            for m,ss in events.values():v.append(sigmoid(logit(d)+m[i]@coef) if ss[i]else d)
            rows.append([i,y[i],*v])
    idx,y,*v=np.array(rows).T;idx=idx.astype(int)
    active=np.array([bool(stories[i])for i in idx])
    added=mat[idx,-2:].sum(1)>0
    result=dict(training=training,days=len(idx),active=int(active.sum()),unique=len({story for i in idx for story in stories[i]}),extra=mat[idx,-2:].sum(0).tolist(),extra_days=int(added.sum()),new_coverage=int(sum(added & ~np.any(mat[idx,:-2],1))))
    diff=np.hstack([component(y,v[5])-component(y,q)for q in v[:5]])
    for name,mask in [('overall',idx>0),('event',active)]:
        result[name]=dict(ci=interval(idx,diff,mask),delta=diff[mask].mean(0).tolist(),scores=[dict(scores(idx[mask],y[mask],q[mask]),accuracy=np.mean((q[mask]>=.5)==y[mask]))for q in v])
    return result
if __name__=='__main__':
    for s in STOCKS:
        for slot in ['evening','preopen']:
            p=Panel(s,slot=='preopen');p.market=np.array([p.mkt[d]for d in p.dates])
            events={l:expanded(p,slot,l)for l in [0,5,15,30]}
            for h in (3,5):
                r=compare_models(p,slot,h)
                r['news']=news_check(p,h,slot,events)
                (W/f'{s}-{slot}-{h}.json').write_text(json.dumps(r,allow_nan=False,default=float))
                print(s,slot,h,r['news']['extra'],flush=True)
