"""Processing Module: PathStateProcessor (report E.2, E.3.2; paper IV-A-3).

Reads the Network Data Repository, computes link metrics, path metrics for the k
candidate paths of every source-destination pair, and writes the Path-state Data
Repository. Normalisation (Min-Max) is also provided here (report class diagram:
normalize(metrics)) and used by the Environment to build rewards.

Units: bandwidth Mbps, delay ms, loss ratio in [0, 1].
"""
from __future__ import annotations

import time
from itertools import islice
from typing import Any, Dict, List, Optional, Sequence, Tuple

import networkx as nx

DLink = Tuple[int, int]
Pair = Tuple[int, int]


def _dkey(u: int, v: int) -> str:
    return "%d-%d" % (u, v)


class ClampCounter:
    """Counts measurements forced back into their physical range (report 5.2)."""

    def __init__(self) -> None:
        self.counts: Dict[str, int] = {"loss_low": 0, "loss_high": 0, "bwa_low": 0, "delay_neg": 0,
                                       "counter_reset": 0, "missing_delay": 0, "total_links": 0}

    def clamp(self, name: str, value: float, lo: Optional[float] = None, hi: Optional[float] = None) -> float:
        if lo is not None and value < lo:
            self.counts[name + ("_low" if name != "delay" else "_neg")] += 1
            return lo
        if hi is not None and value > hi:
            self.counts[name + "_high"] += 1
            return hi
        return value


