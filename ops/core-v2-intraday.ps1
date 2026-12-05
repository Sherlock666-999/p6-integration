[CmdletBinding()]
param([ValidateSet('run','register','status','disable','check')][string]$Action='status')
$ErrorActionPreference='Stop'
$project=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$name='TWStock-Research-CORE-V2-Intraday'
$owner="Isolated CORE V2 2330 one-minute observation and five-minute research for $project"
$folder=Join-Path $project 'work/core-v2/intraday-live'
$disabled=Join-Path $folder 'disabled'
if ($Action -in @('run','check')) {
    $local=[TimeZoneInfo]::ConvertTimeBySystemTimeZoneId([DateTimeOffset]::UtcNow,'Taipei Standard Time')
    if ($Action -eq 'run' -and ($local.DayOfWeek -in @('Saturday','Sunday') -or
        $local.TimeOfDay.TotalMinutes -lt 540 -or $local.TimeOfDay.TotalMinutes -ge 810 -or
        (Test-Path -LiteralPath $disabled))) {
        Write-Output '{"status":"outside_session_or_disabled","requests":0}'
        exit 0
    }
    $python=Join-Path $project 'work/v3-qa312-env/Scripts/python.exe'
    $entry=Join-Path $project 'work/run_core_v2_intraday_live.py'
    $env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
    $env:PYTHONIOENCODING='utf-8'
    Push-Location -LiteralPath $project
    try {
        if ($Action -eq 'check') {
            & $python $entry --check
        } else {
            New-Item -Path $folder -ItemType Directory -Force | Out-Null
            & $python $entry *>> (Join-Path $folder 'worker.log')
        }
        exit $LASTEXITCODE
    } finally { Pop-Location }
}
$task=Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($task -and $task.Description -ne $owner) {throw 'Research task ownership mismatch'}
if ($Action -eq 'register' -and !$task) {
    if ((Get-TimeZone).Id -ne 'Taipei Standard Time') {throw 'Taipei local time required'}
    $account=[Security.Principal.WindowsIdentity]::GetCurrent().Name
    $argsText='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$PSCommandPath+'" -Action run'
    $spec=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $argsText -WorkingDirectory $project
    $triggers=@(New-ScheduledTaskTrigger -Weekly -At '09:00' -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday
                New-ScheduledTaskTrigger -AtLogOn -User $account)
    $settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 5)
    $principal=New-ScheduledTaskPrincipal -UserId $account -LogonType Interactive -RunLevel Limited
    $task=Register-ScheduledTask -TaskName $name -Description $owner -Action $spec -Trigger $triggers -Settings $settings -Principal $principal
}
if ($task) {
    if ($Action -eq 'disable') {
        New-Item -Path $folder -ItemType Directory -Force | Out-Null
        New-Item -Path $disabled -ItemType File -Force | Out-Null
        Disable-ScheduledTask -InputObject $task | Out-Null
    } elseif ($Action -eq 'register' -and $task.State -eq 'Disabled') {
        if (Test-Path -LiteralPath $disabled) {Remove-Item -LiteralPath $disabled}
        Enable-ScheduledTask -InputObject $task | Out-Null
    }
    Get-ScheduledTask -TaskName $name | Select-Object TaskName,State
    Get-ScheduledTaskInfo -TaskName $name | Select-Object LastRunTime,LastTaskResult,NextRunTime
}
