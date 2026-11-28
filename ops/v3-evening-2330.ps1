[CmdletBinding()]
param([ValidateSet('plan','status','register-disabled','refresh-disabled','run')][string]$Action = 'plan')
$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$work = Join-Path $project 'work'
$name = 'TWStock-V3-2330-EveningIntegrated'
$description = "TWSE2330 19:55 integrated research $project"
$python = Join-Path $work 'v3-qa312-env\Scripts\python.exe'
$arguments = '-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "' + $PSCommandPath + '" -Action run'

function Get-OwnedEveningTask {
    $task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    if ($task -and ($task.Description -ne $description -or $task.Actions.Count -ne 1 -or
            $task.Actions[0].Execute -ne 'powershell.exe' -or $task.Actions[0].Arguments -ne $arguments -or
            $task.Actions[0].WorkingDirectory -ne $project)) { throw 'Task ownership mismatch' }
    return $task
}

if ($Action -eq 'plan') {
    @{task=$name; clock='19:55'; resume_on_logon=$true; wake=$false; starts_on_battery=$false; registered=$false} | ConvertTo-Json
    return
}
if ($Action -eq 'status') {
    $task = Get-OwnedEveningTask
    if (!$task) { @{task=$name;status='not_registered'} | ConvertTo-Json; return }
    $info = Get-ScheduledTaskInfo -TaskName $name -TaskPath $task.TaskPath
    $history = Get-WinEvent -ListLog 'Microsoft-Windows-TaskScheduler/Operational' -ErrorAction SilentlyContinue
    $hasRun = $info.LastRunTime.Year -ge 2000 -and $info.LastTaskResult -ne 0x41303
    @{task=$name;state=[string]$task.State; wake=$task.Settings.WakeToRun;
      starts_on_battery=(-not $task.Settings.DisallowStartIfOnBatteries); trigger=$task.Triggers[0].StartBoundary;
      resume_on_logon=([bool]($task.Triggers | Where-Object {$_.CimClass.CimClassName -eq 'MSFT_TaskLogonTrigger'}));
      restart_count=$task.Settings.RestartCount;
      scheduled_start_when_available=$task.Settings.StartWhenAvailable;
      last_run=if ($hasRun) {$info.LastRunTime.ToString('o')} else {$null};
      last_result=if ($hasRun) {$info.LastTaskResult} else {$null};
      next_run=if ($info.NextRunTime.Year -ge 2000) {$info.NextRunTime.ToString('o')} else {$null};
      missed_runs=$info.NumberOfMissedRuns;
      event_history_enabled=if ($null -ne $history) {$history.IsEnabled} else {$null}} | ConvertTo-Json
    return
}
if ($Action -in @('register-disabled','refresh-disabled')) {
    if ((Get-TimeZone).Id -ne 'Taipei Standard Time' -or !(Test-Path -LiteralPath $python -PathType Leaf)) {
        throw 'Taipei timezone and existing isolated Python required'
    }
    $task = Get-OwnedEveningTask
    $triggers = @(
        (New-ScheduledTaskTrigger -Daily -At '19:55'),
        (New-ScheduledTaskTrigger -AtLogOn -User ([Security.Principal.WindowsIdentity]::GetCurrent().Name))
    )
    $taskSettings = New-ScheduledTaskSettingsSet -Disable -StartWhenAvailable -MultipleInstances IgnoreNew `
        -RestartCount 1 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Minutes 70)
    if ($Action -eq 'refresh-disabled') {
        if (!$task -or $task.State -ne 'Disabled' -or $task.Settings.Enabled) { throw 'Expected owned, disabled task' }
        $backup = Join-Path $work ('v3-evening-task-before-refresh-' + [guid]::NewGuid().ToString('N') + '.xml')
        Export-ScheduledTask -TaskName $name -TaskPath $task.TaskPath | Set-Content -LiteralPath $backup -Encoding Unicode
        Set-ScheduledTask -TaskName $name -TaskPath $task.TaskPath -Trigger $triggers -Settings $taskSettings | Out-Null
    } else {
        if ($task) { throw 'Task already exists' }
        $actionSpec = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arguments -WorkingDirectory $project
        Register-ScheduledTask -TaskName $name -Description $description -Action $actionSpec -Trigger $triggers -Settings $taskSettings | Out-Null
    }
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
