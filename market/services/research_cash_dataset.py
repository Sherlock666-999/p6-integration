"""Deterministic archive-to-training assembly; no providers or model fitting."""
from collections import defaultdict
from copy import deepcopy
from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal
import hashlib
import json
import re

from market.services.research_cash_training import parse_cash_row,encode_cash_row
from market.services.research_price_store import _utc
from market.services.research_shadow_inputs import FEATURE_VERSION
from market.services.research_shadow_models import sha,audit_shadow_training
from market.services.research_shadow_outcomes import _json_value
from market.services.research_short_labels import build_short_return_label
from market.services.research_target_contracts import cash_target_contract,decode_profile,validate_cash_target
from market.services.research_total_return import TAIPEI


def _label_consistent(source,rebuilt):
    # Original label hashes may encode a provider's non-UTC timezone. New labels
    # are rebuilt from the retained UTC inputs; neither old hashes nor rows change.
    for key in ('exchange','symbol','horizon_sessions','entry_date','exit_date','label_version',
                'cost_profile_version','initial_shares','final_shares','execution_constraints',
                'source_price_basis','distribution_policy','execution_status'):
        if source.get(key)!=rebuilt.get(key):raise ValueError('Retained label identity mismatch')
    for key in ('net_total_return','gross_total_return','max_adverse_wealth_bound','cash_entitlements',
                'benchmark_total_return','net_excess_vs_frictionless_total_return_index'):
        if Decimal(source[key])!=Decimal(rebuilt[key]):raise ValueError('Retained label value mismatch')
    for side in ('buy','sell'):
        for key in ('execution_price','amount','fee','tax','cash','slippage_bps'):
            if Decimal(source['execution_cashflows'][side][key])!=Decimal(rebuilt['execution_cashflows'][side][key]):
                raise ValueError('Retained cash flow mismatch')
    for key in ('signal_at','label_start_at','label_end_at','available_at'):
        left=source[key];right=rebuilt[key]
        if _utc(datetime.fromisoformat(left) if isinstance(left,str) else left)!=_utc(datetime.fromisoformat(right) if isinstance(right,str) else right):
            raise ValueError('Retained label time mismatch')


