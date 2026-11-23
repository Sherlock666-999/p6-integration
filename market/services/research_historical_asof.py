"""Evidence-bound reconstructed research features; original clocks are immutable.

Proofs must identify the exact bar revision, an original publisher document,
its supported availability bound and revision-vintage scope. A current download
or daily publication schedule alone does not certify historical revision values.
"""
from datetime import date, datetime, time
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

from market.services.daily_forecast_research import DailyBar, FEATURE_NAMES, daily_price_features
from market.services.research_price_store import PriceObservation, _utc
from market.services.research_total_return import TAIPEI

VERSION = 'daily-price-reconstructed-asof-evidence-v1'


def verify_bar_proof(bar, proof, *, signal_at):
    """Never assign an earlier first_seen/available_at to the original bar."""
    bar.row(); _utc(signal_at)
    if not isinstance(proof, dict):
        return ['historical_availability_proof_missing']
    required = {'exchange', 'symbol', 'source', 'revision', 'trade_date', 'public_by',
                'source_url', 'document_path', 'document_sha256', 'supporting_quote',
                'revision_vintage_verified', 'proof_version'}
    if set(proof) != required:
        return ['historical_proof_schema_invalid']
    day = bar.bar_start_at.astimezone(TAIPEI).date()
    if ((proof['exchange'],proof['symbol'],proof['source'],proof['revision'],proof['trade_date'])
            != (bar.exchange,bar.symbol,bar.source,bar.revision,day.isoformat())):
        return ['historical_proof_bar_identity_mismatch']
    url = urlsplit(proof['source_url'])
    if (url.scheme != 'https' or url.hostname not in {'www.twse.com.tw', 'twse-regulation.twse.com.tw'}
            or url.username or url.password or url.fragment):
        return ['historical_proof_origin_unreviewed']
    path = Path(proof['document_path'])
    if not path.is_file() or path.stat().st_size > 10_000_000:
        return ['historical_proof_document_missing_or_oversize']
    body = path.read_bytes()
    if hashlib.sha256(body).hexdigest() != proof['document_sha256']:
        return ['historical_proof_document_sha_mismatch']
    quote = proof['supporting_quote']
    # This first adapter accepts reviewable UTF-8 text evidence, not opaque PDF
    # bytes or executable artifacts. PDF extraction must be retained separately.
    try:
        text = body.decode('utf-8-sig')
    except UnicodeError:
        return ['historical_proof_text_extraction_required']
    date_forms=(day.isoformat(),day.strftime('%Y/%m/%d'),f'{day.year}年{day.month}月{day.day}日')
    if not isinstance(quote,str) or len(quote)<12 or quote not in text or not any(v in quote for v in date_forms):
        return ['historical_proof_quote_or_trade_date_missing']
    try:
        public = datetime.fromisoformat(proof['public_by']); _utc(public)
    except (ValueError,TypeError):
        return ['historical_proof_publication_time_invalid']
    missing=[]
    if proof['proof_version']!='exact-bar-publication-reviewed-v1':missing.append('historical_proof_review_required')
    if proof['revision_vintage_verified'] is not True:missing.append('historical_revision_vintage_unverified')
    if public < bar.bar_end_at or public > signal_at:missing.append('historical_bar_not_public_by_signal')
    if public.strftime('%H:%M') not in quote:missing.append('historical_publication_bound_not_in_evidence')
    return missing


