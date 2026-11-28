"""Data-plane daemon (root, system python3): Mininet + traffic + a whitelisted local API.

Started once by the user:   sudo bash scripts/dataplane.sh
It never executes arbitrary commands. Every request is checked against a fixed list of
actions with validated arguments:

  GET  /status
  POST /net/start        {topology: debug8|geant23|ba48, scale: (0,1], run_dir: <repo>/runs/..., queue_pkts?: int}
  POST /net/stop
  POST /link             {u: int, v: int, up: bool}             (an existing link of the running topology)
  POST /traffic/start    {tm: "TM-HH" | "uniform:<Mbps>", tm_scale: float, scale: float, duration?: s,
                          flows?: [[src, dst, Mbps], ...]  (explicit list, for validation tests)}
  POST /traffic/stop
  POST /check/pingall    {}                                     -> loss %
  POST /check/ping       {src: int, dst: int, count: 1..20}
  POST /check/dumpflows  {switch: int}                          -> `ovs-ofctl -O OpenFlow13 dump-flows s<i>`

Security: bound to 127.0.0.1 only; every request must carry the header X-DRSIR-Token with
the random token written to runs/.dataplane/token (mode 0600, owned by the invoking user).
Files written into the run directory are chowned to the invoking user (SUDO_UID/SUDO_GID).
"""
from __future__ import annotations

import json
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple

from drsir.config import REPO_ROOT
from drsir.repositories.store import append_jsonl
from drsir.topology.model import Topology, load_topology, norm_link
from drsir.topology.traffic import load_matrix, scaled_demands, uniform_demands

ALLOWED_TOPOLOGIES = ("debug8", "geant23", "ba48")
RUNS = os.path.realpath(os.path.join(REPO_ROOT, "runs"))
STATE_DIR = os.path.join(RUNS, ".dataplane")
UDPGEN = os.path.join(REPO_ROOT, "drsir", "topology", "udpgen.py")
PY = "/usr/bin/python3"
UID = int(os.environ.get("SUDO_UID", "-1"))
GID = int(os.environ.get("SUDO_GID", "-1"))


class BadRequest(Exception):
    pass


def chown(path: str) -> None:
    if UID >= 0:
        try:
            os.chown(path, UID, GID)
        except OSError:
            pass


def mkdir_user(path: str) -> None:
    os.makedirs(path, exist_ok=True)
    chown(path)


def _num(d: Dict[str, Any], key: str, lo: float, hi: float, default: Optional[float] = None) -> float:
    if key not in d:
        if default is None:
            raise BadRequest("missing %s" % key)
        return default
    v = d[key]
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not (lo <= v <= hi):
        raise BadRequest("%s must be a number in [%g, %g]" % (key, lo, hi))
    return float(v)


def _int(d: Dict[str, Any], key: str, lo: int, hi: int) -> int:
    v = d.get(key)
    if isinstance(v, bool) or not isinstance(v, int) or not (lo <= v <= hi):
        raise BadRequest("%s must be an integer in [%d, %d]" % (key, lo, hi))
    return v


