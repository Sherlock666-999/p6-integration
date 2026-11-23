"""Reproducible M1 examples; explicitly separate from daily training schemas."""
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
import hashlib,json
from market.services.research_intraday_observations import intraday_target,calculation_fingerprint
from market.services.research_intraday_inputs import FEATURE_VERSION,FEATURE_NAMES,validate_intraday_input
from market.services.research_intraday_labels import IntradayMinuteReceipt,build_intraday_absolute_cash_label,LABEL_VERSION
from market.services.research_total_return import ReturnBar,TAIPEI
from market.services.research_corporate_actions import CorporateAction
from market.services.research_target_contracts import decode_profile
from market.services.research_shadow_outcomes import _json_value,_sha
from market.services.research_price_store import _utc,PriceObservation
from market.services.research_features import ResearchFeatureStore
from market.services.research_return_evidence import _decode as decode_return_evidence
from market.services.research_2330_tradability import SOURCE as CONSTRAINT_SOURCE


def _rebuild(record,root):
    label=record['evaluation']['label'];evidence=label['source_evidence'];target=record['target_contract']
    profile=decode_profile(target['cost_profile'])
    if target!=intraday_target(profile) or record['label_version']!=LABEL_VERSION:raise ValueError('Unknown intraday target')
    if record['calculation_sha256']!=calculation_fingerprint():raise ValueError('M1 calculator version requires explicit re-observation')
    receipts={}
    for name in ('entry','exit'):
        ref=record['receipts'][name];path=(root/ref['body_file']).resolve()
        expected=(root/'v3-intraday-original-receipts'/(ref['body_sha256']+'.body')).resolve()
        if (path!=expected or not path.is_relative_to(root) or not 0<path.stat().st_size<=5000000):raise ValueError('M1 receipt reference escaped scope')
        body=path.read_bytes()
        if hashlib.sha256(body).hexdigest()!=ref['body_sha256']:raise ValueError('M1 original receipt SHA changed')
        receipts[name]=IntradayMinuteReceipt(body,ref['source_url'],datetime.fromisoformat(ref['received_at']))
    bars=[]
    for item in evidence['raw_daily_path']:
        row=dict(item);row['trade_date']=date.fromisoformat(row['trade_date'])
        for key in ('open','high','low','close','limit_down','limit_up'):
            row[key]=Decimal(row[key]) if row[key] is not None else None
        row['available_at']=datetime.fromisoformat(row['available_at']) if row['available_at'] else None
        bars.append(ReturnBar(**row))
    by_day={}
    for raw in record['evaluation']['execution_constraint_evidence']:
        constraint=decode_return_evidence(raw)
        if (constraint.exchange,constraint.symbol,constraint.source)!=('TWSE','2330',CONSTRAINT_SOURCE) or _utc(constraint.available_at)>record['as_of']:
            raise ValueError('Invalid M1 session-constraint lineage')
        if constraint.trade_date in by_day:raise ValueError('Duplicate M1 session-constraint evidence')
        by_day[constraint.trade_date]=constraint
    originals={}
    for raw in record['evaluation']['price_observation_evidence']:
        p=PriceObservation(*raw[:4],*map(datetime.fromisoformat,raw[4:8]),raw[8],*map(Decimal,raw[9:13]),raw[13]);p.row()
        day=p.bar_start_at.astimezone(TAIPEI).date()
        if (p.exchange,p.symbol,p.timeframe,p.source)!=('TWSE','2330','D',record['evaluation']['price_source']) or p.available_at is None or _utc(p.available_at)>record['as_of']:
            raise ValueError('Invalid M1 daily-price observation lineage')
        if day in originals:raise ValueError('Duplicate M1 daily-price observation')
        originals[day]=p
    for b in bars:
        p=originals[b.trade_date];c=by_day[b.trade_date]
        expected=ReturnBar('TWSE','2330',b.trade_date,p.open,p.high,p.low,p.close,p.volume_shares,
            max(p.available_at,c.available_at),p.source,_sha(dict(price=list(p.row()),constraint=c.payload())),
            tradable=c.tradable,limit_down=c.limit_down,limit_up=c.limit_up)
        if expected!=b:raise ValueError('M1 daily price/constraint digest no longer matches saved label')
    state=dict(evidence['action_state'])
    for key in ('starts_on','ends_on'):state[key]=date.fromisoformat(state[key])
    actions=[]
    for raw in state['actions']:
        item=dict(raw);item['effective_date']=date.fromisoformat(item['effective_date'])
        for key in ('share_factor','cash_per_old_share'):item[key]=Decimal(item[key])
        for key in ('announced_at','first_seen_at','available_at'):item[key]=datetime.fromisoformat(item[key]) if item[key] else None
        actions.append(CorporateAction(**item))
    state['actions']=actions
    days=record['evaluation']['holding_calendar']['sessions']
    if days!=evidence['calendar_sessions']:raise ValueError('M1 holding calendar differs from source label')
    from market.services.research_calendar import validate_calendar_supplements
    from urllib.parse import urlsplit
    sources=record['evaluation']['holding_calendar']['sources'];closures=set();years=set();known=[]
    for source in sources:
        validate_calendar_supplements(source,as_of=datetime.fromisoformat(record['as_of']))
        url=urlsplit(source['source_url'])
        if source['exchange']!='TWSE' or url.scheme!='https' or url.hostname!='www.twse.com.tw' or url.username or url.password:
            raise ValueError('M1 holding calendar lacks its official origin')
        closures.update(date.fromisoformat(d) for d in source['closed_dates']);years.add(source['year']);known.append(source['available_at'])
    scheduled=[];cursor=date.fromisoformat(days[0]);stop=date.fromisoformat(days[-1])
    while cursor<=stop:
        if cursor.year not in years:raise ValueError('M1 holding calendar year missing')
        if cursor.weekday()<5 and cursor not in closures:scheduled.append(cursor.isoformat())
        cursor+=timedelta(days=1)
    if scheduled!=days or not known or record['evaluation']['holding_calendar']['available_at']!=max(known):
        raise ValueError('M1 holding dates are not consecutive official sessions')
    rebuilt=build_intraday_absolute_cash_label(signal_at=datetime.fromisoformat(record['signal_at']),
        actual_signal_at=datetime.fromisoformat(evidence['actual_signal_at']),sessions=[date.fromisoformat(d) for d in days],
        horizon_sessions=record['horizon'],entry_receipt=receipts['entry'],exit_receipt=receipts['exit'],stock_bars=bars,
        action_state=state,profile=profile,label_as_of=datetime.fromisoformat(record['as_of']))
    if _json_value(rebuilt)!=label:raise ValueError('M1 saved cash label does not reproduce exactly')
    return label


