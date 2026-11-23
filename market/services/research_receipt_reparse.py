"""Reprocess a retained failed official response without making another request."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from market.providers.research_daily_quotes import PARSER_VERSION, SOURCE_KEY, parse_tpex_daily_csv
from market.services.research_price_store import _utc


def reprocess_daily_receipt(store, receipt, evidence, *, execute=False, clock=lambda:datetime.now(timezone.utc)):
    receipt=Path(receipt).resolve();evidence=Path(evidence).resolve()
    if (type(execute) is not bool or receipt.parent!=store.path.parent or evidence.parent!=store.path.parent
            or not receipt.name.startswith('v3-tpex-private-response-') or receipt.suffix!='.csv' or evidence.suffix!='.json'):
        raise ValueError('Separate retained receipt and evidence in the research directory required')
    with evidence.open('rb') as stream:raw=stream.read(100001)
    if len(raw)>100000:raise ValueError('Receipt evidence exceeds bounds')
    report=json.loads(raw.decode('utf-16' if raw.startswith(b'\xff\xfe') else 'utf-8-sig'))
    original=report['result'];original_id=original['run_id']
    if (original['source_key']!=SOURCE_KEY or original['status']!='failed'
            or original['error_code']!='OFFICIAL_SOURCE_FORMAT_CHANGED' or type(original['requests']) is not int
            or original['requests']!=1 or Path(report['receipt']).name!=receipt.name
            or report['content_type'].split(';')[0] not in {'text/csv','application/csv'}):
        raise ValueError('A captured format-failed official CSV is required')
    with receipt.open('rb') as stream:body=stream.read(2000001)
    digest=hashlib.sha256(body).hexdigest()
    if len(body)>2000000 or digest!=report['response_sha256']:raise ValueError('Receipt checksum or size mismatch')
    job='official-feed:'+SOURCE_KEY
    with store._connect('ro') as connection:
        failed=connection.execute('SELECT job_key,status,finished_at,result_json FROM research_job_run WHERE run_id=?',(original_id,)).fetchone()
        latest=connection.execute('SELECT fetched_at,response_sha256 FROM research_public_feed WHERE source_key=? ORDER BY fetched_at DESC,id DESC LIMIT 1',
            (SOURCE_KEY,)).fetchone()
    if (failed is None or failed[0]!=job or failed[1]!='failed' or failed[2] is None
            or failed[2]>_utc(clock()) or json.loads(failed[3]).get('error_code')!='OFFICIAL_SOURCE_FORMAT_CHANGED'):
        raise ValueError('Original failed acquisition journal does not match')
    if latest and latest[0]>failed[2] and latest[1]!=digest:
        raise ValueError('Retained receipt was superseded by a newer source response')
    rows=parse_tpex_daily_csv(body,fetched_at=clock())
    for row in rows:
        row.update(raw_receipt_sha256=digest,raw_received_no_later_than=failed[2],reparsed_from_run_id=original_id)
    result=dict(status='ready_to_reprocess',requests=0,rows=len(rows),inserted=0,source_key=SOURCE_KEY,
        acquisition_kind='offline_reparse',receipt_sha256=digest,original_failed_run_id=original_id,
        parser_version=PARSER_VERSION,raw_received_no_later_than=failed[2],http_status=None,
        missing_quote_rows=sum(not row['ohlcv_complete'] for row in rows),mysql_writes=0)
    def prior_replay():
        with store._connect('ro') as connection:
            row=connection.execute("""SELECT result_json FROM research_job_run WHERE job_key=? AND status='committed'
                AND json_extract(result_json,'$.acquisition_kind')='offline_reparse'
                AND json_extract(result_json,'$.receipt_sha256')=?
                AND json_extract(result_json,'$.original_failed_run_id')=?
                AND json_extract(result_json,'$.parser_version')=? LIMIT 1""",(job,digest,original_id,PARSER_VERSION)).fetchone()
        return json.loads(row[0]) if row else None
    prior=prior_replay()
    if prior:return dict(result,status='already_processed',available_at=prior['fetched_at'])
    if not execute:return result
    token=store.claim_job(job,now=clock(),seconds=120)
    if token is None:return dict(result,status='busy')
    run=None
    try:
        with store._connect('ro') as connection:
            latest=connection.execute('SELECT fetched_at,response_sha256 FROM research_public_feed WHERE source_key=? ORDER BY fetched_at DESC,id DESC LIMIT 1',
                (SOURCE_KEY,)).fetchone()
        if latest and latest[0]>failed[2] and latest[1]!=digest:
            raise ValueError('Retained receipt was superseded while acquiring the lease')
        prior=prior_replay()
        if prior:return dict(result,status='already_processed',available_at=prior['fetched_at'])
        available=clock()
        run=store.start_run(job,dict(result,request_budget=0),now=available,lease_token=token)
        payload=dict(rows=rows,fetched_at=available,response_sha256=digest,http_status=None,
            acquisition_kind='offline_reparse',receipt_sha256=digest,original_failed_run_id=original_id,parser_version=PARSER_VERSION)
        inserted=store.commit_feed(SOURCE_KEY,payload,token=token,committed_at=clock(),run_id=run,request_count=0)
        return dict(result,status='committed',inserted=inserted,run_id=run,available_at=_utc(available))
    except Exception:
        if run:store.finish_run(run,now=clock(),result=dict(status='failed',error_code='OFFLINE_REPROCESSING_FAILED',requests=0))
        raise
    finally:store.release_job(job,token)
