"""Traffic matrices: loading and scaling (standard library only).

A matrix file (data/tms/<topology>/TM-HH.json, written by drsir.data_prep) holds
demands [[src, dst, Mbps], ...] at the original scale. Two factors apply:
  * tm_scale: traffic only. 'auto' follows traffic.calibration:
              peak_hops (default): one factor per topology such that, at the busiest hour of
                the day, the most loaded link under hop-count routing runs at
                traffic.target_peak_util of its capacity (same rule for every topology);
              authors: the authors' factors (GÉANT x0.01 for links divided by 100, BA-48 x1).
  * scale:    traffic.scale, applied to BOTH capacities and demands to fit this machine
              (utilisations do not depend on it)
"""
from __future__ import annotations

import functools
import glob
import json
import os
from typing import Any, Dict, List, Tuple

Demands = Dict[Tuple[int, int], float]


def tm_dir(repo_root: str, topology: str) -> str:
    return os.path.join(repo_root, "data", "tms", topology)


def list_matrices(repo_root: str, topology: str) -> List[str]:
    return sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(tm_dir(repo_root, topology), "TM-*.json")))


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AUTHORS_TM_SCALE = {"geant23": 0.01}


def hop_utilisation(topo, demands: Demands) -> Dict[Tuple[int, int], float]:
    """Directed link utilisation when every demand follows the controller's BFS shortest path."""
    from drsir.topology.model import bootstrap_routes

    routes = bootstrap_routes(topo)
    load: Dict[Tuple[int, int], float] = {}
    for pair, mbps in demands.items():
        path = routes.get(pair) or []
        for u, v in zip(path, path[1:]):
            load[(u, v)] = load.get((u, v), 0.0) + mbps
    util = {}
    for a, b in topo.links():
        cap = topo.link_capacity(a, b)
        util[(a, b)] = load.get((a, b), 0.0) / cap
        util[(b, a)] = load.get((b, a), 0.0) / cap
    return util


@functools.lru_cache(maxsize=None)
def peak_hop_utilisation(repo_root: str, topology: str) -> float:
    """Max over the day's matrices of the max link utilisation under hop routing, at tm_scale 1."""
    from drsir.topology.model import load_topology

    topo = load_topology(topology, repo_root)
    peak = 0.0
    for name in list_matrices(repo_root, topology):
        util = hop_utilisation(topo, scaled_demands(load_matrix(repo_root, topology, name), 1.0, 1.0))
        peak = max(peak, max(util.values()))
    return peak


def resolve_tm_scale(cfg: Dict[str, Any], topology: str) -> float:
    tr = cfg["traffic"]
    value = tr.get("tm_scale", "auto")
    if value != "auto":
        return float(value)
    mode = tr.get("calibration", "peak_hops")
    if mode == "authors":
        return AUTHORS_TM_SCALE.get(topology, 1.0)
    if mode != "peak_hops":
        raise ValueError("unknown traffic.calibration %r" % mode)
    if not list_matrices(REPO_ROOT, topology):
        return 1.0  # no matrices (debug topology, uniform traffic)
    return float(tr.get("target_peak_util", 1.0)) / peak_hop_utilisation(REPO_ROOT, topology)


def load_matrix(repo_root: str, topology: str, name: str) -> Dict[str, Any]:
    with open(os.path.join(tm_dir(repo_root, topology), name + ".json"), "r", encoding="utf-8") as fh:
        return json.load(fh)


def scaled_demands(doc: Dict[str, Any], tm_scale: float, scale: float) -> Demands:
    out: Demands = {}
    for src, dst, mbps in doc["demands"]:
        if src != dst and mbps > 0:
            out[(int(src), int(dst))] = out.get((int(src), int(dst)), 0.0) + mbps * tm_scale * scale
    return out


def uniform_demands(nodes: List[int], mbps: float) -> Demands:
    """Synthetic all-pairs matrix, used for the debug topology."""
    return {(s, d): mbps for s in nodes for d in nodes if s != d}
