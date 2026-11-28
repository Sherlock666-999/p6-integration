[CmdletBinding(SupportsShouldProcess=$true)]
param(
    [ValidateSet('plan','register','run','status','disable','remove')][string]$Action='plan',
    [ValidateSet('TWSE','TPEX')][string]$Exchange='TWSE',
    [ValidateSet('official','fugle')][string]$PriceProfile='official',
    [ValidatePattern('^[A-Za-z0-9._-]{1,12}$')][string[]]$Symbols=@(),
    [string]$PythonPath='',
    [string]$ConfigPath=''
)
$ErrorActionPreference='Stop'
$ProjectRoot=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$WorkRoot=Join-Path $ProjectRoot 'work'
$sha=[Security.Cryptography.SHA256]::Create()
try {$suffix=([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($ProjectRoot)))).Replace('-','').Substring(0,12)} finally {$sha.Dispose()}
$TaskName="TWStock-V3-Research-$suffix-Prediction-$Exchange"
$Ownership="TWStock V3 prospective daily research $Exchange $ProjectRoot"
$DefaultConfig=Join-Path $WorkRoot ('v3-daily-prediction-'+$Exchange.ToLower()+'.json')
if ($PriceProfile -eq 'fugle') {
    $TaskName+='-Fugle'
    $Ownership="TWStock V3 prospective Fugle $Exchange research $ProjectRoot"
    $DefaultConfig=Join-Path $WorkRoot ('v3-daily-prediction-'+$Exchange.ToLower()+'-fugle.json')
    if (!$Symbols.Count) { $Symbols=@($(if ($Exchange -eq 'TWSE') {'2330'} else {'6488'})) }
}
if ($Symbols.Count -gt 10 -or ($Symbols|Select-Object -Unique).Count -ne $Symbols.Count -or
    ($PriceProfile -eq 'official' -and $Symbols.Count)) {throw 'Reviewed explicit symbols are allowed only in the separate Fugle observation profile.'}
if ($PriceProfile -eq 'fugle' -and $Symbols.Count -ne 1) {throw 'The initial scheduled Fugle profile uses one explicit stock per market.'}

