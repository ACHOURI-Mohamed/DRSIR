#!/usr/bin/env bash
# drsir-app entry point: the simulated demo in the foreground (SIGTERM stops it cleanly).
# TOPO = geant23 | ba48 | debug8, ALGO = drsir | drsir_onehot | rsir | dijkstra_*, TM = TM-00..TM-23
# (debug8 has no traffic matrix: TM is ignored there). Extra arguments go to the launcher.
set -euo pipefail
cd /app
TM_ARGS=()
SHOWN_TM=none
if [[ "${TOPO}" != "debug8" && -n "${TM:-}" ]]; then
  TM_ARGS=(--tm "${TM}")
  SHOWN_TM="${TM}"
fi
echo "DRSIR (SIMULATED) topology=${TOPO} algorithm=${ALGO} tm=${SHOWN_TM}"
echo "dashboard: http://127.0.0.1:8050 (published on the host's 127.0.0.1 only)"
exec python -m drsir.launcher run --backend sim --topology "${TOPO}" --algorithm "${ALGO}" "${TM_ARGS[@]}" \
  --dashboard --set dashboard.host=0.0.0.0 "$@"
