# Pull the Python 3.13.18 base image, pin its digest in .env, build the kit image, write its ID to .env, record both.
. "$PSScriptRoot\lib.ps1"
Set-Location $script:Kit
Assert-NoEnvOverride
$base = "python:3.13.18-slim-trixie"
$old = $ErrorActionPreference; $ErrorActionPreference = "Continue"
try { docker pull $base; $code = $LASTEXITCODE } finally { $ErrorActionPreference = $old }
if ($code -ne 0) { Fail "docker pull failed" }
$digest = ((Invoke-Native { docker image inspect $base --format "{{index .RepoDigests 0}}" } "docker image inspect") | Out-String).Trim()
if ($digest -notmatch '^python@sha256:[0-9a-f]{64}$') { Fail ("unexpected digest: " + $digest) }
$pinned = $digest -replace '^python@', "python:3.13.18-slim-trixie@"
$go = (Read-DotEnv)["EXECUTION_GO"]; if ($null -eq $go) { $go = "" }
$envFile = Join-Path $script:Kit ".env"
[System.IO.File]::WriteAllLines($envFile, [string[]]@("BASE_IMAGE=$pinned", "KIT_IMAGE_ID=", "EXECUTION_GO=$go"))
$old = $ErrorActionPreference; $ErrorActionPreference = "Continue"
try { docker compose build; $code = $LASTEXITCODE } finally { $ErrorActionPreference = $old }
if ($code -ne 0) { Fail "docker compose build failed" }
$id = ((Invoke-Native { docker image inspect anima-0043-local:py3.13.18 --format "{{.Id}}" } "docker image inspect") | Out-String).Trim()
if ($id -notmatch '^sha256:[0-9a-f]{64}$') { Fail ("unexpected image id: " + $id) }
[System.IO.File]::WriteAllLines($envFile, [string[]]@("BASE_IMAGE=$pinned", "KIT_IMAGE_ID=$id", "EXECUTION_GO=$go"))
$outDir = Join-Path $script:Kit "out\docker"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$lines = @("base_image=$pinned", "kit_image_id=$id",
           ("docker_version=" + ((Invoke-Native { docker version --format "{{.Server.Version}}" } "docker version") | Out-String).Trim()),
           ("compose_version=" + ((Invoke-Native { docker compose version --short } "docker compose version") | Out-String).Trim()))
[System.IO.File]::WriteAllLines((Join-Path $outDir ("images_" + $stamp + ".txt")), [string[]]$lines)
$lines | ForEach-Object { Write-Host $_ }
Write-Host "OK: built; .env now pins BASE_IMAGE and KIT_IMAGE_ID"
exit 0
