"""Diagnostics requested after the standard campaign (results in docs/results/investigation/).

    uv run python -m drsir.experiments.investigate traffic
    uv run python -m drsir.experiments.investigate dqn --snapshot <run>/repos/path_state.json
    uv run python -m drsir.experiments.investigate churn --snapshot <run>/repos/path_state.json
    uv run python -m drsir.experiments.investigate bias <run_dir> [<run_dir> ...]
    uv run python -m drsir.experiments.investigate reaction <campaign_dir>

traffic   offered load against capacity per topology and hour; mean and max link utilisation
          under hop-count routing (analytic: demands routed on the BFS shortest paths that the
          controller bootstraps), for the current scaling and the proposed rule.
dqn       Algorithm 1 on one path-state snapshot, several seeds and agent variants: histogram of the
          selected path index, spread of Q-values across states, excess cost against the exact
          optimum, and the 'random index' / 'best single fixed index' references.
churn     pairs whose selected path differs between two runs of Algorithm 1 on the SAME snapshot,
          for cold start with a per-cycle seed, cold start with a fixed seed, and warm start.
bias      controller-view loss against the loss the routes really suffer, and how many per-pair
          optimal paths change if the loss term of the reward is removed.
reaction  t_chad, t_proc, t_lear, t_inst per topology, detection source and training steps.
e2e-check (Mininet) offered against delivered packets with the sender counters: (a) a flow whose
          path crosses a failed link that is never repaired (debug8, no knowledge process)
          must count as 100 % loss; (b) Dijkstra_bw re-run at the peak matrix of both topologies.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import statistics
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from drsir.config import REPO_ROOT, load_config
from drsir.repositories.store import atomic_write_json, read_json, read_jsonl, split_pair

OUT = os.path.join(REPO_ROOT, "docs", "results", "investigation")
Pair = Tuple[int, int]


def _out(name: str) -> str:
    os.makedirs(OUT, exist_ok=True)
    return os.path.join(OUT, name)


def _write_csv(name: str, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    keys: List[str] = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(_out(name), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()})


# ============================================================================ traffic calibration
def traffic_table(topology: str, tm_scale: float) -> List[Dict[str, Any]]:
    """Rows per hour at scale 1 (traffic.scale multiplies capacities and traffic together, so
    utilisations do not depend on it)."""
    from drsir.topology.model import load_topology
    from drsir.topology.traffic import hop_utilisation, list_matrices, load_matrix, scaled_demands

    topo = load_topology(topology, REPO_ROOT)
    cap_total = sum(2 * topo.link_capacity(a, b) for a, b in topo.links())
    rows = []
    for tm in list_matrices(REPO_ROOT, topology):
        demands = scaled_demands(load_matrix(REPO_ROOT, topology, tm), tm_scale, 1.0)
        util = hop_utilisation(topo, demands)
        u = sorted(util.values())
        rows.append({"topology": topology, "tm": tm, "tm_scale": tm_scale, "flows": len(demands),
                     "offered_mbps": sum(demands.values()), "capacity_mbps": cap_total,
                     "offered_over_capacity": sum(demands.values()) / cap_total,
                     "mean_util_hops": statistics.mean(u), "max_util_hops": u[-1],
                     "p90_util_hops": u[int(0.9 * (len(u) - 1))],
                     "links_over_100pct": sum(x > 1.0 for x in u), "n_directed_links": len(u)})
    return rows


def cmd_traffic(args: argparse.Namespace) -> int:
    from drsir.topology.traffic import resolve_tm_scale

    out_rows = []
    for topology in ("geant23", "ba48"):
        scales = {}
        for label in ("authors", "peak_hops"):
            cfg = load_config(overrides=["topology=%s" % topology, "traffic.calibration=%s" % label])
            scales[label] = resolve_tm_scale(cfg, topology)
            for r in traffic_table(topology, scales[label]):
                r["calibration"] = label
                out_rows.append(r)
        print("%s: tm_scale authors %.6g -> peak_hops %.6g (x%.3f)" % (
            topology, scales["authors"], scales["peak_hops"], scales["peak_hops"] / scales["authors"]))
    _write_csv("traffic_calibration.csv", out_rows)
    for topology in ("geant23", "ba48"):
        print("\n%s (utilisation under hop-count routing, scale-independent)" % topology)
        print("%-6s %-10s %10s %8s %8s %8s %8s %6s" % ("TM", "calib", "offered", "off/cap", "mean_u", "p90_u",
                                                     "max_u", ">100%"))
        for r in out_rows:
            if r["topology"] == topology:
                print("%-6s %-10s %10.1f %8.3f %8.3f %8.3f %8.3f %6d" % (
                    r["tm"], r["calibration"], r["offered_mbps"], r["offered_over_capacity"], r["mean_util_hops"],
                    r["p90_util_hops"], r["max_util_hops"], r["links_over_100pct"]))
    return 0


# ============================================================================ DQN agent
AGENT_VARIANTS: Dict[str, List[str]] = {
    # campaign v1: index/(n-1), report epsilon schedule, every transition stored
    "v1_ours_scaled": ["dqn.state_encoding=scalar", "dqn.eps_schedule=report", "dqn.store_last_transition=true"],
    # authors' DRL_paths_threading.py + agent.py: raw index, eps = min(1, 2 - steps/400), last transition dropped
    "authors": ["dqn.state_encoding=scalar_raw", "dqn.eps_schedule=authors", "dqn.store_last_transition=false"],
    # one factor at a time
    "authors_scaled_input": ["dqn.state_encoding=scalar", "dqn.eps_schedule=authors",
                             "dqn.store_last_transition=false"],
    "authors_target_bug": ["dqn.state_encoding=scalar_raw", "dqn.eps_schedule=authors",
                           "dqn.store_last_transition=false", "dqn.target_sync=false"],
    "authors_onehot_200": ["dqn.state_encoding=onehot", "dqn.eps_schedule=authors",
                           "dqn.store_last_transition=false", "dqn.episodes=200"],
}


def cost_matrix(ps: Dict[str, Any], cfg: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray]:
    """Reward (cost) table and validity mask exactly as the Environment builds them."""
    from drsir.routing.environment import Environment

    env = Environment(ps, cfg, np.random.default_rng(0))
    return env.rewards.copy(), env.valid.copy()


def references(cost: np.ndarray, valid: np.ndarray) -> Dict[str, Any]:
    """Exact references: optimum, uniform random index, every single fixed index."""
    c = np.where(valid, cost, np.nan)
    best = np.nanmin(c, axis=1)
    rand_excess = float(np.mean(np.nanmean(c, axis=1) - best))
    fixed = []
    for j in range(cost.shape[1]):
        col = np.where(valid[:, j], cost[:, j], np.nan)
        # a pair without path j keeps its last valid path (same rule as a fixed-index router)
        last = np.array([c[i, np.flatnonzero(valid[i])[-1]] for i in range(len(c))])
        col = np.where(np.isnan(col), last, col)
        fixed.append(float(np.mean(col - best)))
    j_best = int(np.argmin(fixed))
    opt_idx = np.nanargmin(c, axis=1)
    return {"optimum_excess": 0.0, "random_index_excess": rand_excess, "fixed_index_excess": fixed,
            "best_fixed_index": j_best, "best_fixed_index_excess": fixed[j_best],
            "optimal_index_hist": np.bincount(opt_idx, minlength=cost.shape[1]).tolist(),
            "mean_optimal_cost": float(np.mean(best))}


def _dqn_job(job: Tuple[Dict[str, Any], Dict[str, Any], str, int]) -> Dict[str, Any]:
    import torch

    from drsir.routing.routing_module import RoutingModule

    torch.set_num_threads(1)
    cfg, ps, variant, seed = job
    routes, info = RoutingModule(cfg, {}, seed=seed).run_algorithm1(ps)
    keys = sorted(info["q_values"])
    q = np.array([[np.inf if x is None else x for x in info["q_values"][k]["q"]] for k in keys])
    cost = np.array([[np.nan if x is None else x for x in info["q_values"][k]["cost"]] for k in keys])
    chosen = np.array([info["q_values"][k]["chosen"] for k in keys])
    best = np.nanmin(cost, axis=1)
    qf = np.where(np.isfinite(q), q, np.nan)
    return {"variant": variant, "seed": seed, "chosen": chosen.tolist(),
            "excess": float(np.mean(cost[np.arange(len(chosen)), chosen] - best)),
            "distinct": int(len(set(chosen.tolist()))),
            # spread of Q across states: for each action, std over the 506 states; then averaged
            "q_std_across_states": float(np.nanmean(np.nanstd(qf, axis=0))),
            # spread of Q across actions within a state, averaged over states
            "q_range_within_state": float(np.nanmean(np.nanmax(qf, axis=1) - np.nanmin(qf, axis=1))),
            # what the cost table itself varies by, for comparison
            "cost_std_across_states": float(np.nanmean(np.nanstd(cost, axis=0))),
            "t_train": info["t_train"], "steps": info["steps"], "train_steps": info["train_steps"]}


def run_dqn_variants(ps: Dict[str, Any], variants: Sequence[str], seeds: int, workers: int,
                     extra: Sequence[str] = ()) -> List[Dict[str, Any]]:
    from multiprocessing import Pool

    jobs = []
    for v in variants:
        cfg = load_config(overrides=list(AGENT_VARIANTS[v]) + list(extra))
        for s in range(seeds):
            jobs.append((cfg, ps, v, 1000 + s))
    with Pool(workers) as pool:
        return pool.map(_dqn_job, jobs)


def _snapshot(args: argparse.Namespace) -> Tuple[Dict[str, Any], str]:
    if args.snapshot:
        return read_json(args.snapshot), "MININET:" + os.path.relpath(args.snapshot, REPO_ROOT)
    from drsir.experiments.sweep import make_snapshot

    return make_snapshot(load_config(), args.topology, args.tm), "SIMULÉ:%s/%s hop routing" % (args.topology, args.tm)


def cmd_dqn(args: argparse.Namespace) -> int:
    ps, source = _snapshot(args)
    cfg = load_config()
    cost, valid = cost_matrix(ps, cfg)
    ref = references(cost, valid)
    res = run_dqn_variants(ps, args.variants, args.seeds, args.workers)
    k = cost.shape[1]
    summary = []
    for v in args.variants:
        rs = [r for r in res if r["variant"] == v]
        hist = np.bincount(np.concatenate([r["chosen"] for r in rs]), minlength=k) / len(rs)
        summary.append({"variant": v, "runs": len(rs),
                        "excess_mean": statistics.mean(r["excess"] for r in rs),
                        "excess_min": min(r["excess"] for r in rs), "excess_max": max(r["excess"] for r in rs),
                        "distinct_mean": statistics.mean(r["distinct"] for r in rs),
                        "beats_random_runs": sum(r["excess"] < ref["random_index_excess"] for r in rs),
                        "beats_best_fixed_runs": sum(r["excess"] < ref["best_fixed_index_excess"] for r in rs),
                        "q_std_across_states": statistics.mean(r["q_std_across_states"] for r in rs),
                        "q_range_within_state": statistics.mean(r["q_range_within_state"] for r in rs),
                        "t_train": statistics.mean(r["t_train"] for r in rs),
                        "steps": rs[0]["steps"], "train_steps": rs[0]["train_steps"],
                        "hist_per_run": [round(x, 1) for x in hist.tolist()],
                        "dominant_index_per_run": [int(np.bincount(r["chosen"]).argmax()) for r in rs],
                        "dominant_share_per_run": [round(float(np.bincount(r["chosen"]).max()) / len(r["chosen"]), 3)
                                                   for r in rs]})
    out = {"source": source, "n_states": int(cost.shape[0]), "k": k, "references": ref,
           "cost_std_across_states": res[0]["cost_std_across_states"], "summary": summary,
           "runs": [{kk: vv for kk, vv in r.items() if kk != "chosen"} for r in res]}
    atomic_write_json(_out("dqn_%s.json" % args.tag), out)
    _plot_dqn(out, _out("dqn_%s.png" % args.tag))
    print("source: %s, %d states, k=%d" % (source, cost.shape[0], k))
    print("references (excess cost over the per-pair optimum): random index %.2f, best fixed index %d -> %.2f, "
          "index 0 -> %.2f" % (ref["random_index_excess"], ref["best_fixed_index"], ref["best_fixed_index_excess"],
                               ref["fixed_index_excess"][0]))
    for s in summary:
        print("%-22s excess %.2f [%.2f..%.2f]  distinct %.1f  beats random %d/%d  beats best fixed %d/%d  "
              "Q std across states %.2f  Q range in state %.1f  t %.2fs  steps %d (train %d)" % (
                  s["variant"], s["excess_mean"], s["excess_min"], s["excess_max"], s["distinct_mean"],
                  s["beats_random_runs"], s["runs"], s["beats_best_fixed_runs"], s["runs"], s["q_std_across_states"],
                  s["q_range_within_state"], s["t_train"], s["steps"], s["train_steps"]))
        print("    dominant index per run %s (share %s)" % (s["dominant_index_per_run"], s["dominant_share_per_run"]))
    print("cost table std across states (per action, averaged): %.2f" % out["cost_std_across_states"])
    return 0


def _plot_dqn(out: Dict[str, Any], path: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from drsir.experiments.campaign_report import PALETTE

    colors = PALETTE          # fixed order, one hue per variant (never cycled: at most 7 variants)
    k = out["k"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.4), gridspec_kw={"width_ratios": [3, 2]})
    ax = axes[0]
    series = [("optimum (par paire)", out["references"]["optimal_index_hist"], "#555555")]
    series += [(s["variant"], s["hist_per_run"], colors[i]) for i, s in enumerate(out["summary"])]
    w = 0.8 / len(series)
    for i, (label, h, c) in enumerate(series):
        ax.bar(np.arange(k) + (i - (len(series) - 1) / 2) * w, h, width=w * 0.9, color=c, label=label)
    ax.set_xlabel("indice du chemin choisi (0 = plus court)")
    ax.set_ylabel("paires (moyenne par exécution)")
    ax.set_title("Indice de chemin choisi sur les %d paires" % out["n_states"], loc="left", fontsize=11)
    ax.set_xticks(range(k))
    ax.legend(fontsize=8, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    ax = axes[1]
    ref = out["references"]
    labels = ["aléatoire", "meilleur indice fixe (%d)" % ref["best_fixed_index"]] + [s["variant"] for s in out["summary"]]
    vals = [ref["random_index_excess"], ref["best_fixed_index_excess"]] + [s["excess_mean"] for s in out["summary"]]
    cols = ["#999999", "#555555"] + [colors[i] for i in range(len(out["summary"]))]
    y = np.arange(len(vals))[::-1]
    ax.barh(y, vals, color=cols, height=0.6)
    for yi, v in zip(y, vals):
        ax.text(v, yi, " %.1f" % v, ha="left", va="center", fontsize=8)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8)
    ax.set_xlim(0, max(vals) * 1.15)
    ax.set_title("Surcoût moyen par paire (0 = optimum)", loc="left", fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle(out["source"], fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# ============================================================================ closed loop on the simulator
V1_AGENT = ["dqn.state_encoding=scalar", "dqn.eps_schedule=report", "dqn.store_last_transition=true"]


def _sim_job(job: Tuple[str, Dict[str, Any], int]) -> Dict[str, Any]:
    import torch

    from drsir.experiments.campaign import run_perf_sim

    torch.set_num_threads(1)
    label, unit, seed = job
    out = run_perf_sim(unit, seed)
    row = dict(out["row"])
    row.update({"label": label, "topology": unit["topology"], "tm": unit["tm"], "algorithm": unit["algorithm"],
                "seed": seed, "n_changed_per_cycle": [c.get("n_changed") for c in out["cycles"]]})
    return row


def simcheck_jobs(topology: str, tm: str, seeds: int, warmup: int, measure: int,
                  fixed: Sequence[int]) -> List[Tuple[str, Dict[str, Any], int]]:
    base = {"topology": topology, "tm": tm, "warmup": warmup, "measure": measure, "kind": "perf"}
    jobs = []
    for s in range(seeds):
        jobs.append(("drsir (auteurs)", dict(base, algorithm="drsir"), 100 + s))
        jobs.append(("drsir v1 (entrée [0,1])", dict(base, algorithm="drsir", set=V1_AGENT), 100 + s))
        jobs.append(("drsir one-hot", dict(base, algorithm="drsir_onehot"), 100 + s))
        jobs.append(("indice aléatoire", dict(base, algorithm="diag_random_index"), 100 + s))
    for j in fixed:
        jobs.append(("indice fixe %d" % j, dict(base, algorithm="diag_fixed_index", set=["diag.fixed_index=%d" % j]), 100))
    for a in ("dijkstra_hops", "rsir"):
        jobs.append((a, dict(base, algorithm=a), 100))
    return jobs


def cmd_simcheck(args: argparse.Namespace) -> int:
    from multiprocessing import Pool

    jobs = []
    for topology, tm in (x.split(":") for x in args.cases):
        jobs += simcheck_jobs(topology, tm, args.seeds, args.warmup, args.measure, range(args.k))
    with Pool(args.workers) as pool:
        rows = pool.map(_sim_job, jobs)
    flat = [{k: v for k, v in r.items() if k != "n_changed_per_cycle"} for r in rows]
    _write_csv("simcheck_%s.csv" % args.tag, flat)
    atomic_write_json(_out("simcheck_%s.json" % args.tag), {"label": "SIMULÉ", "rows": rows,
                                                             "warmup": args.warmup, "measure": args.measure})
    for topology, tm in (x.split(":") for x in args.cases):
        print("\nSIMULÉ %s %s (%d warm-up + %d measured cycles)" % (topology, tm, args.warmup, args.measure))
        print("%-26s %4s %9s %9s %9s %9s %8s %9s" % ("strategy", "n", "e2e_loss", "e2e_dl_ms", "loss", "delay_ms",
                                                    "stretch", "changed"))
        groups: Dict[str, List[Dict[str, Any]]] = collections.OrderedDict()
        for r in rows:
            if r["topology"] == topology and r["tm"] == tm:
                groups.setdefault(r["label"], []).append(r)
        for label, rs in groups.items():
            m = lambda k: statistics.mean(r[k] for r in rs if r.get(k) is not None)
            print("%-26s %4d %9.4f %9.2f %9.4f %9.3f %8.3f %9.1f" % (
                label, len(rs), m("e2e_loss"), m("e2e_delay_ms"), m("mean_loss"), m("mean_delay_ms"),
                m("mean_stretch"), m("n_changed_mean")))
    return 0


# ============================================================================ reaction times
def cmd_reaction(args: argparse.Namespace) -> int:
    import glob

    rows, summary = [], []
    for f in sorted(glob.glob(os.path.join(args.campaign, "units", "failure-*.json"))):
        unit = read_json(f)
        run_dir = unit.get("run_dir")
        if not run_dir:
            continue
        cfg = read_json(os.path.join(run_dir, "config.resolved.json")) or {}
        events = read_jsonl(os.path.join(run_dir, "repos", "events.jsonl"))
        via = collections.Counter(e.get("via", "lldp (both directions)") for e in events
                                  if str(e.get("kind", "")).endswith("_detected"))
        rp = read_json(os.path.join(run_dir, "repos", "routing_paths.json")) or {}
        info = rp.get("info", {})
        for r in read_jsonl(os.path.join(run_dir, "repos", "reactions.jsonl")):
            rows.append({"topology": unit["unit"]["topology"], "algorithm": unit["unit"]["algorithm"],
                         "change": r["change"], "link": "%d-%d" % tuple(r["link"]), "t_chad": r["t_chad"],
                         "t_proc": r["t_proc"], "t_lear": r["t_lear"], "t_inst": r["t_inst"],
                         "total": r["total"], "t_end_to_end": r.get("t_end_to_end"), "n_changed": r["n_changed"]})
        summary.append({"topology": unit["unit"]["topology"], "algorithm": unit["unit"]["algorithm"],
                        "detection_via": dict(via), "t_chad_poll_period_s": cfg.get("monitoring", {}).get("t_chad"),
                        "episodes": info.get("episodes"), "steps": info.get("steps"),
                        "train_steps": info.get("train_steps",
                                                max(0, (info.get("steps") or 0) - int(cfg.get("dqn", {}).get("rss", 400)))
                                                if unit["unit"]["algorithm"].startswith("drsir") else None)})
    _write_csv("reaction_%s.csv" % args.tag, rows)
    print("%-8s %-6s %-6s %3s %8s %8s %8s %8s %8s %8s %8s" % ("topo", "algo", "change", "n", "t_chad", "t_proc",
                                                         "t_lear", "t_inst", "total", "e2e", "changed"))
    keys = sorted({(r["topology"], r["algorithm"], r["change"].split("_")[1]) for r in rows})
    agg = []
    for topo, algo, ch in keys:
        rs = [r for r in rows if (r["topology"], r["algorithm"], r["change"].split("_")[1]) == (topo, algo, ch)]
        m = {k: statistics.mean(r[k] for r in rs if r.get(k) is not None)
             for k in ("t_chad", "t_proc", "t_lear", "t_inst", "total", "t_end_to_end", "n_changed")}
        agg.append(dict(topology=topo, algorithm=algo, change=ch, n=len(rs), **m))
        print("%-8s %-6s %-6s %3d %8.3f %8.3f %8.3f %8.3f %8.3f %8.3f %8.0f" % (
            topo, algo, ch, len(rs), m["t_chad"], m["t_proc"], m["t_lear"], m["t_inst"], m["total"],
            m["t_end_to_end"], m["n_changed"]))
    for s in summary:
        print("%s %s: detection %s (poll period %s s); last run: %s episodes, %s steps, %s training steps" % (
            s["topology"], s["algorithm"], s["detection_via"], s["t_chad_poll_period_s"], s["episodes"], s["steps"],
            s["train_steps"]))
    atomic_write_json(_out("reaction_%s.json" % args.tag), {"campaign": os.path.relpath(args.campaign, REPO_ROOT),
                                                            "summary": summary, "aggregate": agg})
    return 0


# ============================================================================ loss bias
def _ols(x: Sequence[float], y: Sequence[float]) -> Tuple[float, float, float]:
    """slope, intercept, Pearson r."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 3 or np.std(x) == 0:
        return float("nan"), float(np.mean(y)) if len(y) else float("nan"), float("nan")
    slope, icpt = np.polyfit(x, y, 1)
    return float(slope), float(icpt), float(np.corrcoef(x, y)[0, 1])


