"""Append-only realized outcomes, independent from predictions and formal MySQL."""
from dataclasses import asdict, is_dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import json

from market.services.research_price_store import ResearchPriceStore, _utc
from market.services.research_short_labels import build_short_return_label, LABEL_VERSION
from market.services.research_total_return import TAIPEI


SCHEMA='''
CREATE TABLE IF NOT EXISTS research_shadow_outcome (
 id INTEGER PRIMARY KEY, prediction_sha256 TEXT NOT NULL, settlement_key TEXT NOT NULL UNIQUE,
 status TEXT NOT NULL, computed_at TEXT NOT NULL, as_of TEXT NOT NULL,
 record_json TEXT NOT NULL, record_sha256 TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_shadow_outcome_prediction
ON research_shadow_outcome(prediction_sha256,computed_at);
'''


def _json_value(value):
    if is_dataclass(value): return _json_value(asdict(value))
    if isinstance(value,datetime): return _utc(value)
    if isinstance(value,date): return value.isoformat()
    if isinstance(value,Decimal):
        if not value.is_finite(): raise ValueError('Nonfinite settlement input')
        return str(value)
    if value is None or type(value) in (str,int,bool): return value
    if isinstance(value,(list,tuple)): return [_json_value(item) for item in value]
    if isinstance(value,dict) and all(isinstance(key,str) for key in value):
        return {key:_json_value(item) for key,item in value.items()}
    raise ValueError('Unsupported settlement input type')


def _raw(value):
    return json.dumps(_json_value(value),sort_keys=True,separators=(',',':'),allow_nan=False)


def _sha(value):
    return hashlib.sha256(_raw(value).encode()).hexdigest()


def _decode(raw,digest):
    if len(raw)>1_000_000 or hashlib.sha256(raw.encode()).hexdigest()!=digest:
        raise ValueError('Shadow outcome integrity check failed')
    record=json.loads(raw)
    if record.get('schema')!='prospective-outcome-v1' or record.get('servable') is not False:
        raise ValueError('Shadow outcome metadata is inconsistent')
    return record


