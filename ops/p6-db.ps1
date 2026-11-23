[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet("start", "status", "stop", "restart", "backup")]
    [string]$Action = "status",
    [string]$RuntimeRoot = (Join-Path $env:USERPROFILE "Documents\Codex\work\p6-mysql84-runtime"),
    [string]$BackupPath = ""
)

$ErrorActionPreference = "Stop"
$RuntimeRoot = [System.IO.Path]::GetFullPath($RuntimeRoot)
$DataRoot = Join-Path $RuntimeRoot "data"
$ConfigPath = Join-Path $RuntimeRoot "my.ini"
$ClientPath = Join-Path $RuntimeRoot "client.ini"
$MySQL = Join-Path $RuntimeRoot "mysql\bin\mysql.exe"
$MySQLAdmin = Join-Path $RuntimeRoot "mysql\bin\mysqladmin.exe"
$MySQLD = Join-Path $RuntimeRoot "mysql\bin\mysqld.exe"
$Port = 33308

function Test-DatabasePort {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $pending = $client.BeginConnect("127.0.0.1", $Port, $null, $null)
        if (!$pending.AsyncWaitHandle.WaitOne(250)) { return $false }
        $client.EndConnect($pending)
        return $client.Connected
    }
    catch { return $false }
    finally { $client.Dispose() }
}

function Get-DatabaseIdentity {
    if (!(Test-Path -LiteralPath $MySQL) -or !(Test-Path -LiteralPath $ClientPath)) { return $null }
    try {
        $result = & $MySQL "--defaults-file=$ClientPath" --connect-timeout=2 --batch --raw --skip-column-names --execute="SELECT VERSION(), @@port, @@datadir;" 2>$null
    } catch { return $null }
    if ($LASTEXITCODE -ne 0 -or !$result) { return $null }
    $parts = ([string]($result | Select-Object -Last 1)).Split([char]9)
    if ($parts.Count -ne 3) { return $null }
    return [pscustomobject]@{ Version=$parts[0]; Port=[int]$parts[1]; DataDir=$parts[2] }
}

function Assert-DatabaseIdentity($identity) {
    if (!$identity) { throw "P6 MySQL is not ready; no database process was changed." }
    $actual = ([System.IO.Path]::GetFullPath($identity.DataDir)).TrimEnd([char]92, [char]47)
    $expected = ([System.IO.Path]::GetFullPath($DataRoot)).TrimEnd([char]92, [char]47)
    if ($identity.Port -ne $Port -or $actual -ine $expected -or $identity.Version -notmatch '^8\.4\.') {
        throw "MySQL identity does not match P6 port/datadir/version; no database process was changed."
    }
}

function Write-DatabaseStatus {
    $identity = Get-DatabaseIdentity
    if (!$identity) {
        if (Test-DatabasePort) { throw "Port 33308 is occupied by an unverified service; it was left untouched." }
        Write-Output "P6_DB=stopped PORT=$Port RUNTIME=$RuntimeRoot"
        return
    }
    Assert-DatabaseIdentity $identity
    Write-Output "P6_DB=ready VERSION=$($identity.Version) PORT=$Port DATADIR=$DataRoot"
}

function Start-Database {
    $identity = Get-DatabaseIdentity
    if ($identity) {
        Assert-DatabaseIdentity $identity
        Write-DatabaseStatus
        return
    }
    if (Test-DatabasePort) { throw "Port 33308 is already occupied; it was left untouched." }
    foreach ($path in @($MySQLD, $ConfigPath, $ClientPath, (Join-Path $DataRoot "auto.cnf"))) {
        if (!(Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "P6 persistent runtime is incomplete: $path. This script does not initialize or replace existing data."
        }
    }
    $logRoot = Join-Path $RuntimeRoot "logs"
    New-Item -ItemType Directory -Path $logRoot -Force | Out-Null
    $process = Start-Process -FilePath $MySQLD -ArgumentList @("--defaults-file=$ConfigPath") -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logRoot "mysql.stdout.log") -RedirectStandardError (Join-Path $logRoot "mysql.stderr.log")
    [ordered]@{
        ProcessId=$process.Id
        StartTimeUtcTicks=$process.StartTime.ToUniversalTime().Ticks
        RuntimeRoot=$RuntimeRoot
        DataDir=$DataRoot
        Port=$Port
    } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $RuntimeRoot "process.json") -Encoding utf8
    for ($attempt=0; $attempt -lt 30; $attempt++) {
        if (!(Get-Process -Id $process.Id -ErrorAction SilentlyContinue)) {
            throw "P6 MySQL exited during startup; inspect $logRoot."
        }
        $identity = Get-DatabaseIdentity
        if ($identity) {
            Assert-DatabaseIdentity $identity
            Write-DatabaseStatus
            return
        }
        Start-Sleep -Milliseconds 500
    }
    throw "P6 MySQL did not become ready; inspect $logRoot."
}

function Stop-Database {
    $identity = Get-DatabaseIdentity
    if (!$identity) {
        if (Test-DatabasePort) { throw "Port 33308 is occupied by an unverified service; it was left untouched." }
        Write-Output "P6_DB=already_stopped PORT=$Port"
        return
    }
    Assert-DatabaseIdentity $identity
    & $MySQLAdmin "--defaults-file=$ClientPath" --connect-timeout=2 shutdown
    if ($LASTEXITCODE -ne 0) { throw "Graceful P6 MySQL shutdown failed; no process was forcibly stopped." }
    for ($attempt=0; $attempt -lt 30; $attempt++) {
        if (!(Test-DatabasePort)) {
            Write-Output "P6_DB=stopped PORT=$Port DATA_RETAINED=$DataRoot"
            return
        }
        Start-Sleep -Milliseconds 500
    }
    throw "P6 MySQL port is still occupied after shutdown; no process was forcibly stopped."
}

function Backup-Database {
    Assert-DatabaseIdentity (Get-DatabaseIdentity)
    $backupRoot = Join-Path $RuntimeRoot "backups"
    New-Item -ItemType Directory -Path $backupRoot -Force | Out-Null
    if (!$BackupPath) { $BackupPath = Join-Path $backupRoot ("stock_p6_intraday-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".sql") }
    $BackupPath = [System.IO.Path]::GetFullPath($BackupPath)
    if (Test-Path -LiteralPath $BackupPath) { throw "Refusing to overwrite an existing backup." }
    & (Join-Path $RuntimeRoot "mysql\bin\mysqldump.exe") "--defaults-file=$ClientPath" --single-transaction --skip-lock-tables --no-tablespaces --set-gtid-purged=OFF --default-character-set=utf8mb4 "--result-file=$BackupPath" stock_p6_intraday
    if ($LASTEXITCODE -ne 0) { throw "P6 backup failed; the partial file has been retained for inspection." }
    $file = Get-Item -LiteralPath $BackupPath
    if ($file.Length -eq 0) { throw "P6 backup is empty." }
    $hash = (Get-FileHash -LiteralPath $BackupPath -Algorithm SHA256).Hash
    Write-Output "P6_DB_BACKUP=ok BYTES=$($file.Length) SHA256=$hash PATH=$BackupPath"
}

switch ($Action) {
    "start" { Start-Database }
    "status" { Write-DatabaseStatus }
    "stop" { Stop-Database }
    "restart" { Stop-Database; Start-Database }
    "backup" { Backup-Database }
}
