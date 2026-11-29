# Back up %UserProfile%\.wslconfig (only when no earlier backup mark exists), then set memory=24GB and swap=8GB in its single [wsl2] section (other lines are kept).
# Stops without changing anything if the file is ambiguous (several [wsl2] sections or repeated keys) or disk space is short.
# Takes effect only after: quit Docker Desktop, run "wsl --shutdown", start Docker Desktop again.
param([string]$Memory = "24GB", [string]$Swap = "8GB")
. "$PSScriptRoot\lib.ps1"
$path = Join-Path $env:USERPROFILE ".wslconfig"
$backup = "$path.before-0043"
$none = "$path.before-0043-none"
$outDir = Join-Path $script:Kit "out\windows"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$sum = Get-WslConfigSummary
if ($sum.wsl2_sections -gt 1) { Fail ".wslconfig has more than one [wsl2] section; fix it by hand first" }
foreach ($k in @("memory", "swap")) { if (@($sum[$k]).Count -gt 1) { Fail (".wslconfig repeats " + $k + " in [wsl2]; fix it by hand first") } }
$tempFree = [math]::Round((Get-Item $env:TEMP).PSDrive.Free / 1GB, 2)
if ($tempFree -lt 13) { Fail ("free disk on the TEMP drive is " + $tempFree + " GB; need at least 13 GB (8 GB swap file + margin)") }
if ((Test-Path $backup) -or (Test-Path $none)) {
    Fail "a backup mark from an earlier run exists (.wslconfig.before-0043 or -none); nothing was changed. Ask Claude to check it first"
}
if (Test-Path $path) {
    Copy-Item $path $backup
    $h1 = (Get-FileHash $path -Algorithm SHA256).Hash; $h2 = (Get-FileHash $backup -Algorithm SHA256).Hash
    if ($h1 -ne $h2) { Fail "the backup copy differs from .wslconfig" }
    Set-Content -Encoding ASCII -Path (Join-Path $outDir "wslconfig_backup_sha256.txt") -Value $h1
    Write-Host "Backed up the existing .wslconfig to .wslconfig.before-0043"
} else {
    New-Item -ItemType File -Path $none | Out-Null
    Set-Content -Encoding ASCII -Path (Join-Path $outDir "wslconfig_backup_sha256.txt") -Value "none"
    Write-Host "There was no .wslconfig (recorded, so restore will remove the new one)"
}
$lines = @(); if (Test-Path $path) { $lines = @(Get-Content $path) }
$out = New-Object System.Collections.Generic.List[string]
$inWsl2 = $false; $hasWsl2 = $false
foreach ($l in $lines) {
    $t = $l.Trim()
    if ($t -match '^\[(.+)\]$') {
        $inWsl2 = ($Matches[1].Trim().ToLower() -eq 'wsl2'); $out.Add($l)
        if ($inWsl2) { $out.Add("memory=$Memory"); $out.Add("swap=$Swap"); $hasWsl2 = $true }
        continue
    }
    if ($inWsl2 -and $t -match '^(memory|swap)\s*=') { continue }
    $out.Add($l)
}
if (-not $hasWsl2) { if ($out.Count -gt 0) { $out.Add("") }; $out.Add("[wsl2]"); $out.Add("memory=$Memory"); $out.Add("swap=$Swap") }
[System.IO.File]::WriteAllLines($path, $out)
$check = Get-WslConfigSummary
if ($check.wsl2_sections -ne 1 -or @($check.memory).Count -ne 1 -or $check.memory[0] -ne $Memory -or @($check.swap).Count -ne 1 -or $check.swap[0] -ne $Swap) {
    if (Test-Path $backup) { Copy-Item $backup $path -Force } elseif (Test-Path $none) { Remove-Item $path }
    Fail "the written .wslconfig did not read back as expected; the original was put back"
}
Write-Host ("Set memory=" + $Memory + " and swap=" + $Swap + " in [wsl2].")
Write-Host "Next: quit Docker Desktop, run 'wsl --shutdown', wait about 10 seconds, then start Docker Desktop."
exit 0