def cmd_bias(args: argparse.Namespace) -> int:
    import glob

    cfg = load_config()
    out: Dict[str, Any] = {"campaign": os.path.relpath(args.campaign, REPO_ROOT), "per_topology": {}, "per_unit": [],
                           "snapshots": []}
    units = [read_json(f) for f in sorted(glob.glob(os.path.join(args.campaign, "units", "perf-*.json")))]
    print("A. controller-view mean link loss of cycle c against routes changed at cycle c-1 (Mininet)")
    for topo in sorted({u["unit"]["topology"] for u in units}):
        xs, ys = [], []
        for u in units:
            if u["unit"]["topology"] != topo:
                continue
            cyc = u["cycles"]
            for prev, cur in zip(cyc, cyc[1:]):
                if prev.get("n_changed") is not None and cur.get("mean_loss") is not None:
                    xs.append(prev["n_changed"])
                    ys.append(cur["mean_loss"])
            r = u["row"]
            out["per_unit"].append({"topology": topo, "tm": u["unit"]["tm"], "algorithm": u["unit"]["algorithm"],
                                    "controller_mean_link_loss": r["mean_loss"], "e2e_loss": r.get("e2e_loss"),
                                    "n_changed_mean": r.get("n_changed_mean")})
        slope, icpt, rr = _ols(xs, ys)
        n_pairs = max(xs) if xs else 0
        stable = [y for x, y in zip(xs, ys) if x == 0]
        out["per_topology"][topo] = {"cycles": len(xs), "slope_per_changed_pair": slope, "intercept": icpt,
                                     "pearson_r": rr, "loss_if_all_pairs_change": icpt + slope * n_pairs,
                                     "mean_loss_when_no_change": statistics.mean(stable) if stable else None,
                                     "n_cycles_no_change": len(stable)}
        print("  %s: %d cycles, loss = %.4f + %.2e x changed (r = %.2f); no-change cycles: %d, mean loss %s" % (
            topo, len(xs), icpt, slope, rr, len(stable),
            "%.4f" % statistics.mean(stable) if stable else "-"))
    print("\n   per algorithm (mean over hours): controller mean link loss | e2e loss (receivers) | routes changed")
    for topo in sorted({u["topology"] for u in out["per_unit"]}):
        for algo in sorted({u["algorithm"] for u in out["per_unit"] if u["topology"] == topo}):
            us = [u for u in out["per_unit"] if (u["topology"], u["algorithm"]) == (topo, algo)]
            m = lambda k: statistics.mean(u[k] for u in us if u.get(k) is not None)
            print("  %-8s %-15s %.4f | %.4f | %6.1f" % (topo, algo, m("controller_mean_link_loss"), m("e2e_loss"),
                                                         m("n_changed_mean")))
    print("\nB. effect on the reward: per-pair optimal path with the measured loss term vs without it")
    for u in units:
        if u["unit"]["tm"] != args.tm or not u.get("run_dir"):
            continue
        ps = read_json(os.path.join(u["run_dir"], "repos", "path_state.json"))
        if not ps:
            continue
        c_full, valid = cost_matrix(ps, cfg)
        c_noloss, _ = cost_matrix(ps, load_config(overrides=["reward.betas=[1,1,0]"]))
        full = np.where(valid, c_full, np.inf)
        nol = np.where(valid, c_noloss, np.inf)
        a_full, a_nol = full.argmin(axis=1), nol.argmin(axis=1)
        diff = a_full != a_nol
        excess = float(np.mean(full[np.arange(len(a_nol)), a_nol] - full.min(axis=1)))
        losses = [np.asarray(e["loss"]) for e in ps["pairs"].values() if e["paths"]]
        spread = [float(np.max(l) - np.min(l)) for l in losses]
        lk = [m["loss"] for m in ps["links"].values()]
        rec = {"topology": u["unit"]["topology"], "algorithm": u["unit"]["algorithm"], "tm": args.tm,
               "pairs": int(len(diff)), "pairs_optimum_changes_without_loss": int(diff.sum()),
               "share": float(diff.mean()), "excess_cost_of_lossfree_choice": excess,
               "pairs_with_loss_spread": int(sum(s > 0 for s in spread)),
               "median_abs_loss_spread_when_nonzero": float(np.median([s for s in spread if s > 0])) if any(
                   s > 0 for s in spread) else 0.0,
               "links_with_loss_gt_0": int(sum(x > 0 for x in lk)), "links": len(lk),
               "mean_link_loss": float(np.mean(lk))}
        out["snapshots"].append(rec)
        print("  %-8s %-15s optimum changes for %4d/%d pairs (%.0f %%); %d pairs see a loss spread "
              "(median %.4f) -> stretched to 0..100 by the per-pair Min-Max; links with loss>0: %d/%d" % (
                  rec["topology"], rec["algorithm"], rec["pairs_optimum_changes_without_loss"], rec["pairs"],
                  100 * rec["share"], rec["pairs_with_loss_spread"], rec["median_abs_loss_spread_when_nonzero"],
                  rec["links_with_loss_gt_0"], rec["links"]))
    atomic_write_json(_out("bias_%s.json" % args.tag), out)
    return 0


