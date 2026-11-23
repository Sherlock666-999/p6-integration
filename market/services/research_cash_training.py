"""Rebuild exact cash labels and PIT features before training a separate model."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import date,datetime,time,timedelta
from decimal import Decimal
from urllib.parse import urlsplit

from market.services.daily_forecast_research import ForecastSample,FEATURE_NAMES
from market.services.research_corporate_actions import CorporateAction
from market.services.research_price_store import _utc
from market.services.research_calendar import validate_calendar_supplements
from market.services.research_shadow_inputs import validate_shadow_input
from market.services.research_shadow_models import ObservedTrainingRow,sha
from market.services.research_shadow_outcomes import _json_value,_sha
from market.services.research_short_labels import build_short_return_label
from market.services.research_target_contracts import cash_target_contract,decode_profile
from market.services.research_total_return import ReturnBar,TotalReturnBenchmark,TAIPEI


def _holding_days(calendar,*,exchange,signal_date,exit_date,computed):
    if not isinstance(calendar,dict) or calendar.get('status')!='available':
        raise ValueError('Cash label requires retained holding calendar evidence')
    closed=set();years=set();cutoffs=[]
    for source in calendar['sources']:
        validate_calendar_supplements(source,as_of=computed)
        url=urlsplit(source['source_url'])
        if (source['exchange']!=exchange or type(source['year']) is not int
                or url.scheme!='https' or url.hostname!=('www.twse.com.tw' if exchange=='TWSE' else 'www.tpex.org.tw')
                or url.username or url.password):
            raise ValueError('Holding calendar market/origin mismatch')
        available=datetime.fromisoformat(source['available_at'])
        if available>computed:raise ValueError('Holding calendar not yet observed')
        cutoffs.append(_utc(available));years.add(source['year'])
        closed.update(date.fromisoformat(day) for day in source['closed_dates'])
    if not cutoffs or calendar['available_at']!=max(cutoffs):
        raise ValueError('Holding calendar receipt evidence mismatch')
    days=[];day=signal_date+timedelta(days=1)
    if not signal_date<exit_date<=signal_date+timedelta(days=60):
        raise ValueError('Invalid bounded short holding calendar')
    while day<=exit_date:
        if day.year not in years:raise ValueError('Holding calendar year is missing')
        if day.weekday()<5 and day not in closed:days.append(day)
        day+=timedelta(days=1)
    if calendar['sessions']!=days:
        raise ValueError('Holding calendar sessions mismatch')
    return tuple(days)


def _derive(feature,options,calendar,computed):
    _utc(computed)
    validate_shadow_input(feature)
    signal=datetime.fromisoformat(feature['prediction_at'])
    signal_date=signal.astimezone(TAIPEI).date()
    if (options.get('exchange')!=feature['exchange'] or options.get('symbol')!=feature['symbol']
            or options.get('signal_date')!=signal_date or 'label_as_of' in options
            or options.get('allow_unverified_execution',False) is not False):
        raise ValueError('Cash training identity or execution policy mismatch')
    result=build_short_return_label(**options,label_as_of=computed)
    if result['status']!='ready_research_label' or result['execution_constraints']!='supplied_source_constraints':
        raise ValueError('Cash training label is incomplete or execution constraints unknown')
    days=_holding_days(calendar,exchange=feature['exchange'],signal_date=signal_date,
                       exit_date=date.fromisoformat(result['exit_date']),computed=computed)
    if len(days)!=options['horizon_sessions'] or options['sessions']!=[signal_date,*days]:
        raise ValueError('Cash label path does not match official holding sessions')
    sample=ForecastSample(feature['exchange']+':'+feature['symbol'],signal_date,days[0],days[-1],
        tuple(feature['features'][name] for name in FEATURE_NAMES),Decimal(result['net_total_return']),
        Decimal(result['gross_total_return']),Decimal(result['max_adverse_wealth_bound']))
    return sample,result,days


@dataclass(frozen=True)
class ExactCashTrainingRow(ObservedTrainingRow):
    feature_evidence: dict
    label_inputs: dict
    holding_calendar: dict
    label_computed_at: datetime

    def target_contract(self):
        return cash_target_contract(self.label_inputs['profile'],self.label_inputs.get('initial_shares',1000))

    def provenance_extension(self):
        return dict(label_computed_at=_utc(self.label_computed_at),
            retained_evidence_sha256=sha([self.feature_evidence,_json_value(self.label_inputs),_json_value(self.holding_calendar)]))

    def validate(self,horizon,trained_at):
        super().validate(horizon,trained_at)
        sample,label,days=_derive(self.feature_evidence,self.label_inputs,self.holding_calendar,self.label_computed_at)
        if (self.sample!=sample or self.holding_sessions!=days
                or _utc(self.label_available_at)!=_utc(self.label_computed_at)
                or _utc(self.feature_available_at)!=self.feature_evidence['source_cutoff']
                or self.input_sha256!=self.feature_evidence['input_sha256']
                or self.label_sha256!=_sha(label) or self.calendar_sha256!=_sha(self.holding_calendar)):
            raise ValueError('Cash training labels/features do not match retained evidence')


def make_cash_training_row(feature_evidence,label_inputs,holding_calendar,*,label_computed_at):
    feature,options,calendar=map(deepcopy,(feature_evidence,label_inputs,holding_calendar))
    sample,label,days=_derive(feature,options,calendar,label_computed_at)
    return ExactCashTrainingRow(sample,datetime.fromisoformat(feature['source_cutoff']),label_computed_at,
        feature['input_sha256'],_sha(label),_sha(calendar),days,feature,options,calendar,label_computed_at)


def encode_cash_row(row):
    return dict(feature_evidence=deepcopy(row.feature_evidence),label_inputs=_json_value(row.label_inputs),
        holding_calendar=_json_value(row.holding_calendar),label_computed_at=_utc(row.label_computed_at))


def _decimal(value):
    if not isinstance(value,str):raise ValueError('Cash financial values require Decimal text')
    result=Decimal(value)
    if not result.is_finite():raise ValueError('Cash values must be finite')
    return result


def decode_cash_inputs(document):
    """Decode retained typed financial inputs independently of a model or label."""
    options=deepcopy(document)
    options['sessions']=list(map(date.fromisoformat,options['sessions']))
    options['signal_date']=date.fromisoformat(options['signal_date'])
    options['profile']=decode_profile(options['profile'])
    bars=[]
    for raw in options['stock_bars']:
        item=dict(raw);item['trade_date']=date.fromisoformat(item['trade_date'])
        item['available_at']=datetime.fromisoformat(item['available_at']) if item['available_at'] else None
        for key in ('open','high','low','close','limit_down','limit_up'):
            if item.get(key) is not None:item[key]=_decimal(item[key])
        bars.append(ReturnBar(**item))
    options['stock_bars']=bars;benchmarks=[]
    for raw in options['benchmark_bars']:
        item=dict(raw);item['trade_date']=date.fromisoformat(item['trade_date'])
        item['available_at']=datetime.fromisoformat(item['available_at']) if item['available_at'] else None
        item['open']=_decimal(item['open']);item['close']=_decimal(item['close'])
        benchmarks.append(TotalReturnBenchmark(**item))
    options['benchmark_bars']=benchmarks
    state=options['action_state']
    for key in ('starts_on','ends_on'):state[key]=date.fromisoformat(state[key])
    actions=[]
    for raw in state['actions']:
        item=dict(raw);item['effective_date']=date.fromisoformat(item['effective_date'])
        for key in ('announced_at','first_seen_at','available_at'):
            item[key]=datetime.fromisoformat(item[key]) if item[key] else None
        for key in ('share_factor','cash_per_old_share'):item[key]=_decimal(item[key])
        actions.append(CorporateAction(**item))
    state['actions']=actions
    return options


def parse_cash_row(document):
    """The v2 JSON supplies evidence, not caller-chosen labels or feature vectors."""
    if set(document)!={'feature_evidence','label_inputs','holding_calendar','label_computed_at'}:
        raise ValueError('Exact cash row evidence schema mismatch')
    options=decode_cash_inputs(document['label_inputs'])
    calendar=deepcopy(document['holding_calendar'])
    calendar['sessions']=list(map(date.fromisoformat,calendar['sessions']))
    return make_cash_training_row(document['feature_evidence'],options,calendar,
                                  label_computed_at=datetime.fromisoformat(document['label_computed_at']))
