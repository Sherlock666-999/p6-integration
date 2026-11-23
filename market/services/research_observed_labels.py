"""Model-free observed labels in a separate research archive, never predictions."""
from copy import deepcopy
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
import hashlib
import json
import re

from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_shadow_inputs import FEATURE_VERSION,validate_shadow_input
from market.services.research_shadow_outcomes import _json_value,_sha,_raw,revision_order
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
    revision_order(record)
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
        if result['missing']:
            withdrawn=self.withdraw(exchange=exchange,symbol=symbol,signal_at=signal_at,horizon=horizon,
                reason=result['missing'][0],as_of=cutoff,execute=execute)
            return dict(result,changed=withdrawn['changed'])
        snapshot=features.load_feature(exchange=exchange,symbol=symbol,prediction_at=signal_at,feature_version=FEATURE_VERSION)
        if snapshot is None:
            result['missing'].append('missing_feature_snapshot')
            withdrawn=self.withdraw(exchange=exchange,symbol=symbol,signal_at=signal_at,horizon=horizon,
                reason='missing_feature_snapshot',as_of=cutoff,execute=execute)
            return dict(result,changed=withdrawn['changed'])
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
            changed,record=self._save_revision(record,evidence_key=observation_key)
            return dict(result,status=record['status'],changed=changed,record=record)
        return dict(result,status=status,changed=False,record=record)

    def _save_revision(self,record,*,evidence_key):
        """Reuse only the latest equal evidence; a restoration is a new revision.

        Legacy observation keys remain untouched and act as their evidence keys.
        Including the predecessor prevents A -> withdrawn -> A from reusing the
        first A and leaving the withdrawal as the effective latest observation.
        """
        self.initialize()
        with self._connect('rw') as connection:
            connection.execute('BEGIN IMMEDIATE')
            query='''SELECT record_json,record_sha256,sample_key,observation_key,exchange,symbol,
                signal_at,horizon,as_of,computed_at,status FROM research_observed_cash_label
                WHERE sample_key=?'''
            order=' ORDER BY as_of DESC,computed_at DESC,id DESC LIMIT 1'
            old=connection.execute(query+order,(record['sample_key'],)).fetchone()
            saved=_decode(old[0],old[1],old[2:]) if old else None
            if saved and saved.get('evidence_key',saved['observation_key'])!=evidence_key and saved['as_of']>record['as_of']:
                old=connection.execute(query+' AND as_of<=?'+order,
                    (record['sample_key'],record['as_of'])).fetchone()
                saved=_decode(old[0],old[1],old[2:]) if old else None
            if saved and saved.get('evidence_key',saved['observation_key'])==evidence_key:
                if any(saved[field]!=record[field] for field in ('feature_sha256','feature_input_sha256',
                        'feature_created_at','feature_version','source_cutoff','target_contract')):
                    raise ValueError('Immutable observed label provenance changed')
                return False,saved
            previous=saved['observation_key'] if saved else None
            revision=connection.execute('SELECT COUNT(*) FROM research_observed_cash_label WHERE sample_key=?',
                                        (record['sample_key'],)).fetchone()[0]+1
            record=dict(record,evidence_key=evidence_key,previous_observation_key=previous,revision=revision,
                observation_key=_sha(dict(evidence_key=evidence_key,previous_observation_key=previous,
                                         revision_as_of=record['as_of'],revision=revision)))
            raw=_raw(record)
            if len(raw)>1_000_000:raise ValueError('Observed label record limit exceeded')
            fields=('sample_key','observation_key','exchange','symbol','signal_at','horizon','as_of','computed_at','status')
            connection.execute('''INSERT INTO research_observed_cash_label
                (sample_key,observation_key,exchange,symbol,signal_at,horizon,as_of,computed_at,status,record_json,record_sha256)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)''',(*[record[key] for key in fields],raw,hashlib.sha256(raw.encode()).hexdigest()))
        return True,record

    def withdraw(self,*,exchange,symbol,signal_at,horizon,reason,as_of,execute=False):
        """Invalidate saved labels when current source evidence cannot be rebuilt.

        Retained inputs remain in the historical rows. This writes no new sample
        and does not invent a calendar, a maturity date, a return, or a loss.
        """
        computed=datetime.now(timezone.utc)
        if (type(execute) is not bool or type(horizon) is not int or horizon not in {3,5}
                or not _utc(signal_at)<=_utc(as_of)<=_utc(computed)
                or not isinstance(reason,str) or re.fullmatch(r'[a-z0-9_]{1,100}',reason) is None):
            raise ValueError('Invalid observed withdrawal identity, reason or cutoff')
        result=dict(status='blocked_data',changed=0)
        if not self.path.is_file():return result
        with self._connect('ro') as connection:
            rows=connection.execute('''SELECT record_json,record_sha256,sample_key,observation_key,exchange,symbol,
                signal_at,horizon,as_of,computed_at,status FROM research_observed_cash_label
                WHERE exchange=? AND symbol=? AND signal_at=? AND horizon=? AND as_of<=?
                ORDER BY as_of DESC,computed_at DESC,id DESC LIMIT 1001''',
                (exchange,symbol,_utc(signal_at),horizon,_utc(as_of))).fetchall()
        if len(rows)>1000:raise ValueError('Observed withdrawal inspection budget exceeded')
        seen=set()
        for raw,digest,*metadata in rows:
            if metadata[0] in seen:continue
            saved=_decode(raw,digest,metadata);seen.add(saved['sample_key'])
            if saved['computed_at']>_utc(computed):raise ValueError('Observed withdrawal clock moved backwards')
            record=dict(saved,as_of=_utc(as_of),computed_at=_utc(computed),status='blocked_data',
                missing_reason=reason,label=None,label_win=None,holding_calendar=None,
                source_input_status='unavailable_at_current_cutoff')
            evidence_key=_sha(dict(sample_key=saved['sample_key'],unavailable_source_reason=reason))
            if execute:
                changed,_=self._save_revision(record,evidence_key=evidence_key)
                result['changed']+=changed
        return result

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
