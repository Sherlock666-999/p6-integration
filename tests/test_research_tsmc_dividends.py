"""Synthetic isolated source fixtures, never real historical source evidence."""
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
from types import SimpleNamespace
import hashlib
import pytest
from market.services.research_corporate_actions import ResearchActionStore
from market.services.research_tsmc_dividends import parse_common_dividends,import_verified_dividends,URL,SOURCE
from market.services.research_total_return import shareholder_path

NOW=datetime(2026,11,22,12,tzinfo=timezone.utc)


def html():
    header='<tr><th>期間</th><th>股票股利</th><th>現金股利</th><th>除權息交易日</th><th>配息基準日</th><th>現金股利交付日</th><th>股東會日期</th></tr>'
    row='<tr><td>3Q24</td><td>-</td><td>NT$4.50002042</td><td>2025/03/18</td><td>2025/03/24</td><td>2025/04/10</td><td>-</td></tr>'
    future=row.replace('3Q24','2Q26').replace('2025/03/18','2026/12/10').replace('2025/03/24','2026/12/16').replace('2025/04/10','2027/01/07')
    return '<table><caption>PER COMMON SHARE</caption>'+header+row+future+'</table><table><caption>Per ADS</caption>'+header+row.replace('NT$4.50002042','US$0.7')+'</table>'


def receipt():
    return dict(source_url=URL,http_status=200,body_sha256=hashlib.sha256(html().encode()).hexdigest(),received_at=(NOW-timedelta(minutes=1)).isoformat())


def test_common_only_exact_precision_dates_and_future_cutoff():
    rows,excluded=parse_common_dividends(html())
    assert len(rows)==1 and rows[0]['cash_dividend_twd_per_share']=='4.50002042'
    assert rows[0]['payment_date']=='2025-04-10' and rows[0]['period']=='3Q24'
    assert excluded==[{'period':'2Q26','ex_date':'2026-12-10'}]


def test_no_adr_fallback_or_silent_schema_change():
    with pytest.raises(ValueError):parse_common_dividends(html().replace('PER COMMON SHARE','Per ADS'))
    with pytest.raises(ValueError):parse_common_dividends(html().replace('配息基準日','changed'))


def test_dry_run_idempotence_true_clock_and_revision_history(tmp_path):
    store=ResearchActionStore(tmp_path/'actions.sqlite3')
    rows,_=parse_common_dividends(html())
    assert import_verified_dividends(store,rows,receipt(),now=NOW)['would_import']==1
    assert not store.path.exists()
    assert import_verified_dividends(store,rows,receipt(),execute=True,now=NOW)['actions']==1
    original_sha=hashlib.sha256(store.path.read_bytes()).hexdigest()
    assert import_verified_dividends(store,rows,receipt(),execute=True,now=NOW+timedelta(seconds=1))['actions']==0
    assert hashlib.sha256(store.path.read_bytes()).hexdigest()==original_sha
    def state(at):return store.actions_as_of(exchange='TWSE',symbol='2330',source=SOURCE,starts_on=date(2025,1,1),ends_on=date(2025,12,31),prediction_at=at)
    first=state(NOW)
    assert first['coverage_status']=='missing' # cash list != all actions
    assert first['actions'][0].announced_at is None
    assert state(datetime(2025,3,18,tzinfo=timezone.utc))['actions']==[]
    changed=[{**rows[0],'cash_dividend_twd_per_share':'4.50002043'}]
    assert import_verified_dividends(store,changed,receipt(),execute=True,now=NOW+timedelta(minutes=1))['actions']==1
    assert state(NOW)==first
    assert len(state(NOW+timedelta(minutes=1))['actions'])==1
    assert state(NOW+timedelta(minutes=1))['actions'][0].cash_per_old_share==Decimal('4.50002043')
    assert store.runs()[0]['plan']['details'][0]['payload']['payment_date']=='2025-04-10'


@pytest.mark.parametrize('change',[{'symbol':'TSM'},{'currency':'USD'},
    {'cash_dividend_twd_per_share':4.5},{'ex_date':'2026-12-10'}])
def test_wrong_identity_float_or_future_event_never_imported(tmp_path,change):
    rows,_=parse_common_dividends(html());rows[0].update(change)
    store=ResearchActionStore(tmp_path/'actions.sqlite3')
    with pytest.raises(ValueError):import_verified_dividends(store,rows,receipt(),execute=True,now=NOW)
    assert not store.path.exists()


def test_v2_entitlement_once_on_exdate_not_period_or_payment_date(tmp_path):
    rows,_=parse_common_dividends(html());store=ResearchActionStore(tmp_path/'actions.sqlite3')
    import_verified_dividends(store,rows,receipt(),execute=True,now=NOW)
    state=store.actions_as_of(exchange='TWSE',symbol='2330',source=SOURCE,
        starts_on=date(2025,3,17),ends_on=date(2025,4,10),prediction_at=NOW)
    action=state['actions'][0]
    path=[SimpleNamespace(trade_date=date(2025,3,d)) for d in (17,18,19)]
    assert shareholder_path(path,{action.effective_date:action},1000)['cash_entitlements']==Decimal('4500.02042')
    assert shareholder_path(path[1:],{action.effective_date:action},1000)['cash_entitlements']==0
    path.append(SimpleNamespace(trade_date=date(2025,4,10)))
    assert shareholder_path(path,{action.effective_date:action},1000)['cash_entitlements']==Decimal('4500.02042')


def test_date_only_rounded_board_does_not_backdate_final_fractional_amount(tmp_path):
    rows,_=parse_common_dividends(html());store=ResearchActionStore(tmp_path/'actions.sqlite3')
    evidence={'3Q24':dict(source_url='https://pr.tsmc.com/english/news/fixture',published_on='2024-11-12',
        precision='date_only',body_sha256='b'*64,retrieved_at=(NOW-timedelta(minutes=2)).isoformat(),
        board_cash_display_twd='4.5')}
    import_verified_dividends(store,rows,receipt(),announcements=evidence,execute=True,now=NOW)
    action=store.actions_as_of(exchange='TWSE',symbol='2330',source=SOURCE,starts_on=date(2025,1,1),
        ends_on=date(2025,12,31),prediction_at=NOW)['actions'][0]
    assert action.cash_per_old_share==Decimal('4.50002042')
    assert action.announced_at is None and action.available_at==NOW
    payload=store.runs()[0]['plan']['details'][0]['payload']
    assert payload['board_evidence']['published_on']=='2024-11-12'
    assert payload['final_amount_pit_verified'] is False


def test_command_requires_original_sha_and_exact_user_control_match(tmp_path):
    import json
    from io import StringIO
    from django.core.management import call_command
    from django.core.management.base import CommandError
    raw=tmp_path/'source.html';raw.write_text(html(),encoding='utf-8')
    proof=tmp_path/'receipt.json';proof.write_text(json.dumps(receipt()),encoding='utf-8')
    controls=tmp_path/'controls.json';controls.write_text('[]',encoding='utf-8')
    archive=tmp_path/'actions.sqlite3'
    with pytest.raises(CommandError):
        call_command('import_tsmc_dividends',html=raw,receipt=proof,expected=controls,
            archive=archive,report=tmp_path/'result.json',execute=True,stdout=StringIO())
    assert not archive.exists()
    raw.write_text(html()+'changed',encoding='utf-8')
    with pytest.raises(CommandError):
        call_command('import_tsmc_dividends',html=raw,receipt=proof,archive=archive,
            report=tmp_path/'result.json',execute=True,stdout=StringIO())
    assert not archive.exists()
