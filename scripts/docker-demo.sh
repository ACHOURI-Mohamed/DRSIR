#!/usr/bin/env bash
# DRSIR demo with Docker, for Linux and macOS (Windows: scripts/docker-demo.ps1). See DEPLOIEMENT.md.
#
#     bash scripts/docker-demo.sh sim          # build + start the simulated demo, print the dashboard URL
#     bash scripts/docker-demo.sh mininet      # full Mininet emulation (Linux host only, privileged)
#     bash scripts/docker-demo.sh sim --no-build   # images already loaded (docker load, offline install)
#     bash scripts/docker-demo.sh logs         # follow the logs
#     bash scripts/docker-demo.sh stop         # stop and remove the containers
#
# Settings: TOPO, ALGO, TM, DASHBOARD_PORT, OVS_DATAPATH from the environment or .env (see .env.example).
set -euo pipefail
cd "$(dirname "$0")/.."
MODE="${1:-sim}"
BUILD=(--build)
if [[ "${2:-}" == --no-build ]]; then
  BUILD=(--no-build)
fi
compose() { docker compose --profile sim --profile mininet "$@"; }

command -v docker >/dev/null || { echo "docker not found: install Docker (DEPLOIEMENT.md)" >&2; exit 1; }
docker info >/dev/null 2>&1 || { echo "the Docker daemon is not reachable (is Docker running?)" >&2; exit 1; }

case "$MODE" in
  stop)
    compose down
    exit 0 ;;
  logs)
    compose logs -f
    exit 0 ;;
  sim)
    SERVICE=drsir-app ;;
  mininet)
    SERVICE=drsir-mininet
    if [[ "$(uname -s)" != Linux ]]; then
      echo "the mininet profile needs a Linux host (use 'sim', or a Linux VM: DEPLOIEMENT.md)" >&2
      exit 1
    fi ;;
  *)
    echo "usage: $0 sim|mininet|logs|stop [--no-build]" >&2
    exit 2 ;;
esac

PORT="${DASHBOARD_PORT:-}"
if [[ -z "$PORT" && -f .env ]]; then
  PORT=$(sed -n 's/^DASHBOARD_PORT=//p' .env | tail -1)
fi
PORT="${PORT:-8050}"

compose down --remove-orphans >/dev/null 2>&1 || true
if [[ "${BUILD[0]}" == --build ]]; then
  echo "== build + start ($MODE); the first build downloads ~1.5 GB and takes a few minutes"
else
  echo "== start ($MODE) with the images already present (docker load)"
fi
docker compose --profile "$MODE" up -d "${BUILD[@]}"
echo "== waiting for the dashboard"
for _ in $(seq 1 120); do
  state=$(docker inspect --format '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' "$SERVICE" 2>/dev/null || echo "missing")
  case "$state" in
    "running healthy") break ;;
    running*) sleep 2 ;;
    *) echo "container $SERVICE is $state; last logs:" >&2; docker logs --tail 40 "$SERVICE" >&2; exit 1 ;;
  esac
done
if [[ "$state" != "running healthy" ]]; then
  echo "the dashboard did not become ready; see: bash $0 logs" >&2
  exit 1
fi
echo
echo "Tableau de bord : http://127.0.0.1:${PORT}"
echo "Journaux        : bash $0 logs"
echo "Arrêt           : bash $0 stop"
