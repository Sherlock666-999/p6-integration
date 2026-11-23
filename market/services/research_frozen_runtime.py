"""Versioned research runtime wrapping an immutable, already-fitted report.

This is not a release certificate. No fit, forecast backdating, cost extension,
or conversion of absolute returns into benchmark-relative returns is performed.
"""
from datetime import datetime,timedelta,date
import json,hashlib
from market.services.daily_forecast_research import FEATURE_NAMES
from market.services.research_model_artifacts import _model_value,_number
from market.services.research_absolute_labels import validate_absolute_cash_target
from market.services.research_probability import probability_output

SCHEMA='daily-prospective-frozen-absolute-v1'


def _sha(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def wrap_frozen_report(run,*,valid_from,expires_at,forward_cost_review=None):
    if run['artifact_kind']!='evaluation_report' or run['status']!='research_only':
        raise ValueError('Retained research evaluation report required')
    report=run['report']
    # Full parent bytes let readers verify source weights, scope and immutable
    # registry identity; no executable pickle or external artifact is loaded.
    if _sha(report)!=run['artifact_sha256']:raise ValueError('Parent report integrity failure')
    artifact=dict(schema=SCHEMA,status='research_only',product='post_close_next_open',
        horizon=run['horizon'],feature_names=list(FEATURE_NAMES),trained_at=report['trained_models']['frozen_at'],
        valid_from=valid_from.isoformat(),expires_at=expires_at.isoformat(),parent=report,
        parent_artifact_sha256=run['artifact_sha256'],parent_manifest_sha256=run['manifest_sha256'],
        target_contract=report['target_contract'],instrument_scope=[['TWSE','2330']],probability_method='raw_probability',
        feature_policy='price_only_mask_volume',research_only=True,servable=False)
    if forward_cost_review is not None:
        from market.services.research_forward_costs import extend_absolute_target
        artifact['target_contract']=extend_absolute_target(report['target_contract'],forward_cost_review)
        artifact['forward_cost_review']=forward_cost_review
    validate_frozen_runtime(artifact)
    return artifact


def validate_frozen_runtime(artifact):
    p=artifact['parent'];f=p['trained_models']
    challenger=(p.get('schema')=='2330-fixed-C1-finalist-v1' and p.get('model_id')=='2330-strong-regularization-finalist-v1'
                and p.get('confirmation_both_primary_metrics_improved') is True)
    baseline=(p.get('schema')=='2330-reconstructed-price-cash-research-v1' and p.get('model_id')=='2330-raw-logistic-probability-v1'
                and p.get('probability_method')=='raw_probability')
    if (artifact.get('schema')!=SCHEMA or artifact.get('status')!='research_only'
        or artifact.get('servable') is not False or artifact.get('research_only') is not True
        or artifact.get('product')!='post_close_next_open' or type(artifact.get('horizon')) is not int
        or artifact['horizon'] not in (3,5) or artifact['horizon']!=p['horizon']
        or artifact['feature_names']!=list(FEATURE_NAMES) or f['feature_names']!=list(FEATURE_NAMES)
        or artifact['probability_method']!='raw_probability' or not (baseline or challenger)
        or artifact['feature_policy']!='price_only_mask_volume' or not f.get('volume_excluded')
        or artifact.get('instrument_scope')!=[['TWSE','2330']]
        or p.get('MODEL_TRAINABLE') is not True or p.get('BACKTEST_ELIGIBLE') is not False
        or p.get('FULLY_VALIDATED') is not False or p.get('servable') is not False
        or _sha(p)!=artifact['parent_artifact_sha256']):
        raise ValueError('Invalid frozen absolute research runtime provenance or scope')
    if 'forward_cost_review' in artifact:
        from market.services.research_forward_costs import extend_absolute_target
        expected=extend_absolute_target(p['target_contract'],artifact['forward_cost_review'])
        if artifact['target_contract']!=expected:raise ValueError('Forward target not equivalent to reviewed parent economics')
    elif artifact['target_contract']!=p['target_contract']:
        raise ValueError('Parent target changed without reviewed extension')
    validate_absolute_cash_target(artifact['target_contract'])
    json.dumps(artifact,allow_nan=False)
    trained,start,end=[datetime.fromisoformat(artifact[k]) for k in ('trained_at','valid_from','expires_at')]
    if 'forward_cost_review' in artifact and datetime.fromisoformat(artifact['forward_cost_review']['reviewed_at'])>start:
        raise ValueError('Do not backdate runtime before the actual cost review')
    if any(x.utcoffset() is None for x in (trained,start,end)) or not trained<=start<end<=start+timedelta(days=31):
        raise ValueError('Invalid frozen runtime effective window')
    if artifact['trained_at']!=f['frozen_at']:raise ValueError('Do not rewrite actual training time')
    if p['counts']['training']<100 or p['counts']['calibration_diagnostic' if challenger else 'calibration']<30:
        raise ValueError('Retained cohort too small')
    if challenger:
        if f.get('training_parameters')!=dict(logistic_l2=5,ridge_l2=10) or f.get('calibration_status')!='uncalibrated_raw_research_only' or p.get('evaluated_2026') is not False:
            raise ValueError('Challenger differs from the fixed non-2026 research protocol')
    else:
        for key in ('training','validation','calibration','test'):
            window=p['periods'][key]
            if date.fromisoformat(window['first'])>date.fromisoformat(window['last']):raise ValueError('Invalid retained split')
    for name in ('logistic','ridge_return','ridge_adverse'):_model_value(f[name],[0.0]*len(FEATURE_NAMES))


def predict_frozen_runtime(artifact,*,features,prediction_at):
    validate_frozen_runtime(artifact)
    if not datetime.fromisoformat(artifact['valid_from'])<=prediction_at<datetime.fromisoformat(artifact['expires_at']):
        raise ValueError('Frozen runtime not effective at this signal')
    if not isinstance(features,dict) or set(features)!=set(FEATURE_NAMES):raise ValueError('Feature schema mismatch')
    profile=artifact['target_contract']['cost_profile']
    if not date.fromisoformat(profile['valid_from'])<=prediction_at.date()<=date.fromisoformat(profile['valid_through']):
        raise ValueError('Frozen cash cost window expired; no silent extension')
    values=[_number(features[k]) for k in FEATURE_NAMES]
    values[-2:]=[0.0,1.0]  # Match the certified training policy; raw snapshot stays intact.
    frozen=artifact['parent']['trained_models']
    output=probability_output(_model_value(frozen['logistic'],values),input_kind='logit')
    adverse=_model_value(frozen['ridge_adverse'],values)
    return dict(probability=format(output['probability'],'.17g'),raw_probability=format(output['raw_probability'],'.17g'),
        calibrated_probability=None,probability_method='raw_probability',
        expected_net_return=format(_model_value(frozen['ridge_return'],values),'.17g'),
        max_adverse_proxy=format(min(0.0,adverse),'.17g'),raw_adverse_regression=format(adverse,'.17g'),
        risk_method='ridge_historical_adverse_proxy_not_a_quantile',validation_status='research_only',
        feature_policy=artifact['feature_policy'],cost_calendar_preflight_required=True,servable=False)