class DataPlane:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.mn = None            # MininetNetwork
        self.topo: Optional[Topology] = None
        self.topology_name: Optional[str] = None
        self.scale = 1.0
        self.run_dir: Optional[str] = None
        self.down: set = set()
        self.senders: List[Any] = []
        self.receivers: List[Any] = []
        self.traffic: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------------ helpers
    def event(self, kind: str, **fields: Any) -> Dict[str, Any]:
        ev = {"t": time.time(), "kind": kind, "source": "dataplane"}
        ev.update(fields)
        if self.run_dir:
            path = os.path.join(self.run_dir, "repos", "dataplane_events.jsonl")
            existed = os.path.exists(path)
            append_jsonl(path, ev)
            if not existed:
                chown(path)
        return ev

    def _require_net(self) -> None:
        if self.mn is None:
            raise BadRequest("no network running")

    def status(self) -> Dict[str, Any]:
        return {"running": self.mn is not None, "topology": self.topology_name, "scale": self.scale,
                "run_dir": self.run_dir, "links_down": sorted(list(x) for x in self.down),
                "traffic": self.traffic, "pid": os.getpid(),
                "started_at": self.mn.started_at if self.mn else None}

    # ------------------------------------------------------------------ network
    def net_start(self, req: Dict[str, Any]) -> Dict[str, Any]:
        name = req.get("topology")
        if name not in ALLOWED_TOPOLOGIES:
            raise BadRequest("topology must be one of %s" % (ALLOWED_TOPOLOGIES,))
        scale = _num(req, "scale", 0.001, 1.0, 1.0)
        queue = req.get("queue_pkts")
        if queue is not None:
            queue = _int(req, "queue_pkts", 1, 100000)
        run_dir = os.path.realpath(str(req.get("run_dir", "")))
        if not run_dir.startswith(RUNS + os.sep) or ".dataplane" in run_dir:
            raise BadRequest("run_dir must be inside %s" % RUNS)
        with self.lock:
            if self.mn is not None:
                raise BadRequest("a network is already running; stop it first")
            from drsir.topology.mininet_net import MininetNetwork

            mkdir_user(run_dir)
            mkdir_user(os.path.join(run_dir, "repos"))
            mkdir_user(os.path.join(run_dir, "traffic"))
            self.run_dir = run_dir
            self.topo = load_topology(name, REPO_ROOT)
            self.topology_name, self.scale, self.down = name, scale, set()
            t0 = time.time()
            mn = MininetNetwork(self.topo, scale=scale, queue_pkts=queue)
            mn.start()
            self.mn = mn
            self.event("net_start", topology=name, scale=scale, queue_pkts=queue, build_s=time.time() - t0)
            return self.status()

    def net_stop(self) -> Dict[str, Any]:
        with self.lock:
            self.traffic_stop()
            if self.mn is not None:
                self.mn.stop()
                self.mn = None
                self.event("net_stop")
            return self.status()

    def link(self, req: Dict[str, Any]) -> Dict[str, Any]:
        self._require_net()
        u, v = _int(req, "u", 1, 254), _int(req, "v", 1, 254)
        up = req.get("up")
        if not isinstance(up, bool):
            raise BadRequest("up must be true or false")
        key = norm_link(u, v)
        if key not in self.topo.capacity:
            raise BadRequest("no link %d-%d in %s" % (u, v, self.topology_name))
        with self.lock:
            t_cmd = time.time()
            self.mn.set_link(key[0], key[1], up)
            if up:
                self.down.discard(key)
            else:
                self.down.add(key)
            ev = self.event("link_up" if up else "link_down", u=key[0], v=key[1], t_event=t_cmd)
            return {"ok": True, "event": ev}

    # ------------------------------------------------------------------ traffic
    def traffic_start(self, req: Dict[str, Any]) -> Dict[str, Any]:
        self._require_net()
        tm = str(req.get("tm", ""))
        tm_scale = _num(req, "tm_scale", 0.0, 10.0, 1.0)
        scale = _num(req, "scale", 0.0, 10.0, self.scale)
        duration = _num(req, "duration", 0.0, 7 * 86400.0, 0.0)
        tick = _num(req, "tick", 0.001, 0.1, 0.005)
        if "flows" in req:
            flows = req["flows"]
            if not isinstance(flows, list) or len(flows) > 10000:
                raise BadRequest("flows must be a list")
            demands = {}
            for f in flows:
                if (not isinstance(f, list) or len(f) != 3 or f[0] not in self.topo.nodes
                        or f[1] not in self.topo.nodes or f[0] == f[1]
                        or not isinstance(f[2], (int, float)) or not 0 < f[2] <= 1000):
                    raise BadRequest("bad flow %r" % (f,))
                demands[(int(f[0]), int(f[1]))] = float(f[2])
            tm = tm or "explicit"
        elif re.fullmatch(r"uniform:[0-9]+(\.[0-9]+)?", tm):
            demands = uniform_demands(self.topo.nodes, float(tm.split(":")[1]) * scale)
        elif re.fullmatch(r"TM-[0-9]{2}", tm):
            try:
                demands = scaled_demands(load_matrix(REPO_ROOT, self.topology_name, tm), tm_scale, scale)
            except FileNotFoundError:
                raise BadRequest("no matrix %s for %s" % (tm, self.topology_name))
        else:
            raise BadRequest("tm must be TM-HH, uniform:<Mbps> or an explicit flows list")
        with self.lock:
            self.traffic_stop()
            tdir = os.path.join(self.run_dir, "traffic")
            mkdir_user(tdir)
            for n in self.topo.nodes:
                out = os.path.join(tdir, "recv_h%d.json" % n)
                self.receivers.append(self.mn.host(n).popen(
                    [PY, "-I", UDPGEN, "recv", "--out", out, "--uid", str(UID), "--gid", str(GID)]))
            time.sleep(0.5)
            by_src: Dict[int, List[Tuple[str, float]]] = {}
            for (s, d), mbps in sorted(demands.items()):
                by_src.setdefault(s, []).append((Topology.host_ip(d), mbps))
            for s, flows in by_src.items():
                spec = os.path.join(tdir, "spec_h%d.json" % s)
                with open(spec, "w") as fh:
                    json.dump({"src": s, "flows": flows}, fh)
                chown(spec)
                self.senders.append(self.mn.host(s).popen(
                    [PY, "-I", UDPGEN, "send", "--spec", spec, "--duration", str(duration), "--tick", str(tick)]))
            total = sum(demands.values())
            self.traffic = {"tm": tm, "tm_scale": tm_scale, "scale": scale, "flows": len(demands),
                            "total_mbps": total, "started": time.time(), "duration": duration}
            self.event("traffic_start", **self.traffic)
            return {"ok": True, "traffic": self.traffic}

    def traffic_stop(self) -> Dict[str, Any]:
        with self.lock:
            procs = self.senders + self.receivers
            for p in procs:
                if p.poll() is None:
                    p.terminate()
            for p in procs:
                try:
                    p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    p.kill()
            had = self.traffic is not None
            self.senders, self.receivers, self.traffic = [], [], None
            if had:
                self.event("traffic_stop")
            return {"ok": True}

    # ------------------------------------------------------------------ checks (read-only)
    def pingall(self) -> Dict[str, Any]:
        self._require_net()
        with self.lock:
            loss = self.mn.net.pingAll(timeout="1")
            return {"loss_percent": loss}

    def ping(self, req: Dict[str, Any]) -> Dict[str, Any]:
        self._require_net()
        s, d, c = _int(req, "src", 1, 254), _int(req, "dst", 1, 254), _int(req, "count", 1, 20)
        if s not in self.topo.nodes or d not in self.topo.nodes:
            raise BadRequest("unknown host")
        with self.lock:
            out = self.mn.host(s).cmd("ping -n -q -c %d -i 0.2 -W 1 %s" % (c, Topology.host_ip(d)))
            return {"output": out}

    def dumpflows(self, req: Dict[str, Any]) -> Dict[str, Any]:
        self._require_net()
        n = _int(req, "switch", 1, 254)
        if n not in self.topo.nodes:
            raise BadRequest("unknown switch")
        out = subprocess.run(["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", "s%d" % n],
                             capture_output=True, text=True, timeout=10)
        return {"output": out.stdout, "stderr": out.stderr}


