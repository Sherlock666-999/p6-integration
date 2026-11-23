from market.services.stock_evaluations import _change_reason
from market.services.news_evidence import (
    body_without_headline,
    classify_claim,
    directional_signals,
    has_substantive_body,
)


def test_evaluation_change_reasons_distinguish_new_facts_corrections_and_expiry():
    old = {"url:1": "a", "url:2": "b"}
    assert _change_reason({}, old, 0) == "first_evaluation"
    assert _change_reason(old, {**old, "url:3": "c"}, 1) == "new_evidence"
    assert _change_reason(old, {"url:1": "corrected", "url:2": "b"}, 1) == "evidence_correction"
    assert _change_reason(old, {"url:2": "b"}, 1) == "statistics_window_expired"


def test_snapshot_schema_upgrade_is_not_a_new_market_fact():
    assert _change_reason({'yahoo:old':'fact'},
        {'__snapshot_schema__':'v2','yahoo:old':'fact','yahoo-source:url':'body'},1)=='source_identity_updated'


def test_same_original_url_correction_is_traced_across_changed_story_signature(monkeypatch):
    from datetime import timedelta
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from django.utils import timezone
    import market.services.stock_evaluations as module
    now=timezone.now()
    row=SimpleNamespace(id=1,title='台積電10月營收年增20%',summary='公司公告2026年10月營收年增20%，合併營收達3,100億元。',
        original_url='https://tw.stock.yahoo.com/news/isolated-correction.html',publisher='測試媒體',
        published_at=now-timedelta(minutes=5),fetched_at=now,claim_status='confirmed',sentiment='偏多',score=1,reason='營收增加')
    monkeypatch.setattr(module.CompanyProfile.objects,'filter',MagicMock())
    module.CompanyProfile.objects.filter.return_value.first.return_value=None
    for model in (module.GlobalNewsEvent,module.CompanyAnnouncement):
        manager=MagicMock();monkeypatch.setattr(model.objects,'filter',manager)
        manager.return_value.prefetch_related.return_value.order_by.return_value.__getitem__.return_value=[]
        manager.return_value.order_by.return_value.__getitem__.return_value=[]
    rows=MagicMock();monkeypatch.setattr(module.YahooStockNewsArticle.objects,'filter',rows)
    rows.return_value.order_by.return_value.__getitem__.return_value=[row]
    instrument=SimpleNamespace(name='台積電',symbol='2330',exchange='TWSE')
    _,before,_,_=module._snapshot(instrument)
    row.title='台積電合約澄清'
    row.summary='公司公告澄清，否認新增合約，目前沒有新訂單。'
    row.claim_status='denied';row.sentiment='待確認';row.score=None;row.reason='撤回傳聞方向'
    _,after,_,_=module._snapshot(instrument)
    assert {key for key in before if key.startswith('yahoo:')}!={key for key in after if key.startswith('yahoo:')}
    assert module._change_reason(before,after,1)=='evidence_correction'
    assert sum(key.startswith('yahoo:') for key in after)==1


def test_headline_copied_into_rss_body_is_not_directional_evidence():
    title = "台積電營收創高"
    body = "台積電營收創高"
    positive, negative = directional_signals(title, body)
    assert positive or negative
    assert not has_substantive_body(title, body)
    assert body_without_headline(title, body) == ""


def test_confirmed_company_fact_can_be_scored_but_rumour_and_denial_cannot():
    signed = "公司公告已簽約，訂單年增25%，預計增加月產能。"
    forecast = "公司表示預計2027年簽約，訂單預估年增25%，產能將分期擴充。"
    rumour = "市場傳出公司已簽約，訂單可能大增；公司尚未證實。"
    denial = "公司否認市場傳聞，並澄清目前未簽約、沒有新增訂單。"
    assert classify_claim(signed) == "confirmed"
    assert classify_claim(forecast) == "outlook"
    assert classify_claim(rumour) == "rumour"
    assert classify_claim(denial) == "denied"
