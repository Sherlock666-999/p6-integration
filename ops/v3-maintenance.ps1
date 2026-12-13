[CmdletBinding(SupportsShouldProcess=$true)]
param(
    [ValidateSet('plan','run','status')][string]$Action='plan',
    [ValidateSet('evaluate','retrain')][string]$JobKind='evaluate',
    [ValidateSet('TWSE','TPEX')][string]$Exchange='TWSE',
    [ValidatePattern('^[A-Za-z0-9._-]{1,12}$')][string[]]$Symbols=@(),
    [string]$PythonPath='',
    [string]$CostProfile='',
    [string]$ActionSource='not_configured',
    [string]$ConstraintSource='not_configured',
    [string]$BenchmarkSymbol='not_configured',
    [string]$BenchmarkSource='not_configured',
    [AllowEmptyString()][ValidateSet('','TWSE','TPEX')][string]$BenchmarkExchange='',
    [string]$PriceSource=''
)
$ErrorActionPreference='Stop'
$ProjectRoot=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$WorkRoot=Join-Path $ProjectRoot 'work'
if (!$PythonPath) {$PythonPath=Join-Path $WorkRoot 'v3-qa312-env\Scripts\python.exe'}
$PythonPath=(Resolve-Path -LiteralPath $PythonPath).Path
if ((Split-Path $PythonPath -Leaf) -ne 'python.exe') {throw 'Use an existing isolated Python executable.'}
if ($Action -ne 'status' -and $JobKind -eq 'retrain' -and (!$Symbols.Count -or $Symbols.Count -gt 500)) {
    throw 'An explicit bounded fixed research stock cohort is required.'
}
if ($Action -eq 'status') {
    $jobs=Join-Path $WorkRoot 'v3-maintenance-jobs.sqlite3'
    if (!(Test-Path -LiteralPath $jobs)) {@{status='not_created';scheduler_registered=$false}|ConvertTo-Json;return}
    $arguments=@('manage.py','research_job_status','--archive',$jobs,'--runs')
} else {
    $benchmarkMarket=if ($BenchmarkExchange) {$BenchmarkExchange} else {$Exchange}
    $arguments=@('manage.py','run_research_maintenance','--root',$WorkRoot,'--job-kind',$JobKind,'--exchange',$Exchange,
        '--action-source',$ActionSource,'--constraint-source',$ConstraintSource,'--benchmark-exchange',$benchmarkMarket,
        '--benchmark-symbol',$BenchmarkSymbol,'--benchmark-source',$BenchmarkSource)
    if ($Symbols.Count) {$arguments+=@('--symbols');$arguments+=@($Symbols)}
    if ($CostProfile) {$arguments+=@('--cost-profile',(Resolve-Path -LiteralPath $CostProfile).Path)}
    if ($PriceSource) {$arguments+=@('--price-source',$PriceSource)}
    if ($JobKind -eq 'evaluate' -and $Exchange -eq 'TWSE' -and
        $Symbols.Count -eq 1 -and $Symbols[0] -eq '2330') {
        $arguments+=@('--settle-entry-research','--retrain-ready')
    }
    if ($Action -eq 'run') {
        if (!$PSCmdlet.ShouldProcess("$JobKind $Exchange",'Run local research maintenance; no publication')) {
            @{status='what_if';scheduler_registered=$false;mysql_writes=0}|ConvertTo-Json;return
        }
        $arguments+='--execute'
    } else {$arguments+='--dry-run'}
}
$previous=$env:DJANGO_SETTINGS_MODULE
Push-Location -LiteralPath $ProjectRoot
try {
    $env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
    # Windows PowerShell 5.1 can turn redirected native stderr into a
    # terminating error under Stop, losing the child's final report/exit code.
    $nativePolicy=$ErrorActionPreference
    try {
        $ErrorActionPreference='Continue'
        & $PythonPath @arguments
        $nativeExit=$LASTEXITCODE
    } finally {$ErrorActionPreference=$nativePolicy}
    if ($nativeExit -ne 0) {throw ('Research maintenance failed (native exit '+$nativeExit+'); no production model enabled.')}
} finally {$env:DJANGO_SETTINGS_MODULE=$previous;Pop-Location}
# Task registration is intentionally separate. Review real source/target configuration
# and validate the real data chain before activating daily/monthly Windows triggers.
