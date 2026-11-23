[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet("start", "status", "stop", "stop-plan", "restart", "check", "ensure-news-worker")]
    [string]$Action = "status",

    [ValidateRange(1024, 65535)]
    [int]$Port = 8125,

    [string]$PythonPath = "",

    [ValidateSet("inherit", "disabled", "fixture", "fugle")]
    [string]$IntradayMode = "inherit",
    [switch]$ReadOnlyAcceptance
)

$ErrorActionPreference = "Stop"
if ($Port -eq 8125 -and $Action -in @('start','restart','ensure-news-worker') -and
    ($IntradayMode -eq 'fixture' -or $env:DJANGO_SETTINGS_MODULE -like 'tests.*')) {
    throw 'REAL_SITE_FIXTURE_FORBIDDEN: isolated fixtures/test settings cannot start the 8125 website.'
}
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$WorkRoot = Join-Path $ProjectRoot "work"
$StatePath = Join-Path $WorkRoot "p6-local-$Port.json"
$StdoutPath = Join-Path $WorkRoot "p6-local-$Port.stdout.log"
$StderrPath = Join-Path $WorkRoot "p6-local-$Port.stderr.log"
$NewsWorkerStatePath = Join-Path $WorkRoot "p6-news-worker-$Port.json"
$NewsWorkerStdoutPath = Join-Path $WorkRoot "p6-news-worker-$Port.stdout.log"
$NewsWorkerStderrPath = Join-Path $WorkRoot "p6-news-worker-$Port.stderr.log"

function Get-LocalPython($serviceRecord = $null) {
    $requestedPython = $PythonPath
    if (!$requestedPython -and $serviceRecord -and $serviceRecord.ProjectRoot -eq $ProjectRoot -and
        [int]$serviceRecord.Port -eq $Port) { $requestedPython = [string]$serviceRecord.PythonPath }
    if ($requestedPython) {
        $candidate = (Resolve-Path -LiteralPath $requestedPython -ErrorAction Stop).Path
        if ((Split-Path -Leaf $candidate) -notin @("python.exe", "python")) {
            throw "PythonPath must point to python.exe."
        }
        return $candidate
    }

    $candidate = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (!(Test-Path -LiteralPath $candidate -PathType Leaf)) {
        throw "Project .venv is missing. Install Python 3.12, create .venv and install requirements-test.txt, or pass -PythonPath explicitly."
    }
    return (Resolve-Path -LiteralPath $candidate).Path
}

function Resolve-ServiceLaunchPolicy($record, [string]$mode, [bool]$explicitReadOnly) {
    $readOnly = $explicitReadOnly -or ($record -and $record.ReadOnlyAcceptance)
    if ($readOnly -and $mode -notin @('inherit','fugle')) {
        throw 'READ_ONLY_PROVIDER_CONFLICT: readonly acceptance requires Fugle; no process was changed.'
    }
    return [pscustomobject]@{
        ReadOnlyAcceptance = [bool]$readOnly
        IntradayMode = $(if ($readOnly) { 'fugle' } else { $mode })
        SettingsModule = $(if ($readOnly) { 'config.readonly_acceptance_settings' } else { $null })
    }
}

function Start-ConfiguredNewsWorker($record, [string]$python, [string]$mode) {
    if ($record.ReadOnlyAcceptance) {
        Write-Output 'GLOBAL_NEWS_WORKER=paused_read_only_acceptance'
        return
    }
    Start-NewsWorker $python $mode | Out-Null
}

function Read-ServiceRecord {
    if (!(Test-Path -LiteralPath $StatePath -PathType Leaf)) { return $null }
    try {
        return Get-Content -LiteralPath $StatePath -Raw -Encoding UTF8 | ConvertFrom-Json
    }
    catch {
        throw "The P6 process record is invalid; no process was changed. Remove $StatePath only after checking the recorded process manually."
    }
}

function Read-NewsWorkerRecord {
    if (!(Test-Path -LiteralPath $NewsWorkerStatePath -PathType Leaf)) { return $null }
    try {
        return Get-Content -LiteralPath $NewsWorkerStatePath -Raw -Encoding UTF8 | ConvertFrom-Json
    }
    catch {
        throw "The global-news worker record is invalid; no worker process was changed. Check $NewsWorkerStatePath manually."
    }
}

