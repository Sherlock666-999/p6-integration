[CmdletBinding(SupportsShouldProcess=$true, ConfirmImpact='High')]
param(
    [Parameter(Position=0)]
    [ValidateSet('plan','run','register','status')]
    [string]$Action='plan',
    [Parameter(Mandatory=$true)]
    [ValidateSet(3,5)]
    [int]$Horizon,
    [string]$PythonPath,
    [string]$PlanPath,
    [string]$ExpectedPlanSha256,
    [string]$ExpectedRuntimeSha256,
    [ValidateRange(1,10000)][int]$MaxRecords=1000
)
$ErrorActionPreference='Stop'
$project=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$taskName="TWStock-V3-M2-Intraday-Training-2330-${Horizon}d"
if ($Action -eq 'status') {
    $task=Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if (!$task) { @{task=$taskName;status='not_registered'} | ConvertTo-Json; return }
    $info=Get-ScheduledTaskInfo -TaskName $taskName
    @{task=$taskName;state=[string]$task.State;last_run=$info.LastRunTime;last_result=$info.LastTaskResult;next_run=$info.NextRunTime} | ConvertTo-Json
    return
}
if (!$PythonPath -or !$PlanPath) {throw 'Explicit Python and reviewed plan paths required.'}
$python=(Resolve-Path -LiteralPath $PythonPath).Path
$plan=(Resolve-Path -LiteralPath $PlanPath).Path
$root=(Resolve-Path -LiteralPath (Join-Path $project 'work')).Path
$manage=Join-Path $project 'manage.py'
if ((Split-Path $python -Leaf) -ne 'python.exe' -or !(Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Explicit existing python.exe required.'
}
$baseArgs=@($manage,'run_m2_intraday_training_cycle','--root',$root,'--horizon',"$Horizon",'--split-plan',$plan,'--max-records',"$MaxRecords")
$previewRaw=& $python @baseArgs
if ($LASTEXITCODE -ne 0) {throw 'M2 plan validation failed.'}
$preview=($previewRaw -join [Environment]::NewLine) | ConvertFrom-Json
if ($Action -eq 'plan') {$previewRaw; return}
if ($preview.schema -ne 'm2-intraday-training-cycle-v1' -or $preview.status -ne 'plan_only' -or
    $preview.research_only -ne $true -or $preview.servable -ne $false -or
    $ExpectedPlanSha256 -cnotmatch '^[a-f0-9]{64}$' -or $ExpectedRuntimeSha256 -cnotmatch '^[a-f0-9]{64}$' -or
    $preview.plan_sha256 -cne $ExpectedPlanSha256 -or $preview.runtime_sha256 -cne $ExpectedRuntimeSha256) {
    throw 'M2 plan/runtime requires explicit reviewed matching SHA256.'
}
$runArgs=$baseArgs+@('--execute','--expected-plan-sha256',$ExpectedPlanSha256,'--expected-runtime-sha256',$ExpectedRuntimeSha256)
if ($Action -eq 'run') {
    if ($PSCmdlet.ShouldProcess($taskName,'Execute isolated M2 research cycle')) {
        & $python @runArgs
        if ($LASTEXITCODE -ne 0) {throw 'M2 research cycle failed.'}
    }
    return
}
if ((Get-TimeZone).Id -ne 'Taipei Standard Time') {throw 'Taipei timezone required; system timezone unchanged.'}
if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {throw 'M2 task already exists; no task changed.'}
# These are explicit local Windows paths and validated fixed arguments, not shell fragments.
if ($runArgs | Where-Object {$_ -match '["\r\n]' -or $_ -match '\\$'}) {throw 'Unsupported Windows task argument.'}
$arguments=($runArgs | ForEach-Object {'"' + $_ + '"'}) -join ' '
$at=if ($Horizon -eq 3) {'22:30'} else {'23:00'}
if ($PSCmdlet.ShouldProcess($taskName,'Register separate weekly M2 research task')) {
    $spec=New-ScheduledTaskAction -Execute $python -Argument $arguments -WorkingDirectory $project
    $trigger=New-ScheduledTaskTrigger -Weekly -DaysOfWeek Saturday -At $at
    $settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 25)
    $principal=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $taskName -Action $spec -Trigger $trigger -Settings $settings -Principal $principal -Description 'M2 fixed reviewed 2330 research cycle; no production publication' | Out-Null
    @{task=$taskName;registered=$true;research_only=$true;schedule="Saturday $at Taipei"} | ConvertTo-Json
}
