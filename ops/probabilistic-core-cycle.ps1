[CmdletBinding()]
param([ValidateSet('auto','opening','intraday','settle')] [string]$Phase='auto',[switch]$Preflight)
$ErrorActionPreference='Stop'
$project=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$work=Join-Path $project 'work'
$python=Join-Path $work '2330-v4-cross-market-20261202/model-env/Scripts/python.exe'
$runner=Join-Path $work 'run_probabilistic_core_cycle.py'
$tz=[TimeZoneInfo]::FindSystemTimeZoneById('Taipei Standard Time')
$now=[TimeZoneInfo]::ConvertTimeFromUtc([datetime]::UtcNow,$tz)
if ($Phase -eq 'auto') {
    $slot=$now.ToString('HH:mm')
    $Phase=if($slot -eq '20:00'){'opening'}elseif($slot -eq '20:05'){'settle'}else{'intraday'}
}
$params=@($runner,'--phase',$Phase)
if($Preflight) {
    if (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath $runner)) { throw 'Research runtime unavailable.' }
    & $python @params --preflight
    exit $LASTEXITCODE
}
$folder=Join-Path $work 'probabilistic-core-v1'
New-Item -Path $folder -ItemType Directory -Force | Out-Null
$log=Join-Path $folder 'cycles.jsonl'
$cycleId=[guid]::NewGuid().ToString('N')
function Write-CycleEvent($Status, $ExitCode=$null) {
    $row=[ordered]@{ cycle_id=$cycleId; phase=$Phase; status=$Status; observed_at=[datetime]::UtcNow.ToString('o') }
    if($null -ne $ExitCode){ $row.exit_code=$ExitCode }
    Add-Content -LiteralPath $log -Value ($row | ConvertTo-Json -Compress) -Encoding UTF8
}
Write-CycleEvent 'started'
try {
    if (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath $runner)) { throw 'Research runtime unavailable.' }
    $lines=@(& $python @params)
    $exitCode=$LASTEXITCODE
    foreach($line in $lines){ Add-Content -LiteralPath $log -Value $line -Encoding UTF8 }
} catch {
    Write-CycleEvent 'failed_to_complete'
    throw
}
if($exitCode -ne 0){
    Write-CycleEvent 'failed_to_complete' $exitCode
    throw "Research cycle failed with exit code $exitCode."
}
Write-CycleEvent 'process_completed' $exitCode
