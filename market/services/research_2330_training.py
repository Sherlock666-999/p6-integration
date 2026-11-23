"""First 2330 reconstructed-price research experiment using existing estimators.

No production model promotion, MySQL, market requests, invented fills or
portfolio equity curve. Exact observed-price cash labels retain their own target.
"""
from datetime import date,datetime,time,timezone
from decimal import Decimal
import hashlib,json,math
from pathlib import Path

from market.services.daily_forecast_research import (FEATURE_NAMES,ForecastSample,_standardizer,
    _fit_logistic,_fit_ridge,_fit_calibrator,_logit,_sigmoid,_metrics)
from market.services.research_absolute_labels import build_absolute_realized_inputs,absolute_cash_target_contract
from market.services.research_2330_capital import Composite2330Actions,COMPOSITE_SOURCE
from market.services.research_2330_tradability import ReviewedCashEvidence,SOURCE as CONSTRAINT_SOURCE
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_features import ResearchFeatureStore
from market.services.research_observed_labels import ResearchObservedLabelStore
from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_public_price_reconstruction import VERSION as FEATURE_VERSION,review_public_price_rule,reconstruct_public_prices
from market.services.research_qualification import assess_stock_cash_label
from market.services.research_registry import ResearchRegistry
from market.services.research_shadow_models import sha
from market.services.research_shadow_outcomes import _json_value as _cash_json_value,_raw
from market.services.research_target_contracts import decode_profile
from market.services.research_price_store import PriceObservation
from market.services.research_total_return import TAIPEI
from market.services.research_observed_labels import _decode

MODEL_ID='2330-reconstructed-public-price-cash-v1'
RECIPE='2330-2022-24-train-2025-validation-calibration-2026-exposed-historical-evaluation-v1'


def _json_value(value):
    """ML metrics allow finite floats; the exact cash serializer stays strict."""
    if type(value) is float:
        if not math.isfinite(value):raise ValueError('Nonfinite research metric')
        return value
    if isinstance(value,dict):return {key:_json_value(item) for key,item in value.items()}
    if isinstance(value,(list,tuple)):return [_json_value(item) for item in value]
    return _cash_json_value(value)


def chronological_partition(records,all_sessions,*,horizon):
    """Fixed year split, 20% of 2025 for calibration, five-session embargo."""
    if horizon not in (3,5) or type(horizon) is not int:raise ValueError('Separate 3/5 horizons required')
    ordered=sorted(records,key=lambda r:r['signal_date'])
    if len({r['signal_date'] for r in ordered})!=len(ordered):raise ValueError('Duplicate signal sample')
    train=[r for r in ordered if date(2022,1,1)<=r['signal_date']<=date(2024,12,31)]
    year2025=[r for r in ordered if r['signal_date'].year==2025]
    test=[r for r in ordered if date(2026,1,1)<=r['signal_date']<=date(2026,11,20)]
    count=max(30,math.ceil(len(year2025)*.2))
    validation,calibration=year2025[:-count],year2025[-count:]
    if not all((train,validation,calibration,test)):raise ValueError('All predeclared temporal periods required')
    def purge(rows,boundary):
        previous=[d for d in all_sessions if d<boundary]
        if len(previous)<5:raise ValueError('Five official embargo sessions unavailable')
        cutoff=previous[-5]
        return [r for r in rows if r['exit_date']<cutoff]
    clean_train=purge(train,validation[0]['signal_date'])
    clean_validation=purge(validation,calibration[0]['signal_date'])
    clean_calibration=purge(calibration,test[0]['signal_date'])
    if len(clean_train)<100 or len(clean_calibration)<30 or len(clean_validation)<20 or len(test)<20:
        raise ValueError('Original minimum training/calibration or evaluation count not met')
    return dict(training=clean_train,validation=clean_validation,calibration=clean_calibration,test=test,
        purged=dict(training=len(train)-len(clean_train),validation=len(validation)-len(clean_validation),
                    calibration=len(calibration)-len(clean_calibration)),embargo_sessions=5)


