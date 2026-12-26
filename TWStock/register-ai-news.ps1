$ErrorActionPreference = "Stop"
if ([TimeZoneInfo]::Local.Id -ne "Taipei Standard Time") {
    throw "This task requires the Windows time zone Taipei Standard Time."
}
$exe = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (!(Test-Path -LiteralPath $exe)) { throw "Set up the TWStock virtual environment first." }
$action = New-ScheduledTaskAction -Execute $exe -Argument "-X utf8 -m ai_news.scheduler" -WorkingDirectory $PSScriptRoot
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -Hidden
$principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$triggers = @("06:30","08:30","09:30","11:30","13:40","16:30","20:15","23:00") | ForEach-Object {
    New-ScheduledTaskTrigger -Daily -At $_
}
Register-ScheduledTask -TaskName "TWStock-AI-News-8126" -Description "Independent AI market intelligence. Runs only when signed in. No wake or catch-up." -Action $action -Principal $principal -Trigger $triggers -Settings $settings -Force
