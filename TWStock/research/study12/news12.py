import re,json,datetime as dt,hashlib,urllib.request as req,time,unicodedata
from pathlib import Path
P=Path(__file__).parent
companies={'2330':'台積電|台積公司','2303':'聯電|聯華電子','5347':'世界先進','6770':'力積電|力晶積成'}
def side(t,s):
 t=unicodedata.normalize('NFKC',t).replace('臺','台')
 names=[k for k,v in companies.items() if re.search(v+'|'+k,t)]
 if names!=[s] or re.search(r'否認|澄清|不實|傳出|未證實|恐|是否|疑問|\?|不排除|並非|沒有|未見|並未|不會|未必|未達成長|不再|未獲',t):return 0
 up=re.search(r'轉盈|虧損縮小|由虧轉盈|優於預期|超乎預期|上修|調升|獲大單|接獲.*訂單|滿載|供不應求|(?:營收|毛利率|淨利|獲利|EPS|純益|訂單).{0,12}(?:創高|創新高|年增|大增|成長|回升|攀升)',t,re.I)
 down=re.search(r'轉虧|虧損擴大|低於預期|不如預期|不及預期|下修|調降|砍單|停產|供過於求|(?:營收|毛利率|淨利|獲利|EPS|純益|訂單).{0,12}(?:新低|年減|衰退|下滑|大減|下跌)',t,re.I)
 return int(bool(up))-int(bool(down))
def collect():
 f=P/'ledger.jsonl'
 done={(r['s'],r['d']) for r in map(json.loads,f.read_text().splitlines())} if f.exists() else set()
 dates=['2022-04-11','2022-10-11','2023-04-10','2023-10-11','2024-04-10','2024-10-09','2025-04-10','2026-04-10']
 for d in dates:
  for s in companies:
   if (s,d) in done:continue
   time.sleep(1.3)
   url=f'https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockNews&data_id={s}&start_date={d}'
   raw=req.urlopen(url,timeout=12).read()
   j=json.loads(raw);assert j['status']==200
   events=[];seen=set()
   for a in j['data']:
    assert a['stock_id']==s
    if not a['date'].startswith(d) or not a['title'] or not a['link']:continue
    stamp=dt.datetime.strptime(a['date'],'%Y-%m-%d %H:%M:%S')
    keys={hashlib.sha256(x.encode()).hexdigest()for x in [a['link'],re.sub(r'\W','',a['title'])]}
    if seen&keys:continue
    seen.update(keys)
    events.append([stamp.isoformat(),side(a['title'],s),sorted(keys)])
   with f.open('a')as out:print(json.dumps(dict(s=s,d=d,events=events,sha=hashlib.sha256(raw).hexdigest(),at=dt.datetime.now(dt.timezone.utc).isoformat())),file=out)
if __name__=='__main__':collect()
