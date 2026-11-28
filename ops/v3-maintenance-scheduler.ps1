[CmdletBinding(SupportsShouldProcess=$true)]
param(
    [ValidateSet('plan','register','run','status','start','disable','remove')][string]$Action='plan',
    [ValidateSet('evaluate','retrain')][string]$JobKind='evaluate',
    [ValidateSet('TWSE','TPEX')][string]$Exchange='TWSE',
    [string]$ConfigPath=''
)
$ErrorActionPreference='Stop'
$ProjectRoot=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$WorkRoot=Join-Path $ProjectRoot 'work'
$PythonPath=(Resolve-Path -LiteralPath (Join-Path $WorkRoot 'v3-qa312-env\Scripts\python.exe')).Path
$sha=[Security.Cryptography.SHA256]::Create()
try {$suffix=([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($ProjectRoot)))).Replace('-','').Substring(0,12)} finally {$sha.Dispose()}
$TaskName="TWStock-V3-Research-$suffix-Maintenance-$JobKind-$Exchange"
$Ownership="TWStock V3 local research maintenance $JobKind $Exchange $ProjectRoot"
$DefaultConfig=Join-Path $WorkRoot ("v3-maintenance-task-$JobKind-$Exchange.json")
$taskArguments='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$PSCommandPath+
    '" -Action run -JobKind '+$JobKind+' -Exchange '+$Exchange+' -ConfigPath "'+$DefaultConfig+'"'
$cohort=@(if ($Exchange -eq 'TWSE') {'2330'} else {'6488'})
$expected=[ordered]@{schema='research-maintenance-task-v1';project=$ProjectRoot;python=$PythonPath;
    python_sha256=(Get-FileHash -LiteralPath $PythonPath -Algorithm SHA256).Hash;
    job_kind=$JobKind;exchange=$Exchange;symbols=$cohort;mysql_writes=0;requests=0;publish=$false;
    target='existing_exact_cash_target_only';source_configuration='not_configured';cost_profile=$null}
if ($JobKind -eq 'evaluate' -and $Exchange -eq 'TWSE') {
    $expected.target='per_prediction_exact_cash_targets'
    $expected.source_configuration='reviewed_2330_composite_conditional_sessions_v1'
}

