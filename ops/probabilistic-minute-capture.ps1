[CmdletBinding()]
param([ValidateSet('plan','status','register','run','disable','remove')][string]$Action='plan')
$ErrorActionPreference='Stop'
$utilityModule=Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Utility\Microsoft.PowerShell.Utility.psd1'
$schedulerModule=Join-Path $PSHOME 'Modules\ScheduledTasks\ScheduledTasks.psd1'
Import-Module -Name $utilityModule -ErrorAction Stop
Import-Module -Name $schedulerModule -ErrorAction Stop
$ProjectRoot=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$WorkRoot=Join-Path $ProjectRoot 'work'
$Python=(Resolve-Path -LiteralPath (Join-Path $WorkRoot 'v3-qa312-env\Scripts\python.exe')).Path
$PermissionFile=Join-Path $WorkRoot 'v3-m1-minute-permission.reviewed.json'
$ConfigPath=Join-Path $WorkRoot 'probabilistic-minute-capture-task.json'
$TaskName='TWStock-Research-ProbabilisticMinuteSource'
$Ownership="TWStock CORE research-only minute capture 2330 $ProjectRoot"
$Arguments='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$PSCommandPath+'" -Action run'
$CaptureTimes=@('09:04:20','11:59:20','12:59:20')

function Get-FileSha([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}
function Read-Config {
    if (!(Test-Path -LiteralPath $ConfigPath -PathType Leaf) -or (Get-Item -LiteralPath $ConfigPath).Length -gt 4096) {
        throw 'Owned source-capture configuration is unavailable.'
    }
    $config=Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if (@($config.PSObject.Properties.Name).Count -ne 8 -or
        $config.schema -ne 'probabilistic-minute-capture-task-v1' -or
        $config.project -ne $ProjectRoot -or $config.python -ne $Python -or
        $config.python_sha256 -ne (Get-FileSha $Python) -or
        $config.script_sha256 -ne (Get-FileSha $PSCommandPath) -or
        $config.permission_file -ne $PermissionFile -or
        $config.endpoint -ne 'https://api.fugle.tw/marketdata/v1.0/stock/intraday/candles/2330?timeframe=1&sort=asc' -or
        ($config.capture_times -join ',') -ne ($CaptureTimes -join ',')) {
        throw 'Source-capture task pins changed; review before running.'
    }
    return $config
}
function Get-OwnedTask {
    $task=Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($task -and ($task.Description -ne $Ownership -or $task.Actions.Count -ne 1 -or
        $task.Actions[0].Execute -ne 'powershell.exe' -or $task.Actions[0].Arguments -ne $Arguments -or
        $task.Actions[0].WorkingDirectory -ne $ProjectRoot)) {
        throw 'Task identity mismatch; no schedule changed.'
    }
    return $task
}
function Write-RunEvent($Status,$ForecastSlot=$null,$ExitCode=$null) {
    $folder=Join-Path $WorkRoot 'probabilistic-core-v1'
    New-Item -Path $folder -ItemType Directory -Force | Out-Null
    $log=Join-Path $folder 'minute-captures.jsonl'
    $row=[ordered]@{status=$Status;observed_at=[datetime]::UtcNow.ToString('o')}
    if($ForecastSlot){$row.forecast_slot=$ForecastSlot}
    if($null -ne $ExitCode){$row.exit_code=$ExitCode}
    Add-Content -LiteralPath $log -Value ($row|ConvertTo-Json -Compress) -Encoding UTF8
}

if ($Action -eq 'plan') {
    $task=Get-OwnedTask
    @{task=$TaskName;capture_times=$CaptureTimes;forecast_times=@('09:05','12:00','13:00');
      endpoint='FugleMinuteCandleProvider';scope='TWSE2330';requests_per_capture=1;
      mysql_writes=0;formal_schedule_changes=0;research_only=$true;backfill=$false;registered=[bool]$task}|
        ConvertTo-Json -Depth 4
    return
}
if ($Action -eq 'register') {
    if ((Get-TimeZone).Id -ne 'Taipei Standard Time' -or !(Test-Path -LiteralPath $PermissionFile -PathType Leaf)) {
        throw 'Taipei time zone and existing reviewed M1 scope are required.'
    }
    if (!(Get-OwnedTask)) {
        $scriptHash=Get-FileSha $PSCommandPath
        if (Test-Path -LiteralPath $ConfigPath) {$null=Read-Config}
        else {
            $config=[ordered]@{schema='probabilistic-minute-capture-task-v1';project=$ProjectRoot;
                python=$Python;python_sha256=(Get-FileSha $Python);script_sha256=$scriptHash;
                permission_file=$PermissionFile;
                endpoint='https://api.fugle.tw/marketdata/v1.0/stock/intraday/candles/2330?timeframe=1&sort=asc';
                capture_times=$CaptureTimes}
            $temp=$ConfigPath+'.'+[guid]::NewGuid().ToString('N')+'.pending'
            $config|ConvertTo-Json -Depth 4|Set-Content -LiteralPath $temp -Encoding UTF8
            Move-Item -LiteralPath $temp -Destination $ConfigPath
        }
        $triggers=@()
        foreach($capture in $CaptureTimes){
            $at=[datetime]::Today.Add([timespan]::Parse($capture))
            $triggers+=New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At $at
        }
        $principal=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
        $settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 2) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        $actionSpec=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $Arguments -WorkingDirectory $ProjectRoot
        Register-ScheduledTask -TaskName $TaskName -Action $actionSpec -Trigger $triggers -Settings $settings -Principal $principal -Description $Ownership|Out-Null
    }
    @{task=$TaskName;registered=[bool](Get-OwnedTask);research_only=$true;formal_schedule_changes=0}|ConvertTo-Json
    return
}
$task=Get-OwnedTask
if ($Action -eq 'status') {
    if (!$task) {@{task=$TaskName;status='not_registered'}|ConvertTo-Json;return}
    $info=Get-ScheduledTaskInfo -TaskName $TaskName
    @{task=$TaskName;state=[string]$task.State;last_run=$info.LastRunTime;
      last_result=$info.LastTaskResult;next_run=$info.NextRunTime}|ConvertTo-Json
    return
}
if ($Action -in @('disable','remove')) {
    if (!$task) {@{task=$TaskName;status='not_registered'}|ConvertTo-Json;return}
    if ([string]$task.State -in @('Running','Queued')) {throw 'Observe current capture before changing its task.'}
    if ($Action -eq 'disable') {Disable-ScheduledTask -TaskName $TaskName|Out-Null}
    else {Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false}
    @{task=$TaskName;status=$Action}|ConvertTo-Json
    return
}