class ResearchShadowOutcomeStore(ResearchPriceStore):
    def snapshot(self,*,as_of,max_records=1000,max_bytes=20_000_000,computed_since=None):
        """One consistent bounded SELECT; never silently truncate an archive."""
        if (type(max_records) is not int or not 1<=max_records<=10000
                or type(max_bytes) is not int or not 1<=max_bytes<=20_000_000):
            raise ValueError('Invalid outcome snapshot limit')
        result=[];used=0
        lower=_utc(computed_since) if computed_since is not None else '0000'
        if lower>_utc(as_of):raise ValueError('Invalid snapshot time range')
        with self._connect('ro') as connection:
            cursor=connection.execute('''SELECT SUBSTR(record_json,1,1000001),record_sha256,computed_at,
                prediction_sha256,settlement_key,status,as_of FROM research_shadow_outcome
                WHERE computed_at>=? AND computed_at<=? ORDER BY id DESC LIMIT ?''',(lower,_utc(as_of),max_records+1))
            for raw,digest,computed,prediction,key,status,cutoff in cursor:
                if len(result)==max_records:raise ValueError('Outcome snapshot record limit exceeded')
                used+=len(raw.encode('utf-8'))
                if used>max_bytes:raise ValueError('Outcome snapshot byte limit exceeded')
                record=_decode(raw,digest)
                if (record['computed_at']!=computed or record['prediction_sha256']!=prediction
                        or record['settlement_key']!=key or record['status']!=status or record['as_of']!=cutoff):
                    raise ValueError('Shadow outcome snapshot metadata is inconsistent')
                result.append(dict(record=record,record_sha256=digest))
        return result

    def initialize(self):
        with self._connect('rwc') as connection:
            tables={row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables-{'research_shadow_outcome'}:
                raise ValueError('Outcomes require a separate archive')
            connection.executescript(SCHEMA)

    def settle(self,shadow_store,*,prediction_sha256,label_options,as_of=None,execute=False,allow_historical_replay=False):
        computed=datetime.now(timezone.utc)
        cutoff=computed if as_of is None else as_of
        if type(execute) is not bool or _utc(cutoff)>_utc(computed):
            raise ValueError('Invalid settlement cutoff or execution flag')
        if self.path==shadow_store.path:
            raise ValueError('Outcomes require a separate archive')
        envelope=shadow_store.prediction_by_sha(prediction_sha256,as_of=cutoff)
        prediction=envelope['record']
        replay=prediction.get('mode')=='historical_replay'
        if replay and allow_historical_replay is not True:
            raise ValueError('Historical replay requires explicit opt-in, never prospective evidence')
        options=dict(label_options)
        # The pure label builder accepts label_as_of; here it must agree with the
        # actual observation cutoff, never silently override it.
        supplied=options.pop('label_as_of',None)
        if supplied is not None and _utc(supplied)!=_utc(cutoff):
            raise ValueError('Conflicting label cutoff; pass only the settlement as_of')
        if (options.get('exchange')!=prediction['exchange'] or options.get('symbol')!=prediction['symbol']
                or options.get('horizon_sessions')!=prediction['horizon']
                or options.get('signal_date')!=datetime.fromisoformat(prediction['signal_at']).astimezone(TAIPEI).date()):
            raise ValueError('Outcome input identity does not match prediction')
        if any(len(options.get(key,[]))>4000 for key in ('sessions','stock_bars','benchmark_bars')):
            raise ValueError('Settlement inputs exceed bounded research window')
        source_json=_raw(options)
        if len(source_json)>1_000_000:
            raise ValueError('Settlement inputs exceed archive record limit')
        absolute=prediction.get('target_contract',{}).get('schema')=='exact-absolute-cash-target-v1'
        if absolute:
            from market.services.research_absolute_labels import build_absolute_net_return_label
            label=build_absolute_net_return_label(**options,label_as_of=cutoff)
        else:
            label=build_short_return_label(**options,label_as_of=cutoff)
        ready=label['status']=='ready_research_label'
        reason=label['missing_reason']
        status='settled_research' if ready else ('pending_maturity' if reason.startswith('holding_period_not_matured') else 'blocked_data')
        source_sha=label.get('input_sha256') or hashlib.sha256(source_json.encode()).hexdigest()
        key=_sha(dict(prediction_sha256=prediction_sha256,label_version=label['label_version'] if absolute else LABEL_VERSION,
                      input_sha256=source_sha,status=status,missing_reason=reason))
        stored_label=_json_value(label)
        for field in ('signal_at','label_start_at','label_end_at','available_at'):
            if stored_label.get(field) is not None:
                stored_label[field]=_utc(datetime.fromisoformat(stored_label[field]))
        from market.services.research_target_contracts import cash_target_contract
        if absolute:
            from market.services.research_absolute_labels import absolute_cash_target_contract
            expected_target=absolute_cash_target_contract(options['profile'],options.get('initial_shares',1000))
        else:expected_target=cash_target_contract(options['profile'],options.get('initial_shares',1000))
        matching_target=(prediction.get('target_contract')==expected_target)
        comparable=bool(ready and matching_target and label['execution_constraints']=='supplied_source_constraints'
                        and options.get('allow_unverified_execution',False) is False)
        record=dict(schema='prospective-outcome-v1',prediction_sha256=prediction_sha256,
            settlement_key=key,exchange=prediction['exchange'],symbol=prediction['symbol'],
            model_id=prediction['model_id'],model_version=prediction['model_version'],horizon=prediction['horizon'],
            signal_at=prediction['signal_at'],prediction_at=prediction['prediction_at'],
            computed_at=_utc(computed),as_of=_utc(cutoff),status=status,label=stored_label,
            input_sha256=source_sha,inputs=_json_value(options),
            label_win=int(Decimal(label['net_total_return'])>0) if ready else None,
            prediction_target_compatibility=('matched_absolute_cash_v1' if absolute else 'matched_exact_cash_v2') if matching_target else 'not_verified',
            eligible_for_target_matched_research_evaluation=comparable,eligible_for_model_calibration=False,
            limitations=['Matching target definitions are not OOS validation.' if matching_target else
                         'Exact cash label and prediction cost targets are not contract-aligned.',
                         'Assumed opening/closing executions are not broker fills.'],
            research_only=True,servable=False)
        if replay:
            record.update(observation_mode='historical_replay',prediction_created_at=envelope['created_at'],
                          not_original_live_prediction=True,eligible_for_model_calibration=False)
        raw=_raw(record)
        if len(raw)>1_000_000:
            raise ValueError('Settlement record exceeds archive limit')
        if not execute:
            return dict(mode='dry_run',changed=False,record=record)
        self.initialize()
        with self._connect('rw') as connection:
            connection.execute('BEGIN IMMEDIATE')
            previous=connection.execute('SELECT record_json,record_sha256 FROM research_shadow_outcome WHERE settlement_key=?',(key,)).fetchone()
            if previous:
                saved=_decode(*previous)
                if saved['prediction_sha256']!=prediction_sha256 or saved['input_sha256']!=source_sha:
                    raise ValueError('Conflicting settlement identity')
                return dict(mode='saved_research_outcome',changed=False,record=saved)
            connection.execute('''INSERT INTO research_shadow_outcome
                (prediction_sha256,settlement_key,status,computed_at,as_of,record_json,record_sha256)
                VALUES (?,?,?,?,?,?,?)''',(prediction_sha256,key,status,record['computed_at'],record['as_of'],raw,
                                        hashlib.sha256(raw.encode()).hexdigest()))
        return dict(mode='saved_research_outcome',changed=True,record=record)

    def history(self,*,as_of=None,limit=100):
        if type(limit) is not int or not 1<=limit<=1000:
            raise ValueError('Outcome history limit must be 1..1000')
        with self._connect('ro') as connection:
            rows=connection.execute('''SELECT record_json,record_sha256,computed_at,prediction_sha256,settlement_key,status,as_of FROM research_shadow_outcome
                WHERE computed_at<=? ORDER BY id DESC LIMIT ?''',(_utc(datetime.now(timezone.utc) if as_of is None else as_of),limit)).fetchall()
        result=[]
        for raw,digest,computed,prediction,key,status,cutoff in rows:
            record=_decode(raw,digest)
            if (record['computed_at']!=computed or record['prediction_sha256']!=prediction
                    or record['settlement_key']!=key or record['status']!=status or record['as_of']!=cutoff):
                raise ValueError('Shadow outcome computation time is inconsistent')
            result.append(dict(record=record,record_sha256=digest))
        return result