def build_cash_dataset(*,features,calendars,shadows,outcomes,horizon,as_of=None,
                       target_contract=None,max_outcomes=1000,max_bytes=20_000_000,since=None,symbols=None):
    cutoff=datetime.now(timezone.utc) if as_of is None else as_of
    if type(horizon) is not int or horizon not in {3,5} or _utc(cutoff)>_utc(datetime.now(timezone.utc)):
        raise ValueError('Invalid dataset horizon or future cutoff')
    if (type(max_outcomes) is not int or not 1<=max_outcomes<=10000
            or type(max_bytes) is not int or not 1<=max_bytes<=20_000_000):
        raise ValueError('Invalid dataset source limit')
    if len({store.path for store in (features,calendars,shadows,outcomes)})!=4:
        raise ValueError('Dataset sources require separate archives')
    if target_contract is not None:validate_cash_target(target_contract)
    if since is not None and (type(since) is not date or since>cutoff.astimezone(TAIPEI).date()):
        raise ValueError('Invalid predefined cohort start date')
    if symbols is not None and (not isinstance(symbols,(list,tuple)) or not symbols or any(
            not isinstance(key,str) or re.fullmatch(r'(TWSE|TPEX):[A-Za-z0-9._-]{1,12}',key) is None for key in symbols)):
        raise ValueError('Cohort symbols require qualified market:code identities')
    result=dict(status='blocked_data',as_of=_utc(cutoff),document=None,excluded=[],missing=[],counts={},
                training_performed=False,production_predictions_enabled=False)
    for name,store in (('features',features),('calendars',calendars),('shadows',shadows),('outcomes',outcomes)):
        if not store.path.is_file():result['missing'].append('missing_'+name+'_archive')
    if result['missing']:return result
    observations=outcomes.snapshot(as_of=cutoff,max_records=max_outcomes,max_bytes=max_bytes,
        computed_since=datetime.combine(since,time(0),TAIPEI) if since else None)
    latest={}
    for observation in observations:
        item=observation['record'];key=item['prediction_sha256']
        if (item['status'] not in {'pending_maturity','blocked_data','settled_research'}
                or not item['prediction_at']<=item['as_of']<=item['computed_at']<=_utc(cutoff)):
            raise ValueError('Invalid outcome state or time chain')
        rank=(item['as_of'],item['computed_at'])
        old=latest.get(key)
        if old and rank==(old['record']['as_of'],old['record']['computed_at']) and old['record_sha256']!=observation['record_sha256']:
            raise ValueError('Ambiguous simultaneous outcome revisions')
        if old is None or rank>(old['record']['as_of'],old['record']['computed_at']):latest[key]=observation
    scoped=[entry for entry in latest.values() if entry['record']['horizon']==horizon
        and (since is None or datetime.fromisoformat(entry['record']['signal_at']).astimezone(TAIPEI).date()>=since)
        and (symbols is None or entry['record']['exchange']+':'+entry['record']['symbol'] in symbols)]
    contracts={}
    for entry in scoped:
        options=entry['record']['inputs']
        contract=cash_target_contract(decode_profile(options['profile']),options.get('initial_shares',1000))
        contracts[sha(contract)]=contract
    result['counts'].update(scanned_outcomes=len(observations),latest_predictions=len(scoped),duplicate_samples=0)
    if target_contract is None:
        if len(contracts)!=1:
            result['missing'].append('no_target_contract' if not contracts else 'multiple_target_contracts_require_selection')
            return result
        target_contract=next(iter(contracts.values()))
    groups=defaultdict(list);unavailable=set()
    for entry in scoped:
        item=entry['record'];digest=item['prediction_sha256'];options=deepcopy(item['inputs'])
        actual=cash_target_contract(decode_profile(options['profile']),options.get('initial_shares',1000))
        if actual!=target_contract:
            result['excluded'].append(dict(prediction_sha256=digest,reason='target_contract_mismatch'));continue
        prediction=shadows.prediction_by_sha(digest,as_of=cutoff)['record']
        identity=(prediction['exchange'],prediction['symbol'],prediction['signal_at'],prediction['horizon'])
        if tuple(item[key] for key in ('exchange','symbol','signal_at','horizon'))!=identity:
            raise ValueError('Outcome and prediction identities disagree')
        if item['status']!='settled_research':
            unavailable.add(identity)
            result['excluded'].append(dict(prediction_sha256=digest,reason='latest_outcome_not_settled'));continue
        snapshot=features.load_feature(exchange=identity[0],symbol=identity[1],prediction_at=datetime.fromisoformat(identity[2]),feature_version=FEATURE_VERSION)
        if snapshot is None:
            unavailable.add(identity);result['excluded'].append(dict(prediction_sha256=digest,reason='missing_original_feature'));continue
        if (snapshot['feature_sha256']!=prediction['feature_sha256'] or snapshot['input_sha256']!=prediction['input_sha256']
                or snapshot['source_cutoff']!=prediction['source_cutoff']
                or not prediction['signal_at']<=snapshot['created_at']<=prediction['prediction_at']):
            raise ValueError('Original prediction feature provenance mismatch')
        label=item['label'];start=date.fromisoformat(label['entry_date']);end=date.fromisoformat(label['exit_date'])
        if item['input_sha256']!=label['input_sha256']:raise ValueError('Retained input hash metadata mismatch')
        calendar=calendars.sessions_as_of(exchange=identity[0],since=date.fromisoformat(options['signal_date'])+timedelta(days=1),
            until=end,prediction_at=datetime.fromisoformat(item['as_of']))
        if calendar['status']!='available':
            unavailable.add(identity);result['excluded'].append(dict(prediction_sha256=digest,reason='missing_holding_calendar'));continue
        options.pop('label_as_of',None)
        options['sessions']=[options['signal_date'],*[day.isoformat() for day in calendar['sessions']]]
        options['stock_bars']=[bar for bar in options['stock_bars'] if start<=date.fromisoformat(bar['trade_date'])<=end]
        options['benchmark_bars']=[bar for bar in options['benchmark_bars'] if date.fromisoformat(bar['trade_date']) in {start,end}]
        row=parse_cash_row(dict(feature_evidence=snapshot['features'],label_inputs=options,
            holding_calendar=_json_value(calendar),label_computed_at=item['computed_at']))
        rebuilt=build_short_return_label(**row.label_inputs,label_as_of=datetime.fromisoformat(item['as_of']))
        if rebuilt['status']!='ready_research_label':raise ValueError('Retained inputs no longer reproduce a complete label')
        _label_consistent(label,rebuilt)
        if type(item['label_win']) is not int or item['label_win']!=int(row.sample.net_return>0):
            raise ValueError('Retained win label mismatch')
        provenance=dict(exchange=identity[0],symbol=identity[1],signal_at=identity[2],prediction_sha256=digest,
            outcome_sha256=entry['record_sha256'],feature_sha256=snapshot['feature_sha256'],
            calendar_sha256=row.calendar_sha256,label_sha256=row.label_sha256,
            source_label_input_sha256=label['input_sha256'],rebuilt_label_input_sha256=rebuilt['input_sha256'])
        groups[identity].append((row,provenance,item['computed_at']))
    chosen=[]
    for identity,entries in groups.items():
        if identity in unavailable:continue
        if len({(row.label_sha256,row.input_sha256,row.calendar_sha256) for row,_,_ in entries})!=1:
            result['excluded'].append(dict(identity=list(identity),reason='conflicting_duplicate_sample_evidence'));continue
        result['counts']['duplicate_samples']+=len(entries)-1
        chosen.append(min(entries,key=lambda entry:(entry[2],entry[1]['prediction_sha256'])))
    chosen.sort(key=lambda entry:(entry[0].sample.signal_date,entry[0].sample.symbol))
    result['counts']['unique_samples']=len(chosen)
    result['counts']['reencoded_label_hashes']=sum(entry[1]['source_label_input_sha256']!=entry[1]['rebuilt_label_input_sha256'] for entry in chosen)
    return partition_cash_examples(chosen,result,target_contract=target_contract,horizon=horizon,cutoff=cutoff,since=since,symbols=symbols)


