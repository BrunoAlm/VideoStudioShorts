# Before an update copies its files: the running Video Studio (the process listening on its port) and everything it started
# (Claude and Codex sessions, ffmpeg, ...) end, so nothing is left behind and the app the setup opens again finds its port free.
# The app started this setup, so the setup and its own parents are spared. ShortsStudio.iss runs it from {tmp}, hidden.
param([int]$Port = 8765, [int]$Wait = 8)

$all = @(Get-CimInstance Win32_Process | Select-Object ProcessId, ParentProcessId)
$kids = @{}; foreach ($p in $all) { $kids["$($p.ParentProcessId)"] += @([int]$p.ProcessId) }
$app = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | ForEach-Object OwningProcess | Where-Object { $_ -gt 0 } | Select-Object -Unique)
if (-not $app) { exit 0 }
$spare = @{}; $p = $PID  # this script and the setup, up to the app that started them (the app itself is not spared)
while ($p -and -not $spare["$p"] -and $app -notcontains $p) { $spare["$p"] = 1; $p = ($all | Where-Object ProcessId -eq $p | Select-Object -First 1).ParentProcessId }

# the whole tree now, while the app still links it: once the app quits, its children have no parent to be found by
$tree = New-Object System.Collections.Generic.List[int]; $q = New-Object System.Collections.Queue
foreach ($a in $app) { $q.Enqueue([int]$a) }
while ($q.Count) {
    $x = $q.Dequeue()
    if ($spare["$x"] -or $tree.Contains($x)) { continue }
    $tree.Add($x); foreach ($c in $kids["$x"]) { $q.Enqueue($c) }
}

# the app quits by itself (the update asked it to): give it a moment, then end what is left, the app first
$until = (Get-Date).AddSeconds($Wait)
while ((Get-Date) -lt $until -and (Get-Process -Id $app -ErrorAction SilentlyContinue)) { Start-Sleep -Milliseconds 250 }
foreach ($x in $tree) { Stop-Process -Id $x -Force -ErrorAction SilentlyContinue }

$until = (Get-Date).AddSeconds(5)  # the port closes with its process
while ((Get-Date) -lt $until -and (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)) { Start-Sleep -Milliseconds 250 }
exit 0
