<#
.SYNOPSIS
Plan or record a research-control rollback to no recommendation.
.DESCRIPTION
Defaults to read-only. This does not switch model weights, alter MySQL, restart
the website, register tasks or restore an approved production model. Complete
production publication/previous-model restoration is still pending.
#>
[CmdletBinding(SupportsShouldProcess=$true)]
param(
    [Parameter(Mandatory=$true)][string]$ModelId,
    [Parameter(Mandatory=$true)][string]$ModelVersion,
    [Parameter(Mandatory=$true)][ValidateSet(1,3,5,126,252)][int]$Horizon,
    [Parameter(Mandatory=$true)][ValidateRange(0,10000)][int]$ExpectedRevision,
    [Parameter(Mandatory=$true)][string]$PythonPath,
    [string]$Registry='',
    [string]$Ledger='',
    [string]$RequestId='',
    [switch]$DryRun,
    [switch]$Execute
)
$ErrorActionPreference='Stop'
$ProjectRoot=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if($Execute -and $DryRun){throw 'Choose -DryRun or -Execute, not both.'}
$python=(Resolve-Path -LiteralPath $PythonPath).Path
if((Split-Path -Leaf $python) -notin @('python.exe','python')){throw 'PythonPath must point to Python.'}
if(!$Registry){$Registry=Join-Path $ProjectRoot 'work/v3-model-registry.sqlite3'}
if(!$Ledger){$Ledger=Join-Path $ProjectRoot 'work/v3-model-governance.sqlite3'}
$arguments=@((Join-Path $ProjectRoot 'manage.py'),'research_model_lifecycle',
    '--registry',$Registry,'--ledger',$Ledger,'--action','rollback',
    '--model-id',$ModelId,'--model-version',$ModelVersion,'--horizon',[string]$Horizon,
    '--expected-revision',[string]$ExpectedRevision)
$write=$false
if($Execute){
    if($RequestId -notmatch '^[a-f0-9]{32}$'){throw 'Execution requires a 32-character hexadecimal RequestId.'}
    $write=$PSCmdlet.ShouldProcess($ModelId,'Record research-control rollback to no recommendation')
}
if($write){$arguments+=@('--execute','--request-id',$RequestId)}else{$arguments+='--dry-run'}
& $python @arguments
if($LASTEXITCODE -ne 0){throw 'Research rollback was unavailable or blocked; no production model changed.'}
