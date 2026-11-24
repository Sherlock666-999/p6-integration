"""Append-only M1 observations; pending evidence is never a training label."""
from dataclasses import asdict
from datetime import datetime,timedelta,timezone
from pathlib import Path
import hashlib,json,sqlite3,os
from uuid import uuid4
from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_intraday_settlement import assemble_intraday_cash_inputs
from market.services.research_intraday_inputs import FEATURE_VERSION
from market.services.research_intraday_labels import LABEL_VERSION
from market.services.research_features import ResearchFeatureStore
from market.services.research_shadow_outcomes import _json_value,_sha,_raw
from market.services.research_maintenance import _fingerprint
from market.services.research_total_return import TAIPEI
from market.services.research_target_contracts import decode_profile

SCHEMA='intraday-cash-observation-v1'
STATES={'ready_research_label','pending_maturity','blocked_data','unfilled','pending_maturity_and_missing_inputs'}
INPUTS=('v3-cached-price-observations.sqlite3','v3-cached-minute-observations.sqlite3',
    'v3-calendar-observations.sqlite3','v3-intraday-feature-observations.sqlite3',
    'v3-corporate-actions.sqlite3','v3-return-evidence.sqlite3')
SQL='''CREATE TABLE IF NOT EXISTS research_intraday_cash_observation (
 id INTEGER PRIMARY KEY,sample_key TEXT NOT NULL,observation_key TEXT NOT NULL UNIQUE,
 signal_at TEXT NOT NULL,horizon INTEGER NOT NULL,as_of TEXT NOT NULL,computed_at TEXT NOT NULL,
 status TEXT NOT NULL,record_json TEXT NOT NULL,record_sha256 TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS ix_intraday_cash_cutoff ON research_intraday_cash_observation(horizon,as_of,computed_at,signal_at);'''
SQL+='CREATE INDEX IF NOT EXISTS ix_intraday_cash_sample ON research_intraday_cash_observation(sample_key,as_of,computed_at);'


def calculation_fingerprint():
    folder=Path(__file__).parent
    names=('research_intraday_inputs.py','research_intraday_labels.py','research_intraday_settlement.py',
        'research_intraday_lineage.py','research_minute_source.py','fugle_minute_permission.py',
        'research_calendar.py','intraday_entry_model.py','trading_costs.py','research_total_return.py')
    return _sha([[n,hashlib.sha256((folder/n).read_bytes()).hexdigest()] for n in names])


def intraday_target(profile):
    if profile.trade_type!='ordinary':raise ValueError('M1 overnight cash targets require ordinary cost rules')
    return dict(schema='intraday-absolute-cash-target-v1',label_version=LABEL_VERSION,initial_shares=1000,
        horizon_policy='entry_partial_session_is_day1_exit_day3_or_day5_close',
        entry_policy='first_observed_traded_minute_start_after_actual_signal_plus1s_within2m',
        cost_profile=_json_value(asdict(profile)),benchmark_policy='absolute_only_no_market_excess_claim')


def _decode(raw,digest,metadata):
    if len(raw)>5_000_000 or hashlib.sha256(raw.encode()).hexdigest()!=digest:raise ValueError('Intraday observation SHA/size mismatch')
    r=json.loads(raw)
    if (r.get('schema')!=SCHEMA or r.get('servable') is not False or r.get('status') not in STATES
        or tuple(r.get(k) for k in ('sample_key','observation_key','signal_at','horizon','as_of','computed_at','status'))!=tuple(metadata)
        or r.get('exchange')!='TWSE' or r.get('symbol')!='2330' or r.get('label_version')!=LABEL_VERSION
        or type(r.get('horizon')) is not int or r['horizon'] not in (3,5)
        or not r['signal_at']<=r['as_of']<=r['computed_at']):raise ValueError('Intraday observation identity/time mismatch')
    identity={k:r[k] for k in ('target_contract','evaluation','feature_snapshot','receipts','calculation_sha256')}
    if (_sha(identity)!=r['evidence_key'] or _sha(dict(evidence_key=r['evidence_key'],previous_observation_key=r['previous_observation_key']))!=r['observation_key'] or _sha(dict(exchange='TWSE',symbol='2330',signal_at=r['signal_at'],
        horizon=r['horizon'],target=r['target_contract']))!=r['sample_key']):raise ValueError('Intraday observation binding mismatch')
    if r['target_contract']!=intraday_target(decode_profile(r['target_contract']['cost_profile'])):raise ValueError('Invalid stored M1 target')
    label=r['evaluation']['label']
    if (r['change_kind'] not in {'first_evidence','evidence_revision','ready_label_withdrawal','ready_label_restored','ready_label_completed'}
        or (r['previous_observation_key'] is None)!=(r['change_kind']=='first_evidence')
        or r['label_available_at']!=(label or {}).get('available_at')
        or (r['status']=='ready_research_label')!=((label or {}).get('status')=='ready_research_label')):
        raise ValueError('Invalid M1 revision or maturity metadata')
    if r['actually_observed_fill'] is not False or r['execution_state']!=('assumed_fill' if r['status']=='ready_research_label' else 'unfilled' if r['status']=='unfilled' else 'unknown'):
        raise ValueError('M1 archive cannot claim broker execution')
    if label and label['status']=='ready_research_label' and (label['label_end_at']>r['as_of'] or label['available_at']>r['as_of']):
        raise ValueError('Unmatured M1 label cannot be ready')
    return r


