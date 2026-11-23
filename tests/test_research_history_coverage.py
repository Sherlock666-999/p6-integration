from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib

from market.services.research_history_coverage import audit_history
from market.services.research_price_store import ResearchPriceStore, PriceObservation


class Calendar:
    def sessions_as_of(self, *, exchange, **kwargs):
        return ({'status':'available','sessions':[date(2021,1,4),date(2021,1,5)]}
            if exchange=='TWSE' else {'status':'missing'})


def test_inventory_versions_absence_not_failure_and_no_write(tmp_path):
    store=ResearchPriceStore(tmp_path/'research.sqlite3');store.initialize()
    now=datetime(2026,11,22,tzinfo=timezone.utc)
    start=datetime(2021,1,4,1,tzinfo=timezone.utc)
    end=datetime(2021,1,4,6,tzinfo=timezone.utc)
    for revision,source in [('1','A'),('2','A'),('1','B')]:
        store.append([PriceObservation('TWSE','2330','D',source,start,end,now,now,
            revision,*[Decimal(v) for v in ('10','12','9','11')],0)])
    before=hashlib.sha256(store.path.read_bytes()).hexdigest()
    result=audit_history(store.path,Calendar(),since=date(2021,1,1),until=date(2021,12,31),now=now)
    assert result['observations']==3 and result['additional_source_versions']==1
    assert result['by_market_year'][0]['distinct_stock_dates']==1
    assert result['full_market_coverage_percent'] is None
    assert result['anomalous_rows']==0
    for group in result['by_stock_year_source']:
        assert group['unclassified_scheduled_absences']==['2021-01-05']
        assert group['zero_volume_rows']==group['observations']
        assert group['qualified_pit_count'] is None
    assert hashlib.sha256(store.path.read_bytes()).hexdigest()==before
