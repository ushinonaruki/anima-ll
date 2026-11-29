# Put %UserProfile%\.wslconfig back to what it was before set-wslconfig.ps1, then restart WSL/Docker Desktop yourself.
$ErrorActionPreference = "Stop"
$path = Join-Path $env:USERPROFILE ".wslconfig"
$backup = "$path.before-0043"
$none = "$path.before-0043-none"
if (Test-Path $backup) { Copy-Item $backup $path -Force; Remove-Item $backup; Write-Host "Restored the original .wslconfig" }
elseif (Test-Path $none) { if (Test-Path $path) { Remove-Item $path }; Remove-Item $none; Write-Host "Removed the .wslconfig added for 0043 (there was none before)" }
else { Write-Host "No backup found; nothing was changed" }
Write-Host "Next: quit Docker Desktop, run 'wsl --shutdown', wait about 10 seconds, then start Docker Desktop."
