"""Load sweep on the simulator (results labelled SIMULÉ, never mixed with Mininet).

    uv run python -m drsir.experiments.load_sweep run [--jobs 6] [--dry-run]
    uv run python -m drsir.experiments.load_sweep report

For each topology, the peak matrix (the hour whose busiest link is the most loaded under hop
routing, i.e. the hour the peak_hops calibration is fitted on) is played at 0.5x, 1x, 1.5x and 2x
the current calibration level (`traffic.target_peak_util` = 0.5, 1, 1.5, 2: at 1x the busiest link
under hop routing is exactly at capacity). Every algorithm of the campaigns runs; the learning
ones (DRSIR variants, RSIR) with 3 seeds, the Dijkstra baselines with one seed (deterministic
routing; the seed only drives the simulator's burst noise).

Resumable: one JSON per unit in runs/load-sweep-sim/units/. The report goes to
docs/results/load-sweep-sim/.
"""
from __future__ import annotations

import argparse
import csv
import glob
import os
import statistics
import sys
import time
from multiprocessing import Pool
from typing import Any, Dict, List

from drsir.config import REPO_ROOT
from drsir.experiments.campaign import VARIANTS
from drsir.repositories.store import atomic_write_json, read_json

LOADS = [0.5, 1.0, 1.5, 2.0]
LEARNING = ["drsir", "drsir_onehot", "drsir_onehot_warm", "rsir"]
DIJKSTRA = ["dijkstra_delay", "dijkstra_loss", "dijkstra_bw", "dijkstra_comp"]
SEEDS = [1, 2, 3]
TOPOLOGIES = ["geant23", "ba48"]
RUN_DIR = os.path.join(REPO_ROOT, "runs", "load-sweep-sim")
OUT_DIR = os.path.join(REPO_ROOT, "docs", "results", "load-sweep-sim")
# seconds per simulated cycle, measured on the standard sim campaign (one process, idle machine)
PER_CYCLE = {("geant23", "drsir"): 0.70, ("geant23", "drsir_onehot"): 4.13, ("geant23", "rsir"): 0.37,
             ("ba48", "drsir"): 1.52, ("ba48", "drsir_onehot"): 6.95, ("ba48", "rsir"): 1.46}
PER_CYCLE_DIJKSTRA = {"geant23": 0.13, "ba48": 0.61}


def peak_tm(topology: str) -> str:
    """Matrix whose busiest link under hop routing is the most loaded (the calibration's peak)."""
    from drsir.topology.model import load_topology
    from drsir.topology.traffic import hop_utilisation, list_matrices, load_matrix, scaled_demands

    topo = load_topology(topology, REPO_ROOT)
    best = max(list_matrices(REPO_ROOT, topology),
               key=lambda tm: max(hop_utilisation(topo, scaled_demands(load_matrix(REPO_ROOT, topology, tm),
                                                                       1.0, 1.0)).values()))
    return best


def plan(warmup: int = 2, measure: int = 10) -> List[Dict[str, Any]]:
    units = []
    for topo in TOPOLOGIES:
        tm = peak_tm(topo)
        for load in LOADS:
            for algo in LEARNING + DIJKSTRA:
                var = VARIANTS.get(algo, {})
                for seed in (SEEDS if algo in LEARNING else SEEDS[:1]):
                    units.append({"id": "sweep-%s-x%g-%s-s%d" % (topo, load, algo, seed), "kind": "perf",
                                  "topology": topo, "tm": tm, "load": load, "algorithm": var.get("algorithm", algo),
                                  "variant": algo, "seed": seed, "warmup": warmup, "measure": measure,
                                  "set": list(var.get("set", [])) + ["traffic.target_peak_util=%g" % load]})
    return units


def estimate_s(units: List[Dict[str, Any]]) -> float:
    total = 0.0
    for u in units:
        c = PER_CYCLE.get((u["topology"], u["algorithm"]), PER_CYCLE_DIJKSTRA[u["topology"]])
        total += (u["warmup"] + u["measure"]) * c
    return total