function Get-OwnedProcess($record) {
    if (!$record -or $record.ProjectRoot -ne $ProjectRoot -or [int]$record.Port -ne $Port) { return $null }
    $process = Get-Process -Id ([int]$record.ProcessId) -ErrorAction SilentlyContinue
    if (!$process -or $process.HasExited) { return $null }
    try {
        $startTicks = $process.StartTime.ToUniversalTime().Ticks
    }
    catch {
        return $null
    }
    if ($startTicks -ne [long]$record.StartTimeUtcTicks) { return $null }
    if ($process.ProcessName -notin @("python", "pythonw")) { return $null }
    try {
        if (!$record.PythonPath -or $process.Path -ne $record.PythonPath) { return $null }
    }
    catch { return $null }
    return $process
}

function Test-ManagedCommand([string]$command, [string]$kind) {
    # Only commands emitted by this script; never print command lines (secrets).
    $entry = '(?:"manage\.py"|manage\.py|"' + [regex]::Escape((Join-Path $ProjectRoot 'manage.py')) + '")'
    $tail = if ($kind -eq 'site') {
        'runserver\s+127\.0\.0\.1:' + $Port + '\s+--noreload\s+--nothreading'
    } else { 'run_global_news_scheduler\s+--poll-seconds\s+5' }
    return $command -match ('(?i)^(?:"[^"\r\n]+"|[^\s"]+)\s+' + $entry + '\s+' + $tail + '\s*$')
}

function Get-OwnedProcessTree($record, [string]$kind) {
    $process = Get-OwnedProcess $record
    if (!$process) { throw 'Process ownership could not be verified; no process was changed.' }
    $identity = Get-CimInstance Win32_Process -Filter "ProcessId = $($process.Id)" -ErrorAction Stop
    if (!$identity -or $identity.ExecutablePath -ne $process.Path -or
        [Math]::Abs($identity.CreationDate.ToUniversalTime().Ticks - $process.StartTime.ToUniversalTime().Ticks) -gt 9 -or
        !(Test-ManagedCommand ([string]$identity.CommandLine) $kind)) {
        throw 'Managed command identity could not be verified; no process was changed.'
    }
    # Windows venv launchers may own a base-interpreter child. Only accept that
    # direct Python child with the exact same managed command, never a port PID.
    $children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId = $($process.Id)" -ErrorAction Stop)
    $tree = @()
    foreach ($child in $children) {
        $childProcess = Get-Process -Id ([int]$child.ProcessId) -ErrorAction SilentlyContinue
        # Windows starts its own console host beside the venv child. It is not
        # an application worker and closes with the console; never terminate it.
        if ($childProcess -and $childProcess.ProcessName -eq 'conhost' -and
            $childProcess.Path -eq (Join-Path ([Environment]::SystemDirectory) 'conhost.exe') -and
            $child.ExecutablePath -eq $childProcess.Path) { continue }
        if (!$childProcess -or $childProcess.ProcessName -notin @('python','pythonw') -or
            $childProcess.Path -ne $child.ExecutablePath -or
            [Math]::Abs($child.CreationDate.ToUniversalTime().Ticks - $childProcess.StartTime.ToUniversalTime().Ticks) -gt 9 -or
            $childProcess.StartTime.ToUniversalTime().Ticks -lt [long]$record.StartTimeUtcTicks -or
            !(Test-ManagedCommand ([string]$child.CommandLine) $kind)) {
            throw 'Child process identity could not be verified; no process was changed.'
        }
        $grandchildren = @(Get-CimInstance Win32_Process -Filter "ParentProcessId = $($child.ProcessId)" -ErrorAction Stop)
        if ($grandchildren.Count) { throw 'Unexpected process descendants; no process was changed.' }
        $tree += [pscustomobject]@{ Id=$childProcess.Id; Path=$childProcess.Path; Ticks=$childProcess.StartTime.ToUniversalTime().Ticks }
    }
    $tree += [pscustomobject]@{ Id=$process.Id; Path=$process.Path; Ticks=$process.StartTime.ToUniversalTime().Ticks }
    return $tree
}

function Stop-VerifiedProcessTree($tree) {
    # Recheck the entire snapshot before making any stop, then each PID again.
    foreach ($item in $tree) {
        $current = Get-Process -Id $item.Id -ErrorAction SilentlyContinue
        if ($current -and !$current.HasExited -and ($current.Path -ne $item.Path -or $current.StartTime.ToUniversalTime().Ticks -ne $item.Ticks)) {
            throw 'Process identity changed; refusing shutdown.'
        }
    }
    foreach ($item in $tree) {
        $current = Get-Process -Id $item.Id -ErrorAction SilentlyContinue
        if (!$current -or $current.HasExited) { continue }
        if ($current.Path -ne $item.Path -or $current.StartTime.ToUniversalTime().Ticks -ne $item.Ticks) {
            throw 'Process identity changed; refusing shutdown.'
        }
        # Stop via the verified process object, not an unverified port owner.
        $current | Stop-Process -ErrorAction Stop
        try { Wait-Process -Id $item.Id -Timeout 10 -ErrorAction Stop } catch { }
        $remaining = Get-Process -Id $item.Id -ErrorAction SilentlyContinue
        if ($remaining -and !$remaining.HasExited) {
            throw 'A managed process did not stop within 10 seconds.'
        }
    }
}

