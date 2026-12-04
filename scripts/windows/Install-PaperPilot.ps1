# Registers (or previews) the Windows Scheduler trigger for the paper cohort (roadmap C4).
#
# The scheduler only starts the job. What the job owes the cohort is the input-readiness contract in
# gym/services/scheduled_job_gate.py: wait for the required receipt until the declared cutoff, then
# either decide or record a missed slot. This script deliberately does not create anything unless
# -Register is passed, so a dry run is always available and no host is mutated by accident.
#
#   Preview (default):  powershell -File scripts/windows/Install-PaperPilot.ps1
#   Register:           powershell -File scripts/windows/Install-PaperPilot.ps1 -Register
#   Remove:             powershell -File scripts/windows/Install-PaperPilot.ps1 -Remove
param(
    [switch]$Register,
    [switch]$Remove,
    [string]$TaskName = "TradingGYM Paper Pilot",
    [string]$ArtifactRoot = "D:\GitHub\Trade",
    [string]$Python = "D:\GitHub\Trade\gym-core\.venv\Scripts\python.exe",
    [string]$DailyAt
)

$ErrorActionPreference = "Stop"
if (-not $DailyAt) {
    $DailyAt = [datetime]::UtcNow.Date.AddMinutes(5).ToLocalTime().ToString("HH:mm")
}

$command = '"{0}" -m gym.commands.paper_pilot --data "{1}\data" --cutoff-minutes 10' -f $Python, $ArtifactRoot
$action = New-ScheduledTaskAction -Execute $Python `
    -Argument ('-m gym.commands.paper_pilot --data "{0}\data" --cutoff-minutes 10' -f $ArtifactRoot) `
    -WorkingDirectory "$ArtifactRoot\gym-core"
$trigger = New-ScheduledTaskTrigger -Daily -At $DailyAt
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1)

Write-Host "Task      : $TaskName"
Write-Host "Trigger   : daily at $DailyAt host local time (IgnoreNew, StartWhenAvailable)"
Write-Host "Command   : $command"
Write-Host "Contract  : waits for the input receipt until the cutoff, then records READY or MISSED"

if ($Remove) {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "Removed."
    } else {
        Write-Host "Nothing to remove."
    }
    return
}

if (-not $Register) {
    Write-Host ""
    Write-Host "Preview only. Nothing was registered. Re-run with -Register once the pilot job itself has"
    Write-Host "a verified run whose statement reconciles to the canonical journal (roadmap B4/B5)."
    return
}

if (-not (Test-Path $Python)) { throw "python executable not found: $Python" }
if (-not (Test-Path (Join-Path $ArtifactRoot "gym-core"))) { throw "gym-core not found under $ArtifactRoot" }
$entry = Join-Path $ArtifactRoot "gym-core\src\gym\commands\paper_pilot.py"
if (-not (Test-Path $entry)) {
    throw "refusing to register: the pilot entry point $entry does not exist yet, so the task would be dead on arrival"
}

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -Description "TradingGYM paper pilot: one scheduled spot decision per day, DISARMED custody." | Out-Null
Write-Host "Registered."
