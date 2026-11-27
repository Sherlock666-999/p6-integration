[CmdletBinding(SupportsShouldProcess=$true)]
param(
    [ValidateSet('plan','register','status','run','disable','remove')][string]$Action='plan',
    [string]$Version3='',
    [string]$Version5='',
    [string]$PermissionFile='',
    [string]$ConfigPath='',
    [switch]$SingleM1Slot
)
$ErrorActionPreference='Stop'
$ProjectRoot=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$WorkRoot=Join-Path $ProjectRoot 'work'
$Python=(Resolve-Path -LiteralPath (Join-Path $WorkRoot 'v3-qa312-env\Scripts\python.exe')).Path
$DefaultConfig=Join-Path $WorkRoot 'v3-intraday-proxy-task.json'
$sha=[Security.Cryptography.SHA256]::Create()
try {$suffix=([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($ProjectRoot)))).Replace('-','').Substring(0,12)} finally {$sha.Dispose()}
$TaskName="TWStock-V3-Research-$suffix-IntradayProxy-TWSE2330"
$Ownership="TWStock V3 historical minute proxy research TWSE2330 $ProjectRoot"
if ($SingleM1Slot) {
    $TaskName="TWStock-V3-Research-$suffix-M1Observation-TWSE2330"
    $Ownership="TWStock V3 single M1 observation TWSE2330 $ProjectRoot"
    $DefaultConfig=Join-Path $WorkRoot 'v3-m1-observation-task.json'
}
$Arguments='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$PSCommandPath+'" -Action run -ConfigPath "'+$DefaultConfig+'"'
if ($SingleM1Slot) {$Arguments+=' -SingleM1Slot'}
if (!$PermissionFile) {$PermissionFile=Join-Path $WorkRoot 'v3-m1-minute-permission.reviewed.json'}
$PermissionFile=[IO.Path]::GetFullPath($PermissionFile)
function Get-OwnedTask {
    $task=Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($task -and ($task.Description -ne $Ownership -or $task.Actions.Count -ne 1 -or
            $task.Actions[0].Execute -ne 'powershell.exe' -or $task.Actions[0].Arguments -ne $Arguments -or
            $task.Actions[0].WorkingDirectory -ne $ProjectRoot)) {throw 'Task ownership mismatch.'}
    return $task
}
function Read-Pins {
    if (!(Test-Path -LiteralPath $DefaultConfig -PathType Leaf) -or (Get-Item -LiteralPath $DefaultConfig).Length -gt 4096) {throw 'Bounded owned configuration required.'}
    $cfg=Get-Content -LiteralPath $DefaultConfig -Raw -Encoding UTF8|ConvertFrom-Json
    if (@($cfg.PSObject.Properties.Name).Count -ne 8 -or $cfg.schema -ne '2330-intraday-proxy-task-v1' -or
        $cfg.project -ne $ProjectRoot -or $cfg.python -ne $Python -or
        $cfg.python_sha256 -ne (Get-FileHash -LiteralPath $Python -Algorithm SHA256).Hash -or
        $cfg.version3 -notmatch '^[a-f0-9]{64}$' -or $cfg.version5 -notmatch '^[a-f0-9]{64}$' -or
        $cfg.permission_file -ne [IO.Path]::GetFullPath($cfg.permission_file) -or
        (Split-Path $cfg.permission_file -Parent) -ne $WorkRoot -or $cfg.servable -ne $false) {throw 'Unreviewed minute proxy configuration.'}
    return $cfg
}
if ($Action -eq 'plan') {
    $schedule=if ($SingleM1Slot) {@('10:29:20')} else {@('08:45','10:29:20','11:29:20','12:29:20','13:32','Windows logon')}
    @{task=$TaskName;schedule=@($schedule);scope='TWSE2330';research_only=$true;servable=$false;registered=$false;note='Missed live slots never backdated.'}|ConvertTo-Json;return
}
if ($Action -eq 'run') {
    if (!$ConfigPath -or [IO.Path]::GetFullPath($ConfigPath) -ne $DefaultConfig) {throw 'Use owned config.'}
    $cfg=Read-Pins
    if ($PSCmdlet.ShouldProcess($TaskName,'Run current minute slot only')) {
        $previous=$env:DJANGO_SETTINGS_MODULE;Push-Location -LiteralPath $ProjectRoot
        try {
            $env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
            $log=Join-Path $WorkRoot ('v3-intraday-proxy-task-'+[guid]::NewGuid().ToString('N')+'.log')
            $cycleArguments=@('manage.py','run_historical_minute_shadow_cycle','--root',$WorkRoot,
                '--version-3',$cfg.version3,'--version-5',$cfg.version5,'--permission-file',$cfg.permission_file,'--execute')
            if ($SingleM1Slot) {$cycleArguments+='--single-m1-slot'}
            & $Python @cycleArguments *> $log
            $code=$LASTEXITCODE;Get-Content -LiteralPath $log
            if ($code -ne 0) {throw 'Minute proxy cycle failed; inspect local log.'}
        } finally {$env:DJANGO_SETTINGS_MODULE=$previous;Pop-Location}
    }
    return
}
$task=Get-OwnedTask
if ($Action -in @('status','disable','remove')) {
    if (!$task) {@{task=$TaskName;status='not_registered'}|ConvertTo-Json;return}
    if ($Action -eq 'status') {
        $info=Get-ScheduledTaskInfo -TaskName $TaskName
        @{task=$TaskName;state=[string]$task.State;last_run=$info.LastRunTime;last_result=$info.LastTaskResult;next_run=$info.NextRunTime}|ConvertTo-Json;return
    }
    if ([string]$task.State -in @('Running','Queued')) {throw 'Observe current task before changing.'}
    if ($PSCmdlet.ShouldProcess($TaskName,$Action)) {
        if ($Action -eq 'disable') {Disable-ScheduledTask -TaskName $TaskName|Out-Null}
        else {Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false}
    }
    return
}
if ($task) {throw 'Owned task already exists; inspect before registering.'}
if ((Get-TimeZone).Id -ne 'Taipei Standard Time' -or $Version3 -notmatch '^[a-f0-9]{64}$' -or
    $Version5 -notmatch '^[a-f0-9]{64}$' -or (Split-Path $PermissionFile -Parent) -ne $WorkRoot -or
    !(Test-Path -LiteralPath $PermissionFile -PathType Leaf)) {throw 'Taipei timezone, two explicit model versions and existing private reviewed permission required.'}
