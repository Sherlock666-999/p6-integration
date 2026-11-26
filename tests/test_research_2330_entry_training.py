"""Synthetic SQLite archive integration, not a real-market performance claim."""
from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal
from market.services import research_2330_entry_training as training
from market.services import research_2330_entry_policy as policy
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_corporate_actions import ActionCoverage,ResearchActionStore
from market.services.research_2330_capital import COMPOSITE_SOURCE
from market.services.research_historical_minute_backfill import SOURCE
from market.services.research_price_store import PriceObservation,ResearchPriceStore,_utc
from market.services.research_registry import ResearchRegistry
from market.services.research_total_return import TAIPEI


def test_offline_sqlite_fit_and_immutable_registry(tmp_path,monkeypatch):
    monkeypatch.setattr(policy,'DRAWS',20)
    days=[];d=date(2026,5,1)
    while len(days)<105:
        if d.weekday()<5:days.append(d)
        d+=timedelta(days=1)
    seen=datetime(2026,11,23,tzinfo=timezone.utc)
    cutoff=datetime(2026,11,24,tzinfo=timezone.utc)
    calendar=ResearchCalendarStore(tmp_path/training.CALENDAR);calendar.initialize()
    calendar.append_calendar(dict(exchange='TWSE',year=2026,closed_dates=[],
        source_url='https://www.twse.com.tw/synthetic-calendar',fetched_at=_utc(seen)),observed_at=seen)
    actions=ResearchActionStore(tmp_path/training.ACTIONS);actions.initialize()
    actions.append_actions(coverages=[ActionCoverage('TWSE','2330',COMPOSITE_SOURCE,
        days[0],days[-1],True,'a'*64,seen,seen,'synthetic-only')])
    daily=ResearchPriceStore(tmp_path/training.DAILY_ARCHIVE);daily.initialize()
    minutes=ResearchPriceStore(tmp_path/training.MINUTE_ARCHIVE);minutes.initialize()
    daily_rows=[];minute_rows=[]
    for i,d in enumerate(days):
        p=Decimal(1100+(i%7)*25)
        start=datetime.combine(d,time(9),TAIPEI)
        daily_rows.append(PriceObservation('TWSE','2330','D',training.DAILY_SOURCES[1],
            start,datetime.combine(d,time(13,30),TAIPEI),seen,seen,'synthetic-only',
            p,p+5,p-5,p,(10+i%3)*266000))
        for offset in [*range(265),270]:
            b=start+timedelta(minutes=offset)
            minute_rows.append(PriceObservation('TWSE','2330','1m',SOURCE,b,b+timedelta(minutes=1),
                seen,seen,'synthetic-only',p,p+5,p-5,p,(10+i%3)*1000))
    daily.append(daily_rows);minutes.append(minute_rows)
    before={p.name:p.read_bytes() for p in tmp_path.glob('*.sqlite3')}
    args=dict(since=days[0],until=days[-1],as_of=cutoff,horizon=3)
    preview=training.run_training(tmp_path,**args)
    assert preview['status']=='ready_historical_research_only',preview
    assert preview['fit_calls']==0 and not (tmp_path/training.REGISTRY).exists()
    result=training.run_training(tmp_path,**args,execute=True,confirmed=True)
    assert result['status']=='entry_model_registered',result
    assert result['fit_calls']==8
    assert result['holdout']['matched_intraday']['fused']['rows']>0
    again=training.run_training(tmp_path,**args,execute=True,confirmed=True)
    assert again['status']=='existing_entry_model' and again['fit_calls']==0
    assert len(ResearchRegistry(tmp_path/training.REGISTRY).status())==1
    assert all((tmp_path/name).read_bytes()==data for name,data in before.items())

    # The challenger must reproduce the original data vintage, register a
    # separate artifact, and preserve all original forecast coefficients.
    from market.services import research_2330_adaptive_training as challenger
    from market.services import research_2330_adaptive_price as adaptive
    from market.services.research_2330_entry_runtime import model_runs,score
    monkeypatch.setattr(adaptive,'DRAWS',20)
    parent_version=result['version']
    registry=ResearchRegistry(tmp_path/training.REGISTRY)
    parent=registry.status()[0]
    preview=challenger.run(tmp_path,parent_version=parent_version,horizon=3)
    assert preview['status']=='ready_adaptive_research_only',preview
    assert preview['fit_calls']==0 and len(registry.status())==1
    new=challenger.run(tmp_path,parent_version=parent_version,horizon=3,
                       execute=True,confirmed=True)
    assert new['status']=='adaptive_model_registered',new
    assert new['version']!=parent_version
    runs=model_runs(tmp_path,datetime.now(timezone.utc))
    assert runs[(3,parent_version)]==parent
    artifact=runs[(3,new['version'])]['report']
    assert artifact['next_session_model']==parent['report']['next_session_model']
    assert artifact['intraday_models']==parent['report']['intraday_models']
    assert artifact['price_policy_v2']['parent_version']==parent_version

    # Exercise the actual scoring path with both registered immutable versions.
    # A price-only challenger must not silently replace any forecast family.
    features=dict.fromkeys(policy.FAMILY['fused'],0.)
    features['daily_volatility_20d']=.02
    context={'status':'ready'}
    payload=dict(features=features,reference_price='1000')
    for slot in policy.SLOTS:
        original=score(runs[(3,parent_version)],payload,slot,context)
        improved=score(runs[(3,new['version'])],payload,slot,context)
        assert original['immediate_entry_scores']==improved['immediate_entry_scores']
        assert original['immediate_entry_target']==improved['immediate_entry_target']
        assert original['limit_target']==improved['limit_target']
        assert improved['limit_scenario']['strategy']==adaptive.SCHEMA
        assert improved['limit_scenario']['broker_fill_probability'] is None
        assert improved['limit_scenario']['servable'] is False
        if not artifact['price_policy_v2']['slots'][slot]['enabled']:
            assert improved['limit_scenario']['status']=='wait'
            assert improved['limit_scenario']['candidate_price'] is None
    assert registry.status()==list(ResearchRegistry(tmp_path/training.REGISTRY).status())
    repeat=challenger.run(tmp_path,parent_version=parent_version,horizon=3,
                          execute=True,confirmed=True)
    assert repeat['status']=='existing_adaptive_model' and repeat['fit_calls']==0
    assert all((tmp_path/name).read_bytes()==data for name,data in before.items())
