# Record the Windows-side state (numbers and limited keys only). Usage: ... -File .\windows\record.ps1 -Stage <name>
param([string]$Stage = "check")
. "$PSScriptRoot\lib.ps1"
$null = Get-WinState -Stage $Stage
Write-Host "Saved under out\windows"
exit 0
