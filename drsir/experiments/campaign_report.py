"""Campaign report: CSV tables, figures (layout of Fig. 4, 5, 6) and a French summary page.

All figures and tables are generated from the recorded unit files (<campaign>/units/*.json).
"""
from __future__ import annotations

import csv
import glob
import json
import os
import statistics
from typing import Any, Dict, List, Optional

from drsir.repositories.store import read_json

ALGOS = ["drsir", "drsir_onehot", "rsir", "dijkstra_delay", "dijkstra_loss", "dijkstra_bw", "dijkstra_comp"]
LABEL = {"drsir": "DRSIR", "drsir_onehot": "DRSIR one-hot*", "rsir": "RSIR", "dijkstra_delay": "Dijkstra_delay",
         "dijkstra_loss": "Dijkstra_loss", "dijkstra_bw": "Dijkstra_bw", "dijkstra_comp": "Dijkstra_comp"}
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6"]  # validated, light
MARKERS = ["o", "s", "^", "D", "v", "P", "X"]
STYLES = ["-", "--", "-", "-.", ":", "-.", ":"]
METRICS = [("mean_stretch", "Stretch moyen", ""), ("mean_delay_ms", "Délai moyen des liens", "ms"),
           ("mean_loss", "Taux de perte moyen", ""), ("mean_throughput_mbps", "Débit moyen des liens", "Mbit/s")]
TOPO_NAME = {"geant23": "GÉANT 23 nœuds (Fig. 4)", "ba48": "Barabási-Albert 48 nœuds (Fig. 5)"}

# Paper, section V-E: "DRSIR is X % lower than <algorithm>" on average (positive = DRSIR lower).
PAPER = {
    "geant23": {"mean_delay_ms": {"rsir": 14, "dijkstra_delay": 43, "dijkstra_loss": 59, "dijkstra_bw": 25, "dijkstra_comp": 15},
                "mean_loss": {"rsir": 17, "dijkstra (moyenne des 4)": 51},
                "mean_throughput_mbps": {"rsir": 20, "dijkstra_delay": 18, "dijkstra_loss": 33, "dijkstra_bw": 18, "dijkstra_comp": 30},
                "mean_stretch": {"dijkstra_delay": 5, "dijkstra_loss": 10, "dijkstra_comp": 5, "dijkstra_bw": -6,
                                 "rsir": "jusqu'à 8"}},
    "ba48": {"mean_delay_ms": {"rsir": 24, "dijkstra_delay": 57, "dijkstra_loss": 36, "dijkstra_bw": 33, "dijkstra_comp": 54},
             "mean_loss": {"rsir": 10, "dijkstra (moyenne des 4)": 36},
             "mean_throughput_mbps": {"rsir": "au plus 13", "dijkstra_delay": "au plus 36", "dijkstra_loss": "au plus 34",
                                      "dijkstra_bw": "au plus 25", "dijkstra_comp": "au plus 40"},
             "mean_stretch": {"dijkstra_delay": 23, "dijkstra_loss": 7, "dijkstra_comp": 17, "dijkstra_bw": "-1 (< 1 %)",
                              "rsir": 9}},
}
PAPER_REACTION = {"geant23": {"drsir": (1.0, 5.3, 1.6, 7.9), "rsir": (1.0, 2.8, 1.6, 5.4)},
                  "ba48": {"drsir": (1.0, 7.2, 1.6, 9.8), "rsir": (1.0, 4.7, 1.6, 7.3)}}


def _units(cdir: str) -> List[Dict[str, Any]]:
    return [read_json(f) for f in sorted(glob.glob(os.path.join(cdir, "units", "*.json")))]


def _hour(tm: str) -> int:
    return int(tm.split("-")[1])


def _pct(a: List[float]) -> Optional[float]:
    return statistics.mean(a) * 100 if a else None


