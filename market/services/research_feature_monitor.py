"""Frozen-reference input diagnostics; no fitting, threshold tuning or release gate."""
from datetime import datetime
import math,sqlite3
from statistics import mean
from market.services.daily_forecast_research import FEATURE_NAMES
from market.services.research_features import ResearchFeatureStore
from market.services.research_shadow_inputs import FEATURE_VERSION,validate_shadow_input
from market.services.research_price_store import _utc
from market.services.research_shadow_models import sha

POLICY='frozen-training-standardized-distance-v1'


def standardized_diagnostics(reference,vectors):
    """Four training scale units is a disclosed diagnostic, never a p-value."""
    names=list(FEATURE_NAMES[:-2])  # Runtime masks both volume inputs, exactly as in training.
    for key in ('means','scales'):
        values=reference[key]
        if (not isinstance(values,list) or len(values)!=len(FEATURE_NAMES)
            or any(type(v) not in (float,int) or not math.isfinite(v) for v in values)):
            raise ValueError('Invalid frozen standardizer')
    if any(v<=0 for v in reference['scales']):raise ValueError('Invalid frozen scale')
    if len(vectors)>100:raise ValueError('Monitoring vector budget exceeded')
    for vector in vectors:
        if (set(vector)!=set(FEATURE_NAMES) or any(type(v) not in (int,float) or not math.isfinite(v) for v in vector.values())):
            raise ValueError('Invalid observed feature vector')
    result=dict(policy=POLICY,status='pending_prospective_inputs' if not vectors else 'descriptive_only',
        n=len(vectors),reference='immutable_fitted_logistic_standardizer',
        reference_sha256=sha(reference),diagnostic_distance=4,features={},
        masked_features=list(FEATURE_NAMES[-2:]),statistical_drift_verified=False,
        production_gate=False,fit_calls=0,servable=False,
        limitations=['Standardized distance is not a normality assumption, p-value or calibrated alert probability.',
            'Training scales may include constant-feature fallback; no training distribution is reconstructed.',
            'A short overlapping prospective series cannot prove distribution stability or predictive advantage.'])
    for index,name in enumerate(names):
        values=[(v[name]-reference['means'][index])/reference['scales'][index] for v in vectors]
        if any(not math.isfinite(v) for v in values):raise ValueError('Standardized distance overflow')
        result['features'][name]=dict(n=len(values),mean_standardized_distance=mean(values) if values else None,
            max_absolute_distance=max(map(abs,values)) if values else None,
            above_diagnostic_distance=sum(abs(v)>4 for v in values))
    result['diagnostic_review_required']=any(v['above_diagnostic_distance'] for v in result['features'].values())
    return result


def feature_input_monitor(root,artifact,records,*,as_of):
    """Bind actual retained vectors to version-matched prospective predictions."""
    _utc(as_of)
    store=ResearchFeatureStore(root/'v3-daily-feature-observations.sqlite3')
    vectors=[];missing=0;invalid=0
    if len(records)>100:raise ValueError('Monitoring record budget exceeded')
    for record in records:
        try:
            signal=datetime.fromisoformat(record['signal_at'])
            inferred=datetime.fromisoformat(record['prediction_at'])
            if not store.path.is_file():missing+=1;continue
            snapshot=store.load_feature(exchange=record['exchange'],symbol=record['symbol'],prediction_at=signal,feature_version=FEATURE_VERSION)
            if snapshot is None:missing+=1;continue
            payload=snapshot['features']
            if (snapshot['feature_sha256']!=record['feature_sha256'] or snapshot['input_sha256']!=record['input_sha256']
                or snapshot['source_cutoff']!=record['source_cutoff'] or payload['source_cutoff']!=snapshot['source_cutoff']
                or payload['input_sha256']!=snapshot['input_sha256'] or payload['input_sha256']!=sha(payload['provenance'])
                or payload['exchange']!=record['exchange'] or payload['symbol']!=record['symbol']
                or payload['prediction_at']!=record['signal_at'] or payload['data_as_of']!=record['data_as_of']
                or not signal<=datetime.fromisoformat(snapshot['created_at'])<=inferred<=as_of):
                raise ValueError('Prospective feature binding mismatch')
            validate_shadow_input(payload)
            vectors.append(payload['features'])
        except (ValueError,KeyError,TypeError,OSError,ArithmeticError,sqlite3.Error):invalid+=1
    result=standardized_diagnostics(artifact['parent']['trained_models']['logistic'],vectors)
    result.update(records_read=len(records),missing_snapshots=missing,invalid_snapshots=invalid,
        inference_binding_verified=bool(vectors) and not (missing or invalid))
    if missing or invalid:result['status']='incomplete_input_evidence'
    return result