# ---------------------------------------------------------------------- HTTP layer
def make_handler(dp: DataPlane, token: str):
    routes_get = {"/status": lambda req: dp.status()}
    routes_post = {
        "/net/start": dp.net_start, "/net/stop": lambda req: dp.net_stop(), "/link": dp.link,
        "/traffic/start": dp.traffic_start, "/traffic/stop": lambda req: dp.traffic_stop(),
        "/check/pingall": lambda req: dp.pingall(), "/check/ping": dp.ping, "/check/dumpflows": dp.dumpflows,
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # quieter log, to stderr
            sys.stderr.write("[dataplane] %s\n" % (fmt % args))

        def _reply(self, code: int, obj: Any) -> None:
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _dispatch(self, table) -> None:
            if not secrets.compare_digest(self.headers.get("X-DRSIR-Token", ""), token):
                return self._reply(403, {"error": "bad token"})
            fn = table.get(self.path)
            if fn is None:
                return self._reply(404, {"error": "unknown action"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length > 1_000_000:
                    raise BadRequest("request too large")
                req = json.loads(self.rfile.read(length) or b"{}") if length else {}
                if not isinstance(req, dict):
                    raise BadRequest("body must be a JSON object")
                self._reply(200, fn(req))
            except BadRequest as exc:
                self._reply(400, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001 - report, keep the daemon alive
                self._reply(500, {"error": "%s: %s" % (type(exc).__name__, exc)})

        def do_GET(self):
            self._dispatch(routes_get)

        def do_POST(self):
            self._dispatch(routes_post)

    return Handler


def main() -> int:
    if os.geteuid() != 0:
        print("the data-plane daemon must run as root (sudo bash scripts/dataplane.sh)", file=sys.stderr)
        return 1
    port = int(os.environ.get("DRSIR_DP_PORT", "8051"))
    mkdir_user(RUNS)
    os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
    chown(STATE_DIR)
    token = secrets.token_hex(24)
    tok_path = os.path.join(STATE_DIR, "token")
    fd = os.open(tok_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(token)
    chown(tok_path)
    dp = DataPlane()
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(dp, token))

    def shutdown(*_):
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    print("[dataplane] listening on 127.0.0.1:%d (pid %d); token in %s" % (port, os.getpid(), tok_path), flush=True)
    try:
        server.serve_forever()
    finally:
        dp.net_stop()
        server.server_close()
        print("[dataplane] stopped", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
