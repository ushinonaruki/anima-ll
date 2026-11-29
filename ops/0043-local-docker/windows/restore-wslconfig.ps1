# Put %UserProfile%\.wslconfig back to what it was before set-wslconfig.ps1, check it, then restart WSL/Docker Desktop yourself.
. "$PSScriptRoot\lib.ps1"
$path = Join-Path $env:USERPROFILE ".wslconfig"
$backup = "$path.before-0043"
$none = "$path.before-0043-none"
$recorded = Join-Path $script:Kit "out\windows\wslconfig_backup_sha256.txt"
if (Test-Path $backup) {
    Copy-Item $backup $path -Force
    $h = (Get-FileHash $path -Algorithm SHA256).Hash
    if ((Test-Path $recorded) -and ((Get-Content $recorded).Trim() -ne $h)) { Fail "the restored .wslconfig differs from the recorded original; the backup is kept" }
    Remove-Item $backup
    Write-Host "Restored the original .wslconfig (SHA-256 matches the record)"
} elseif (Test-Path $none) {
    if (Test-Path $path) { Remove-Item $path }
    if (Test-Path $path) { Fail "could not remove the .wslconfig added for 0043" }
    Remove-Item $none
    Write-Host "Removed the .wslconfig added for 0043 (there was none before)"
} else { Fail "no backup was found; nothing was changed" }
Write-Host "Next: quit Docker Desktop, run 'wsl --shutdown', wait about 10 seconds, then start Docker Desktop."
exit 0
