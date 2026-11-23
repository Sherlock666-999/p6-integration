param([string]$SourcePath, [string]$Scenario)
$ErrorActionPreference = 'Stop'
# Load functions only: never run the live script's entry point.
$tokens=$null; $parseErrors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($SourcePath,[ref]$tokens,[ref]$parseErrors)
if($parseErrors.Count){throw 'PowerShell syntax errors'}
foreach($definition in $ast.FindAll({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst]},$false)){
    . ([scriptblock]::Create($definition.Extent.Text))
}
$ProjectRoot='C:\isolated\台股網站'; $Port=58125
$StatePath='site-record'; $NewsWorkerStatePath='worker-record'
$script:stopped=@(); $script:removed=@(); $script:listeners=@(102)
$script:processes=@{}; $script:cim=@{}
$stamp=[datetime]'2026-11-20T07:00:00Z'
function Add-Fake($number,$parent,$path,$command){
    $script:processes[$number]=[pscustomobject]@{Id=$number;ProcessName='python';StartTime=$stamp;Path=$path}
    $script:cim[$number]=[pscustomobject]@{ProcessId=$number;ParentProcessId=$parent;ExecutablePath=$path;CommandLine=$command;CreationDate=$stamp}
}
Add-Fake 101 1 'C:\venv\Scripts\python.exe' '"C:\venv\Scripts\python.exe" manage.py runserver 127.0.0.1:58125 --noreload --nothreading'
Add-Fake 102 101 'C:\runtime\python.exe' '"C:\runtime\python.exe" manage.py runserver 127.0.0.1:58125 --noreload --nothreading'
Add-Fake 201 1 'C:\venv\Scripts\python.exe' '"C:\venv\Scripts\python.exe" manage.py run_global_news_scheduler --poll-seconds 5'
Add-Fake 202 201 'C:\runtime\python.exe' '"C:\runtime\python.exe" manage.py run_global_news_scheduler --poll-seconds 5'
$record=[pscustomobject]@{ProjectRoot=$ProjectRoot;Port=$Port;ProcessId=101;StartTimeUtcTicks=$stamp.ToUniversalTime().Ticks;PythonPath='C:\venv\Scripts\python.exe'}
$script:workerRecord=[pscustomobject]@{ProjectRoot=$ProjectRoot;Port=$Port;ProcessId=201;StartTimeUtcTicks=$stamp.ToUniversalTime().Ticks;PythonPath='C:\venv\Scripts\python.exe';Command='run_global_news_scheduler'}
function Get-Process {param($Id,$ErrorAction) return $script:processes[[int]$Id]}
function Get-CimInstance {param($ClassName,$Filter,$ErrorAction)
    if($Filter -match '^ProcessId = (\d+)$'){return $script:cim[[int]$Matches[1]]}
    if($Filter -match '^ParentProcessId = (\d+)$'){return @($script:cim.Values | Where-Object ParentProcessId -eq ([int]$Matches[1]))}
    throw 'Unexpected CIM query'
}
function Get-NetTCPConnection {param($LocalAddress,$LocalPort,$State,$ErrorAction) foreach($number in $script:listeners){[pscustomobject]@{OwningProcess=$number;LocalAddress='127.0.0.1';LocalPort=$Port}}}
function Stop-Process {
    [CmdletBinding()]
    param($Id,[switch]$Force,[Parameter(ValueFromPipeline=$true)]$InputObject)
    process {
        $number=if($null -ne $InputObject){[int]$InputObject.Id}else{[int]$Id}
        $script:stopped+= $number; $script:processes.Remove($number); $script:cim.Remove($number)
    }
}
function Wait-Process {param($Id,$Timeout,$ErrorAction)}
function Remove-Item {param($LiteralPath,[switch]$Force,$ErrorAction) $script:removed+= $LiteralPath}
function Read-NewsWorkerRecord {return $script:workerRecord}
function Assert-True($condition,$message){if(!$condition){throw $message}}
$expectedFailure=$false
switch($Scenario){
    'unowned' {$record.StartTimeUtcTicks=1}
    'wrong-path' {$record.PythonPath='C:\other\python.exe'}
    'foreign-listener' {$script:listeners=@(909);$expectedFailure=$true}
    'wrong-command' {$script:cim[101].CommandLine='python.exe unrelated.py';$expectedFailure=$true}
    'wrong-child' {$script:cim[102].CommandLine='python.exe unrelated.py';$expectedFailure=$true}
    'missing-cim' {$script:cim.Remove(101);$expectedFailure=$true}
    'worker-mismatch' {$script:cim[202].CommandLine='python.exe unrelated.py';$expectedFailure=$true}
    'cim-microseconds' {$script:cim[101].CreationDate=$stamp.AddTicks(-9);$script:cim[102].CreationDate=$stamp.AddTicks(-2)}
    'console-host' {
        Add-Fake 103 101 (Join-Path ([Environment]::SystemDirectory) 'conhost.exe') 'conhost.exe 0x4'
        $script:processes[103].ProcessName='conhost'
    }
    'readonly-site-only' {
        $record | Add-Member -NotePropertyName ReadOnlyAcceptance -NotePropertyValue $true
        $script:workerRecord.StartTimeUtcTicks=1
    }
    'fake-console-host' {
        Add-Fake 103 101 'C:\unrelated\conhost.exe' 'conhost.exe 0x4'
        $script:processes[103].ProcessName='conhost';$expectedFailure=$true
    }
    'no-duplicate-worker' {
        Start-NewsWorker 'C:\venv\Scripts\python.exe' 'inherit' | Out-Null
        Assert-True ($script:stopped.Count -eq 0 -and $script:removed.Count -eq 0) 'Existing worker changed'
        'PASS'; exit 0
    }
    'reused-worker-start' {
        $script:workerRecord.StartTimeUtcTicks=1
        $failed=$false;try{Start-NewsWorker 'C:\venv\Scripts\python.exe' 'inherit'}catch{$failed=$true}
        Assert-True $failed 'Reused worker record accepted'
        Assert-True ($script:stopped.Count -eq 0 -and $script:removed.Count -eq 0) 'Unowned worker record changed'
        'PASS'; exit 0
    }
    'owned' {}
    'no-listener' {$script:listeners=@()}
    'reused-before-stop' {
        $tree=@(Get-OwnedProcessTree $record 'site')
        $script:processes[102].StartTime=$stamp.AddSeconds(1)
        try{Stop-VerifiedProcessTree $tree;throw 'Expected identity rejection'}catch{Assert-True ($_.Exception.Message -ne 'Expected identity rejection') 'PID reuse accepted'}
        Assert-True ($script:stopped.Count -eq 0) 'Stopped reused PID'; 'PASS'; exit 0
    }
    default {throw 'Unknown scenario'}
}
$failed=$false
try{Stop-OwnedService $record | Out-Null}catch{$failed=$true; if(!$expectedFailure){Write-Output $_.Exception.Message}}
Assert-True ($failed -eq $expectedFailure) "Unexpected failure=$failed in $Scenario"
if($Scenario -eq 'readonly-site-only'){
    Assert-True (($script:stopped -join ',') -eq '102,101') 'Read-only shutdown touched news worker'
    Assert-True ($script:removed.Count -eq 1 -and $script:removed[0] -eq $StatePath) 'Read-only shutdown removed worker evidence'
}elseif($Scenario -in @('owned','no-listener','cim-microseconds','console-host')){
    Assert-True (($script:stopped -join ',') -eq '202,201,102,101') 'Expected verified child-before-parent shutdown'
    Assert-True ($script:removed.Count -eq 2) 'Expected owned records cleared'
}else{
    Assert-True ($script:stopped.Count -eq 0) 'Unrelated site or worker was stopped'
    Assert-True ($script:removed.Count -eq 0) 'Unowned evidence was deleted'
}
'PASS'
