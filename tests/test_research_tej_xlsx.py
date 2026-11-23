from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape
import sqlite3
import zipfile

import pytest

from market.services.research_fundamentals import ResearchFundamentalStore
from market.services.research_tej_xlsx import ingest_workbook, number, read_workbook, source_date

NOW = datetime(2026, 11, 22, tzinfo=timezone.utc)


def workbook(tmp_path, headers, data, *, title='2330 台積電', formula=False):
    path = tmp_path / 'source.xlsx'
    rows = []
    for index, values in enumerate([[title], headers, *data], 1):
        cells = []
        for column, value in enumerate(values):
            label = chr(65 + column)
            cell = f'<c r="{label}{index}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'
            if formula and index == 3 and column == 1:
                cell = f'<c r="{label}{index}"><f>1+1</f><v>2</v></c>'
            cells.append(cell)
        rows.append(f'<row r="{index}">{"".join(cells)}</row>')
    xml = '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>' + ''.join(rows) + '</sheetData></worksheet>'
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('xl/worksheets/sheet1.xml', xml)
    return path


def daily(tmp_path, **kwargs):
    return workbook(tmp_path, ['年月日', '開盤價(元)', '最高價(元)', '最低價(元)', '收盤價(元)', '成交量(千股)', '市場別'],
                    [['2022/01/03', '615', '620', '610', '618', '2', 'TSE']], **kwargs)


def test_idempotent_prices_no_fake_volume_or_pit(tmp_path):
    path = daily(tmp_path)
    original = path.read_bytes()
    store = ResearchFundamentalStore(tmp_path / 'research.sqlite3')
    first, details = ingest_workbook(path, store, now=NOW, execute=True)
    second, _ = ingest_workbook(path, store, now=NOW, execute=True)
    assert (first['prices_inserted'], second['prices_inserted']) == (1, 0)
    with sqlite3.connect(store.path) as con:
        row = con.execute('SELECT volume_shares,first_seen_at,available_at,source FROM research_price_bar').fetchone()
    assert row[0] is None
    assert row[1] == row[2] and row[1].startswith('2026-11-22')
    assert row[3].endswith('ADJUSTMENT_UNCONFIRMED')
    assert details['historical_pit_promoted'] == 0
    assert path.read_bytes() == original


def test_date_only_publication_is_not_backdated(tmp_path):
    path = workbook(tmp_path, ['年月', '營收發布日', '單月營收(千元)', '預估營收(千元)'],
                    [['2022/01', '2022/02/10', '123.00000001', '999']])
    store = ResearchFundamentalStore(tmp_path / 'research.sqlite3')
    result, details = ingest_workbook(path, store, now=NOW, execute=True)
    assert result['releases_inserted'] == 1
    assert details['publication_dates'][0]['source_published_on'] == '2022-02-10'
    with sqlite3.connect(store.path) as con:
        row = con.execute('SELECT value,announced_at,first_seen_at,available_at FROM research_fundamental_release').fetchone()
    assert row[0] == '123.00000001' and row[1] is None
    assert row[2] == row[3] and row[2].startswith('2026-11-22')


def test_conflicting_financial_basis_stays_evidence_only(tmp_path):
    path = workbook(tmp_path, ['年/月', '單季(Q)/單半年(H)', '財報發布日', '營業收入淨額'],
                    [['2022/09', 'Q', '2022/11/14', '1234']])
    result, details = ingest_workbook(path, None, now=NOW)
    assert result['release_candidates'] == 0
    assert 'conflict' in details['financial_policy']


def test_dry_run_does_not_create_database(tmp_path):
    path = daily(tmp_path)
    store = ResearchFundamentalStore(tmp_path / 'no.sqlite3')
    result, _ = ingest_workbook(path, store, now=NOW)
    assert result['price_candidates'] == 1 and not store.path.exists()


def test_formula_is_not_trusted(tmp_path):
    with pytest.raises(ValueError, match='Formula'):
        read_workbook(daily(tmp_path, formula=True))


def test_wrong_company_is_rejected(tmp_path):
    with pytest.raises(ValueError, match='2330'):
        read_workbook(daily(tmp_path, title='2882 國泰金'))


def test_invalid_ohlc_is_rejected(tmp_path):
    path = workbook(tmp_path, ['年月日', '開盤價(元)', '最高價(元)', '最低價(元)', '收盤價(元)', '市場別'],
                    [['2022/01/03', '600', '500', '550', '610', 'TSE']])
    with pytest.raises(ValueError, match='OHLC'):
        ingest_workbook(path, None, now=NOW)


@pytest.mark.parametrize('text', ['NaN', 'Infinity', 'bad'])
def test_invalid_numbers(text):
    with pytest.raises(ValueError):
        number(text)


def test_month_end_and_exact_decimal():
    assert source_date('2024/02').isoformat() == '2024-02-29'
    assert number('4.50002042') == Decimal('4.50002042')


def test_repeated_period_rejected(tmp_path):
    path = workbook(tmp_path, ['年月', '單月營收(千元)'], [['2022/01', '1'], ['2022/01', '2']])
    with pytest.raises(ValueError, match='Duplicate source period'):
        ingest_workbook(path, None, now=NOW)


def test_duplicate_headers_rejected(tmp_path):
    path = workbook(tmp_path, ['年月', '年月'], [['2022/01', '2022/01']])
    with pytest.raises(ValueError, match='headers'):
        read_workbook(path)
