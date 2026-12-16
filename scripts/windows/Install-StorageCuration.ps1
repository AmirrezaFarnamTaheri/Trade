<#
.SYNOPSIS
Register a weekly Windows Scheduled Task to curate TradingGYM raw/ and market.db storage.
Does NOT enable TradingGYM Collector.
#>
[CmdletBinding()]
param(
    [string]$TaskName = "TradingGYM Storage Curation",
    [string]$RepoRoot = "D:\GitHub\Trade",
    [string]$ArchiveRaw = "F:\TradeArchive\raw",
    [string]$StagingDir = "F:\TradeArchive\staging",
    [int]$KeepDays = 2,
    [string]$At = "04:00"
)

$ErrorActionPreference = "Stop"
$gymCore = Join-Path $RepoRoot "gym-core"
$python = Join-Path $gymCore ".venv\Scripts\python.exe"
$script = Join-Path $gymCore "scripts\curate_storage.py"
$dbPath = Join-Path $RepoRoot "data\live\market.db"
$rawPath = Join-Path $RepoRoot "data\live\raw"

if (-not (Test-Path $python)) {
    throw "Missing virtualenv python at $python"
}
if (-not (Test-Path $script)) {
    throw "Missing curation script at $script"
}

$args = @(
    "`"$script`"",
    "curate-all",
    "--db", "`"$dbPath`"",
    "--raw", "`"$rawPath`"",
    "--dest", "`"$ArchiveRaw`"",
    "--staging", "`"$StagingDir`"",
    "--keep-days", "$KeepDays"
) -join " "

$action = New-ScheduledTaskAction -Execute $python -Argument $args -WorkingDirectory $gymCore
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "Registered scheduled task '$TaskName' (weekly Sunday at $At)."