def partition_cash_examples(chosen,result,*,target_contract,horizon,cutoff,since=None,symbols=None,
        evidence_scope='retained_prospective_outcomes_not_initial_bootstrap',
        construction_policy='latest_knowledge_then_computation_one_stock_signal_v1',
        label_rebuild_policy='verified_values_reencoded_from_retained_utc_inputs_v1'):
    """Shared fixed chronological split; no fitting, holdout selection or weights."""
    dates=sorted({entry[0].sample.signal_date for entry in chosen})
    number=max(10,(len(dates)+4)//5)
    while number<len(dates) and sum(entry[0].sample.signal_date in dates[-number:] for entry in chosen)<30:number+=1
    if number>=len(dates):
        result['missing'].append('insufficient_chronological_training_calibration');return result
    boundary=dates[-number]
    calibration=[entry for entry in chosen if entry[0].sample.signal_date>=boundary]
    training=[entry for entry in chosen if entry[0].sample.signal_date<boundary and entry[0].sample.exit_date<boundary]
    result['counts'].update(training=len(training),calibration=len(calibration),purged_samples=len(chosen)-len(training)-len(calibration))
    if (len(training)<100 or len(calibration)<30 or len({entry[0].sample.signal_date for entry in training})<20):
        result['missing'].append('insufficient_purged_training_calibration');return result
    audit=audit_shadow_training([entry[0] for entry in training],[entry[0] for entry in calibration],horizon=horizon,
        trained_at=cutoff,valid_from=cutoff,expires_at=cutoff+timedelta(days=7))
    document=dict(schema='observed-shadow-training-cash-v1',horizon=horizon,target_contract=target_contract,
        cohort=dict(signal_since=since.isoformat() if since else None,symbols=sorted(set(symbols)) if symbols else None),
        construction_policy=construction_policy,label_rebuild_policy=label_rebuild_policy,evidence_scope=evidence_scope,
        split_policy='last_20pct_dates_min10dates_min30rows_then_exit_date_purge_v1',
        data_as_of=max(_utc(entry[0].label_available_at) for entry in [*training,*calibration]),
        input_manifest=[entry[1] for entry in [*training,*calibration]],
        training=[encode_cash_row(entry[0]) for entry in training],calibration=[encode_cash_row(entry[0]) for entry in calibration])
    encoded=json.dumps(document,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')
    if len(encoded)>5_000_000:raise ValueError('Training dataset byte limit exceeded; select a predefined smaller cohort')
    result.update(status='ready',document=document,dataset_sha256=hashlib.sha256(encoded).hexdigest(),audit=audit)
    return result
