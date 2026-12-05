[CmdletBinding()]
param([ValidateSet('register','start','stop','status','run','unregister')][string]$Action='status')
$ErrorActionPreference='Stop'
$project=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$name='TWStock-News-Intelligence-V1'
$description="Independent SQLite news collector for $project"
$stopFile=Join-Path $project 'work/news-intelligence-v1.stop'
$python=Join-Path $project 'work/v3-qa312-env/Scripts/python.exe'
if ($Action -eq 'run') {
    $env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
    $env:PYTHONIOENCODING='utf-8'
    Push-Location -LiteralPath $project
    try {
        & $python -u manage.py run_news_intelligence --loop *>> (Join-Path $project 'work/news-intelligence-worker.log')
        exit $LASTEXITCODE
    } finally { Pop-Location }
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
        $logon=New-ScheduledTaskTrigger -AtLogOn -User $principal.UserId
        $watchdog=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Minutes 5)
        $settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)
        Register-ScheduledTask -TaskName $name -Description $description -Action $target -Trigger @($logon,$watchdog) -Principal $principal -Settings $settings | Select-Object TaskName,State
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
