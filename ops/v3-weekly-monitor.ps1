[CmdletBinding(SupportsShouldProcess=$true)]
param([ValidateSet('plan','register','run','status','start','disable','remove')][string]$Action='plan',
      [string]$ConfigPath='')
$ErrorActionPreference='Stop'
$ProjectRoot=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$WorkRoot=Join-Path $ProjectRoot 'work'
$PythonPath=(Resolve-Path -LiteralPath (Join-Path $WorkRoot 'v3-qa312-env\Scripts\python.exe')).Path
$sha=[Security.Cryptography.SHA256]::Create()
try {$suffix=([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($ProjectRoot)))).Replace('-','').Substring(0,12)} finally {$sha.Dispose()}
$TaskName="TWStock-V3-Research-$suffix-WeeklyMonitor"
$Ownership="TWStock V3 weekly research evidence $ProjectRoot"
$DefaultConfig=Join-Path $WorkRoot 'v3-weekly-monitor-task.json'
$taskArguments='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$PSCommandPath+
    '" -Action run -ConfigPath "'+$DefaultConfig+'"'
$expected=[ordered]@{schema='weekly-research-task-v1';project=$ProjectRoot;python=$PythonPath;
    python_sha256=(Get-FileHash -LiteralPath $PythonPath -Algorithm SHA256).Hash;
    research_root=$WorkRoot;requests=0;mysql_writes=0;training=$false;publish=$false}
function Read-OwnedConfig {
    if (!(Test-Path -LiteralPath $DefaultConfig -PathType Leaf) -or (Get-Item -LiteralPath $DefaultConfig).Length -gt 10000) {
        throw 'Owned bounded weekly configuration required.'
    }
    $config=Get-Content -LiteralPath $DefaultConfig -Raw -Encoding UTF8|ConvertFrom-Json
    if (@($config.PSObject.Properties.Name).Count -ne $expected.Count) {throw 'Weekly configuration changed.'}
    foreach ($name in $expected.Keys) {
        if ((ConvertTo-Json -InputObject $config.$name -Compress) -cne
                (ConvertTo-Json -InputObject $expected[$name] -Compress)) {throw 'Weekly configuration changed.'}
    }
}
function Get-OwnedWeeklyTask {
    $task=Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($task -and ($task.Description -ne $Ownership -or $task.Actions.Count -ne 1 -or
            $task.Actions[0].Execute -ne 'powershell.exe' -or $task.Actions[0].Arguments -ne $taskArguments -or
            $task.Actions[0].WorkingDirectory -ne $ProjectRoot)) {throw 'Weekly task ownership mismatch.'}
    return $task
}
if ($Action -eq 'plan') {
    @{task=$TaskName;schedule='Sunday 04:00 Taipei';configuration=$expected;registered=$false}|ConvertTo-Json -Depth 4;return
}
if ($Action -eq 'run') {
    if (!$ConfigPath -or [IO.Path]::GetFullPath($ConfigPath) -ne $DefaultConfig) {throw 'Use owned weekly configuration.'}
    Read-OwnedConfig
    if ($PSCmdlet.ShouldProcess($TaskName,'Save immutable local evidence report')) {
        $previous=$env:DJANGO_SETTINGS_MODULE
        Push-Location -LiteralPath $ProjectRoot
        try {
            $env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
            $log=Join-Path $WorkRoot ('v3-weekly-task-run-'+[guid]::NewGuid().ToString('N')+'.log')
            & $PythonPath manage.py report_research_weekly --root $WorkRoot --execute *> $log
            $code=$LASTEXITCODE;Get-Content -LiteralPath $log
            if ($code -ne 0) {throw 'Weekly evidence report failed; previous reports retained.'}
        } finally {$env:DJANGO_SETTINGS_MODULE=$previous;Pop-Location}
    }
    return
}
$task=Get-OwnedWeeklyTask
if ($Action -in @('status','start','disable','remove')) {
    if (!$task) {@{task=$TaskName;status='not_registered'}|ConvertTo-Json;return}
    if ($Action -eq 'status') {
        $info=Get-ScheduledTaskInfo -TaskName $TaskName
        @{task=$TaskName;state=[string]$task.State;last_run=$info.LastRunTime.ToString('o');
          last_result=$info.LastTaskResult;next_run=$info.NextRunTime.ToString('o')}|ConvertTo-Json
    } elseif ($PSCmdlet.ShouldProcess($TaskName,$Action)) {
        if ($Action -eq 'start') {
            Read-OwnedConfig
            if ([string]$task.State -in @('Running','Queued')) {throw 'Observe the active weekly task.'}
            Start-ScheduledTask -TaskName $TaskName
        } elseif ($Action -eq 'disable') {Disable-ScheduledTask -TaskName $TaskName|Out-Null}
        else {
            if ([string]$task.State -in @('Running','Queued')) {throw 'Wait for the active task before removal.'}
            Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        }
    }
    return
}
if ((Get-TimeZone).Id -ne 'Taipei Standard Time') {throw 'Taipei timezone required; settings unchanged.'}
if ($task) {throw 'Weekly task exists; inspect before changing.'}
if ($PSCmdlet.ShouldProcess($TaskName,'Register weekly local evidence report')) {
    if (Test-Path -LiteralPath $DefaultConfig) {Read-OwnedConfig}
    else {$expected|ConvertTo-Json -Depth 4|Set-Content -LiteralPath $DefaultConfig -Encoding UTF8}
    $actionSpec=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $taskArguments -WorkingDirectory $ProjectRoot
    $trigger=New-ScheduledTaskTrigger -Weekly -WeeksInterval 1 -DaysOfWeek Sunday -At '04:00'
    $settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 15)
    $principal=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $TaskName -Action $actionSpec -Trigger $trigger -Settings $settings -Principal $principal -Description $Ownership|Out-Null
    @{task=$TaskName;registered=$true;mysql_writes=0;requests=0;training=$false}|ConvertTo-Json
}
