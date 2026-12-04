# Démonstration DRSIR avec Docker Desktop, pour Windows PowerShell 5.1 et PowerShell 7
# (Linux et macOS : scripts/docker-demo.sh). Voir DEPLOIEMENT.md.
#
#     powershell -ExecutionPolicy Bypass -File scripts\docker-demo.ps1 sim             # construire + démarrer
#     powershell -ExecutionPolicy Bypass -File scripts\docker-demo.ps1 sim -NoBuild    # images déjà chargées (docker load)
#     powershell -ExecutionPolicy Bypass -File scripts\docker-demo.ps1 logs            # suivre les journaux
#     powershell -ExecutionPolicy Bypass -File scripts\docker-demo.ps1 stop            # arrêter et supprimer les conteneurs
#
# 'mininet' demande un noyau Linux avec le module openvswitch : sous Windows, utiliser une VM Linux.
# Réglages : TOPO, ALGO, TM, DASHBOARD_PORT dans l'environnement ou dans .env (voir .env.example).
#
# Compatible Windows PowerShell 5.1 : pas de &&, ||, ??, ?: ni de -Parallel. Fichier en UTF-8 avec BOM
# (sans BOM, PowerShell 5.1 lit les accents en Windows-1252).
param(
    [Parameter(Position = 0)]
    [ValidateSet("sim", "mininet", "logs", "stop")]
    [string]$Mode = "sim",
    [switch]$NoBuild
)
# Continue : sous PowerShell 5.1, "Stop" transforme toute ligne écrite par docker sur stderr (progression)
# en erreur bloquante ; les codes de sortie sont vérifiés explicitement.
$ErrorActionPreference = "Continue"
Set-Location (Split-Path -Parent $PSScriptRoot)

function Invoke-Compose {
    & docker compose --profile sim --profile mininet @args
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "docker introuvable : installer Docker Desktop avec le moteur WSL2 (DEPLOIEMENT.md)"
    exit 1
}
& docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "le moteur Docker ne répond pas : lancer Docker Desktop et attendre « Engine running »"
    exit 1
}

switch ($Mode) {
    "stop" { Invoke-Compose down; exit $LASTEXITCODE }
    "logs" { Invoke-Compose logs -f; exit $LASTEXITCODE }
    "sim" { $Service = "drsir-app" }
    "mininet" {
        $Service = "drsir-mininet"
        Write-Warning ("le profil mininet demande le module noyau openvswitch, en général absent de Docker " +
            "Desktop / WSL2. En cas d'échec : OVS_DATAPATH=user dans .env (repli non validé) ou une VM Linux.")
    }
}

$Port = $env:DASHBOARD_PORT
if (-not $Port -and (Test-Path .env)) {
    $line = Select-String -Path .env -Pattern '^DASHBOARD_PORT=(.+)$' | Select-Object -Last 1
    if ($line) { $Port = $line.Matches[0].Groups[1].Value.Trim() }
}
if (-not $Port) { $Port = "8050" }

Invoke-Compose down --remove-orphans *> $null
if ($NoBuild) {
    Write-Host "== démarrage ($Mode) avec les images déjà présentes (docker load)"
    & docker compose --profile $Mode up -d --no-build
} else {
    Write-Host "== construction + démarrage ($Mode) ; la première fois : ~1,5 Go téléchargés, quelques minutes"
    & docker compose --profile $Mode up -d --build
}
if ($LASTEXITCODE -ne 0) {
    Write-Host "échec de docker compose up (code $LASTEXITCODE)"
    exit 1
}

Write-Host "== attente du tableau de bord"
$state = ""
for ($i = 0; $i -lt 120; $i++) {
    $state = & docker inspect --format '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' $Service 2>$null
    if ($LASTEXITCODE -ne 0) { $state = "missing" }
    $state = ("" + $state).Trim()
    if ($state -eq "running healthy") { break }
    if (-not $state.StartsWith("running")) {
        Write-Host "le conteneur $Service est dans l'état « $state » ; derniers journaux :"
        & docker logs --tail 40 $Service
        exit 1
    }
    Start-Sleep -Seconds 2
}
if ($state -ne "running healthy") {
    Write-Host "le tableau de bord n'est pas prêt ; voir : scripts\docker-demo.ps1 logs"
    exit 1
}
Write-Host ""
Write-Host "Tableau de bord : http://127.0.0.1:$Port"
Write-Host "Journaux        : scripts\docker-demo.ps1 logs"
Write-Host "Arrêt           : scripts\docker-demo.ps1 stop"
