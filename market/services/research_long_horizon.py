"""Chronological research Ridge baseline for separately supplied PIT long samples."""

from dataclasses import asdict, dataclass
from datetime import datetime,timedelta,time
from decimal import Decimal,localcontext
import hashlib
import json
import math
from statistics import mean,pstdev

from market.services.daily_forecast_research import _solve_linear
from market.services.research_price_store import _utc
from market.services.research_total_return import TAIPEI


MODEL_VERSION="long-sector-ridge-v1"
FEATURE_NAMES=("total_return_momentum_60","monthly_revenue_yoy","net_margin_ttm",
               "financial_sector","revenue_missing","margin_missing")
MINIMUM_SAMPLES=50
MINIMUM_SIGNAL_DATES=30
MINIMUM_NONOVERLAPPING_WINDOWS=3


@dataclass(frozen=True)
class LongSample:
    exchange: str
    symbol: str
    sector_group: str
    horizon_sessions: int
    signal_at: datetime
    feature_available_at: datetime
    label_available_at: datetime
    exit_at: datetime
    features: tuple[float,...]
    net_excess_return: Decimal
    max_adverse_wealth_bound: Decimal
    feature_sha256: str
    label_input_sha256: str
    cost_profile_version: str
    label_version: str

    def validate(self):
        if self.exchange not in {"TWSE","TPEX"} or not self.symbol or self.sector_group not in {"financial","nonfinancial"}:
            raise ValueError("long sample requires market, company and sector group")
        if any(not isinstance(value,str) or not value for value in (self.cost_profile_version,self.label_version)):
            raise ValueError("long sample requires explicit cost and label policy versions")
        if type(self.horizon_sessions) is not int or self.horizon_sessions not in {126,252}:
            raise ValueError("long models cannot mix short horizons")
        signal,feature,label,exit_at=map(_utc,(self.signal_at,self.feature_available_at,self.label_available_at,self.exit_at))
        if feature>signal or not signal<exit_at<=label:
            raise ValueError("long feature or label chronology is invalid")
        if (self.signal_at.astimezone(TAIPEI).time()!=time(20) or
            (self.exit_at.astimezone(TAIPEI).date()-self.signal_at.astimezone(TAIPEI).date()).days<self.horizon_sessions):
            raise ValueError("long sample timing cannot masquerade as a short holding period")
        if len(self.features)!=len(FEATURE_NAMES) or any(isinstance(value,bool) or not isinstance(value,(int,float))
                or not math.isfinite(value) for value in self.features):
            raise ValueError("invalid long feature schema")
        if self.features[3]!=int(self.sector_group=="financial") or self.features[4] not in {0,1} or self.features[5] not in {0,1}:
            raise ValueError("invalid sector or missing-value mask")
        if self.sector_group=="financial" and (self.features[2]!=0 or self.features[5]!=1):
            raise ValueError("manufacturing margin feature is not applicable to financial sector")
        if (self.features[4] and self.features[1]!=0) or (self.features[5] and self.features[2]!=0):
            raise ValueError("missing long features require zero placeholder and explicit mask")
        if any(not isinstance(value,Decimal) or not value.is_finite()
               for value in (self.net_excess_return,self.max_adverse_wealth_bound)) or self.max_adverse_wealth_bound>0:
            raise ValueError("long return targets must be finite Decimal with nonpositive adverse bound")
        for digest in (self.feature_sha256,self.label_input_sha256):
            if not isinstance(digest,str) or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest):
                raise ValueError("long sample requires input manifests")


def _hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,default=str,allow_nan=False,separators=(",",":")).encode()).hexdigest()


def _nonoverlapping_windows(samples):
    end=None
    count=0
    for sample in sorted(samples,key=lambda row:(row.signal_at,row.exit_at,row.exchange,row.symbol)):
        if end is None or sample.signal_at>end:
            count+=1
            end=sample.exit_at
    return count


def _ridge(samples,means,scales,target):
    dimension=len(FEATURE_NAMES)+1
    gram=[[0.0]*dimension for _ in range(dimension)]
    cross=[0.0]*dimension
    for sample in samples:
        row=[1.0,*[(value-center)/scale for value,center,scale in zip(sample.features,means,scales)]]
        y=float(getattr(sample,target))
        for left in range(dimension):
            cross[left]+=row[left]*y
            for right in range(dimension):
                gram[left][right]+=row[left]*row[right]
    for column in range(1,dimension):
        gram[column][column]+=1.0
    parameters=_solve_linear(gram,cross)
    if parameters is None or any(not math.isfinite(value) for value in parameters):
        raise ValueError("long Ridge solution is unavailable")
    return {"intercept":parameters[0],"weights":parameters[1:]}