function Get-EndpointState([string]$Name) {
    try {
        $response = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/$Name" -TimeoutSec 2
        if ($response.status -eq "ok" -or $response.status -eq "ready") { return $response.status }
        return "unexpected"
    }
    catch {
        return "unavailable"
    }
}

function Test-PortInUse {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $attempt = $client.BeginConnect("127.0.0.1", $Port, $null, $null)
        if (!$attempt.AsyncWaitHandle.WaitOne(250)) { return $false }
        $client.EndConnect($attempt)
        return $client.Connected
    }
    catch {
        return $false
    }
    finally {
        $client.Dispose()
    }
}

function Write-ServiceStatus($record) {
    $process = Get-OwnedProcess $record
    if (!$process) {
        Write-Output "P6_LOCAL=not_running_or_not_owned PORT=$Port"
        return
    }
    $health = Get-EndpointState "healthz"
    $ready = Get-EndpointState "readyz"
    Write-Output "P6_LOCAL=running PID=$($process.Id) PORT=$Port HEALTH=$health READY=$ready"
    if ($record.ReadOnlyAcceptance) { Write-Output 'READ_ONLY_ACCEPTANCE=1' }
    $worker = Get-OwnedProcess (Read-NewsWorkerRecord)
    if ($worker) { Write-Output "GLOBAL_NEWS_WORKER=running PID=$($worker.Id)" }
    else { Write-Output "GLOBAL_NEWS_WORKER=missing" }
}

function Stop-NewsWorker {
    $record = Read-NewsWorkerRecord
    $worker = Get-OwnedProcess $record
    if ($worker) {
        Stop-VerifiedProcessTree @(Get-OwnedProcessTree $record 'worker')
    }
    if ($worker) {
        Remove-Item -LiteralPath $NewsWorkerStatePath -Force -ErrorAction SilentlyContinue
    }
}

function Start-NewsWorker([string]$python, [string]$intradayMode) {
    $record = Read-NewsWorkerRecord
    $worker = Get-OwnedProcess $record
    if ($worker) {
        Get-OwnedProcessTree $record 'worker' | Out-Null
        Write-Output "GLOBAL_NEWS_WORKER=running PID=$($worker.Id)"
        return
    }
    if ($record -and ($record.ProjectRoot -ne $ProjectRoot -or [int]$record.Port -ne $Port -or
        (Get-Process -Id ([int]$record.ProcessId) -ErrorAction SilentlyContinue))) {
        throw 'Existing news worker record is not safely replaceable; no worker was started.'
    }
    if ($record -and $record.ProjectRoot -eq $ProjectRoot -and [int]$record.Port -eq $Port) {
        Remove-Item -LiteralPath $NewsWorkerStatePath -Force -ErrorAction SilentlyContinue
    }
    New-Item -ItemType Directory -Path $WorkRoot -Force | Out-Null
    Remove-Item -LiteralPath $NewsWorkerStdoutPath, $NewsWorkerStderrPath -Force -ErrorAction SilentlyContinue
    $managedEnvironment = @{
        # Enable the same Fugle mode for the worker's minute-candle refresh;
        # the worker does not refresh quotes or change the site's quote cache.
        INTRADAY_QUOTE_MODE = $(if ($intradayMode -eq "fugle") { "fugle" } else { "disabled" })
    }
    $previousEnvironment = @{}
    try {
        foreach ($name in $managedEnvironment.Keys) {
            $previousEnvironment[$name] = @{
                WasSet = Test-Path "Env:$name"
                Value = [Environment]::GetEnvironmentVariable($name, "Process")
            }
            [Environment]::SetEnvironmentVariable($name, $managedEnvironment[$name], "Process")
        }
        $process = Start-Process -FilePath $python -ArgumentList @(
            "manage.py", "run_global_news_scheduler", "--poll-seconds", "5"
        ) -WorkingDirectory $ProjectRoot -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput $NewsWorkerStdoutPath -RedirectStandardError $NewsWorkerStderrPath
    }
    finally {
        foreach ($name in $previousEnvironment.Keys) {
            $prior = $previousEnvironment[$name]
            if ($prior.WasSet) {
                [Environment]::SetEnvironmentVariable($name, $prior.Value, "Process")
            }
            else {
                [Environment]::SetEnvironmentVariable($name, $null, "Process")
            }
        }
    }
    Start-Sleep -Milliseconds 500
    if (!(Get-Process -Id $process.Id -ErrorAction SilentlyContinue)) {
        $details = Get-Content -LiteralPath $NewsWorkerStderrPath -Raw -ErrorAction SilentlyContinue
        throw "Global-news background worker exited during startup. Inspect $NewsWorkerStderrPath. $details"
    }
    $workerRecord = [ordered]@{
        ProjectRoot = $ProjectRoot
        Port = $Port
        ProcessId = $process.Id
        StartTimeUtcTicks = $process.StartTime.ToUniversalTime().Ticks
        PythonPath = $python
        Command = "run_global_news_scheduler"
    }
    $workerRecord | ConvertTo-Json | Set-Content -LiteralPath $NewsWorkerStatePath -Encoding UTF8
    Write-Output "GLOBAL_NEWS_WORKER=started PID=$($process.Id)"
}

