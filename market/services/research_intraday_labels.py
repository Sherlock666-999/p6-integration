"""Separate conditional intraday cash outcomes; never broker-fill observations."""
from dataclasses import dataclass,asdict,replace
from datetime import datetime,date,time,timedelta
from decimal import Decimal,localcontext
import hashlib,json,re
from urllib.parse import urlsplit,parse_qs
from market.providers.minute_candles import parse_minute_payload
from market.services.research_total_return import shareholder_path,TAIPEI
from market.services.research_price_store import _utc
from market.services.research_shadow_outcomes import _json_value,_sha
from market.services.trading_costs import compute_buy_cash,compute_sell_cash,ordinary_stock_tick,validate_cost_date

LABEL_VERSION='intraday-absolute-net-return-raw-cash-v1'


@dataclass(frozen=True)
class IntradayMinuteReceipt:
    body: bytes
    source_url: str
    received_at: datetime

    def historical_bundle_window(self):
        from market.services.research_historical_minute_backfill import HISTORICAL_MINUTE_URL, historical_url
        if self.source_url.split('?',1)[0]!=HISTORICAL_MINUTE_URL:
            return None
        query=parse_qs(urlsplit(self.source_url).query,keep_blank_values=True)
        if set(query)!={'from','to','timeframe','fields'}:
            return None
        first=date.fromisoformat(query['from'][0]);last=date.fromisoformat(query['to'][0])
        if (self.source_url!=historical_url(first,last) or not 0<=(last-first).days<20
                or last>=self.received_at.astimezone(TAIPEI).date()):
            raise ValueError('Invalid historical minute bundle window')
        return first,last

    def validate_source_scope(self):
        _utc(self.received_at)
        if not isinstance(self.body,bytes) or not 0<len(self.body)<=5_000_000:
            raise ValueError('Original bounded reviewed minute receipt required')
        if self.historical_bundle_window() is not None:
            return True
        parsed=urlsplit(self.source_url);query=parse_qs(parsed.query,keep_blank_values=True)
        if (parsed.scheme!='https' or parsed.netloc!='api.fugle.tw' or parsed.fragment
            or parsed.path not in ('/marketdata/v1.0/stock/intraday/candles/2330','/marketdata/v1.0/stock/historical/candles/2330')
            or set(query)-{'timeframe','from','to','fields','sort'} or query.get('timeframe')!=['1']
            or query.get('sort')!=['asc']):
            raise ValueError('Original bounded reviewed minute receipt required')
        return True

    def candles(self,day,as_of):
        self.validate_source_scope();_utc(as_of)
        if self.received_at>as_of:return None
        payload=json.loads(self.body.decode('utf-8'),parse_float=Decimal)
        # Some historical responses omit these fields. An explicit identity
        # must still agree with the reviewed ordinary-stock receipt scope.
        if isinstance(payload,dict) and any(payload.get(key,expected)!=expected
            for key,expected in (('exchange','TWSE'),('market','TSE'),('type','EQUITY'))):
            raise ValueError('Original minute receipt belongs to another market or asset')
        bars=parse_minute_payload(payload,'2330')
        window=self.historical_bundle_window()
        if window is None:
            if len(bars)>266 or any(b.started_at.astimezone(TAIPEI).date()!=day for b in bars):
                raise ValueError('Receipt must cover one ordinary-stock session')
        else:
            first,last=window
            if (payload.get('exchange')!='TWSE' or payload.get('market','TSE')!='TSE'
                    or payload.get('type','EQUITY')!='EQUITY'):
                raise ValueError('Historical minute bundle market or asset does not match')
            counts={}
            for bar in bars:
                trading_day=bar.started_at.astimezone(TAIPEI).date()
                counts[trading_day]=counts.get(trading_day,0)+1
                if not first<=trading_day<=last or counts[trading_day]>266:
                    raise ValueError('Unexpected date or size in historical minute bundle')
            if day not in counts:
                return None
        for b in bars:
            if b.volume_lots is None:return None
            local=b.started_at.astimezone(TAIPEI)
            if not time(9)<=local.time()<=time(13,30) or time(13,25)<=local.time()<time(13,30):
                raise ValueError('Unexpected ordinary-stock minute clock')
            with localcontext() as context:
                context.prec=34
                if any(p%ordinary_stock_tick(p) for p in (b.open,b.high,b.low,b.close)):
                    raise ValueError('Illegal ordinary-stock minute tick')
            if b.started_at+timedelta(minutes=1)>self.received_at:return None
        return bars if window is None else [b for b in bars if b.started_at.astimezone(TAIPEI).date()==day]


