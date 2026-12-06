[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $project 'work/v3-qa312-env/Scripts/python.exe'
$script = Join-Path $project 'work/npa_v2_alfred.py'
$previous = [Environment]::GetEnvironmentVariable('FRED_API_KEY','Process')
$secret = $null
$buffer = [IntPtr]::Zero
try {
    if (-not $previous) {
        $secret = Read-Host 'FRED API key' -AsSecureString
        $buffer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
        [Environment]::SetEnvironmentVariable('FRED_API_KEY',
            [Runtime.InteropServices.Marshal]::PtrToStringBSTR($buffer),'Process')
    }
    & $python $script
    exit $LASTEXITCODE
} finally {
    [Environment]::SetEnvironmentVariable('FRED_API_KEY',$previous,'Process')
    if ($buffer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($buffer) }
    if ($secret) { $secret.Dispose() }
}