function Get-ServiceStopPlan($record) {
    $process = Get-OwnedProcess $record
    if (!$process) {
        return [pscustomobject]@{Status='not_running_or_not_owned';Site=@();Worker=@()}
    }
    $siteTree = @(Get-OwnedProcessTree $record 'site')
    $listener = @(Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object {
        $_.LocalAddress -eq '127.0.0.1' -and $_.LocalPort -eq $Port
    })
    foreach ($connection in $listener) {
        if ([int]$connection.OwningProcess -notin @($siteTree | ForEach-Object Id)) {
            throw 'Port listener is not an owned site process; no process was changed.'
        }
    }
    $workerRecord = if ($record.ReadOnlyAcceptance) { $null } else { Read-NewsWorkerRecord }
    $workerTree = @()
    if (Get-OwnedProcess $workerRecord) {
        $workerTree = @(Get-OwnedProcessTree $workerRecord 'worker')
    } elseif ($workerRecord) {
        throw 'News worker ownership could not be verified; no process was changed.'
    }
    return [pscustomobject]@{Status='verified';Site=$siteTree;Worker=$workerTree}
}

function Stop-OwnedService($record) {
    $plan = Get-ServiceStopPlan $record
    if ($plan.Status -ne 'verified') {
        Write-Output "P6_LOCAL=not_running_or_not_owned PORT=$Port; no process was stopped"
        return
    }
    $siteTree = @($plan.Site)
    $workerTree = @($plan.Worker)
    if ($workerTree.Count) {
        Stop-VerifiedProcessTree $workerTree
        Remove-Item -LiteralPath $NewsWorkerStatePath -Force
    }
    Stop-VerifiedProcessTree $siteTree
    Remove-Item -LiteralPath $StatePath -Force
    Write-Output "P6_LOCAL=stopped PORT=$Port"
}

if ($Action -eq "check") {
    if (!(Test-Path -LiteralPath (Join-Path $ProjectRoot ".env") -PathType Leaf)) {
        throw "Project .env is missing. Copy .env.example and configure a compatible local database before checking P6."
    }
    $python = Get-LocalPython
    & $python (Join-Path $ProjectRoot "manage.py") check --database default
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $python (Join-Path $ProjectRoot "manage.py") makemigrations --check --dry-run
    exit $LASTEXITCODE
}

$record = Read-ServiceRecord
if ($Action -eq "status") {
    Write-ServiceStatus $record
    exit 0
}
if ($Action -eq 'stop-plan') {
    $plan = Get-ServiceStopPlan $record
    [ordered]@{status=$plan.Status;port=$Port;dry_run=$true;
        site_processes=@($plan.Site | ForEach-Object Id);
        news_processes=@($plan.Worker | ForEach-Object Id);
        changed=$false} | ConvertTo-Json
    exit 0
}
if ($Action -eq "ensure-news-worker") {
    if ($record.ReadOnlyAcceptance -or $ReadOnlyAcceptance -or $env:DJANGO_SETTINGS_MODULE -eq 'config.readonly_acceptance_settings') {
        throw 'Read-only source acceptance cannot start a database-writing worker.'
    }
    $process = Get-OwnedProcess $record
    if (!$process -or (Get-EndpointState "readyz") -ne "ready") {
        throw "The managed P6 site must be running and database-ready before starting its news worker."
    }
    $python = Get-LocalPython
    Start-NewsWorker $python ([string]$record.IntradayMode)
    exit 0
}
if ($Action -eq "stop") {
    Stop-OwnedService $record
    exit 0
}
$launchPolicy = Resolve-ServiceLaunchPolicy $record $IntradayMode ([bool]($ReadOnlyAcceptance -or
    $env:DJANGO_SETTINGS_MODULE -eq 'config.readonly_acceptance_settings'))