def reconstruct_price_features(bars, *, signal_at, expected_sessions, proofs):
    _utc(signal_at)
    if signal_at.astimezone(TAIPEI).time()!=time(20):
        raise ValueError('Reconstructed signal must be Taipei 20:00')
    if list(expected_sessions)!=sorted(set(expected_sessions)) or len(expected_sessions)!=21:
        raise ValueError('Exactly 21 verified consecutive official sessions required')
    if expected_sessions[-1]!=signal_at.astimezone(TAIPEI).date():
        raise ValueError('Signal is not the final input session')
    proofs={d.isoformat():proofs[d.isoformat()] for d in expected_sessions if d.isoformat() in proofs}
    by_day={}
    for bar in bars:
        day=bar.bar_start_at.astimezone(TAIPEI).date()
        if day in by_day:raise ValueError('Duplicate daily feature date')
        if bar.bar_end_at>signal_at:raise ValueError('Future bar in historical feature input')
        by_day[day]=bar
    missing=[]
    if set(by_day)!=set(expected_sessions):missing.append('historical_feature_window_incomplete')
    if len({(bar.exchange,bar.symbol,bar.source) for bar in bars})!=1:
        missing.append('historical_feature_identity_or_provider_splice')
    numerical=None
    if not missing:
        numerical=dict(zip(FEATURE_NAMES,daily_price_features([
            DailyBar(bar.symbol,day,bar.open,bar.high,bar.low,bar.close,bar.volume_shares)
            for day in expected_sessions for bar in (by_day[day],)])))
        for day in expected_sessions:
            missing.extend(verify_bar_proof(by_day[day],proofs.get(day.isoformat()),signal_at=signal_at))
    provenance=dict(original_price_rows=[list(by_day[d].row()) for d in sorted(by_day)],
                    proofs=proofs,expected_sessions=[d.isoformat() for d in expected_sessions])
    return dict(feature_version=VERSION, history_kind='reconstructed_asof_input',
        prediction_at=_utc(signal_at), reconstruction_performed_at=_utc(datetime.now(TAIPEI)),
        source_cutoff=max((_utc(datetime.fromisoformat(proofs[d.isoformat()]['public_by'])) for d in expected_sessions),default=None) if not missing else None,
        original_observation_clocks_preserved=True, status='ready' if not missing else 'blocked_data',
        missing_reasons=sorted(set(missing)), features=numerical if not missing else None,
        diagnostic_feature_vector=numerical, diagnostic_vector_not_trainable=bool(missing),
        input_sha256=hashlib.sha256(json.dumps(provenance,sort_keys=True).encode()).hexdigest(),
        provenance=provenance,research_only=True,servable=False)


def save_reconstructed_feature(store, result, *, exchange, symbol):
    """Save only ready evidence to the existing immutable feature table."""
    if (result.get('status')!='ready' or result.get('feature_version')!=VERSION
            or result.get('diagnostic_vector_not_trainable') is not False
            or result.get('history_kind')!='reconstructed_asof_input'):
        raise ValueError('Unverified diagnostic vector cannot become a training feature')
    original=result['provenance']['original_price_rows']
    if any((row[0],row[1])!=(exchange,symbol) for row in original):
        raise ValueError('Reconstructed feature identity mismatch')
    bars=[PriceObservation(*row[:4],*[datetime.fromisoformat(v) if v is not None else None for v in row[4:8]],
        row[8],*[Decimal(v) for v in row[9:13]],row[13]) for row in original]
    rebuilt=reconstruct_price_features(bars,signal_at=datetime.fromisoformat(result['prediction_at']),
        expected_sessions=[date.fromisoformat(d) for d in result['provenance']['expected_sessions']],
        proofs=result['provenance']['proofs'])
    stable=lambda value:{k:v for k,v in value.items() if k!='reconstruction_performed_at'}
    if stable(result)!=stable(rebuilt):
        raise ValueError('Reconstructed feature does not reproduce retained evidence')
    store.initialize()
    existing=store.load_feature(exchange=exchange,symbol=symbol,
        prediction_at=datetime.fromisoformat(result['prediction_at']),feature_version=VERSION)
    if existing is not None:
        if stable(existing['features'])!=stable(result):
            raise ValueError('Historical reconstruction revision conflicts with immutable feature')
        return False
    return store.save_feature(exchange=exchange,symbol=symbol,
        prediction_at=datetime.fromisoformat(result['prediction_at']),feature_version=VERSION,
        input_sha256=result['input_sha256'],source_cutoff=datetime.fromisoformat(result['source_cutoff']),features=result)
