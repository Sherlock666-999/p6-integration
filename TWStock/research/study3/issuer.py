from replay import *
from news import signals,evaluate
from npa_historical_multisource import next_observation
def revenue(p,slot,delay):
 x,st=signals(p,slot,delay)
 sessions=[dt.date.fromisoformat(d) for d in p.dates]
 x=np.column_stack([x,np.zeros(len(x))])
 ledger=json.loads((D/'umc-all.json').read_bytes())
 assert p.s=='2303' and len(set(v['period']for v in ledger))==len(ledger)
 for event in ledger:
    first=next_observation(dt.datetime.fromisoformat(event['upper']),sessions,'sec-umc-monthly-revenue',delay)
    if not first:continue
    start=bisect_left(sessions,first.astimezone(TW).date())
    for i in range(start,min(p.n,start+5)):
        cutoff=npa.clock(p.dates[i-1]+'T20:00:00+08:00' if slot=='evening' else p.dates[i]+'T08:45:00+08:00')
        val=npa.release_value('umc_yoy',event['yoy'],first,cutoff,{'umc_yoy':30.})
        if val:
            assert first<=cutoff and not x[i,3]
            x[i,3]=val;st[i]=st[i]+('UMC:'+event['period'],)
 return x,st
if __name__=='__main__':
 p=load('2303');res={}
 for slot in ['evening','preopen']:
    sigs={d:revenue(p,slot,d) for d in [0,5,15,30]}
    for h in [3,5]:
        name=slot+str(h)
        z=evaluate(p,slot,h,sigs)
        z['sensitivity']['exclude_umc_revenue_yoy_pct']=z['sensitivity'].pop('exclude_tsmc_revenue_yoy_pct')
        base=json.loads((OUT/'2303news.json').read_bytes())[name]
        from news import bootstrap,component
        ix={d:v for d,st,v in base['predictions']}
        a=z['predictions']
        assert all(ix[d][:2]==v[:2] for d,st,v in a)
        active=np.array([any(k.startswith('UMC:') for k in st)for d,st,v in a])
        idx=np.array([p.dates.index(d)for d,st,v in a])
        ys=np.array([v[0] for d,st,v in a])
        dif=component(ys,np.array([v[3]for d,st,v in a]))-component(ys,np.array([ix[d][3]for d,st,v in a]))
        z['issuer_only']=dict(days=int(active.sum()),stories=len({k for d,st,v in a for k in st if k.startswith('UMC:')}),delta=dif.mean(0).tolist(),active=dif[active].mean(0).tolist(),ci=bootstrap(idx[0],idx[-1],idx,dif,np.ones(len(a),bool)).tolist())
        print(name,z['issuer_only']['stories'],z['issuer_only']['days'],z['issuer_only']['delta'])
        res[name]=z
 (D/'2303news.json').write_text(json.dumps(res,default=float))