# ============================================================================ route churn
CHURN_MODES = {"per_cycle (défaut)": [], "seed fixe": ["dqn.seed_mode=fixed"], "warm start": ["dqn.warm_start=true"]}


def _disagree(a: Sequence[int], b: Sequence[int]) -> float:
    return float(np.mean(np.asarray(a) != np.asarray(b)))


def _warm_sequence(job: Tuple[Dict[str, Any], Dict[str, Any], int, int]) -> List[List[int]]:
    import torch

    from drsir.routing.routing_module import RoutingModule

    torch.set_num_threads(1)
    cfg, ps, runs, seed0 = job
    cache: Dict[str, Any] = {}
    out = []
    for i in range(runs):
        _r, info = RoutingModule(cfg, cache, seed=seed0 + i).run_algorithm1(ps)
        out.append([info["q_values"][k]["chosen"] for k in sorted(info["q_values"])])
    return out


def cmd_churn(args: argparse.Namespace) -> int:
    from multiprocessing import Pool

    report: Dict[str, Any] = {"offline": [], "closed_loop": []}
    if args.snapshot:
        ps = read_json(args.snapshot)
        print("A. same snapshot (%s), Algorithm 1 run %d times: share of pairs whose chosen path differs"
              % (os.path.relpath(args.snapshot, REPO_ROOT), args.seeds))
        variants = {"drsir (auteurs)": [], "drsir v1": V1_AGENT,
                    "drsir one-hot": ["dqn.state_encoding=onehot", "dqn.episodes=200"]}
        jobs = []
        for v, over in variants.items():
            for mode in ("cold, seed per run", "warm start"):
                extra = ["dqn.warm_start=true"] if mode == "warm start" else []
                jobs.append((v, mode, (load_config(overrides=over + extra), ps, args.seeds, 2000)))
        with Pool(min(args.workers, len(jobs))) as pool:
            seqs = pool.map(_warm_sequence_or_cold, [(mode, job) for _v, mode, job in jobs])
        for (v, mode, _j), seq in zip(jobs, seqs):
            if mode == "warm start":
                d = [_disagree(a, b) for a, b in zip(seq, seq[1:])]       # consecutive runs
            else:
                d = [_disagree(seq[i], seq[j]) for i in range(len(seq)) for j in range(i + 1, len(seq))]
            rec = {"variant": v, "mode": mode, "mean_share_changed": statistics.mean(d), "max": max(d),
                   "min": min(d)}
            report["offline"].append(rec)
            print("  %-18s %-20s %5.1f %% of pairs differ (min %.1f, max %.1f)" % (
                v, mode, 100 * rec["mean_share_changed"], 100 * rec["min"], 100 * rec["max"]))
        print("  fixed seed on an identical snapshot: 0 %% by construction "
              "(tests/test_investigation.py::test_fixed_seed_mode_gives_identical_runs_on_the_same_snapshot)")
    if args.closed_loop:
        jobs = []
        for case in args.cases:
            topology, tm = case.split(":")
            base = {"topology": topology, "tm": tm, "warmup": args.warmup, "measure": args.measure, "kind": "perf"}
            for algo in ("drsir", "drsir_onehot"):
                for mode, over in CHURN_MODES.items():
                    jobs.append(("%s / %s" % (algo, mode), dict(base, algorithm=algo, set=over), 100))
            for algo in ("rsir", "dijkstra_bw", "dijkstra_delay", "dijkstra_hops"):
                jobs.append((algo, dict(base, algorithm=algo), 100))
        with Pool(args.workers) as pool:
            rows = pool.map(_sim_job, jobs)
        report["closed_loop"] = rows
        for case in args.cases:
            topology, tm = case.split(":")
            print("\nB. SIMULÉ closed loop %s %s: routes changed per cycle (measured cycles)" % (topology, tm))
            print("%-32s %8s %8s %9s %9s %8s" % ("strategy", "changed", "max", "e2e_loss", "e2e_dl_ms", "stretch"))
            for r in rows:
                if (r["topology"], r["tm"]) == (topology, tm):
                    ch = [x for x in r["n_changed_per_cycle"] if x is not None]
                    print("%-32s %8.1f %8d %9.4f %9.2f %8.3f" % (r["label"], statistics.mean(ch), max(ch),
                                                                 r["e2e_loss"], r["e2e_delay_ms"], r["mean_stretch"]))
    atomic_write_json(_out("churn_%s.json" % args.tag), report)
    return 0


