# Shared helpers for the 0043 kit (Windows PowerShell 5.1 compatible, ASCII only). Dot-source: . "$PSScriptRoot\lib.ps1"
$ErrorActionPreference = "Stop"
$script:Kit = Split-Path -Parent $PSScriptRoot
$script:Expected = Get-Content -Raw -Encoding UTF8 -Path (Join-Path $script:Kit "kit\expected.json") | ConvertFrom-Json

function Fail([string]$Message) {
    Write-Host ("NG: " + $Message)
    exit 1
}

function Invoke-Native([scriptblock]$Block, [string]$What) {
    # Run a native command; stderr is discarded (PS 5.1 would turn it into errors); a non-zero exit code stops the script.
    $old = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try { $out = & $Block 2>$null; $code = $LASTEXITCODE } finally { $ErrorActionPreference = $old }
    if ($code -ne 0) { Fail ("$What failed (exit $code)") }
    return $out
}

function Read-DotEnv {
    $path = Join-Path $script:Kit ".env"
    $values = @{}
    if (Test-Path $path) {
        foreach ($line in Get-Content $path) {
            if ($line -match '^\s*([A-Z_]+)=(.*)$') { $values[$Matches[1]] = $Matches[2].Trim() }
        }
    }
    return $values
}

function Get-WslConfigSummary {
    # Only section names and the values of memory / swap / processors (no paths such as swapFile).
    $path = Join-Path $env:USERPROFILE ".wslconfig"
    $r = [ordered]@{ exists = (Test-Path $path); wsl2_sections = 0; memory = @(); swap = @(); processors = @() }
    if (-not $r.exists) { return $r }
    $section = ""
    foreach ($line in Get-Content $path) {
        $t = $line.Trim()
        if ($t -match '^\[(.+)\]$') { $section = $Matches[1].Trim().ToLower(); if ($section -eq "wsl2") { $r.wsl2_sections++ }; continue }
        if ($section -eq "wsl2" -and $t -match '^(memory|swap|processors)\s*=\s*([0-9]+(\.[0-9]+)?\s*(KB|MB|GB|TB)?)\s*$') {
            $r[$Matches[1].ToLower()] += $Matches[2]
        } elseif ($section -eq "wsl2" -and $t -match '^(memory|swap|processors)\s*=') {
            $r[$Matches[1].ToLower()] += "(unparsed)"
        }
    }
    return $r
}

function Get-EnvOverrides {
    # Shell variables of these names would override .env for docker compose; they must not be set.
    $r = [ordered]@{}
    foreach ($n in @("BASE_IMAGE", "KIT_IMAGE_ID", "EXECUTION_GO")) {
        $r[$n] = -not [string]::IsNullOrEmpty([Environment]::GetEnvironmentVariable($n))
    }
    return $r
}

function Assert-NoEnvOverride {
    $o = Get-EnvOverrides
    foreach ($k in $o.Keys) { if ($o[$k]) { Fail ("the environment variable " + $k + " is set and would override .env; remove it first") } }
}

function Get-WinState([string]$Stage) {
    # Numbers and limited keys only; written to out\windows\windows_<stage>_<utc>.json. Stops if Docker cannot be read.
    $os = Get-CimInstance Win32_OperatingSystem
    $cs = Get-CimInstance Win32_ComputerSystem
    $drive = (Get-Item $script:Kit).PSDrive
    $tempDrive = (Get-Item $env:TEMP).PSDrive
    $pf = @(Get-CimInstance Win32_PageFileUsage | ForEach-Object { [ordered]@{ allocated_mib = $_.AllocatedBaseSize; current_mib = $_.CurrentUsage; peak_mib = $_.PeakUsage } })
    $info = (Invoke-Native { docker info --format "{{json .}}" } "docker info") | Out-String | ConvertFrom-Json
    $running = @(Invoke-Native { docker ps -q } "docker ps") | Where-Object { $_ -and $_.Trim() }
    $context = ((Invoke-Native { docker context show } "docker context show") | Out-String).Trim()
    $state = [ordered]@{
        stage = $Stage
        at_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
        windows = [ordered]@{ caption = $os.Caption; version = $os.Version; build = $os.BuildNumber }
        total_physical_gib = [math]::Round($cs.TotalPhysicalMemory / 1GB, 2)
        free_physical_gib = [math]::Round($os.FreePhysicalMemory * 1KB / 1GB, 2)
        pagefile = $pf
        kit_drive_free_gib = [math]::Round($drive.Free / 1GB, 2)
        temp_drive_free_gib = [math]::Round($tempDrive.Free / 1GB, 2)
        kit_folder_under_onedrive = ($script:Kit -match 'OneDrive')
        wslconfig = Get-WslConfigSummary
        docker = [ordered]@{ server_version = $info.ServerVersion; os = $info.OperatingSystem; kernel = $info.KernelVersion;
                             cgroup_version = $info.CgroupVersion; ncpu = $info.NCPU; mem_total_gib = [math]::Round($info.MemTotal / 1GB, 2);
                             swap_limit = $info.SwapLimit }
        running_containers = @($running).Count
        docker_context = $context
        env_overrides = Get-EnvOverrides
    }
    $outDir = Join-Path $script:Kit "out\windows"
    New-Item -ItemType Directory -Force -Path $outDir | Out-Null
    $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
    $state | ConvertTo-Json -Depth 6 | Set-Content -Encoding UTF8 -Path (Join-Path $outDir ("windows_" + $Stage + "_" + $stamp + ".json"))
    Write-Host ("Windows free memory {0} GiB of {1} GiB; Docker memory {2} GiB; running containers {3}; free disk {4} GiB" -f `
        $state.free_physical_gib, $state.total_physical_gib, $state.docker.mem_total_gib, $state.running_containers, $state.kit_drive_free_gib)
    if ($state.kit_folder_under_onedrive) { Fail "the kit folder looks like it is under OneDrive" }
    return $state
}

function Get-LatestPassingSummary([hashtable]$DotEnv) {
    $best = $null
    foreach ($f in Get-ChildItem -Path (Join-Path $script:Kit "out\capacity") -Filter "capacity_summary.json" -Recurse -ErrorAction SilentlyContinue) {
        # The summary is UTF-8 without BOM (Japanese keys); Windows PowerShell 5.1 would read it as ANSI without -Encoding UTF8
        $s = Get-Content -Raw -Encoding UTF8 -Path $f.FullName | ConvertFrom-Json
        if ($s.passed -eq $true -and $s.identity.kit_image_id -eq $DotEnv["KIT_IMAGE_ID"] -and $s.identity.base_image -eq $DotEnv["BASE_IMAGE"]) {
            if ($null -eq $best -or [string]$s.run_id -gt [string]$best.run_id) { $best = $s }
        }
    }
    if ($null -eq $best) { Fail "no passing capacity test for this image (run the capacity step first)" }
    return $best
}
