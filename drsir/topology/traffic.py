"""Traffic matrices: loading and scaling (standard library only).

A matrix file (data/tms/<topology>/TM-HH.json, written by drsir.data_prep) holds
demands [[src, dst, Mbps], ...] at the original scale. Two factors apply:
  * tm_scale: brings the matrix to the paper's emulated capacities
              (GÉANT matrices are in real Gbps; links were divided by 100, so 0.01)
  * scale:    traffic.scale, applied to BOTH capacities and demands to fit this machine
"""
from __future__ import annotations

import glob
import json
import os
from typing import Any, Dict, List, Tuple

Demands = Dict[Tuple[int, int], float]


def tm_dir(repo_root: str, topology: str) -> str:
    return os.path.join(repo_root, "data", "tms", topology)


def list_matrices(repo_root: str, topology: str) -> List[str]:
    return sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(tm_dir(repo_root, topology), "TM-*.json")))


def resolve_tm_scale(cfg: Dict[str, Any], topology: str) -> float:
    value = cfg["traffic"].get("tm_scale", "auto")
    if value == "auto":
        return 0.01 if topology == "geant23" else 1.0
    return float(value)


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
