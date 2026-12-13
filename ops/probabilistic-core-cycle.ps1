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
if ($Phase -in @('opening','intraday')) {
    try {
        $result=$lines[-1] | ConvertFrom-Json
        if ($result.forecast_id -match '^[a-f0-9]{64}$') {
            $env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
            $researchPython=Join-Path $work 'v3-qa312-env/Scripts/python.exe'
            $researchRunner=Join-Path $work 'run_core_v2_npa.py'
            $research=@(& $researchPython $researchRunner --capture-core $result.forecast_id)
            if ($LASTEXITCODE -eq 0 -and $research) {
                $npa=$research[-1] | ConvertFrom-Json
                if ($npa.status -match '^[a-z_]{1,80}$') { Write-CycleEvent $npa.status }
            } else { Write-CycleEvent 'npa_sidecar_unavailable' }
        }
    } catch {
        Write-CycleEvent 'npa_sidecar_unavailable'
    }
}
exit 0
