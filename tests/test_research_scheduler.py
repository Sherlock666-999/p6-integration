import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = shutil.which("powershell.exe")
pytestmark = pytest.mark.skipif(not POWERSHELL, reason="Windows PowerShell is required")


def invoke(*arguments, project_root=ROOT):
    return subprocess.run([
        POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
        "-File", str(project_root / "ops/v3-research.ps1"), *arguments,
        "-PythonPath", sys.executable,
    ], cwd=project_root, capture_output=True,
        # Hosted Windows initialization and CIM preview creation can exceed
        # 30 seconds. These invocations are plan/WhatIf only, not live jobs.
        timeout=120 if os.environ.get("WINDOWS_SCHEDULER_HOSTED_QA") == "1" else 30)


def isolated_scheduler_root(tmp_path):
    project=tmp_path/'scheduler-project'
    (project/'ops').mkdir(parents=True);(project/'work').mkdir()
    shutil.copy2(ROOT/'ops/v3-research.ps1',project/'ops/v3-research.ps1')
    return project


def test_scheduler_plan_defaults_to_inactive_and_requires_authorizations():
    result = invoke("-Action", "plan")
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout.decode("utf-8", errors="replace"))
    assert plan["enabled"] is False
    assert plan["configuration"]["symbols"] == ["2330"]
    assert plan["configuration"]["source_authorized"] is False
    assert plan["configuration"]["allow_control_writes"] is False


def test_scheduler_registration_whatif_keeps_configuration_unchanged(tmp_path):
    project=isolated_scheduler_root(tmp_path)
    config = project / "work/v3-research-task.json"
    before = config.read_bytes() if config.exists() else None
    result = invoke("-Action", "register", "-SourceAuthorized", "-AllowControlWrites", "-WhatIf",project_root=project)
    assert result.returncode == 0, result.stderr
    assert (config.read_bytes() if config.exists() else None) == before


def test_official_daily_plan_is_separate_and_does_not_authorize_mysql_writes():
    result=invoke('-Action','plan','-JobKind','official_daily')
    assert result.returncode==0,result.stderr
    plan=json.loads(result.stdout.decode('utf-8',errors='replace'))
    assert plan['enabled'] is False and plan['configuration']['job_kind']=='official_daily'
    assert plan['configuration']['allow_control_writes'] is False
    assert plan['configuration']['request_budget']==1
    assert plan['configuration']['exchange']=='TPEX' and plan['configuration']['symbols']==[]
    assert plan['configuration']['source_key']=='tpex_daily_quotes'
    assert plan['configuration']['company_archive'].endswith('v3-company-observations.sqlite3')
    assert plan['task'].endswith('-OfficialDaily')


def test_official_registration_whatif_requires_source_but_no_mysql_write_flag(tmp_path):
    project=isolated_scheduler_root(tmp_path)
    config=project/'work/v3-public-daily-task.json';before=config.read_bytes() if config.exists() else None
    result=invoke('-Action','register','-JobKind','official_daily','-SourceAuthorized','-WhatIf',project_root=project)
    assert result.returncode==0,result.stderr
    assert (config.read_bytes() if config.exists() else None)==before


def test_twse_official_plan_has_separate_approved_scope():
    result=invoke('-Action','plan','-JobKind','official_daily','-OfficialSource','twse_daily_quotes')
    assert result.returncode==0,result.stderr
    plan=json.loads(result.stdout.decode('utf-8',errors='replace'))
    assert plan['task'].endswith('-OfficialDaily-TWSE')
    assert plan['configuration']['source_key']=='twse_daily_quotes' and plan['configuration']['exchange']=='TWSE'
    assert not plan['configuration']['allow_control_writes'] and plan['configuration']['request_budget']==1


@pytest.mark.parametrize('source',['tpex_daily_quotes','twse_daily_quotes'])
def test_official_window_finishes_before_twenty_hour_signal(source):
    result=invoke('-Action','plan','-JobKind','official_daily','-OfficialSource',source)
    assert result.returncode==0,result.stderr
    plan=json.loads(result.stdout.decode('utf-8',errors='replace'))
    policy=plan['schedule_policy']
    assert policy['start']=='18:00' and policy['end_exclusive']=='20:00'
    assert policy['repeat_minutes']==15 and policy['last_check']=='19:45'
    assert plan['trigger_preview']['interval']=='PT15M' and plan['trigger_preview']['duration']=='PT1H59M'
    assert policy['stop_at']=='19:59' and plan['trigger_preview']['stop_at_duration_end'] is True
    assert policy['signal_at']=='20:00' and policy['checks_per_day']==8


@pytest.mark.parametrize('exchange,symbol',[('TWSE','2330'),('TPEX','6488')])
def test_readonly_fugle_schedule_keeps_shared_control_and_retained_calendar(exchange,symbol):
    result=invoke('-Action','plan','-JobKind','fugle_readonly','-Exchange',exchange,'-Symbols',symbol,'-MaxRequests','1')
    assert result.returncode==0,result.stderr
    plan=json.loads(result.stdout.decode('utf-8'))
    config=plan['configuration']
    assert plan['task'].endswith('-FugleReadOnly-'+exchange)
    assert config['readonly_control'] and not config['allow_control_writes'] and config['symbols']==[symbol]
    assert config['calendar_archive'].endswith('v3-calendar-observations.sqlite3')
    assert config['archive'].endswith('v3-cached-price-observations.sqlite3')
    assert plan['trigger_preview']['stop_at_duration_end'] and plan['schedule_policy']['end_exclusive']=='20:00'
    assert plan['schedule_policy']['start']==('18:02' if exchange=='TPEX' else '18:00')
    assert plan['trigger_preview']['duration']==('PT1H57M' if exchange=='TPEX' else 'PT1H59M')
    assert '-Exchange '+exchange in plan['action_arguments'] and '-Symbols '+symbol in plan['action_arguments']


def test_readonly_fugle_scheduler_rejects_extra_quota_or_formal_writes():
    result=invoke('-Action','plan','-JobKind','fugle_readonly','-MaxRequests','1','-AllowControlWrites')
    assert result.returncode!=0 and b'no formal writes' in result.stderr
