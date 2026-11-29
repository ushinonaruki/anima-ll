# Put %UserProfile%\.wslconfig back to what it was before set-wslconfig.ps1, then restart WSL/Docker Desktop yourself.
# Stops without changing anything when the recorded SHA-256 is missing or the backup does not match it.
. "$PSScriptRoot\lib.ps1"
$path = Join-Path $env:USERPROFILE ".wslconfig"
$backup = "$path.before-0043"
$none = "$path.before-0043-none"
$recordFile = Join-Path $script:Kit "out\windows\wslconfig_backup_sha256.txt"
if (-not (Test-Path $recordFile)) { Fail "out\windows\wslconfig_backup_sha256.txt is missing; nothing was changed" }
$recorded = (Get-Content $recordFile | Select-Object -First 1).Trim()
if ((Test-Path $backup) -and (Test-Path $none)) { Fail "both backup marks exist; nothing was changed. Ask Claude to check it first" }
if (Test-Path $backup) {
    if ($recorded -notmatch '^[0-9A-F]{64}$') { Fail "the record does not hold a SHA-256 for the backup; nothing was changed" }
    if ((Get-FileHash $backup -Algorithm SHA256).Hash -ne $recorded) { Fail "the backup differs from the recorded SHA-256; nothing was changed" }
    Copy-Item $backup $path -Force
    if ((Get-FileHash $path -Algorithm SHA256).Hash -ne $recorded) { Fail "the restored .wslconfig differs from the record; the backup is kept" }
    Remove-Item $backup
    Write-Host "Restored the original .wslconfig (SHA-256 matches the record)"
} elseif (Test-Path $none) {
    if ($recorded -ne "none") { Fail "the record says a backup existed, but only the none mark is present; nothing was changed" }
    if (Test-Path $path) { Remove-Item $path }
    if (Test-Path $path) { Fail "could not remove the .wslconfig added for 0043" }
    Remove-Item $none
    Write-Host "Removed the .wslconfig added for 0043 (there was none before)"
} else { Fail "no backup mark was found; nothing was changed" }
Write-Host "Next: quit Docker Desktop, run 'wsl --shutdown', wait about 10 seconds, then start Docker Desktop."
exit 0