def _warm_sequence_or_cold(arg: Tuple[str, Tuple[Dict[str, Any], Dict[str, Any], int, int]]) -> List[List[int]]:
    mode, (cfg, ps, runs, seed0) = arg
    if mode == "warm start":
        return _warm_sequence((cfg, ps, runs, seed0))
    return [_dqn_job((cfg, ps, "x", seed0 + i))["chosen"] for i in range(runs)]


# ============================================================================ short Mininet A/B runs
MININET_AB = {
    # label: (algorithm, overrides)
    "one-hot, attribution v1 (interval)": ("drsir_onehot", ["monitoring.offered_attribution=interval"]),
    "one-hot, snapshot avant installation": ("drsir_onehot", []),
    "drsir auteurs, seed par cycle": ("drsir", []),
    "drsir auteurs, seed fixe": ("drsir", ["dqn.seed_mode=fixed"]),
    "drsir auteurs, warm start": ("drsir", ["dqn.warm_start=true"]),
    "one-hot, warm start": ("drsir_onehot", ["dqn.warm_start=true"]),
}


def cmd_mininet_ab(args: argparse.Namespace) -> int:
    from drsir.experiments.campaign import run_mininet

    rows = []
    for label in args.labels or list(MININET_AB):
        algo, over = MININET_AB[label]
        unit = {"id": label, "kind": "perf", "topology": args.topology, "tm": args.tm, "algorithm": algo,
                "warmup": args.warmup, "measure": args.measure, "set": over + list(args.set or [])}
        print("[mininet] %s ..." % label, flush=True)
        out = run_mininet(unit, args.seed, 0, False)
        r = dict(out["row"])
        r.update({"label": label, "algorithm": algo, "set": over, "run_dir": out["run_dir"],
                  "n_changed_per_cycle": [c.get("n_changed") for c in out["cycles"]],
                  "loss_per_cycle": [c.get("mean_loss") for c in out["cycles"]]})
        rows.append(r)
        print("   controller loss %.4f | e2e loss %.4f | e2e delay %.2f ms | changed/cycle %.1f | t_lear %.2f s" % (
            r["mean_loss"], r["e2e_loss"], r["e2e_delay_ms"], r["n_changed_mean"], r["t_lear"]), flush=True)
    atomic_write_json(_out("mininet_ab_%s.json" % args.tag), {"label": "MININET", "topology": args.topology,
                                                              "tm": args.tm, "rows": rows})
    return 0


