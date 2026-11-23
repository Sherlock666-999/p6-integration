"""Prospective research records, with strict signal/receipt/inference separation."""
from datetime import datetime,timedelta,timezone,time
import hashlib
import json
import re
from zoneinfo import ZoneInfo

from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_shadow_inputs import FEATURE_VERSION,validate_shadow_input
from market.services.research_shadow_models import predict_shadow_model,sha,timestamp

SCHEMA='''
CREATE TABLE IF NOT EXISTS research_shadow_prediction (
 id INTEGER PRIMARY KEY,exchange TEXT NOT NULL,symbol TEXT NOT NULL,
 model_id TEXT NOT NULL,model_version TEXT NOT NULL,horizon INTEGER NOT NULL,
 signal_at TEXT NOT NULL,record_json TEXT NOT NULL,record_sha256 TEXT NOT NULL,
 created_at TEXT NOT NULL,
 UNIQUE(exchange,symbol,model_id,model_version,horizon,signal_at)
);
'''


class ResearchShadowStore(ResearchPriceStore):
    def initialize(self):
        with self._connect('rwc') as connection:
            tables={row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables-{'research_shadow_prediction'}:
                raise ValueError('Prospective predictions require a separate archive')
            connection.executescript(SCHEMA)

    def _context(self,registry,features,governance,*,exchange,symbol,model_id,version,horizon,signal_at):
        observed=datetime.now(timezone.utc)
        signal=timestamp(signal_at)
        if (exchange not in {'TWSE','TPEX'} or not isinstance(symbol,str)
                or re.fullmatch('[A-Za-z0-9._-]{1,12}',symbol) is None
                or signal.astimezone(ZoneInfo('Asia/Taipei')).time()!=time(20)):
            raise ValueError('Invalid prospective daily signal identity')
        if self.path in {registry.path,features.path,governance.path}:
            raise ValueError('Prospective predictions require a separate archive')
        run=registry.load_shadow_run(model_id=model_id,version=version,horizon=horizon,signal_at=signal)
        if 'instrument_scope' in run['report'] and [exchange,symbol] not in run['report']['instrument_scope']:
            raise ValueError('Frozen research runtime is scoped to a different instrument')
        snapshot=features.load_feature(exchange=exchange,symbol=symbol,prediction_at=signal,feature_version=FEATURE_VERSION)
        if snapshot is None:
            raise ValueError('Observed prospective input snapshot is unavailable')
        payload=snapshot['features']
        if (payload.get('schema')!=FEATURE_VERSION or payload.get('status')!='ready'
                or payload.get('exchange')!=exchange or payload.get('symbol')!=symbol
                or payload.get('prediction_at')!=_utc(signal)
                or payload.get('source_cutoff')!=snapshot['source_cutoff']
                or payload.get('input_sha256')!=snapshot['input_sha256']
                or payload.get('product')!='post_close_next_open'
                or snapshot['source_cutoff'] is None
                or timestamp(snapshot['source_cutoff'])>signal
                or timestamp(snapshot['created_at'])<signal
                or timestamp(snapshot['created_at'])>observed):
            raise ValueError('Prospective snapshot identity/availability is invalid')
        # Rebuild hashes from retained inputs, not from a caller's naked vector.
        if sha(payload['provenance'])!=snapshot['input_sha256']:
            raise ValueError('Prospective input provenance hash mismatch')
        validate_shadow_input(payload)
        identity=(exchange,symbol,model_id,version,horizon,_utc(signal))
        return dict(observed_at=observed,signal=signal,run=run,snapshot=snapshot,payload=payload,identity=identity)

    @staticmethod
    def _existing(connection,context):
        identity=context['identity'];run=context['run'];snapshot=context['snapshot']
        old=connection.execute('''SELECT record_json,record_sha256,created_at FROM research_shadow_prediction
            WHERE exchange=? AND symbol=? AND model_id=? AND model_version=? AND horizon=? AND signal_at=?''',identity).fetchone()
        if not old:
            return None
        if hashlib.sha256(old[0].encode()).hexdigest()!=old[1]:
            raise ValueError('Prospective prediction integrity check failed')
        record=json.loads(old[0])
        if (record['model_artifact_sha256']!=run['artifact_sha256']
                or record['model_manifest_sha256']!=run['manifest_sha256']
                or record['feature_sha256']!=snapshot['feature_sha256']
                or record['input_sha256']!=snapshot['input_sha256']
                or tuple(record[field] for field in ('exchange','symbol','model_id','model_version','horizon','signal_at'))!=identity
                or record['prediction_at']!=old[2] or record['mode']!='prospective_shadow'
                or record['servable'] is not False
                or record.get('target_contract')!=run['report'].get('target_contract')):
            raise ValueError('Prospective prediction identity has conflicting evidence')
        return record

    @staticmethod
    def _inference_time(context,*,after=None):
        inferred=datetime.now(timezone.utc);timestamp(inferred)
        if inferred<context['observed_at'] or (after is not None and inferred<after):
            raise ValueError('Prospective inference clock moved backwards')
        signal=context['signal']
        if not signal<=inferred<=signal+timedelta(minutes=5):
            raise ValueError('Missed or future signal; do not backdate a prospective prediction')
        return inferred

    @staticmethod
    def _activation(governance,context,*,events=None):
        if events is None:events=governance.history()
        inferred=ResearchShadowStore._inference_time(context)
        signal=context['signal'];run=context['run']
        identity=context['identity']
        events=[event for event in events
                if event['intent']['identity']==dict(model_id=identity[2],version=identity[3],horizon=identity[4])]
        control=events[-1] if events else None
        if control and timestamp(control['recorded_at'])>inferred:
            raise ValueError('Prospective governance clock is in the future')
        if (not control or control['state']!='shadow' or timestamp(control['recorded_at'])>signal
                or control['artifact_sha256']!=run['artifact_sha256']
                or control['manifest_sha256']!=run['manifest_sha256']):
            raise ValueError('Prospective research shadow was not active before the signal')
        return control,inferred

    def plan(self,registry,features,governance,**options):
        context=self._context(registry,features,governance,**options)
        record=None
        if self.path.exists():
            with self._connect('ro') as connection:
                record=self._existing(connection,context)
        if record is None:
            self._activation(governance,context)
        return dict(mode='dry_run',status='existing_record' if record else 'ready',
                    signal_at=_utc(context['signal']),already_recorded=record is not None,
                    inference_performed=False,changed=False,servable=False)

    def save(self,registry,features,governance,**options):
        context=self._context(registry,features,governance,**options)
        signal=context['signal'];run=context['run']
        snapshot=context['snapshot'];payload=context['payload'];identity=context['identity']
        # Existing immutable records remain readable after expiry or control
        # loss. No new inference or governance transaction is needed to retry.
        if self.path.is_file():
            with self._connect('ro') as connection:
                record=self._existing(connection,context)
            if record is not None:return False,record
        # Fixed lock order: governance, then predictions. The outer writer
        # reservation excludes disable/rollback commits in DELETE and WAL.
        with governance.locked_history() as events:
            with self._connect('rw') as connection:
                # DELETE readers must finish before the fresh time checks;
                # otherwise a final commit could wait behind a long reader.
                connection.execute('BEGIN EXCLUSIVE')
                record=self._existing(connection,context)
                if record is not None:return False,record
                control,started=self._activation(governance,context,events=events)
                output=predict_shadow_model(run['report'],features=payload['features'],prediction_at=signal)
                inferred=self._inference_time(context,after=started)
                record=dict(exchange=identity[0],symbol=identity[1],model_id=identity[2],model_version=identity[3],horizon=identity[4],
                    signal_at=_utc(signal),prediction_at=_utc(inferred),mode='prospective_shadow',
                    model_artifact_sha256=run['artifact_sha256'],model_manifest_sha256=run['manifest_sha256'],
                    feature_sha256=snapshot['feature_sha256'],input_sha256=snapshot['input_sha256'],
                    source_cutoff=snapshot['source_cutoff'],data_as_of=payload['data_as_of'],
                    control_event_sha256=control['event_sha256'],output=output,
                    label_status='pending_maturity',validation_status='research_only',servable=False)
                if 'target_contract' in run['report']:
                    record['target_contract']=run['report']['target_contract']
                raw=json.dumps(record,sort_keys=True,separators=(',',':'),allow_nan=False)
                checked=self._inference_time(context,after=inferred)
                connection.execute('''INSERT INTO research_shadow_prediction
                    (exchange,symbol,model_id,model_version,horizon,signal_at,record_json,record_sha256,created_at)
                    VALUES (?,?,?,?,?,?,?,?,?)''',(*identity,raw,hashlib.sha256(raw.encode()).hexdigest(),_utc(inferred)))
                self._inference_time(context,after=checked)
            # Prediction commit/rollback completes before releasing governance.
        return True,record

    def prediction_by_sha(self,checksum,*,as_of):
        """Read one retained prospective prediction without creating an archive."""
        if not isinstance(checksum,str) or re.fullmatch('[a-f0-9]{64}',checksum) is None:
            raise ValueError('Prediction SHA-256 is required')
        with self._connect('ro') as connection:
            rows=connection.execute('''SELECT record_json,created_at,exchange,symbol,model_id,model_version,horizon,signal_at
                FROM research_shadow_prediction WHERE record_sha256=? AND created_at<=? LIMIT 2''',
                (checksum,_utc(as_of))).fetchall()
        if not rows:
            raise ValueError('Prospective prediction not available at cutoff')
        if len(rows)!=1:
            raise ValueError('Prospective prediction identity is ambiguous')
        raw,created,*identity=rows[0]
        if len(raw)>100000 or hashlib.sha256(raw.encode()).hexdigest()!=checksum:
            raise ValueError('Prospective prediction integrity check failed')
        record=json.loads(raw)
        fields=('exchange','symbol','model_id','model_version','horizon','signal_at')
        if (tuple(record.get(key) for key in fields)!=tuple(identity)
                or record.get('prediction_at')!=created or record.get('mode')!='prospective_shadow'
                or record.get('servable') is not False or record.get('validation_status')!='research_only'
                or type(record.get('horizon')) is not int or record['horizon'] not in {3,5}):
            raise ValueError('Prospective prediction metadata is inconsistent')
        signal=timestamp(record['signal_at']);inferred=timestamp(created)
        if 'target_contract' in record:
            from market.services.research_absolute_labels import validate_research_cash_target
            validate_research_cash_target(record['target_contract'])
        if (signal.astimezone(ZoneInfo('Asia/Taipei')).time()!=time(20)
                or not signal<=inferred<=signal+timedelta(minutes=5)):
            raise ValueError('Prediction is not a valid prospective signal')
        return dict(record=record,record_sha256=checksum,created_at=created)

    def history(self,*,as_of,limit=100):
        if type(limit) is not int or not 1<=limit<=1000:
            raise ValueError('Shadow history limit must be 1..1000')
        with self._connect('ro') as connection:
            rows=connection.execute('''SELECT record_json,record_sha256,created_at
                FROM research_shadow_prediction WHERE created_at<=? ORDER BY id DESC LIMIT ?''',(_utc(as_of),limit)).fetchall()
        result=[]
        for raw,checksum,created in rows:
            if len(raw)>100000 or hashlib.sha256(raw.encode()).hexdigest()!=checksum:
                raise ValueError('Prospective prediction integrity check failed')
            record=json.loads(raw)
            if record['prediction_at']!=created or record['mode']!='prospective_shadow' or record['servable'] is not False:
                raise ValueError('Prospective prediction metadata is inconsistent')
            result.append(dict(record=record,record_sha256=checksum,created_at=created))
        return result
