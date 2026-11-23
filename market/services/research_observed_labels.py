"""Model-free observed labels in a separate research archive, never predictions."""
from copy import deepcopy
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
import hashlib
import json

from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_shadow_inputs import FEATURE_VERSION,validate_shadow_input
from market.services.research_shadow_outcomes import _json_value,_sha,_raw
from market.services.research_cash_training import decode_cash_inputs,make_cash_training_row
from market.services.research_short_labels import build_short_return_label
from market.services.research_target_contracts import cash_target_contract
from market.services.research_total_return import TAIPEI


SCHEMA='''
CREATE TABLE IF NOT EXISTS research_observed_cash_label (
 id INTEGER PRIMARY KEY,sample_key TEXT NOT NULL,observation_key TEXT NOT NULL UNIQUE,
 exchange TEXT NOT NULL,symbol TEXT NOT NULL,signal_at TEXT NOT NULL,horizon INTEGER NOT NULL,
 as_of TEXT NOT NULL,computed_at TEXT NOT NULL,status TEXT NOT NULL,
 record_json TEXT NOT NULL,record_sha256 TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_observed_cash_scope
ON research_observed_cash_label(horizon,signal_at,as_of,computed_at);
'''


def holding_schedule(calendars,*,exchange,signal_date,horizon,as_of):
    """Read only necessary annual schedules, with an explicit 60-day bound."""
    selected=[];sources=[];cursor=signal_date;end=signal_date+timedelta(days=60)
    while cursor<=end and len(selected)<horizon+1:
        stop=min(end,date(cursor.year,12,31))
        part=calendars.sessions_as_of(exchange=exchange,since=cursor,until=stop,prediction_at=as_of)
        if part['status']!='available':
            return dict(status='missing',missing_reason='holding_calendar_missing_year',sessions=[],sources=sources)
        selected.extend(part['sessions'][:horizon+1-len(selected)]);sources.extend(part['sources'])
        cursor=stop+timedelta(days=1)
    if not selected or selected[0]!=signal_date:
        return dict(status='missing',missing_reason='signal_not_scheduled',sessions=[],sources=sources)
    if len(selected)!=horizon+1:
        return dict(status='missing',missing_reason='holding_calendar_search_limit',sessions=selected,sources=sources)
    return dict(status='available',sessions=selected,sources=sources,available_at=max(item['available_at'] for item in sources))


def _decode(raw,digest,metadata):
    if len(raw)>1_000_000 or hashlib.sha256(raw.encode()).hexdigest()!=digest:
        raise ValueError('Observed label integrity check failed')
    record=json.loads(raw)
    if (record.get('schema')!='model-free-cash-label-v1' or record.get('servable') is not False
            or record.get('research_only') is not True
            or tuple(record.get(key) for key in ('sample_key','observation_key','exchange','symbol','signal_at','horizon','as_of','computed_at','status'))!=tuple(metadata)):
        raise ValueError('Observed label metadata mismatch')
    return record


