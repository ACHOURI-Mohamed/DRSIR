"""Closed-loop run with traffic and link failures (Phase 5, and the reaction experiment of V-E-4).

    uv run python -m drsir.experiments.closed_loop --backend mininet --topology geant23 \
        --algorithm drsir --tm TM-11 --cycles 6 --failures 3

1. start the stack (data plane or sim, controller, knowledge process)
2. start the traffic matrix, run `cycles` periodic cycles
3. `failures` times: fail the most loaded link whose loss keeps the graph connected, wait for
   the reaction (reactions.jsonl), let one cycle run, restore it, wait for that reaction
4. write <run>/closed_loop.json with per-cycle metrics and the reaction times
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

import networkx as nx

from drsir import launcher
from drsir.config import REPO_ROOT
from drsir.repositories.store import Repositories, TimeSeriesStore, read_json, read_jsonl
from drsir.topology.dp_client import backend_client
from drsir.topology.model import load_topology
from drsir.topology.traffic import resolve_tm_scale


def wait_cycles(ts_path: str, n: int, timeout: float) -> List[Dict[str, Any]]:
    t0 = time.time()
    start = None
    while time.time() - t0 < timeout:
        try:
            rows = TimeSeriesStore(ts_path).cycles(100000)
        except Exception:  # noqa: BLE001 - store not created yet
            rows = []
        periodic = [r for r in rows if r["trigger"] == "periodic"]
        if start is None:
            start = len(periodic)
        if len(periodic) - start >= n:
            return periodic[start:]
        time.sleep(0.5)
    raise TimeoutError("waited %.0f s for %d cycles" % (timeout, n))


def wait_reaction(repos: Repositories, before: int, kind: str, timeout: float = 40.0) -> Optional[Dict[str, Any]]:
    t0 = time.time()
    while time.time() - t0 < timeout:
        rs = read_jsonl(repos.path("reactions.jsonl"))
        new = [r for r in rs[before:] if kind in (r.get("change") or r.get("kind") or "")]
        if new:
            return new[0]
        time.sleep(0.2)
    return None


def busiest_safe_link(repos: Repositories, topo, exclude) -> Tuple[int, int]:
    ps = repos.read_path_state() or {}
    load: Dict[Tuple[int, int], float] = {}
    for key, m in (ps.get("links") or {}).items():
        u, v = map(int, key.split("-"))
        k = (min(u, v), max(u, v))
        load[k] = max(load.get(k, 0.0), m.get("bwu_mbps", 0.0) / max(m.get("capacity_mbps", 1.0), 1e-9))
    g = nx.Graph(topo.links())
    for link in sorted(topo.links(), key=lambda l: -load.get(l, 0.0)):
        if link in exclude:
            continue
        h = g.copy()
        h.remove_edge(*link)
        if nx.is_connected(h):
            return link
    raise RuntimeError("no link can fail without disconnecting the graph")


def run(args: argparse.Namespace) -> Dict[str, Any]:
    launcher.stop(None)
    sets = list(args.set or [])
    rc = launcher.main(["start", "--backend", args.backend, "--topology", args.topology, "--algorithm",
                        args.algorithm] + sum([["--set", s] for s in sets], []) +
                       (["--run-dir", args.run_dir] if args.run_dir else []))
    if rc:
        raise RuntimeError("stack did not start")
    stack = read_json(launcher.STACK)
    cfg = read_json(stack["config"])
    run_dir = stack["run_dir"]
    repos = Repositories(os.path.join(run_dir, "repos"))
    ts_path = repos.path("timeseries.sqlite")
    topo = load_topology(args.topology, REPO_ROOT)
    client = backend_client(cfg)
    for _ in range(100):
        if client.available():
            break
        time.sleep(0.2)
    report: Dict[str, Any] = {"run_dir": run_dir, "backend": args.backend, "topology": args.topology,
                              "algorithm": args.algorithm, "tm": args.tm, "reactions": []}
    try:
        boot = None
        for _ in range(120):
            boot = [e for e in repos.read_events() if e["kind"] == "bootstrap"]
            if boot:
                break
            time.sleep(0.5)
        t_tm = time.time()
        client.traffic_start(tm=args.tm, tm_scale=resolve_tm_scale(cfg, args.topology),
                             scale=float(cfg["traffic"]["scale"]))
        report["traffic_started"] = t_tm
        report["cycles"] = wait_cycles(ts_path, args.cycles, timeout=args.cycles * 60 + 120)
        failed = set()
        for i in range(args.failures):
            link = busiest_safe_link(repos, topo, failed)
            failed.add(link)
            n_before = len(read_jsonl(repos.path("reactions.jsonl")))
            client.link(link[0], link[1], up=False)
            r_down = wait_reaction(repos, n_before, "down")
            wait_cycles(ts_path, 1, timeout=90)
            n_before = len(read_jsonl(repos.path("reactions.jsonl")))
            client.link(link[0], link[1], up=True)
            r_up = wait_reaction(repos, n_before, "up")
            report["reactions"].append({"link": list(link), "down": r_down, "up": r_up})
            print("failure %d on %s: down %s | up %s" % (i + 1, link, _fmt(r_down), _fmt(r_up)), flush=True)
            wait_cycles(ts_path, 1, timeout=90)
        if args.post_cycles:
            report["cycles_after"] = wait_cycles(ts_path, args.post_cycles, timeout=args.post_cycles * 60 + 60)
    finally:
        try:
            client.traffic_stop()
        except Exception:  # noqa: BLE001
            pass
        with open(os.path.join(run_dir, "closed_loop.json"), "w") as fh:
            json.dump(report, fh, indent=1, default=str)
        if not args.keep:
            launcher.stop(None)
    return report


def _fmt(r: Optional[Dict[str, Any]]) -> str:
    if not r:
        return "NO REACTION"
    f = lambda x: "-" if x is None else "%.3f" % x
    return "t_chad %s t_lear %s t_inst %s total %s e2e %s" % (f(r.get("t_chad")), f(r.get("t_lear")),
                                                             f(r.get("t_inst")), f(r.get("total")),
                                                             f(r.get("t_end_to_end")))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="mininet", choices=["mininet", "sim"])
    ap.add_argument("--topology", default="geant23")
    ap.add_argument("--algorithm", default="drsir")
    ap.add_argument("--tm", default="TM-11")
    ap.add_argument("--cycles", type=int, default=6)
    ap.add_argument("--failures", type=int, default=3)
    ap.add_argument("--post-cycles", type=int, default=0)
    ap.add_argument("--run-dir")
    ap.add_argument("--set", action="append")
    ap.add_argument("--keep", action="store_true", help="leave the stack running")
    args = ap.parse_args(argv)
    rep = run(args)
    cyc = rep.get("cycles", [])
    print("\ncycle  trigger   delay_ms  loss    thr_Mbps stretch t_lear t_inst changed")
    for c in cyc:
        print("%5s %-9s %8.3f %7.4f %8.3f %7.3f %6.3f %6s %7d" % (
            c["cycle_id"], c["trigger"][:9], c["mean_delay_ms"] or 0, c["mean_loss"] or 0,
            c["mean_throughput_mbps"] or 0, c["mean_stretch"] or 0, c["t_lear"] or 0,
            "%.3f" % c["t_inst"] if c["t_inst"] is not None else "-", c["n_changed"] or 0))
    downs = [r["down"] for r in rep["reactions"] if r["down"]]
    if downs:
        for k in ("t_chad", "t_lear", "t_inst", "total", "t_end_to_end"):
            vals = [r[k] for r in downs if r.get(k) is not None]
            if vals:
                print("mean %-13s %.3f s (n=%d)" % (k, statistics.mean(vals), len(vals)))
    print("run dir:", rep["run_dir"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
