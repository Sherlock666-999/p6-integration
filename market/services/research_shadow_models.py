"""Separate prospective daily-model contract; never extend frozen-fold dates."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
import hashlib
import json
import re
from zoneinfo import ZoneInfo

from market.services.daily_forecast_research import (
    FEATURE_NAMES, ForecastSample, _standardizer, _fit_logistic, _fit_ridge,
    _fit_calibrator, _logit, _sigmoid,
)
from market.services.research_manifest import sample_manifest
from market.services.research_model_artifacts import _model_value, _number
from market.services.research_price_store import _utc
from market.services.trading_costs import COST_MODEL_VERSION
from market.services.research_target_contracts import EXACT_SCHEMA,EXACT_COST_VERSION,validate_cash_target

TAIPEI=ZoneInfo('Asia/Taipei')
SCHEMA='daily-prospective-shadow-v1'


def sha(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def timestamp(value):
    result=datetime.fromisoformat(value) if isinstance(value,str) else value
    _utc(result)
    return result


def check_sha(value):
    if not isinstance(value,str) or re.fullmatch('[a-f0-9]{64}',value) is None:
        raise ValueError('Shadow provenance requires SHA-256')


@dataclass(frozen=True)
class ObservedTrainingRow:
    sample: ForecastSample
    feature_available_at: datetime
    label_available_at: datetime
    input_sha256: str
    label_sha256: str
    calendar_sha256: str
    holding_sessions: tuple

    def validate(self,horizon,trained_at):
        sample=self.sample
        if not isinstance(sample,ForecastSample) or not sample.symbol:
            raise ValueError('Shadow training sample identity is missing')
        signal=datetime.combine(sample.signal_date,time(20),TAIPEI)
        close=datetime.combine(sample.exit_date,time(13,30),TAIPEI)
        if (timestamp(self.feature_available_at)>signal or timestamp(self.label_available_at)<close
                or timestamp(self.label_available_at)>trained_at or signal>=close):
            raise ValueError('Shadow training feature/label availability is invalid')
        sessions=self.holding_sessions
        if (not isinstance(sessions,tuple) or len(sessions)!=horizon
                or any(type(day) is not date for day in sessions)
                or list(sessions)!=sorted(set(sessions)) or sessions[0]!=sample.entry_date
                or sessions[-1]!=sample.exit_date or not sample.signal_date<sessions[0]):
            raise ValueError('Shadow label holding sessions do not match its horizon')
        for value in (self.input_sha256,self.label_sha256,self.calendar_sha256):
            check_sha(value)
        if len(sample.features)!=len(FEATURE_NAMES):
            raise ValueError('Shadow training feature schema mismatch')
        for value in sample.features:
            _number(value)
        for value in (sample.net_return,sample.raw_return,sample.max_adverse):
            if not isinstance(value,Decimal) or not value.is_finite():
                raise ValueError('Shadow labels require finite Decimal returns')
        if min(sample.net_return,sample.raw_return)<-1 or not -1<=sample.max_adverse<=0:
            raise ValueError('Shadow label returns are outside cash-long bounds')


def _prepare_training(training,calibration,*,horizon,trained_at,valid_from,expires_at):
    """Fit fixed existing algorithms on explicitly supplied PIT rows, no holdout.

    Timestamp/hash validation is not source certification or OOS qualification.
    Callers must join retained evidence; this routine cannot bless fake records.
    """
    if type(horizon) is not int or horizon not in {3,5}:
        raise ValueError('Shadow horizon must be 3 or 5')
    trained_at,valid_from,expires_at=map(timestamp,(trained_at,valid_from,expires_at))
    if not trained_at<=valid_from<=trained_at+timedelta(days=7) or not valid_from<expires_at<=valid_from+timedelta(days=31):
        raise ValueError('Invalid bounded prospective model lifetime')
    if len(training)<100 or len(calibration)<30 or len(training)+len(calibration)>100000:
        raise ValueError('Insufficient or oversized shadow training/calibration input')
    rows=sorted([*training,*calibration],key=lambda row:(row.sample.signal_date,row.sample.symbol))
    for row in rows:
        row.validate(horizon,trained_at)
    _target_contract(rows)
    identities=[(row.sample.symbol,row.sample.signal_date) for row in rows]
    if len(identities)!=len(set(identities)):
        raise ValueError('Duplicate or overlapping shadow training/calibration sample')
    train=sorted((row.sample for row in training),key=lambda row:(row.signal_date,row.symbol))
    cal=sorted((row.sample for row in calibration),key=lambda row:(row.signal_date,row.symbol))
    if len({row.signal_date for row in train})<20 or len({row.signal_date for row in cal})<10:
        raise ValueError('Too few independent signal dates for shadow fitting')
    if max(row.exit_date for row in train)>=min(row.signal_date for row in cal):
        raise ValueError('Training labels overlap the chronological calibration period')
    return train,cal,rows,trained_at,valid_from,expires_at


def _target_contract(rows):
    contracts=[row.target_contract() if hasattr(row,'target_contract') else None for row in rows]
    first=contracts[0]
    if any(value!=first for value in contracts):
        raise ValueError('Cannot mix different training target contracts')
    if first is not None:validate_cash_target(first)
    return first


def audit_shadow_training(training,calibration,**options):
    train,cal,rows,trained,start,end=_prepare_training(training,calibration,**options)
    result=dict(status='ready_to_fit',training_manifest=sample_manifest(train),
        calibration_manifest=sample_manifest(cal),trained_at=_utc(trained),valid_from=_utc(start),
        expires_at=_utc(end),predictive_edge_verified=False,servable=False)
    contract=_target_contract(rows)
    if contract is not None:result['target_contract']=contract
    return result


def train_shadow_model(training,calibration,*,horizon,trained_at,valid_from,expires_at):
    train,cal,rows,trained_at,valid_from,expires_at=_prepare_training(training,calibration,
        horizon=horizon,trained_at=trained_at,valid_from=valid_from,expires_at=expires_at)
    means,scales=_standardizer(train)
    contract=_target_contract(rows)
    logistic=_fit_logistic(train,means,scales)
    if logistic is None:
        raise ValueError('Shadow logistic training has only one class')
    calibrator=_fit_calibrator([_logit(logistic,row) for row in cal],[float(row.net_return>0) for row in cal])
    if calibrator is None:
        raise ValueError('Shadow chronological calibrator is unavailable')
    artifact=dict(schema=SCHEMA,status='research_only',product='post_close_next_open',
        horizon=horizon,feature_names=list(FEATURE_NAMES),trained_at=_utc(trained_at),
        valid_from=_utc(valid_from),expires_at=_utc(expires_at),
        training_window=dict(signal_from=train[0].signal_date.isoformat(),
                             signal_to=train[-1].signal_date.isoformat(),labels_end=max(row.exit_date for row in train).isoformat()),
        calibration_window=dict(signal_from=cal[0].signal_date.isoformat(),
                                signal_to=cal[-1].signal_date.isoformat(),labels_end=max(row.exit_date for row in cal).isoformat()),
        training_labels_available_until=max(_utc(row.label_available_at) for row in training),
        calibration_labels_available_until=max(_utc(row.label_available_at) for row in calibration),
        training_manifest=sample_manifest(train),calibration_manifest=sample_manifest(cal),
        provenance_sha256=sha([[row.sample.symbol,row.sample.signal_date.isoformat(),
            _utc(row.feature_available_at),_utc(row.label_available_at),row.input_sha256,
            row.label_sha256,row.calendar_sha256,[day.isoformat() for day in row.holding_sessions]] for row in rows]),
        logistic=logistic,ridge_return=_fit_ridge(train,means,scales,'net_return'),
        ridge_adverse=_fit_ridge(train,means,scales,'max_adverse'),calibrator=list(calibrator),
        training_parameters=dict(logistic_l2=0.5,ridge_l2=1.0,calibrator_l2=0.05),
        cost_model_version=COST_MODEL_VERSION,
        calibration_status='chronological_fit_not_oos_validation')
    if contract is not None:
        artifact.update(schema=EXACT_SCHEMA,cost_model_version=EXACT_COST_VERSION,target_contract=contract,
            provenance_sha256=sha(dict(row_provenance_sha256=artifact['provenance_sha256'],target_contract=contract,
                                      retained_evidence=[row.provenance_extension() for row in rows])))
    validate_shadow_model(artifact)
    return artifact


def validate_shadow_model(artifact):
    from market.services.research_frozen_runtime import SCHEMA as FROZEN_SCHEMA,validate_frozen_runtime
    if artifact.get('schema')==FROZEN_SCHEMA:
        validate_frozen_runtime(artifact)
        return
    exact=artifact.get('schema')==EXACT_SCHEMA
    if exact:validate_cash_target(artifact.get('target_contract'))
    if (artifact.get('schema') not in {SCHEMA,EXACT_SCHEMA} or artifact.get('status')!='research_only'
            or artifact.get('product')!='post_close_next_open'
            or type(artifact.get('horizon')) is not int or artifact['horizon'] not in {3,5}
            or artifact.get('feature_names')!=list(FEATURE_NAMES)
            or artifact.get('cost_model_version')!=(EXACT_COST_VERSION if exact else COST_MODEL_VERSION)
            or (not exact and 'target_contract' in artifact)
            or artifact.get('calibration_status')!='chronological_fit_not_oos_validation'):
        raise ValueError('Unsupported prospective shadow model contract')
    trained,start,end=map(timestamp,(artifact['trained_at'],artifact['valid_from'],artifact['expires_at']))
    if not trained<=start<=trained+timedelta(days=7) or not start<end<=start+timedelta(days=31):
        raise ValueError('Invalid bounded prospective model lifetime')
    for name,minimum in (('training_manifest',100),('calibration_manifest',30)):
        value=artifact[name]
        if type(value.get('count')) is not int or not minimum<=value['count']<=100000:
            raise ValueError('Shadow artifact sample manifest is incomplete')
        check_sha(value['input_sha256'])
    check_sha(artifact['provenance_sha256'])
    windows=[]
    for name in ('training_window','calibration_window'):
        value=artifact[name]
        # Parse via date objects on datetime to keep date arithmetic explicit.
        first=date.fromisoformat(value['signal_from'])
        last=date.fromisoformat(value['signal_to'])
        labels=date.fromisoformat(value['labels_end'])
        if not first<=last<labels:
            raise ValueError('Invalid shadow sample window')
        windows.append((first,last,labels))
    if windows[0][2]>=windows[1][0]:
        raise ValueError('Shadow training overlaps calibration')
    for index,name in enumerate(('training_labels_available_until','calibration_labels_available_until')):
        available=timestamp(artifact[name])
        if available<datetime.combine(windows[index][2],time(13,30),TAIPEI) or available>trained:
            raise ValueError('Shadow artifact uses immature labels')
    inputs=[0.0]*len(FEATURE_NAMES)
    for name in ('logistic','ridge_return','ridge_adverse'):
        if not isinstance(artifact.get(name),dict):
            raise ValueError('Shadow model requires all three fitted parameter sets')
        _model_value(artifact[name],inputs)
    if not isinstance(artifact.get('calibrator'),list) or len(artifact['calibrator'])!=2:
        raise ValueError('Shadow calibrator is invalid')
    for number in artifact['calibrator']:
        _number(number)
    if artifact.get('training_parameters')!=dict(logistic_l2=0.5,ridge_l2=1.0,calibrator_l2=0.05):
        raise ValueError('Shadow fixed training recipe mismatch')
    # Ensure the artifact is JSON-only, never load executable serialization.
    json.dumps(artifact,allow_nan=False)


def predict_shadow_model(artifact,*,features,prediction_at):
    from market.services.research_frozen_runtime import SCHEMA as FROZEN_SCHEMA,predict_frozen_runtime
    if artifact.get('schema')==FROZEN_SCHEMA:
        return predict_frozen_runtime(artifact,features=features,prediction_at=timestamp(prediction_at))
    validate_shadow_model(artifact)
    when=timestamp(prediction_at)
    if not timestamp(artifact['valid_from'])<=when<timestamp(artifact['expires_at']):
        raise ValueError('Prospective shadow model is not effective at this signal')
    if artifact['schema']==EXACT_SCHEMA:
        profile=artifact['target_contract']['cost_profile'];day=when.astimezone(TAIPEI).date()
        if (day<date.fromisoformat(profile['valid_from'])
                or day+timedelta(days=artifact['horizon'])>date.fromisoformat(profile['valid_through'])):
            raise ValueError('Cash target cost coverage unavailable for this signal/horizon')
    if not isinstance(features,dict) or set(features)!=set(FEATURE_NAMES):
        raise ValueError('Shadow inference feature schema mismatch')
    values=[_number(features[name]) for name in FEATURE_NAMES]
    logit=_model_value(artifact['logistic'],values)
    offset,slope=artifact['calibrator']
    probability=_sigmoid(_number(offset+slope*logit))
    expected=_model_value(artifact['ridge_return'],values)
    adverse=_model_value(artifact['ridge_adverse'],values)
    result=dict(probability=format(probability,'.17g'),expected_net_return=format(expected,'.17g'),
        max_adverse_proxy=format(min(0.0,adverse),'.17g'),raw_adverse_regression=format(adverse,'.17g'),
        risk_method='ridge_historical_adverse_proxy_not_a_quantile',
        validation_status='research_only',servable=False)
    if artifact['schema']==EXACT_SCHEMA:result['cost_calendar_preflight_required']=True
    return result
