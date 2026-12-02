[CmdletBinding()]
param(
    [Parameter(Position=0)]
    [ValidateSet("start", "status", "stop", "restart")]
    [string]$Action="start",
    [ValidateRange(1024,65535)]
    [int]$Port=8125,
    [ValidateSet("inherit","disabled","fixture","fugle")]
    [string]$IntradayMode="fugle",
    [string]$PythonPath="",
    [string]$RuntimeRoot=(Join-Path $env:USERPROFILE "Documents\Codex\work\p6-mysql84-runtime"),
    [switch]$WithDatabase,
    [switch]$OpenBrowser,
    [switch]$ReadOnlyAcceptance
)

$ErrorActionPreference="Stop"
if($Port -eq 8125 -and $Action -in @('start','restart') -and
    ($IntradayMode -eq 'fixture' -or $env:DJANGO_SETTINGS_MODULE -like 'tests.*')){
    throw 'REAL_SITE_FIXTURE_FORBIDDEN: isolated fixtures/test settings cannot start the 8125 website.'
}
$ProjectRoot=(Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ShellPath=(Get-Process -Id $PID).Path

function Invoke-Checked([string]$Name, [string[]]$Arguments) {
    $script=Join-Path $PSScriptRoot $Name
    $work=Join-Path $ProjectRoot "work"
    New-Item -ItemType Directory -Path $work -Force | Out-Null
    $token=[Guid]::NewGuid().ToString("N")
    $stdout=Join-Path $work "entry-$token.stdout.log"
    $stderr=Join-Path $work "entry-$token.stderr.log"
    $values=@("-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",$script)+$Arguments
    $quoted=@($values | ForEach-Object {
        if($_.Contains('"')){throw "Invalid quoted script argument."}
        '"'+[regex]::Replace($_,'(\\+)$','$1$1')+'"'
    })
    try {
        $process=Start-Process -FilePath $ShellPath -ArgumentList ($quoted -join " ") -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
        # Wait for the child shell only; its background server must stay running.
        $process.Handle | Out-Null
        $process.WaitForExit()
        $code=$process.ExitCode
        if($null -eq $code){throw "$Name did not expose an exit code."}
        $output=Get-Content -LiteralPath $stdout -Raw -ErrorAction SilentlyContinue
        $errors=Get-Content -LiteralPath $stderr -Raw -ErrorAction SilentlyContinue
        if($output){Write-Host $output.TrimEnd()}
        if($errors){Write-Host $errors.TrimEnd()}
        if($code -ne 0){throw "$Name failed with exit code $code."}
        return [string]$output
    }
    finally {
        Remove-Item -LiteralPath $stdout,$stderr -Force -ErrorAction SilentlyContinue
    }
}

function Get-Python {
    if($PythonPath){return (Resolve-Path -LiteralPath $PythonPath).Path}
    foreach($candidate in @((Join-Path $ProjectRoot ".venv\Scripts\python.exe"),(Join-Path $ProjectRoot "..\p5-venv\Scripts\python.exe"))){
        if(Test-Path -LiteralPath $candidate -PathType Leaf){return (Resolve-Path -LiteralPath $candidate).Path}
    }
    throw "Python environment is missing. Create .venv or pass -PythonPath."
}

try {
    if($Action -eq "status"){
        Invoke-Checked "p6-db.ps1" @("status","-RuntimeRoot",$RuntimeRoot) | Out-Null
        Invoke-Checked "p6-local.ps1" @("status","-Port","$Port") | Out-Null
        exit 0
    }
    if($Action -eq "stop"){
        Invoke-Checked "p6-local.ps1" @("stop","-Port","$Port") | Out-Null
        if($WithDatabase){Invoke-Checked "p6-db.ps1" @("stop","-RuntimeRoot",$RuntimeRoot) | Out-Null}
        exit 0
    }
    $python=Get-Python
    $siteArguments=@("-Port","$Port","-IntradayMode",$IntradayMode,"-PythonPath",$python)
    if ($ReadOnlyAcceptance) {
        if ($IntradayMode -notin @('fugle','inherit')) { throw 'READ_ONLY_PROVIDER_CONFLICT: read-only acceptance requires Fugle.' }
        $siteArguments+=@("-ReadOnlyAcceptance")
    }
    Invoke-Checked "p6-db.ps1" @("start","-RuntimeRoot",$RuntimeRoot) | Out-Null
    if($Action -eq "restart"){
        Invoke-Checked "p6-local.ps1" (@("restart")+$siteArguments) | Out-Null
    }
    else {
        $status=Invoke-Checked "p6-local.ps1" @("status","-Port","$Port")
        if($status -match 'P6_LOCAL=running' -and $status -match 'READY=ready'){
            Write-Host "P6 website is already ready; its process was retained."
            if($status -match 'READ_ONLY_ACCEPTANCE=1'){
                Write-Host 'Read-only source acceptance retained; database-writing workers were not started.'
            }
            elseif($ReadOnlyAcceptance){
                throw 'A site is already running without read-only acceptance. Inspect the owned process before restarting.'
            }
            elseif($status -notmatch 'GLOBAL_NEWS_WORKER=running'){
                Invoke-Checked "p6-local.ps1" @("ensure-news-worker","-Port","$Port","-PythonPath",$python) | Out-Null
            }
        }
        elseif($status -match 'P6_LOCAL=running'){
            throw "P6 is already running but not ready. Inspect its status and logs."
        }
        else {
            Invoke-Checked "p6-local.ps1" (@("start")+$siteArguments) | Out-Null
        }
    }
    $url="http://127.0.0.1:$Port/"
    Write-Host "P6_LOCAL_READY URL=$url"
    if($OpenBrowser){Start-Process "${url}?symbol=2330&market=TWSE"}
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}