def conditional_metrics(rows):
    result=_metrics(rows)
    for old,new in [('observed_net_win_rate','conditional_label_positive_rate'),
                    ('observed_net_win_rate_moving_block_bootstrap_95','conditional_label_positive_rate_block95'),
                    ('mean_net_return','mean_conditional_cash_label_return'),
                    ('mean_net_return_moving_block_bootstrap_95','mean_conditional_cash_label_return_block95'),
                    ('selected_probability_ge_0_60','conditional_label_subset_probability_ge_0_60')]:
        if old in result:result[new]=result.pop(old)
    result.update(metrics_scope='verified conditional open/close cash labels, not broker/strategy performance',
                  strategy_win_rate=None,strategy_max_drawdown=None,backtest_eligible=False)
    return _json_value(result)


def _persist_observation(store,record):
    """Use the existing model-free ledger schema; keep the experiment isolated."""
    encoded=_raw(record);digest=hashlib.sha256(encoded.encode()).hexdigest()
    fields=('sample_key','observation_key','exchange','symbol','signal_at','horizon','as_of','computed_at','status')
    with store._connect('rw') as con:
        con.execute('BEGIN IMMEDIATE')
        old=con.execute('SELECT record_json,record_sha256,sample_key,observation_key,exchange,symbol,signal_at,horizon,as_of,computed_at,status FROM research_observed_cash_label WHERE observation_key=?',(record['observation_key'],)).fetchone()
        if old is not None:
            previous=_decode(old[0],old[1],old[2:])
            stable=lambda r:{k:v for k,v in r.items() if k not in {'as_of','computed_at'}}
            if stable(previous)!=stable(record):raise ValueError('Retained model-free observation conflict')
            return False
        con.execute('INSERT INTO research_observed_cash_label (sample_key,observation_key,exchange,symbol,signal_at,horizon,as_of,computed_at,status,record_json,record_sha256) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
            (*[record[k] for k in fields],encoded,digest))
    return True


