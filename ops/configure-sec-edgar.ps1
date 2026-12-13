[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$target = Join-Path $project 'work/sec-edgar-contact.json'
& git -C $project check-ignore --quiet -- work/sec-edgar-contact.json
if ($LASTEXITCODE -ne 0) { throw 'The private configuration path must be ignored by Git.' }
if (Test-Path -LiteralPath $target) { throw 'A local configuration already exists. Review it locally before replacing it.' }

$identity = (Read-Host 'SEC client name (your name or organization)').Trim()
$contact = (Read-Host 'Contact email to send to SEC').Trim()
if ($identity -notmatch '^[ -~]{2,100}$' -or $identity.Contains('@') -or
    $contact -notmatch '^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$') {
    throw 'Enter a valid ASCII client identity and email address.'
}
if ((Read-Host 'Type YES to authorize sending this identity to data.sec.gov') -cne 'YES') { return }

$json = @{client_name=$identity; contact_email=$contact; authorized_for_sec=$true} | ConvertTo-Json -Compress
$temporary = "$target.$([guid]::NewGuid().ToString('N')).tmp"
try {
    [IO.File]::WriteAllText($temporary,$json,[Text.UTF8Encoding]::new($false))
    $acl = Get-Acl -LiteralPath $temporary
    $acl.SetAccessRuleProtection($true,$false)
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
    $rule = [Security.AccessControl.FileSystemAccessRule]::new($sid,'FullControl','Allow')
    $acl.SetAccessRule($rule)
    Set-Acl -LiteralPath $temporary -AclObject $acl
    [IO.File]::Move($temporary,$target)
} finally {
    if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
}
Write-Output 'SEC contact configured locally. No request was sent.'
