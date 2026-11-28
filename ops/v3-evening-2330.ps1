[CmdletBinding()]
param([ValidateSet('plan','status','register-disabled','run')][string]$Action = 'plan')
$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$work = Join-Path $project 'work'
$name = 'TWStock-V3-2330-EveningIntegrated'
$description = "TWSE2330 19:55 integrated research $project"
$python = Join-Path $work 'v3-qa312-env\Scripts\python.exe'
$arguments = '-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "' + $PSCommandPath + '" -Action run'

if ($Action -eq 'plan') {
    @{task=$name; clock='19:55'; wake=$false; starts_on_battery=$false; registered=$false} | ConvertTo-Json
    return
}
if ($Action -eq 'status') {
    $task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    if (!$task) { @{task=$name;status='not_registered'} | ConvertTo-Json; return }
    if ($task.Description -ne $description -or $task.Actions.Arguments -ne $arguments) { throw 'Task ownership mismatch' }
    @{task=$name;state=[string]$task.State; wake=$task.Settings.WakeToRun;
      starts_on_battery=(-not $task.Settings.DisallowStartIfOnBatteries); trigger=$task.Triggers[0].StartBoundary} | ConvertTo-Json
    return
}
if ($Action -eq 'register-disabled') {
    if ((Get-TimeZone).Id -ne 'Taipei Standard Time' -or !(Test-Path -LiteralPath $python -PathType Leaf)) {
        throw 'Taipei timezone and existing isolated Python required'
    }
    if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { throw 'Task already exists' }
    $actionSpec = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arguments -WorkingDirectory $project
    $trigger = New-ScheduledTaskTrigger -Daily -At '19:55'
    $taskSettings = New-ScheduledTaskSettingsSet -Disable -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 70)
    Register-ScheduledTask -TaskName $name -Description $description -Action $actionSpec -Trigger $trigger -Settings $taskSettings | Out-Null
    return
}
$env:DJANGO_SETTINGS_MODULE = 'config.readonly_acceptance_settings'
$env:DJANGO_DEBUG = '1'
$env:PYTHONIOENCODING = 'utf-8'
$log = Join-Path $work ('v3-evening-task-' + [guid]::NewGuid().ToString('N') + '.log')
Push-Location -LiteralPath $project
try {
    $ErrorActionPreference = 'Continue'
    & $python manage.py run_2330_evening_cycle --execute *> $log
    exit $LASTEXITCODE
} finally { Pop-Location }
