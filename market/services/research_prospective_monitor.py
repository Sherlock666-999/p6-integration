"""Read-only, version-bound prospective diagnostics; never a publication gate."""
from bisect import bisect_right
from datetime import datetime,timedelta
from decimal import Decimal
from pathlib import Path
import json,math,sqlite3
from statistics import mean
from market.services.research_registry import ResearchRegistry
from market.services.research_shadow import ResearchShadowStore
from market.services.research_shadow_outcomes import ResearchShadowOutcomeStore,revision_order
from market.services.research_frozen_runtime import validate_frozen_runtime
from market.services.research_price_store import _utc

SCHEMA='version-matched-prospective-monitor-v1'
PROBABILITY_BIN_BOUNDARIES=tuple(index/10 for index in range(11))
APPROVED={'2330-raw-logistic-runtime-v1','2330-C1-logistic-runtime-v1'}


def _probability_reliability(rows):
    """Fixed bins; 1.0 belongs to the last bin, empty bins have no rate."""
    bins=[[] for _ in range(10)]
    for probability, win in rows:
        index=bisect_right(PROBABILITY_BIN_BOUNDARIES[1:-1],probability)
        bins[index].append((probability,win))
    return dict(scope='version_matched_research_only',probability_method='raw_probability',
        status='descriptive_only',frozen_reference_status='not_verified',
        bins=[dict(lower=PROBABILITY_BIN_BOUNDARIES[index],upper=PROBABILITY_BIN_BOUNDARIES[index+1],
            upper_inclusive=index==9,n=len(items),
            mean_raw_probability=mean(p for p,_ in items) if items else None,
            observed_positive_fraction=mean(y for _,y in items) if items else None)
            for index,items in enumerate(bins)])


def descriptive_metrics(rows):
    """No refitting, calibration, thresholds, portfolio simulation or drift claim."""
    if not rows:return dict(status='pending_mature_evidence',n=0,metrics=None,reliability=None)
    values=[];reliability_rows=[]
    for row in rows:
        p,y,ret=row['probability'],row['win'],row['net_return']
        if (isinstance(p,bool) or not isinstance(p,(int,float)) or not math.isfinite(p) or not 0<=p<=1
                or type(y) is not int or y not in (0,1) or not isinstance(ret,Decimal) or not ret.is_finite()
                or y!=int(ret>0)):raise ValueError('Invalid matched prospective observation')
        bounded=min(1-1e-15,max(1e-15,p))
        reliability_rows.append((p,y))
        values.append(((p-y)**2,-(y*math.log(bounded)+(1-y)*math.log(1-bounded))))
    return dict(status='descriptive_only',n=len(rows),metrics=dict(
        brier=mean(v[0] for v in values),logloss=mean(v[1] for v in values),
        mean_raw_probability=mean(r['probability'] for r in rows),observed_positive_fraction=mean(r['win'] for r in rows),
        mean_conditional_net_return=str(sum((r['net_return'] for r in rows),Decimal(0))/len(rows))),
        reliability=_probability_reliability(reliability_rows),
        dependency_adjusted_interval=None,calibration_drift_verified=False,trading_advantage_verified=False,
        note='Overlapping labels; descriptive conditional cash outcomes, not independent trials or executable portfolio P&L')


