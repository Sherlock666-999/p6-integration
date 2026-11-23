"""Bounded 2330-only intake of completed official TWSE exports and receipts."""
import csv
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from market.services.research_price_store import PriceObservation, ResearchPriceStore
from market.services.research_twse_csv import NUMERIC, SOURCE, _raw_day, digest, eligibility, issuer_master

VERSION = 'twse-2330-receipt-backfill-v1'
TZ = ZoneInfo('Asia/Taipei')


def import_official_2330(csv_path, *, raw_root, master_path, archive, now, execute=False):
    csv_path, master_path, archive = map(lambda p: Path(p).resolve(), (csv_path, master_path, archive))
    if archive in (csv_path, master_path) or archive.suffix != '.sqlite3':
        raise ValueError('Independent SQLite research archive required')
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError('Aware actual intake time required')
    original_sha, master_sha = digest(csv_path), digest(master_path)
    master = issuer_master(master_path)
    observations, receipts, seen = [], [], set()
    with csv_path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        required = {'code', 'trade_date', 'market', 'source', 'source_url', 'receipt_sha256', 'retrieved_at_utc', *NUMERIC}
        if not required <= set(reader.fieldnames or []):
            raise ValueError('Official CSV schema incomplete')
        for row in reader:
            if row['code'] != '2330':
                continue
            day = date.fromisoformat(row['trade_date'])
            if day in seen or not date(2021, 1, 1) <= day <= date(2026, 11, 20):
                raise ValueError('Duplicate or out-of-scope 2330 date')
            seen.add(day)
            original, receipt = _raw_day(raw_root, day, now)
            if (row['market'] != 'TWSE' or row['source'] != SOURCE
                    or row['source_url'] != receipt['source_url']
                    or row['receipt_sha256'] != receipt['supplied_wire_sha256']
                    or datetime.fromisoformat(row['retrieved_at_utc']) != datetime.fromisoformat(receipt['retrieved_at'])
                    or '2330' not in original or any(row[k] != original['2330'][k] for k in NUMERIC)):
                raise ValueError('2330 CSV differs from independently parsed official receipt')
            if eligibility('2330', day, master) != 'ordinary_reconstructed':
                raise ValueError('Historical ordinary-share identity not established')
            values = [Decimal(row[k]) for k in ('open', 'high', 'low', 'close')]
            volume = Decimal(row['volume_shares'])
            if not volume.is_finite() or volume < 0 or volume != volume.to_integral_value():
                raise ValueError('Exact integral share volume required')
            acquired = datetime.fromisoformat(receipt['retrieved_at'])
            observation = PriceObservation('TWSE', '2330', 'D', SOURCE,
                datetime.combine(day, time(9), TZ), datetime.combine(day, time(13, 30), TZ),
                acquired, acquired, receipt['parsed_payload_sha256'], *values, int(volume))
            observation.row()
            observations.append(observation)
            receipts.append(dict(trading_date=day.isoformat(), **receipt))
            if len(observations) > 260:
                raise ValueError('One-year bounded batch required')
    if not observations or digest(csv_path) != original_sha or digest(master_path) != master_sha:
        raise ValueError('Missing 2330 or source changed during validation')
    result = dict(status='completed' if execute else 'dry_run', adapter=VERSION, csv_path=str(csv_path),
        csv_sha256=original_sha, master_sha256=master_sha, rows=len(observations), inserted=0,
        first_date=min(seen).isoformat(), last_date=max(seen).isoformat(),
        historical_pit_qualified_features=0, formal_mysql_writes=0, http_requests=0,
        calendar_completeness_verified=False, research_only=True)
    if execute:
        store = ResearchPriceStore(archive)
        store.initialize()
        job = VERSION + ':' + str(min(seen).year)
        token = store.claim_job(job, now=now, seconds=600)
        if token is None:
            raise ValueError('2330 official intake already active')
        run_id = None
        try:
            run_id = store.start_run(job, dict(result, receipts=receipts), now=now, lease_token=token)
            result['inserted'] = store.append(observations)
            store.finish_run(run_id, now=now, result=result)
        except Exception:
            if run_id is not None:
                store.finish_run(run_id, now=now, result=dict(status='failed', error_code='OFFLINE_IMPORT_FAILED_RESUMABLE'))
            raise
        finally:
            store.release_job(job, token)
    return result
