[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidateSet("plan", "run", "register", "status", "disable", "remove", "reschedule")]
    [string]$Action = "plan",
    [ValidateSet("fugle_history", "official_daily", "fugle_readonly")]
    [string]$JobKind = "fugle_history",
    [ValidateSet('tpex_daily_quotes','twse_daily_quotes')]
    [string]$OfficialSource = 'tpex_daily_quotes',
    [string]$PythonPath = "",
    [ValidateSet("TWSE", "TPEX")]
    [string]$Exchange = "TWSE",
    [ValidatePattern("^[A-Za-z0-9._-]{1,12}$")]
    [string[]]$Symbols = @("2330"),
    [ValidateRange(1, 30)]
    [int]$LookbackDays = 7,
    [ValidateRange(1, 10)]
    [int]$MaxRequests = 3,
    [string]$Archive = "",
    [string]$CompanyArchive = "",
    [string]$PriceArchive = "",
    [string]$ConfigPath = "",
    [switch]$SourceAuthorized,
    [switch]$AllowControlWrites
)

$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$sha = [Security.Cryptography.SHA256]::Create()
try {
    $digest = $sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($ProjectRoot))
    $suffix = ([BitConverter]::ToString($digest)).Replace("-", "").Substring(0, 12)
} finally { $sha.Dispose() }
$TaskName = "TWStock-V3-Research-$suffix"
$Ownership = "TWStock V3 daily research sync $ProjectRoot"
$WorkRoot = Join-Path $ProjectRoot "work"
$DefaultConfig = Join-Path $WorkRoot "v3-research-task.json"
if ($JobKind -eq "official_daily") {
    $TaskName += "-OfficialDaily"
    $Ownership = "TWStock V3 official daily research data $ProjectRoot"
    $DefaultConfig = Join-Path $WorkRoot "v3-public-daily-task.json"
    if ($OfficialSource -eq 'twse_daily_quotes') {
        $TaskName += '-TWSE'
        $Ownership = "TWStock V3 official daily TWSE research data $ProjectRoot"
        $DefaultConfig = Join-Path $WorkRoot 'v3-public-daily-twse-task.json'
    }
}
if ($JobKind -eq 'fugle_readonly') {
    $TaskName += "-FugleReadOnly-$Exchange"
    $Ownership = "TWStock V3 shared-control Fugle $Exchange research data $ProjectRoot"
    $DefaultConfig = Join-Path $WorkRoot ('v3-fugle-readonly-'+$Exchange.ToLower()+'-task.json')
}

function Get-ResearchSchedulePolicy {
    if ($JobKind -in @('official_daily','fugle_readonly')) {
        $offset=$JobKind -eq 'fugle_readonly' -and $Exchange -eq 'TPEX'
        return [ordered]@{ timezone='Taipei Standard Time';end_exclusive='20:00';
            repeat_minutes=15;last_check=$(if ($offset) {'19:47'} else {'19:45'});
            duration_minutes=$(if ($offset) {117} else {119});
            start=$(if ($offset) {'18:02'} else {'18:00'});stop_at='19:59';checks_per_day=8;signal_at='20:00';
            note='Only opportunities: source journal cooldown and Retry-After still control HTTP requests.' }
    }
    return [ordered]@{ timezone='Windows local';start='20:30';repeat_minutes=$null;checks_per_day=1;signal_at=$null }
}

function Get-ResearchTrigger {
    $policy=Get-ResearchSchedulePolicy
    if ($JobKind -in @('official_daily','fugle_readonly') -and (Get-TimeZone).Id -ne $policy.timezone) {
        throw 'Official timing requires Taipei Standard Time; the machine timezone was left unchanged.'
    }
    $trigger=New-ScheduledTaskTrigger -Daily -At $policy.start
    if ($JobKind -in @('official_daily','fugle_readonly')) {
        # End at 19:59, including the offset TPEx worker, before the 20:00 cutoff.
        $repeating=New-ScheduledTaskTrigger -Once -At $policy.start -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Minutes $policy.duration_minutes)
        $trigger.Repetition=$repeating.Repetition
        $trigger.Repetition.StopAtDurationEnd=$true
    }
    return $trigger
}

