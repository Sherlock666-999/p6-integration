"""Price-only historical reconstruction from publicly disclosed trade facts.

This is a separately versioned research input, not an original vintage snapshot.
Unknown publication clocks remain null. Original 2026 acquisition times remain
in the evidence. Aggregate volume is excluded until its timing scope is proved.
"""
from datetime import date,datetime,time,timedelta
from html.parser import HTMLParser
from pathlib import Path
import hashlib,json,re

from market.services.daily_forecast_research import DailyBar,FEATURE_NAMES,daily_price_features
from market.services.research_price_store import _utc
from market.services.research_total_return import TAIPEI

VERSION='official-public-price-reconstructed-20h-v1'
RULE_URL='https://twse-regulation.twse.com.tw/TW/law/DAT06.aspx?FLCODE=FL007304&FLDATE=20211207&LSER=001'


def review_public_price_rule(receipt_path):
    receipt=json.loads(Path(receipt_path).read_text(encoding='utf-8'))
    body=Path(receipt['path']).read_bytes()
    if len(body)>2_000_000 or hashlib.sha256(body).hexdigest()!=receipt['sha256'] or receipt['url']!=RULE_URL:
        raise ValueError('Original dated disclosure-rule receipt not verified')
    class Text(HTMLParser):
        def __init__(self):super().__init__();self.parts=[]
        def handle_data(self,value):self.parts.append(value)
    parser=Text();parser.feed(body.decode('utf-8'));text=re.sub(r'\s+','',''.join(parser.parts))
    marker=text.find('歷史名稱')
    if marker<0 or '110年12月07日' not in text[marker:marker+110]:
        raise ValueError('Historical version label is missing; URL date alone is not proof')
    if '即時揭示成交價格與數量' not in text or '收市後由本公司編製證券行情單公開報導' not in text:
        raise ValueError('Historical public trade-price disclosure rule not established')
    return dict(version='historical-law-public-trade-price-facts-v1',source_url=RULE_URL,
        document_sha256=receipt['sha256'],actual_retrieved_at=receipt['received_at'],
        historical_rule_published_on='2021-12-07',conservative_rule_known_from='2021-12-08',
        basis_articles=[3,11,58],bound_kind='regular_session_public_price_facts_before_T_20h',
        exact_daily_publication_clock=None,original_historical_vintage_certified=False,
        aggregate_volume_timing_certified=False)


def reconstruct_public_prices(bars,*,expected_sessions,signal_at,rule):
    if signal_at.astimezone(TAIPEI).time()!=time(20):raise ValueError('Fixed 20:00 research cutoff required')
    if len(expected_sessions)!=21 or list(expected_sessions)!=sorted(set(expected_sessions)) or expected_sessions[-1]!=signal_at.astimezone(TAIPEI).date():
        raise ValueError('21 verified consecutive historical sessions required')
    if rule.get('version')!='historical-law-public-trade-price-facts-v1' or rule.get('source_url')!=RULE_URL:
        raise ValueError('Reviewed historical public-price rule required')
    missing=[];by_day={}
    for bar in bars:
        bar.row();day=bar.bar_start_at.astimezone(TAIPEI).date()
        if day in by_day:raise ValueError('Duplicate historical price date')
        if bar.bar_end_at>signal_at:raise ValueError('Future bar cannot be a historical feature')
        if (bar.exchange,bar.symbol,bar.source)!=('TWSE','2330','TWSE_MI_INDEX_ALLBUT0999'):
            missing.append('official_unadjusted_price_receipt_source_not_verified')
        if day<date.fromisoformat(rule['conservative_rule_known_from']):
            missing.append('price_precedes_verified_historical_disclosure_rule')
        by_day[day]=bar
    if set(by_day)!=set(expected_sessions):missing.append('official_price_window_incomplete')
    vector=None
    if not missing:
        # Price facts were publicly disseminated in-session. Do not silently
        # extend that evidence to total-day volume including other trade modes.
        vector=dict(zip(FEATURE_NAMES,daily_price_features([
            DailyBar(bar.symbol,day,bar.open,bar.high,bar.low,bar.close,None)
            for day in expected_sessions for bar in (by_day[day],)])))
    evidence=dict(original_rows=[list(by_day[d].row()) for d in sorted(by_day)],rule=rule,
        expected_sessions=[d.isoformat() for d in expected_sessions],
        eligibility_mask=dict(price=True,total_day_volume=False),
        prices_basis='official_unadjusted_daily_transaction_prices',
        historical_public_bound_at=_utc(signal_at),bound_is_exact_publication_timestamp=False)
    return dict(feature_version=VERSION,history_kind='reconstructed_public_price_facts',
        prediction_at=_utc(signal_at),status='ready' if not missing else 'blocked_data',
        missing_reasons=sorted(set(missing)),features=vector,source_cutoff=_utc(signal_at) if vector else None,
        original_historical_vintage_certified=False,original_acquisition_times_modified=False,
        evidence=evidence,input_sha256=hashlib.sha256(json.dumps(evidence,sort_keys=True).encode()).hexdigest(),
        research_only=True,servable=False)