$IntradayMode = $launchPolicy.IntradayMode
if ($launchPolicy.ReadOnlyAcceptance -and (Get-OwnedProcess (Read-NewsWorkerRecord))) {
    throw 'READ_ONLY_BACKGROUND_WRITER_PRESENT: an owned writing worker must be stopped before readonly startup.'
}
$python = Get-LocalPython $record
if (!(Test-Path -LiteralPath (Join-Path $ProjectRoot ".env") -PathType Leaf)) {
    throw "Project .env is missing. Configure the local database before starting P6."
}
if ($Action -eq "restart") {
    Stop-OwnedService $record
    $record = $null
}

if ($record -and (Get-OwnedProcess $record)) {
    Write-ServiceStatus $record
    throw "P6 is already running on 127.0.0.1:$Port."
}
if (Test-PortInUse) {
    throw "127.0.0.1:$Port is already in use by another process; it was left untouched."
}
New-Item -ItemType Directory -Path $WorkRoot -Force | Out-Null
Remove-Item -LiteralPath $StatePath -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $StdoutPath, $StderrPath -Force -ErrorAction SilentlyContinue
$managedEnvironment = @{ DJANGO_DEBUG = "1" }
if ($launchPolicy.ReadOnlyAcceptance) {
    $managedEnvironment.DJANGO_SETTINGS_MODULE = $launchPolicy.SettingsModule
}
if ($IntradayMode -ne "inherit") {
    $managedEnvironment.INTRADAY_QUOTE_MODE = $IntradayMode
}
$previousEnvironment = @{}
try {
    foreach ($name in $managedEnvironment.Keys) {
        $previousEnvironment[$name] = @{
            WasSet = Test-Path "Env:$name"
            Value = [Environment]::GetEnvironmentVariable($name, "Process")
        }
        [Environment]::SetEnvironmentVariable($name, $managedEnvironment[$name], "Process")
    }
    $process = Start-Process -FilePath $python -ArgumentList @(
        "manage.py", "runserver", "127.0.0.1:$Port", "--noreload", "--nothreading"
    ) -WorkingDirectory $ProjectRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $StdoutPath -RedirectStandardError $StderrPath
}
finally {
    foreach ($name in $previousEnvironment.Keys) {
        $prior = $previousEnvironment[$name]
        if ($prior.WasSet) {
            [Environment]::SetEnvironmentVariable($name, $prior.Value, "Process")
        }
        else {
            [Environment]::SetEnvironmentVariable($name, $null, "Process")
        }
    }
}

$record = [ordered]@{
    ProjectRoot = $ProjectRoot
    Port = $Port
    ProcessId = $process.Id
    StartTimeUtcTicks = $process.StartTime.ToUniversalTime().Ticks
    PythonPath = $python
    IntradayMode = $IntradayMode
    ReadOnlyAcceptance = $launchPolicy.ReadOnlyAcceptance
}
$record | ConvertTo-Json | Set-Content -LiteralPath $StatePath -Encoding UTF8

for ($attempt = 0; $attempt -lt 30; $attempt++) {
    if (!(Get-OwnedProcess (Read-ServiceRecord))) {
        Write-Output "P6_LOCAL=failed_to_start PORT=$Port; inspect $StderrPath"
        exit 1
    }
    if ((Get-EndpointState "healthz") -eq "ok") {
        $ready = Get-EndpointState "readyz"
        if ($ready -eq "ready") {
            Start-ConfiguredNewsWorker ([pscustomobject]$record) $python $IntradayMode
            Write-Output "P6_LOCAL=ready PID=$($process.Id) PORT=$Port MODE=$IntradayMode URL=http://127.0.0.1:$Port/"
            $worker = Get-OwnedProcess (Read-NewsWorkerRecord)
            if ($worker) { Write-Output "GLOBAL_NEWS_WORKER=running PID=$($worker.Id)" }
            exit 0
        }
        Write-Output "P6_LOCAL=running_not_ready PID=$($process.Id) PORT=$Port; DATABASE=unavailable; inspect $StderrPath"
        exit 2
    }
    Start-Sleep -Milliseconds 500
}

Write-Output "P6_LOCAL=started_without_health_response PID=$($process.Id) PORT=$Port; inspect $StderrPath"
exit 1