# ============================================================================ end-to-end accounting check
def _flow_table(run_dir: str) -> List[Dict[str, Any]]:
    import glob

    rows = []
    recv = {int(os.path.basename(f)[6:-5]): read_json(f) or {} for f in glob.glob(os.path.join(run_dir, "traffic", "recv_h*.json"))}
    for f in sorted(glob.glob(os.path.join(run_dir, "traffic", "sent_h*.json"))):
        doc = read_json(f) or {}
        for ip, c in doc.get("flows", {}).items():
            dst = int(ip.rsplit(".", 1)[1])
            r = (recv.get(dst, {}).get("sources") or {}).get(str(doc["src"]))
            got = r["packets"] if r else 0
            rows.append({"src": doc["src"], "dst": dst, "mbps": c["mbps"], "attempted": c["attempted"],
                         "sent": c["sent"], "enobufs": c["enobufs"], "received": got,
                         "loss": 1 - got / c["attempted"] if c["attempted"] else None,
                         "in_v2_formula": r is not None})
    return rows


def blackhole_check(seconds: float = 10.0) -> Dict[str, Any]:
    import time

    from drsir import launcher
    from drsir.experiments.campaign import traffic_truth
    from drsir.repositories.store import Repositories
    from drsir.topology.dp_client import backend_client

    launcher.stop(None)
    if launcher.main(["start", "--backend", "mininet", "--topology", "debug8", "--algorithm", "dijkstra_hops",
                      "--no-knowledge"]):
        raise RuntimeError("stack did not start")
    stack = read_json(launcher.STACK)
    run_dir = stack["run_dir"]
    try:
        cfg = read_json(stack["config"])
        client = backend_client(cfg)
        repos = Repositories(os.path.join(run_dir, "repos"))
        for _ in range(120):
            if any(e["kind"] == "bootstrap" for e in repos.read_events()):
                break
            time.sleep(0.5)
        client.link(1, 2, up=False)          # never repaired: no knowledge process, bootstrap routes stay
        time.sleep(2.0)
        flows = [[1, 2, 1.0], [2, 1, 1.0], [1, 3, 1.0], [3, 4, 1.0], [5, 6, 1.0], [7, 8, 1.0]]
        client.traffic_start(flows=flows)
        time.sleep(seconds)
        client.traffic_stop()
        time.sleep(0.5)
        truth = traffic_truth(run_dir)
        table = _flow_table(run_dir)
    finally:
        launcher.stop(None)
    return {"run_dir": run_dir, "failed_link": [1, 2], "flows": flows, "truth": truth, "per_flow": table,
            "expected": "flows 1->2, 2->1, 1->3 cross the failed link 1-2 (bootstrap hop routes): 100 % loss"}


