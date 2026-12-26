from news12 import *
import sqlite3,sys,html,urllib.error,msvcrt,collections
TZ=dt.timezone(dt.timedelta(hours=8))
def now():return dt.datetime.now(TZ)
def parse(s,d,raw):
 j=json.loads(raw)
 if j.get('status')!=200 or not isinstance(j.get('data'),list):raise ValueError('bad response')
 seen=set();events=[]
 for a in j['data']:
    if a['stock_id']!=s:raise ValueError('wrong issuer')
    if not a['date'].startswith(d):continue
    if not a.get('title') or not a.get('link'):continue
    title=unicodedata.normalize('NFKC',html.unescape(re.sub('<[^>]+>','',a['title']))).strip()
    stamp=dt.datetime.strptime(a['date'],'%Y-%m-%d %H:%M:%S')
    keys={hashlib.sha256(x.encode()).hexdigest()for x in [a['link'],re.sub(r'\W','',title)]}
    if seen&keys:continue
    seen.update(keys)
    events.append([stamp.isoformat(),side(title,s),sorted(keys)])
 if j['data'] and not events:raise ValueError('unusable response')
 return dict(s=s,d=d,events=events,sha=hashlib.sha256(raw).hexdigest(),at=now().isoformat())
def plan():
 # Complete current training interval first, including weekends, then archived price history.
 for first,last in [('2022-01-01','2026-12-24'),('2013-01-02','2021-12-31')]:
    d=dt.date.fromisoformat(last)
    while str(d)>=first:
        for s in companies:
            if s!='6770' or str(d)>='2020-12-09':yield s,str(d)
        d-=dt.timedelta(days=1)
def connect():
 c=sqlite3.connect(P/'daily.sqlite')
 c.executescript('create table if not exists days(s text,d text,r text,primary key(s,d));create table if not exists attempts(t real,s text,d text);create table if not exists pause(until real);')
 with c:
    seed=P/'ledger.jsonl'
    for line in (seed.read_text().splitlines() if seed.exists() else []):
        r=json.loads(line);c.execute('insert or ignore into days values(?,?,?)',(r['s'],r['d'],line))
 return c
def main():
 lock=open(P/'batch.lock','a+b');lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
 c=connect();done=set(c.execute('select s,d from days'))
 todo=[k for k in plan() if k not in done]
 print('complete',len(done),'remaining',len(todo),flush=True)
 if '--status' in sys.argv:
    print(c.execute("select s,count(*),sum(json_array_length(r,'$.events')),min(d),max(d) from days group by s").fetchall());return
 for s,d in todo:
    t=time.time();m=now().strftime('%H:%M')
    if c.execute('select count(*) from pause where until>?',(t,)).fetchone()[0]:break
    if '--initial' in sys.argv:
        if c.execute('select count(*) from attempts').fetchone()[0]>=4:break
    elif not ('08:30'<=m<'13:29' or '19:50'<=m<'20:09'):break
    recent=c.execute('select count(*),min(t) from attempts where t>?',(t-3610,)).fetchone()
    if recent[0]>=200:
        if recent[1]+3610-t>180:break
        time.sleep(max(0,recent[1]+3611-t))
        t=time.time()
        if now().strftime('%H:%M')>='13:29' and now().strftime('%H:%M')<'19:50':break
        if c.execute('select count(*) from attempts where t>?',(t-3610,)).fetchone()[0]>=200:break
    with c:c.execute('insert into attempts values(?,?,?)',(t,s,d))
    try:
        raw=req.urlopen(f'https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockNews&data_id={s}&start_date={d}',timeout=12).read()
        r=parse(s,d,raw)
        with c:c.execute('insert into days values(?,?,?)',(s,d,json.dumps(r)))
        done.add((s,d))
    except Exception as ex:
        code=getattr(ex,'code',None);print(type(ex).__name__,code,s,d,flush=True)
        wait=3700
        if isinstance(ex,urllib.error.HTTPError):
            retry=ex.headers.get('Retry-After','')
            if retry.isdigit():wait=max(wait,int(retry))
            elif retry:
                import email.utils
                wait=max(wait,email.utils.parsedate_to_datetime(retry).timestamp()-t)
        if code in (401,403):wait=10**9
        with c:c.execute('insert into pause values(?)',(time.time()+wait,))
        break
    time.sleep(1.4)
 print('now',len(done),flush=True)
if __name__=='__main__':main()
