# Preview: .\scripts\windows\Reclaim-WorkspaceSpace.ps1
# Delete verified generated files: .\scripts\windows\Reclaim-WorkspaceSpace.ps1 -Apply
# Delete only the two November 11 qualification runtimes:
# .\scripts\windows\Reclaim-WorkspaceSpace.ps1 -Apply -QualificationRuntimes
# Also checkpoint the market database (Administrator):
# .\scripts\windows\Reclaim-WorkspaceSpace.ps1 -Apply -CheckpointMarketWal
[CmdletBinding()]
param(
    [switch]$Apply,
    [switch]$CheckpointMarketWal,
    [switch]$QualificationRuntimes
)

$ErrorActionPreference = 'Stop'
$workspace = (Get-Item -LiteralPath (Join-Path $PSScriptRoot '..\..')).FullName
$prefix = $workspace.TrimEnd('\') + '\'
$drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($workspace))
$walPath = Join-Path $workspace 'data/live/market.db-wal'
$targets = if ($QualificationRuntimes) {
    @(
        '.pi/qualification/generative-pilot-20261111/runtime'
        '.pi/qualification/entailment-pilot-20261111/runtime'
    )
} else {
    @(
        'target/debug'
        'data/ui-review'
        'model-gateway/node_modules'
        'gym-core/.ruff_cache'
        'gym-core/.pytest_cache'
    )
}

function Assert-LocalItem($Item) {
    if (-not $Item.FullName.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase) -or
        ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Unexpected path or redirected item: $($Item.FullName)"
    }
}

function Get-Inventory($Directory) {
    $pending = [System.Collections.Generic.Stack[IO.DirectoryInfo]]::new()
    $pending.Push($Directory)
    [long]$bytes = 0
    [long]$files = 0
    while ($pending.Count -gt 0) {
        $folder = $pending.Pop()
        foreach ($child in Get-ChildItem -LiteralPath $folder.FullName -Force) {
            Assert-LocalItem $child
            if ($child.PSIsContainer) { $pending.Push($child) }
            else { $bytes += $child.Length; $files++ }
        }
    }
    [pscustomobject]@{ Files = $files; LogicalBytes = $bytes }
}

function Get-WalBytes {
    if (Test-Path -LiteralPath $walPath -PathType Leaf) {
        (Get-Item -LiteralPath $walPath).Length
    } else { 0 }
}

if ($Apply -and $CheckpointMarketWal) {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Run -Apply -CheckpointMarketWal in PowerShell opened as Administrator.'
    }
    $pythonPath = Join-Path $workspace 'gym-core/.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf) -or
        -not (Test-Path -LiteralPath (Join-Path $workspace 'data/live/market.db') -PathType Leaf)) {
        throw 'The TradingGYM virtual environment and market database are required for checkpoint maintenance.'
    }
}

if ($Apply -and -not $QualificationRuntimes -and (Get-Process -Name cargo,rustc -ErrorAction SilentlyContinue)) {
    throw 'Close the running Cargo or Rust compiler process before cleaning the build output.'
}