function Get-OwnedTask {
    $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($task -and $task.Description -ne $Ownership) {
        throw "The task name belongs to a different owner."
    }
    return $task
}

function Get-ResearchActionArguments {
    $text='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$PSCommandPath+
        '" -Action run -JobKind '+$JobKind+' -OfficialSource '+$OfficialSource+' -ConfigPath "'+$DefaultConfig+'"'
    if ($JobKind -eq 'fugle_readonly') { $text+=' -Exchange '+$Exchange+' -Symbols '+$Symbols[0] }
    return $text
}

if ($Action -eq 'reschedule') {
    if ($JobKind -ne 'official_daily') { throw 'Only the reviewed official data tasks can be rescheduled here.' }
    $task=Get-OwnedTask
    if (!$task) { throw 'The owned task must already be registered.' }
    if ([string]$task.State -in @('Running','Queued')) { throw 'Task is active; observe this task rather than restarting it.' }
    $approved=Get-Content -LiteralPath $DefaultConfig -Raw | ConvertFrom-Json
    $source=if ($approved.source_key) { [string]$approved.source_key } else { 'tpex_daily_quotes' }
    $baseArgs='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$PSCommandPath+'" -Action run -JobKind official_daily'
    $oldArgs=$baseArgs+' -ConfigPath "'+$DefaultConfig+'"'
    $newArgs=$baseArgs+' -OfficialSource '+$OfficialSource+' -ConfigPath "'+$DefaultConfig+'"'
    $validArgs=$task.Actions.Count -eq 1 -and $task.Actions[0].Execute -eq 'powershell.exe' -and
        $task.Actions[0].WorkingDirectory -eq $ProjectRoot -and ($task.Actions[0].Arguments -eq $newArgs -or
        ($OfficialSource -eq 'tpex_daily_quotes' -and $task.Actions[0].Arguments -eq $oldArgs))
    if (!$validArgs -or $approved.project -ne $ProjectRoot -or $approved.job_kind -ne 'official_daily' -or
        !$approved.source_authorized -or $approved.allow_control_writes -or $source -ne $OfficialSource) {
        throw 'Only the existing reviewed source action and authorization may retain this task identity.'
    }
    $trigger=Get-ResearchTrigger
    $changed=$false;$backup=$null
    if ($PSCmdlet.ShouldProcess($TaskName,'Move official data checks before the 20:00 signal')) {
        $backup=Join-Path $WorkRoot ('v3-private-task-before-window-'+[guid]::NewGuid().ToString('N')+'.xml')
        Export-ScheduledTask -TaskName $TaskName | Set-Content -LiteralPath $backup -Encoding UTF8
        Set-ScheduledTask -TaskName $TaskName -TaskPath $task.TaskPath -Trigger $trigger | Out-Null
        $changed=$true
    }
    @{task=$TaskName;changed=$changed;schedule_policy=(Get-ResearchSchedulePolicy);private_backup=$backup;
      source_scope_changed=$false;mysql_writes=0} | ConvertTo-Json -Depth 6
    return
}

if ($Action -in @("status", "disable", "remove")) {
    $task = Get-OwnedTask
    if (!$task) {
        @{ task = $TaskName; status = "not_registered" } | ConvertTo-Json
        return
    }
    if ($Action -eq "status") {
        $info = Get-ScheduledTaskInfo -TaskName $TaskName
        @{ task = $TaskName; state = [string]$task.State
           last_run = $info.LastRunTime; last_result = $info.LastTaskResult
           next_run = $info.NextRunTime;triggers=@($task.Triggers | ForEach-Object {
               @{start_boundary=$_.StartBoundary;interval=$_.Repetition.Interval;duration=$_.Repetition.Duration;
                 stop_at_duration_end=$_.Repetition.StopAtDurationEnd} }) } | ConvertTo-Json -Depth 5
    } elseif ($PSCmdlet.ShouldProcess($TaskName, $Action)) {
        if ($Action -eq "disable") { Disable-ScheduledTask -TaskName $TaskName | Out-Null }
        else { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false }
    }
    return
}

