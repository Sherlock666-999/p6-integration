param([string]$SourcePath,[string]$Scenario,[string]$TestPythonPath)
$ErrorActionPreference='Stop'
$tokens=$null;$errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($SourcePath,[ref]$tokens,[ref]$errors)
if($errors.Count){throw 'PowerShell syntax error'}
foreach($definition in $ast.FindAll({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst]},$false)) {
    . ([scriptblock]::Create($definition.Extent.Text))
}
Get-Command Resolve-ServiceLaunchPolicy,Start-ConfiguredNewsWorker -CommandType Function -ErrorAction Stop | Out-Null
$script:workerStarts=0
function Start-NewsWorker {param($python,$mode) $script:workerStarts++}
function Assert-True($value,$message){if(!$value){throw $message}}
switch($Scenario){
    'recorded-python-reused' {
        $ProjectRoot='C:\isolated\readonly';$Port=58125;$PythonPath=''
        $saved=[pscustomobject]@{ProjectRoot=$ProjectRoot;Port=$Port;PythonPath=$TestPythonPath}
        Assert-True ((Get-LocalPython $saved) -eq (Resolve-Path -LiteralPath $TestPythonPath).Path) 'Recorded Python path lost'
    }
    'preserve-restart' {
        $policy=Resolve-ServiceLaunchPolicy ([pscustomobject]@{ReadOnlyAcceptance=$true}) 'inherit' $false
        Assert-True ($policy.ReadOnlyAcceptance -and $policy.IntradayMode -eq 'fugle') 'Readonly restart downgraded'
    }
    'explicit-start' {
        $policy=Resolve-ServiceLaunchPolicy $null 'inherit' $true
        Assert-True ($policy.SettingsModule -eq 'config.readonly_acceptance_settings') 'Wrong readonly settings'
    }
    'readonly-no-worker' {
        Start-ConfiguredNewsWorker ([pscustomobject]@{ReadOnlyAcceptance=$true}) 'unused-python' 'fugle' | Out-Null
        Assert-True ($script:workerStarts -eq 0) 'Readonly started a writing worker'
    }
    'legacy-worker' {
        Start-ConfiguredNewsWorker ([pscustomobject]@{ReadOnlyAcceptance=$false}) 'unused-python' 'disabled' | Out-Null
        Assert-True ($script:workerStarts -eq 1) 'Normal worker behavior changed'
    }
    'reject-fixture' {
        $failed=$false;try{Resolve-ServiceLaunchPolicy $null 'fixture' $true | Out-Null}catch{$failed=$true}
        Assert-True $failed 'Readonly accepted fixture'
    }
    'reject-disabled-downgrade' {
        $failed=$false;try{Resolve-ServiceLaunchPolicy ([pscustomobject]@{ReadOnlyAcceptance=$true}) 'disabled' $false | Out-Null}catch{$failed=$true}
        Assert-True $failed 'Readonly policy silently changed provider'
    }
    default {throw 'Unknown scenario'}
}
'PASS'