function Get-OwnedPredictionTask {
    $task=Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($task -and $task.Description -ne $Ownership) {throw 'Task ownership mismatch.'}
    return $task
}
if ($Action -in @('status','disable','remove')) {
    $task=Get-OwnedPredictionTask
    if (!$task) {@{task=$TaskName;status='not_registered'}|ConvertTo-Json;return}
    if ($Action -eq 'status') {
        $info=Get-ScheduledTaskInfo -TaskName $TaskName
        @{task=$TaskName;state=[string]$task.State;last_run=$info.LastRunTime;last_result=$info.LastTaskResult;
          next_run=$info.NextRunTime;start_boundary=$task.Triggers[0].StartBoundary}|ConvertTo-Json
    } elseif ($PSCmdlet.ShouldProcess($TaskName,$Action)) {
        if ($Action -eq 'disable') {Disable-ScheduledTask -TaskName $TaskName|Out-Null}
        else {Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false}
    }
    return
}
if ($Action -eq 'run') {
    if (!$ConfigPath -or [IO.Path]::GetFullPath($ConfigPath) -ne $DefaultConfig) {throw 'Use the owned registered configuration.'}
    $config=Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8|ConvertFrom-Json
    if ($config.project -ne $ProjectRoot -or $config.exchange -ne $Exchange -or
        $config.job_kind -ne 'daily_prediction' -or $config.mysql_writes -ne 0 -or
        $config.production_predictions_enabled -ne $false -or $config.models.Count -gt 4) {
        throw 'Unreviewed prediction configuration; no work executed.'
    }
    $PythonPath=(Resolve-Path -LiteralPath $config.python).Path
    if ((Split-Path $PythonPath -Leaf) -ne 'python.exe') {throw 'Python executable required.'}
    $arguments=@('manage.py','run_daily_research_prediction','--exchange',$Exchange,'--execute')
    if ($config.models.Count) {
        if ($PriceProfile -ne 'official' -or $Exchange -ne 'TWSE' -or
            $config.selection_policy -notin @('frozen-absolute-2330-forward-v1','frozen-absolute-2330-forward-parallel-v1') -or
            $config.symbols.Count -ne 1 -or $config.symbols[0] -ne '2330' -or $config.models.Count -notin @(2,4) -or
            @($config.models.horizon|Select-Object -Unique).Count -ne 2) {
            throw 'Unreviewed frozen research scope; no inference executed.'
        }
        foreach ($model in $config.models) {
            $baseline=($model.model_id -eq '2330-raw-logistic-runtime-v1' -and $model.version -match '^v1-[a-f0-9]{20}-raw-v1-forward-cost-v1$')
            $challenger=($model.model_id -eq '2330-C1-logistic-runtime-v1' -and $model.version -match '^[a-f0-9]{20}-[35]d-forward-v1$' -and
                $config.selection_policy -eq 'frozen-absolute-2330-forward-parallel-v1')
            if ((!$baseline -and !$challenger) -or $model.horizon -notin @(3,5)) {
                throw 'Unreviewed frozen model identity; no inference executed.'
            }
        }
        # Avoid native Windows JSON argument quoting; Python validates the file
        # and registry/governance separately before any prediction is saved.
        $arguments+=@('--models-file',$ConfigPath,'--symbols','2330')
    }
    $expected=@{prices='v3-cached-price-observations.sqlite3';calendars='v3-calendar-observations.sqlite3';
        companies='v3-company-observations.sqlite3';features='v3-daily-feature-observations.sqlite3';
        registry='v3-model-registry.sqlite3';governance='v3-model-governance.sqlite3';
        predictions='v3-prospective-predictions.sqlite3';jobs='v3-daily-prediction-jobs.sqlite3'}
    if ($PriceProfile -eq 'fugle') {
        if ($config.price_source -ne 'FugleHistoricalProvider' -or $config.symbols.Count -ne $Symbols.Count -or
            (Compare-Object @($config.symbols) @($Symbols))) {throw 'Unreviewed Fugle source or symbol scope.'}
        $expected.features='v3-fugle-daily-feature-observations.sqlite3'
        $expected.predictions='v3-fugle-prospective-predictions.sqlite3'
        $expected.jobs='v3-fugle-daily-prediction-jobs.sqlite3'
        $arguments+=@('--price-source','FugleHistoricalProvider','--symbols')+@($config.symbols)
    } elseif ($config.price_source -and $config.price_source -ne $(if ($Exchange -eq 'TWSE') {'TWSEOfficialDailyOpenData'} else {'TPEXOfficialDailyOpenData'})) {
        throw 'The official profile cannot silently change price source.'
    }
    foreach ($name in $expected.Keys) {
        $path=Join-Path $WorkRoot $expected[$name]
        if ($config.archives.$name -ne $path) {throw 'Archive scope changed; review before execution.'}
        $arguments+=@("--$name",$path)
    }
    $entryArguments=@()
    if ($config.PSObject.Properties.Name -contains 'next_session_entry_models') {
        $pins=$config.next_session_entry_models
        if ($Exchange -ne 'TWSE' -or $PriceProfile -ne 'official' -or
            $config.symbols.Count -ne 1 -or $config.symbols[0] -ne '2330' -or
            $pins -isnot [pscustomobject] -or @($pins.PSObject.Properties).Count -ne 2 -or
            $pins.version3 -isnot [string] -or $pins.version5 -isnot [string] -or
            $pins.version3 -cnotmatch '^[a-f0-9]{64}$' -or $pins.version5 -cnotmatch '^[a-f0-9]{64}$') {
            throw 'Explicit TWSE 2330 next-session research model pins required.'
        }
        $entryArguments=@('manage.py','run_2330_entry_research','--root',$WorkRoot,
            '--version-3',$pins.version3,'--version-5',$pins.version5,'--next-session-only','--execute')
    }
    if ($PSCmdlet.ShouldProcess($TaskName,'Run research-only current-day job')) {
        $previous=$env:DJANGO_SETTINGS_MODULE
        Push-Location -LiteralPath $ProjectRoot
        try {
            $env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
            # Both inference paths read independently retained inputs at the
            # same 20:00 cutoff. Prioritize the user-facing entry-price pair;
            # the other worker must not exhaust its five-minute live window.
            # Keep both real exit codes and attempt both even after native stderr.
            $previousErrorPolicy=$ErrorActionPreference
            $entryCode=0
            if ($entryArguments.Count) {
                $entryLog=Join-Path $WorkRoot ('v3-entry-research-task-'+[guid]::NewGuid().ToString('N')+'.log')
                try {
                    $ErrorActionPreference='Continue'
                    & $PythonPath @entryArguments *> $entryLog
                    $entryCode=$LASTEXITCODE
                } finally {$ErrorActionPreference=$previousErrorPolicy}
                Get-Content -LiteralPath $entryLog
            }
            $log=Join-Path $WorkRoot ('v3-prediction-task-'+[guid]::NewGuid().ToString('N')+'.log')
            try {
                $ErrorActionPreference='Continue'
                & $PythonPath @arguments *> $log
                $code=$LASTEXITCODE
            } finally {$ErrorActionPreference=$previousErrorPolicy}
            Get-Content -LiteralPath $log
            if ($entryCode -ne 0 -or $code -ne 0) {
                throw "Research job failed (entry=$entryCode; daily=$code); see separate local logs."
            }
        } finally {$env:DJANGO_SETTINGS_MODULE=$previous;Pop-Location}
    }
    return
}
if ((Get-TimeZone).Id -ne 'Taipei Standard Time') {throw 'Taipei timezone required; timezone was not changed.'}
if (!$PythonPath) {$PythonPath=Join-Path $WorkRoot 'v3-qa312-env\Scripts\python.exe'}
$PythonPath=(Resolve-Path -LiteralPath $PythonPath).Path
if ((Split-Path $PythonPath -Leaf) -ne 'python.exe') {throw 'Python executable required.'}
$archives=[ordered]@{}
foreach ($pair in @(@('prices','v3-cached-price-observations.sqlite3'),@('calendars','v3-calendar-observations.sqlite3'),
    @('companies','v3-company-observations.sqlite3'),@('features','v3-daily-feature-observations.sqlite3'),
    @('registry','v3-model-registry.sqlite3'),@('governance','v3-model-governance.sqlite3'),
    @('predictions','v3-prospective-predictions.sqlite3'),@('jobs','v3-daily-prediction-jobs.sqlite3'))) {
    $archives[$pair[0]]=Join-Path $WorkRoot $pair[1]
}
$config=[ordered]@{project=$ProjectRoot;python=$PythonPath;job_kind='daily_prediction';exchange=$Exchange;
    archives=$archives;models=@();mysql_writes=0;production_predictions_enabled=$false}