def cmd_e2e_check(args: argparse.Namespace) -> int:
    from drsir.experiments.campaign import run_mininet

    out: Dict[str, Any] = {"label": "MININET"}
    if "blackhole" in args.parts:
        bh = blackhole_check()
        out["blackhole"] = bh
        t = bh["truth"]
        print("blackhole: flows %d, zero-received %s, e2e loss (sent) %.4f, e2e loss (v2 sequence formula) %s"
              % (t["flows"], t["flows_zero"], t["e2e_loss_sent"] or 0,
                 "%.4f" % t["e2e_loss"] if t["e2e_loss"] is not None else "-"), flush=True)
        for r in bh["per_flow"]:
            print("   %d->%d attempted %d received %d loss %s" % (r["src"], r["dst"], r["attempted"], r["received"],
                                                                    "%.3f" % r["loss"] if r["loss"] is not None else "-"))
    if "dijkstra_bw" in args.parts:
        out["dijkstra_bw"] = []
        for topo in args.topologies:
            unit = {"id": "bw-%s" % topo, "kind": "perf", "topology": topo, "tm": args.tm, "algorithm": "dijkstra_bw",
                    "warmup": 2, "measure": 10, "set": []}
            print("[mininet] dijkstra_bw %s %s ..." % (topo, args.tm), flush=True)
            res = run_mininet(unit, 1, 0, False)
            row = dict(res["row"], topology=topo, tm=args.tm, run_dir=res["run_dir"])
            flows = _flow_table(res["run_dir"])
            lossy = sorted((f for f in flows if f["attempted"] and f["received"] < f["attempted"]),
                           key=lambda f: -(f["attempted"] - f["received"]))
            row["worst_flows"] = lossy[:10]
            out["dijkstra_bw"].append(row)
            print("   attempted %s received %s zero-flows %s enobufs %s e2e loss (sent) %s, (v2) %s, delay %.3f / %.3f ms"
                  % (row["pkts_attempted"], row["pkts_received"], row["flows_zero"], row["enobufs"],
                     row["e2e_loss_sent"], row["e2e_loss"], row["e2e_delay_ms"], row["e2e_delay_flow_ms"]), flush=True)
    atomic_write_json(_out("e2e_check.json"), out)
    return 0