def prospective_monitor(root,*,as_of):
    root=Path(root);_utc(as_of)
    output=dict(schema=SCHEMA,status='not_configured',models=[],alerts=[],inspection_limit=100,
        requests=0,mysql_writes=0,fit_calls=0,servable=False)
    config_path=root/'v3-daily-prediction-twse.json'
    if not config_path.is_file():return output
    try:
        if config_path.stat().st_size>16384:raise ValueError('Selection configuration exceeds budget')
        config=json.loads(config_path.read_text(encoding='utf-8-sig'));selected=config.get('models',[])
        if not selected:return output
        if (config.get('exchange')!='TWSE' or config.get('symbols')!=['2330'] or not 1<=len(selected)<=4
                or any(set(m)!={'model_id','version','horizon'} or m['model_id'] not in APPROVED
                    or type(m['horizon']) is not int or m['horizon'] not in (3,5) for m in selected)
                or len({(m['model_id'],m['horizon']) for m in selected})!=len(selected)):
            raise ValueError('Unknown prospective monitoring scope')
        registry=ResearchRegistry(root/'v3-model-registry.sqlite3')
        if registry.path.stat().st_size>25_000_000:raise ValueError('Registry read budget exceeded')
        runs=registry.status(prediction_at=as_of)
        predictions=ResearchShadowStore(root/'v3-prospective-predictions.sqlite3')
        outcomes=ResearchShadowOutcomeStore(root/'v3-shadow-outcomes.sqlite3')
        latest={}
        if outcomes.path.is_file():
            for entry in outcomes.snapshot(as_of=as_of,max_records=1000):
                r=entry['record'];key=r['prediction_sha256']
                if key not in latest or revision_order(r)>revision_order(latest[key]):latest[key]=r
                elif revision_order(r)==revision_order(latest[key]) and r!=latest[key]:raise ValueError('Ambiguous outcome revision')
        with predictions._connect('ro') if predictions.path.is_file() else _empty_connection() as connection:
            for identity in selected:
                run=next((r for r in runs if all(r[k]==v for k,v in identity.items())),None)
                if run is None or run['artifact_kind']!='shadow_model_json':raise ValueError('Missing immutable selected runtime')
                artifact=run['report'];validate_frozen_runtime(artifact)
                expiry=datetime.fromisoformat(artifact['expires_at'])
                effective=datetime.fromisoformat(artifact['valid_from'])
                state='expired' if as_of>=expiry else 'not_effective' if as_of<effective else 'effective'
                row=dict(**identity,status=state,expires_at=artifact['expires_at'],records_read=0,
                    pending=0,blocked=0,target_or_evidence_mismatch=0,metrics=None)
                if state!='effective' or expiry-as_of<=timedelta(days=7):output['alerts'].append('runtime_'+state+('_expires_within_7d' if state=='effective' else ''))
                hashes=[]
                if connection is not None:
                    hashes=[r[0] for r in connection.execute('''SELECT record_sha256 FROM research_shadow_prediction
                        WHERE exchange='TWSE' AND symbol='2330' AND model_id=? AND model_version=? AND horizon=?
                        AND created_at<=? ORDER BY signal_at DESC LIMIT 100''',
                        (identity['model_id'],identity['version'],identity['horizon'],_utc(as_of)))]
                comparable=[];feature_records=[]
                for checksum in hashes:
                    record=predictions.prediction_by_sha(checksum,as_of=as_of)['record'];row['records_read']+=1
                    if (record['model_artifact_sha256']!=run['artifact_sha256'] or record['model_manifest_sha256']!=run['manifest_sha256']
                            or record.get('target_contract')!=artifact['target_contract']):raise ValueError('Prediction artifact binding mismatch')
                    signal=datetime.fromisoformat(record['signal_at'])
                    if (not effective<=signal<expiry or datetime.fromisoformat(run['created_at'])>signal
                            or datetime.fromisoformat(artifact['trained_at'])>signal):
                        row['target_or_evidence_mismatch']+=1;continue
                    feature_records.append(record)
                    outcome=latest.get(checksum)
                    if outcome is None or outcome['status']=='pending_maturity':row['pending']+=1;continue
                    if outcome['status']!='settled_research':row['blocked']+=1;continue
                    label=outcome['label']
                    if (outcome.get('observation_mode')=='historical_replay' or outcome.get('eligible_for_target_matched_research_evaluation') is not True
                            or outcome.get('prediction_target_compatibility')!='matched_absolute_cash_v1'
                            or any(outcome.get(k)!=record[k] for k in ('exchange','symbol','model_id','model_version','horizon','signal_at','prediction_at'))
                            or label.get('status')!='ready_research_label' or label.get('available_at') is None
                            or label.get('label_version')!='short-absolute-net-return-raw-cash-v1'
                            or datetime.fromisoformat(outcome['as_of'])>as_of
                            or datetime.fromisoformat(label['available_at'])>as_of
                            or datetime.fromisoformat(label['label_end_at'])>as_of):
                        row['target_or_evidence_mismatch']+=1;continue
                    comparable.append(dict(probability=float(record['output']['raw_probability']),win=outcome['label_win'],net_return=Decimal(label['net_total_return'])))
                row['diagnostics']=descriptive_metrics(comparable);row['metrics']=row['diagnostics']['metrics']
                from market.services.research_feature_monitor import feature_input_monitor
                row['feature_diagnostics']=feature_input_monitor(root,artifact,feature_records,as_of=as_of)
                if row['feature_diagnostics']['status']=='incomplete_input_evidence':output['alerts'].append('prospective_feature_evidence_incomplete')
                if row['feature_diagnostics']['diagnostic_review_required']:output['alerts'].append('prospective_feature_distance_review_required')
                if row['target_or_evidence_mismatch']:output['alerts'].append('prospective_target_or_evidence_mismatch')
                if row['blocked']:output['alerts'].append('prospective_results_blocked')
                output['models'].append(row)
        output['status']='observed_research_status'
        output['alerts']=sorted(set(output['alerts']))
        return output
    except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError,StopIteration):
        return dict(output,status='unreadable_or_inconsistent_evidence',models=[],alerts=['prospective_monitor_evidence_invalid'])


class _empty_connection:
    def __enter__(self):return None
    def __exit__(self,*args):return False
