import json
from datetime import date
import pytest

from django.core.cache import cache

from market.providers.trading_calendar import official_calendar, session_dates, TradingCalendarError, PARSER_VERSION


class Response:
    def __init__(self, body):
        self.body = body

    def read(self, _limit):
        return self.body


def test_twse_2021_last_day_labels_cannot_override_explicit_settlement_closures():
    from market.providers.trading_calendar import _twse_schedule
    rows=[['2021-02-05','農曆春節前最後交易日','農曆春節前最後交易。'],
          ['2021-02-08','農曆春節前最後交易日','2月8日市場無交易，僅辦理結算交割作業。'],
          ['2021-02-09','農曆春節前最後交易日','2月9日市場無交易，僅辦理結算交割作業。']]
    body=json.dumps(dict(stat='ok',queryYear=2021,data=rows*4)).encode()
    result=_twse_schedule(2021,opener=lambda *a,**kw:Response(body))
    assert set(result['closed_dates'])=={'2021-02-08','2021-02-09'}
    assert date(2021,2,5) in session_dates(result)


@pytest.mark.parametrize('note',['2月8日及9日市場無交易，僅辦理結算。','2月8日至2月9日市場無交易，僅辦理結算。'])
def test_twse_ambiguous_settlement_notes_fail_closed(note):
    from market.providers.trading_calendar import _twse_schedule
    body=json.dumps(dict(stat='ok',queryYear=2021,data=[['2021-02-05','最後交易日',note]]*12)).encode()
    with pytest.raises(TradingCalendarError,match='AMBIGUOUS_SETTLEMENT_NOTE'):
        _twse_schedule(2021,opener=lambda *a,**kw:Response(body))


def test_twse_2023_separate_last_trading_sentence_does_not_contradict_explicit_closures():
    from market.providers.trading_calendar import _twse_schedule
    note='農曆春節前最後交易。\r\n1月18日及1月19日市場無交易，僅辦理結算交割作業。'
    body=json.dumps(dict(stat='ok',queryYear=2023,data=[['2023-01-17','農曆春節前最後交易日',note]]*12)).encode()
    result=_twse_schedule(2023,opener=lambda *a,**kw:Response(body))
    assert set(result['closed_dates'])=={'2023-01-18','2023-01-19'}
    assert date(2023,1,17) in session_dates(result)


def test_twse_annual_json_calendar_does_not_treat_last_trading_day_as_holiday(monkeypatch):
    cache.clear()
    payload = {
        "stat": "ok", "queryYear": 2026,
        "data": [
            ["2026-01-01", "中華民國開國紀念日", "依規定放假1日。"],
            ["2026-01-02", "國曆新年開始交易日", "國曆新年開始交易。"],
            ["2026-02-11", "農曆春節前最後交易日", ""],
            ["2026-02-12", "市場無交易，僅辦理結算交割作業。", ""],
        ] * 4,
    }
    monkeypatch.setattr("market.providers.trading_calendar.urlopen", lambda *_args, **_kwargs: Response(json.dumps(payload).encode()))
    result = official_calendar("TWSE", 2026, force=True)
    sessions = set(session_dates(result))
    assert date(2026, 1, 1) not in sessions
    assert date(2026, 1, 2) in sessions
    assert date(2026, 2, 11) in sessions
    assert date(2026, 2, 12) not in sessions
    cache.clear()


def _cash_stock_html(note="2月12日及2月13日市場無交易，僅辦理結算。"):
    # Minimal synthetic layout exercising the real page's row-span structure.
    rows=[
        '<tr><td colspan="4">中華民國115年有價證券櫃檯買賣市場開（休）市日期表</td></tr>',
        '<tr><td>農曆春節前國際債券交易系統最後交易日</td><td>2月10日</td><td>二</td><td>2月11日市場無交易，僅辦理結算。</td></tr>',
        '<tr><td>農曆春節前股票交易系統最後交易日</td><td>2月11日</td><td>三</td><td>'+note+'</td></tr>',
        '<tr><td rowspan="2">兒童節及民族掃墓節</td><td>4月3日</td><td>五</td><td>放假</td></tr>',
        '<tr><td>4月6日</td><td>一</td><td>補假</td></tr>',
        '<tr><td rowspan="2">光復節</td><td>10月25日</td><td>日</td><td>放假</td></tr>',
        '<tr><td>10月26日</td><td>一</td><td>補假</td></tr>',
    ]
    rows += [f'<tr><td>合成休市</td><td>{month}月1日</td><td>一</td><td>放假</td></tr>' for month in (1,3,5,6,7,8)]
    return ('<html><table>'+''.join(rows)+'</table></html>').encode()