if ($PSCmdlet.ShouldProcess($TaskName,'Register bounded 2330 research slot task')) {
    if (Test-Path -LiteralPath $DefaultConfig) {
        $cfg=Read-Pins
        if ($cfg.version3 -ne $Version3 -or $cfg.version5 -ne $Version5 -or $cfg.permission_file -ne $PermissionFile) {throw 'Existing pins differ; archive reviewed configuration before changing.'}
    } else {
        [ordered]@{schema='2330-intraday-proxy-task-v1';project=$ProjectRoot;python=$Python;
            python_sha256=(Get-FileHash -LiteralPath $Python -Algorithm SHA256).Hash;
            version3=$Version3;version5=$Version5;permission_file=$PermissionFile;servable=$false}|ConvertTo-Json|Set-Content -LiteralPath $DefaultConfig -Encoding UTF8
    }
    $triggers=@()
    $clocks=if ($SingleM1Slot) {@('10:29:20')} else {@('08:45:00','10:29:20','11:29:20','12:29:20','13:32:00')}
    foreach ($clock in $clocks) {
        $at=[datetime]::Today.Add([timespan]::Parse($clock))
        if ($SingleM1Slot) {
            $triggers+=New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At $at
        } else {
            $triggers+=New-ScheduledTaskTrigger -Daily -At $at
        }
    }
    if (!$SingleM1Slot) {$triggers+=New-ScheduledTaskTrigger -AtLogOn -User ([Security.Principal.WindowsIdentity]::GetCurrent().Name)}
    $principal=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    if ($SingleM1Slot) {
        $settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 3)
    } else {
        $settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
    }
    $actionSpec=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $Arguments -WorkingDirectory $ProjectRoot
    Register-ScheduledTask -TaskName $TaskName -Action $actionSpec -Trigger $triggers -Settings $settings -Principal $principal -Description $Ownership|Out-Null
    @{task=$TaskName;registered=$true;research_only=$true;servable=$false}|ConvertTo-Json
}