function Get-OwnedMaintenanceTask {
    $task=Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($task -and ($task.Description -ne $Ownership -or $task.Actions.Count -ne 1 -or
            $task.Actions[0].Execute -ne 'powershell.exe' -or $task.Actions[0].Arguments -ne $taskArguments -or
            $task.Actions[0].WorkingDirectory -ne $ProjectRoot)) {throw 'Task ownership or action mismatch.'}
    return $task
}
function Read-ReviewedConfiguration {
    if (!(Test-Path -LiteralPath $DefaultConfig -PathType Leaf) -or (Get-Item -LiteralPath $DefaultConfig).Length -gt 10000) {
        throw 'Bounded owned configuration required.'
    }
    $document=Get-Content -LiteralPath $DefaultConfig -Raw -Encoding UTF8|ConvertFrom-Json
    if (@($document.PSObject.Properties.Name).Count -ne $expected.Count) {throw 'Configuration schema changed.'}
    foreach ($name in $expected.Keys) {
        $actual=ConvertTo-Json -InputObject $document.$name -Compress -Depth 4
        $wanted=ConvertTo-Json -InputObject $expected[$name] -Compress -Depth 4
        if ($actual -cne $wanted) {throw 'Review source, cost or interpreter changes before activation.'}
    }
}
if ($Action -eq 'plan') {
    @{task=$TaskName;schedule=if ($JobKind -eq 'evaluate') {'Daily 21:00 Taipei'} else {'First day of month 22:00 Taipei'};
      configuration=$expected;registered=$false;data_ready=$false;independent_oos=$false;
      note='Missing inputs are journaled; this schedule never fetches, publishes or writes MySQL.'}|ConvertTo-Json -Depth 5
    return
}
if ($Action -eq 'run') {
    if (!$ConfigPath -or [IO.Path]::GetFullPath($ConfigPath) -ne $DefaultConfig) {throw 'Use the owned configuration path.'}
    Read-ReviewedConfiguration
    if ($PSCmdlet.ShouldProcess($TaskName,'Execute local research maintenance')) {
        $log=Join-Path $WorkRoot ('v3-maintenance-task-run-'+[guid]::NewGuid().ToString('N')+'.log')
        $runOptions=@{Action='run';JobKind=$JobKind;Exchange=$Exchange;PythonPath=$PythonPath}
        if ($JobKind -eq 'retrain') {$runOptions.Symbols=$cohort}
        if ($JobKind -eq 'evaluate' -and $Exchange -eq 'TWSE') {
            $runOptions.Symbols=@('2330')
            $runOptions.ActionSource='2330IssuerDividendAndReviewedCapital-v1'
            $runOptions.ConstraintSource='2330ReviewedConditionalCashSession-v1'
        }
        # Replay the private log even when the underlying worker throws. The
        # coordinator must retain actual business evidence, not just exit 1.
        try {
            & (Join-Path $PSScriptRoot 'v3-maintenance.ps1') @runOptions *> $log
        } finally {
            if (Test-Path -LiteralPath $log -PathType Leaf) {
                Get-Content -LiteralPath $log -Encoding UTF8
            }
        }
    }
    return
}
$task=Get-OwnedMaintenanceTask
if ($Action -in @('status','start','disable','remove')) {
    if (!$task) {@{task=$TaskName;status='not_registered'}|ConvertTo-Json;return}
    if ($Action -eq 'status') {
        $info=Get-ScheduledTaskInfo -TaskName $TaskName
        @{task=$TaskName;state=[string]$task.State;last_run=$info.LastRunTime.ToString('o');
          last_result=$info.LastTaskResult;next_run=$info.NextRunTime.ToString('o');
          trigger_types=@($task.Triggers|ForEach-Object {$_.CimClass.CimClassName});
          data_ready=$false;publication_enabled=$false}|ConvertTo-Json -Depth 3
    } elseif ($PSCmdlet.ShouldProcess($TaskName,$Action)) {
        if ($Action -eq 'start') {
            Read-ReviewedConfiguration
            if ([string]$task.State -in @('Running','Queued')) {throw 'Observe the active task; do not start another.'}
            Start-ScheduledTask -TaskName $TaskName
        } elseif ($Action -eq 'disable') {Disable-ScheduledTask -TaskName $TaskName|Out-Null}
        else {
            if ([string]$task.State -in @('Running','Queued')) {throw 'Wait for owned task completion before removal.'}
            Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
            # Retain the reviewed config and all research results for audit/rollback.
        }
    }
    return
}
if ((Get-TimeZone).Id -ne 'Taipei Standard Time') {throw 'Taipei timezone required; system settings were not changed.'}
if ($task) {throw 'Owned task already exists; inspect it before changing.'}
if ($PSCmdlet.ShouldProcess($TaskName,'Register bounded research-only maintenance')) {
    if (Test-Path -LiteralPath $DefaultConfig) {Read-ReviewedConfiguration}
    else {$expected|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $DefaultConfig -Encoding UTF8}
    $day=Get-Date
    $boundary=if ($JobKind -eq 'evaluate') {$day.Date.AddHours(21).ToString('s')}
        else {$day.Date.AddDays(1-$day.Day).AddMonths(1).AddHours(22).ToString('s')}
    $calendar=if ($JobKind -eq 'evaluate') {'<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>'}
        else {'<ScheduleByMonth><DaysOfMonth><Day>1</Day></DaysOfMonth><Months><January/><February/><March/><April/><May/><June/><July/><August/><September/><October/><November/><December/></Months></ScheduleByMonth>'}
    $sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $escapedArguments=[Security.SecurityElement]::Escape($taskArguments)
    $escapedRoot=[Security.SecurityElement]::Escape($ProjectRoot)
    $escapedDescription=[Security.SecurityElement]::Escape($Ownership)
    $xml=@"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
 <RegistrationInfo><Description>$escapedDescription</Description></RegistrationInfo>
 <Triggers><CalendarTrigger><StartBoundary>$boundary</StartBoundary><Enabled>true</Enabled>$calendar</CalendarTrigger></Triggers>
 <Principals><Principal id="Author"><UserId>$sid</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
 <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable><ExecutionTimeLimit>PT15M</ExecutionTimeLimit><Enabled>true</Enabled></Settings>
 <Actions Context="Author"><Exec><Command>powershell.exe</Command><Arguments>$escapedArguments</Arguments><WorkingDirectory>$escapedRoot</WorkingDirectory></Exec></Actions>
</Task>
"@
    Register-ScheduledTask -TaskName $TaskName -Xml $xml|Out-Null
    @{task=$TaskName;registered=$true;mysql_writes=0;requests=0;data_ready=$false}|ConvertTo-Json
}