if ($Action -eq "run") {
    if (!$ConfigPath) { throw "run requires -ConfigPath from an approved registration." }
    if ($JobKind -eq 'fugle_readonly' -and [IO.Path]::GetFullPath($ConfigPath) -ne $DefaultConfig) {
        throw 'Use the owned shared-control configuration.'
    }
    $config = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $configuredKind = if ($config.job_kind) { [string]$config.job_kind } else { "fugle_history" }
    if ($config.project -ne $ProjectRoot -or !$config.source_authorized -or $configuredKind -ne $JobKind -or
        ($JobKind -eq "fugle_history" -and !$config.allow_control_writes)) {
        throw "The configuration is not approved for this project."
    }
    if ($JobKind -eq 'fugle_readonly' -and ($config.allow_control_writes -or !$config.readonly_control -or
        $config.exchange -ne $Exchange -or $config.archive -ne (Join-Path $WorkRoot 'v3-cached-price-observations.sqlite3') -or
        $config.calendar_archive -ne (Join-Path $WorkRoot 'v3-calendar-observations.sqlite3') -or
        $config.max_requests -ne 1 -or $config.symbols.Count -ne 1)) {
        throw 'Unreviewed shared-control scope; no provider or database work executed.'
    }
    $configuredSource = if ($config.source_key) { [string]$config.source_key } else { 'tpex_daily_quotes' }
    if ($JobKind -eq 'official_daily' -and $configuredSource -ne $OfficialSource) {
        throw 'The registered official source must match its explicit execution scope.'
    }
    $captureNews = $config.PSObject.Properties.Name -contains 'capture_2330_official_news'
    if ($captureNews -and ($JobKind -ne 'official_daily' -or $OfficialSource -ne 'twse_daily_quotes' -or
        $config.capture_2330_official_news -isnot [bool] -or !$config.capture_2330_official_news -or
        $config.allow_control_writes)) {
        throw 'Official TWSE 2330 research news opt-in requires the existing read-only TWSE data task.'
    }
    $capturePriorFlow = $config.PSObject.Properties.Name -contains 'capture_2330_prior_finmind'
    if ($capturePriorFlow -and (!$captureNews -or $config.capture_2330_prior_finmind -isnot [bool] -or
        !$config.capture_2330_prior_finmind)) {
        throw 'FinMind P4 research opt-in requires the authorized TWSE 2330 research news job.'
    }
    $validation = @{
        Action = "plan"; JobKind = $JobKind; PythonPath = $config.python; Exchange = $config.exchange
        Symbols = $config.symbols; LookbackDays = $config.lookback_days
        MaxRequests = $config.max_requests; Archive = $config.archive
    }
    if ($JobKind -eq "official_daily") {
        $validation.OfficialSource = $OfficialSource
        $validation.CompanyArchive = $config.company_archive
        $validation.PriceArchive = $config.price_archive
    }
    & $PSCommandPath @validation | Out-Null
    $today = [TimeZoneInfo]::ConvertTimeBySystemTimeZoneId(
        [DateTimeOffset]::UtcNow, "Taipei Standard Time").Date
    $historyStart = if ($config.history_start) {
        [datetime]::ParseExact([string]$config.history_start, "yyyy-MM-dd", [Globalization.CultureInfo]::InvariantCulture)
    } else { $today.AddDays(-[int]$config.lookback_days) }
    $arguments = @("manage.py", "backfill_research_data",
        "--archive", $config.archive, "--exchange", $config.exchange, "--symbols")
    $arguments += @($config.symbols)
    $arguments += @("--since", $historyStart.ToString("yyyy-MM-dd"),
        "--until", $today.ToString("yyyy-MM-dd"), "--max-requests", [string]$config.max_requests,
        "--refresh-sessions", "2",
        "--execute", "--source-authorized", "--allow-control-writes")
    if ($JobKind -eq 'fugle_readonly') {
        $arguments=$arguments | Where-Object { $_ -ne '--allow-control-writes' }
        $index=[Array]::IndexOf($arguments,'--refresh-sessions')
        $arguments[$index+1]='0'
        $arguments+=@('--readonly-control','--calendar-archive',$config.calendar_archive)
    }
    if ($JobKind -eq "official_daily") {
        $arguments = @("manage.py", "run_public_daily_data", "--official-archive", $config.archive,
            "--company-archive", $config.company_archive, "--price-archive", $config.price_archive,
            "--execute", "--source-authorized", '--source-key', $OfficialSource)
        # Reuse only the existing approved TWSE job and canonical local archives.
        # No extra provider call, scheduler registration, or source permission.
        if ($OfficialSource -eq 'twse_daily_quotes' -and
            $config.archive -eq (Join-Path $WorkRoot 'v3-public-official-feeds.sqlite3') -and
            $config.company_archive -eq (Join-Path $WorkRoot 'v3-company-observations.sqlite3') -and
            $config.price_archive -eq (Join-Path $WorkRoot 'v3-cached-price-observations.sqlite3')) {
            $arguments += '--recover-2330-warmup'
        }
    }
    if ($PSCmdlet.ShouldProcess($config.archive, "Run approved research data job")) {
        Push-Location -LiteralPath $ProjectRoot
        $previousSettings = $env:DJANGO_SETTINGS_MODULE
        try {
            if ($JobKind -in @('official_daily','fugle_readonly')) { $env:DJANGO_SETTINGS_MODULE = "config.readonly_acceptance_settings" }
            $log = Join-Path $WorkRoot ("v3-task-" + [guid]::NewGuid().ToString("N") + ".log")
            # Windows PowerShell can treat redirected native stderr as a
            # terminating error. Preserve the child result and reach P4.
            $previousErrorPolicy = $ErrorActionPreference
            try {
                $ErrorActionPreference = 'Continue'
                & $config.python @arguments *> $log
                $code = $LASTEXITCODE
            } finally { $ErrorActionPreference = $previousErrorPolicy }
            Get-Content -LiteralPath $log
            if ($captureNews -and $env:V3_2330_EVENING_DEFER_NEWS -ne '1') {
                $newsLog = Join-Path $WorkRoot ("v3-research-news-task-" + [guid]::NewGuid().ToString("N") + ".log")
                $newsArguments = @('manage.py', 'capture_2330_research_news', '--scheduled', '--execute')
                if ($capturePriorFlow) { $newsArguments += '--with-prior-finmind' }
                try {
                    $ErrorActionPreference = 'Continue'
                    & $config.python @newsArguments *> $newsLog
                    $newsCode = $LASTEXITCODE
                } finally { $ErrorActionPreference = $previousErrorPolicy }
                Get-Content -LiteralPath $newsLog
                if ($newsCode -ne 0) { Write-Warning "Official news capture failed ($newsCode); see separate research log." }
            }
            if ($code -ne 0) { throw "Research sync failed with exit code $code. See $log" }
        } finally { $env:DJANGO_SETTINGS_MODULE = $previousSettings; Pop-Location }
    }
    return
}

