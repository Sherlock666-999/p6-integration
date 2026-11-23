"""Promote reported next-session bounds, never infer absent full/partial halts."""
from datetime import date,datetime,timedelta
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from market.services.research_return_evidence import SessionConstraint,TEJ_BOUNDS_SOURCE,_decode
from market.services.research_tej_xlsx import read_workbook,source_date,digest


def import_2330_reported_bounds(path,calendars,evidence,*,now,execute=False):
    book=read_workbook(path)
    if Path(path).name!='20261122195515DataExport.xlsx' or '次日漲停價' not in book['headers']:
        raise ValueError('Reviewed original 2330 TEJ daily export required')
    rows={source_date(r['年月日']):r for r in book['records']}
    sessions=[];calendar_revisions={}
    for year in range(2021,2027):
        part=calendars.sessions_as_of(exchange='TWSE',since=date(year,1,1),until=date(year,12,31),prediction_at=now)
        if part['status']!='available':raise ValueError('Official calendar archive required')
        sessions.extend(part['sessions'])
        calendar_revisions[year]=[s['revision'] for s in part['sources']]
    retained={}
    if evidence.path.is_file():
        with evidence._connect('ro') as con:
            for raw,sha in con.execute('SELECT payload_json,payload_sha256 FROM research_return_evidence WHERE source=?',(TEJ_BOUNDS_SOURCE,)):
                if hashlib.sha256(raw.encode()).hexdigest()!=sha:raise ValueError('Retained bound checksum mismatch')
                item=_decode(json.loads(raw));retained[(item.trade_date,item.revision)]=item
    planned=[];skipped=[]
    for previous,day in zip(sessions,sessions[1:]):
        if not date(2022,1,1)<=day<=date(2026,11,20) or day not in rows:continue
        prior=rows.get(previous)
        if prior is None:
            skipped.append(dict(trade_date=day.isoformat(),reason='previous_official_session_has_no_verified_export_row'));continue
        if not prior.get('次日漲停價') or not prior.get('次日跌停價'):
            skipped.append(dict(trade_date=day.isoformat(),reason='reported_next_session_bounds_missing'));continue
        down,up=Decimal(prior['次日跌停價']),Decimal(prior['次日漲停價'])
        low,high=Decimal(rows[day]['最低價(元)']),Decimal(rows[day]['最高價(元)'])
        if not down<=low<=high<=up:
            skipped.append(dict(trade_date=day.isoformat(),reason='reported_bounds_conflict_with_next_session_ohlc'));continue
        revision=digest(dict(file_sha256=book['sha256'],previous_session=previous.isoformat(),trade_date=day.isoformat(),
            prior_row=prior,calendar_sources={str(y):calendar_revisions[y] for y in {previous.year,day.year}}))
        item=SessionConstraint('TWSE','2330',TEJ_BOUNDS_SOURCE,day,revision,now,now,
            'tej-local://sha256/'+book['sha256']+'/'+Path(path).name,book['sha256'],
            'Licensed user TEJ export; previous official session '+previous.isoformat()+
            '; reported next-day bounds only; halt, disposition and auction execution remain unverified',
            None,down,up)
        old=retained.get((day,revision))
        if old is not None:
            if old.limit_down!=down or old.limit_up!=up:raise ValueError('Retained reported bounds conflict')
            item=old
        planned.append(item)
    for item in planned:item.payload()
    result=dict(status='completed' if execute else 'dry_run',source=TEJ_BOUNDS_SOURCE,planned=len(planned),inserted=0,
        skipped=skipped,file_sha256=book['sha256'],tradability_certified=0,formal_mysql_writes=0,
        original_observation_time_preserved=True,asof=now.isoformat())
    if execute:
        evidence.initialize();result['inserted']=evidence.append_evidence(planned)
    if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=book['sha256']:
        raise ValueError('Original workbook changed during evidence intake')
    return result
