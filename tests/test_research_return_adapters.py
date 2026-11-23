from datetime import datetime,date,timezone
from decimal import Decimal
import pytest
from market.services.research_return_adapters import action_store_type,evidence_store_type
from market.services.research_2330_capital import COMPOSITE_SOURCE,CASH_SOURCE,CAPITAL_SOURCE,Composite2330Actions
from market.services.research_2330_tradability import SOURCE,ReviewedCashEvidence
from market.services.research_corporate_actions import CorporateAction,ActionCoverage,ResearchActionStore
from market.services.research_return_evidence import ResearchReturnEvidenceStore
from market.services.research_result_evaluation import evaluate_results
from tests.test_research_result_evaluation import system
from tests.test_research_settlement_inputs import archive_set


def test_composite_view_preserves_cash_and_issuer_events_instead_of_empty_physical_source(tmp_path):
    now=datetime(2026,11,23,tzinfo=timezone.utc);start=date(2026,11,10);end=date(2026,11,20)
    store=ResearchActionStore(tmp_path/'actions.sqlite3');store.initialize()
    actions=[CorporateAction('TWSE','2330',CASH_SOURCE,'dividend',date(2026,11,13),'cash_dividend',Decimal(1),Decimal('2.75'),None,now,now,'r1'),
        CorporateAction('TWSE','2330',CAPITAL_SOURCE,'rsu',date(2026,11,14),'issuer_share_count_change',Decimal(1),Decimal(0),None,now,now,'r1')]
    coverages=[ActionCoverage('TWSE','2330',s,start,end,True,'a'*64,now,now,'r1') for s in (CASH_SOURCE,CAPITAL_SOURCE,COMPOSITE_SOURCE)]
    store.append_actions(actions,coverages=coverages)
    args=dict(exchange='TWSE',symbol='2330',source=COMPOSITE_SOURCE,starts_on=start,ends_on=end,prediction_at=now)
    assert not store.actions_as_of(**args)['actions']  # This physical source stores coverage, not duplicate events.
    selected=action_store_type(COMPOSITE_SOURCE)(store.path).actions_as_of(**args)
    assert selected['coverage_status']=='complete' and len(selected['actions'])==2
    assert sum(a.cash_per_old_share for a in selected['actions'])==Decimal('2.75')
    assert evidence_store_type(SOURCE) is ReviewedCashEvidence
    assert action_store_type('unconfigured') is ResearchActionStore
    assert evidence_store_type('unconfigured') is ResearchReturnEvidenceStore


def test_evaluate_symbol_scope_excludes_other_stock_before_any_settlement(system):
    stores,args,clock=system
    result=evaluate_results(*stores,**args,symbols=['2603'],clock=lambda:clock.current,execute=True)
    assert result['status']=='no_inputs' and result['feature_signals']==0
    assert result['labels_inserted']==result['outcomes_inserted']==0


@pytest.mark.parametrize('symbols',[['2330','2330'],[['2330']],['2330);DROP TABLE x;--']])
def test_invalid_evaluation_scope_fails_before_sql(system,symbols):
    stores,args,clock=system
    with pytest.raises(ValueError):evaluate_results(*stores,**args,symbols=symbols,clock=lambda:clock.current)