# ============================================================================ main
def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="drsir.experiments.investigate")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("traffic")
    p.set_defaults(func=cmd_traffic)
    p = sub.add_parser("dqn")
    p.add_argument("--snapshot", help="path_state.json recorded on Mininet (default: simulator snapshot)")
    p.add_argument("--topology", default="geant23")
    p.add_argument("--tm", default="TM-11")
    p.add_argument("--seeds", type=int, default=10)
    p.add_argument("--workers", type=int, default=10)
    p.add_argument("--variants", nargs="+", default=list(AGENT_VARIANTS))
    p.add_argument("--tag", default="geant23")
    p.set_defaults(func=cmd_dqn)
    p = sub.add_parser("simcheck")
    p.add_argument("--cases", nargs="+", default=["geant23:TM-11", "ba48:TM-11"])
    p.add_argument("--seeds", type=int, default=3)
    p.add_argument("--warmup", type=int, default=3)
    p.add_argument("--measure", type=int, default=15)
    p.add_argument("--k", type=int, default=20, help="fixed indices 0..k-1")
    p.add_argument("--workers", type=int, default=10)
    p.add_argument("--tag", default="peak")
    p.set_defaults(func=cmd_simcheck)
    p = sub.add_parser("reaction")
    p.add_argument("campaign", help="campaign directory, e.g. runs/campaign-standard-mininet")
    p.add_argument("--tag", default="v1")
    p.set_defaults(func=cmd_reaction)
    p = sub.add_parser("bias")
    p.add_argument("campaign", help="campaign directory, e.g. runs/campaign-standard-mininet")
    p.add_argument("--tm", default="TM-11")
    p.add_argument("--tag", default="v1")
    p.set_defaults(func=cmd_bias)
    p = sub.add_parser("churn")
    p.add_argument("--snapshot")
    p.add_argument("--seeds", type=int, default=6)
    p.add_argument("--closed-loop", action="store_true")
    p.add_argument("--cases", nargs="+", default=["geant23:TM-11", "ba48:TM-11"])
    p.add_argument("--warmup", type=int, default=3)
    p.add_argument("--measure", type=int, default=15)
    p.add_argument("--workers", type=int, default=10)
    p.add_argument("--tag", default="geant23")
    p.set_defaults(func=cmd_churn)
    p = sub.add_parser("e2e-check")
    p.add_argument("--parts", nargs="+", default=["blackhole", "dijkstra_bw"])
    p.add_argument("--topologies", nargs="+", default=["geant23", "ba48"])
    p.add_argument("--tm", default="TM-11")
    p.set_defaults(func=cmd_e2e_check)
    p = sub.add_parser("mininet-ab")
    p.add_argument("--topology", default="geant23")
    p.add_argument("--tm", default="TM-11")
    p.add_argument("--warmup", type=int, default=3)
    p.add_argument("--measure", type=int, default=8)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--labels", nargs="*")
    p.add_argument("--set", action="append")
    p.add_argument("--tag", default="geant23_TM-11")
    p.set_defaults(func=cmd_mininet_ab)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