def build_intraday_absolute_cash_label(*,signal_at,actual_signal_at,sessions,horizon_sessions,
    entry_receipt,exit_receipt,stock_bars,action_state,profile,label_as_of,initial_shares=1000):
    """Entry session counts as day1; horizon3/5 exits day3/5 closing auction.

    Earliest supplied traded minute starts strictly after actual signal plus1s.
    Every post-entry session minute and both endpoint volumes are required;
    the 13:25-13:29 closing-auction gap is not a missing minute interval.
    The result is a conditional execution scenario, not an eligibility certificate.
    """
    for stamp in (signal_at,actual_signal_at,label_as_of):_utc(stamp)
    local=signal_at.astimezone(TAIPEI);day=local.date()
    if (local.time() not in (time(10,30),time(11,30),time(12,30))
        or not signal_at<=actual_signal_at<=signal_at+timedelta(minutes=5)
        or type(horizon_sessions) is not int or horizon_sessions not in (3,5)
        or type(initial_shares) is not int or not 1000<=initial_shares<=10_000_000 or initial_shares%1000
        or not isinstance(sessions,(list,tuple)) or not 1<=len(sessions)<=370
        or any(type(d) is not date for d in sessions) or list(sessions)!=sorted(set(sessions)) or day not in sessions
        or not isinstance(stock_bars,(list,tuple)) or len(stock_bars)>10000
        or profile.trade_type!='ordinary'):
        raise ValueError('Explicit intraday horizon, signal, calendar and ordinary board shares required')
    base=dict(label_version=LABEL_VERSION,exchange='TWSE',symbol='2330',signal_at=_utc(signal_at),
        actual_signal_at=_utc(actual_signal_at),horizon_sessions=horizon_sessions,
        horizon_count_policy='entry_partial_session_is_day1_exit_day3_or_day5_close',
        status='blocked_data',missing_reason=None,net_total_return=None,label_win=None,
        execution_status='conditional_minute_open_and_closing_auction_not_broker_fills',
        actually_observed_fill=False,research_only=True,servable=False,MODEL_TRAINABLE=False,
        BACKTEST_ELIGIBLE=False,FULLY_VALIDATED=False,
        benchmark_policy='absolute_only_no_market_excess_claim',cost_profile_version=profile.version)
    def blocked(reason,status='blocked_data'):return dict(base,missing_reason=reason,status=status)
    start=sessions.index(day);expected=sessions[start:start+horizon_sessions]
    if len(expected)!=horizon_sessions:return blocked('holding_calendar_not_matured','pending_maturity')
    exit_day=expected[-1];end=datetime.combine(exit_day,time(13,31),TAIPEI)
    base.update(entry_date=day.isoformat(),exit_date=exit_day.isoformat(),label_end_at=_utc(end))
    if label_as_of<end:return blocked('holding_period_not_matured','pending_maturity')
    try:
        validate_cost_date(day,profile);validate_cost_date(exit_day,profile)
    except ValueError:return blocked('cost_profile_or_tick_rule_outside_holding_dates')
    if entry_receipt is None or exit_receipt is None:return blocked('original_entry_or_exit_minute_receipt_missing')
    entry_minutes=entry_receipt.candles(day,label_as_of);exit_minutes=exit_receipt.candles(exit_day,label_as_of)
    if entry_minutes is None or exit_minutes is None:return blocked('minute_receipt_incomplete_or_not_available_at_cutoff')
    if not entry_minutes or entry_minutes[-1].started_at.astimezone(TAIPEI).time()!=time(13,30):
        return blocked('entry_session_terminal_minute_missing')
    eligible=actual_signal_at+timedelta(seconds=1)
    later=[b for b in entry_minutes if b.started_at>=eligible and b.volume_lots>0]
    if not later:return blocked('no_post_signal_traded_minute','unfilled')
    entry=later[0]
    if entry.started_at>eligible+timedelta(minutes=2):return blocked('post_signal_execution_gap_unresolved')
    if entry.volume_lots*1000<initial_shares:return blocked('first_post_signal_minute_volume_below_order_size')
    closing=[b for b in exit_minutes if b.started_at.astimezone(TAIPEI).time()==time(13,30)]
    if len(closing)!=1:return blocked('exit_closing_auction_minute_missing')
    terminal=closing[0]
    bars={}
    for bar in stock_bars:
        if (bar.exchange,bar.symbol)!=('TWSE','2330'):raise ValueError('Cross-stock return path')
        if bar.trade_date not in expected:continue
        bar.validate()
        if bar.trade_date in bars:raise ValueError('Ambiguous daily return revision')
        bars[bar.trade_date]=bar
    if any(d not in bars for d in expected):return blocked('holding_price_or_trade_status_missing')
    path=[bars[d] for d in expected]
    if len({b.source for b in path})!=1:raise ValueError('Daily path cannot silently splice sources')
    for bar in path:
        if bar.available_at is None or bar.available_at>label_as_of:return blocked('daily_path_unavailable_at_cutoff')
        if bar.tradable is not True or bar.limit_down is None:return blocked('holding_tradability_or_limits_unknown_or_false')
        if bar.volume_shares is None or bar.volume_shares<=0:return blocked('holding_liquidity_unknown_or_zero')
    remaining=[b for b in entry_minutes if b.started_at>=entry.started_at]
    # Missing bars are not evidence of no trading. A terminal 13:30 candle
    # alone cannot establish the low throughout the post-entry risk window.
    # Keep the original first-observed-minute entry policy; require complete
    # evidence only after that chosen entry, excluding the closing-auction gap.
    expected_minutes=[];cursor=entry.started_at
    regular_end=datetime.combine(day,time(13,25),TAIPEI)
    while cursor<regular_end:
        expected_minutes.append(cursor);cursor+=timedelta(minutes=1)
    expected_minutes.append(datetime.combine(day,time(13,30),TAIPEI))
    if [b.started_at for b in remaining]!=expected_minutes:
        return blocked('post_entry_minute_coverage_incomplete')
    if (entry_minutes[-1].close!=path[0].close or terminal.close!=path[-1].close
        or any(not path[0].low<=b.low<=b.high<=path[0].high for b in entry_minutes)
        or sum(b.volume_lots*1000 for b in entry_minutes)>path[0].volume_shares
        or terminal.volume_lots*1000>path[-1].volume_shares):
        return blocked('daily_and_minute_raw_price_conflict')
    # The entry-day low before the actual signal must never become post-entry MAE.
    effective=replace(path[0],open=entry.open,high=max(b.high for b in remaining),low=min(b.low for b in remaining))
    effective.validate();path=[effective,*path[1:]]
    if (entry.low==entry.high and entry.low in (path[0].limit_down,path[0].limit_up)
        or terminal.low==terminal.high and terminal.low in (path[-1].limit_down,path[-1].limit_up)):
        return blocked('locked_limit_entry_or_exit_queue_unknown')
    if (action_state.get('exchange'),action_state.get('symbol'))!=('TWSE','2330'):raise ValueError('Cross-stock actions')
    if action_state.get('coverage_status')!='complete':return blocked('corporate_action_coverage_missing_or_incomplete')
    cutoff=action_state.get('coverage_available_at')
    if (not isinstance(cutoff,str) or not re.fullmatch('[a-f0-9]{64}',action_state.get('coverage_sha256',''))
        or not isinstance(action_state.get('actions'),list) or len(action_state['actions'])>1000):
        return blocked('corporate_action_coverage_evidence_invalid')
    if (_utc(datetime.fromisoformat(cutoff))>_utc(label_as_of) or action_state['starts_on']>day or action_state['ends_on']<exit_day):
        return blocked('corporate_action_coverage_unavailable_or_wrong_interval')
    actions={};issuer=[]
    for action in action_state['actions']:
        action.row()
        if (action.exchange,action.symbol,action.source)!=('TWSE','2330',action_state['source']):raise ValueError('Cross-source action identity')
        if action.available_at>label_as_of:return blocked('corporate_action_not_available_at_cutoff')
        if day<action.effective_date<=exit_day:
            if action.kind=='issuer_share_count_change':issuer.append(action);continue
            if action.effective_date not in expected or action.kind=='unmodeled':return blocked('unmodeled_company_action')
            if action.effective_date in actions:return blocked('same_day_actions_need_explicit_composite')
            actions[action.effective_date]=action
    with localcontext() as context:
        context.prec=34
        buy=compute_buy_cash(entry.open,initial_shares,trade_date=day,unit='board',profile=profile)
        accounting=shareholder_path(path,actions,initial_shares)
        if accounting['status']!='ready':return blocked(accounting['missing_reason'])
        final=int(accounting['final_shares']);cash=accounting['cash_entitlements']
        if final%1000:return blocked('odd_lot_exit_requires_separate_execution')
        if terminal.volume_lots*1000<final:return blocked('exit_auction_volume_below_adjusted_order_size')
        sell=compute_sell_cash(terminal.close,final,trade_date=exit_day,unit='board',profile=profile)
        if not path[0].limit_down<=buy['execution_price']<=path[0].limit_up or not path[-1].limit_down<=sell['execution_price']<=path[-1].limit_up:
            return blocked('slippage_execution_outside_session_limits')
        net=(sell['cash']+cash-buy['cash'])/buy['cash']
        principal=Decimal(initial_shares)*entry.open
        gross=(Decimal(final)*terminal.close+cash-principal)/principal
        adverse=min([net,Decimal(0),*[(held*b.low+received-buy['cash'])/buy['cash'] for b,held,received in accounting['positions']]])
    evidence=dict(entry_receipt_sha256=hashlib.sha256(entry_receipt.body).hexdigest(),
        exit_receipt_sha256=hashlib.sha256(exit_receipt.body).hexdigest(),
        entry_received_at=entry_receipt.received_at,exit_received_at=exit_receipt.received_at,
        entry_source_url=entry_receipt.source_url,exit_source_url=exit_receipt.source_url,
        raw_daily_path=[asdict(bars[d]) for d in expected],effective_entry_day=asdict(effective),
        action_state=action_state,profile=asdict(profile),signal_at=signal_at,actual_signal_at=actual_signal_at,
        entry_execution_at=entry.started_at,exit_execution_at=terminal.started_at,initial_shares=initial_shares,
        label_version=LABEL_VERSION,horizon_sessions=horizon_sessions)
    evidence['calendar_sessions']=[d.isoformat() for d in expected]
    available=max([_utc(b.available_at) for b in path]+[cutoff,_utc(entry_receipt.received_at),_utc(exit_receipt.received_at)]+
        [_utc(a.available_at) for a in [*actions.values(),*issuer]])
    return dict(base,status='ready_research_label',missing_reason=None,label_start_at=_utc(entry.started_at),
        entry_execution_at=_utc(entry.started_at),exit_execution_at=_utc(terminal.started_at),
        net_total_return=str(net),gross_total_return=str(gross),label_win=int(net>0),max_adverse_wealth_bound=str(adverse),
        initial_shares=initial_shares,final_shares=final,cash_entitlements=str(cash),
        execution_cashflows=_json_value(dict(buy=buy,sell=sell)),available_at=available,input_sha256=_sha(evidence),
        source_evidence=_json_value(evidence),source_price_basis='raw',
        distribution_policy='gross_cash_entitlement_on_ex_date_not_reinvested_personal_tax_unmodeled')
