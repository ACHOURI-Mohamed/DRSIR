"""Start / stop the whole DRSIR stack (unprivileged; the root data-plane daemon must already run
for the mininet backend).

    uv run python -m drsir.launcher start --backend mininet --topology debug8 --algorithm dijkstra_hops
    uv run python -m drsir.launcher status
    uv run python -m drsir.launcher stop

Processes (each logs to <run>/logs/):
  controller  ryu-manager (.venv-ryu, Python 3.9): Monitoring + Installation apps   [mininet]
  simnet      sim data plane + control plane                                       [sim]
  knowledge   Processing + Routing Modules (this venv)
  dashboard   FastAPI (Phase 7)
State of the running stack: runs/.stack.json
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional

from drsir.config import REPO_ROOT, load_config, save_resolved
from drsir.repositories.store import atomic_write_json, read_json

STACK = os.path.join(REPO_ROOT, "runs", ".stack.json")
RYU_MANAGER = os.path.join(REPO_ROOT, ".venv-ryu", "bin", "ryu-manager")
PY = sys.executable


def _port_open(host: str, port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


def _wait_port(host: str, port: int, timeout: float) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        if _port_open(host, port):
            return True
        time.sleep(0.2)
    return False


def _spawn(name: str, cmd: List[str], run_dir: str, env_extra: Dict[str, str]) -> int:
    os.makedirs(os.path.join(run_dir, "logs"), exist_ok=True)
    log = open(os.path.join(run_dir, "logs", name + ".log"), "ab")
    env = dict(os.environ, PYTHONPATH=REPO_ROOT, **env_extra)
    p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=REPO_ROOT, env=env,
                         start_new_session=True)
    return p.pid


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def start(args: argparse.Namespace) -> int:
    if os.path.exists(STACK) and any(_alive(p) for p in read_json(STACK, {}).get("pids", {}).values()):
        print("a stack is already running (%s); run `stop` first" % STACK)
        return 1
    overrides = list(args.set or []) + ["backend=%s" % args.backend, "topology=%s" % args.topology,
                                        "algorithm=%s" % args.algorithm]
    cfg = load_config(files=args.config, overrides=overrides)
    from drsir.cli import make_run_dir

    run_dir = args.run_dir or make_run_dir(cfg, "%s-%s-%s" % (args.backend, args.topology, args.algorithm))
    run_dir = os.path.abspath(run_dir)
    os.makedirs(os.path.join(run_dir, "repos"), exist_ok=True)
    cfg["run"] = {"dir": run_dir, "tm": args.tm, "label": "SIMULATED" if args.backend == "sim" else "MININET"}
    cfg_path = os.path.join(run_dir, "config.resolved.json")
    save_resolved(cfg, cfg_path)
    env = {"DRSIR_CONFIG": cfg_path}
    pids: Dict[str, int] = {}
    if args.backend == "mininet":
        from drsir.topology.dp_client import DataPlaneClient

        dp = DataPlaneClient(port=int(cfg["dataplane_api"]["port"]))
        st = dp.status()  # fails early with a clear message if the daemon is not running
        if st["running"]:
            dp.net_stop()
        if _port_open("127.0.0.1", 6653):
            print("port 6653 already in use (another controller?)")
            return 1
        pids["controller"] = _spawn("controller", [RYU_MANAGER, "--ofp-listen-host", "127.0.0.1",
                                                   "--ofp-tcp-listen-port", "6653",
                                                   "drsir.monitoring.ryu_monitor", "drsir.installation.ryu_install"],
                                    run_dir, env)
        if not _wait_port("127.0.0.1", 6653, 20):
            print("controller did not start, see %s/logs/controller.log" % run_dir)
            return 1
        t0 = time.time()
        dp.net_start(cfg["topology"], float(cfg["traffic"]["scale"]), run_dir,
                     cfg["sim"].get("queue_pkts") if args.queue else None)
        print("mininet %s up in %.1f s" % (cfg["topology"], time.time() - t0))
    else:
        pids["simnet"] = _spawn("simnet", [PY, "-m", "drsir.topology.sim_daemon"], run_dir, env)
    if not args.no_knowledge:
        pids["knowledge"] = _spawn("knowledge", [PY, "-m", "drsir.knowledge.daemon"], run_dir, env)
    if args.tm:
        from drsir.topology.dp_client import backend_client
        from drsir.topology.traffic import resolve_tm_scale

        client = backend_client(cfg)
        for _ in range(100):
            if client.available():
                break
            time.sleep(0.2)
        client.traffic_start(tm=args.tm, tm_scale=resolve_tm_scale(cfg, cfg["topology"]),
                             scale=float(cfg["traffic"]["scale"]))
        print("traffic %s started" % args.tm)
    if args.dashboard and not _port_open("127.0.0.1", int(cfg["dashboard"]["port"])):
        pids["dashboard"] = _spawn("dashboard", [PY, "-m", "drsir.dashboard.app"], run_dir, {})
        print("dashboard: http://127.0.0.1:%s" % cfg["dashboard"]["port"])
    atomic_write_json(STACK, {"run_dir": run_dir, "backend": args.backend, "pids": pids, "started": time.time(),
                              "config": cfg_path})
    print("stack started: %s" % json.dumps(pids))
    print("run dir: %s" % run_dir)
    return 0


def stop(_args: argparse.Namespace) -> int:
    st = read_json(STACK, {})
    for name, pid in st.get("pids", {}).items():
        if _alive(pid):
            try:
                os.killpg(pid, signal.SIGTERM)
            except OSError:
                os.kill(pid, signal.SIGTERM)
    t0 = time.time()
    while time.time() - t0 < 5 and any(_alive(p) for p in st.get("pids", {}).values()):
        time.sleep(0.1)
    for pid in st.get("pids", {}).values():
        if _alive(pid):
            os.killpg(pid, signal.SIGKILL)
    if st.get("backend") == "mininet":
        from drsir.topology.dp_client import DataPlaneClient, DataPlaneError

        try:
            DataPlaneClient().net_stop()
        except DataPlaneError as exc:
            print("data plane: %s" % exc)
    if os.path.exists(STACK):
        os.unlink(STACK)
    print("stack stopped")
    return 0


def status(_args: argparse.Namespace) -> int:
    st = read_json(STACK)
    if not st:
        print("no stack running")
        return 0
    for name, pid in st["pids"].items():
        print("%-10s pid %-7d %s" % (name, pid, "alive" if _alive(pid) else "DEAD"))
    print("run dir: %s" % st["run_dir"])
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="drsir.launcher")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start")
    p.add_argument("--backend", choices=["sim", "mininet"], default="sim")
    p.add_argument("--topology", default="debug8")
    p.add_argument("--algorithm", default="drsir")
    p.add_argument("--tm", default=None)
    p.add_argument("--run-dir")
    p.add_argument("--config", action="append")
    p.add_argument("--set", action="append")
    p.add_argument("--queue", action="store_true", help="apply sim.queue_pkts as Mininet max_queue_size")
    p.add_argument("--no-knowledge", action="store_true", help="controller + data plane only (bootstrap routes)")
    p.add_argument("--dashboard", action="store_true", help="also start the dashboard on 127.0.0.1:8050")
    p.set_defaults(func=start)
    sub.add_parser("stop").set_defaults(func=stop)
    sub.add_parser("status").set_defaults(func=status)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
