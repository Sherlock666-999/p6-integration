"""Select existing reviewed ledger views; never silently drop composite events."""
from market.services.research_corporate_actions import ResearchActionStore
from market.services.research_return_evidence import ResearchReturnEvidenceStore


def action_store_type(source):
    from market.services.research_2330_capital import COMPOSITE_SOURCE,Composite2330Actions
    return Composite2330Actions if source==COMPOSITE_SOURCE else ResearchActionStore


def evidence_store_type(source):
    from market.services.research_2330_tradability import SOURCE,ReviewedCashEvidence
    return ReviewedCashEvidence if source==SOURCE else ResearchReturnEvidenceStore
