"""Phase 1: repositories, config, topology model, simulator, one simulated cycle."""
import json
import os
import threading

import pytest

from drsir.config import REPO_ROOT, deep_merge, load_config, parse_override
from drsir.repositories.store import (Repositories, TimeSeriesStore, append_jsonl, atomic_write_json,
                                      read_json, read_jsonl)
from drsir.topology.model import HOST_PORT, Topology, bfs_path, bootstrap_routes, load_topology
from drsir.topology.sim import SimNetwork

DATA_READY = os.path.exists(os.path.join(REPO_ROOT, "data", "topologies", "geant23.json"))


def line_topo(caps=(10.0, 10.0)):
    links = [{"u": i + 1, "v": i + 2, "capacity_mbps": c, "delay_ms": 1.0} for i, c in enumerate(caps)]
    return Topology("line", range(1, len(caps) + 2), links)


# ----------------------------------------------------------------------------- config
def test_config_defaults_match_report_annexe2():
    cfg = load_config()
    d = cfg["dqn"]
    assert (d["hidden_layers"], d["neurons"], d["gamma"], d["rss"], d["batch_size"], d["tup"]) == (1, 50, 0.1, 400, 15, 100)
    assert d["eps_max"] == 1.0 and d["eps_decr"] == pytest.approx(1 / 400)
    assert cfg["processing"]["k"] == 20 and cfg["reward"]["betas"] == [1.0, 1.0, 1.0]
    assert cfg["monitoring"]["t_mon"] == 10.0 and cfg["monitoring"]["t_chad"] == 1.0


def test_config_overrides():
    assert parse_override("dqn.gamma=0.5") == {"dqn": {"gamma": 0.5}}
    assert parse_override("topology=geant23") == {"topology": "geant23"}
    merged = deep_merge({"a": {"b": 1, "c": 2}}, {"a": {"b": 3}})
    assert merged == {"a": {"b": 3, "c": 2}}
    cfg = load_config(overrides=["dqn.gamma=0.9", "dqn.state_encoding=onehot"])
    assert cfg["dqn"]["gamma"] == 0.9 and cfg["dqn"]["state_encoding"] == "onehot"
    assert cfg["dqn"]["neurons"] == 50  # untouched sibling


# ----------------------------------------------------------------------------- repositories
def test_atomic_json_roundtrip_and_no_temp_files(tmp_path):
    p = tmp_path / "x.json"
    atomic_write_json(str(p), {"seq": 1, "v": [1, 2]})
    assert read_json(str(p)) == {"seq": 1, "v": [1, 2]}
    assert [f for f in os.listdir(tmp_path) if f.startswith(".tmp-")] == []
    assert read_json(str(tmp_path / "missing.json"), default={}) == {}


def test_atomic_writes_never_expose_partial_documents(tmp_path):
    """A reader polling while a writer rewrites a large document always parses a complete one."""
    p = str(tmp_path / "big.json")
    atomic_write_json(p, {"seq": 0, "data": list(range(50000))})
    stop = threading.Event()
    errors = []

    def reader():
        while not stop.is_set():
            try:
                doc = read_json(p)
                assert len(doc["data"]) == 50000
            except Exception as exc:  # noqa: BLE001 - any failure is a test failure
                errors.append(exc)

    t = threading.Thread(target=reader)
    t.start()
    for i in range(1, 40):
        atomic_write_json(p, {"seq": i, "data": list(range(50000))})
    stop.set()
    t.join()
    assert errors == []
    assert read_json(p)["seq"] == 39


def test_jsonl_append_and_read(tmp_path):
    p = str(tmp_path / "ev.jsonl")
    for i in range(5):
        append_jsonl(p, {"i": i})
    assert [e["i"] for e in read_jsonl(p)] == [0, 1, 2, 3, 4]
    assert [e["i"] for e in read_jsonl(p, since_line=3)] == [3, 4]


def test_repositories_write_json_and_csv(tmp_path):
    r = Repositories(str(tmp_path))
    r.write_routing_paths({"seq": 1, "paths": {"1-3": [1, 2, 3]}})
    assert r.read_routing_paths()["paths"]["1-3"] == [1, 2, 3]
    assert open(r.path("routing_paths.csv")).read().splitlines() == ["src,dst,path", "1,3,1 2 3"]


def test_timeseries_store(tmp_path):
    ts = TimeSeriesStore(str(tmp_path / "ts.sqlite"))
    ts.add_cycle({"cycle_id": 1, "t": 1.0, "algorithm": "drsir", "mean_delay_ms": 2.0, "custom": 7})
    rows = ts.cycles()
    assert rows[0]["mean_delay_ms"] == 2.0 and json.loads(rows[0]["extra"]) == {"custom": 7}


# ----------------------------------------------------------------------------- topology
def test_debug8_ports_and_tuples():
    t = load_topology("debug8", REPO_ROOT)
    assert t.n == 8 and len(t.links()) == 12
    # host on port 1, neighbours ascending from port 2
    assert t.adj[1] == [2, 5, 8]
    assert (t.port(1, 2), t.port(1, 5), t.port(1, 8)) == (2, 3, 4)
    assert t.peer(1, 4) == 8 and t.peer(1, HOST_PORT) is None
    tuples = t.link_tuples()
    assert len(tuples) == 24
    assert (1, 2, 2, t.port(2, 1)) in tuples and (2, t.port(2, 1), 1, 2) in tuples
    assert len(t.pairs()) == 8 * 7


