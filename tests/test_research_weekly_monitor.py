"""Temporary research archives only; no source calls or model performance claims."""
from datetime import datetime,timedelta,timezone
import json

import pytest
from django.core.management import call_command

from market.services import research_weekly_monitor as monitor
from market.services.research_price_store import ResearchPriceStore

NOW=datetime(2026,11,20,22,tzinfo=timezone.utc)


def test_preflight_and_management_command_create_no_archive(tmp_path):
    result=monitor.run_weekly_monitor(tmp_path,clock=lambda:NOW)
    assert result['status']=='dry_run'
    assert list(tmp_path.iterdir())==[]
    from io import StringIO
    output=StringIO();call_command('report_research_weekly',root=tmp_path,stdout=output)
    assert json.loads(output.getvalue())['changed'] is False
    assert list(tmp_path.iterdir())==[]


def test_weekly_report_reuses_exact_snapshot_and_keeps_older_versions(tmp_path):
    first=monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW)
    assert first['status']=='report_saved'
    report=tmp_path/'v3-weekly-monitor'/first['report_file'];original=report.read_bytes()
    saved=json.loads(original)['report']
    assert saved['observed_labels']['3']==dict(status='missing_archive',counts=None)
    assert saved['calibration_drift']['status']=='not_evaluated'
    assert saved['models']['published_models']==0 and saved['servable'] is False
    repeated=monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW+timedelta(hours=1))
    assert repeated['status']=='existing_report' and not repeated['changed']
    jobs=ResearchPriceStore(tmp_path/'v3-weekly-monitor-jobs.sqlite3')
    assert len(jobs.runs())==1
    # A genuine changed archive triggers a new immutable report, not an overwrite.
    ResearchPriceStore(tmp_path/'v3-maintenance-jobs.sqlite3').initialize()
    newer=monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW+timedelta(hours=2))
    assert newer['status']=='report_saved' and newer['report_file']!=first['report_file']
    assert report.read_bytes()==original and len(jobs.runs())==2


def test_corrupt_label_archive_is_unknown_not_zero_or_a_model_failure(tmp_path):
    (tmp_path/'v3-observed-cash-labels.sqlite3').write_bytes(b'not a database')
    result=monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW)
    data=json.loads((tmp_path/'v3-weekly-monitor'/result['report_file']).read_text(encoding='utf-8'))['report']
    assert data['observed_labels']['5']==dict(status='unreadable_or_over_budget',counts=None)
    assert data['paper_performance']['status']=='not_evaluated'


def test_shared_lease_prevents_a_competing_report(tmp_path):
    jobs=ResearchPriceStore(tmp_path/'v3-weekly-monitor-jobs.sqlite3');jobs.initialize()
    token=jobs.claim_job('weekly-monitor',now=NOW,seconds=600)
    assert token
    assert monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW)['status']=='busy'
    assert not (tmp_path/'v3-weekly-monitor').exists()
    jobs.release_job('weekly-monitor',token)


def test_changed_source_discards_report_and_can_retry(tmp_path,monkeypatch):
    collect=monitor._collect
    def racing(root,now):
        result=collect(root,now)
        ResearchPriceStore(root/'v3-maintenance-jobs.sqlite3').initialize()
        return result
    monkeypatch.setattr(monitor,'_collect',racing)
    result=monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW)
    assert result['status']=='failed'
    assert not (tmp_path/'v3-weekly-monitor').exists()
    monkeypatch.setattr(monitor,'_collect',collect)
    assert monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW)['status']=='report_saved'


def test_sensitive_job_payload_not_exported_and_corrupt_report_never_replaced(tmp_path):
    jobs=ResearchPriceStore(tmp_path/'v3-maintenance-jobs.sqlite3');jobs.initialize()
    with jobs._connect('rw') as connection:
        connection.execute('''INSERT INTO research_job_run
            (run_id,job_key,started_at,finished_at,status,plan_json,result_json) VALUES(?,?,?,?,?,?,?)''',
            ('r','x',NOW.isoformat(),NOW.isoformat(),'failed','{"secret":"private-marker"}','{}'))
        connection.execute('''INSERT INTO research_job_run
            (run_id,job_key,started_at,finished_at,status,plan_json,result_json) VALUES(?,?,?,?,?,?,?)''',
            ('s','y',NOW.isoformat(),NOW.isoformat(),'private-marker','{}','{}'))
    result=monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW)
    path=tmp_path/'v3-weekly-monitor'/result['report_file']
    text=path.read_text(encoding='utf-8')
    assert 'private-marker' not in text
    assert 'failed_job_attempts_last_7d' in json.loads(text)['report']['alerts']
    path.write_text('{}',encoding='utf-8')
    assert monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW)['status']=='failed'
    assert path.read_text()=='{}'


