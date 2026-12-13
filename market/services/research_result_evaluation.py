"""Bounded realized-result work, independently of model training or publication."""
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
import sqlite3
import re

from market.services.research_price_store import _utc
from market.services.research_settlement_inputs import build_realized_inputs, settlement_price_source
from market.services.research_shadow_inputs import FEATURE_VERSION, TAIPEI
from market.services.research_target_contracts import decode_profile, validate_cash_target


def evaluate_results(prices, calendars, actions, evidence, features, predictions, labels, outcomes, *,
                     exchange, action_source, constraint_source, benchmark_exchange, benchmark_symbol,
                     benchmark_source, profile=None, since=None, max_records=10000, execute=False, price_source=None,
                     clock=lambda: datetime.now(timezone.utc),symbols=()):
    """Process saved inputs and predictions; unchanged label/outcome keys reuse records.

    The default cohort is ten calendar days, bounded explicitly without silent
    truncation. Correction/coverage withdrawals are evaluated again on each run.
    An absent cohort creates no outcome/evidence archive or simulated result.
    """
    now=clock();_utc(now)
    if (not isinstance(symbols,(list,tuple)) or len(symbols)>500
        or any(not isinstance(s,str) or re.fullmatch(r'[A-Za-z0-9._-]{1,12}',s) is None for s in symbols)
        or len(set(symbols))!=len(symbols)):
        raise ValueError('Bounded explicit evaluation symbols required')
    symbol_clause=(' AND symbol IN ('+','.join('?' for _ in symbols)+')') if symbols else ''
    start=now.astimezone(TAIPEI).date()-timedelta(days=10) if since is None else since
    if (exchange not in {'TWSE','TPEX'} or type(execute) is not bool or type(max_records) is not int
            or not 1<=max_records<=10000 or type(start) is not date
            or not 0<=(now.astimezone(TAIPEI).date()-start).days<=60
            or len({store.path for store in (prices,calendars,actions,evidence,features,predictions,labels,outcomes)})!=8):
        raise ValueError('Explicit bounded evaluation cohort and eight separate archives required')
    selected_source=settlement_price_source(exchange,price_source)
    lower=_utc(datetime.combine(start,time(0),TAIPEI));cutoff=_utc(now)
    feature_keys=[];prediction_keys=[]
    if features.path.is_file():
        with features._connect('ro') as connection:
            feature_keys=connection.execute('''SELECT symbol,prediction_at FROM research_feature_snapshot
                WHERE exchange=? AND feature_version=? AND prediction_at>=? AND prediction_at<=? AND created_at<=?
                '''+symbol_clause+''' ORDER BY prediction_at,symbol LIMIT ?''',
                (exchange,FEATURE_VERSION,lower,cutoff,cutoff,*symbols,max_records+1)).fetchall()
    if predictions.path.is_file():
        with predictions._connect('ro') as connection:
            prediction_keys=connection.execute('''SELECT record_sha256 FROM research_shadow_prediction
                WHERE exchange=? AND signal_at>=? AND signal_at<=? AND created_at<=?
                '''+symbol_clause+''' ORDER BY signal_at,id LIMIT ?''',(exchange,lower,cutoff,cutoff,*symbols,max_records+1)).fetchall()
    if len(feature_keys)+len(prediction_keys)>max_records:
        raise ValueError('Evaluation cohort exceeds record budget; narrow dates explicitly')
    report=dict(version='realized-result-job-v1',exchange=exchange,as_of=cutoff,since=start.isoformat(),
        mode='execute' if execute else 'dry_run',status='no_inputs',feature_signals=len(feature_keys),
        prediction_records=len(prediction_keys),labels_inserted=0,outcomes_inserted=0,
        states={},missing={},detail_sample=[],detail_sample_limit=20,
        price_source=selected_source,requests=0,mysql_writes=0,training_performed=False,production_predictions_enabled=False)
    states=Counter();missing=Counter();price_sources_used=set()
    common=dict(exchange=exchange,action_source=action_source,constraint_source=constraint_source,
        benchmark_exchange=benchmark_exchange,benchmark_symbol=benchmark_symbol,benchmark_source=benchmark_source,
        price_source=price_source,as_of=now)

    def build(symbol, signal, horizon, settings, **cost):
        result=build_realized_inputs(prices,calendars,actions,evidence,**settings,symbol=symbol,
            signal_at=signal,horizon=horizon,**cost)
        if (result['label_options'] or {}).get('stock_bars'):
            price_sources_used.add(result['provenance']['price_source'])
        return result

    def sample(kind,symbol,signal,horizon,status,gaps):
        states[kind+':'+status]+=1;missing.update(gaps)
        if len(report['detail_sample'])<20:
            report['detail_sample'].append(dict(kind=kind,symbol=symbol,signal_at=_utc(signal),
                horizon=horizon,status=status,missing=gaps))

    def withdraw_observed(symbol,signal,horizon,reason):
        result=labels.withdraw(exchange=exchange,symbol=symbol,signal_at=signal,horizon=horizon,
            reason=reason,as_of=now,execute=execute)
        report['labels_inserted']+=result['changed']

    def withdraw_prediction(checksum,reason):
        result=outcomes.withdraw(prediction_sha256=checksum,reason=reason,as_of=now,execute=execute)
        report['outcomes_inserted']+=result['changed']

    for symbol,raw_signal in feature_keys:
        signal=datetime.fromisoformat(raw_signal)
        for horizon in (3,5):
            if profile is None:
                sample('observed',symbol,signal,horizon,'blocked_data',['observed_cost_profile_not_configured']);continue
            try:
                built=build(symbol,signal,horizon,common,profile=profile)
                if built['label_options'] is None:
                    withdraw_observed(symbol,signal,horizon,built['missing'][0])
                    sample('observed',symbol,signal,horizon,built['status'],built['missing']);continue
                result=labels.observe(features,calendars,exchange=exchange,symbol=symbol,signal_at=signal,
                    horizon=horizon,label_options=built['label_options'],as_of=now,execute=execute)
                report['labels_inserted']+=result['changed']
                gaps=list(dict.fromkeys([*built['missing'],*result.get('missing',[])]))
                reason=(result.get('record') or {}).get('missing_reason')
                if reason and reason not in gaps:gaps.append(reason)
                sample('observed',symbol,signal,horizon,result['status'],gaps)
            except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
                withdraw_observed(symbol,signal,horizon,'invalid_or_unavailable_settlement_input')
                sample('observed',symbol,signal,horizon,'blocked_data',['invalid_or_unavailable_settlement_input'])
    for (digest,) in prediction_keys:
        symbol=None;signal=now;horizon=None
        try:
            record=predictions.prediction_by_sha(digest,as_of=now)['record']
            symbol=record['symbol'];signal=datetime.fromisoformat(record['signal_at']);horizon=record['horizon']
            target=record.get('target_contract')
            from market.services.research_absolute_labels import validate_research_cash_target
            validate_research_cash_target(target)
            prediction_common=dict(common)
            if target['schema']=='exact-absolute-cash-target-v1':
                prediction_common.update(return_target='absolute_net_return',benchmark_exchange=exchange,
                    benchmark_symbol='not_used',benchmark_source='not_used')
            built=build(symbol,signal,horizon,prediction_common,profile=decode_profile(target['cost_profile']),
                initial_shares=target['initial_shares'])
            if built['label_options'] is None:
                withdraw_prediction(digest,built['missing'][0])
                sample('prediction',symbol,signal,horizon,built['status'],built['missing']);continue
            result=outcomes.settle(predictions,prediction_sha256=digest,label_options=built['label_options'],
                as_of=now,execute=execute)
            report['outcomes_inserted']+=result['changed']
            gaps=list(built['missing'])
            reason=result['record']['label']['missing_reason']
            if reason and reason not in gaps:gaps.append(reason)
            sample('prediction',symbol,signal,horizon,result['record']['status'],gaps)
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
            withdraw_prediction(digest,'invalid_prediction_target_or_settlement_input')
            sample('prediction',symbol,signal,horizon,'blocked_data',['invalid_prediction_target_or_settlement_input'])
    report.update(states=dict(states),missing=dict(missing),price_sources_used=sorted(price_sources_used),
                  status='evaluated_research_only' if states else 'no_inputs',
                  finished_at=_utc(clock()))
    return report
