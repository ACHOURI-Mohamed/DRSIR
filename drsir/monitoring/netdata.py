"""Builder for the Network Data Repository document (report E.1.3).

Used by the Ryu MonitoringApp and by the sim control plane so both backends write
exactly the same format. Standard library only, Python 3.9 compatible.

Document:
  seq, cycle_id, backend, t_wall
  topology:  {version, switches, links: [[switch, port, neighbor, neighbor_port], ...],
              hosts: {"switch": host_port}, down: [[u, v], ...]}
  capacities: {"u-v": Mbps} for every directed link (from configuration: OpenFlow
              port features do not report emulated rates)
  port_stats: [previous_sample, current_sample]; a sample is
              {cycle_id, switches: {"dpid": {t, ports: {"port": {tx_bytes, rx_bytes,
               tx_packets, rx_packets}}}}}
  delay:      {t, echo_rtt_ms: {"dpid": ms}, lldp_ms: {"u-v": ms}}
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Sequence


def make_network_data(seq: int, cycle_id: int, backend: str, topo_version: int,
                      switches: Sequence[int], links: Sequence[Sequence[int]], hosts: Dict[int, int],
                      down: Sequence[Sequence[int]], capacities: Dict[str, float],
                      samples: List[Dict[str, Any]], delay: Dict[str, Any],
                      extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    doc = {
        "seq": seq,
        "cycle_id": cycle_id,
        "backend": backend,
        "t_wall": time.time(),
        "topology": {
            "version": topo_version,
            "switches": sorted(int(s) for s in switches),
            "links": [list(map(int, link)) for link in links],
            "hosts": {str(k): int(v) for k, v in hosts.items()},
            "down": [list(map(int, d)) for d in down],
        },
        "capacities": capacities,
        "port_stats": samples[-2:],
        "delay": delay,
    }
    if extra:
        doc.update(extra)
    return doc