def prepare_real_records(root,audit_path,*,execute=False):
    root=Path(root).resolve();work=root/'work';audit_path=Path(audit_path).resolve()
    if not audit_path.is_relative_to(work) or not audit_path.parent.name.startswith('v3-2330-qualification-after-'):
        raise ValueError('Actual bounded 2330 source audit required')
    audit=json.loads(audit_path.read_text(encoding='utf-8'))
    if (audit['phase']!='after' or audit.get('repair_stage')!='full' or audit['signal_dates']!=1183
            or audit['audited_signal_horizon_rows']!=2366):raise ValueError('Complete real cohort audit required')
    if hashlib.sha256((work/'v3_2330_qualification_audit.py').read_bytes()).hexdigest()!=audit['audit_program_sha256']:
        raise ValueError('Audit implementation changed; rerun audit')
    for name,digest in audit['input_sha256'].items():
        if name=='v3-model-registry.sqlite3':continue
        if hashlib.sha256((work/name).read_bytes()).hexdigest()!=digest:
            raise ValueError('Research data changed since qualification: '+name)
    source=audit_path.parent/'signals.jsonl'
    if source.stat().st_size>100_000_000 or hashlib.sha256(source.read_bytes()).hexdigest()!=audit['signals_sha256']:
        raise ValueError('Audit row integrity or size failure')
    selected=[]
    with source.open(encoding='utf-8') as f:
        for line in f:
            record=json.loads(line)
            if record['qualification']['MODEL_TRAINABLE']:selected.append(record)
    profile=decode_profile(audit['cost_profile']);asof=datetime.fromisoformat(audit['checked_at'])
    rule=review_public_price_rule(work/'v3-2330-disclosure-2021-receipt.json')
    calendars=ResearchCalendarStore(work/'v3-calendar-observations.sqlite3')
    prices=ResearchPriceStore(work/'v3-cached-price-observations.sqlite3')
    actions=Composite2330Actions(work/'v3-corporate-actions.sqlite3')
    evidence=ReviewedCashEvidence(work/'v3-return-evidence.sqlite3')
    features=ResearchFeatureStore(work/'v3-2330-historical-feature-observations.sqlite3')
    labels=ResearchObservedLabelStore(work/'v3-2330-reconstructed-cash-labels.sqlite3')
    if execute:features.initialize();labels.initialize()
    output={3:[],5:[]};inserted=dict(features=0,labels=0)
    for record in selected:
        feature=record['research_feature'];horizon=record['horizon'];signal=datetime.fromisoformat(record['signal_at'])
        if feature['feature_version']!=FEATURE_VERSION or feature['evidence']['rule']!=rule:
            raise ValueError('Different historical feature/review version')
        bars=[]
        for row in feature['evidence']['original_rows']:
            bars.append(PriceObservation(*row[:4],*[datetime.fromisoformat(v) if v is not None else None for v in row[4:8]],
                row[8],*[Decimal(v) for v in row[9:13]],row[13]))
        rebuilt=reconstruct_public_prices(bars,signal_at=signal,
            expected_sessions=[date.fromisoformat(d) for d in record['feature_expected_sessions']],rule=rule)
        if rebuilt!=feature or rebuilt['status']!='ready':raise ValueError('Historical feature does not reproduce')
        inputs=build_absolute_realized_inputs(prices,calendars,actions,evidence,exchange='TWSE',symbol='2330',
            action_source=COMPOSITE_SOURCE,constraint_source=CONSTRAINT_SOURCE,profile=profile,
            signal_at=signal,horizon=horizon,as_of=asof,price_source=record['price_source'])
        if inputs['status']!='ready_inputs':raise ValueError('Retained cash inputs no longer ready')
        label=assess_stock_cash_label(**inputs['label_options'],label_as_of=asof)
        if label!=record['verified_cash_label'] or label['status']!='ready_research_label':
            raise ValueError('Exact cash label does not reproduce original source evidence')
        target=absolute_cash_target_contract(profile)
        snapshot=None
        if execute:
            inserted['features']+=features.save_feature(exchange='TWSE',symbol='2330',prediction_at=signal,feature_version=FEATURE_VERSION,
                input_sha256=feature['input_sha256'],source_cutoff=datetime.fromisoformat(feature['source_cutoff']),features=feature)
            snapshot=features.load_feature(exchange='TWSE',symbol='2330',prediction_at=signal,feature_version=FEATURE_VERSION)
            computed=_utc(datetime.now(timezone.utc))
            sample_key=sha(dict(symbol='TWSE:2330',signal_at=_utc(signal),horizon=horizon,target=target))
            observed=dict(schema='model-free-cash-label-v1',adapter_version=RECIPE,sample_key=sample_key,
                observation_key=sha(dict(sample_key=sample_key,feature=feature['input_sha256'],label=label['input_sha256'])),
                exchange='TWSE',symbol='2330',signal_at=_utc(signal),horizon=horizon,as_of=_utc(asof),computed_at=computed,
                status='ready_research_label',history_kind='reconstructed_asof_input',feature_version=FEATURE_VERSION,
                feature_sha256=snapshot['feature_sha256'],feature_input_sha256=feature['input_sha256'],feature_created_at=snapshot['created_at'],
                source_cutoff=feature['source_cutoff'],target_contract=target,inputs=_json_value(inputs['label_options']),
                holding_calendar=_json_value(inputs['provenance']['holding_calendar']),label=label,label_win=int(Decimal(label['net_total_return'])>0),
                research_only=True,servable=False)
            inserted['labels']+=_persist_observation(labels,observed)
        sample=ForecastSample('2330',signal.astimezone(TAIPEI).date(),date.fromisoformat(label['entry_date']),date.fromisoformat(label['exit_date']),
            tuple(feature['features'][key] for key in FEATURE_NAMES),Decimal(label['net_total_return']),
            Decimal(label['gross_total_return']),Decimal(label['max_adverse_wealth_bound']))
        output[horizon].append(dict(signal_date=sample.signal_date,exit_date=sample.exit_date,sample=sample,
            feature_sha256=feature['input_sha256'],label_sha256=label['input_sha256'],signal_at=_utc(signal),
            source_cutoff=feature['source_cutoff'],source_price=record['price_source']))
    sessions=[]
    for year in range(2021,2027):
        part=calendars.sessions_as_of(exchange='TWSE',since=date(year,1,1),until=date(year,12,31),prediction_at=asof)
        if part['status']!='available':raise ValueError('Official calendar required')
        sessions.extend(part['sessions'])
    return output,sessions,inserted,audit