def _job(unit: Dict[str, Any]) -> str:
    import torch

    from drsir.experiments.campaign import run_perf_sim

    torch.set_num_threads(1)
    t0 = time.time()
    out = run_perf_sim(unit, unit["seed"])
    out.pop("config", None)
    out.update({"unit": unit, "backend": "sim", "label": "SIMULÉ", "duration_s": time.time() - t0,
                "finished": time.time()})
    atomic_write_json(os.path.join(RUN_DIR, "units", unit["id"] + ".json"), out)
    return unit["id"]


def cmd_run(args: argparse.Namespace) -> int:
    units = plan(args.warmup, args.measure)
    os.makedirs(os.path.join(RUN_DIR, "units"), exist_ok=True)
    todo = [u for u in units if not os.path.exists(os.path.join(RUN_DIR, "units", u["id"] + ".json"))]
    # longest first, so the pool does not end on one long unit
    todo.sort(key=lambda u: -estimate_s([u]))
    est = estimate_s(todo)
    print("load sweep (SIMULÉ): %d units (%d to do), peak matrices %s; sequential estimate %.0f min, "
          "with %d workers about %.0f min (to be confirmed by the first units)" % (
              len(units), len(todo), {t: peak_tm(t) for t in TOPOLOGIES}, est / 60, args.jobs,
              est / 60 / max(1, min(args.jobs, len(todo)) * 0.6)), flush=True)
    if args.dry_run:
        return 0
    t0, done, est_done = time.time(), 0, 0.0
    by_id = {u["id"]: u for u in todo}
    with Pool(args.jobs) as pool:
        for uid in pool.imap_unordered(_job, todo):
            done += 1
            est_done += estimate_s([by_id[uid]])
            el = time.time() - t0
            left = el / est_done * (est - est_done) if est_done else 0
            print("[%d/%d] %s  elapsed %.1f min, about %.0f min left" % (done, len(todo), uid, el / 60, left / 60),
                  flush=True)
    print("speed-up over the sequential estimate: x%.2f" % (est / max(time.time() - t0, 1e-9)), flush=True)
    return cmd_report(args)


# ----------------------------------------------------------------------------- report
LABEL = {"drsir": "DRSIR", "drsir_onehot": "DRSIR one-hot*", "drsir_onehot_warm": "DRSIR one-hot + chaud*",
         "rsir": "RSIR", "dijkstra_delay": "Dijkstra_delay", "dijkstra_loss": "Dijkstra_loss",
         "dijkstra_bw": "Dijkstra_bw", "dijkstra_comp": "Dijkstra_comp"}
ORDER = ["drsir", "drsir_onehot", "rsir", "dijkstra_delay", "dijkstra_loss", "dijkstra_bw", "dijkstra_comp",
         "drsir_onehot_warm"]          # same order, hence same colours, as the campaign report
FIG_METRICS = [("e2e_loss", "Perte de bout en bout", "", 100.0, "%"),
               ("e2e_delay_ms", "Délai de bout en bout (moyenne par paquet)", "ms", 1.0, ""),
               ("mean_stretch", "Stretch moyen", "", 1.0, ""),
               ("n_changed_mean", "Routes changées par cycle", "paires", 1.0, "")]
TOPO_NAME = {"geant23": "GÉANT 23 nœuds", "ba48": "BA 48 nœuds"}
N_PAIRS = {"geant23": 506, "ba48": 2256}


def _rows() -> List[Dict[str, Any]]:
    rows = []
    for f in sorted(glob.glob(os.path.join(RUN_DIR, "units", "*.json"))):
        u = read_json(f)
        r = dict(u["row"])
        r.update({k: u["unit"][k] for k in ("topology", "tm", "load", "variant", "seed")})
        rows.append(r)
    return rows


