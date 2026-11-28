"""Control plane for the `sim` backend: plays the Monitoring and Installation Modules.

It writes the Network Data Repository in exactly the format of the Ryu
MonitoringApp and applies the Routing Paths Repository like the InstallationApp,
so that the knowledge process cannot tell the backends apart (except for the
`backend: sim` label carried by every document).

Timing values reported by this backend are SIMULATED:
  * t_chad: modelled as the time to the next periodic topology check (t_chad grid)
  * t_inst: wall-clock time of applying the routes to the simulator (no switches)
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

from drsir.monitoring.netdata import make_network_data
from drsir.repositories.store import Repositories, pair_key, split_pair
from drsir.topology.model import HOST_PORT, Topology, bootstrap_routes, norm_link
from drsir.topology.sim import SimNetwork

Pair = Tuple[int, int]


class SimControlPlane:
    def __init__(self, cfg: Dict[str, Any], topo: Topology, repos: Repositories, seed: Optional[int] = None):
        self.cfg = cfg
        self.topo = topo
        self.repos = repos
        self.net = SimNetwork(topo, cfg["sim"], seed=cfg["seed"] if seed is None else seed)
        self.t_mon = float(cfg["monitoring"]["t_mon"])
        self.t_chad = float(cfg["monitoring"]["t_chad"])
        self.seq = 0
        self.cycle_id = 0
        self.topo_version = 1
        self.samples: List[Dict[str, Any]] = []
        self.installed_seq = 0
        self.pending_change: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------------ installation
    def bootstrap(self) -> int:
        routes = bootstrap_routes(self.topo, self.net.down)
        changed = self.net.install(routes)
        self.repos.log_event("bootstrap", backend="sim", n_routes=len(routes))
        return len(changed)

    def poll_routes(self) -> Optional[Dict[str, Any]]:
        """Install the Routing Paths Repository if it changed (step 4-5 of the cycle)."""
        doc = self.repos.read_routing_paths()
        if not doc or doc["seq"] <= self.installed_seq:
            return None
        t0 = time.perf_counter()
        routes = {split_pair(k): v for k, v in doc["paths"].items()}
        changed = self.net.install(routes)
        t_inst = time.perf_counter() - t0
        self.installed_seq = doc["seq"]
        status = {"seq": doc["seq"], "cycle_id": doc.get("cycle_id"), "algorithm": doc.get("algorithm"),
                  "backend": "sim", "t_inst": t_inst, "n_changed": len(changed),
                  "changed": [pair_key(*p) for p in changed[:200]], "t_done": time.time(),
                  "simulated_timing": True}
        self.repos.write_install_status(status)
        return status

    # ------------------------------------------------------------------ monitoring
    def _capacities(self) -> Dict[str, float]:
        caps = {}
        for (u, v), c in self.topo.capacity.items():
            caps["%d-%d" % (u, v)] = c
            caps["%d-%d" % (v, u)] = c
        return caps

    def write_network_data(self, trigger: str = "periodic", **extra: Any) -> Dict[str, Any]:
        self.seq += 1
        nd = make_network_data(
            seq=self.seq, cycle_id=self.cycle_id, backend="sim", topo_version=self.topo_version,
            switches=self.topo.nodes, links=self.topo.link_tuples(self.net.down),
            hosts={n: HOST_PORT for n in self.topo.nodes}, down=sorted(self.net.down),
            capacities=self._capacities(), samples=self.samples, delay=self.net.probe_delays(),
            extra=dict({"t_sim": self.net.t, "trigger": trigger, "discovery_complete": True,
                        "truth": {"links": {"%d-%d" % e: v for e, v in self.net.last_link.items()}}}, **extra),
        )
        self.repos.write_network_data(nd)
        return nd

    def monitor_cycle(self, demands: Optional[Dict[Pair, float]] = None) -> Dict[str, Any]:
        """Advance t_mon seconds of traffic, collect statistics, write the repository (step 1)."""
        if demands is not None:
            self.net.set_demands(demands)
        if not self.samples:  # first sample: counters at t=0
            self.samples.append({"cycle_id": self.cycle_id, "switches": self.net.port_stats()})
        self.net.advance(self.t_mon)
        self.cycle_id += 1
        self.samples.append({"cycle_id": self.cycle_id, "switches": self.net.port_stats()})
        self.samples = self.samples[-2:]
        return self.write_network_data()

    # ------------------------------------------------------------------ topology changes
    def set_link(self, u: int, v: int, up: bool) -> Dict[str, Any]:
        t_event = time.time()
        self.net.set_link(u, v, up)
        self.topo_version += 1
        # modelled detection: next tick of the periodic t_chad check
        phase = (self.net.t % self.t_chad) if self.t_chad > 0 else 0.0
        t_chad = (self.t_chad - phase) if phase > 0 else self.t_chad
        a, b = norm_link(u, v)
        self.repos.log_event("link_down" if not up else "link_up", u=a, v=b, backend="sim", t_event=t_event,
                             topo_version=self.topo_version)
        # modelled detection, t_chad later than the command (simulated timing)
        change = self.repos.log_event("link_down_detected" if not up else "link_up_detected", dpid=a, peer=b,
                                      t_detect=t_event + t_chad, t_chad=t_chad, topo_version=self.topo_version,
                                      simulated_timing=True)
        return self.write_network_data(trigger="topology_change", change_event=change)
