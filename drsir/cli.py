"""Command-line entry points.

    uv run python -m drsir.cli sim-run --topology debug8 --cycles 3
    uv run python -m drsir.cli sim-run --topology geant23 --tm TM-11 --algorithm dijkstra_hops

`sim-run` executes the whole cycle in one process on the simulator:
  Monitoring (sim) -> Processing -> Routing -> Installation (sim), every t_mon of simulated time.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from typing import Any, Dict, List, Optional

from drsir.config import REPO_ROOT, load_config, resolve_path, save_resolved
from drsir.knowledge.service import KnowledgeService
from drsir.repositories.store import Repositories, TimeSeriesStore
from drsir.topology.model import load_topology
from drsir.topology.traffic import load_matrix, resolve_tm_scale, scaled_demands, uniform_demands


def make_run_dir(cfg: Dict[str, Any], label: str) -> str:
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = os.path.join(resolve_path(cfg, "runs_dir"), "%s-%s" % (stamp, label))
    os.makedirs(path, exist_ok=True)
    return path


def build_demands(cfg: Dict[str, Any], topo, tm: str) -> Dict:
    scale = float(cfg["traffic"]["scale"])
    if tm.startswith("uniform:"):
        return uniform_demands(topo.nodes, float(tm.split(":", 1)[1]) * scale)
    doc = load_matrix(REPO_ROOT, cfg["topology"], tm)
    return scaled_demands(doc, resolve_tm_scale(cfg, cfg["topology"]), scale)


def cmd_sim_run(args: argparse.Namespace) -> int:
    overrides = list(args.set or []) + ["backend=sim"]
    if args.topology:
        overrides.append("topology=%s" % args.topology)
    if args.algorithm:
        overrides.append("algorithm=%s" % args.algorithm)
    cfg = load_config(files=args.config, overrides=overrides)
    topo = load_topology(cfg["topology"], REPO_ROOT).scaled(float(cfg["traffic"]["scale"]))
    tm = args.tm or ("uniform:0.5" if cfg["topology"] == "debug8" else "TM-11")
    run_dir = args.run_dir or make_run_dir(cfg, "sim-%s-%s" % (cfg["topology"], cfg["algorithm"]))
    cfg["run"] = {"dir": run_dir, "tm": tm, "cycles": args.cycles, "label": "SIMULATED"}
    save_resolved(cfg, os.path.join(run_dir, "config.resolved.json"))

    from drsir.topology.sim_backend import SimControlPlane

    repos = Repositories(os.path.join(run_dir, "repos"))
    ts = TimeSeriesStore(os.path.join(run_dir, "repos", "timeseries.sqlite"))
    cp = SimControlPlane(cfg, topo, repos)
    ks = KnowledgeService(cfg, repos, ts)
    demands = build_demands(cfg, topo, tm)
    cp.bootstrap()
    repos.log_event("traffic_start", tm=tm, total_mbps=sum(demands.values()))
    print("run dir: %s  [SIMULATED]  topology=%s algorithm=%s tm=%s (%.1f Mbps offered)"
          % (run_dir, cfg["topology"], cfg["algorithm"], tm, sum(demands.values())))
    print("%5s %10s %8s %10s %8s %8s %8s %8s" % ("cycle", "delay_ms", "loss", "thr_Mbps", "stretch",
                                                  "t_lear", "t_inst", "changed"))
    for _ in range(args.cycles):
        nd = cp.monitor_cycle(demands)
        summary = ks.handle(nd)
        status = cp.poll_routes() or {}
        summary["t_inst"] = status.get("t_inst")
        ts.add_cycle(summary)
        print("%5d %10.3f %8.4f %10.3f %8.3f %8.3f %8.5f %8d" % (
            summary["cycle_id"], summary["mean_delay_ms"], summary["mean_loss"],
            summary["mean_throughput_mbps"], summary["mean_stretch"], summary["t_lear"],
            summary["t_inst"] or 0.0, summary["n_changed"]))
    ts.close()
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="drsir")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("sim-run", help="closed loop on the simulator, in one process")
    p.add_argument("--topology")
    p.add_argument("--algorithm")
    p.add_argument("--tm", help="TM-HH from data/tms/<topology>, or uniform:<Mbps per pair>")
    p.add_argument("--cycles", type=int, default=3)
    p.add_argument("--run-dir")
    p.add_argument("--config", action="append", help="extra YAML/JSON config file(s)")
    p.add_argument("--set", action="append", help="override, e.g. dqn.gamma=0.5")
    p.set_defaults(func=cmd_sim_run)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