if (!$PythonPath) { $PythonPath = Join-Path $ProjectRoot ".venv\Scripts\python.exe" }
$PythonPath = (Resolve-Path -LiteralPath $PythonPath).Path
if ((Split-Path $PythonPath -Leaf) -ne "python.exe") { throw "PythonPath must point to python.exe." }
if (!$Archive) {
    $Archive = Join-Path $WorkRoot $(if ($JobKind -eq "official_daily") { "v3-public-official-feeds.sqlite3" }
        elseif ($JobKind -eq 'fugle_readonly') { 'v3-cached-price-observations.sqlite3' } else { "v3-research.sqlite3" })
}
$Archive = [IO.Path]::GetFullPath($Archive)
if ($Symbols.Count -gt $MaxRequests) { throw "MaxRequests must cover every symbol." }
$config = [ordered]@{
    project = $ProjectRoot; job_kind = $JobKind; python = $PythonPath; exchange = $Exchange; symbols = @($Symbols)
    lookback_days = $LookbackDays; max_requests = $MaxRequests; archive = $Archive
    source_authorized = [bool]$SourceAuthorized; allow_control_writes = [bool]$AllowControlWrites
    history_start = [TimeZoneInfo]::ConvertTimeBySystemTimeZoneId(
        [DateTimeOffset]::UtcNow, "Taipei Standard Time").Date.AddDays(-$LookbackDays).ToString("yyyy-MM-dd")
}
if ($JobKind -eq 'fugle_readonly') {
    if ($AllowControlWrites -or $MaxRequests -ne 1 -or $Symbols.Count -ne 1 -or
        $Archive -ne (Join-Path $WorkRoot 'v3-cached-price-observations.sqlite3')) {
        throw 'Shared-control Fugle work requires one explicit symbol, one request and no formal writes.'
    }
    $config.readonly_control=$true
    $config.calendar_archive=Join-Path $WorkRoot 'v3-calendar-observations.sqlite3'
    $config.allow_control_writes=$false
}
if ($JobKind -eq "official_daily") {
    if (!$CompanyArchive) { $CompanyArchive = Join-Path $WorkRoot "v3-company-observations.sqlite3" }
    if (!$PriceArchive) { $PriceArchive = Join-Path $WorkRoot "v3-cached-price-observations.sqlite3" }
    $config.company_archive = [IO.Path]::GetFullPath($CompanyArchive)
    $config.price_archive = [IO.Path]::GetFullPath($PriceArchive)
    $paths = @($Archive, $config.company_archive, $config.price_archive)
    if (($paths | Select-Object -Unique).Count -ne 3 -or
        ($paths | Where-Object { [IO.Path]::GetExtension($_) -ne ".sqlite3" }).Count -gt 0) {
        throw "Official jobs require three separate research SQLite archives."
    }
    $config.allow_control_writes = $false
    $config.request_budget = 1
    $config.max_requests = 1
    $config.exchange = $(if ($OfficialSource -eq 'twse_daily_quotes') { 'TWSE' } else { 'TPEX' })
    $config.symbols = @()
    $config.source_key = $OfficialSource
    $config.scope = 'all_saved_'+$config.exchange.ToLower()+'_ordinary_companies'
}
if ($Action -eq "plan") {
    $policy=Get-ResearchSchedulePolicy;$preview=Get-ResearchTrigger
    @{ task = $TaskName; schedule = $(if ($JobKind -in @('official_daily','fugle_readonly')) {'Daily '+$policy.start+'-'+$policy.last_check+' Taipei; every 15 minutes'} else {'Daily 20:30 local Windows time'})
       enabled = $false; configuration = $config;schedule_policy=$policy;action_arguments=(Get-ResearchActionArguments);
       trigger_preview=@{start_boundary=$preview.StartBoundary;interval=$preview.Repetition.Interval;duration=$preview.Repetition.Duration;
         stop_at_duration_end=$preview.Repetition.StopAtDurationEnd} } | ConvertTo-Json -Depth 6
    return
}
if (!$SourceAuthorized -or ($JobKind -eq "fugle_history" -and !$AllowControlWrites)) {
    throw "Registration requires source authorization; Fugle history also requires provider-control write approval."
}
$existing = Get-OwnedTask
if ($existing) { throw "Task already registered. Inspect its status before changing it." }
if ($PSCmdlet.ShouldProcess($TaskName, "Register daily research sync")) {
    if (Test-Path -LiteralPath $DefaultConfig) { throw "Existing task configuration must be reviewed first." }
    $config | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $DefaultConfig -Encoding UTF8
    $arguments = Get-ResearchActionArguments
    $actionSpec = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arguments -WorkingDirectory $ProjectRoot
    $trigger = Get-ResearchTrigger
    $settingsArgs = @{
        StartWhenAvailable = $true; MultipleInstances = "IgnoreNew"
        ExecutionTimeLimit = (New-TimeSpan -Minutes 15)
    }
    $taskSettings = New-ScheduledTaskSettingsSet @settingsArgs
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Limited
    $registration = @{
        TaskName = $TaskName; Action = $actionSpec; Trigger = $trigger
        Settings = $taskSettings; Principal = $principal; Description = $Ownership
    }
    try {
        Register-ScheduledTask @registration | Out-Null
    } catch {
        Remove-Item -LiteralPath $DefaultConfig
        throw
    }
}