def test_bfs_and_bootstrap_avoid_failed_links():
    t = load_topology("debug8", REPO_ROOT)
    assert bfs_path(t, 1, 5) == [1, 5]
    assert bfs_path(t, 1, 5, down={(1, 5)}) in ([1, 2, 6, 5], [1, 8, 4, 5])
    routes = bootstrap_routes(t)
    assert len(routes) == 56 and all(p[0] == s and p[-1] == d for (s, d), p in routes.items())


@pytest.mark.skipif(not DATA_READY, reason="run scripts/fetch_data.sh")
def test_generated_topologies_match_paper_and_authors():
    g = load_topology("geant23", REPO_ROOT)
    assert g.n == 23 and len(g.links()) == 37
    caps = sorted(g.capacity.values())
    assert caps.count(100.0) == 19 and caps.count(25.0) == 14 and caps.count(1.55) == 4
    b = load_topology("ba48", REPO_ROOT)
    assert b.n == 48 and len(b.links()) == 92 and set(b.capacity.values()) == {100.0}


# ----------------------------------------------------------------------------- simulator
def test_sim_no_loss_below_capacity_and_counters():
    net = SimNetwork(line_topo((10.0, 10.0)), {"burst_cv": 0.0}, seed=1)
    net.install({(1, 3): [1, 2, 3]})
    net.set_demands({(1, 3): 4.0})
    net.advance(10.0)
    assert net.last_flow[(1, 3)]["loss"] == pytest.approx(0.0)
    # 4 Mbps for 10 s = 5e6 bytes on every hop, both ends
    tx = net.counters[(1, net.topo.port(1, 2))]["tx_bytes"]
    rx = net.counters[(2, net.topo.port(2, 1))]["rx_bytes"]
    assert tx == pytest.approx(5e6) and rx == pytest.approx(5e6)


def test_sim_bottleneck_loss_is_proportional():
    net = SimNetwork(line_topo((10.0, 5.0)), {"burst_cv": 0.0}, seed=1)
    net.install({(1, 3): [1, 2, 3], (2, 3): [2, 3]})
    net.set_demands({(1, 3): 6.0, (2, 3): 4.0})  # 10 Mbps into a 5 Mbps link
    net.advance(1.0)
    link = net.last_link[(2, 3)]
    assert link["offered_mbps"] == pytest.approx(10.0)
    assert link["loss"] == pytest.approx(0.5)
    assert net.last_flow[(1, 3)]["delivered_mbps"] == pytest.approx(3.0)
    assert net.last_flow[(2, 3)]["delivered_mbps"] == pytest.approx(2.0)


def test_sim_failed_link_blackholes_until_rerouted():
    t = load_topology("debug8", REPO_ROOT)
    net = SimNetwork(t, {"burst_cv": 0.0}, seed=1)
    net.install({(1, 5): [1, 5]})
    net.set_demands({(1, 5): 1.0})
    net.set_link(1, 5, up=False)
    net.advance(1.0)
    assert net.last_flow[(1, 5)]["blackholed"] == 1.0
    net.install({(1, 5): [1, 2, 6, 5]})
    net.advance(1.0)
    assert net.last_flow[(1, 5)]["loss"] == pytest.approx(0.0)


def test_sim_cycle_writes_all_three_repositories(tmp_path):
    from drsir.cli import main

    run_dir = str(tmp_path / "run")
    assert main(["sim-run", "--topology", "debug8", "--cycles", "2", "--algorithm", "dijkstra_hops",
                 "--run-dir", run_dir]) == 0
    repos = Repositories(os.path.join(run_dir, "repos"))
    nd, ps, rp = repos.read_network_data(), repos.read_path_state(), repos.read_routing_paths()
    assert nd["backend"] == "sim" and len(nd["topology"]["links"]) == 24
    assert len(ps["pairs"]) == 56 and all(len(e["paths"]) <= 20 for e in ps["pairs"].values())
    assert len(rp["paths"]) == 56 and rp["algorithm"] == "dijkstra_hops"
    assert repos.read_install_status()["seq"] == rp["seq"]
    cfg = read_json(os.path.join(run_dir, "config.resolved.json"))
    assert cfg["run"]["label"] == "SIMULATED"


@pytest.mark.parametrize("python", [os.path.join(REPO_ROOT, ".venv-ryu", "bin", "python"), "/usr/bin/python3"])
def test_shared_modules_import_in_controller_and_dataplane_pythons(python):
    """Ryu runs on Python 3.9, Mininet on the system python3: shared modules must import there."""
    import subprocess

    if not os.path.exists(python):
        pytest.skip("%s not installed" % python)
    code = ("import sys; sys.path.insert(0, %r); import drsir.config, drsir.repositories.store, "
            "drsir.topology.model, drsir.monitoring.netdata, drsir.topology.traffic; "
            "from drsir.topology.model import load_topology; load_topology('debug8', %r)") % (REPO_ROOT, REPO_ROOT)
    subprocess.run([python, "-I", "-c", code], check=True)
