"""`sim` backend: a pure-Python fluid model of the data plane (no root needed).

It plays the Topology Module. Its companion SimControlPlane (sim_backend.py) plays
the Monitoring and Installation Modules, so that the knowledge process sees the
same repositories as with Mininet. Results from this backend are SIMULATED and
are always labelled as such.

Model (documented in docs/sim_model.md), per interval of length dt:
  1. Offered rate of every flow (src,dst) = demand x m, where m is a lognormal
     multiplier with mean 1 and coefficient of variation `burst_cv`, drawn
     independently per flow and per interval (models unpaced UDP bursts).
  2. A flow follows its installed path. If no rule exists or the path crosses a
     failed link, its traffic is dropped at the last reachable switch (black hole).
  3. Fluid drop-tail: on directed link e with capacity C_e and arriving rate A_e,
     each flow keeps the fraction min(1, C_e/A_e). Arrival rates depend on upstream
     drops, so this is iterated to a fixed point (monotone, converges quickly).
  4. Queueing delay with rho = A_e/C_e and packet time s = 8*packet_bytes/C_e:
     rho < 1:  q = s*rho/(1-rho), capped at queue_pkts*s;   rho >= 1:  q = queue_pkts*s.
     Link delay = configured propagation delay + q.
  5. Port counters: the transmitting port counts the OFFERED bytes and the
     receiving port counts the CARRIED bytes, i.e. losses are modelled as happening
     on the link, so the report's loss formula (btx - brx)/btx observes them.
  6. Controller timings: echo RTT = 2*c + noise, LLDP time c->si->sj->c =
     c + d(si,sj) + c + noise, with c = controller_delay_ms.
"""
from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Optional, Set, Tuple

from drsir.topology.model import HOST_PORT, Link, Topology, norm_link

Pair = Tuple[int, int]
DLink = Tuple[int, int]  # directed link (u, v)

MBPS_TO_BYTES = 1e6 / 8.0


