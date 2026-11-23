"""Real quote selection must never silently become an isolated fixture."""
from unittest.mock import patch
from pathlib import Path
import os
import shutil
import subprocess
import sys

from django.test import override_settings
import pytest

from market.providers.intraday import FugleRestProvider,FixtureIntradayProvider,IntradayProviderError
from market.services.intraday import build_intraday_provider


@pytest.mark.parametrize('debug',[False,True])
def test_fixture_is_rejected_even_with_debug_unless_test_explicitly_opts_in(debug):
    with override_settings(INTRADAY_QUOTE_MODE='fixture',DEBUG=debug,INTRADAY_FIXTURE_TEST_MODE=False):
        with pytest.raises(IntradayProviderError,match='FIXTURE_PROVIDER_NOT_ALLOWED'):
            build_intraday_provider()


def test_only_isolated_optin_gets_fixture_and_it_stays_marked_demo():
    with override_settings(INTRADAY_QUOTE_MODE='fixture',DEBUG=True,INTRADAY_FIXTURE_TEST_MODE=True):
        provider=build_intraday_provider()
    assert isinstance(provider,FixtureIntradayProvider) and provider.data_mode=='demo'


@pytest.mark.parametrize('key,authorization,code',[
    ('',True,'API_KEY_NOT_CONFIGURED'),('synthetic-key',False,'PUBLIC_DISPLAY_NOT_AUTHORIZED'),
])
def test_fugle_config_failure_never_constructs_fixture(key,authorization,code):
    with override_settings(INTRADAY_QUOTE_MODE='fugle',DEBUG=False,FUGLE_API_KEY=key,
                           INTRADAY_PUBLIC_REALTIME_AUTHORIZED=authorization):
        with patch('market.services.intraday.FixtureIntradayProvider') as fixture:
            with pytest.raises(IntradayProviderError,match=code): build_intraday_provider()
            fixture.assert_not_called()


def test_authorized_local_fugle_selection_is_real_and_no_fixture_fallback_exists():
    with override_settings(INTRADAY_QUOTE_MODE='fugle',DEBUG=True,FUGLE_API_KEY='synthetic-key'):
        provider=build_intraday_provider()
    assert isinstance(provider,FugleRestProvider) and provider.data_mode=='realtime'
    assert provider.name=='FugleRestProvider'


def test_disabled_does_not_infer_demo_from_debug():
    with override_settings(INTRADAY_QUOTE_MODE='disabled',DEBUG=True):
        with patch('market.services.intraday.FixtureIntradayProvider') as fixture:
            assert build_intraday_provider() is None
            fixture.assert_not_called()


@pytest.mark.skipif(not shutil.which('powershell.exe'),reason='Windows PowerShell is required')
@pytest.mark.parametrize('mode,module',[('fixture','config.settings'),('fugle','tests.isolated_settings')])
@pytest.mark.parametrize('script_name',['p6-local.ps1','p6.ps1'])
def test_8125_startup_rejects_fixture_or_test_settings_before_actions(tmp_path,mode,module,script_name):
    folder=tmp_path/'ops';folder.mkdir()
    copied=folder/script_name
    shutil.copyfile(Path(__file__).resolve().parents[1]/'ops'/script_name,copied)
    environment={**os.environ,'DJANGO_SETTINGS_MODULE':module}
    result=subprocess.run([shutil.which('powershell.exe'),'-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass',
        '-File',str(copied),'-Action','start','-Port','8125','-IntradayMode',mode],
        env=environment,capture_output=True,timeout=20)
    assert result.returncode!=0
    assert b'REAL_SITE_FIXTURE_FORBIDDEN' in result.stderr
    assert not (tmp_path/'work').exists()


@pytest.mark.skipif(not shutil.which('powershell.exe'),reason='Windows PowerShell is required')
@pytest.mark.parametrize('scenario',['preserve-restart','explicit-start','readonly-no-worker','legacy-worker','reject-fixture','reject-disabled-downgrade','recorded-python-reused'])
def test_readonly_launch_policy_preserves_source_and_never_starts_writer(scenario):
    root=Path(__file__).resolve().parents[1]
    result=subprocess.run([shutil.which('powershell.exe'),'-NoProfile','-NonInteractive','-ExecutionPolicy','RemoteSigned',
        '-File',str(root/'tests/p6_readonly_launch.ps1'),'-SourcePath',str(root/'ops/p6-local.ps1'),'-Scenario',scenario,'-TestPythonPath',sys.executable],
        capture_output=True,timeout=20)
    assert result.returncode==0,result.stderr.decode(errors='replace')
    assert b'PASS' in result.stdout
