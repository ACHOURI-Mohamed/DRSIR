"""Hyperparameter sweep reproducing the paper's Fig. 2 (a-h).

Protocol (paper V-D and authors' test_drl.py): Algorithm 1 is trained on a STATIC
reward table built from one path-state snapshot. Each setting runs 200 episodes x 30
steps, repeated with different seeds (authors: 33 repeats, default here: 10); the
reward per episode is the sum of the 30 step costs, averaged over repeats.
One parameter varies at a time; the others keep the Table I values.

The snapshot comes from the simulator (labelled SIMULATED) unless --snapshot points to
a path_state.json recorded on Mininet.

Extra column not in the paper: `excess_cost`, the mean over pairs of
R(pair, chosen path) - min_a R(pair, a). The optimum is exact because the next state
does not depend on the action, so the best action is the cheapest path of each pair.

    uv run python -m drsir.experiments.sweep --topology geant23 --tm TM-11 --repeats 10
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import os
import sys
import time
from multiprocessing import Pool
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from drsir.config import REPO_ROOT, load_config, resolve_path, save_resolved

SWEEP: List[Tuple[str, str, str, List[Any]]] = [
    # (panel, config key, label, values) - first value of each list is NOT necessarily the default
    ("a", "dqn.hidden_layers", "hls", [1, 2, 3, 4]),
    ("c", "dqn.neurons", "neu", [50, 150, 300]),
    ("d", "dqn.gamma", "γ", [0.1, 0.5, 0.9]),
    ("e", "dqn.rss", "rss", [100, 400, 900]),
    ("f", "dqn.eps_decr", "decr", [1 / 400, 1 / 1000, 1 / 2000]),
    ("g", "dqn.batch_size", "bs", [15, 30, 45]),
    ("h", "dqn.tup", "tup", [100, 300, 500]),
]
SMOOTH = 10  # moving-average window (episodes) used in the plots only; raw values are in sweep_raw.csv
CONVERGENCE_EPISODE = 60  # paper: reward stops decreasing significantly after ~episode 60
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]  # validated categorical slots 1-4 (light)
STYLES = ["-", "--", "-.", ":"]                         # secondary encoding for CVD / print


def make_snapshot(cfg: Dict[str, Any], topology: str, tm: str, cycles: int = 3) -> Dict[str, Any]:
    """Run the sim with hop-count routing for a few cycles and return the last path-state document."""
    from drsir.cli import build_demands
    from drsir.knowledge.service import KnowledgeService
    from drsir.repositories.store import Repositories
    from drsir.topology.model import load_topology
    from drsir.topology.sim_backend import SimControlPlane
    import tempfile

    c = json.loads(json.dumps(cfg))
    c["topology"], c["algorithm"] = topology, "dijkstra_hops"
    from drsir.config import resolve_scale

    resolve_scale(c)
    topo = load_topology(topology, REPO_ROOT).scaled(float(c["traffic"]["scale"]))
    with tempfile.TemporaryDirectory() as tmp:
        repos = Repositories(tmp)
        cp, ks = SimControlPlane(c, topo, repos), KnowledgeService(c, repos)
        cp.bootstrap()
        demands = build_demands(c, topo, tm)
        for _ in range(cycles):
            ks.handle(cp.monitor_cycle(demands))
            cp.poll_routes()
        return repos.read_path_state()


def _run_one(job: Tuple[Dict[str, Any], Dict[str, Any], str, Any, int, int]) -> Dict[str, Any]:
    cfg, ps, key, value, repeat, episodes = job
    import torch

    torch.set_num_threads(1)
    from drsir.config import deep_merge, parse_override
    from drsir.routing.environment import Environment
    from drsir.routing.routing_module import RoutingModule

    c = deep_merge(cfg, parse_override("%s=%s" % (key, json.dumps(value))))
    t0 = time.perf_counter()
    _routes, info = RoutingModule(c, episodes=episodes, seed=1000 + repeat).run_algorithm1(ps)
    wall = time.perf_counter() - t0
    env = Environment(ps, c, np.random.default_rng(0))
    costs = np.where(env.valid, env.rewards, np.nan)
    best = np.nanmin(costs, axis=1)
    chosen = np.array([info["q_values"]["%d-%d" % s]["chosen"] for s in env.states])
    picked = env.rewards[np.arange(env.n_states), chosen]
    return {"key": key, "value": value, "repeat": repeat, "wall_s": wall,
            "rewards": [e["reward"] for e in info["training"]],
            "durations": [e["duration_s"] for e in info["training"]],
            "epsilon": [e["epsilon"] for e in info["training"]],
            "loss": [e["loss"] for e in info["training"]],
            "excess_cost": float(np.mean(picked - best)),
            "optimal_rate": float(np.mean(picked == best)),
            "distinct_actions": int(len(set(chosen.tolist())))}


def run_sweep(cfg: Dict[str, Any], ps: Dict[str, Any], repeats: int, episodes: int, workers: int,
              out_dir: str, only: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    jobs = []
    for _panel, key, _label, values in SWEEP:
        if only and key not in only:
            continue
        for v in values:
            for r in range(repeats):
                jobs.append((cfg, ps, key, v, r, episodes))
    print("sweep: %d runs (%d repeats x %d episodes), %d workers" % (len(jobs), repeats, episodes, workers))
    t0 = time.time()
    results = []
    with Pool(workers) as pool:
        for i, res in enumerate(pool.imap_unordered(_run_one, jobs), 1):
            results.append(res)
            if i % max(1, len(jobs) // 10) == 0:
                print("  %d/%d runs, %.0f s" % (i, len(jobs), time.time() - t0), flush=True)
    write_outputs(results, out_dir)
    return results


def write_outputs(results: List[Dict[str, Any]], out_dir: str) -> None:
    with open(os.path.join(out_dir, "sweep_raw.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["param", "value", "repeat", "episode", "reward", "cum_time_s", "epsilon", "loss"])
        for r in sorted(results, key=lambda x: (x["key"], str(x["value"]), x["repeat"])):
            cum = np.cumsum(r["durations"])
            for ep, (rew, t, e, l) in enumerate(zip(r["rewards"], cum, r["epsilon"], r["loss"])):
                w.writerow([r["key"], r["value"], r["repeat"], ep, rew, t, e, "" if l is None else l])
    summary = []
    for _panel, key, label, values in SWEEP:
        for v in values:
            rs = [r for r in results if r["key"] == key and r["value"] == v]
            if not rs:
                continue
            rew = np.array([r["rewards"] for r in rs])
            t60 = [float(np.sum(r["durations"][:CONVERGENCE_EPISODE])) for r in rs]
            summary.append({"param": key, "label": label, "value": v, "repeats": len(rs),
                            "reward_first10": float(rew[:, :10].mean()), "reward_last50": float(rew[:, -50:].mean()),
                            "time_to_ep60_s": float(np.mean(t60)), "time_to_ep60_sd": float(np.std(t60)),
                            "wall_s": float(np.mean([r["wall_s"] for r in rs])),
                            "excess_cost": float(np.mean([r["excess_cost"] for r in rs])),
                            "optimal_rate": float(np.mean([r["optimal_rate"] for r in rs])),
                            "distinct_actions": float(np.mean([r["distinct_actions"] for r in rs]))})
    with open(os.path.join(out_dir, "sweep_summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary[0].keys()))
        w.writeheader()
        w.writerows(summary)
    plot_fig2(results, summary, out_dir)


def load_results(out_dir: str) -> List[Dict[str, Any]]:
    """Rebuild per-run results from sweep_raw.csv (for --replot)."""
    runs: Dict[Tuple[str, str, int], Dict[str, Any]] = {}
    with open(os.path.join(out_dir, "sweep_raw.csv")) as fh:
        for row in csv.DictReader(fh):
            k = (row["param"], row["value"], int(row["repeat"]))
            r = runs.setdefault(k, {"key": k[0], "value": json.loads(k[1]), "repeat": k[2], "rewards": [],
                                    "cum": [], "epsilon": [], "loss": []})
            r["rewards"].append(float(row["reward"]))
            r["cum"].append(float(row["cum_time_s"]))
    for r in runs.values():
        r["durations"] = list(np.diff([0.0] + r["cum"]))
    return list(runs.values())


def _fmt(key: str, v: Any) -> str:
    if key == "dqn.eps_decr":
        return "1/%d" % round(1 / v)
    return str(v)


def plot_fig2(results: List[Dict[str, Any]], summary: List[Dict[str, Any]], out_dir: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#52514e", "axes.labelcolor": "#0b0b0b",
                         "xtick.color": "#52514e", "ytick.color": "#52514e", "axes.spines.top": False,
                         "axes.spines.right": False, "figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb"})
    meta = json.load(open(os.path.join(out_dir, "meta.json")))
    tag = "%s, %s, %s - %s" % (meta["topology"], meta["tm"], meta["state_encoding"], meta["label"])
    panels = [("a", "dqn.hidden_layers", "hls")] + [(p, k, l) for p, k, l, _ in SWEEP[1:]]
    fig, axes = plt.subplots(4, 2, figsize=(11, 13))
    axes = axes.ravel()
    order = ["a", "b", "c", "d", "e", "f", "g", "h"]
    for panel, key, label in panels:
        ax = axes[order.index(panel)]
        values = next(vals for _p, k, _l, vals in SWEEP if k == key)
        for i, v in enumerate(values):
            rs = [r for r in results if r["key"] == key and r["value"] == v]
            if not rs:
                continue
            mean = np.array([r["rewards"] for r in rs]).mean(axis=0)
            smooth = np.convolve(mean, np.ones(SMOOTH) / SMOOTH, mode="valid")
            ax.plot(np.arange(SMOOTH, len(mean) + 1), smooth, color=PALETTE[i], ls=STYLES[i], lw=1.8,
                    label="%s = %s" % (label, _fmt(key, v)))
        ax.set_title("(%s) %s" % (panel, label), loc="left", fontsize=11)
        ax.set_xlabel("Épisode")
        ax.set_ylabel("Coût cumulé par épisode")
        ax.grid(axis="y", color="#e4e3df", lw=0.6)
        ax.legend(frameon=False, fontsize=8)
    # (b) time until convergence (episode 60) versus hidden layers
    ax = axes[1]
    rows = [s for s in summary if s["param"] == "dqn.hidden_layers"]
    if rows:
        x = np.arange(len(rows))
        ax.bar(x, [s["time_to_ep60_s"] for s in rows], yerr=[s["time_to_ep60_sd"] for s in rows],
               color=PALETTE[0], width=0.55, capsize=3, error_kw={"elinewidth": 1, "ecolor": "#52514e"})
        for xi, s in zip(x, rows):
            ax.text(xi, s["time_to_ep60_s"] + s["time_to_ep60_sd"], "%.2f s" % s["time_to_ep60_s"],
                    ha="center", va="bottom", fontsize=8, color="#0b0b0b")
        ax.set_xticks(x, ["hls = %d" % s["value"] for s in rows])
        ax.set_ylabel("Temps jusqu'à l'épisode %d (s)" % CONVERGENCE_EPISODE)
        ax.set_title("(b) temps de convergence vs hls", loc="left", fontsize=11)
        ax.grid(axis="y", color="#e4e3df", lw=0.6)
    n_rep = max(r["repeat"] for r in results) + 1
    fig.suptitle("Fig. 2 reproduite : coût par épisode, moyenne de %d répétitions, moyenne glissante sur %d épisodes\n%s"
                 % (n_rep, SMOOTH, tag), fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(os.path.join(out_dir, "fig2.png"), dpi=130)
    plt.close(fig)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Fig. 2 hyperparameter sweep")
    ap.add_argument("--topology", default="geant23")
    ap.add_argument("--tm", default=None, help="TM-HH, or uniform:<Mbps> (default: TM-11, or uniform:0.5 on debug8)")
    ap.add_argument("--repeats", type=int, default=10)
    ap.add_argument("--episodes", type=int, default=None, help="default: dqn.tuning_episodes (200)")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--snapshot", help="path_state.json to use instead of a simulated snapshot")
    ap.add_argument("--only", action="append", help="restrict to config key(s), e.g. dqn.gamma")
    ap.add_argument("--set", action="append", help="config override, e.g. dqn.state_encoding=onehot")
    ap.add_argument("--out")
    ap.add_argument("--replot", help="regenerate fig2.png from an existing sweep directory")
    args = ap.parse_args(argv)
    if args.replot:
        results = load_results(args.replot)
        with open(os.path.join(args.replot, "sweep_summary.csv")) as fh:
            summary = [{**r, "value": json.loads(r["value"]), "time_to_ep60_s": float(r["time_to_ep60_s"]),
                        "time_to_ep60_sd": float(r["time_to_ep60_sd"])} for r in csv.DictReader(fh)]
        plot_fig2(results, summary, args.replot)
        return 0
    cfg = load_config(overrides=args.set or [])
    tm = args.tm or ("uniform:0.5" if args.topology == "debug8" else "TM-11")
    episodes = args.episodes or int(cfg["dqn"]["tuning_episodes"])
    if args.snapshot:
        ps, label = json.load(open(args.snapshot)), "snapshot " + os.path.basename(args.snapshot)
        label += " (%s)" % ("SIMULÉ" if ps.get("backend") == "sim" else str(ps.get("backend")))
    else:
        ps, label = make_snapshot(cfg, args.topology, tm), "SIMULÉ"
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = args.out or os.path.join(resolve_path(cfg, "runs_dir"), "sweep-%s-%s-%s" % (
        stamp, args.topology, cfg["dqn"]["state_encoding"]))
    os.makedirs(out, exist_ok=True)
    json.dump(ps, open(os.path.join(out, "snapshot_path_state.json"), "w"))
    save_resolved(cfg, os.path.join(out, "config.resolved.json"))
    json.dump({"topology": args.topology, "tm": tm, "episodes": episodes, "repeats": args.repeats,
               "state_encoding": cfg["dqn"]["state_encoding"], "label": label,
               "steps_per_episode": cfg["dqn"]["steps_per_episode"]},
              open(os.path.join(out, "meta.json"), "w"), indent=1)
    t0 = time.time()
    run_sweep(cfg, ps, args.repeats, episodes, args.workers, out, args.only)
    print("done in %.0f s -> %s" % (time.time() - t0, out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
