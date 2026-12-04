# DRSIR demo with Docker Desktop, for Windows PowerShell (Linux/macOS: scripts/docker-demo.sh).
# See DEPLOIEMENT.md.
#
#     powershell -ExecutionPolicy Bypass -File scripts\docker-demo.ps1 sim     # build + start, print the URL
#     powershell -ExecutionPolicy Bypass -File scripts\docker-demo.ps1 logs    # follow the logs
#     powershell -ExecutionPolicy Bypass -File scripts\docker-demo.ps1 stop    # stop and remove the containers
#
# 'mininet' needs a Linux kernel with the openvswitch module: on Windows use a Linux VM (DEPLOIEMENT.md).
# Settings: TOPO, ALGO, TM, DASHBOARD_PORT from the environment or .env (see .env.example).
param(
    [Parameter(Position = 0)]
    [ValidateSet("sim", "mininet", "logs", "stop")]
    [string]$Mode = "sim"
)
# Continue: under Windows PowerShell 5.1, "Stop" turns any stderr line of docker (progress output)
# into a terminating error; exit codes are checked explicitly instead.
$ErrorActionPreference = "Continue"
Set-Location (Split-Path -Parent $PSScriptRoot)

function Invoke-Compose {
    & docker compose --profile sim --profile mininet @args
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error "docker not found: install Docker Desktop with the WSL2 backend (DEPLOIEMENT.md)"
    exit 1
}
& docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Error "the Docker daemon is not reachable: start Docker Desktop and wait until it is running"
    exit 1
}

switch ($Mode) {
    "stop" { Invoke-Compose down; exit $LASTEXITCODE }
    "logs" { Invoke-Compose logs -f; exit $LASTEXITCODE }
    "sim" { $Service = "drsir-app" }
    "mininet" {
        $Service = "drsir-mininet"
        Write-Warning ("the mininet profile needs the openvswitch kernel module, usually missing in Docker " +
            "Desktop / WSL2. If it fails, set OVS_DATAPATH=user in .env (unvalidated fallback) or use a Linux VM.")
    }
}

$Port = $env:DASHBOARD_PORT
if (-not $Port -and (Test-Path .env)) {
    $line = Select-String -Path .env -Pattern '^DASHBOARD_PORT=(.+)$' | Select-Object -Last 1
    if ($line) { $Port = $line.Matches[0].Groups[1].Value.Trim() }
}
if (-not $Port) { $Port = "8050" }

Invoke-Compose down --remove-orphans *> $null
Write-Host "== build + start ($Mode); the first build downloads ~1-2 GB and takes a few minutes"
& docker compose --profile $Mode up -d --build
if ($LASTEXITCODE -ne 0) { Write-Error "docker compose up failed"; exit 1 }

Write-Host "== waiting for the dashboard"
$state = ""
for ($i = 0; $i -lt 120; $i++) {
    $state = (& docker inspect --format '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' $Service 2>$null)
    if ($LASTEXITCODE -ne 0) { $state = "missing" }
    $state = "$state".Trim()
    if ($state -eq "running healthy") { break }
    if (-not $state.StartsWith("running")) {
        Write-Host "container $Service is $state; last logs:"
        & docker logs --tail 40 $Service
        exit 1
    }
    Start-Sleep -Seconds 2
}
if ($state -ne "running healthy") {
    Write-Error "the dashboard did not become ready; see: scripts\docker-demo.ps1 logs"
    exit 1
}
Write-Host ""
Write-Host "Tableau de bord : http://127.0.0.1:$Port"
Write-Host "Journaux        : scripts\docker-demo.ps1 logs"
Write-Host "Arret           : scripts\docker-demo.ps1 stop"
