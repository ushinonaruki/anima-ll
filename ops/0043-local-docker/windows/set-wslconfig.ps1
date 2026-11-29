# Back up %UserProfile%\.wslconfig once, then set memory=24GB and swap=8GB in its [wsl2] section (other lines are kept).
# Takes effect only after: quit Docker Desktop, run "wsl --shutdown", start Docker Desktop again.
param([string]$Memory = "24GB", [string]$Swap = "8GB")
$ErrorActionPreference = "Stop"
$path = Join-Path $env:USERPROFILE ".wslconfig"
$backup = "$path.before-0043"
$none = "$path.before-0043-none"
if (-not (Test-Path $backup) -and -not (Test-Path $none)) {
    if (Test-Path $path) { Copy-Item $path $backup; Write-Host "Backed up the existing .wslconfig to .wslconfig.before-0043" }
    else { New-Item -ItemType File -Path $none | Out-Null; Write-Host "There was no .wslconfig (recorded, so restore will remove the new one)" }
}
$lines = @()
if (Test-Path $path) { $lines = @(Get-Content $path) }
$out = New-Object System.Collections.Generic.List[string]
$inWsl2 = $false; $hasWsl2 = $false
foreach ($l in $lines) {
    $t = $l.Trim()
    if ($t -match '^\[(.+)\]$') {
        $inWsl2 = ($Matches[1].Trim().ToLower() -eq 'wsl2')
        $out.Add($l)
        if ($inWsl2 -and -not $hasWsl2) { $out.Add("memory=$Memory"); $out.Add("swap=$Swap"); $hasWsl2 = $true }
        continue
    }
    if ($inWsl2 -and $t -match '^(memory|swap)\s*=') { continue }
    $out.Add($l)
}
if (-not $hasWsl2) {
    if ($out.Count -gt 0) { $out.Add("") }
    $out.Add("[wsl2]"); $out.Add("memory=$Memory"); $out.Add("swap=$Swap")
}
[System.IO.File]::WriteAllLines($path, $out)
Write-Host "Updated .wslconfig:"; Get-Content $path | ForEach-Object { Write-Host ("  " + $_) }
Write-Host "Next: quit Docker Desktop, run 'wsl --shutdown', wait about 10 seconds, then start Docker Desktop."
