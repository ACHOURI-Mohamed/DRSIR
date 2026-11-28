"""Real-time `sim` backend process: SimNetwork + SimControlPlane + the data-plane API subset.

    DRSIR_CONFIG=<run>/config.resolved.json python -m drsir.topology.sim_daemon

Every t_mon wall-clock seconds (sim.realtime) or as fast as possible (time compression
factor `sim.speedup` > 1) it advances the model, writes the Network Data Repository, and
installs new Routing Paths Repository versions within 100 ms. API on 127.0.0.1:8052
(token in runs/.simnet/token), same JSON as the Mininet daemon:
  GET /status ; POST /link {u,v,up} ; POST /traffic/start {tm, tm_scale, scale} ; POST /traffic/stop
All results are labelled SIMULATED.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import signal
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from typing import Any, Dict

from drsir.config import REPO_ROOT
from drsir.repositories.store import Repositories
from drsir.topology.dataplane_daemon import BadRequest, _int, _num, make_handler
from drsir.topology.model import load_topology, norm_link
from drsir.topology.sim_backend import SimControlPlane
from drsir.topology.traffic import load_matrix, resolve_tm_scale, scaled_demands, uniform_demands

STATE_DIR = os.path.join(REPO_ROOT, "runs", ".simnet")


class SimPlane:
    """Implements the subset of the DataPlane interface used by make_handler()."""

    def __init__(self, cfg: Dict[str, Any]):
        self.cfg = cfg
        self.lock = threading.RLock()
        self.topology_name = cfg["topology"]
        self.scale = float(cfg["traffic"]["scale"])
        self.topo = load_topology(self.topology_name, REPO_ROOT).scaled(self.scale)
        self.repos = Repositories(os.path.join(cfg["run"]["dir"], "repos"))
        self.cp = SimControlPlane(cfg, self.topo, self.repos)
        self.demands: Dict = {}
        self.traffic = None
        self.running = True

    def status(self) -> Dict[str, Any]:
        return {"running": True, "backend": "sim", "topology": self.topology_name, "scale": self.scale,
                "run_dir": self.cfg["run"]["dir"], "links_down": sorted(list(x) for x in self.cp.net.down),
                "traffic": self.traffic, "t_sim": self.cp.net.t}

    def link(self, req: Dict[str, Any]) -> Dict[str, Any]:
        u, v = _int(req, "u", 1, 254), _int(req, "v", 1, 254)
        up = req.get("up")
        if not isinstance(up, bool):
            raise BadRequest("up must be true or false")
        if norm_link(u, v) not in self.topo.capacity:
            raise BadRequest("no link %d-%d" % (u, v))
        with self.lock:
            nd = self.cp.set_link(u, v, up)
            return {"ok": True, "event": nd.get("change_event")}

    def traffic_start(self, req: Dict[str, Any]) -> Dict[str, Any]:
        tm = str(req.get("tm", ""))
        tm_scale = _num(req, "tm_scale", 0.0, 10.0, resolve_tm_scale(self.cfg, self.topology_name))
        if re.fullmatch(r"uniform:[0-9]+(\.[0-9]+)?", tm):
            demands = uniform_demands(self.topo.nodes, float(tm.split(":")[1]) * self.scale)
        elif re.fullmatch(r"TM-[0-9]{2}", tm):
            try:
                demands = scaled_demands(load_matrix(REPO_ROOT, self.topology_name, tm), tm_scale, self.scale)
            except FileNotFoundError:
                raise BadRequest("no matrix %s for %s" % (tm, self.topology_name))
        else:
            raise BadRequest("tm must be TM-HH or uniform:<Mbps>")
        with self.lock:
            self.demands = demands
            self.traffic = {"tm": tm, "tm_scale": tm_scale, "scale": self.scale, "flows": len(demands),
                            "total_mbps": sum(demands.values()), "started": time.time()}
            self.repos.log_event("traffic_start", **self.traffic)
            return {"ok": True, "traffic": self.traffic}

    def traffic_stop(self) -> Dict[str, Any]:
        with self.lock:
            if self.traffic:
                self.repos.log_event("traffic_stop")
            self.demands, self.traffic = {}, None
            return {"ok": True}

    def _unsupported(self, req=None):
        raise BadRequest("not available on the sim backend")

    net_start = net_stop = pingall = ping = dumpflows = _unsupported

    def run(self) -> None:
        self.cp.bootstrap()
        speedup = float(self.cfg["sim"].get("speedup", 1.0))
        period = self.cp.t_mon / max(speedup, 1e-6)
        tm = self.cfg["run"].get("tm")
        if tm:
            self.traffic_start({"tm": tm})
        nxt = time.time()
        while self.running:
            with self.lock:
                self.cp.poll_routes()
            if time.time() >= nxt:
                with self.lock:
                    self.cp.monitor_cycle(self.demands)
                nxt += period
            time.sleep(0.05)


def main() -> int:
    cfg = json.load(open(os.environ["DRSIR_CONFIG"]))
    plane = SimPlane(cfg)
    os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
    token = secrets.token_hex(24)
    tok = os.path.join(STATE_DIR, "token")
    fd = os.open(tok, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(token)
    port = int(cfg.get("sim_api", {}).get("port", 8052))
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(plane, token))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def stop(*_):
        plane.running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    print("[simnet] %s, API 127.0.0.1:%d, SIMULATED" % (plane.topology_name, port), flush=True)
    plane.run()
    server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
