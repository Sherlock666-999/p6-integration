from pathlib import Path
import sys,copy
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'study2'))
from study import *
from engine import floor_tick
import sources
from unittest.mock import patch
protocol=hashlib.sha256((D/'protocol.md').read_bytes()).hexdigest()
assert protocol=='11632db29cc8f439edf41d478d20daa8db3b6430f4183b81d1f44f2ef0aa7de4'
def panel(s):
 def document(k):
    r=original(k); f=D/k
    if f.is_file() and k!='tradecal':
        early=json.loads(f.read_bytes())['data']
        if k.startswith('6770-'):early=[v for v in early if v['date']>='2021-12-06']
        assert not early or max(v['date'] for v in early)<min(v['date'] for v in r['data'])
        if k.endswith('-flow'):
            # pre-breakdown net dealer totals only; do not synthesize either component
            early=[v for v in early if v['name']!='Dealer']
        r['data']=early+r['data']
    return r
 original=sources.document
 def flows(stock):
    r=sources.flows(stock)
    totals={}
    for v in json.loads((D/(stock+'-flow')).read_bytes())['data']:
        totals.setdefault(v['date'],{})[v['name']]=v['buy']-v['sell']
    for d,x in totals.items():
        if 'Dealer' in x and d not in r and 'Foreign_Investor' in x and 'Investment_Trust' in x:
            r[d]=x['Foreign_Investor'],x['Investment_Trust'],x['Dealer']
    return r
 with patch('sources.document',document),patch('engine.flows',flows):
    p=load(s)
 return p
def perform(s):
 p=panel(s)
 print(s,p.dates[0],len(p.dates),len(p.x),flush=True)
 start=bisect_left(p.dates,'2017');sep=bisect_left(p.dates,'2024')
 book={h:{'earlier':{},'extended':{},'passive':{}} for h in (3,5)}
 base=load(s)
 old=json.loads((OUT/(s+'daily.json')).read_bytes())
 training=[];first=None
 for year in range(2017,2027):
    a,b=[bisect_left(p.dates,str(y)) for y in (year,year+1)]
    ids=[i for i in p.trainable if i>=61 and i+5<=a-10 and not p.div[i]]
    if len(ids)<400:continue
    if first is None:first=a
    test=[i for i in range(a,b) if i in p.x and not p.div[i]]
    training.append([year,len(ids),p.dates[max(ids)+4],len(test)])
    assert max(ids)+5<=a-10
    x=lambda z:[p.x[i]+extra(p,i) for i in z]
    def limit(i):
        ret=np.median(np.maximum(0,1-p.lo[i-20:i]/p.ref[i-20:i]))
        return float(floor_tick(p.close[i-1]*(1-ret)))
    prices={i:limit(i) for i in ids+test}
    for h,k in book.items():
        for passive in [False,True]:
            y=np.array([p.payout(i,h)/buy(min(p.op[i],prices[i]) if passive else p.op[i])-1 if not passive or p.lo[i]<prices[i] else 0 for i in ids])
            v=direct(x(ids),x(test),y,h)
            for i,z in zip(test,v):
                if z<=0:continue
                if passive:k['passive'][i]=(prices[i],False)
                else:
                    k['extended'][i]=(None,False)
                    if i+h<=sep:k['earlier'][i]=(None,False)
 res={}
 for h,k in book.items():
    full=copy.deepcopy(p);full.n=sep;full.market=p.market[:sep]
    res[h]={}
    for name,orders in k.items():
        if name=='earlier' and first>=sep:continue
        u=full if name=='earlier' else p
        m=sim(u,first,h,orders)
        m['stress']=sim(u,first,h,orders,.001)
        m['byyear']={y:[len(a),np.mean(a)] for y in sorted(set(d[:4]for d,e,v in m['history'])) if (a:=[v for d,e,v in m['history']if d.startswith(y)])}
        res[h][name]=m
    # Retain fitted recent policy exactly. No post-hoc retraining within the old window.
    oldm=old['policy'][str(h)]['direct']
    o={p.dates.index(d):(None,False)for d,e,v in oldm['history']}
    if oldm['pending']:o[p.dates.index(oldm['pending'])]=(None,False)
    comb=sim(p,first,h,{**k['earlier'],**o})
    assert [list(z)for z in comb['history'] if z[0]>='2024']==oldm['history']
    comb['stress']=sim(p,first,h,{**k['earlier'],**o},.001)
    res[h]['paired_history']=comb
    for label,v in res[h].items():
        print(s,h,label,v['trades'],[round(v[g],4) if v[g]!=None else None for g in ['sharpe','sortino','calmar','pf','mdd','ev','alpha']],v['unresolved'],flush=True)
 (D/(s+'-results.json')).write_text(json.dumps(dict(hash=protocol,training=training,days=p.n,first=p.dates[0],last=p.dates[-1],results=res),default=float,allow_nan=False))
if __name__=='__main__':
 for s in STOCKS:perform(s)