def _stats(vals: List[float]) -> Dict[str, float]:
    vals = [v for v in vals if v is not None]
    if not vals:
        return {"mean": float("nan"), "sd": float("nan"), "min": float("nan"), "max": float("nan"), "n": 0}
    return {"mean": statistics.mean(vals), "sd": statistics.stdev(vals) if len(vals) > 1 else 0.0,
            "min": min(vals), "max": max(vals), "n": len(vals)}


def cmd_report(_args: argparse.Namespace = None) -> int:
    import matplotlib

    from drsir.experiments.campaign_report import MARKERS, PALETTE, STYLES

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = _rows()
    os.makedirs(OUT_DIR, exist_ok=True)
    cols = ["topology", "tm", "load", "variant", "seed", "offered_mbps", "e2e_loss", "e2e_delay_ms",
            "e2e_delay_flow_ms", "flows_zero", "mean_stretch", "mean_delay_ms", "mean_loss", "mean_throughput_mbps",
            "n_changed_mean", "t_lear", "cycles"]
    with open(os.path.join(OUT_DIR, "results.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["topology"], r["load"], ORDER.index(r["variant"]), r["seed"])))
    agg: Dict[Any, Dict[str, Dict[str, float]]] = {}
    for key in {(r["topology"], r["load"], r["variant"]) for r in rows}:
        rs = [r for r in rows if (r["topology"], r["load"], r["variant"]) == key]
        agg[key] = {m: _stats([r.get(m) for r in rs]) for m in
                    ("e2e_loss", "e2e_delay_ms", "e2e_delay_flow_ms", "mean_stretch", "mean_loss", "n_changed_mean",
                     "offered_mbps", "flows_zero")}
    topos = [t for t in TOPOLOGIES if any(r["topology"] == t for r in rows)]
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb", "axes.edgecolor": "#52514e",
                         "xtick.color": "#52514e", "ytick.color": "#52514e"})
    for key, title, unit, mult, suffix in FIG_METRICS:
        fig, axes = plt.subplots(1, len(topos), figsize=(6.2 * len(topos), 4.6), squeeze=False)
        for ax, topo in zip(axes[0], topos):
            for algo in ORDER:
                pts = sorted((l, agg[(topo, l, algo)][key]) for l in LOADS if (topo, l, algo) in agg)
                if not pts:
                    continue
                i = ORDER.index(algo)
                x = [p[0] for p in pts]
                ax.plot(x, [p[1]["mean"] * mult for p in pts], color=PALETTE[i], marker=MARKERS[i], ls=STYLES[i],
                        lw=1.8, ms=6, label=LABEL[algo])
                if algo in LEARNING:
                    ax.fill_between(x, [p[1]["min"] * mult for p in pts], [p[1]["max"] * mult for p in pts],
                                    color=PALETTE[i], alpha=0.12, lw=0)
            ax.set_xticks(LOADS, ["%g×" % l for l in LOADS])
            ax.set_xlabel("charge (× niveau de calibrage peak_hops)")
            ylab = (unit or suffix or "")
            if key == "n_changed_mean":
                ylab = "paires (sur %d)" % N_PAIRS[topo]
            ax.set_ylabel(ylab)
            ax.set_title("%s, %s" % (TOPO_NAME[topo], rows[[r["topology"] for r in rows].index(topo)]["tm"]), loc="left")
            ax.grid(axis="y", color="#e4e3df", lw=0.6)
        handles, labels = axes[0][0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="lower center", ncol=4, frameon=False, fontsize=9)
        fig.suptitle("%s - SIMULÉ (moyenne sur 3 graines, bande = min-max pour les algorithmes à apprentissage ; "
                     "* hors article)" % title, fontsize=10)
        fig.tight_layout(rect=(0, 0.1, 1, 0.94))
        fig.savefig(os.path.join(OUT_DIR, "fig_%s.png" % key), dpi=120)
        plt.close(fig)
    L = ["# Balayage de charge - **SIMULÉ**", "",
         "> **Résultats simulés** (modèle fluide, `docs/sim_model.md`). Ils ne remplacent pas l'émulation Mininet "
         "et ne sont pas mélangés avec elle.", "",
         "Généré par `uv run python -m drsir.experiments.load_sweep report` à partir de `runs/load-sweep-sim/units`. "
         "Matrice de l'heure de pointe (heure dont le lien le plus chargé en routage par nombre de sauts est le plus "
         "chargé de la journée), jouée à 0,5×, 1×, 1,5× et 2× le niveau de calibrage `peak_hops` (à 1×, ce lien est "
         "exactement à 100 % de sa capacité en routage par sauts). 2 cycles de préchauffage, 10 cycles mesurés. "
         "Algorithmes à apprentissage : 3 graines (moyenne ± écart type entre graines) ; Dijkstra : 1 graine.", "",
         "Colonnes : perte e2e et délai e2e = vérité du modèle (débit livré / offert sur tous les flux, un flux sans "
         "débit livré compte pour 100 %) ; perte des liens = vue du contrôleur (métrique de l'article) ; stretch et "
         "routes changées comme dans les campagnes.", "",
         "Heure de pointe : GÉANT **TM-09** (et non TM-11, l'heure au plus fort volume total utilisée comme « pointe » "
         "dans les campagnes : à TM-09 le lien le plus chargé l'est davantage) ; BA-48 **TM-10**, heure absente de la "
         "campagne standard Mininet (TM-00, 05, 09, 11, 16, 20). Les unités tournent en parallèle (6 processus) : "
         "routes et métriques sont identiques à une exécution séquentielle (unités indépendantes et graines fixées), "
         "seuls les temps de calcul mesurés (t_lear) sont gonflés ; ils ne sont pas utilisés ici.", "",
         "Figures : `fig_e2e_loss.png`, `fig_e2e_delay_ms.png`, `fig_mean_stretch.png`, `fig_n_changed_mean.png`.", ""]
    f2 = lambda s, m=1.0, d=2: ("%.*f ± %.*f" % (d, s["mean"] * m, d, s["sd"] * m)) if s["n"] > 1 else (
        "%.*f" % (d, s["mean"] * m))
    for topo in topos:
        tm = rows[[r["topology"] for r in rows].index(topo)]["tm"]
        L += ["## %s, %s" % (TOPO_NAME[topo], tm), ""]
        for load in LOADS:
            offered = [agg[k]["offered_mbps"]["mean"] for k in agg if k[0] == topo and k[1] == load]
            if not offered:
                continue
            L += ["### Charge %g× (trafic offert %.1f Mbit/s)" % (load, statistics.mean(offered)), "",
                  "| Algorithme | Perte e2e (%%) | Délai e2e (ms) | Délai e2e moyen des flux (ms) | Stretch | "
                  "Perte des liens (%%) | Routes changées (sur %d) |" % N_PAIRS[topo],
                  "|---|---|---|---|---|---|---|"]
            for algo in ORDER:
                a = agg.get((topo, load, algo))
                if not a:
                    continue
                L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
                    LABEL[algo], f2(a["e2e_loss"], 100, 2), f2(a["e2e_delay_ms"], 1, 2),
                    f2(a["e2e_delay_flow_ms"], 1, 2), f2(a["mean_stretch"], 1, 3), f2(a["mean_loss"], 100, 2),
                    f2(a["n_changed_mean"], 1, 0)))
            L.append("")
    with open(os.path.join(OUT_DIR, "RESULTATS.md"), "w") as fh:
        fh.write("\n".join(L))
    print("report:", os.path.join(OUT_DIR, "RESULTATS.md"))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="drsir.experiments.load_sweep")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--jobs", type=int, default=6)
    r.add_argument("--warmup", type=int, default=2)
    r.add_argument("--measure", type=int, default=10)
    r.add_argument("--dry-run", action="store_true")
    r.set_defaults(func=cmd_run)
    p = sub.add_parser("report")
    p.set_defaults(func=cmd_report)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