$before = $drive.AvailableFreeSpace
$walBefore = Get-WalBytes
$removed = [System.Collections.Generic.List[string]]::new()
try {
    foreach ($relative in $targets) {
        $path = Join-Path $workspace $relative
        if (-not (Test-Path -LiteralPath $path)) { continue }
        $directory = Get-Item -LiteralPath $path -Force
        if (-not $directory.PSIsContainer) { throw "Expected a directory: $path" }
        for ($ancestor = $directory; $ancestor.FullName -ne $workspace; $ancestor = $ancestor.Parent) {
            Assert-LocalItem $ancestor
        }
        if ($QualificationRuntimes) {
            $requirements = Join-Path $directory.Parent.FullName 'runtime-requirements.txt'
            if (-not (Test-Path -LiteralPath $requirements -PathType Leaf)) {
                throw "Missing runtime requirements: $requirements"
            }
            if ($Apply) {
                $runtimePrefix = $directory.FullName + '\'
                $active = Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
                    Where-Object {
                        ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($runtimePrefix, [StringComparison]::OrdinalIgnoreCase)) -or
                        ($_.CommandLine -and $_.CommandLine.IndexOf($runtimePrefix, [StringComparison]::OrdinalIgnoreCase) -ge 0)
                    }
                if ($active) { throw "Qualification runtime is in use: $relative" }
            }
        }
        $tracked = & git -C $workspace ls-files -- $relative
        if ($LASTEXITCODE -ne 0 -or $tracked) { throw "Could not verify an untracked path: $relative" }
        $inventory = Get-Inventory $directory
        Write-Output ("{0}: {1:N0} files, {2:N2} MiB logical size" -f
            $relative, $inventory.Files, ($inventory.LogicalBytes / 1MB))
        if ($Apply) {
            Remove-Item -LiteralPath $directory.FullName -Recurse -Force
            if (Test-Path -LiteralPath $directory.FullName) { throw "Path still exists: $relative" }
            $removed.Add($relative)
        }
    }

    if ($Apply -and $CheckpointMarketWal) {
        $taskNames = @(
            'TradingGYM Collector'
            'TradingGYM Multi-Venue Recorder'
            'TradingGYM Hourly Candle Refresh'
        )
        $restart = [System.Collections.Generic.List[object]]::new()
        $restoreFailures = [System.Collections.Generic.List[string]]::new()
        try {
            foreach ($name in $taskNames) {
                $task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
                if (-not $task) { continue }
                if ($task.State -eq 'Running') {
                    $restart.Add($task)
                    Stop-ScheduledTask -TaskName $task.TaskName -TaskPath $task.TaskPath
                }
            }
            foreach ($task in $restart) {
                for ($poll = 0; $poll -lt 15; $poll++) {
                    if ((Get-ScheduledTask -TaskName $task.TaskName -TaskPath $task.TaskPath).State -ne 'Running') { break }
                    Start-Sleep -Seconds 1
                }
                if ((Get-ScheduledTask -TaskName $task.TaskName -TaskPath $task.TaskPath).State -eq 'Running') {
                    throw "Timed out waiting for $($task.TaskName) to stop."
                }
            }
            Push-Location (Join-Path $workspace 'gym-core')
            try {
                & $pythonPath -m gym.cli --data (Join-Path $workspace 'data') compact --wal-only
                $checkpointExit = $LASTEXITCODE
            } finally { Pop-Location }
            $walAfterCheckpoint = Get-WalBytes
            Write-Output "WAL immediately after checkpoint: $walAfterCheckpoint bytes"
            if ($checkpointExit -ne 0 -and ($checkpointExit -ne 2 -or $walAfterCheckpoint -ne 0)) {
                throw "SQLite checkpoint exited $checkpointExit with $walAfterCheckpoint WAL bytes remaining."
            }
        } finally {
            foreach ($task in $restart) {
                try {
                    $current = Get-ScheduledTask -TaskName $task.TaskName -TaskPath $task.TaskPath
                    if ($current.State -ne 'Running') {
                        Start-ScheduledTask -TaskName $task.TaskName -TaskPath $task.TaskPath
                    }
                    $current = Get-ScheduledTask -TaskName $task.TaskName -TaskPath $task.TaskPath
                    Write-Output "Scheduled task $($task.TaskName): $($current.State)"
                } catch {
                    $restoreFailures.Add("$($task.TaskName): $($_.Exception.Message)")
                }
            }
            if ($restoreFailures.Count) { throw "Task restart failed: $($restoreFailures -join ', ')" }
        }
    }
} finally {
    $after = $drive.AvailableFreeSpace
    [pscustomobject]@{
        Mode               = if ($Apply) { 'Apply' } else { 'Preview' }
        RemovedDirectories = $removed -join ', '
        FreeBytesBefore    = $before
        FreeBytesAfter     = $after
        FreeBytesChange    = $after - $before
        FreeGiBChange      = [math]::Round(($after - $before) / 1GB, 3)
        WalBytesBefore     = $walBefore
        WalBytesAfter      = Get-WalBytes
    } | Format-List
}