class ResearchObservedLabelStore(ResearchPriceStore):
    def initialize(self):
        with self._connect('rwc') as connection:
            tables={row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables-{'research_observed_cash_label'}:raise ValueError('Observed labels require a separate archive')
            connection.executescript(SCHEMA)

    def observe(self,features,calendars,*,exchange,symbol,signal_at,horizon,label_options,as_of=None,execute=False):
        computed=datetime.now(timezone.utc);cutoff=computed if as_of is None else as_of
        if (type(horizon) is not int or horizon not in {3,5} or type(execute) is not bool
                or _utc(signal_at)>_utc(cutoff) or _utc(cutoff)>_utc(computed)):
            raise ValueError('Invalid observed label horizon or time cutoff')
        if self.path in {features.path,calendars.path}:raise ValueError('Observed labels require a separate archive')
        result=dict(status='blocked_data',changed=False,record=None,missing=[],production_predictions_enabled=False)
        for name,store in (('features',features),('calendars',calendars)):
            if not store.path.is_file():result['missing'].append('missing_'+name+'_archive')
        if result['missing']:return result
        snapshot=features.load_feature(exchange=exchange,symbol=symbol,prediction_at=signal_at,feature_version=FEATURE_VERSION)
        if snapshot is None:
            result['missing'].append('missing_feature_snapshot');return result
        payload=snapshot['features'];validate_shadow_input(payload)
        if (payload['exchange']!=exchange or payload['symbol']!=symbol or payload['prediction_at']!=_utc(signal_at)
                or snapshot['input_sha256']!=payload['input_sha256'] or snapshot['source_cutoff']!=payload['source_cutoff']
                or snapshot['created_at']>_utc(computed)):
            raise ValueError('Observed label feature identity or receipt mismatch')
        options=deepcopy(label_options);signal_date=signal_at.astimezone(TAIPEI).date()
        if (options.get('exchange')!=exchange or options.get('symbol')!=symbol
                or options.get('horizon_sessions')!=horizon or options.get('signal_date')!=signal_date
                or 'label_as_of' in options):
            raise ValueError('Observed label input identity mismatch')
        target=cash_target_contract(options['profile'],options.get('initial_shares',1000))
        schedule=holding_schedule(calendars,exchange=exchange,signal_date=signal_date,horizon=horizon,as_of=cutoff)
        label=None;calendar=None;status='blocked_data';reason=schedule.get('missing_reason')
        if schedule['status']=='available':
            if options.get('sessions',schedule['sessions'])!=schedule['sessions']:
                raise ValueError('Observed label sessions disagree with official calendar')
            options['sessions']=schedule['sessions']
            options=decode_cash_inputs(_json_value(options))
            calendar={**schedule,'sessions':schedule['sessions'][1:]}
            label=build_short_return_label(**options,label_as_of=cutoff)
            reason=label['missing_reason']
            status=label['status']
            if status=='blocked_data' and reason.startswith('holding_period_not_matured'):status='pending_maturity'
            if status=='ready_research_label':
                if options.get('allow_unverified_execution',False) is not False:
                    raise ValueError('Observed training labels require verified execution constraints')
                make_cash_training_row(payload,options,calendar,label_computed_at=computed)
        normalized=_json_value(options)
        sample_key=_sha(dict(exchange=exchange,symbol=symbol,signal_at=_utc(signal_at),horizon=horizon,
                             feature_sha256=snapshot['feature_sha256'],target_contract=target))
        observation_key=_sha(dict(sample_key=sample_key,inputs=normalized,calendar=_json_value(calendar),status=status,reason=reason))
        stored_label=_json_value(label)
        if stored_label is not None:
            for key in ('signal_at','label_start_at','label_end_at','available_at'):
                if stored_label.get(key) is not None:stored_label[key]=_utc(datetime.fromisoformat(stored_label[key]))
        created=datetime.fromisoformat(snapshot['created_at'])
        record=dict(schema='model-free-cash-label-v1',sample_key=sample_key,observation_key=observation_key,
            exchange=exchange,symbol=symbol,signal_at=_utc(signal_at),horizon=horizon,
            as_of=_utc(cutoff),computed_at=_utc(computed),status=status,missing_reason=reason,
            history_kind='observed_daily_signal' if signal_at<=created<=signal_at+timedelta(minutes=5) else 'reconstructed_asof_input',
            feature_sha256=snapshot['feature_sha256'],feature_input_sha256=snapshot['input_sha256'],
            feature_version=FEATURE_VERSION,
            feature_created_at=snapshot['created_at'],source_cutoff=snapshot['source_cutoff'],target_contract=target,
            input_normalization='utc_before_label_computation_v1',inputs=normalized,holding_calendar=_json_value(calendar),
            label=stored_label,label_win=int(Decimal(label['net_total_return'])>0) if status=='ready_research_label' else None,
            research_only=True,servable=False)
        raw=_raw(record)
        if len(raw)>1_000_000:raise ValueError('Observed label record limit exceeded')
        if execute:
            self.initialize()
            with self._connect('rw') as connection:
                connection.execute('BEGIN IMMEDIATE')
                old=connection.execute('''SELECT record_json,record_sha256,sample_key,observation_key,exchange,symbol,
                    signal_at,horizon,as_of,computed_at,status FROM research_observed_cash_label WHERE observation_key=?''',(observation_key,)).fetchone()
                if old:
                    saved=_decode(old[0],old[1],old[2:])
                    if any(saved[field]!=record[field] for field in ('feature_sha256','feature_input_sha256',
                            'feature_created_at','feature_version','source_cutoff','target_contract')):
                        raise ValueError('Immutable observed label provenance changed')
                    return dict(result,status=saved['status'],record=saved)
                fields=('sample_key','observation_key','exchange','symbol','signal_at','horizon','as_of','computed_at','status')
                connection.execute('''INSERT INTO research_observed_cash_label
                    (sample_key,observation_key,exchange,symbol,signal_at,horizon,as_of,computed_at,status,record_json,record_sha256)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)''',(*[record[key] for key in fields],raw,hashlib.sha256(raw.encode()).hexdigest()))
        return dict(result,status=status,changed=execute,record=record)

    def snapshot(self,*,as_of,horizon,max_records=1000,max_bytes=20_000_000,signal_since=None,symbols=None):
        if (type(horizon) is not int or horizon not in {3,5} or type(max_records) is not int or not 1<=max_records<=10000
                or type(max_bytes) is not int or not 1<=max_bytes<=20_000_000):
            raise ValueError('Invalid observed label snapshot limit')
        records=[];size=0
        scope='';args=[_utc(as_of),horizon,_utc(signal_since) if signal_since is not None else '0000']
        if symbols is not None:
            if not isinstance(symbols,(list,tuple)) or not 1<=len(symbols)<=500:
                raise ValueError('Invalid observed cohort symbol limit')
            scope=" AND exchange||':'||symbol IN ("+','.join('?' for _ in symbols)+')'
            args.extend(symbols)
        args.append(max_records+1)
        with self._connect('ro') as connection:
            cursor=connection.execute('''SELECT SUBSTR(record_json,1,1000001),record_sha256,sample_key,observation_key,
                exchange,symbol,signal_at,horizon,as_of,computed_at,status FROM research_observed_cash_label
                WHERE computed_at<=? AND horizon=? AND signal_at>=?'''+scope+
                ' ORDER BY as_of DESC,computed_at DESC,id DESC LIMIT ?',args)
            for raw,digest,*metadata in cursor:
                if len(records)==max_records:raise ValueError('Observed label snapshot record limit exceeded')
                size+=len(raw.encode('utf-8'))
                if size>max_bytes:raise ValueError('Observed label snapshot byte limit exceeded')
                records.append(dict(record=_decode(raw,digest,metadata),record_sha256=digest))
        return records
