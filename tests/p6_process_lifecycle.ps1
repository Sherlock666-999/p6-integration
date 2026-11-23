param([string]$SourcePath,[string]$PythonPath,[string]$SandboxPath,[int]$TestPort)
$ErrorActionPreference='Stop'
$tokens=$null;$errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($SourcePath,[ref]$tokens,[ref]$errors)
if($errors.Count){throw 'Invalid PowerShell source'}
foreach($f in $ast.FindAll({param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst]},$false)){
    . ([scriptblock]::Create($f.Extent.Text))
}
$ProjectRoot=(Resolve-Path -LiteralPath $SandboxPath).Path
$Port=$TestPort;$StatePath=Join-Path $ProjectRoot 'site.json';$NewsWorkerStatePath=Join-Path $ProjectRoot 'worker.json'
if(!(Test-Path (Join-Path $ProjectRoot 'ISOLATED_PROCESS_TEST'))){throw 'Isolation marker required'}
$trees=@();$launcher=$null;$worker=$null
try {
    foreach($kind in @('site','worker')){
        $args=if($kind -eq 'site'){@('manage.py','runserver',"127.0.0.1:$Port",'--noreload','--nothreading')}else{@('manage.py','run_global_news_scheduler','--poll-seconds','5')}
        $process=Start-Process -FilePath $PythonPath -ArgumentList $args -WorkingDirectory $ProjectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $ProjectRoot "$kind.out") -RedirectStandardError (Join-Path $ProjectRoot "$kind.err")
        $record=[pscustomobject]@{ProjectRoot=$ProjectRoot;Port=$Port;ProcessId=$process.Id;StartTimeUtcTicks=$process.StartTime.ToUniversalTime().Ticks;PythonPath=$PythonPath;Command=$(if($kind -eq 'worker'){'run_global_news_scheduler'}else{'runserver'})}
        if($kind -eq 'site'){$launcher=$record;$record | ConvertTo-Json | Set-Content $StatePath -Encoding UTF8}else{$worker=$record;$record | ConvertTo-Json | Set-Content $NewsWorkerStatePath -Encoding UTF8}
    }
    for($attempt=0;$attempt -lt 30;$attempt++){if(Test-PortInUse){break};Start-Sleep -Milliseconds 100}
    if(!(Test-PortInUse)){throw 'Isolated listener did not start'}
    $siteTree=@(Get-OwnedProcessTree $launcher 'site');$workerTree=@(Get-OwnedProcessTree $worker 'worker');$trees=$workerTree+$siteTree
    if($siteTree.Count -lt 1 -or $workerTree.Count -lt 1){throw 'Expected managed trees'}
    Stop-OwnedService $launcher | Out-Null
    foreach($item in $trees){$remaining=Get-Process -Id $item.Id -ErrorAction SilentlyContinue;if($remaining -and !$remaining.HasExited){throw 'Owned process survived shutdown'}}
    if((Test-PortInUse) -or (Test-Path $StatePath) -or (Test-Path $NewsWorkerStatePath)){throw 'Listener or state survived shutdown'}
    [ordered]@{status='passed';scope='isolated real Windows process lifecycle';port=$Port;site_processes=$siteTree.Count;worker_processes=$workerTree.Count;all_stopped=$true;production_site_untouched=$true} | ConvertTo-Json -Compress
}
finally {
    # Never enumerate/kill arbitrary port owners, even when the test fails.
    foreach($pair in @(@($worker,'worker'),@($launcher,'site'))){
        if($pair[0] -and (Get-OwnedProcess $pair[0])){
            Stop-VerifiedProcessTree @(Get-OwnedProcessTree $pair[0] $pair[1])
        }
    }
}
