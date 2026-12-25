$ErrorActionPreference = "Stop"
$exe = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $exe)) {throw 'Set up the Python environment first.'}
$action = New-ScheduledTaskAction -Execute $exe -Argument '-X utf8 launch.py --cycle' -WorkingDirectory $PSScriptRoot
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 6) -Hidden
$principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$triggers = @((New-ScheduledTaskTrigger -Daily -At '08:30'), (New-ScheduledTaskTrigger -Daily -At '19:50'))
Register-ScheduledTask -TaskName 'TWStock-CORE-Four-8126' -Description 'CORE 8126 market windows. Runs only when signed in. No wake or trading.' -Action $action -Trigger $triggers -Settings $settings -Principal $principal