def _predict(model,parameters,features):
    return parameters["intercept"]+sum(weight*(value-center)/scale for weight,value,center,scale
        in zip(parameters["weights"],features,model["means"],model["scales"]))


def fit_long_ridge(samples,*,horizon_sessions,sector_group,training_cutoff,validation_from):
    _utc(training_cutoff)
    _utc(validation_from)
    if validation_from<training_cutoff+timedelta(days=7):
        raise ValueError("long validation requires a separate seven-calendar-day operational embargo")
    if type(horizon_sessions) is not int or horizon_sessions not in {126,252} or sector_group not in {"financial","nonfinancial"}:
        raise ValueError("invalid separate long model contract")
    train=[]
    keys=set()
    for sample in samples:
        sample.validate()
        key=(sample.exchange,sample.symbol,sample.horizon_sessions,sample.signal_at)
        if key in keys:
            raise ValueError("duplicate long sample")
        keys.add(key)
        if sample.horizon_sessions!=horizon_sessions or sample.sector_group!=sector_group:
            continue
        if sample.signal_at<training_cutoff and sample.label_available_at<training_cutoff and sample.exit_at<training_cutoff:
            train.append(sample)
    train.sort(key=lambda row:(row.signal_at,row.exchange,row.symbol))
    versions={(row.cost_profile_version,row.label_version) for row in train}
    if len(versions)>1:
        raise ValueError("long training cannot mix cost or label policy versions")
    dates=len({row.signal_at.date() for row in train})
    independent=_nonoverlapping_windows(train)
    base={"schema":MODEL_VERSION,"status":"blocked_data","servable":False,"horizon_sessions":horizon_sessions,
          "sector_group":sector_group,"training_cutoff":_utc(training_cutoff),"validation_from":_utc(validation_from),
          "training_samples":len(train),"training_signal_dates":dates,"nonoverlapping_time_windows":independent,
          "training_sha256":_hash([asdict(row) for row in train]),"feature_names":list(FEATURE_NAMES)}
    base.update(cost_profile_version=next(iter(versions))[0] if versions else None,
                label_version=next(iter(versions))[1] if versions else None)
    if len(train)<MINIMUM_SAMPLES or dates<MINIMUM_SIGNAL_DATES or independent<MINIMUM_NONOVERLAPPING_WINDOWS:
        return {**base,"missing_reason":"insufficient_mature_samples_dates_or_nonoverlapping_windows"}
    means=[mean(row.features[index] for row in train) for index in range(len(FEATURE_NAMES))]
    scales=[pstdev(row.features[index] for row in train) for index in range(len(FEATURE_NAMES))]
    scales=[value if value>1e-12 else 1.0 for value in scales]
    with localcontext() as context:
        context.prec=34
        training_mean=str(sum((row.net_excess_return for row in train),Decimal(0))/len(train))
    model={**base,"status":"research_only","means":means,"scales":scales,
           "training_labels_end":max(_utc(row.label_available_at) for row in train),
           "return_parameters":_ridge(train,means,scales,"net_excess_return"),
           "adverse_parameters":_ridge(train,means,scales,"max_adverse_wealth_bound"),
           "baselines":{"training_mean_excess":training_mean,
                        "zero_excess":"0"},"ridge_l2":"1.0","missing_reason":None}
    residuals=sorted(float(row.max_adverse_wealth_bound)-_predict(model,model["adverse_parameters"],row.features) for row in train)
    model["training_adverse_residual_10pct"]=residuals[int(0.1*(len(residuals)-1))]
    model["risk_status"]="training_residual_downside_proxy_not_calibrated_predictive_quantile"
    model["model_sha256"]=_hash(model)
    return model