class ResearchIntradayObservationStore(ResearchPriceStore):
    def initialize(self):
        if self.path.name!='v3-intraday-cash-observations.sqlite3':raise ValueError('Dedicated M1 archive filename required')
        if self.path.is_file():
            with self._connect('ro') as c:
                tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            allowed={'research_price_bar','research_sync_cursor','research_job_lease','research_job_run','research_intraday_cash_observation'}
            if tables-allowed:raise ValueError('Intraday observations cannot modify a foreign archive')
        super().initialize()
        with self._connect('rw') as c:c.executescript(SQL)

    def _save_receipt(self,receipt):
        digest=hashlib.sha256(receipt.body).hexdigest();folder=self.path.parent/'v3-intraday-original-receipts'
        if folder.is_symlink() or folder.resolve().parent!=self.path.parent:raise ValueError('Receipt folder escapes research root')
        folder.mkdir(exist_ok=True);path=folder/(digest+'.body')
        if path.is_symlink():raise ValueError('Receipt file alias rejected')
        if path.exists():
            if path.read_bytes()!=receipt.body:raise ValueError('Immutable receipt conflict')
        else:
            temporary=folder/(uuid4().hex+'.pending')
            try:
                with temporary.open('xb') as stream:stream.write(receipt.body)
                try:os.link(temporary,path)
                except FileExistsError:
                    if path.read_bytes()!=receipt.body:raise ValueError('Concurrent immutable receipt conflict')
            finally:
                if temporary.is_file() and temporary.resolve().parent==folder.resolve():temporary.unlink()
        return dict(body_sha256=digest,body_file=str(path.relative_to(self.path.parent)),
            source_url=receipt.source_url,received_at=_utc(receipt.received_at))

    def observe(self,*,signal_at,horizon,profile,as_of=None,entry_receipt=None,exit_receipt=None,execute=False,
                clock=lambda:datetime.now(timezone.utc)):
        now=clock();cutoff=now if as_of is None else as_of
        if (type(execute) is not bool or type(horizon) is not int or horizon not in (3,5)
            or cutoff!=now or not _utc(signal_at)<=_utc(cutoff)<=_utc(now)<=_utc(datetime.now(timezone.utc)) or profile is None):
            raise ValueError('Actual observation cutoff, explicit cost and mode required')
        target=intraday_target(profile)
        sample=_sha(dict(exchange='TWSE',symbol='2330',signal_at=_utc(signal_at),horizon=horizon,target=target))
        job='intraday-observe:'+sample;token=None;run=None
        if execute:
            self.initialize();token=self.claim_job(job,now=now,seconds=180)
            if token is None:return dict(status='busy',inserted=0,record=None,servable=False)
        try:
            inputs=[ResearchPriceStore(self.path.parent/name) for name in INPUTS]
            local=cutoff.astimezone(TAIPEI);minute=local.hour*60+local.minute
            phase='preopen' if minute<540 else 'regular' if minute<810 else 'closing' if minute<811 else 'postclose'
            context=dict(target=target,horizon=horizon,signal_at=_utc(signal_at),observation_day=local.date().isoformat(),
                phase=phase,calculation_sha256=calculation_fingerprint(),receipts={name:dict(sha256=hashlib.sha256(r.body).hexdigest(),
                    source_url=r.source_url,received_at=_utc(r.received_at)) for name,r in (('entry',entry_receipt),('exit',exit_receipt)) if r is not None})
            before=_fingerprint(inputs,context)
            if execute and self.checkpoint(job)==before:
                with self._connect('ro') as c:
                    old=c.execute('''SELECT record_json,record_sha256,sample_key,observation_key,signal_at,horizon,as_of,computed_at,status
                        FROM research_intraday_cash_observation WHERE sample_key=? ORDER BY as_of DESC,computed_at DESC,id DESC LIMIT 1''',(sample,)).fetchone()
                if old is None:raise ValueError('M1 checkpoint has no observation')
                saved=_decode(old[0],old[1],old[2:])
                if saved['as_of']>_utc(cutoff) or saved['computed_at']>_utc(now):raise ValueError('M1 cache cannot be read as an earlier observation')
                if saved['feature_snapshot'] is not None:
                    feature_store=ResearchFeatureStore(self.path.parent/'v3-intraday-feature-observations.sqlite3')
                    snapshot=feature_store.load_feature(exchange='TWSE',symbol='2330',prediction_at=signal_at,feature_version=FEATURE_VERSION)
                    if snapshot is None or saved['feature_snapshot']!={k:v for k,v in snapshot.items() if k!='features'}:
                        raise ValueError('M1 cached feature reference changed')
                    from market.services.research_intraday_lineage import original_minute_receipt_proofs
                    if snapshot['features']['provenance'].get('source_receipts')!=original_minute_receipt_proofs(snapshot['features'],self.path.parent):
                        raise ValueError('M1 cached original-minute provenance changed')
                for ref in saved['receipts'].values():
                    body_path=(self.path.parent/ref['body_file']).resolve()
                    if not body_path.is_relative_to(self.path.parent) or body_path.stat().st_size>5000000 or hashlib.sha256(body_path.read_bytes()).hexdigest()!=ref['body_sha256']:
                        raise ValueError('M1 cached receipt integrity mismatch')
                if _fingerprint(inputs,context)!=before:raise ValueError('M1 inputs changed during cache read')
                return dict(status=saved['status'],inserted=0,record=saved,calculation_performed=False,servable=False)
            result=assemble_intraday_cash_inputs(self.path.parent,signal_at=signal_at,horizon=horizon,as_of=cutoff,
                profile=profile,entry_receipt=entry_receipt,exit_receipt=exit_receipt)
            features=ResearchFeatureStore(self.path.parent/'v3-intraday-feature-observations.sqlite3')
            snapshot=features.load_feature(exchange='TWSE',symbol='2330',prediction_at=signal_at,feature_version=FEATURE_VERSION) if features.path.is_file() else None
            # Keep the immutable feature in its existing archive once, rather
            # than duplicating thousands of minute rows for both horizons.
            if snapshot is not None:snapshot={k:v for k,v in snapshot.items() if k!='features'}
            if _fingerprint(inputs,context)!=before:raise ValueError('Intraday sources changed during observation')
            if result['status'] not in STATES:raise ValueError('Unknown M1 observation state')
            receipts={}
            for name,receipt in (('entry',entry_receipt),('exit',exit_receipt)):
                if receipt is None:continue
                if receipt.received_at>now:raise ValueError('Future receipt acquisition')
                day=datetime.fromisoformat(result[name+'_date']).date()
                receipt.candles(day,now)
                digest=hashlib.sha256(receipt.body).hexdigest()
                receipts[name]=self._save_receipt(receipt) if execute else dict(body_sha256=digest,
                    body_file='v3-intraday-original-receipts/'+digest+'.body',source_url=receipt.source_url,received_at=_utc(receipt.received_at))
            normalized={k:v for k,v in result.items() if k!='as_of'}
            identity=dict(target_contract=target,evaluation=normalized,feature_snapshot=snapshot,receipts=receipts,
                calculation_sha256=calculation_fingerprint())
            evidence_key=_sha(identity);previous_record=None;ever_ready=False
            if self.path.is_file():
                with self._connect('ro') as c:
                    prior=c.execute('''SELECT record_json,record_sha256,sample_key,observation_key,signal_at,horizon,as_of,computed_at,status
                        FROM research_intraday_cash_observation WHERE sample_key=? ORDER BY as_of DESC,computed_at DESC,id DESC LIMIT 1''',(sample,)).fetchone()
                if prior:previous_record=_decode(prior[0],prior[1],prior[2:])
                if prior:
                    with self._connect('ro') as c:ever_ready=c.execute("SELECT 1 FROM research_intraday_cash_observation WHERE sample_key=? AND status='ready_research_label' LIMIT 1",(sample,)).fetchone() is not None
            if previous_record is not None and (previous_record['as_of']>_utc(cutoff) or previous_record['computed_at']>_utc(clock())):
                raise ValueError('M1 observation clock moved backwards; no state overwritten')
            same_latest=previous_record is not None and previous_record['evidence_key']==evidence_key
            predecessor=previous_record['observation_key'] if previous_record else None
            key=previous_record['observation_key'] if same_latest else _sha(dict(evidence_key=evidence_key,previous_observation_key=predecessor))
            record=dict(schema=SCHEMA,sample_key=sample,observation_key=key,exchange='TWSE',symbol='2330',
                signal_at=_utc(signal_at),horizon=horizon,as_of=_utc(cutoff),computed_at=_utc(clock()),status=result['status'],
                label_version=LABEL_VERSION,**identity,evidence_key=evidence_key,previous_observation_key=predecessor,
                change_kind='first_evidence' if previous_record is None else 'ready_label_withdrawal' if previous_record['status']=='ready_research_label' and result['status']!='ready_research_label' else ('ready_label_restored' if ever_ready else 'ready_label_completed') if previous_record['status']!='ready_research_label' and result['status']=='ready_research_label' else 'evidence_revision',
                label_available_at=(result['label'] or {}).get('available_at'),research_only=True,servable=False)
            mature=result.get('holding_period_mature')
            record['maturity_status']='mature' if mature is True else 'pending_maturity' if mature is False else 'unknown'
            record['execution_state']='assumed_fill' if result['status']=='ready_research_label' else 'unfilled' if result['status']=='unfilled' else 'unknown'
            record['actually_observed_fill']=False
            record['history_kind']='observed_intraday_signal' if snapshot is not None and _utc(signal_at)<=snapshot['created_at']<=_utc(signal_at+timedelta(minutes=5)) else 'readiness_audit_without_observed_signal'
            if not _utc(cutoff)<=record['computed_at']<=_utc(datetime.now(timezone.utc)):raise ValueError('Invalid actual M1 computation time')
            if same_latest:record=previous_record
            raw=_raw(record)
            if len(raw)>5_000_000:raise ValueError('Intraday record exceeds budget')
            output=dict(status=record['status'],inserted=0,record=record,calculation_performed=True,servable=False)
            if not execute:return output
            run=self.start_run(job,dict(sample_key=sample,observation_key=key),now=now,lease_token=token)
            with self._connect('rw') as c:
                c.execute('BEGIN IMMEDIATE')
                lease=c.execute('SELECT token,expires_at FROM research_job_lease WHERE job_key=?',(job,)).fetchone()
                if lease is None or lease[0]!=token or lease[1]<=_utc(clock()):raise ValueError('M1 lease expired or changed')
                previous=c.execute('''SELECT record_json,record_sha256,sample_key,observation_key,signal_at,horizon,as_of,computed_at,status
                    FROM research_intraday_cash_observation WHERE observation_key=?''',(key,)).fetchone()
                if previous:
                    saved=_decode(previous[0],previous[1],previous[2:]);output['record']=saved
                    if saved['sample_key']!=sample:raise ValueError('M1 observation identity conflict')
                else:
                    c.execute('''INSERT INTO research_intraday_cash_observation(sample_key,observation_key,signal_at,horizon,as_of,computed_at,status,record_json,record_sha256)
                        VALUES(?,?,?,?,?,?,?,?,?)''',(sample,key,_utc(signal_at),horizon,_utc(cutoff),record['computed_at'],record['status'],raw,hashlib.sha256(raw.encode()).hexdigest()))
                    output['inserted']=1
                c.execute('''INSERT INTO research_sync_cursor(job_key,checkpoint,committed_batches) VALUES(?,?,1)
                    ON CONFLICT(job_key) DO UPDATE SET checkpoint=excluded.checkpoint,committed_batches=committed_batches+1''',(job,before))
                self._finish_run(c,run,clock(),dict(status='committed' if output['inserted'] else 'unchanged_inputs',inserted=output['inserted']))
            return output
        except Exception:
            if run:self.finish_run(run,now=clock(),result=dict(status='failed',error_code='INTRADAY_OBSERVATION_FAILED'))
            raise
        finally:
            if token:self.release_job(job,token)

    def snapshot(self,*,as_of,horizon,max_records=1000,max_bytes=20_000_000):
        _utc(as_of)
        if type(horizon) is not int or horizon not in (3,5) or type(max_records) is not int or not 1<=max_records<=10000 or type(max_bytes) is not int or not 1<=max_bytes<=20_000_000:
            raise ValueError('Bounded M1 observation query required')
        if not self.path.is_file():return []
        result=[];size=0;seen={}
        with self._connect('ro') as c:
            cursor=c.execute('''SELECT SUBSTR(record_json,1,5000001),record_sha256,sample_key,observation_key,signal_at,horizon,as_of,computed_at,status
                FROM research_intraday_cash_observation WHERE horizon=? AND as_of<=? AND computed_at<=?
                ORDER BY computed_at,id LIMIT ?''',(horizon,_utc(as_of),_utc(as_of),max_records+1))
            for row in cursor:
                size+=len(row[0].encode())
                if len(result)>=max_records or size>max_bytes:raise ValueError('M1 observation budget exceeded')
                record=_decode(row[0],row[1],row[2:]);prior=record['previous_observation_key']
                if prior is not None and (prior not in seen or seen[prior]!=record['sample_key']):raise ValueError('M1 revision chain missing or belongs to another signal')
                seen[record['observation_key']]=record['sample_key']
                result.append(dict(record=record,record_sha256=row[1]))
        return result
