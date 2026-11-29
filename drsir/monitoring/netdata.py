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
               tx_packets, rx_packets}}, flows: {"s-d": [port, bytes, packets]},
               offered: {"port": bytes handed to the port since the previous sample}}}}
              (flows and offered: Mininet only; offered only with the pre-install snapshot)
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


class OfferedAccumulator:
    """Bytes each switch handed to each output port, attributed to the port the rule used AT THE TIME.

    A pair rule's byte counter is read at every periodic statistics reply AND right before every
    route installation (snapshot). Between two consecutive readings the rule's output port is
    constant, so its byte increment belongs to the port reported by the later reading. Without the
    pre-install snapshot, a rule modified during the interval credits its whole increment to the
    NEW port (phantom loss there; the old port's estimate goes negative and is clamped to 0).

    Readings must be absorbed in the order the switch produced them (one OpenFlow channel per
    switch is ordered, so absorbing each reply as it arrives is enough).
    """

    def __init__(self) -> None:
        self.last: Dict[int, Dict[str, List[int]]] = {}   # dpid -> rule key -> [port, bytes]
        self.acc: Dict[int, Dict[str, int]] = {}          # dpid -> "port" -> bytes since the last cut

    def absorb(self, dpid: int, flows: Dict[str, Sequence[int]]) -> None:
        """flows: rule key -> (out_port, byte_count, ...) from one flow-stats reply message."""
        last = self.last.setdefault(dpid, {})
        acc = self.acc.setdefault(dpid, {})
        for key, rec in flows.items():
            port, nbytes = int(rec[0]), int(rec[1])
            prev = last.get(key)
            delta = nbytes - prev[1] if prev is not None and nbytes >= prev[1] else nbytes
            acc[str(port)] = acc.get(str(port), 0) + delta
            last[key] = [port, nbytes]

    def cut(self, dpid: int) -> Dict[str, int]:
        """Offered bytes per port since the previous cut; starts a new interval."""
        out = self.acc.get(dpid, {})
        self.acc[dpid] = {}
        return dict(out)
