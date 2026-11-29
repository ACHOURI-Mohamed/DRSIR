"""Knowledge process core: Processing Module + Routing Module, one call per cycle.

handle(network_data) performs steps 2 and 3 of the cycle (report D.3):
  Network Data Repository -> PathStateProcessor -> Path-state Data Repository
  -> routing strategy (DRSIR, RSIR or a Dijkstra baseline) -> Routing Paths Repository
It never runs inside the Ryu process (eventlet would be blocked by training).
"""
from __future__ import annotations

import math
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from drsir.baselines.dijkstra import DIJKSTRA_VARIANTS, dijkstra_routes, hop_lengths, mean_stretch
from drsir.processing.path_state import PathStateProcessor
from drsir.repositories.store import Repositories, TimeSeriesStore, pair_key, split_pair

Pair = Tuple[int, int]
StrategyResult = Tuple[Dict[Pair, List[int]], Dict[str, Any]]

ALGORITHMS = ("drsir", "drsir_onehot", "rsir") + DIJKSTRA_VARIANTS
# references for the DQN diagnostics (docs/results/investigation), not offered in the dashboard:
#   diag_random_index  every pair takes a uniformly random candidate path, redrawn each cycle
#   diag_fixed_index   every pair takes candidate path number diag.fixed_index (or its last one)
DIAGNOSTICS = ("diag_random_index", "diag_fixed_index")


def _links_from_doc(ps: Dict[str, Any]) -> Dict[Tuple[int, int], Dict[str, float]]:
    """Directed link metrics, restricted to links known in both directions."""
    links = {split_pair(k): v for k, v in ps["links"].items()}
    return {(u, v): m for (u, v), m in links.items() if (v, u) in links}


class KnowledgeService:
    def __init__(self, cfg: Dict[str, Any], repos: Repositories, ts: Optional[TimeSeriesStore] = None):
        self.cfg = cfg
        self.repos = repos
        self.ts = ts
        self.processor = PathStateProcessor.from_config(cfg)
        self.algorithm = cfg["algorithm"]
        self.seq = 0
        self.last_routes: Dict[Pair, List[int]] = {}
        self._agents: Dict[str, Any] = {}  # warm-start state per algorithm

    def set_algorithm(self, name: str) -> None:
        if name not in ALGORITHMS:
            raise ValueError("unknown algorithm %r" % name)
        self.algorithm = name

    # ------------------------------------------------------------------ strategies
    def _strategy(self, name: str) -> Callable[[Dict[str, Any], Dict[str, Any]], StrategyResult]:
        if name in DIJKSTRA_VARIANTS:
            comp_form = self.cfg.get("baselines", {}).get("comp_form", "authors")

            def run(ps: Dict[str, Any], nd: Dict[str, Any]) -> StrategyResult:
                routes = dijkstra_routes(name, nd["topology"]["switches"], _links_from_doc(ps), comp_form)
                return routes, {}
            return run
        if name in ("drsir", "drsir_onehot"):
            from drsir.routing.routing_module import RoutingModule

            cfg = self.cfg
            if name == "drsir_onehot":   # proposed improvement: one-hot state encoding + 200 episodes
                imp = self.cfg.get("improvement", {})
                cfg = dict(self.cfg, dqn=dict(self.cfg["dqn"], state_encoding="onehot",
                                              episodes=imp.get("episodes", 200)))
            return lambda ps, nd: RoutingModule(cfg, self._agents).run_algorithm1(ps)
        if name in DIAGNOSTICS:
            import random

            def run_diag(ps: Dict[str, Any], nd: Dict[str, Any]) -> StrategyResult:
                rnd = random.Random(int(self.cfg["seed"]) * 7919 + int(ps.get("cycle_id") or 0))
                j = int(self.cfg.get("diag", {}).get("fixed_index", 0))
                routes = {}
                for key, entry in ps["pairs"].items():
                    paths = entry["paths"]
                    if paths:
                        idx = rnd.randrange(len(paths)) if name == "diag_random_index" else min(j, len(paths) - 1)
                        routes[split_pair(key)] = list(paths[idx])
                return routes, {}
            return run_diag
        if name == "rsir":
            from drsir.baselines.rsir import RSIRRouting

            return lambda ps, nd: RSIRRouting(self.cfg, self._agents).run(ps)
        raise ValueError("unknown algorithm %r" % name)

    # ------------------------------------------------------------------ one cycle
    def handle(self, nd: Dict[str, Any], trigger: str = "periodic") -> Dict[str, Any]:
        t0 = time.perf_counter()
        ps = self.processor.build(nd)
        self.repos.write_path_state(ps)
        t_proc = time.perf_counter() - t0

        t1 = time.perf_counter()
        routes, info = self._strategy(self.algorithm)(ps, nd)
        t_lear = time.perf_counter() - t1

        changed = sorted(p for p, path in routes.items() if self.last_routes.get(p) != path)
        self.last_routes = routes
        self.seq += 1
        doc = {
            "seq": self.seq,
            "cycle_id": nd.get("cycle_id"),
            "source_seq": nd.get("seq"),
            "backend": nd.get("backend"),
            "algorithm": self.algorithm,
            "trigger": trigger,
            "topo_version": nd["topology"].get("version"),
            "paths": {pair_key(*p): path for p, path in sorted(routes.items())},
            "timings": {"t_proc": t_proc, "t_lear": t_lear},
            "n_changed": len(changed),
            "info": {k: v for k, v in info.items() if k not in ("training", "q_values")},
        }
        self.repos.write_routing_paths(doc)
        if info.get("q_values") is not None:
            self.repos_extra("q_values.json", {"seq": self.seq, "algorithm": self.algorithm,
                                               "q_values": info["q_values"]})
        summary = self.cycle_metrics(ps, nd, routes)
        summary.update({"cycle_id": nd.get("cycle_id"), "t": time.time(), "backend": nd.get("backend"),
                        "algorithm": self.algorithm, "trigger": trigger, "t_proc": t_proc,
                        "t_lear": t_lear, "n_changed": len(changed), "routing_seq": self.seq,
                        "clamps": ps["clamps"]})
        if self.ts is not None:
            if info.get("training"):
                self.ts.add_training(int(nd.get("cycle_id") or 0), summary["t"], self.algorithm, info["training"])
        return summary

    def repos_extra(self, name: str, obj: Dict[str, Any]) -> None:
        from drsir.repositories.store import atomic_write_json

        atomic_write_json(self.repos.path(name), obj)

    # ------------------------------------------------------------------ metrics
    @staticmethod
    def cycle_metrics(ps: Dict[str, Any], nd: Dict[str, Any], routes: Dict[Pair, List[int]]) -> Dict[str, Any]:
        """Paper V-B metrics from the controller's view: mean link delay, loss, throughput; mean stretch."""
        links = _links_from_doc(ps)
        n = len(links)
        mean = (lambda key: sum(m[key] for m in links.values()) / n) if n else (lambda key: math.nan)
        shortest = hop_lengths(nd["topology"]["switches"], links)
        return {"mean_delay_ms": mean("delay_ms"), "mean_loss": mean("loss"),
                "mean_throughput_mbps": mean("bwu_mbps"), "mean_stretch": mean_stretch(routes, shortest)}
