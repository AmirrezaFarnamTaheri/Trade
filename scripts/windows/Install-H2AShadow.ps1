#Requires -Version 5.1
<# Schedules daily prospective dual-venue H2A shadow paper ticks at 03:45 local (00:15 UTC)
   with an idempotent 09:30 local catch-up trigger. Zero live execution authority.
   Remove with -Uninstall.
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$CoreDirectory,
    [string]$DataDirectory,
    [string]$TaskName = 'TradingGYM H2A Shadow',
    [string]$PrimaryAt = '03:45',
    [string]$CatchupAt = '09:30',
    [switch]$Uninstall
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if ($Uninstall) {
    if ($PSCmdlet.ShouldProcess($TaskName, 'Unregister scheduled task')) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    }
    return
}

if (-not $CoreDirectory) { $CoreDirectory = Join-Path $PSScriptRoot '..\..\gym-core' }
if (-not $DataDirectory) { $DataDirectory = Join-Path $PSScriptRoot '..\..\data' }
$core = (Resolve-Path -LiteralPath $CoreDirectory).Path
$repo = (Resolve-Path -LiteralPath (Join-Path $core '..')).Path
$python = Join-Path $core '.venv\Scripts\pythonw.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Install the gym-core environment with uv sync first.' }
$script = Join-Path $core 'scripts\run_h2a_shadow.py'
$data = [IO.Path]::GetFullPath($DataDirectory)
$dbPath = Join-Path $data 'live\h2a_shadow.sqlite3'
$reportPath = Join-Path $repo 'evidence\h2a-shadow-status.md'
$logPath = Join-Path $data 'live\h2a_shadow.log'

$arguments = @('-I', '-B', "`"$script`"", '--db', "`"$dbPath`"", '--report', "`"$reportPath`"", '--log', "`"$logPath`"")
$action = New-ScheduledTaskAction -Execute $python -Argument ($arguments -join ' ') -WorkingDirectory $core
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$triggers = @(
    (New-ScheduledTaskTrigger -Daily -At $PrimaryAt),
    (New-ScheduledTaskTrigger -Daily -At $CatchupAt)
)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

if ($PSCmdlet.ShouldProcess($TaskName, "Register daily at $PrimaryAt and $CatchupAt -> $dbPath")) {
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Force | Out-Null
    Write-Output "Registered '$TaskName' daily at $PrimaryAt + $CatchupAt -> $dbPath."
}
