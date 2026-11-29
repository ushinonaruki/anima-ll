# The single entry point for each step: checks the Windows side, runs "docker compose run --rm <step>", stops on failure.
# Usage (in the kit folder): powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\run.ps1 -Step <step>
param([Parameter(Mandatory = $true)]
      [ValidateSet("check-env", "checkout", "import", "preflight", "capacity", "export-check", "analyze", "recheck", "export-final")]
      [string]$Step)
. "$PSScriptRoot\lib.ps1"
Set-Location $script:Kit
Assert-NoEnvOverride
$envv = Read-DotEnv
$prep = @("check-env", "checkout", "import", "preflight", "capacity", "export-check")
if ($Step -in $prep -and -not [string]::IsNullOrEmpty($envv["EXECUTION_GO"])) { Fail "EXECUTION_GO must stay empty before ChatGPT's explicit GO" }
if (-not ($envv["BASE_IMAGE"] -match '^python:3\.13\.18-slim-trixie@sha256:[0-9a-f]{64}$')) { Fail ".env has no BASE_IMAGE (run windows\build.ps1)" }
if (-not ($envv["KIT_IMAGE_ID"] -match '^sha256:[0-9a-f]{64}$')) { Fail ".env has no KIT_IMAGE_ID (run windows\build.ps1)" }
$actual = ((Invoke-Native { docker image inspect anima-0043-local:py3.13.18 --format "{{.Id}}" } "docker image inspect") | Out-String).Trim()
if ($actual -ne $envv["KIT_IMAGE_ID"]) { Fail "the kit image differs from KIT_IMAGE_ID in .env (rebuild with windows\build.ps1)" }
$state = Get-WinState -Stage ("before-" + $Step)
if ($state.docker_context -ne "desktop-linux" -or $state.docker.os -ne "Docker Desktop") { Fail ("Docker is not the local Docker Desktop Linux engine (context " + $state.docker_context + ")") }
$th = $script:Expected.thresholds
if ($Step -in @("capacity", "analyze", "recheck")) {
    if ($state.running_containers -ne 0) { Fail "other containers are running; stop them first" }
    if ($state.docker.mem_total_gib -lt $th.effective_ram_gib_min) { Fail ("Docker memory is below " + $th.effective_ram_gib_min + " GiB (check .wslconfig)") }
    if ($Step -eq "capacity") { $need = $th.windows_free_gib_min_capacity } else { $need = (Get-LatestPassingSummary $envv).required_available_gib }
    if ($state.free_physical_gib -lt $need) { Fail ("Windows free memory is below " + $need + " GiB; close other apps (or restart WSL) and retry") }
}
if ($Step -in @("analyze", "recheck") -and -not ($envv["EXECUTION_GO"] -match '^[0-9]{6,}$')) { Fail "EXECUTION_GO is not set in .env (only after ChatGPT's explicit GO)" }
Write-Host ("Running: docker compose run --rm " + $Step)
$old = $ErrorActionPreference; $ErrorActionPreference = "Continue"
try { docker compose run --rm $Step; $code = $LASTEXITCODE } finally { $ErrorActionPreference = $old }
$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
Set-Content -Encoding ASCII -Path (Join-Path $script:Kit ("out\windows\" + $Step + "_" + $stamp + ".exit")) -Value $code
if ($code -ne 0) { Write-Host ("NG: step " + $Step + " ended with exit code " + $code + ". Stop here; Claude reads the out folder."); exit $code }
Write-Host ("OK: step " + $Step + " finished.")
exit 0
