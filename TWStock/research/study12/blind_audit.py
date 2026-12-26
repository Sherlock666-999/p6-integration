"""Offline audit. No text, network calls or label imputation."""
import datetime as dt, json, csv, collections
from pathlib import Path
P=Path(__file__).resolve().parent
def audit(records):
    index={}
    for r in records:
        day=dt.date.fromisoformat(r['d'])
        seen=set()
        for stamp,side,hashes in r['events']:
            assert dt.datetime.fromisoformat(stamp).date()==day
            assert side in (-1,0,1) and not seen.intersection(hashes)
            for key in hashes:
                assert len(bytes.fromhex(key))==32
                index[r['s'],r['d'],key]=(side,tuple(hashes))
            seen.update(hashes)
    gold=P/'independent_labels.csv'
    if not gold.exists():
        print('Independent blinded labels unavailable. Publication-time evidence unavailable.')
        return
    used=set(); matrix=collections.Counter();timing=0
    with gold.open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            symbol,d,key=(row[k] for k in ('symbol','day','hash'))
            if (symbol,d,key) not in index:continue
            pred,keys=index[symbol,d,key]
            assert row['blinded']=='yes' and row['reviewer1']!=row['reviewer2'] and all(row[k].strip() for k in ('reviewer1','reviewer2','story','source_evidence'))
            if row['label1']!=row['label2']:continue
            label=int(row['label1']);assert label in (-1,0,1)
            if used.intersection((*keys,row['story'])):continue
            used.update((*keys,row['story']))
            matrix[label,pred]+=1
            pub=dt.datetime.fromisoformat(row['published_upper'])
            assert pub.utcoffset() is not None
            cutoff=dt.datetime.combine(dt.date.fromisoformat(d)+dt.timedelta(days=2),dt.time(8,30),dt.timezone(dt.timedelta(hours=8)))
            timing+=int(pub<=cutoff)
    print('Independent labels',sum(matrix.values()),'within assumed window',timing,'confusion',dict(matrix))
