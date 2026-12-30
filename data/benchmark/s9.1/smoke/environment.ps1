# environment.ps1 RUN   The accepted check of r7.1 (data/benchmark/s8b/r7.1/environment.ps1) with the same limits. A copy, because it writes beside itself and r7.1 is closed.
# It comes on top of the runner's own checks and replaces none of them. Reads the idle machine, changes nothing. Exit 0: quiet. Exit 1: something heavy is running.
param([string]$Run)
$limit = [ordered]@{ gpu_busy_pct_mean = 15; gpu_memory_mib = 400; cpu_busy_pct_mean = 40; readings_over_2000_pages = 1; one_other_program_cpu_pct = 10; free_ram_mib = 15000; free_commit_mib = 18500; gpu_c = 75 }
$cpu = @{}; Get-Process | ForEach-Object { $cpu[$_.Id] = $_.CPU }; $t = Get-Date
$r = 1..8 | ForEach-Object {
  $c = (Get-Counter '\Memory\Pages Input/sec', '\Processor(_Total)\% Processor Time').CounterSamples | ForEach-Object { $_.CookedValue }
  $g = (nvidia-smi --query-gpu=utilization.gpu,memory.used,temperature.gpu --format=csv,noheader,nounits) -split ',' | ForEach-Object { [double]$_ }
  [pscustomobject]@{ pages = [math]::Round($c[0]); cpu = [math]::Round($c[1], 1); gpu = $g[0]; gpu_mib = $g[1]; gpu_c = $g[2] } }
$s = ((Get-Date) - $t).TotalSeconds; $n = [Environment]::ProcessorCount
$p = Get-Process | Where-Object { $cpu.ContainsKey($_.Id) } | Group-Object ProcessName | ForEach-Object { $q = 0; $_.Group | ForEach-Object { $q += $_.CPU - $cpu[$_.Id] }; [pscustomobject]@{ name = $_.Name; cpu_pct = [math]::Round($q / $s / $n * 100, 2); private_mib = [int](($_.Group | Measure-Object PrivateMemorySize64 -Sum).Sum / 1MB) } }
$o = Get-CimInstance Win32_OperatingSystem; $b = Get-CimInstance Win32_Battery
$m = [ordered]@{ gpu_busy_pct_mean = ($r | Measure-Object gpu -Average).Average; gpu_memory_mib = ($r | Measure-Object gpu_mib -Maximum).Maximum; cpu_busy_pct_mean = [math]::Round(($r | Measure-Object cpu -Average).Average, 1); readings_over_2000_pages = @($r | Where-Object { $_.pages -gt 2000 }).Count
  one_other_program_cpu_pct = ($p | Measure-Object cpu_pct -Maximum).Maximum; free_ram_mib = [int]($o.FreePhysicalMemory / 1024); free_commit_mib = [int]($o.FreeVirtualMemory / 1024); gpu_c = ($r | Measure-Object gpu_c -Maximum).Maximum }
$bad = @($limit.Keys | Where-Object { if ($_ -like 'free_*') { $m[$_] -lt $limit[$_] } else { $m[$_] -gt $limit[$_] } })
if ($b -and $b.BatteryStatus -ne 2) { $bad += 'not on mains power' }
$heavy = @($p | Where-Object { $_.name -match 'Fortnite|EasyAntiCheat' }); if ($heavy) { $bad += 'a game is running' }
$dir = Join-Path $PSScriptRoot 'environment'; New-Item -ItemType Directory -Force $dir | Out-Null
$x = [ordered]@{ run_id = $Run; read = (Get-Date).ToString('yyyy-MM-ddTHH:mm:sszzz'); quiet = ($bad.Count -eq 0); over_the_limit = $bad; measured = $m; limits = $limit; readings = $r; busiest = @($p | Sort-Object cpu_pct -Descending | Select-Object -First 6); largest = @($p | Sort-Object private_mib -Descending | Select-Object -First 6); games_in_the_background = @($p | Where-Object { $_.name -match 'Roblox|EpicGames|EOSOverlay' }) }
$f = Join-Path $dir "$Run.json"; if (Test-Path $f) { 'a reading for this run exists'; exit 1 }
[IO.File]::WriteAllText($f, (($x | ConvertTo-Json -Depth 5) -replace "`r`n", "`n") + "`n")
"$Run environment quiet=$($x.quiet) over=[$($bad -join ', ')] $(($m.Keys | ForEach-Object { "$_=$($m[$_])" }) -join ' ')"
if ($bad.Count) { exit 1 } else { exit 0 }
