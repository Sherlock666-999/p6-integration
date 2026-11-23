"""Build the first exact-cost dataset without a model or prediction ledger."""
from datetime import date,datetime,time,timedelta,timezone
import re

from market.services.research_cash_dataset import _label_consistent,partition_cash_examples
from market.services.research_cash_training import parse_cash_row
from market.services.research_price_store import _utc
from market.services.research_shadow_inputs import FEATURE_VERSION
from market.services.research_shadow_models import sha
from market.services.research_short_labels import build_short_return_label
from market.services.research_target_contracts import validate_cash_target
from market.services.research_total_return import TAIPEI
from market.services.research_shadow_outcomes import revision_order


def build_initial_cash_dataset(features,labels,*,horizon,as_of=None,target_contract=None,
                               since=None,symbols=None,max_records=1000,max_bytes=20_000_000):
    cutoff=datetime.now(timezone.utc) if as_of is None else as_of
    if (type(horizon) is not int or horizon not in {3,5} or _utc(cutoff)>_utc(datetime.now(timezone.utc))
            or type(max_records) is not int or not 1<=max_records<=10000
            or type(max_bytes) is not int or not 1<=max_bytes<=20_000_000):
        raise ValueError('Invalid initial dataset scope or limit')
    if features.path==labels.path:raise ValueError('Observed labels require a separate archive')
    if since is not None and (type(since) is not date or since>cutoff.astimezone(TAIPEI).date()):
        raise ValueError('Invalid initial cohort date')
    if symbols is not None and (not isinstance(symbols,(list,tuple)) or not 1<=len(symbols)<=500 or any(
            not isinstance(key,str) or re.fullmatch(r'(TWSE|TPEX):[A-Za-z0-9._-]{1,12}',key) is None for key in symbols)):
        raise ValueError('Initial cohort requires market:code identities within 500 symbols')
    if target_contract is not None:validate_cash_target(target_contract)
    result=dict(status='blocked_data',as_of=_utc(cutoff),document=None,excluded=[],missing=[],counts={},
                training_performed=False,production_predictions_enabled=False)
    for name,store in (('features',features),('labels',labels)):
        if not store.path.is_file():result['missing'].append('missing_'+name+'_archive')
    if result['missing']:return result
    observations=labels.snapshot(as_of=cutoff,horizon=horizon,max_records=max_records,max_bytes=max_bytes,
        signal_since=datetime.combine(since,time(0),TAIPEI) if since is not None else None,symbols=symbols)
    latest={};contracts={}
    for envelope in observations:
        record=envelope['record']
        if (record['status'] not in {'ready_research_label','pending_maturity','blocked_data'}
                or not record['signal_at']<=record['as_of']<=record['computed_at']<=_utc(cutoff)):
            raise ValueError('Observed label time chain or state mismatch')
        old=latest.get(record['sample_key']);rank=revision_order(record)
        if old is not None and rank==revision_order(old['record']) and envelope['record_sha256']!=old['record_sha256']:
            raise ValueError('Ambiguous observed label revisions')
        if old is None or rank>revision_order(old['record']):latest[record['sample_key']]=envelope
    for envelope in latest.values():
        contract=envelope['record']['target_contract'];validate_cash_target(contract);contracts[sha(contract)]=contract
    if target_contract is None:
        if len(contracts)!=1:
            result['missing'].append('no_observed_target' if not contracts else 'multiple_observed_targets_require_selection');return result
        target_contract=next(iter(contracts.values()))
    chosen=[];identities=set()
    for envelope in latest.values():
        record=envelope['record']
        if record['target_contract']!=target_contract:
            result['excluded'].append(dict(sample_key=record['sample_key'],reason='target_contract_mismatch'));continue
        if record['status']!='ready_research_label':
            result['excluded'].append(dict(sample_key=record['sample_key'],reason='latest_observed_label_not_ready'));continue
        signal=datetime.fromisoformat(record['signal_at'])
        snapshot=features.load_feature(exchange=record['exchange'],symbol=record['symbol'],prediction_at=signal,feature_version=FEATURE_VERSION)
        if snapshot is None:
            result['excluded'].append(dict(sample_key=record['sample_key'],reason='missing_original_feature'));continue
        if (record['feature_version']!=FEATURE_VERSION or snapshot['feature_sha256']!=record['feature_sha256']
                or snapshot['input_sha256']!=record['feature_input_sha256'] or snapshot['source_cutoff']!=record['source_cutoff']
                or snapshot['created_at']!=record['feature_created_at'] or snapshot['created_at']>record['computed_at']):
            raise ValueError('Observed feature provenance mismatch')
        created=datetime.fromisoformat(snapshot['created_at'])
        kind='observed_daily_signal' if signal<=created<=signal+timedelta(minutes=5) else 'reconstructed_asof_input'
        if kind!=record['history_kind']:raise ValueError('Observed/reconstructed input classification mismatch')
        row=parse_cash_row(dict(feature_evidence=snapshot['features'],label_inputs=record['inputs'],
            holding_calendar=record['holding_calendar'],label_computed_at=record['computed_at']))
        if row.target_contract()!=record['target_contract']:
            raise ValueError('Observed label target does not match retained cash inputs')
        rebuilt=build_short_return_label(**row.label_inputs,label_as_of=datetime.fromisoformat(record['as_of']))
        if rebuilt['status']!='ready_research_label' or record['label']['input_sha256']!=rebuilt['input_sha256']:
            raise ValueError('UTC observed label inputs no longer reproduce their hash')
        _label_consistent(record['label'],rebuilt)
        if type(record['label_win']) is not int or record['label_win']!=int(row.sample.net_return>0):
            raise ValueError('Observed win label mismatch')
        identity=(row.sample.symbol,row.sample.signal_date)
        if identity in identities:raise ValueError('Duplicate observed sample identity')
        identities.add(identity)
        provenance=dict(exchange=record['exchange'],symbol=record['symbol'],signal_at=record['signal_at'],
            observation_sha256=envelope['record_sha256'],feature_sha256=snapshot['feature_sha256'],history_kind=kind,
            calendar_sha256=row.calendar_sha256,label_sha256=row.label_sha256,
            source_label_input_sha256=record['label']['input_sha256'],rebuilt_label_input_sha256=rebuilt['input_sha256'])
        chosen.append((row,provenance,record['computed_at']))
    chosen.sort(key=lambda entry:(entry[0].sample.signal_date,entry[0].sample.symbol))
    result['counts']=dict(scanned_observations=len(observations),latest_observations=len(latest),unique_samples=len(chosen),
        reencoded_label_hashes=0,reconstructed_samples=sum(entry[1]['history_kind']=='reconstructed_asof_input' for entry in chosen))
    return partition_cash_examples(chosen,result,target_contract=target_contract,horizon=horizon,cutoff=cutoff,since=since,symbols=symbols,
        evidence_scope='observed_labels_without_model_dependency',construction_policy='latest_observed_signal_label_v1',
        label_rebuild_policy='utc_normalized_before_label_computation_v1')
