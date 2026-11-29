# Record the Windows-side state as numbers only (no user name, no paths, no process list).
# Usage (in the kit folder):  powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\record.ps1 -Stage before-wsl
param([string]$Stage = "check")
$ErrorActionPreference = "Continue"
$kit = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$outDir = Join-Path $kit "out\windows"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$os = Get-CimInstance Win32_OperatingSystem
$cs = Get-CimInstance Win32_ComputerSystem
$drive = (Get-Item $kit).PSDrive
$pf = @(Get-CimInstance Win32_PageFileUsage | ForEach-Object { @{ allocated_mib = $_.AllocatedBaseSize; current_mib = $_.CurrentUsage; peak_mib = $_.PeakUsage } })
$cfgPath = Join-Path $env:USERPROFILE ".wslconfig"
$cfgLines = @()
if (Test-Path $cfgPath) { $cfgLines = @(Get-Content $cfgPath | Where-Object { $_ -match '^\s*(\[.*\]|memory|swap|processors)\s*=?' } | ForEach-Object { $_.Trim() }) }
$env:WSL_UTF8 = "1"
$wslVersion = (wsl.exe --version 2>&1 | Out-String).Trim()
$wslList = (wsl.exe -l -v 2>&1 | Out-String).Trim()
$dockerInfo = $null; $running = $null
try {
    $dockerInfo = (docker info --format "{{json .}}" 2>$null | ConvertFrom-Json)
    $running = @(docker ps -q 2>$null).Count
} catch { }
$result = [ordered]@{
    stage = $Stage
    at_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    windows = [ordered]@{ caption = $os.Caption; version = $os.Version; build = $os.BuildNumber }
    total_physical_gib = [math]::Round($cs.TotalPhysicalMemory / 1GB, 2)
    free_physical_gib = [math]::Round($os.FreePhysicalMemory * 1KB / 1GB, 2)
    pagefile = $pf
    kit_drive = $drive.Name
    kit_drive_free_gib = [math]::Round($drive.Free / 1GB, 2)
    kit_folder_under_onedrive = ($kit -match 'OneDrive')
    wslconfig_exists = (Test-Path $cfgPath)
    wslconfig_relevant_lines = $cfgLines
    wsl_version = $wslVersion
    wsl_list = $wslList
    docker = $(if ($dockerInfo) { [ordered]@{ server_version = $dockerInfo.ServerVersion; os = $dockerInfo.OperatingSystem; kernel = $dockerInfo.KernelVersion; cgroup_version = $dockerInfo.CgroupVersion; ncpu = $dockerInfo.NCPU; mem_total_gib = [math]::Round($dockerInfo.MemTotal / 1GB, 2); swap_limit = $dockerInfo.SwapLimit } } else { $null })
    running_containers = $running
}
$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$file = Join-Path $outDir ("windows_" + $Stage + "_" + $stamp + ".json")
$result | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 -Path $file
Write-Host ("Windows free memory: {0} GiB of {1} GiB; free disk: {2} GiB; Docker memory: {3} GiB; running containers: {4}" -f $result.free_physical_gib, $result.total_physical_gib, $result.kit_drive_free_gib, $(if ($result.docker) { $result.docker.mem_total_gib } else { "n/a" }), $running)
if ($result.kit_folder_under_onedrive) { Write-Host "WARNING: the kit folder looks like it is under OneDrive. Move it (e.g. C:\anima-0043) before putting the records there." }
Write-Host ("Saved: out\windows\" + (Split-Path -Leaf $file))