def build_report(cdir: str) -> str:
    meta = read_json(os.path.join(cdir, "campaign.json")) or {}
    label = meta.get("label", "")
    units = _units(cdir)
    perf = [u for u in units if u["unit"]["kind"] == "perf"]
    # ------------------------------------------------------------------ results.csv
    rows = []
    for u in perf:
        r = dict(u["row"])
        r.update({k: u["unit"][k] for k in ("topology", "tm", "algorithm")})
        r["hour"] = _hour(u["unit"]["tm"])
        r["backend"] = u["backend"]
        rows.append(r)
    cols = ["backend", "topology", "tm", "hour", "algorithm", "cycles", "scale", "offered_mbps", "mean_stretch",
            "mean_delay_ms", "mean_loss", "mean_throughput_mbps", "e2e_loss", "e2e_delay_ms", "t_proc", "t_lear",
            "t_inst", "n_changed_mean"]
    with open(os.path.join(cdir, "results.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["topology"], r["hour"], ALGOS.index(r["algorithm"]))))
    # ------------------------------------------------------------------ reactions.csv
    reactions = []
    for u in units:
        if u["unit"]["kind"] != "failure":
            continue
        for item in u.get("reactions", []):
            for direction in ("down", "up"):
                r = item.get(direction)
                if r:
                    reactions.append({"topology": u["unit"]["topology"], "algorithm": u["unit"]["algorithm"],
                                      "direction": direction, "link": "%s-%s" % tuple(item["link"]),
                                      **{k: r.get(k) for k in ("t_chad", "t_proc", "t_lear", "t_inst", "total",
                                                               "t_end_to_end", "n_changed")}})
    with open(os.path.join(cdir, "reactions.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["topology", "algorithm", "direction", "link", "t_chad", "t_proc", "t_lear",
                                           "t_inst", "total", "t_end_to_end", "n_changed"])
        w.writeheader()
        w.writerows(reactions)
    resources = [{"topology": u["unit"]["topology"], "tm": u["unit"]["tm"], "algorithm": u["unit"]["algorithm"],
                  **u["resources"]} for u in perf if u.get("resources")]
    if resources:
        with open(os.path.join(cdir, "resources.csv"), "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(resources[0].keys()))
            w.writeheader()
            w.writerows(resources)
    _figures(cdir, rows, reactions, resources, label)
    md = _summary(cdir, meta, rows, reactions, resources, label)
    path = os.path.join(cdir, "RESULTATS.md")
    with open(path, "w") as fh:
        fh.write(md)
    print("report:", path)
    return path


def _figures(cdir, rows, reactions, resources, label) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb", "axes.edgecolor": "#52514e",
                         "xtick.color": "#52514e", "ytick.color": "#52514e"})
    for topo in sorted({r["topology"] for r in rows}):
        rs = [r for r in rows if r["topology"] == topo]
        hours = sorted({r["hour"] for r in rs})
        fig, axes = plt.subplots(2, 2, figsize=(12, 8.5))
        for ax, (key, title, unit) in zip(axes.ravel(), METRICS):
            for i, algo in enumerate(ALGOS):
                pts = sorted((r["hour"], r[key]) for r in rs if r["algorithm"] == algo and r.get(key) is not None)
                if not pts:
                    continue
                x = [hours.index(h) for h, _ in pts]
                ax.plot(x, [v for _, v in pts], color=PALETTE[i], marker=MARKERS[i], ls=STYLES[i], lw=1.6, ms=6,
                        label=LABEL[algo])
            ax.set_xticks(range(len(hours)), ["%d:00" % h for h in hours], rotation=45)
            ax.set_title(title + (" (%s)" % unit if unit else ""), loc="left")
            ax.grid(axis="y", color="#e4e3df", lw=0.6)
        handles, labels = axes[0, 0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="lower center", ncol=len(labels), frameon=False, fontsize=9)
        fig.suptitle("%s - %s  (* amélioration proposée, hors article)" % (TOPO_NAME.get(topo, topo), label))
        fig.tight_layout(rect=(0, 0.05, 1, 0.96))
        fig.savefig(os.path.join(cdir, "fig_%s.png" % topo), dpi=120)
        plt.close(fig)
    if reactions:
        downs = [r for r in reactions if r["direction"] == "down"]
        groups = sorted({(r["topology"], r["algorithm"]) for r in downs})
        if groups:
            fig, ax = plt.subplots(figsize=(9, 4.5))
            comps = [("t_chad", "détection"), ("t_proc", "k chemins"), ("t_lear", "apprentissage"), ("t_inst", "installation")]
            bottom = [0.0] * len(groups)
            for j, (k, name) in enumerate(comps):
                vals = [statistics.mean([r[k] or 0 for r in downs if (r["topology"], r["algorithm"]) == g]) for g in groups]
                ax.bar(range(len(groups)), vals, bottom=bottom, color=PALETTE[j], label=name, width=0.55,
                       edgecolor="#fcfcfb", linewidth=2)
                bottom = [b + v for b, v in zip(bottom, vals)]
            for xi, (g, b) in enumerate(zip(groups, bottom)):
                paper = PAPER_REACTION.get(g[0], {}).get(g[1])
                ax.text(xi, b, "%.2f s\n(article %.1f s)" % (b, paper[3]) if paper else "%.2f s" % b,
                        ha="center", va="bottom", fontsize=8)
            ax.set_xticks(range(len(groups)), ["%s\n%s" % (LABEL[a], t) for t, a in groups])
            ax.set_ylabel("secondes")
            ax.set_title("Réaction à une panne de lien (moyennes) - %s" % label, loc="left")
            ax.legend(frameon=False, fontsize=8)
            ax.margins(y=0.25)
            fig.tight_layout()
            fig.savefig(os.path.join(cdir, "fig_reaction.png"), dpi=120)
            plt.close(fig)
    if resources:
        fig, axes = plt.subplots(1, 2, figsize=(9, 3.8))
        algos = [a for a in ALGOS if any(r["algorithm"] == a for r in resources)]
        cpu = [statistics.mean(r["cpu_percent_mean"] for r in resources if r["algorithm"] == a) for a in algos]
        mem = [statistics.mean(r["rss_mb_mean"] for r in resources if r["algorithm"] == a) for a in algos]
        for ax, vals, title in ((axes[0], cpu, "CPU (% d'un cœur)"), (axes[1], mem, "Mémoire RSS (Mo)")):
            ax.bar(range(len(algos)), vals, color=[PALETTE[ALGOS.index(a)] for a in algos], width=0.5)
            for i, v in enumerate(vals):
                ax.text(i, v, "%.1f" % v, ha="center", va="bottom", fontsize=9)
            ax.set_xticks(range(len(algos)), [LABEL[a] for a in algos])
            ax.set_title(title, loc="left")
        fig.suptitle("Fig. 6 reproduite : processus de connaissance, 48 nœuds - %s" % label)
        fig.tight_layout()
        fig.savefig(os.path.join(cdir, "fig6_resources.png"), dpi=120)
        plt.close(fig)


def _rel(rows, topo, key, other) -> Optional[Dict[str, float]]:
    """Ratio of the means over the matrices: (other - drsir) / other, in % (positive: DRSIR lower)."""
    tms = sorted({r["tm"] for r in rows if r["topology"] == topo})
    d = [r[key] for r in rows if r["topology"] == topo and r["algorithm"] == "drsir" and r.get(key) is not None]
    o = [r[key] for r in rows if r["topology"] == topo and r["algorithm"] == other and r.get(key) is not None]
    if not d or not o or len(d) != len(tms) or len(o) != len(tms):
        return None
    md, mo = statistics.mean(d), statistics.mean(o)
    return {"drsir": md, "other": mo, "pct": (mo - md) / mo * 100 if mo > 0 else None}


def _fmt_rel(rel: Dict[str, float]) -> str:
    md, mo, pct = rel["drsir"], rel["other"], rel["pct"]
    if pct is None or pct < -300:
        return "DRSIR ×%.0f plus haut" % (md / mo) if mo > 0 else ("DRSIR %.3g, autre 0" % md)
    return "%+.1f" % pct


def _offered_range(rs) -> str:
    vals = [r["offered_mbps"] for r in rs if r.get("offered_mbps") is not None]
    return "%.1f à %.1f" % (min(vals), max(vals)) if vals else "?"


def _n_pairs(topo: str) -> str:
    n = {"geant23": 23, "ba48": 48, "debug8": 8}.get(topo)
    return str(n * (n - 1)) if n else "?"


def _summary(cdir, meta, rows, reactions, resources, label) -> str:
    prof = meta.get("profile", {})
    L = ["# Résultats de la campagne `%s` (backend : **%s**)" % (prof.get("name", "?"), label), ""]
    if label.startswith("SIM"):
        L += ["> **Résultats simulés** (modèle fluide, `docs/sim_model.md`). Ils ne remplacent pas l'émulation "
              "Mininet et ne doivent pas être mélangés avec elle.", ""]
    L += ["Généré automatiquement à partir des fichiers bruts `units/*.json` par `drsir.experiments.campaign_report`. "
          "Tableaux : `results.csv`, `reactions.csv`%s." % (", `resources.csv`" if resources else ""), "",
          "Métriques mesurées comme dans l'article (vue du contrôleur, moyennes sur les liens et sur les cycles mesurés). "
          "Colonne `e2e_*` : vérité terrain de bout en bout (récepteurs udpgen sur Mininet, modèle sur le simulateur).", ""]
    for topo in sorted({r["topology"] for r in rows}):
        rs = [r for r in rows if r["topology"] == topo]
        scale = rs[0].get("scale")
        L += ["## %s" % TOPO_NAME.get(topo, topo), "",
              "Matrices : %s. Échelle `traffic.scale` = %s (capacités et trafic multipliés ensemble). "
              "Trafic offert : %s Mbit/s. Figure : `fig_%s.png`."
              % (", ".join(sorted({r["tm"] for r in rs}, key=_hour)), scale, _offered_range(rs), topo), "",
              "Colonne « Routes changées » : nombre moyen de paires (sur %s) dont le chemin change à chaque cycle."
              % _n_pairs(topo), "",
              "| Algorithme | Stretch | Délai (ms) | Perte | Débit (Mbit/s) | Perte e2e | Délai e2e (ms) | t_lear (s) "
              "| Routes changées |",
              "|---|---|---|---|---|---|---|---|---|"]
        for algo in ALGOS:
            a = [r for r in rs if r["algorithm"] == algo]
            if not a:
                continue
            m = lambda k: statistics.mean([r[k] for r in a if r.get(k) is not None] or [float("nan")])
            L.append("| %s | %.3f | %.3f | %.4f | %.3f | %.4f | %.2f | %.3f | %.0f |" % (
                LABEL[algo], m("mean_stretch"), m("mean_delay_ms"), m("mean_loss"), m("mean_throughput_mbps"),
                m("e2e_loss"), m("e2e_delay_ms"), m("t_lear"), m("n_changed_mean")))
        L += ["", "### Comparaison avec l'article : écart moyen « DRSIR plus bas que X de … % »", "",
              "Valeur positive = DRSIR plus bas (meilleur pour délai, perte et stretch ; l'article présente aussi un débit "
              "plus bas comme le signe de chemins moins chargés).", "",
              "| Métrique | Comparé à | Nous (%) | Article (%) |", "|---|---|---|---|"]
        paper = PAPER.get(topo, {})
        for key, title, _u in METRICS:
            others = ["rsir", "dijkstra_delay", "dijkstra_loss", "dijkstra_bw", "dijkstra_comp", "drsir_onehot"]
            for o in others:
                rel = _rel(rows, topo, key, o)
                if rel is None:
                    continue
                p = paper.get(key, {}).get(o, "—")
                if key == "mean_loss" and o.startswith("dijkstra"):
                    p = "%s (groupe)" % paper.get(key, {}).get("dijkstra (moyenne des 4)", "—")
                L.append("| %s | %s | %s | %s |" % (title, LABEL[o], _fmt_rel(rel), p))
        L.append("")
        rel, r = _rel(rows, topo, "mean_delay_ms", "rsir"), paper.get("mean_delay_ms", {}).get("rsir")
        if rel is not None and r is not None:
            ok = rel["pct"] is not None and rel["pct"] > 0
            verdict = "même sens que l'article" if ok else "**sens contraire** à l'article"
            L += ["**Point clé (délai DRSIR vs RSIR)** : article, DRSIR %d %% plus bas ; nous : %s (%.3f ms contre %.3f ms, %s)."
                  % (r, _fmt_rel(rel) + (" %" if ok else ""), rel["drsir"], rel["other"], verdict), ""]
    if reactions:
        L += ["## Réaction à un changement de topologie (section V-E-4)", "",
              "Moyennes sur les pannes (sens « panne »). Figure : `fig_reaction.png`.%s" % (
                  " Temps **modélisés** sur le simulateur (t_chad fixé à 1 s)." if label.startswith("SIM") else ""), "",
              "| Topologie | Algorithme | n | t_chad | t_proc | t_lear | t_inst | Total | Bout en bout | Article (t_chad + t_lear + t_inst = total) |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for topo, algo in sorted({(r["topology"], r["algorithm"]) for r in reactions}):
            ds = [r for r in reactions if r["topology"] == topo and r["algorithm"] == algo and r["direction"] == "down"]
            if not ds:
                continue
            m = lambda k: statistics.mean([x[k] for x in ds if x.get(k) is not None] or [float("nan")])
            p = PAPER_REACTION.get(topo, {}).get(algo)
            L.append("| %s | %s | %d | %.3f | %.3f | %.3f | %.3f | %.3f | %s | %s |" % (
                topo, LABEL[algo], len(ds), m("t_chad"), m("t_proc"), m("t_lear"), m("t_inst"), m("total"),
                "%.3f" % m("t_end_to_end") if any(x.get("t_end_to_end") for x in ds) else "—",
                "%.1f + %.1f + %.1f = %.1f s" % p if p else "—"))
        L.append("")
    if resources:
        L += ["## Ressources des agents (Fig. 6, 48 nœuds)", "", "Figure : `fig6_resources.png`. CPU en % d'un cœur "
              "(l'article donne 29 % et 32 % de CPU, 279 et 287 Mo de « mémoire de stockage » et environ 2,5 % de RAM, "
              "sur une autre machine).", "", "| Algorithme | CPU moyen (%) | CPU max (%) | RSS moyen (Mo) | RAM (%) |",
              "|---|---|---|---|---|"]
        for algo in ALGOS:
            a = [r for r in resources if r["algorithm"] == algo]
            if a:
                L.append("| %s | %.1f | %.1f | %.0f | %.2f |" % (
                    LABEL[algo], statistics.mean(x["cpu_percent_mean"] for x in a),
                    max(x["cpu_percent_max"] for x in a), statistics.mean(x["rss_mb_mean"] for x in a),
                    statistics.mean(x["mem_percent_mean"] for x in a)))
        L.append("")
    L += ["## Différences de protocole à garder en tête", "",
          "- Machine, versions et échelle du trafic différentes de l'article (voir `docs/ecarts.md`).",
          "- Durée de mesure par matrice : %s cycles de 10 s (l'article : 28 cycles pour 23 nœuds, 38 pour 48)." % prof.get("measure_cycles"),
          "- Perte mesurée par les compteurs des règles (Mininet) : la formule de l'article sur les compteurs de ports ne voit pas les pertes en file (écart M5).",
          "- « DRSIR one-hot* » est notre amélioration (encodage de l'état), absente de l'article.", ""]
    return "\n".join(L)