def test_tpex_rowspans_and_stock_settlement_notes_do_not_close_bond_only_day(monkeypatch):
    cache.clear()
    monkeypatch.setattr('market.providers.trading_calendar.urlopen',lambda *a,**k:Response(_cash_stock_html()))
    result=official_calendar('TPEX',2026,force=True)
    closed=set(result['closed_dates'])
    assert {'2026-02-12','2026-02-13','2026-04-06','2026-10-26'}<=closed
    assert '2026-02-11' not in closed  # stock last trading day remains open
    assert '2026-02-10' not in closed  # international-bond marker is not a stock holiday
    assert result['parser_version']==PARSER_VERSION
    cache.clear()


@pytest.mark.parametrize('note',[
    '2月12日及13日市場無交易，僅辦理結算。',
    '2月11日最後交易；2月12日市場無交易，僅辦理結算。',
])
def test_tpex_ambiguous_note_fails_instead_of_guessing_holidays(monkeypatch,note):
    cache.clear()
    monkeypatch.setattr('market.providers.trading_calendar.urlopen',lambda *a,**k:Response(_cash_stock_html(note)))
    with pytest.raises(TradingCalendarError,match='AMBIGUOUS_SETTLEMENT_NOTE'):
        official_calendar('TPEX',2026,force=True)
    cache.clear()


def test_pre_fix_calendar_cache_is_not_reused_after_parser_revision(monkeypatch):
    cache.clear()
    cache.set('official-equity-calendar:TPEX:2026',dict(closed_dates=[],fetched_at='2026-11-22T00:00:00+00:00'))
    calls=[]
    def opener(*a,**k):calls.append(1);return Response(_cash_stock_html())
    monkeypatch.setattr('market.providers.trading_calendar.urlopen',opener)
    assert '2026-10-26' in official_calendar('TPEX',2026)['closed_dates']
    assert len(calls)==1
    cache.clear()


@pytest.mark.parametrize('part',['date_cell','settlement_note'])
def test_tpex_invalid_source_date_returns_identifiable_calendar_error(monkeypatch,part):
    cache.clear()
    body=_cash_stock_html('2月32日市場無交易，僅辦理結算。' if part=='settlement_note'
                          else '2月12日及2月13日市場無交易，僅辦理結算。')
    if part=='date_cell':body=body.decode().replace('4月3日','13月3日').encode()
    monkeypatch.setattr('market.providers.trading_calendar.urlopen',lambda *a,**k:Response(body))
    with pytest.raises(TradingCalendarError,match='TPEX_CALENDAR_FORMAT_ERROR'):
        official_calendar('TPEX',2026,force=True)
    cache.clear()


def test_tpex_html_calendar_parses_multiday_closures_and_keeps_open_markers(monkeypatch):
    cache.clear()
    rows = [
        "<tr><th>紀念節日名稱</th><th>日期</th><th>星期</th><th>說明</th></tr>",
        "<tr><td>中華民國116年有價證券櫃檯買賣市場開（休）市日期表</td></tr>",
        "<tr><td>國曆新年開始交易日</td><td>1月4日</td><td>一</td><td>國曆新年開始交易</td></tr>",
        "<tr><td>農曆春節前股票交易系統最後交易日</td><td>2月1日</td><td>一</td><td>最後交易日</td></tr>",
        "<tr><td>農曆除夕及春節</td><td>2月4日<br>2月5日<br>2月6日<br>2月7日<br>2月8日<br>2月9日<br>2月10日</td><td>四</td><td>依規定放假。</td></tr>",
    ]
    rows.extend(f"<tr><td>休市 {index}</td><td>{index}月1日</td><td>一</td><td>放假</td></tr>" for index in range(3, 13))
    html = ("<html><body>中華民國116年有價證券櫃檯買賣市場開（休）市日期表"
            + "".join(rows) + "</body></html>").encode()
    monkeypatch.setattr("market.providers.trading_calendar.urlopen", lambda *_args, **_kwargs: Response(html))
    result = official_calendar("TPEX", 2027, force=True)
    sessions = set(session_dates(result))
    assert date(2027, 1, 4) in sessions
    assert date(2027, 2, 1) in sessions
    assert date(2027, 2, 4) not in sessions
    assert date(2027, 2, 10) not in sessions
    cache.clear()
