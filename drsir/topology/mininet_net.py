"""Mininet builder for the Topology Module (runs as root, system python3, stdlib + mininet).

Conventions shared with every other module (drsir/topology/model.py):
  switch s<i>: dpid i, OpenFlow 1.3 only, fail-mode secure (never floods without controller)
  host h<i>:   10.0.0.i/24, MAC 00:00:00:00:00:<i>, on port 1 of s<i>, unshaped link
  inter-switch links: TCLink (HTB) at the configured capacity x scale, explicit port numbers
OVS datapath: kernel (default, every measurement) or user (DRSIR_OVS_DATAPATH=user, datapath_type=netdev):
the unvalidated Docker fallback for hosts without the openvswitch kernel module (DEPLOIEMENT.md).
ARP is static on every host, IPv6 is disabled on hosts and switch ports (no stray traffic).
"""
from __future__ import annotations

import os
import time
from typing import Any, Dict, Optional

from mininet.link import Link, TCLink
from mininet.log import setLogLevel
from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController

from drsir.topology.model import HOST_PORT, Topology


class MininetNetwork:
    def __init__(self, topo: Topology, scale: float = 1.0, controller_ip: str = "127.0.0.1",
                 controller_port: int = 6653, queue_pkts: Optional[int] = None, log_level: str = "warning"):
        self.topo = topo
        self.scale = scale
        self.queue_pkts = queue_pkts
        self.controller = (controller_ip, controller_port)
        self.net: Optional[Mininet] = None
        self.started_at: Optional[float] = None
        self.datapath = os.environ.get("DRSIR_OVS_DATAPATH", "kernel")
        if self.datapath not in ("kernel", "user"):
            raise ValueError("DRSIR_OVS_DATAPATH must be kernel or user, got %r" % self.datapath)
        setLogLevel(log_level)

    def build(self) -> Mininet:
        net = Mininet(controller=None, switch=OVSSwitch, link=TCLink, autoSetMacs=False, build=False,
                      autoStaticArp=False)
        net.addController("c0", controller=RemoteController, ip=self.controller[0], port=self.controller[1])
        for n in self.topo.nodes:
            net.addSwitch("s%d" % n, dpid="%016x" % n, protocols="OpenFlow13", failMode="secure",
                          datapath=self.datapath)
            net.addHost("h%d" % n, ip="%s/24" % Topology.host_ip(n), mac=Topology.host_mac(n))
        for n in self.topo.nodes:
            net.addLink("h%d" % n, "s%d" % n, port2=HOST_PORT, cls=Link)
        for u, v in self.topo.links():
            params: Dict[str, Any] = {"bw": self.topo.link_capacity(u, v) * self.scale, "use_htb": True}
            delay = self.topo.link_delay(u, v)
            if delay > 0:
                params["delay"] = "%gms" % delay
            if self.queue_pkts:
                params["max_queue_size"] = int(self.queue_pkts)
            net.addLink("s%d" % u, "s%d" % v, port1=self.topo.port(u, v), port2=self.topo.port(v, u),
                        cls=TCLink, **params)
        self.net = net
        return net

    def start(self) -> None:
        net = self.net or self.build()
        net.build()
        net.start()
        for h in net.hosts:
            h.cmd("sysctl -qw net.ipv6.conf.all.disable_ipv6=1 net.ipv6.conf.default.disable_ipv6=1")
            if self.datapath == "user":
                # the userspace datapath forwards UDP packets whose checksum the host left to the NIC
                # (veth offload): the receiver then drops them. Compute checksums in the host stack.
                h.cmd("ethtool -K %s tx off" % h.defaultIntf())
        for s in net.switches:
            for intf in s.intfList():
                if intf.name != "lo":
                    s.cmd("sysctl -qw net.ipv6.conf.%s.disable_ipv6=1" % intf.name)
        net.staticArp()
        self.started_at = time.time()

    def stop(self) -> None:
        if self.net is not None:
            self.net.stop()
            self.net = None

    def host(self, n: int):
        return self.net.get("h%d" % n)

    def set_link(self, u: int, v: int, up: bool) -> None:
        self.net.configLinkStatus("s%d" % u, "s%d" % v, "up" if up else "down")
