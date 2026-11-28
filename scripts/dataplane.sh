#!/usr/bin/env bash
# Start the DRSIR data-plane daemon (Mininet + traffic + whitelisted local API).
#
#     sudo bash scripts/dataplane.sh          # leave it running in its own terminal; Ctrl-C stops it
#
# Why root: Mininet creates network namespaces, veth pairs, tc qdiscs and OVS bridges.
# The daemon listens on 127.0.0.1:8051 only and accepts a fixed list of actions
# (see drsir/topology/dataplane_daemon.py), authenticated by a token stored in
# runs/.dataplane/token (readable only by you).
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $EUID -ne 0 ]]; then
  echo "run with sudo: sudo bash $0" >&2
  exit 1
fi
mn -c >/dev/null 2>&1 || true            # leftovers from a previous crash
trap 'mn -c >/dev/null 2>&1 || true' EXIT
PYTHONPATH="$PWD" /usr/bin/python3 -m drsir.topology.dataplane_daemon