def run_real_experiment(root,audit_path,*,execute=False):
    root=Path(root).resolve();work=root/'work'
    records,sessions,inserted,audit=prepare_real_records(root,audit_path,execute=execute)
    plan={h:chronological_partition(records[h],sessions,horizon=h) for h in (3,5)}
    if not execute:return dict(status='ready_to_fit',counts={h:{k:len(v) for k,v in p.items() if isinstance(v,list)} for h,p in plan.items()},fit_performed=False)
    registry=ResearchRegistry(work/'v3-model-registry.sqlite3');registry.initialize()
    existing=registry.status();original={(r['model_id'],r['version'],r['horizon']):(r['artifact_sha256'],r['manifest_sha256']) for r in existing}
    completed=[]
    for h,p in plan.items():
        implementation_sha=hashlib.sha256((root/'market/services/daily_forecast_research.py').read_bytes()).hexdigest()
        dataset_sha=sha(dict(records=[[r['signal_at'],r['feature_sha256'],r['label_sha256']] for r in records[h]],
            recipe=RECIPE,estimator_implementation_sha256=implementation_sha))
        version='v1-'+dataset_sha[:20]
        saved=next((r for r in existing if (r['model_id'],r['version'],r['horizon'])==(MODEL_ID,version,h)),None)
        if saved is not None:
            completed.append(dict(horizon=h,reused=True,fit_calls=0,report=saved['report']));continue
        train=[r['sample'] for r in p['training']];cal=[r['sample'] for r in p['calibration']]
        if len({s.net_return>0 for s in train})!=2 or len({s.net_return>0 for s in cal})!=2:
            raise ValueError('Both outcome classes required without changing predeclared splits')
        means,scales=_standardizer(train)
        logistic=_fit_logistic(train,means,scales);ridge=_fit_ridge(train,means,scales,'net_return')
        adverse=_fit_ridge(train,means,scales,'max_adverse')
        if any(model is None for model in (logistic,ridge,adverse)):raise ValueError('Existing estimator fit failed')
        logcal=_fit_calibrator([_logit(logistic,s) for s in cal],[float(s.net_return>0) for s in cal])
        ridgecal=_fit_calibrator([_logit(ridge,s) for s in cal],[float(s.net_return>0) for s in cal])
        if logcal is None or ridgecal is None:raise ValueError('Fixed chronological calibration failed')
        base_rate=(sum(s.net_return>0 for s in train)+.5)/(len(train)+1)
        groups={positive:[s for s in train if (s.features[1]>0)==positive] for positive in (False,True)}
        momentum={positive:(sum(s.net_return>0 for s in group)+.5)/(len(group)+1) for positive,group in groups.items()}
        frozen=dict(recipe=RECIPE,dataset_sha256=dataset_sha,model_id=MODEL_ID,version=version,horizon=h,
            estimator_implementation_sha256=implementation_sha,
            feature_version=FEATURE_VERSION,feature_names=list(FEATURE_NAMES),volume_excluded=True,
            logistic=logistic,ridge_return=ridge,ridge_adverse=adverse,logistic_calibrator=list(logcal),ridge_calibrator=list(ridgecal),
            base_rate=base_rate,momentum_group_rates={str(k):v for k,v in momentum.items()},
            frozen_at=_utc(datetime.now(timezone.utc)),research_only=True,servable=False)
        folder=work/'v3-2330-real-experiments';folder.mkdir(exist_ok=True)
        frozen_path=folder/f'{version}-{h}d-frozen.json'
        frozen_body=json.dumps(frozen,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
        if frozen_path.exists():
            # An interrupted metrics pass must preserve the pre-evaluation model.
            retained_body=frozen_path.read_bytes();retained=json.loads(retained_body)
            stable=lambda value:{k:v for k,v in value.items() if k!='frozen_at'}
            if stable(retained)!=stable(frozen):raise ValueError('Frozen experiment conflict; do not overwrite')
            frozen=retained;frozen_body=retained_body
        else:
            with frozen_path.open('xb') as stream:stream.write(frozen_body)
        metrics={};predictions=[]
        for period in ('validation','calibration','test'):
            results={name:[] for name in ('logistic','ridge_calibrated_score','training_frequency','training_momentum_frequency')}
            for record in p[period]:
                sample=record['sample'];logscore=_logit(logistic,sample);ridgescore=_logit(ridge,sample)
                probabilities=dict(logistic=_sigmoid(logcal[0]+logcal[1]*logscore),
                    ridge_calibrated_score=_sigmoid(ridgecal[0]+ridgecal[1]*ridgescore),
                    training_frequency=base_rate,training_momentum_frequency=momentum[sample.features[1]>0])
                for name,probability in probabilities.items():
                    results[name].append(dict(signal_date=sample.signal_date,probability=probability,win=int(sample.net_return>0),
                        net_return=sample.net_return,max_adverse=sample.max_adverse))
                if period=='test':
                    predictions.append(dict(symbol='2330',historical_signal_at=record['signal_at'],horizon=h,
                        entry_date=sample.entry_date.isoformat(),exit_date=sample.exit_date.isoformat(),
                        probability_research_only=format(probabilities['logistic'],'.8f'),
                        ridge_probability_research_only=format(probabilities['ridge_calibrated_score'],'.8f'),
                        expected_conditional_net_return=format(ridgescore,'.12f'),
                        expected_adverse_bound=format(_logit(adverse,sample),'.12f'),
                        observed_conditional_net_return=str(sample.net_return),observed_gross_return=str(sample.raw_return),
                        observed_adverse_bound=str(sample.max_adverse),label_win=int(sample.net_return>0),
                        feature_input_sha256=record['feature_sha256'],label_input_sha256=record['label_sha256'],
                        research_only=True,servable=False,not_original_live_prediction=True))
            metrics[period]={name:conditional_metrics(rows) for name,rows in results.items()}
        report=dict(schema='2330-reconstructed-price-cash-research-v1',status='research_only',model_id=MODEL_ID,version=version,horizon=h,
            generated_at=_utc(datetime.now(timezone.utc)),dataset_sha256=dataset_sha,frozen_model_sha256=hashlib.sha256(frozen_body).hexdigest(),
            feature_version=FEATURE_VERSION,feature_scope='price_only; aggregate volume excluded for availability evidence',
            source_audit=str(Path(audit_path).relative_to(root)),source_audit_sha256=hashlib.sha256(Path(audit_path).read_bytes()).hexdigest(),
            counts={name:len(p[name]) for name in ('training','validation','calibration','test')},purged=p['purged'],embargo_sessions=5,
            periods={name:dict(first=p[name][0]['signal_date'].isoformat(),last=p[name][-1]['signal_date'].isoformat(),
                labels_end=max(r['exit_date'] for r in p[name]).isoformat()) for name in ('training','validation','calibration','test')},
            target_contract=absolute_cash_target_contract(decode_profile(audit['cost_profile'])),
            oos=metrics['test']['logistic'],oos_sample_count=len(predictions),oos_signal_dates=len(predictions),
            baselines=dict(training_base_rate=metrics['test']['training_frequency'],momentum=metrics['test']['training_momentum_frequency']),
            metrics=metrics,predictions=predictions,trained_models=frozen,
            fit_calls=dict(logistic=1,ridge_return=1,ridge_adverse=1,calibrators=2),
            MODEL_TRAINABLE=True,BACKTEST_ELIGIBLE=False,FULLY_VALIDATED=False,
            oos_status='historical_2026_evaluation_already_exposed_not_new_blind_holdout',
            uncertainty='Existing moving-block bootstrap: 10 signal-date blocks, 500 draws; overlapping single-stock labels',
            limitations=['Not broker fills or a validated strategy win rate','No strategy equity curve/max drawdown',
                'Public-price facts reconstructed; original vintage snapshots not certified','Total-day volume excluded',
                '2026 previously used by earlier project research; no blind-test claim','Unknown/locked-limit outcomes retained in source audit, not coded as zero or losses',
                'Corporate coverage is relative to reviewed issuer/vendor source scopes','No total-return market benchmark comparison; no release approval'],
            research_only=True,servable=False,predictive_edge_verified=False)
        result_path=folder/f'{version}-{h}d-evaluation.json'
        with result_path.open('x',encoding='utf-8') as stream:json.dump(_json_value(report),stream,ensure_ascii=False,indent=2,allow_nan=False)
        manifest=dict(recipe=RECIPE,dataset_sha256=dataset_sha,source_audit_sha256=report['source_audit_sha256'],
            frozen_model_sha256=report['frozen_model_sha256'],source_qualification='MODEL_TRAINABLE only',research_only=True)
        registry.register_report(model_id=MODEL_ID,version=version,horizon=h,report=_json_value(report),manifest=manifest)
        completed.append(dict(horizon=h,reused=False,fit_calls=5,result_path=str(result_path),report=_json_value(report)))
    after={(r['model_id'],r['version'],r['horizon']):(r['artifact_sha256'],r['manifest_sha256']) for r in registry.status()}
    if any(after.get(key)!=value for key,value in original.items()):raise ValueError('An existing registry artifact changed')
    return dict(status='research_fit_completed',source_audit=str(audit_path),inserted=inserted,
        completed=completed,existing_registry_artifacts_preserved=True,research_only=True,servable=False)
