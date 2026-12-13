"""Real Windows task API previews; tests never register or run a task."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = shutil.which('powershell.exe')
pytestmark = pytest.mark.skipif(not POWERSHELL, reason='Windows PowerShell required')


def invoke(root, *arguments):
    # Keep the original local test budget; hosted preview and isolated stub
    # processes get a bounded allowance for OS startup, not live scoring.
    timeout = 30
    if os.environ.get("WINDOWS_SCHEDULER_HOSTED_QA") == "1":
        timeout = 90 if "run" in arguments else 120
    return subprocess.run([POWERSHELL, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned',
        '-File', str(root / 'ops/v3-daily-prediction.ps1'), *arguments, '-PythonPath', sys.executable],
        cwd=root, capture_output=True, timeout=timeout)


@pytest.mark.parametrize('exchange', ['TWSE', 'TPEX'])
def test_plan_has_twenty_hour_scope_and_no_model_publication(exchange):
    result = invoke(ROOT, '-Action', 'plan', '-Exchange', exchange)
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout.decode('utf-8'))
    assert plan['schedule'] == 'Daily 20:00 Taipei' and plan['deadline'] == '20:05'
    assert plan['enabled'] is False
    assert plan['configuration']['exchange'] == exchange
    assert plan['configuration']['models'] == []
    assert plan['configuration']['mysql_writes'] == 0
    assert plan['configuration']['production_predictions_enabled'] is False
    assert len(set(plan['configuration']['archives'].values())) == 8


@pytest.mark.parametrize('exchange,symbol',[('TWSE','2330'),('TPEX','6488')])
def test_fugle_profile_has_explicit_source_scope_and_separate_output_archives(exchange,symbol):
    result=invoke(ROOT,'-Action','plan','-Exchange',exchange,'-PriceProfile','fugle')
    assert result.returncode==0,result.stderr
    plan=json.loads(result.stdout.decode('utf-8'))
    config=plan['configuration']
    assert plan['task'].endswith('-Fugle') and config['price_source']=='FugleHistoricalProvider'
    assert config['symbols']==[symbol] and config['models']==[]
    assert config['archives']['features'].endswith('v3-fugle-daily-feature-observations.sqlite3')
    assert config['archives']['jobs'].endswith('v3-fugle-daily-prediction-jobs.sqlite3')
    assert len(set(config['archives'].values()))==8


def test_registration_whatif_has_no_filesystem_side_effect(tmp_path):
    project = tmp_path / 'isolated-project'
    (project / 'ops').mkdir(parents=True); (project / 'work').mkdir()
    shutil.copy2(ROOT / 'ops/v3-daily-prediction.ps1', project / 'ops/v3-daily-prediction.ps1')
    result = invoke(project, '-Action', 'register', '-WhatIf')
    assert result.returncode == 0, result.stderr
    assert list((project / 'work').iterdir()) == []


def test_unowned_run_config_cannot_execute(tmp_path):
    config = tmp_path / 'other.json'; config.write_text('{}')
    result = invoke(ROOT, '-Action', 'run', '-ConfigPath', str(config))
    assert result.returncode != 0
    assert b'owned registered configuration' in result.stderr


@pytest.mark.parametrize('include_entry_research,daily_failure,entry_failure',[
    (False,False,False),(False,True,False),
    (True,False,False),(True,True,False),(True,False,True),(True,True,True)])
def test_run_passes_eight_separate_path_arguments_to_real_python(tmp_path,include_entry_research,daily_failure,entry_failure):
    project = tmp_path / 'isolated project with spaces'
    (project / 'ops').mkdir(parents=True); (project / 'work').mkdir()
    shutil.copy2(ROOT / 'ops/v3-daily-prediction.ps1', project / 'ops/v3-daily-prediction.ps1')
    preview = invoke(project, '-Action', 'plan')
    assert preview.returncode == 0, preview.stderr
    config = json.loads(preview.stdout.decode('utf-8'))['configuration']
    if include_entry_research:
        config['symbols']=['2330']
        config['next_session_entry_models']={'version3':'a'*64,'version5':'b'*64}
    path = project / 'work/v3-daily-prediction-twse.json'
    path.write_text(json.dumps(config), encoding='utf-8')
    # Real Python/argparse, isolated miniature entry: no Django, network or DB.
    (project / 'manage.py').write_text('''# 主程式
import argparse, json, sys
from pathlib import Path
p=argparse.ArgumentParser()
if sys.argv[1]=='run_2330_entry_research':
    p.add_argument('command')
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--version-3', required=True)
    p.add_argument('--version-5', required=True)
    p.add_argument('--next-session-only', action='store_true')
    p.add_argument('--execute', action='store_true')
    a=p.parse_args()
    assert a.root==Path.cwd()/'work'
    assert a.version_3=='a'*64 and a.version_5=='b'*64
    assert a.execute and a.next_session_only
    print(json.dumps({'status':'isolated_evening_entry_check'}))
    if Path('entry-fails').exists():
        print('isolated entry native stderr', file=sys.stderr)
        sys.exit(8)
    sys.exit(0)
p.add_argument('command', choices=['run_daily_research_prediction'])
p.add_argument('--exchange', choices=['TWSE','TPEX'])
p.add_argument('--execute', action='store_true')
for name in ('prices','calendars','companies','features','registry','governance','predictions','jobs'):
    p.add_argument('--'+name, required=True)
a=p.parse_args()
assert len({getattr(a,n) for n in ('prices','calendars','companies','features','registry','governance','predictions','jobs')})==8
assert a.execute and a.exchange=='TWSE'
print(json.dumps({'status':'isolated_argument_check','archives':8}))
''' + ("\nprint('isolated native stderr', file=sys.stderr)\nsys.exit(7)\n" if daily_failure else ""), encoding='utf-8')
    if entry_failure:
        (project/'entry-fails').touch()
    result = invoke(project, '-Action', 'run', '-ConfigPath', str(path))
    assert (result.returncode != 0) is (daily_failure or entry_failure), result.stderr
    assert b'isolated_argument_check' in result.stdout
    assert (b'isolated_evening_entry_check' in result.stdout) is include_entry_research
    if include_entry_research:
        assert result.stdout.index(b'isolated_evening_entry_check') < result.stdout.index(b'isolated_argument_check')
    if daily_failure or entry_failure:
        assert ('entry='+('8' if entry_failure else '0')).encode() in result.stderr
        assert ('daily='+('7' if daily_failure else '0')).encode() in result.stderr