class SimNetwork:
    def __init__(self, topo: Topology, params: Dict[str, Any], seed: int = 1):
        self.topo = topo
        self.packet_bytes = float(params.get("packet_bytes", 1500))
        self.queue_pkts = float(params.get("queue_pkts", 1000))
        self.burst_cv = float(params.get("burst_cv", 0.3))
        self.ctrl_ms = float(params.get("controller_delay_ms", 0.5))
        self.noise_ms = float(params.get("measurement_noise_ms", 0.05))
        self.rng = random.Random(seed)
        self.t = 0.0
        self.down: Set[Link] = set()
        self.routes: Dict[Pair, List[int]] = {}
        self.demands: Dict[Pair, float] = {}
        self.counters: Dict[Tuple[int, int], Dict[str, float]] = {}
        for n in topo.nodes:
            self._ctr(n, HOST_PORT)
            for m in topo.adj[n]:
                self._ctr(n, topo.port(n, m))
        # ground truth of the last interval (for validation and the dashboard)
        self.last_link: Dict[DLink, Dict[str, float]] = {}
        self.last_flow: Dict[Pair, Dict[str, float]] = {}

    # ------------------------------------------------------------------ control
    def _ctr(self, sw: int, port: int) -> Dict[str, float]:
        return self.counters.setdefault((sw, port), {"tx_bytes": 0.0, "rx_bytes": 0.0,
                                                     "tx_packets": 0.0, "rx_packets": 0.0})

    def set_demands(self, demands: Dict[Pair, float]) -> None:
        self.demands = dict(demands)

    def install(self, routes: Dict[Pair, List[int]]) -> List[Pair]:
        """Replace installed paths; returns the pairs whose path changed."""
        changed = [p for p, path in routes.items() if self.routes.get(p) != list(path)]
        removed = [p for p in self.routes if p not in routes]
        for p in changed:
            self.routes[p] = list(routes[p])
        for p in removed:
            del self.routes[p]
        return changed + removed

    def set_link(self, u: int, v: int, up: bool) -> None:
        key = norm_link(u, v)
        if key not in self.topo.capacity:
            raise KeyError("no link %s" % (key,))
        if up:
            self.down.discard(key)
        else:
            self.down.add(key)

    def link_up(self, u: int, v: int) -> bool:
        return norm_link(u, v) not in self.down

    # ------------------------------------------------------------------ dynamics
    def _multiplier(self) -> float:
        if self.burst_cv <= 0:
            return 1.0
        sigma2 = math.log(1.0 + self.burst_cv ** 2)
        return math.exp(self.rng.gauss(-sigma2 / 2.0, math.sqrt(sigma2)))

    def advance(self, dt: float) -> None:
        """Simulate dt seconds of traffic with the current routes, demands and failures."""
        cap = {}
        for (u, v), c in self.topo.capacity.items():
            cap[(u, v)] = c
            cap[(v, u)] = c
        # 1-2. offered rates and usable hops for every flow
        flows: List[Tuple[Pair, float, List[DLink], bool]] = []
        for pair in sorted(self.demands):
            rate = self.demands[pair] * self._multiplier()
            path = self.routes.get(pair)
            hops: List[DLink] = []
            complete = False
            if path and path[0] == pair[0] and path[-1] == pair[1]:
                complete = True
                for a, b in zip(path, path[1:]):
                    if norm_link(a, b) not in self.topo.capacity or norm_link(a, b) in self.down:
                        complete = False
                        break
                    hops.append((a, b))
            flows.append((pair, rate, hops, complete))
        # 3. fixed point of proportional drops
        keep: Dict[DLink, float] = {e: 1.0 for e in cap}
        arrive: Dict[DLink, float] = {}
        for _ in range(50):
            arrive = {e: 0.0 for e in cap}
            for _pair, rate, hops, _c in flows:
                r = rate
                for e in hops:
                    arrive[e] += r
                    r *= keep[e]
            new_keep = {e: (min(1.0, cap[e] / a) if a > 0 else 1.0) for e, a in arrive.items()}
            delta = max(abs(new_keep[e] - keep[e]) for e in cap) if cap else 0.0
            keep = new_keep
            if delta < 1e-12:
                break
        # 4. delays
        link_truth: Dict[DLink, Dict[str, float]] = {}
        for e, c in cap.items():
            up = norm_link(*e) not in self.down
            a = arrive.get(e, 0.0) if up else 0.0
            s_ms = 8.0 * self.packet_bytes / (c * 1e6) * 1e3
            rho = a / c
            if rho < 1.0:
                q = min(s_ms * rho / (1.0 - rho), self.queue_pkts * s_ms)
            else:
                q = self.queue_pkts * s_ms
            link_truth[e] = {"offered_mbps": a, "carried_mbps": a * keep[e], "loss": 1.0 - keep[e],
                             "delay_ms": self.topo.link_delay(*e) + q, "up": float(up), "capacity_mbps": c}
        # 5. counters and per-flow ground truth
        flow_truth: Dict[Pair, Dict[str, float]] = {}
        for pair, rate, hops, complete in flows:
            src, dst = pair
            self._add(src, HOST_PORT, "rx", rate * dt)
            r = rate
            delay = 0.0
            for (a, b) in hops:
                self._add(a, self.topo.port(a, b), "tx", r * dt)
                r *= keep[(a, b)]
                self._add(b, self.topo.port(b, a), "rx", r * dt)
                delay += link_truth[(a, b)]["delay_ms"]
            delivered = r if complete else 0.0
            if complete:
                self._add(dst, HOST_PORT, "tx", delivered * dt)
            flow_truth[pair] = {"offered_mbps": rate, "delivered_mbps": delivered,
                                "loss": 1.0 - (delivered / rate if rate > 0 else 1.0),
                                "delay_ms": delay if complete else float("nan"),
                                "blackholed": 0.0 if complete else 1.0}
        self.last_link = link_truth
        self.last_flow = flow_truth
        self.t += dt

    def _add(self, sw: int, port: int, direction: str, mbit: float) -> None:
        ctr = self._ctr(sw, port)
        nbytes = mbit * MBPS_TO_BYTES
        ctr[direction + "_bytes"] += nbytes
        ctr[direction + "_packets"] += nbytes / self.packet_bytes

    # ------------------------------------------------------------------ observation
    def port_stats(self) -> Dict[str, Dict[str, Any]]:
        """Per switch: timestamp + per-port cumulative counters (like OFPPortStatsReply)."""
        out: Dict[str, Dict[str, Any]] = {}
        for (sw, port), ctr in sorted(self.counters.items()):
            peer = self.topo.peer(sw, port)
            if peer is not None and not self.link_up(sw, peer):
                continue  # a port facing a failed link does not answer
            entry = out.setdefault(str(sw), {"t": self.t, "ports": {}})
            entry["ports"][str(port)] = {k: int(round(v)) for k, v in ctr.items()}
        return out

    def probe_delays(self) -> Dict[str, Dict[str, float]]:
        """Synthetic echo RTTs and LLDP traversal times, in ms."""
        echo = {str(n): max(0.0, 2 * self.ctrl_ms + self.rng.gauss(0, self.noise_ms)) for n in self.topo.nodes}
        lldp = {}
        for (u, v) in self.topo.links():
            if (u, v) in self.down:
                continue
            for a, b in ((u, v), (v, u)):
                true_d = self.last_link.get((a, b), {}).get("delay_ms", self.topo.link_delay(a, b))
                lldp["%d-%d" % (a, b)] = max(0.0, 2 * self.ctrl_ms + true_d + self.rng.gauss(0, self.noise_ms))
        return {"echo_rtt_ms": echo, "lldp_ms": lldp}