if ($PriceProfile -eq 'fugle') {
    $archives.features=Join-Path $WorkRoot 'v3-fugle-daily-feature-observations.sqlite3'
    $archives.predictions=Join-Path $WorkRoot 'v3-fugle-prospective-predictions.sqlite3'
    $archives.jobs=Join-Path $WorkRoot 'v3-fugle-daily-prediction-jobs.sqlite3'
    $config.price_source='FugleHistoricalProvider';$config.symbols=@($Symbols)
}
if ($Action -eq 'plan') {
    @{task=$TaskName;enabled=$false;schedule='Daily 20:00 Taipei';deadline='20:05';configuration=$config;
      note='No selected eligible model: retain eligible inputs only, never fabricate predictions.'}|ConvertTo-Json -Depth 6
    return
}
if (Get-OwnedPredictionTask) {throw 'Owned task exists; inspect before changing.'}
if ($PSCmdlet.ShouldProcess($TaskName,'Register daily research-only work')) {
    if (Test-Path -LiteralPath $DefaultConfig) {throw 'Existing configuration requires review.'}
    $config|ConvertTo-Json -Depth 6|Set-Content -LiteralPath $DefaultConfig -Encoding UTF8
    $arguments='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$PSCommandPath+
        '" -Action run -Exchange '+$Exchange+' -PriceProfile '+$PriceProfile+' -ConfigPath "'+$DefaultConfig+'"'
    if ($PriceProfile -eq 'fugle') { $arguments+=' -Symbols '+$Symbols[0] }
    $actionSpec=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arguments -WorkingDirectory $ProjectRoot
    $trigger=New-ScheduledTaskTrigger -Daily -At '20:00'
    $settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 6)
    $principal=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    try {Register-ScheduledTask -TaskName $TaskName -Action $actionSpec -Trigger $trigger -Settings $settings -Principal $principal -Description $Ownership|Out-Null}
    catch {Remove-Item -LiteralPath $DefaultConfig;throw}
}
