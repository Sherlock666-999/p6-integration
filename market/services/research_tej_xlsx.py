"""Offline, bounded TEJ workbook intake into the existing research archives.

Date-only release evidence is retained in the journal, never promoted to an
invented historical availability timestamp. No HTTP, ORM or model training.
"""
import calendar
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile
from zoneinfo import ZoneInfo

from market.services.research_fundamentals import FundamentalRelease, ResearchFundamentalStore
from market.services.research_price_store import PriceObservation

VERSION = 'tej-offline-2330-v1'
NS = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
TZ = ZoneInfo('Asia/Taipei')


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode()).hexdigest()


def read_workbook(path):
    """Return exact XML text, rejecting formulas, ambiguous layouts and bombs."""
    path = Path(path)
    if path.stat().st_size > 20_000_000:
        raise ValueError('Workbook file size limit')
    raw_sha = hashlib.sha256(path.read_bytes()).hexdigest()
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        if (len(infos) > 200 or sum(i.file_size for i in infos) > 80_000_000
                or len({i.filename for i in infos}) != len(infos)):
            raise ValueError('Workbook archive limit or duplicate member')
        sheets = [i.filename for i in infos if re.fullmatch(r'xl/worksheets/sheet[0-9]+\.xml', i.filename)]
        if len(sheets) != 1:
            raise ValueError('Exactly one TEJ sheet is required')
        def xml(name):
            body = archive.read(name)
            if b'<!DOCTYPE' in body.upper() or b'<!ENTITY' in body.upper():
                raise ValueError('XML entities are forbidden')
            return ET.fromstring(body)
        strings = []
        if 'xl/sharedStrings.xml' in archive.namelist():
            strings = [''.join(n.itertext()) for n in xml('xl/sharedStrings.xml').findall('s:si', NS)]
        sheet = xml(sheets[0])
        parsed = []
        for node in sheet.findall('s:sheetData/s:row', NS):
            cells = {}
            for cell in node.findall('s:c', NS):
                if cell.find('s:f', NS) is not None:
                    raise ValueError('Formula cells are not accepted as source facts')
                ref = cell.get('r', '')
                match = re.fullmatch(r'([A-Z]+)[0-9]+', ref)
                if not match or match[1] in cells:
                    raise ValueError('Invalid or duplicate cell reference')
                value = cell.find('s:v', NS)
                text = value.text or '' if value is not None else ''
                kind = cell.get('t')
                if kind == 's':
                    if not text.isdigit() or int(text) >= len(strings):
                        raise ValueError('Invalid shared string')
                    text = strings[int(text)]
                elif kind == 'inlineStr':
                    inline = cell.find('s:is', NS)
                    text = ''.join(inline.itertext()) if inline is not None else ''
                elif kind not in (None, 'n', 'str'):
                    raise ValueError('Unsupported source cell type')
                cells[match[1]] = text
            if any(cells.values()):
                parsed.append(cells)
    if len(parsed) < 3 or not any(re.match(r'^2330\s', v) for v in parsed[0].values()):
        raise ValueError('Workbook must explicitly identify 2330')
    headers = parsed[1]
    if len(set(headers.values())) != len(headers) or '' in headers.values():
        raise ValueError('Duplicate or missing headers')
    records = []
    for row in parsed[2:]:
        if set(row) - set(headers):
            raise ValueError('Cell outside declared headers')
        records.append({name: row.get(col, '') for col, name in headers.items()})
    if len(records) > 10_000:
        raise ValueError('Row limit')
    return dict(path=str(path.resolve()), sha256=raw_sha, encoding='OOXML_XML_UTF8',
                semantic_sha256=digest(records), query_title=next(iter(parsed[0].values())),
                headers=list(headers.values()), records=records)


def source_date(text):
    if not re.fullmatch(r'\d{4}/\d{2}(?:/\d{2})?', text):
        raise ValueError('Explicit calendar date or month required')
    parts = [int(v) for v in text.split('/')]
    if len(parts) == 2:
        parts.append(calendar.monthrange(*parts)[1])
    return date(*parts)


def number(text):
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise ValueError('Invalid source decimal') from error
    if not value.is_finite():
        raise ValueError('Nonfinite source decimal')
    return value


def category(headers):
    for key, kind in [('開盤價(元)', 'daily'), ('單月營收(千元)', 'monthly'),
                      ('單季(Q)/單半年(H)', 'financial'), ('財報發布日', 'valuation'),
                      ('會議日期', 'dividend'), ('除權日', 'capital')]:
        if key in headers:
            return kind
    if any('外資' in h for h in headers):
        return 'institutional'
    if any('融資' in h for h in headers):
        return 'margin'
    raise ValueError('Unrecognized TEJ export')