def build_intraday_cash_dataset(store,*,as_of,horizon,target_contract=None,max_records=1000):
    """Return verified examples only. No automatic split, fitting or publication."""
    _utc(as_of)
    if (type(horizon) is not int or horizon not in (3,5) or as_of>datetime.now(timezone.utc)
        or type(max_records) is not int or not 1<=max_records<=10000):raise ValueError('Separate observed M1 horizon and bounded query required')
    result=dict(schema='intraday-eligible-cash-examples-v1',status='blocked_data',as_of=_utc(as_of),horizon=horizon,
        feature_version=FEATURE_VERSION,feature_names=list(FEATURE_NAMES),counts={},missing=[],excluded=[],document=None,
        training_performed=False,servable=False)
    if not store.path.is_file():result['missing']=['missing_intraday_observation_archive'];return result
    entries=store.snapshot(as_of=as_of,horizon=horizon,max_records=max_records)
    latest={}
    for entry in entries:
        r=entry['record'];key=r['sample_key'];old=latest.get(key)
        if old and (r['as_of'],r['computed_at'])==(old['record']['as_of'],old['record']['computed_at']) and entry['record_sha256']!=old['record_sha256']:
            raise ValueError('Ambiguous M1 observation revisions')
        if old is None or (r['as_of'],r['computed_at'])>(old['record']['as_of'],old['record']['computed_at']):latest[key]=entry
    contracts={_sha(e['record']['target_contract']):e['record']['target_contract'] for e in latest.values()}
    result['counts']=dict(scanned_observations=len(entries),latest_samples=len(latest),eligible_examples=0,
        observed_intraday_signals=sum(e['record'].get('history_kind')=='observed_intraday_signal' for e in latest.values()),
        latest_states={state:sum(e['record']['status']==state for e in latest.values()) for state in sorted({e['record']['status'] for e in latest.values()})})
    if target_contract is None:
        if len(contracts)!=1:
            result['missing']=['no_observed_intraday_target' if not contracts else 'explicit_intraday_target_selection_required'];return result
        target_contract=next(iter(contracts.values()))
    if target_contract!=intraday_target(decode_profile(target_contract['cost_profile'])):raise ValueError('Unsupported M1 target contract')
    rows=[]
    for entry in latest.values():
        r=entry['record']
        if r['target_contract']!=target_contract:reason='target_contract_mismatch'
        elif r['status']!='ready_research_label':reason='latest_intraday_observation_not_ready'
        else:reason=None
        if reason:
            result['excluded'].append(dict(sample_key=r['sample_key'],reason=reason));continue
        reference=r['feature_snapshot']
        feature_store=ResearchFeatureStore(store.path.parent/'v3-intraday-feature-observations.sqlite3')
        signal=datetime.fromisoformat(r['signal_at'])
        if reference is None or not feature_store.path.is_file():raise ValueError('Ready M1 label has no original input snapshot')
        with feature_store._connect('ro') as c:
            size=c.execute('''SELECT LENGTH(CAST(feature_json AS BLOB)) FROM research_feature_snapshot
                WHERE exchange='TWSE' AND symbol='2330' AND prediction_at=? AND feature_version=?''',(r['signal_at'],FEATURE_VERSION)).fetchone()
        if size is None or size[0]>5000000:raise ValueError('Original M1 snapshot missing or exceeds read budget')
        snapshot=feature_store.load_feature(exchange='TWSE',symbol='2330',prediction_at=signal,feature_version=FEATURE_VERSION)
        if reference!={k:v for k,v in snapshot.items() if k!='features'}:raise ValueError('M1 original feature reference changed')
        payload=snapshot['features'];validate_intraday_input(payload,receipt_root=store.path.parent)
        # Recompute the retained feature bytes and bind their actual creation.
        raw=json.dumps(payload,sort_keys=True,separators=(',',':'),allow_nan=False)
        signal=datetime.fromisoformat(r['signal_at']);created=datetime.fromisoformat(snapshot['created_at'])
        if (hashlib.sha256(raw.encode()).hexdigest()!=snapshot['feature_sha256'] or snapshot['input_sha256']!=payload['input_sha256']
            or snapshot['source_cutoff']!=payload['source_cutoff'] or payload['prediction_at']!=r['signal_at']
            or not signal<=created<=signal+timedelta(minutes=5) or _utc(created)>r['computed_at']):
            raise ValueError('M1 prospective feature binding mismatch')
        label=_rebuild(r,store.path.parent)
        if (label['label_start_at']<=snapshot['created_at'] or label['available_at']>_utc(as_of)
            or label['label_end_at']>_utc(as_of) or label['source_evidence']['actual_signal_at']!=snapshot['created_at']
            or label['label_win']!=int(Decimal(label['net_total_return'])>0)):
            raise ValueError('M1 outcome uses future/earlier execution or a mismatched signal')
        rows.append(dict(sample_key=r['sample_key'],signal_at=r['signal_at'],actual_signal_at=snapshot['created_at'],
            label_end_at=label['label_end_at'],label_available_at=label['available_at'],observed_at=r['computed_at'],
            features=payload['features'],label_win=label['label_win'],net_total_return=label['net_total_return'],
            max_adverse_wealth_bound=label['max_adverse_wealth_bound'],observation_sha256=entry['record_sha256'],
            feature_sha256=snapshot['feature_sha256'],label_input_sha256=label['input_sha256']))
    rows.sort(key=lambda r:r['signal_at']);result['counts']['eligible_examples']=len(rows)
    if not rows:result['missing']=['no_mature_verified_intraday_examples'];return result
    document=dict(schema=result['schema'],horizon=horizon,target_contract=target_contract,
        feature_names=list(FEATURE_NAMES),examples=rows,as_of=_utc(as_of),
        split_status='explicit_frozen_training_calibration_validation_test_split_required',
        observation_dependence='multiple_signals_per_day_and_overlapping_horizons_not_independent')
    if len(json.dumps(document).encode())>5000000:raise ValueError('M1 dataset document budget exceeded')
    result.update(status='eligible_examples_only_not_training_ready',document=document,dataset_sha256=_sha(document),
        missing=['explicit_frozen_split_plan_required_use_run_intraday_research_training'])
    return result