def predict_long_ridge(model,*,features,signal_at,feature_available_at):
    if model.get("schema")!=MODEL_VERSION or model.get("status")!="research_only" or model.get("servable") is not False:
        raise ValueError("long model is unavailable or not a research artifact")
    if model.get("model_sha256")!=_hash({key:value for key,value in model.items() if key!="model_sha256"}):
        raise ValueError("long model integrity failure")
    signal=_utc(signal_at)
    if signal<model["validation_from"] or _utc(feature_available_at)>signal:
        raise ValueError("long prediction uses ineligible time or future features")
    if len(features)!=len(FEATURE_NAMES) or any(isinstance(value,bool) or not isinstance(value,(int,float))
                                              or not math.isfinite(value) for value in features):
        raise ValueError("invalid long prediction features")
    if (features[3]!=int(model["sector_group"]=="financial") or features[4] not in {0,1} or features[5] not in {0,1}
        or (model["sector_group"]=="financial" and (features[2]!=0 or features[5]!=1))
        or (features[4] and features[1]!=0) or (features[5] and features[2]!=0)):
        raise ValueError("long prediction sector or missing mask mismatch")
    expected=_predict(model,model["return_parameters"],features)
    adverse=min(0.0,_predict(model,model["adverse_parameters"],features)+model["training_adverse_residual_10pct"])
    if not math.isfinite(expected) or not math.isfinite(adverse):
        raise ValueError("nonfinite long prediction")
    return {"status":"research_only","servable":False,"horizon_sessions":model["horizon_sessions"],
            "estimated_net_excess_return":str(expected),"downside_residual_proxy":str(adverse),
            "risk_status":model["risk_status"],"model_sha256":model["model_sha256"],
            "profit_probability":None,"entry_confidence":"待驗證"}


def evaluate_long_ridge(model,samples,*,evaluation_as_of):
    cutoff=_utc(evaluation_as_of)
    eligible=[]
    unmatured=0
    keys=set()
    for sample in samples:
        sample.validate()
        key=sample.exchange,sample.symbol,sample.horizon_sessions,sample.signal_at
        if key in keys:
            raise ValueError("duplicate long validation sample")
        keys.add(key)
        if sample.horizon_sessions!=model["horizon_sessions"] or sample.sector_group!=model["sector_group"]:
            continue
        if _utc(sample.signal_at)<model["validation_from"]:
            continue
        if (sample.cost_profile_version,sample.label_version)!=(model["cost_profile_version"],model["label_version"]):
            raise ValueError("long validation cost or label policy does not match the frozen model")
        if _utc(sample.label_available_at)>cutoff:
            unmatured+=1
            continue
        prediction=predict_long_ridge(model,features=sample.features,signal_at=sample.signal_at,
                                      feature_available_at=sample.feature_available_at)
        eligible.append((sample,prediction))
    if not eligible:
        return {"status":"blocked_data","servable":False,"evaluated_samples":0,"unmatured_samples":unmatured,
                "missing_reason":"no_mature_long_validation_samples"}
    errors=[float(prediction["estimated_net_excess_return"])-float(sample.net_excess_return) for sample,prediction in eligible]
    training_mean=float(model["baselines"]["training_mean_excess"])
    def mse(values):
        squared=[value*value for value in values]
        if any(not math.isfinite(value) for value in squared):
            raise ValueError("nonfinite long evaluation error")
        return mean(squared)
    with localcontext() as context:
        context.prec=34
        realized=str(sum((sample.net_excess_return for sample,_ in eligible),Decimal(0))/len(eligible))
    return {"status":"research_only","servable":False,"evaluated_samples":len(eligible),"unmatured_samples":unmatured,
            "mae":mean(abs(value) for value in errors),"mse":mse(errors),
            "zero_excess_baseline_mse":mse([float(sample.net_excess_return) for sample,_ in eligible]),
            "training_mean_baseline_mse":mse([training_mean-float(sample.net_excess_return) for sample,_ in eligible]),
            "realized_mean_net_excess_return":realized,
            "nonoverlapping_validation_windows":_nonoverlapping_windows([sample for sample,_ in eligible]),
            "predicted_rows":[{"exchange":sample.exchange,"symbol":sample.symbol,"signal_at":_utc(sample.signal_at),
                               "prediction":prediction,"realized_net_excess_return":str(sample.net_excess_return)} for sample,prediction in eligible],
            "risk_validation":"downside_residual_proxy_not_calibrated","profit_probability":None,
            "limits":"overlapping long labels require temporal-block inference; no IID significance claim"}
