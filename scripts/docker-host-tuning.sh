#!/usr/bin/env bash
# Apply on the HOST the kernel limits that native Mininet sets itself (mininet.util.fixLimits) and that the
# drsir-mininet container cannot set from its own network namespace. Needed only for measurement parity
# with the native install under heavy load (udpgen socket buffers, veth backlog). Lost at reboot.
#
#     sudo bash scripts/docker-host-tuning.sh
#
# Only raises values (never lowers them), exactly like Mininet does.
set -euo pipefail
if [[ $EUID -ne 0 ]]; then
  echo "run with sudo: sudo bash $0" >&2
  exit 1
fi
raise() {  # raise <key> <value>
  local cur
  cur=$(sysctl -n "$1")
  if (( cur < $2 )); then
    sysctl -qw "$1=$2"
    echo "$1: $cur -> $2"
  else
    echo "$1: $cur (unchanged)"
  fi
}
raise net.core.wmem_max 16777216
raise net.core.rmem_max 16777216
raise net.core.netdev_max_backlog 5000
raise kernel.pty.max 20000
