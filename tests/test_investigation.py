"""Options added after the standard campaign (docs/results/investigation, campaign v2)."""
import os

import numpy as np
import pytest

from drsir.config import REPO_ROOT, load_config
from drsir.knowledge.service import KnowledgeService
from drsir.monitoring.netdata import OfferedAccumulator
from drsir.processing.path_state import PathStateProcessor
from drsir.routing.routing_module import RoutingModule
from tests.test_phase3_routing import cfg_with, small_ps


# ----------------------------------------------------------------------------- loss attribution
def test_offered_accumulator_credits_bytes_to_the_port_used_at_the_time():
    acc = OfferedAccumulator()
    acc.absorb(1, {"1-2": [2, 1000, 1]})          # periodic reading, interval starts
    assert acc.cut(1) == {"2": 1000}
    acc.absorb(1, {"1-2": [2, 1600, 2]})          # pre-install snapshot: 600 B went out of port 2
    acc.absorb(1, {"1-2": [3, 2000, 3]})          # periodic reading after MODIFY to port 3: 400 B on 3
    assert acc.cut(1) == {"2": 600, "3": 400}
    acc.absorb(1, {"1-2": [3, 2500, 4], "1-3": [2, 70, 1]})   # a new rule counts from zero
    assert acc.cut(1) == {"3": 500, "2": 70}


def test_without_snapshot_the_whole_increment_goes_to_the_new_port():
    prev = {"1-2": [2, 1000, 1]}
    curr = {"1-2": [3, 2000, 3]}
    assert PathStateProcessor.offered_bytes(prev, curr, 3) == 1000   # 600 B never crossed port 3
    assert PathStateProcessor.offered_bytes(prev, curr, 2) == 0


def _sample(t, tx_u, rx_v, offered=None):
    s = {"t": t, "ports": {"2": {"tx_bytes": tx_u, "rx_bytes": 0, "tx_packets": 0, "rx_packets": 0}},
         "flows": {"1-2": [2, tx_u, 0]}}
    if offered is not None:
        s["offered"] = offered
    return {"cycle_id": 1, "switches": {"1": s, "2": {"t": t, "ports": {
        "2": {"tx_bytes": 0, "rx_bytes": rx_v, "tx_packets": 0, "rx_packets": 0}}}}}


def test_processor_prefers_attributed_offered_bytes():
    proc = PathStateProcessor(loss_formula="auto")
    prev, curr = _sample(0.0, 0, 0), _sample(10.0, 1000, 800, offered={"2": 1000})
    _bwu, loss = proc._rates(prev, curr, 1, 2, 2, 2, __import__("drsir.processing.path_state",
                                                                 fromlist=["ClampCounter"]).ClampCounter())
    assert loss == pytest.approx(0.2)


# ----------------------------------------------------------------------------- agent options
def test_authors_agent_drops_the_last_transition_of_each_episode():
    cfg = cfg_with(dqn__store_last_transition="false", dqn__episodes=3, dqn__steps_per_episode=5, dqn__rss=1000)
    rm = RoutingModule(cfg, {}, seed=1)
    _routes, info = rm.run_algorithm1(small_ps())
    assert info["steps"] == 15 and info["train_steps"] == 0
    cfg2 = cfg_with(dqn__store_last_transition="true", dqn__episodes=3, dqn__steps_per_episode=5, dqn__rss=1000)
    # 3 episodes x 5 steps: 12 stored without the last transitions, 15 with them
    import drsir.routing.routing_module as rmod

    sizes = []
    orig = rmod.DQNAgent.store

    def spy(self, e):
        sizes.append(1)
        return orig(self, e)

    rmod.DQNAgent.store = spy
    try:
        RoutingModule(cfg, {}, seed=1).run_algorithm1(small_ps())
        n_without = len(sizes)
        sizes.clear()
        RoutingModule(cfg2, {}, seed=1).run_algorithm1(small_ps())
        n_with = len(sizes)
    finally:
        rmod.DQNAgent.store = orig
    assert (n_without, n_with) == (12, 15)


def test_fixed_seed_mode_gives_identical_runs_on_the_same_snapshot():
    cfg = cfg_with(dqn__seed_mode="fixed", dqn__episodes=5)
    ps1, ps2 = small_ps(), dict(small_ps(), cycle_id=7, seq=9)
    r1, i1 = RoutingModule(cfg, {}).run_algorithm1(ps1)
    r2, i2 = RoutingModule(cfg, {}).run_algorithm1(ps2)
    assert i1["seed"] == i2["seed"] and r1 == r2
    cfg_pc = cfg_with(dqn__episodes=5)
    assert RoutingModule(cfg_pc, {})._seed(ps1) != RoutingModule(cfg_pc, {})._seed(ps2)


def test_diagnostic_strategies():
    from drsir.repositories.store import Repositories
    import tempfile

    ps = small_ps()
    with tempfile.TemporaryDirectory() as tmp:
        for name, j in (("diag_fixed_index", 3), ("diag_random_index", 0)):
            cfg = cfg_with(algorithm=name, diag__fixed_index=j)
            ks = KnowledgeService(cfg, Repositories(tmp))
            routes, _ = ks._strategy(name)(ps, {})
            assert len(routes) == 6
            if name == "diag_fixed_index":
                assert routes[(1, 3)] == ps["pairs"]["1-3"]["paths"][3]
                assert routes[(1, 2)] == ps["pairs"]["1-2"]["paths"][1]    # only 2 paths: keeps the last


# ----------------------------------------------------------------------------- traffic calibration
@pytest.mark.skipif(not os.path.isdir(os.path.join(REPO_ROOT, "data", "tms", "geant23")), reason="make data")
@pytest.mark.parametrize("topology", ["geant23", "ba48"])
def test_peak_hops_calibration_puts_the_busiest_link_at_the_target(topology):
    from drsir.topology.model import load_topology
    from drsir.topology.traffic import (hop_utilisation, list_matrices, load_matrix, resolve_tm_scale,
                                        scaled_demands)

    cfg = load_config(overrides=["topology=%s" % topology])
    s = resolve_tm_scale(cfg, topology)
    topo = load_topology(topology, REPO_ROOT)
    peak = max(max(hop_utilisation(topo, scaled_demands(load_matrix(REPO_ROOT, topology, tm), s, 1.0)).values())
               for tm in list_matrices(REPO_ROOT, topology))
    assert peak == pytest.approx(float(cfg["traffic"]["target_peak_util"]))
    authors = load_config(overrides=["topology=%s" % topology, "traffic.calibration=authors"])
    assert resolve_tm_scale(authors, topology) == (0.01 if topology == "geant23" else 1.0)