def test_invalid_monitor_job_archive_returns_generic_command_error(tmp_path):
    from django.core.management.base import CommandError
    (tmp_path/'v3-weekly-monitor-jobs.sqlite3').write_bytes(b'not a database')
    with pytest.raises(CommandError,match='job archive'):
        call_command('report_research_weekly',root=tmp_path,execute=True)
    assert not (tmp_path/'v3-weekly-monitor').exists()


def test_observation_date_and_owned_selection_are_report_inputs(tmp_path):
    first=monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW)
    tomorrow=monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW+timedelta(days=1))
    assert first['period']==tomorrow['period'] and first['report_file']!=tomorrow['report_file']
    path=tmp_path/'v3-daily-prediction-twse.json'
    path.write_text(json.dumps(dict(exchange='TWSE',symbols=['2330'],models=[])))
    revised=monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW+timedelta(days=1))
    assert revised['report_file']!=tomorrow['report_file']
    document=json.loads((tmp_path/'v3-weekly-monitor'/revised['report_file']).read_text(encoding='utf-8'))['report']
    assert document['prospective_diagnostics']['status']=='not_configured'


def test_each_reported_fundamental_news_and_long_archive_invalidates_snapshot(tmp_path):
    from market.services.research_fundamentals import ResearchFundamentalStore
    from market.services.research_news import ResearchNewsStore
    from market.services.research_long_labels import ResearchLongLabelStore
    from market.services.research_features import ResearchFeatureStore
    previous=monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW)
    for name,cls in (('v3-fundamental-observations.sqlite3',ResearchFundamentalStore),
        ('v3-news-observations.sqlite3',ResearchNewsStore),('v3-long-labels.sqlite3',ResearchLongLabelStore),
        ('v3-long-feature-observations.sqlite3',ResearchFeatureStore)):
        cls(tmp_path/name).initialize()
        current=monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW)
        assert current['report_file']!=previous['report_file'] and current['status']=='report_saved'
        assert (tmp_path/'v3-weekly-monitor'/previous['report_file']).is_file()
        previous=current


def test_m1_audit_is_not_a_real_signal_or_verified_label_and_corruption_is_unknown(tmp_path):
    from market.services.research_intraday_observations import ResearchIntradayObservationStore
    from tests.test_research_intraday_labels import inputs
    from datetime import datetime
    data=inputs();store=ResearchIntradayObservationStore(tmp_path/'v3-intraday-cash-observations.sqlite3')
    now=datetime.fromisoformat('2026-11-23T04:00:00+00:00')
    store.observe(signal_at=data['signal_at'],horizon=3,profile=data['profile'],execute=True,clock=lambda:now)
    before=store.path.read_bytes()
    summary=monitor._intraday_labels(tmp_path,now)
    assert summary['3']['counts']==dict(archive_versions=1,latest_samples=1,audit_records=1,
        observed_signals=0,saved_ready_claims=0,verified_cash_examples=0)
    assert summary['5']['counts']['archive_versions']==0
    assert store.path.read_bytes()==before
    with store._connect('rw') as c:
        c.execute("UPDATE research_intraday_cash_observation SET record_sha256=?",('a'*64,))
    assert monitor._intraday_labels(tmp_path,now)['3']['counts'] is None


def test_m1_changes_while_report_collecting_fail_closed(tmp_path,monkeypatch):
    collect=monitor._collect;state={'changed':False}
    original=monitor._intraday_labels
    def summary(root,now):
        result=original(root,now)
        if state['changed']:result['3']=dict(status='unreadable_or_invalid_source_evidence',counts=None)
        return result
    def racing(root,now):
        result=collect(root,now);state['changed']=True;return result
    monkeypatch.setattr(monitor,'_intraday_labels',summary)
    monkeypatch.setattr(monitor,'_collect',racing)
    assert monitor.run_weekly_monitor(tmp_path,execute=True,clock=lambda:NOW)['status']=='failed'
    assert not (tmp_path/'v3-weekly-monitor').exists()