def ingest_workbook(path, store, *, now, execute=False):
    """One journalled file, idempotent row versions, no historical PIT promotion.

    Unknown price adjustment is kept in a distinct source namespace, volume
    remains null because reported thousand-shares lack exact share precision.
    Corporate actions and ambiguous financial statements remain journal evidence
    rather than manufactured executable events or financial features.
    """
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError('Actual aware intake time required')
    book = read_workbook(path)
    kind = category(book['headers'])
    records = book.pop('records')
    source = 'TEJ_PRO_XLSX_2330_' + kind.upper() + '_V1'
    if kind == 'daily':
        source += '_ADJUSTMENT_UNCONFIRMED'
    dates = [source_date(row[book['headers'][0]]) for row in records]
    if len(set(dates)) != len(dates):
        raise ValueError('Duplicate source period')
    if any(d < date(2021, 1, 1) or d > date(2026, 11, 20) for d in dates):
        raise ValueError('Outside requested period')
    observations, releases = [], []
    publication_dates = []
    for row, day in zip(records, dates):
        row_version = digest(row)
        for key in ('營收發布日', '財報發布日', '董事會日期', '增減資公告日'):
            if row.get(key):
                published = source_date(row[key])
                if published > now.astimezone(TZ).date():
                    raise ValueError('Release evidence is in the future')
                publication_dates.append(dict(period=day.isoformat(), field=key,
                                              source_published_on=published.isoformat(),
                                              precision='date_only', row_sha256=row_version))
        if kind == 'daily':
            if row.get('市場別') != 'TSE':
                raise ValueError('Unexpected price market')
            prices = [number(row[h]) for h in ('開盤價(元)', '最高價(元)', '最低價(元)', '收盤價(元)')]
            obs = PriceObservation('TWSE', '2330', 'D', source,
                datetime.combine(day, time(9), TZ), datetime.combine(day, time(13, 30), TZ),
                now, now, row_version, *prices, None)
            obs.row()
            observations.append(obs)
        elif kind in ('monthly', 'institutional', 'margin'):
            for header, text in row.items():
                if not text:
                    continue
                unit = next((u for label, u in [('(千元)', 'TWD_thousand'), ('(千股)', 'thousand_shares_reported'),
                                               ('(張)', 'lots_reported'), ('％', 'percent')]
                             if label in header), None)
                if unit is None:
                    continue
                # No estimates/forecast fields are promoted to historical facts.
                if '預估' in header:
                    continue
                metric = 'tej_reported.' + kind + '.' + header
                basis = 'year_to_date' if '累計' in header else ('single_period' if kind == 'monthly' else 'instant')
                release = FundamentalRelease('TWSE', '2330', source, day, metric, unit, basis,
                    number(text), None, now, now, row_version)
                release.row()
                releases.append(release)
    details = dict(book, adapter_version=VERSION, category=kind, source=source,
        source_rows=len(records), first_period=min(dates).isoformat(), last_period=max(dates).isoformat(),
        row_sha256=[digest(row) for row in records], publication_dates=publication_dates,
        actual_retrieved_at=now.isoformat(), historical_pit_promoted=0,
        original_raw_file_retained=True, corporate_action_completeness_asserted=False,
        price_adjustment='unconfirmed' if kind == 'daily' else None,
        volume_policy='exact_share_count_unknown; original_thousand_shares_retained_in_workbook',
        financial_policy='Q_marker_and_YTD_period_conflict_and_amount_units_pending',
        next_day_limit_policy='candidate_only; not same_day; requires official_calendar_and_source_contract',
        constraint_rows_promoted=0)
    result = dict(status='completed' if execute else 'dry_run', category=kind, file=Path(path).name, source_rows=len(records),
                  price_candidates=len(observations), release_candidates=len(releases),
                  prices_inserted=0, releases_inserted=0, historical_pit_promoted=0,
                  semantic_sha256=book['semantic_sha256'], executed=execute)
    if not execute:
        return result, details
    if not isinstance(store, ResearchFundamentalStore):
        raise ValueError('Existing independent research store required')
    store.initialize()
    job_key = VERSION + ':' + kind
    lease = store.claim_job(job_key, now=now, seconds=600)
    if lease is None:
        raise ValueError('Research intake already running')
    run_id = None
    try:
        run_id = store.start_run(job_key, dict(details=details), now=now, lease_token=lease)
        result['prices_inserted'] = store.append(observations)
        result['releases_inserted'] = store.append_releases(releases)
        store.finish_run(run_id, now=now, result=result)
    except Exception:
        if run_id is not None:
            store.finish_run(run_id, now=now, result=dict(status='failed', error_code='INTAKE_FAILED_RESUMABLE'))
        raise
    finally:
        store.release_job(job_key, lease)
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != book['sha256']:
        raise ValueError('Original workbook changed during intake')
    return result, details