$null=Read-Config
if ((Get-TimeZone).Id -ne 'Taipei Standard Time') {throw 'Capture clock is not Asia/Taipei; no request made.'}
$now=[datetime]::Now
$slotMap=@{'09:04:20'='09:05';'11:59:20'='12:00';'12:59:20'='13:00'}
$match=$null
foreach($capture in $CaptureTimes){
    $expected=[datetime]::Today.Add([timespan]::Parse($capture))
    if ([math]::Abs(($now-$expected).TotalSeconds) -le 20) {$match=$slotMap[$capture];break}
}
if (!$match -or $now.DayOfWeek -in @('Saturday','Sunday')) {
    Write-RunEvent 'outside_capture_window_no_backfill'
    return
}
$previous=$env:DJANGO_SETTINGS_MODULE
$previousDebug=$env:DJANGO_DEBUG
Push-Location -LiteralPath $ProjectRoot
try {
    $env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
    $env:DJANGO_DEBUG='1'
    $lines=@(& $Python 'manage.py' 'capture_probabilistic_minute_source' '--root' $WorkRoot '--permission-file' $PermissionFile '--execute')
    $code=$LASTEXITCODE
    foreach($line in $lines){
        try {$outcome=$line|ConvertFrom-Json}catch{$outcome=$null}
        if($outcome -and $outcome.forecast_slot -ne $match -and $outcome.status -ne 'outside_capture_window_no_backfill') {
            throw 'Capture slot does not match the scheduled task window.'
        }
        Write-RunEvent ('source_result:'+$line) $match
    }
    if($code -ne 0){Write-RunEvent 'failed_safely' $match $code;throw 'Minute-source capture failed safely.'}
    Write-RunEvent 'process_completed' $match $code
} finally {
    $env:DJANGO_SETTINGS_MODULE=$previous
    $env:DJANGO_DEBUG=$previousDebug
    Pop-Location
}
