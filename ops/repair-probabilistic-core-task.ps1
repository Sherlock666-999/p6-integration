[CmdletBinding(SupportsShouldProcess=$true)]
param([switch]$Apply)
$ErrorActionPreference='Stop'
$name='TWStock-Research-ProbabilisticCORE'
$project=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$target=Join-Path $PSScriptRoot 'probabilistic-core-cycle.ps1'
$task=Get-ScheduledTask -TaskName $name
if (@($task.Actions).Count -ne 1) { throw 'Unexpected task action count.' }
$old=$task.Actions[0]
$base='-NoProfile -NonInteractive -WindowStyle Hidden'
$original=$base+' -File "'+$target+'"'
$expected=$base+' -ExecutionPolicy RemoteSigned -File "'+$target+'"'
if ($old.Execute -notmatch '(?i)(^|\\)powershell\.exe$' -or
    $old.WorkingDirectory -ne $project -or $old.Arguments -notin @($original,$expected)) {
    throw 'Task does not match this checkout. No change.'
}
if ($old.Arguments -eq $expected) { Write-Output 'already_configured'; return }
if (!$Apply) { Write-Output 'repair_available; rerun with -Apply'; return }
if ($task.State -ne 'Ready') { throw 'Task must be ready; no change.' }
if (!$PSCmdlet.ShouldProcess($name,'Set RemoteSigned for this task process only')) { return }
$before=Export-ScheduledTask -TaskName $name -TaskPath $task.TaskPath
$backup=Join-Path (Join-Path $project 'work') ('task-ProbabilisticCORE-before-'+[guid]::NewGuid().ToString('N')+'.xml')
[IO.File]::WriteAllText($backup,$before,[Text.Encoding]::Unicode)
$params=@{Execute=$old.Execute;Argument=$expected;WorkingDirectory=$old.WorkingDirectory}
if ($old.Id) { $params.Id=$old.Id }
$new=New-ScheduledTaskAction @params
Set-ScheduledTask -TaskName $name -TaskPath $task.TaskPath -Action $new | Out-Null
[xml]$x=$before
[xml]$y=Export-ScheduledTask -TaskName $name -TaskPath $task.TaskPath
$result=Get-ScheduledTask -TaskName $name -TaskPath $task.TaskPath
if ($result.Actions[0].Arguments -ne $expected -or
    $x.Task.Triggers.OuterXml -ne $y.Task.Triggers.OuterXml -or
    $x.Task.Principals.OuterXml -ne $y.Task.Principals.OuterXml -or
    $x.Task.Settings.OuterXml -ne $y.Task.Settings.OuterXml) {
    Set-ScheduledTask -TaskName $name -TaskPath $task.TaskPath -Action $task.Actions | Out-Null
    throw 'Verification mismatch; restored original action.'
}
Write-Output 'configured; triggers, principal and settings unchanged'
