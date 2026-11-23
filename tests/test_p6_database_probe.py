"""A stopped local server must be reported, not abort before safe identity checks."""
from pathlib import Path
import shutil
import subprocess
import pytest


@pytest.mark.skipif(not shutil.which('powershell.exe'),reason='Windows PowerShell is required')
def test_database_identity_probe_returns_none_on_native_failure(tmp_path):
    root=Path(__file__).resolve().parents[1]
    script=tmp_path/'probe.ps1'
    script.write_text('''param([string]$SourcePath)
$ErrorActionPreference='Stop'
$tokens=$null;$errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($SourcePath,[ref]$tokens,[ref]$errors)
$definition=$ast.Find({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Get-DatabaseIdentity'},$false)
. ([scriptblock]::Create($definition.Extent.Text))
function Test-Path {param($LiteralPath) return $true}
function Invoke-FakeMysql {Write-Error 'isolated unavailable server'}
$MySQL='Invoke-FakeMysql';$ClientPath='unused'
$identity=Get-DatabaseIdentity
if($null -ne $identity){throw 'Unavailable server was accepted'}
'PASS'
''',encoding='utf-8')
    result=subprocess.run([shutil.which('powershell.exe'),'-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass',
        '-File',str(script),'-SourcePath',str(root/'ops/p6-db.ps1')],capture_output=True,timeout=20)
    assert result.returncode==0,(result.stdout+result.stderr).decode('utf-8',errors='replace')
    assert b'PASS' in result.stdout
