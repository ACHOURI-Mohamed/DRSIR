#!/usr/bin/env bash
# DRSIR - privileged system install (Phase 0 deliverable).
#
# Run with:   sudo bash scripts/install_system.sh
#
# Why root is needed:
#   * apt-get installs Mininet and Open vSwitch system packages.
#   * The Open vSwitch daemons (ovsdb-server, ovs-vswitchd) run as a system service.
#   * The openvswitch kernel module must be loaded for the kernel datapath.
#   * `mn --test build` creates network namespaces and veth pairs (root only).
#
# What it does NOT do: touch the system Python, install pip packages system-wide,
# or change any network configuration outside of Mininet's own test build.
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "This script must be run as root: sudo bash $0" >&2
  exit 1
fi

echo "== [1/5] apt packages"
apt-get update
# mininet       : data plane emulator (uses system python3)
# openvswitch-switch : OVS daemons + ovs-vsctl/ovs-ofctl
# net-tools     : ifconfig, still called by parts of Mininet 2.3
# iperf3        : traffic generator (already present, listed for completeness)
# ethtool       : used to disable offloads on veth when validating throughput
DEBIAN_FRONTEND=noninteractive apt-get install -y \
  mininet openvswitch-switch net-tools iperf3 ethtool

echo "== [2/5] openvswitch kernel module + service"
modprobe openvswitch
systemctl enable --now openvswitch-switch
sleep 1
ovs-vsctl --version | head -1
ovs-vsctl show >/dev/null && echo "ovsdb reachable: OK"

echo "== [3/5] Mininet python module (system python)"
python3 -c "import mininet.net, mininet.node; from mininet.net import VERSION; print('mininet', VERSION)"
mn --version

echo "== [4/5] Mininet smoke test (build + tear down, no controller needed)"
mn -c >/dev/null 2>&1 || true
mn --switch ovsk,protocols=OpenFlow13 --controller none --test build
mn -c >/dev/null 2>&1 || true

echo "== [5/5] summary"
echo "kernel     : $(uname -r)"
echo "python3    : $(python3 --version)"
echo "ovs        : $(ovs-vsctl --version | head -1)"
echo "mininet    : $(mn --version)"
echo "iperf3     : $(iperf3 --version | head -1)"
echo "System install finished OK."
