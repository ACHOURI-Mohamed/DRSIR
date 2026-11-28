"""Dijkstra baselines (paper V-E-1), computed on the controller's link metrics.

  dijkstra_hops   equal edge weights (also the stretch reference)
  dijkstra_delay  weight = instantaneous link delay
  dijkstra_loss   weight = instantaneous link loss ratio
  dijkstra_bw     weight = 1 / available bandwidth (authors' OSPF_bwd: 1/bwa, bwa floored)
  dijkstra_comp   comp_form=authors:    n(1/bwa) + n(d) + n(l), each Min-Max over all links to [0,100]
                                         (authors' OSPF_all/simple_delay.py calc_link_metric)
                  comp_form=equation9:  1/bwa + d + l in raw units (paper Eq. 9)

Weights are per directed link. Ties are broken deterministically (networkx on a
graph built from sorted nodes and edges).
"""
from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

import networkx as nx

from drsir.processing.path_state import PathStateProcessor

DLink = Tuple[int, int]
Pair = Tuple[int, int]

DIJKSTRA_VARIANTS = ("dijkstra_hops", "dijkstra_delay", "dijkstra_loss", "dijkstra_bw", "dijkstra_comp")


def link_weights(kind: str, links: Dict[DLink, Dict[str, float]], comp_form: str = "authors",
                 min_bwa: float = 0.005) -> Dict[DLink, float]:
    if kind == "dijkstra_hops":
        return {e: 1.0 for e in links}
    if kind == "dijkstra_delay":
        return {e: m["delay_ms"] for e, m in links.items()}
    if kind == "dijkstra_loss":
        return {e: m["loss"] for e, m in links.items()}
    inv_bw = {e: 1.0 / max(m["bwa_mbps"], min_bwa) for e, m in links.items()}
    if kind == "dijkstra_bw":
        return inv_bw
    if kind == "dijkstra_comp":
        if comp_form == "equation9":
            return {e: inv_bw[e] + m["delay_ms"] + m["loss"] for e, m in links.items()}
        keys = sorted(links)
        nb = PathStateProcessor.normalize([inv_bw[e] for e in keys], 0.0, 100.0)
        nd = PathStateProcessor.normalize([links[e]["delay_ms"] for e in keys], 0.0, 100.0)
        nl = PathStateProcessor.normalize([links[e]["loss"] for e in keys], 0.0, 100.0)
        return {e: nb[i] + nd[i] + nl[i] for i, e in enumerate(keys)}
    raise ValueError("unknown Dijkstra variant %r" % kind)


def dijkstra_routes(kind: str, switches: Sequence[int], links: Dict[DLink, Dict[str, float]],
                    comp_form: str = "authors") -> Dict[Pair, List[int]]:
    weights = link_weights(kind, links, comp_form)
    g = nx.DiGraph()
    g.add_nodes_from(sorted(switches))
    for e in sorted(weights):
        g.add_edge(e[0], e[1], weight=weights[e])
    routes: Dict[Pair, List[int]] = {}
    for s in sorted(switches):
        if kind == "dijkstra_hops":
            tree = nx.single_source_shortest_path(g, s)
        else:
            tree = nx.single_source_dijkstra_path(g, s, weight="weight")
        for d, path in tree.items():
            if d != s:
                routes[(s, d)] = list(path)
    return routes


def hop_lengths(switches: Sequence[int], links: Dict[DLink, Dict[str, float]]) -> Dict[Pair, int]:
    """Shortest hop count for every reachable pair (stretch reference)."""
    g = nx.DiGraph()
    g.add_nodes_from(sorted(switches))
    g.add_edges_from(sorted(links))
    out = {}
    for s, lengths in nx.all_pairs_shortest_path_length(g):
        for d, h in lengths.items():
            if d != s:
                out[(s, d)] = h
    return out


def mean_stretch(routes: Dict[Pair, List[int]], shortest: Dict[Pair, int]) -> float:
    """Mean over pairs of hops(path) / hops(shortest path)."""
    ratios = [(len(p) - 1) / shortest[pair] for pair, p in routes.items() if pair in shortest and shortest[pair] > 0]
    return sum(ratios) / len(ratios) if ratios else float("nan")
