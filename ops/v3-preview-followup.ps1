[CmdletBinding()]
param([ValidateSet('plan', 'register', 'run', 'recover', 'status')][string]$Action = 'plan', [switch]$Daily)

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$work = Join-Path $project 'work'
$python = Join-Path $work 'v3-qa312-env\Scripts\python.exe'
$name = 'TWStock-V3-2330-PreviewFollowup-20261130'
$schedule = @('2026-11-30T20:10:00', '2026-12-02T20:10:00', '2026-12-04T20:10:00')
$description = "2330 limited post-close research follow-up $project"
if ($Daily) {
    $name = 'TWStock-V3-2330-DailyFollowup'
    $description = "2330 separately authorized daily post-close research follow-up $project"
}

if ($Action -eq 'plan') {
    $times = if ($Daily) { @('Daily 20:10 Taipei (calendar checked)') } else { $schedule }
    @{ task = $name; taipei_times = @($times); wake = $false; on_battery = $false;
       requires_separate_daily_grant = [bool]$Daily; registered = $false } | ConvertTo-Json
    exit 0
}
if ($Action -eq 'status') {
    $task = Get-ScheduledTask -TaskName $name
    if ($task.Description -ne $description) { throw 'Task ownership mismatch' }
    $task | Get-ScheduledTaskInfo | Select-Object LastRunTime, LastTaskResult, NextRunTime
    $task.Triggers | Select-Object StartBoundary, Enabled
    $task.Settings | Select-Object WakeToRun, DisallowStartIfOnBatteries, StartWhenAvailable
    exit 0
}
if ($Action -eq 'register') {
    if ((Get-TimeZone).Id -ne 'Taipei Standard Time') { throw 'Registration requires Taipei local time' }
    if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { throw 'Task already exists' }
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Isolated Python is missing' }
    $env:DJANGO_SETTINGS_MODULE = 'config.readonly_acceptance_settings'
    $env:DJANGO_DEBUG = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    Push-Location -LiteralPath $project
    $preflightArguments = @('manage.py', 'run_2330_preview_followup', '--root', $work)
    if ($Daily) { $preflightArguments += '--daily' }
    try { $preflight = & $python @preflightArguments }
    finally { Pop-Location }
    if ($LASTEXITCODE -ne 0 -or ($preflight | ConvertFrom-Json).status -ne 'ready_to_schedule') {
        throw 'Offline preflight did not qualify'
    }
    $argsForTask = '-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "' + $PSCommandPath + '" -Action run'
    if ($Daily) {
        $argsForTask += ' -Daily'
        $triggers = @(New-ScheduledTaskTrigger -Daily -At '20:10')
        # Missed runs may settle retained evidence; the command independently
        # gates today's capture on local clock, calendar and a separate grant.
        $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
    } else {
        $triggers = foreach ($stamp in $schedule) {
            New-ScheduledTaskTrigger -Once -At ([datetime]::ParseExact($stamp, 'yyyy-MM-ddTHH:mm:ss', [cultureinfo]::InvariantCulture))
        }
        $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 3)
    }
    $taskAction = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $argsForTask -WorkingDirectory $project
    Register-ScheduledTask -TaskName $name -Description $description -Action $taskAction -Trigger $triggers -Settings $settings | Out-Null
    exit 0
}

$env:DJANGO_SETTINGS_MODULE = 'config.readonly_acceptance_settings'
$env:DJANGO_DEBUG = '1'
$env:PYTHONIOENCODING = 'utf-8'
$log = Join-Path $work ('v3-2330-followup-scheduled-' + (Get-Date -Format yyyyMMdd-HHmmss-fff) + '-' + [guid]::NewGuid().ToString('N') + '.log')
Push-Location -LiteralPath $project
try {
    $arguments = @('manage.py', 'run_2330_preview_followup', '--root', $work, '--execute')
    if ($Action -eq 'recover') { $arguments += '--settle-retained-only' }
    else { $arguments += '--retry-unspent-once' }
    if ($Daily) { $arguments += '--daily' }
    $previousErrorPolicy = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $python @arguments *> $log
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $previousErrorPolicy }
    Get-Content -LiteralPath $log
    exit $code
} finally { Pop-Location }