class PathStateProcessor:
    def __init__(self, k: int = 20, loss_formula: str = "interval_bytes", used_bw_direction: str = "tx",
                 min_bwa_mbps: float = 0.001, clamp: bool = True):
        if loss_formula not in ("auto", "interval_bytes", "flow_offered", "cumulative_packets"):
            raise ValueError(loss_formula)
        if used_bw_direction not in ("tx", "tx_plus_rx"):
            raise ValueError(used_bw_direction)
        self.k = k
        self.loss_formula = loss_formula
        self.used_bw_direction = used_bw_direction
        self.min_bwa = min_bwa_mbps
        self.do_clamp = clamp
        self._paths_cache_key: Optional[Tuple] = None
        self._paths_cache: Dict[Pair, List[List[int]]] = {}
        self._last_delay: Dict[DLink, float] = {}
        self.seq = 0

    @classmethod
    def from_config(cls, cfg: Dict[str, Any]) -> "PathStateProcessor":
        p = cfg["processing"]
        return cls(k=int(p["k"]), loss_formula=p["loss_formula"], used_bw_direction=p["used_bw_direction"],
                   min_bwa_mbps=float(p["min_bwa_mbps"]), clamp=bool(p["clamp"]))

    # ------------------------------------------------------------------ link metrics (E.2.1)
    def link_metrics(self, nd: Dict[str, Any], clamps: Optional[ClampCounter] = None
                     ) -> Dict[DLink, Dict[str, float]]:
        """Per directed link (u -> v): bwu, bwa, loss, delay, capacity.

        bwu  = (b_t2 - b_t1) / p                  b = bytes transmitted by u on the port facing v
        bwa  = cap - bwu
        l    = (btx_t1->t2(u) - brx_t1->t2(v)) / btx_t1->t2(u)       (interval_bytes, report)
               the report writes (btx_t1 - brx_t2)/btx_t1; with cumulative counters this only
               makes sense for the bytes sent and received during the interval [t1, t2].
        d    = d_lldp(u->v) - rtt_echo(u)/2 - rtt_echo(v)/2
        """
        clamps = clamps or ClampCounter()
        topo = nd["topology"]
        samples = nd.get("port_stats") or []
        prev = samples[-2] if len(samples) >= 2 else None
        curr = samples[-1] if samples else None
        echo = nd.get("delay", {}).get("echo_rtt_ms", {})
        lldp = nd.get("delay", {}).get("lldp_ms", {})
        out: Dict[DLink, Dict[str, float]] = {}
        for u, pu, v, pv in topo["links"]:
            clamps.counts["total_links"] += 1
            cap = float(nd["capacities"][_dkey(u, v)])
            bwu, loss = 0.0, 0.0
            if prev is not None and curr is not None:
                bwu, loss = self._rates(prev, curr, u, pu, v, pv, clamps)
            bwa = cap - bwu
            if self.do_clamp:
                bwa = clamps.clamp("bwa", bwa, lo=self.min_bwa)
                loss = clamps.clamp("loss", loss, lo=0.0, hi=1.0)
            # delay
            key = _dkey(u, v)
            if key in lldp and str(u) in echo and str(v) in echo:
                delay = float(lldp[key]) - float(echo[str(u)]) / 2.0 - float(echo[str(v)]) / 2.0
                if self.do_clamp:
                    delay = clamps.clamp("delay", delay, lo=0.0)
                self._last_delay[(u, v)] = delay
            else:
                clamps.counts["missing_delay"] += 1
                delay = self._last_delay.get((u, v), 0.0)
            out[(u, v)] = {"capacity_mbps": cap, "bwu_mbps": bwu, "bwa_mbps": bwa, "loss": loss, "delay_ms": delay}
        return out

    def _rates(self, prev, curr, u, pu, v, pv, clamps: ClampCounter) -> Tuple[float, float]:
        su_prev = prev["switches"].get(str(u))
        su_curr = curr["switches"].get(str(u))
        sv_prev = prev["switches"].get(str(v))
        sv_curr = curr["switches"].get(str(v))
        if not (su_prev and su_curr and sv_prev and sv_curr):
            return 0.0, 0.0
        pu_prev, pu_curr = su_prev["ports"].get(str(pu)), su_curr["ports"].get(str(pu))
        pv_prev, pv_curr = sv_prev["ports"].get(str(pv)), sv_curr["ports"].get(str(pv))
        if not (pu_prev and pu_curr and pv_prev and pv_curr):
            return 0.0, 0.0
        p = float(su_curr["t"]) - float(su_prev["t"])
        d_tx = pu_curr["tx_bytes"] - pu_prev["tx_bytes"]
        d_rx_u = pu_curr["rx_bytes"] - pu_prev["rx_bytes"]
        d_rx_v = pv_curr["rx_bytes"] - pv_prev["rx_bytes"]
        if d_tx < 0 or d_rx_v < 0 or d_rx_u < 0:  # counters restarted (port re-created)
            clamps.counts["counter_reset"] += 1
            d_tx, d_rx_v, d_rx_u = max(d_tx, 0), max(d_rx_v, 0), max(d_rx_u, 0)
        moved = d_tx + (d_rx_u if self.used_bw_direction == "tx_plus_rx" else 0)
        bwu = moved * 8.0 / p / 1e6 if p > 0 else 0.0
        formula = self.loss_formula
        if formula == "auto":
            formula = "flow_offered" if "flows" in su_curr else "interval_bytes"
        if formula == "flow_offered":
            if "offered" in su_curr:   # attributed with pre-install snapshots (OfferedAccumulator)
                offered = float(su_curr["offered"].get(str(pu), 0))
            else:
                offered = self.offered_bytes(su_prev.get("flows", {}), su_curr.get("flows", {}), pu)
            loss = (offered - d_rx_v) / offered if offered > 0 else 0.0
        elif formula == "interval_bytes":
            loss = (d_tx - d_rx_v) / d_tx if d_tx > 0 else 0.0
        else:  # authors' code: cumulative packet counters since start-up
            tx = pu_curr["tx_packets"]
            loss = (tx - pv_curr["rx_packets"]) / tx if tx > 0 else 0.0
        return bwu, loss

    @staticmethod
    def offered_bytes(prev_flows: Dict[str, Any], curr_flows: Dict[str, Any], port: int) -> float:
        """Bytes handed to `port` during the interval = sum of the byte-counter increments of the
        pair rules that currently output to that port. A rule that is new (or whose counter went
        backwards) contributes its whole current count. Rules deleted during the interval are lost,
        so right after a route change the offered load (hence the loss) can be underestimated."""
        total = 0.0
        for key, (out_port, nbytes, _pk) in curr_flows.items():
            if int(out_port) != int(port):
                continue
            before = prev_flows.get(key)
            total += nbytes - before[1] if before is not None and nbytes >= before[1] else nbytes
        return total

    # ------------------------------------------------------------------ path metrics (E.2.2)
    @staticmethod
    def path_metrics(path: Sequence[int], links: Dict[DLink, Dict[str, float]]) -> Tuple[float, float, float]:
        """Equations 2-4: bwa = min, delay = sum, loss = 1 - prod(1 - l)."""
        hops = list(zip(path, path[1:]))
        if not hops:
            raise ValueError("a path needs at least one link")
        bwa = min(links[h]["bwa_mbps"] for h in hops)
        delay = sum(links[h]["delay_ms"] for h in hops)
        keep = 1.0
        for h in hops:
            keep *= 1.0 - links[h]["loss"]
        return bwa, delay, 1.0 - keep

    # ------------------------------------------------------------------ k shortest paths (E.2.4)
    @staticmethod
    def graph_from_links(links: Sequence[Sequence[int]], switches: Sequence[int]) -> nx.Graph:
        """Undirected graph of the links discovered in BOTH directions (a link being rediscovered
        is usable only once each end has seen the other's probe)."""
        directed = {(l[0], l[2]) for l in links}
        g = nx.Graph()
        g.add_nodes_from(sorted(switches))
        g.add_edges_from(sorted({(min(u, v), max(u, v)) for u, v in directed if (v, u) in directed}))
        return g

    def k_shortest_paths(self, graph: nx.Graph, src: int, dst: int) -> List[List[int]]:
        """Up to k loop-free paths in increasing hop count (Yen's algorithm via networkx)."""
        try:
            return [list(p) for p in islice(nx.shortest_simple_paths(graph, src, dst), self.k)]
        except nx.NetworkXNoPath:
            return []

    def all_k_paths(self, nd: Dict[str, Any]) -> Dict[Pair, List[List[int]]]:
        topo = nd["topology"]
        key = (tuple(topo["switches"]), tuple(sorted(tuple(l) for l in topo["links"])))
        if key != self._paths_cache_key:
            g = self.graph_from_links(topo["links"], topo["switches"])
            nodes = sorted(topo["switches"])
            self._paths_cache = {(s, d): self.k_shortest_paths(g, s, d) for s in nodes for d in nodes if s != d}
            self._paths_cache_key = key
        return self._paths_cache

    # ------------------------------------------------------------------ normalisation (E.2.3)
    @staticmethod
    def normalize(values: Sequence[float], a: float = 0.0, b: float = 1.0) -> List[float]:
        """Min-Max to [a, b]; if all values are equal, every value maps to (a + b) / 2 (authors' code)."""
        lo, hi = min(values), max(values)
        if hi == lo:
            return [(a + b) / 2.0] * len(values)
        return [a + (b - a) * (x - lo) / (hi - lo) for x in values]

    # ------------------------------------------------------------------ repository document
    def build(self, nd: Dict[str, Any]) -> Dict[str, Any]:
        t0 = time.perf_counter()
        clamps = ClampCounter()
        links = self.link_metrics(nd, clamps)
        t_links = time.perf_counter()
        k_paths = self.all_k_paths(nd)
        t_paths = time.perf_counter()
        pairs: Dict[str, Dict[str, Any]] = {}
        for (s, d), paths in k_paths.items():
            if not paths:
                continue
            m = [self.path_metrics(p, links) for p in paths]
            pairs[_dkey(s, d)] = {"paths": paths, "bwa": [x[0] for x in m],
                                  "delay": [x[1] for x in m], "loss": [x[2] for x in m]}
        self.seq += 1
        return {
            "seq": self.seq,
            "cycle_id": nd.get("cycle_id"),
            "source_seq": nd.get("seq"),
            "backend": nd.get("backend"),
            "topo_version": nd["topology"].get("version"),
            "k": self.k,
            "links": {_dkey(u, v): m for (u, v), m in links.items()},
            "pairs": pairs,
            "clamps": clamps.counts,
            "timings": {"link_metrics_s": t_links - t0, "k_paths_s": t_paths - t_links,
                        "path_metrics_s": time.perf_counter() - t_paths},
        }
