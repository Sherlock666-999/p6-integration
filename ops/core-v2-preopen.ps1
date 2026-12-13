[CmdletBinding()]
param([ValidateSet('run','register','status','disable')][string]$Action='status')
$ErrorActionPreference='Stop'
$project=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$name='TWStock-Research-CORE-V2-Preopen'
$owner="Isolated CORE V2 08:45 baseline for $project"
$work=Join-Path $project 'work'
if ($Action -eq 'run') {
    $now=[TimeZoneInfo]::ConvertTimeBySystemTimeZoneId([DateTimeOffset]::UtcNow,'Taipei Standard Time')
    $slot=$now.ToString('HH:mm')
    if ($now.DayOfWeek -in @('Saturday','Sunday') -or $slot -notin @('08:35','08:45','20:07')) { exit 0 }
    $python=Join-Path $work 'v3-qa312-env/Scripts/python.exe'
    $env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
    $env:PYTHONIOENCODING='utf-8'
    $folder=Join-Path $work 'core-v2'
    New-Item -ItemType Directory -Path $folder -Force | Out-Null
    Push-Location -LiteralPath $project
    try {
        $entry=if ($slot -eq '08:35') { 'core_v2_overnight.py' } else { 'run_core_v2_preopen.py' }
        $runArgs=@((Join-Path $work $entry))
        if ($slot -eq '20:07') { $runArgs += '--settle' }
        & $python @runArgs *>> (Join-Path $folder 'preopen.log')
        $status=$LASTEXITCODE
        if ($slot -eq '20:07' -and $status -eq 0) {
            & $python (Join-Path $work 'run_core_v2_news_reactions.py') --write *>> (Join-Path $folder 'preopen.log')
            $status=$LASTEXITCODE
        }
        if ($slot -eq '20:07') {
            & $python (Join-Path $work 'run_core_v2_npa.py') --reconcile *>> (Join-Path $folder 'preopen.log')
            if ($LASTEXITCODE -ne 0) { Add-Content -LiteralPath (Join-Path $folder 'preopen.log') -Value '{"status":"npa_reconcile_unavailable"}' }
        }
        exit $status
    } finally { Pop-Location }
}
$task=Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($task -and $task.Description -ne $owner) { throw 'Pre-open task ownership mismatch' }
if ($Action -eq 'register') {
    if ((Get-TimeZone).Id -ne 'Taipei Standard Time') { throw 'The pre-open trigger requires Taipei local time.' }
    $argument='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$PSCommandPath+'" -Action run'
    $spec=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $argument -WorkingDirectory $project
    $triggers=@(foreach ($at in @('08:35','08:45','20:07')) {
        New-ScheduledTaskTrigger -Weekly -At $at -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday
    })
    $settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 7)
    if ($task) {
        $task=Set-ScheduledTask -TaskName $name -TaskPath $task.TaskPath -Action $spec -Trigger $triggers -Settings $settings
    } else {
        $principal=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
        $task=Register-ScheduledTask -TaskName $name -Description $owner -Action $spec -Trigger $triggers -Settings $settings -Principal $principal
    }
}
if ($task) {
    if ($Action -eq 'disable') { Disable-ScheduledTask -InputObject $task | Out-Null }
    Get-ScheduledTask -TaskName $name | Select-Object TaskName,State
    Get-ScheduledTaskInfo -TaskName $name | Select-Object LastRunTime,LastTaskResult,NextRunTime
}
