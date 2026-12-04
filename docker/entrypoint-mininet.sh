#!/usr/bin/env bash
# drsir-mininet entry point (runs as root in a privileged container, Linux host only):
#   1. start ovsdb-server + ovs-vswitchd inside the container (its own network namespace)
#   2. mn -c, then the data-plane daemon (Mininet + traffic, system python3) in the background
#   3. the stack in the foreground: python -m drsir.launcher run --backend mininet
#      (or, if the first argument is not an option, that command instead, e.g.
#       docker compose run --rm drsir-mininet /app/.venv/bin/python -m drsir.experiments.validate_mininet)
# On SIGTERM (docker compose down / stop): stop the stack, the daemon (which stops Mininet), mn -c, OVS.
#
# OVS_DATAPATH=kernel (default) uses the host's openvswitch kernel module (all our results).
# OVS_DATAPATH=user runs OVS in userspace (bridges datapath_type=netdev, Mininet datapath=user), for hosts
# without that module (e.g. Docker Desktop / WSL2). UNVALIDATED: never present results from this mode as ours.
set -uo pipefail
cd /app
export PYTHONPATH=/app
DATAPATH="${OVS_DATAPATH:-kernel}"
case "$DATAPATH" in
  kernel|user) ;;
  *) echo "OVS_DATAPATH must be kernel or user, got '$DATAPATH'" >&2; exit 2 ;;
esac
export DRSIR_OVS_DATAPATH="$DATAPATH"
log() { echo "[entrypoint] $*"; }

# Docker's default open-file limit can be ~2^31: `mnexec -c` closes every descriptor up to it before
# starting each Mininet node, which then takes minutes. Use the limit of the native install instead.
NOFILE="${NOFILE:-524288}"
if [[ "$(ulimit -n)" == unlimited || "$(ulimit -n)" -gt "$NOFILE" ]]; then
  ulimit -n "$NOFILE"
fi

if [[ "$DATAPATH" == kernel ]]; then
  modprobe openvswitch 2>/dev/null || true
  if [[ ! -d /sys/module/openvswitch ]]; then
    log "the host kernel has no 'openvswitch' module (Docker Desktop / WSL2?)."
    log "load it on the host (sudo modprobe openvswitch), or set OVS_DATAPATH=user (unvalidated fallback)."
    exit 1
  fi
fi

# ---- Open vSwitch daemons (container-local database and sockets)
mkdir -p /var/run/openvswitch /var/log/openvswitch /etc/openvswitch
DB=/etc/openvswitch/conf.db
[[ -f "$DB" ]] || ovsdb-tool create "$DB" /usr/share/openvswitch/vswitch.ovsschema
ovsdb-server "$DB" --remote=punix:/var/run/openvswitch/db.sock \
  --remote=db:Open_vSwitch,Open_vSwitch,manager_options \
  --pidfile --detach --log-file=/var/log/openvswitch/ovsdb-server.log
ovs-vsctl --no-wait init
ovs-vswitchd --pidfile --detach --log-file=/var/log/openvswitch/ovs-vswitchd.log
log "$(ovs-vsctl --version | head -1), datapath=$DATAPATH"

mn -c >/dev/null 2>&1 || true

# Natively, Mininet raises these host-wide limits (mininet.util.fixLimits). Inside a container's network
# namespace it cannot (read-only or absent), so they keep the host's values: udpgen asks for 4 MB send and
# 8 MB receive socket buffers. scripts/docker-host-tuning.sh (root, on the host) applies Mininet's values.
WMEM=$(cat /proc/sys/net/core/wmem_max 2>/dev/null || echo 0)
RMEM=$(cat /proc/sys/net/core/rmem_max 2>/dev/null || echo 0)
if (( WMEM < 16777216 || RMEM < 16777216 )); then
  log "WARNING: net.core.wmem_max=$WMEM rmem_max=$RMEM (native Mininet sets 16777216, and netdev_max_backlog=5000)."
  log "         Not identical to the native install under heavy load; run on the host: sudo bash scripts/docker-host-tuning.sh"
fi

# ---- data-plane daemon (root, system python3 + apt Mininet), listens on 127.0.0.1:8051 in the container
/usr/bin/python3 -m drsir.topology.dataplane_daemon 2>&1 | sed -u 's/^/[dataplane-daemon] /' &
for _ in $(seq 1 100); do
  [[ -s runs/.dataplane/token ]] && (exec 3<>/dev/tcp/127.0.0.1/8051) 2>/dev/null && break
  sleep 0.2
done

cleanup() {
  log "stopping"
  pkill -TERM -f "drsir.topology.dataplane_daemon" 2>/dev/null
  for _ in $(seq 1 100); do pgrep -f "drsir.topology.dataplane_daemon" >/dev/null || break; sleep 0.2; done
  mn -c >/dev/null 2>&1 || true
  ovs-appctl -t ovs-vswitchd exit 2>/dev/null || true
  ovs-appctl -t ovsdb-server exit 2>/dev/null || true
  log "stopped"
}

TM_ARGS=()
SHOWN_TM=none
if [[ "${TOPO}" != "debug8" && -n "${TM:-}" ]]; then
  TM_ARGS=(--tm "${TM}")
  SHOWN_TM="${TM}"
fi
if [[ $# -gt 0 && "$1" != -* ]]; then
  log "running: $*"
  "$@" &
else
  log "DRSIR (MININET) topology=${TOPO} algorithm=${ALGO} tm=${SHOWN_TM}"
  log "dashboard: http://127.0.0.1:8050 (published on the host's 127.0.0.1 only)"
  /app/.venv/bin/python -m drsir.launcher run --backend mininet --topology "${TOPO}" --algorithm "${ALGO}" \
    "${TM_ARGS[@]}" --dashboard --set dashboard.host=0.0.0.0 "$@" &
fi
LAUNCHER=$!
trap 'kill -TERM "$LAUNCHER" 2>/dev/null' TERM INT
rc=0
while kill -0 "$LAUNCHER" 2>/dev/null; do
  wait "$LAUNCHER"; rc=$?
done
trap - TERM INT
cleanup
exit "$rc"
