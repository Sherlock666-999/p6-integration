[CmdletBinding()]
param([ValidateSet('register','schedule-v2','start','stop','status','run','unregister')][string]$Action='status')
$ErrorActionPreference='Stop'
$project=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$name='TWStock-News-Intelligence-V1'
$description="Independent SQLite news collector for $project"
$stopFile=Join-Path $project 'work/news-intelligence-v1.stop'
$python=Join-Path $project 'work/v3-qa312-env/Scripts/python.exe'
if ($Action -eq 'run') {
    $taipei=[TimeZoneInfo]::ConvertTimeBySystemTimeZoneId([DateTimeOffset]::UtcNow,'Taipei Standard Time')
    $seconds=$taipei.TimeOfDay.TotalSeconds
    if ($taipei.DayOfWeek -in @('Saturday','Sunday') -or
        !(($seconds -ge 30600 -and $seconds -lt 31500) -or
          ($seconds -ge 32400 -and $seconds -lt 48600) -or
          ($seconds -ge 71400 -and $seconds -lt 72600))) { exit 0 }
    $env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
    $env:PYTHONIOENCODING='utf-8'
    Push-Location -LiteralPath $project
    try {
        & $python -u manage.py run_news_intelligence --loop *>> (Join-Path $project 'work/news-intelligence-worker.log')
        exit $LASTEXITCODE
    } finally { Pop-Location }
}
function New-NewsTriggers($userId) {
    if ((Get-TimeZone).Id -ne 'Taipei Standard Time') { throw 'The three Task Scheduler windows require Taipei local time.' }
    New-ScheduledTaskTrigger -AtLogOn -User $userId
    foreach($at in @('08:30','09:00','19:50')) {
        New-ScheduledTaskTrigger -Weekly -At $at -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday
    }
}
function New-NewsSettings {
    New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 5) -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 1)
}
$task=Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($task -and $task.Description -ne $description) { throw 'News task ownership mismatch' }
function Stop-NewsTask {
    if (!$task) { return }
    New-Item -ItemType File -Path $stopFile -Force | Out-Null
    Disable-ScheduledTask -InputObject $task | Out-Null
    $deadline=(Get-Date).AddSeconds(45)
    while (@(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {
        $_.ExecutablePath -eq $python -and $_.CommandLine.EndsWith(' -u manage.py run_news_intelligence --loop')
    }).Count) {
        if ((Get-Date) -ge $deadline) { throw 'Collector has not finished its current request. The stop signal remains set.' }
        Start-Sleep -Seconds 1
    }
}
switch ($Action) {
    'register' {
        if ($task) { throw 'News task already registered' }
        $argsText='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$PSCommandPath+'" -Action run'
        $target=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $argsText -WorkingDirectory $project
        $principal=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
        Register-ScheduledTask -TaskName $name -Description $description -Action $target -Trigger @(New-NewsTriggers $principal.UserId) -Principal $principal -Settings (New-NewsSettings) | Select-Object TaskName,State
    }
    'schedule-v2' {
        if (!$task) { throw 'Register the isolated task first' }
        $triggers=@(New-NewsTriggers $task.Principal.UserId)
        Stop-NewsTask
        Set-ScheduledTask -TaskName $name -TaskPath $task.TaskPath -Trigger $triggers -Settings (New-NewsSettings) | Out-Null
        if (Test-Path -LiteralPath $stopFile) { Remove-Item -LiteralPath $stopFile }
        Enable-ScheduledTask -TaskName $name | Select-Object TaskName,State
    }
    'start' {
        if (!$task) { throw 'Register the isolated task first' }
        if (Test-Path -LiteralPath $stopFile) { Remove-Item -LiteralPath $stopFile }
        Enable-ScheduledTask -InputObject $task | Out-Null
        Start-ScheduledTask -InputObject $task
    }
    'stop' { Stop-NewsTask }
    'status' { if ($task) { $task | Select-Object TaskName,State; Get-ScheduledTaskInfo -InputObject $task | Select-Object LastRunTime,LastTaskResult,NextRunTime } }
    'unregister' { if ($task) { Stop-NewsTask; Unregister-ScheduledTask -InputObject $task -Confirm:$false } }
}
