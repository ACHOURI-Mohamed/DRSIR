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


# ----------------------------------------------------------------------------- end-to-end accounting
def _traffic_dir(tmp, sent=True):
    import json as _j

    t = os.path.join(tmp, "traffic")
    os.makedirs(t)
    _j.dump({"src": 1, "flows": [["10.0.0.2", 1.0], ["10.0.0.3", 1.0], ["10.0.0.4", 1e-6]]},
            open(os.path.join(t, "spec_h1.json"), "w"))
    _j.dump({"t": 110.0, "sources": {"1": {"packets": 90, "bytes": 0, "first_seq": 0, "max_seq": 99,
                                           "delay_sum_ms": 90.0, "delay_max_ms": 2.0}}},
            open(os.path.join(t, "recv_h2.json"), "w"))
    _j.dump({"t": 110.0, "sources": {}}, open(os.path.join(t, "recv_h3.json"), "w"))
    _j.dump({"t": 110.0, "sources": {}}, open(os.path.join(t, "recv_h4.json"), "w"))
    if sent:
        _j.dump({"src": 1, "flows": {"10.0.0.2": {"attempted": 100, "sent": 100, "enobufs": 0, "mbps": 1.0},
                                     "10.0.0.3": {"attempted": 100, "sent": 98, "enobufs": 2, "mbps": 1.0},
                                     "10.0.0.4": {"attempted": 0, "sent": 0, "enobufs": 0, "mbps": 1e-6}}},
                open(os.path.join(t, "sent_h1.json"), "w"))
    _j.dump({"traffic_started": 100.0}, open(os.path.join(tmp, "closed_loop.json"), "w"))


def test_a_flow_that_receives_nothing_counts_as_full_loss():
    import tempfile

    from drsir.experiments.campaign import traffic_truth

    with tempfile.TemporaryDirectory() as tmp:
        _traffic_dir(tmp)
        t = traffic_truth(tmp)
    assert t["flows"] == 3 and t["flows_received"] == 1
    assert t["flows_zero"] == 1 and t["flows_below_one_packet"] == 1
    assert t["pkts_attempted"] == 200 and t["pkts_received"] == 90 and t["enobufs"] == 2
    assert t["e2e_loss_sent"] == pytest.approx(1 - 90 / 200)       # the silent flow is 100 % loss
    assert t["e2e_loss"] == pytest.approx(0.1)                     # v2 formula: the silent flow is invisible
    assert t["e2e_delay_ms"] == pytest.approx(1.0) and t["e2e_delay_flow_ms"] == pytest.approx(1.0)


def test_estimate_without_sender_counters():
    import tempfile

    from drsir.experiments.campaign import traffic_truth

    with tempfile.TemporaryDirectory() as tmp:
        _traffic_dir(tmp, sent=False)
        t = traffic_truth(tmp)
    # 10 s at 1 Mbit/s = 850 packets of 1470 B due on the silent flow; 100 on the received one
    assert t["e2e_loss_sent"] is None and t["flows_zero_est"] == 1
    assert t["pkts_attempted_est"] == 100 + 850
    assert t["e2e_loss_est"] == pytest.approx(1 - 90 / 950)


def test_udpgen_counts_sent_packets_and_drains_on_sigterm(tmp_path):
    import json as _j
    import signal
    import socket
    import subprocess
    import sys
    import time

    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.bind(("0.0.0.0", 5001))
    except OSError:
        pytest.skip("UDP port 5001 busy")
    finally:
        probe.close()
    gen = os.path.join(REPO_ROOT, "drsir", "topology", "udpgen.py")
    spec = tmp_path / "spec_h9.json"
    spec.write_text(_j.dumps({"src": 9, "flows": [["127.0.0.1", 2.0], ["127.0.0.2", 0.00001]]}))
    recv = subprocess.Popen([sys.executable, "-I", gen, "recv", "--out", str(tmp_path / "recv.json"), "--drain", "0.5"])
    time.sleep(0.4)
    send = subprocess.Popen([sys.executable, "-I", gen, "send", "--spec", str(spec)])
    time.sleep(1.5)
    send.send_signal(signal.SIGTERM)
    recv.send_signal(signal.SIGTERM)
    assert send.wait(5) == 0 and recv.wait(5) == 0
    s = _j.loads((tmp_path / "sent_h9.json").read_text())
    r = _j.loads((tmp_path / "recv.json").read_text())
    assert s["final"] and r["final"]
    assert s["flows"]["127.0.0.2"]["attempted"] == 0
    n = s["flows"]["127.0.0.1"]["attempted"]
    assert n > 100 and r["sources"]["9"]["packets"] == n


def test_a_pair_missing_from_the_routing_document_keeps_its_path():
    from drsir.config import load_config
    from drsir.topology.model import load_topology
    from drsir.topology.sim import SimNetwork

    cfg = load_config()
    net = SimNetwork(load_topology("debug8", REPO_ROOT), cfg["sim"])
    assert net.install({(1, 2): [1, 2], (1, 3): [1, 2, 3]}) == [(1, 2), (1, 3)]
    assert net.install({(1, 2): [1, 5, 6, 2]}) == [(1, 2)]          # (1, 3) absent: unreachable view
    assert net.routes[(1, 3)] == [1, 2, 3]
