# Pull the Python 3.13.18 base image, write its digest into .env, build the kit image, and record the image IDs.
$ErrorActionPreference = "Stop"
$kit = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $kit
$base = "python:3.13.18-slim-trixie"
docker pull $base
if ($LASTEXITCODE -ne 0) { throw "docker pull failed" }
$digest = (docker image inspect $base --format "{{index .RepoDigests 0}}").Trim()
if ($digest -notmatch '^python@sha256:[0-9a-f]{64}$') { throw "unexpected digest: $digest" }
$pinned = $digest -replace '^python@', "python:3.13.18-slim-trixie@"
$go = ""
$envFile = Join-Path $kit ".env"
if (Test-Path $envFile) { $old = Get-Content $envFile | Where-Object { $_ -match '^EXECUTION_GO=' }; if ($old) { $go = ($old -replace '^EXECUTION_GO=', '').Trim() } }
[System.IO.File]::WriteAllLines($envFile, @("BASE_IMAGE=$pinned", "EXECUTION_GO=$go"))
Write-Host "Wrote .env: BASE_IMAGE=$pinned"
docker compose build
if ($LASTEXITCODE -ne 0) { throw "docker compose build failed" }
$outDir = Join-Path $kit "out\docker"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$lines = @("base_image=$pinned",
           ("base_image_id=" + (docker image inspect $base --format "{{.Id}}").Trim()),
           ("kit_image_id=" + (docker image inspect anima-0043-local:py3.13.18 --format "{{.Id}}").Trim()),
           ("kit_image_created=" + (docker image inspect anima-0043-local:py3.13.18 --format "{{.Created}}").Trim()),
           ("docker_version=" + (docker version --format "{{.Server.Version}}").Trim()),
           ("compose_version=" + (docker compose version --short).Trim()))
[System.IO.File]::WriteAllLines((Join-Path $outDir ("images_" + $stamp + ".txt")), $lines)
$lines | ForEach-Object { Write-Host $_ }
