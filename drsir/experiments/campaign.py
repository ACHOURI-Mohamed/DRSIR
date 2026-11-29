"""Campaign runner: Figures 4, 5, 6 and the reaction experiment of section V-E (paper).

    uv run python -m drsir.experiments.campaign run --profile quick --backend sim
    uv run python -m drsir.experiments.campaign run --profile standard --backend mininet --yes
    uv run python -m drsir.experiments.campaign report runs/campaign-standard-mininet

Resumable: every finished unit is saved in <campaign>/units/<id>.json and skipped on re-run.
Seeded: every unit uses profile.seed. The full resolved configuration of every unit is saved
with it. The duration estimate is printed before anything starts.
Units:
  perf      (topology, matrix, algorithm): warm-up cycles, then measured cycles; metrics from the
            controller's view (as in the paper) plus end-to-end ground truth (receivers / model)
  failure   (topology, algorithm): link failures on the peak matrix, reaction times
  resources CPU and memory of the knowledge process (Fig. 6), sampled during the perf units of
            the listed algorithms on the listed topology (Mininet only)
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import statistics
import sys
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional

from drsir.config import REPO_ROOT, load_config, resolve_path
from drsir.repositories.store import atomic_write_json, read_json
from drsir.topology.traffic import list_matrices

PEAK_TM = {"geant23": "TM-11", "ba48": "TM-10"}
STARTUP_S = {"mininet": {"geant23": 20.0, "ba48": 30.0, "debug8": 10.0}}
ALGO_LABEL = {"drsir": "DRSIR", "drsir_onehot": "DRSIR one-hot (amélioration)", "rsir": "RSIR",
              "dijkstra_delay": "Dijkstra_delay", "dijkstra_loss": "Dijkstra_loss", "dijkstra_bw": "Dijkstra_bw",
              "dijkstra_comp": "Dijkstra_comp", "dijkstra_hops": "Dijkstra_hops"}


def load_profile(name: str) -> Dict[str, Any]:
    import yaml

    with open(os.path.join(REPO_ROOT, "config", "profiles", name + ".yaml")) as fh:
        return yaml.safe_load(fh)


def plan(profile: Dict[str, Any]) -> List[Dict[str, Any]]:
    units = []
    for topo, tcfg in profile["topologies"].items():
        tms = list_matrices(REPO_ROOT, topo) if tcfg["tms"] == "all" else list(tcfg["tms"])
        meas = int(tcfg.get("measure_cycles", profile["measure_cycles"]))
        for tm in tms:
            for algo in profile["algorithms"]:
                units.append({"id": "perf-%s-%s-%s" % (topo, tm, algo), "kind": "perf", "topology": topo, "tm": tm,
                              "algorithm": algo, "warmup": int(profile["warmup_cycles"]), "measure": meas})
        f = profile.get("failures")
        if f and f.get("count"):
            for algo in f["algorithms"]:
                units.append({"id": "failure-%s-%s" % (topo, algo), "kind": "failure", "topology": topo,
                              "tm": PEAK_TM[topo] if f.get("tm", "peak") == "peak" else f["tm"],
                              "algorithm": algo, "count": int(f["count"]), "warmup": 1})
    return units


def estimate_s(units: List[Dict[str, Any]], backend: str, t_mon: float = 10.0) -> float:
    if backend == "sim":
        per_cycle = {"geant23": 0.7, "ba48": 1.6, "debug8": 0.3}
        total = 0.0
        for u in units:
            n = u["warmup"] + (u["measure"] if u["kind"] == "perf" else 3 * u["count"])
            total += n * per_cycle.get(u["topology"], 1.0) * (3 if u["algorithm"] == "rsir" and u["topology"] == "ba48" else 1)
        return total
    total = 0.0
    for u in units:
        start = STARTUP_S["mininet"].get(u["topology"], 20.0)
        if u["kind"] == "perf":
            total += start + (u["warmup"] + u["measure"] + 1) * t_mon
        else:
            total += start + (u["warmup"] + 1) * t_mon + u["count"] * (2 * t_mon + 8)
    return total


# ----------------------------------------------------------------------------- resource sampling
class ResourceSampler(threading.Thread):
    """Samples CPU % (of one core) and RSS of the knowledge process every second (Fig. 6)."""

    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.samples: List[Dict[str, float]] = []
        self.stop_ev = threading.Event()

    def run(self) -> None:
        import psutil

        from drsir import launcher

        proc = None
        while not self.stop_ev.is_set():
            if proc is None:
                pid = (read_json(launcher.STACK) or {}).get("pids", {}).get("knowledge")
                if pid:
                    try:
                        proc = psutil.Process(pid)
                        proc.cpu_percent(None)
                    except psutil.Error:
                        proc = None
            else:
                try:
                    self.samples.append({"t": time.time(), "cpu_percent": proc.cpu_percent(None),
                                         "rss_mb": proc.memory_info().rss / 2 ** 20,
                                         "mem_percent": proc.memory_percent()})
                except psutil.Error:
                    proc = None
            self.stop_ev.wait(1.0)

    def summary(self) -> Dict[str, float]:
        s = self.samples[5:] or self.samples      # skip start-up
        if not s:
            return {}
        return {"cpu_percent_mean": statistics.mean(x["cpu_percent"] for x in s),
                "cpu_percent_max": max(x["cpu_percent"] for x in s),
                "rss_mb_mean": statistics.mean(x["rss_mb"] for x in s),
                "rss_mb_max": max(x["rss_mb"] for x in s),
                "mem_percent_mean": statistics.mean(x["mem_percent"] for x in s), "n": len(s)}


# ----------------------------------------------------------------------------- unit runners
def _cfg(unit: Dict[str, Any], backend: str, seed: int) -> Dict[str, Any]:
    return load_config(overrides=["backend=%s" % backend, "topology=%s" % unit["topology"],
                                  "algorithm=%s" % unit["algorithm"], "seed=%d" % seed] + list(unit.get("set", [])))


def _aggregate(cycles: List[Dict[str, Any]]) -> Dict[str, float]:
    keys = ["mean_delay_ms", "mean_loss", "mean_throughput_mbps", "mean_stretch", "t_lear", "t_inst", "t_proc"]
    out = {}
    for k in keys:
        vals = [c[k] for c in cycles if c.get(k) is not None]
        out[k] = statistics.mean(vals) if vals else None
    out["n_changed_mean"] = statistics.mean(c.get("n_changed") or 0 for c in cycles) if cycles else None
    return out


def run_perf_sim(unit: Dict[str, Any], seed: int) -> Dict[str, Any]:
    from drsir.cli import build_demands
    from drsir.knowledge.service import KnowledgeService
    from drsir.repositories.store import Repositories
    from drsir.topology.model import load_topology
    from drsir.topology.sim_backend import SimControlPlane

    cfg = _cfg(unit, "sim", seed)
    topo = load_topology(unit["topology"], REPO_ROOT).scaled(float(cfg["traffic"]["scale"]))
    with tempfile.TemporaryDirectory() as tmp:
        repos = Repositories(tmp)
        cp, ks = SimControlPlane(cfg, topo, repos), KnowledgeService(cfg, repos)
        cp.bootstrap()
        demands = build_demands(cfg, topo, unit["tm"])
        cycles, off, dlv, dly = [], 0.0, 0.0, 0.0
        for i in range(unit["warmup"] + unit["measure"]):
            nd = cp.monitor_cycle(demands)
            s = ks.handle(nd)
            st = cp.poll_routes() or {}
            s["t_inst"] = st.get("t_inst")
            if i >= unit["warmup"]:
                cycles.append(s)
                for f in cp.net.last_flow.values():
                    off += f["offered_mbps"]
                    dlv += f["delivered_mbps"]
                    if f["delivered_mbps"] > 0:
                        dly += f["delivered_mbps"] * f["delay_ms"]
    row = _aggregate(cycles)
    row.update({"e2e_loss": 1 - dlv / off if off else None, "e2e_delay_ms": dly / dlv if dlv else None,
                "offered_mbps": sum(demands.values()), "cycles": len(cycles), "scale": cfg["traffic"]["scale"]})
    return {"row": row, "cycles": cycles, "config": cfg}


def _receiver_truth(run_dir: str) -> Dict[str, Optional[float]]:
    import glob

    pk = ex = 0
    dsum = 0.0
    for f in glob.glob(os.path.join(run_dir, "traffic", "recv_h*.json")):
        d = read_json(f) or {}
        for s in d.get("sources", {}).values():
            pk += s["packets"]
            ex += s["max_seq"] - s["first_seq"] + 1
            dsum += s["delay_sum_ms"]
    return {"e2e_loss": 1 - pk / ex if ex else None, "e2e_delay_ms": dsum / pk if pk else None}


def run_mininet(unit: Dict[str, Any], seed: int, failures: int, sample: bool) -> Dict[str, Any]:
    from drsir.experiments.closed_loop import run as closed_loop

    sampler = ResourceSampler() if sample else None
    if sampler:
        sampler.start()
    cycles_needed = unit["warmup"] + (unit["measure"] if unit["kind"] == "perf" else 0)
    args = argparse.Namespace(backend="mininet", topology=unit["topology"], algorithm=unit["algorithm"],
                              tm=unit["tm"], cycles=max(1, cycles_needed), failures=failures, post_cycles=0,
                              run_dir=None, set=["seed=%d" % seed] + list(unit.get("set", [])), keep=False)
    try:
        rep = closed_loop(args)
    finally:
        if sampler:
            sampler.stop_ev.set()
            sampler.join()
    cfg = read_json(os.path.join(rep["run_dir"], "config.resolved.json"))
    out: Dict[str, Any] = {"run_dir": rep["run_dir"], "config": cfg}
    if unit["kind"] == "perf":
        cycles = [c for c in rep.get("cycles", []) if c["trigger"] == "periodic"][unit["warmup"]:]
        row = _aggregate(cycles)
        row.update(_receiver_truth(rep["run_dir"]))
        tm_doc = read_json(os.path.join(REPO_ROOT, "data", "tms", unit["topology"], unit["tm"] + ".json"))
        from drsir.topology.traffic import resolve_tm_scale

        row["offered_mbps"] = sum(d[2] for d in tm_doc["demands"]) * resolve_tm_scale(cfg, unit["topology"]) \
            * float(cfg["traffic"]["scale"])
        row["cycles"] = len(cycles)
        row["scale"] = cfg["traffic"]["scale"]
        out.update({"row": row, "cycles": cycles})
    else:
        out["reactions"] = rep["reactions"]
    if sampler:
        out["resources"] = sampler.summary()
    return out


def run_failure_sim(unit: Dict[str, Any], seed: int) -> Dict[str, Any]:
    import networkx as nx

    from drsir.cli import build_demands
    from drsir.knowledge.service import KnowledgeService
    from drsir.repositories.store import Repositories
    from drsir.topology.model import load_topology
    from drsir.topology.sim_backend import SimControlPlane

    cfg = _cfg(unit, "sim", seed)
    topo = load_topology(unit["topology"], REPO_ROOT).scaled(float(cfg["traffic"]["scale"]))
    reactions = []
    with tempfile.TemporaryDirectory() as tmp:
        repos = Repositories(tmp)
        cp, ks = SimControlPlane(cfg, topo, repos), KnowledgeService(cfg, repos)
        cp.bootstrap()
        demands = build_demands(cfg, topo, unit["tm"])

        def cycle():
            ks.handle(cp.monitor_cycle(demands))
            cp.poll_routes()

        for _ in range(unit["warmup"] + 1):
            cycle()
        failed = set()
        g = nx.Graph(topo.links())
        for _ in range(unit["count"]):
            ps = repos.read_path_state()
            load = {}
            for k, m in ps["links"].items():
                u, v = map(int, k.split("-"))
                key = (min(u, v), max(u, v))
                load[key] = max(load.get(key, 0), m["bwu_mbps"] / m["capacity_mbps"])
            link = next(l for l in sorted(topo.links(), key=lambda l: -load.get(l, 0))
                        if l not in failed and nx.is_connected(nx.restricted_view(g, [], [l])))
            failed.add(link)
            for up in (False, True):
                nd = cp.set_link(link[0], link[1], up)
                s = ks.handle(nd, trigger="topology_change")
                st = cp.poll_routes() or {}
                ch = nd["change_event"]
                reactions.append({"link": list(link), "change": ch["kind"], "t_chad": ch["t_chad"],
                                  "t_proc": s["t_proc"], "t_lear": s["t_lear"], "t_inst": st.get("t_inst"),
                                  "total": ch["t_chad"] + s["t_proc"] + s["t_lear"] + (st.get("t_inst") or 0),
                                  "n_changed": s["n_changed"], "simulated_timing": True})
                cycle()
    return {"reactions": [{"link": r["link"], "down" if "down" in r["change"] else "up": r} for r in reactions],
            "config": cfg}


# ----------------------------------------------------------------------------- driver
def run_campaign(args: argparse.Namespace) -> int:
    profile = load_profile(args.profile)
    units = plan(profile)
    cdir = args.dir or os.path.join(REPO_ROOT, "runs", "campaign-%s-%s" % (profile["name"], args.backend))
    os.makedirs(os.path.join(cdir, "units"), exist_ok=True)
    atomic_write_json(os.path.join(cdir, "campaign.json"), {"profile": profile, "backend": args.backend,
                                                             "units": units, "label": "SIMULÉ" if args.backend == "sim" else "MININET"})
    todo = [u for u in units if not os.path.exists(os.path.join(cdir, "units", u["id"] + ".json"))]
    est = estimate_s(todo, args.backend)
    print("campaign %s on %s: %d units (%d to do), estimated %.1f h (%.0f min)" % (
        profile["name"], args.backend, len(units), len(todo), est / 3600, est / 60), flush=True)
    if args.dry_run:
        return 0
    if args.backend == "mininet" and not args.yes:
        print("re-run with --yes to start")
        return 0
    res = profile.get("resources") or {}
    t0 = time.time()
    for i, u in enumerate(todo, 1):
        t_u = time.time()
        print("[%d/%d] %s ..." % (i, len(todo), u["id"]), flush=True)
        try:
            if args.backend == "sim":
                out = run_perf_sim(u, profile["seed"]) if u["kind"] == "perf" else run_failure_sim(u, profile["seed"])
            else:
                sample = u["kind"] == "perf" and u["topology"] == res.get("topology") \
                    and u["algorithm"] in res.get("algorithms", [])
                out = run_mininet(u, profile["seed"], u.get("count", 0) if u["kind"] == "failure" else 0, sample)
        except Exception as exc:  # noqa: BLE001 - record and continue with the next unit
            import traceback

            traceback.print_exc()
            print("   FAILED: %s" % exc, flush=True)
            continue
        out.update({"unit": u, "backend": args.backend, "duration_s": time.time() - t_u, "finished": time.time()})
        atomic_write_json(os.path.join(cdir, "units", u["id"] + ".json"), out)
        r = out.get("row")
        if r:
            print("   delay %.3f ms  loss %.4f  thr %.3f Mbps  stretch %.3f  e2e loss %s  (%.0f s)" % (
                r["mean_delay_ms"] or 0, r["mean_loss"] or 0, r["mean_throughput_mbps"] or 0,
                r["mean_stretch"] or 0, "%.4f" % r["e2e_loss"] if r.get("e2e_loss") is not None else "-",
                out["duration_s"]), flush=True)
        left = estimate_s(todo[i:], args.backend)
        print("   elapsed %.0f min, about %.0f min left" % ((time.time() - t0) / 60, left / 60), flush=True)
    from drsir.experiments.campaign_report import build_report

    build_report(cdir)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="drsir.experiments.campaign")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--profile", default="quick", choices=["quick", "standard", "full"])
    r.add_argument("--backend", default="sim", choices=["sim", "mininet"])
    r.add_argument("--dir")
    r.add_argument("--yes", action="store_true", help="start a Mininet campaign without asking")
    r.add_argument("--dry-run", action="store_true", help="print the plan and the estimate only")
    r.set_defaults(func=run_campaign)
    p = sub.add_parser("report")
    p.add_argument("dir")
    p.set_defaults(func=lambda a: __import__("drsir.experiments.campaign_report", fromlist=["x"]).build_report(a.dir) or 0)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
