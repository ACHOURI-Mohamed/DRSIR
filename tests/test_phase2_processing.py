"""Phase 2: every formula of the report E.2 / brief 5.2 against hand-computed values.

Hand-built network: triangle 1-2-3, all links 10 Mbps, sampling interval p = 10 s.
Ports (convention: host on 1, neighbours ascending from 2):
    switch 1: port 2 -> 2, port 3 -> 3
    switch 2: port 2 -> 1, port 3 -> 3
    switch 3: port 2 -> 1, port 3 -> 2
Traffic during [t1, t2]:
    1->2: 6.25e6 B sent (5 Mbps), 5.625e6 B received  -> bwu 5, bwa 5, loss 0.10
    2->3: 2.5e6  B sent (2 Mbps), 2.5e6  B received   -> bwu 2, bwa 8, loss 0
    1->3: 12.5e6 B sent (10 Mbps), 13e6 B received    -> bwa 0 -> clamped to 0.001, loss -0.04 -> clamped 0
Echo RTT: s1 2 ms, s2 4 ms, s3 6 ms.  LLDP: 1->2 10 ms, 2->3 5 ms, 1->3 3 ms
    d(1,2) = 10 - 1 - 2 = 7 ;  d(2,3) = 5 - 2 - 3 = 0 ;  d(1,3) = 3 - 1 - 3 = -1 -> clamped 0
"""
import json
import os
from collections import Counter

import pytest

from drsir.config import REPO_ROOT
from drsir.processing.path_state import PathStateProcessor

LINKS = [[1, 2, 2, 2], [2, 2, 1, 2], [2, 3, 3, 3], [3, 3, 2, 3], [1, 3, 3, 2], [3, 2, 1, 3]]


def port(tx=0, rx=0, txp=0, rxp=0):
    return {"tx_bytes": tx, "rx_bytes": rx, "tx_packets": txp, "rx_packets": rxp}


def sample(t, s1, s2, s3, t_per_switch=None):
    ts = t_per_switch or {1: t, 2: t, 3: t}
    return {"cycle_id": 0, "switches": {
        "1": {"t": ts[1], "ports": s1}, "2": {"t": ts[2], "ports": s2}, "3": {"t": ts[3], "ports": s3}}}


def triangle_nd(t1=0.0, t2=10.0, base=0, t_per_switch=None):
    """base: counter offset at t1 (cumulative counters rarely start at 0)."""
    b = base
    prev = sample(t1, {"2": port(b, b), "3": port(b, b)}, {"2": port(b, b), "3": port(b, b)},
                  {"2": port(b, b), "3": port(b, b)})
    curr = sample(t2,
                  {"2": port(b + 6_250_000, b, 6250, 0), "3": port(b + 12_500_000, b, 12500, 0)},
                  {"2": port(b, b + 5_625_000, 0, 5625), "3": port(b + 2_500_000, b)},
                  {"2": port(b, b + 13_000_000, 0, 13000), "3": port(b, b + 2_500_000)},
                  t_per_switch)
    caps = {"%d-%d" % (u, v): 10.0 for u, _, v, _ in LINKS}
    return {"seq": 1, "cycle_id": 1, "backend": "test",
            "topology": {"version": 1, "switches": [1, 2, 3], "links": LINKS, "hosts": {}, "down": []},
            "capacities": caps, "port_stats": [prev, curr],
            "delay": {"echo_rtt_ms": {"1": 2.0, "2": 4.0, "3": 6.0},
                      "lldp_ms": {"1-2": 10.0, "2-3": 5.0, "1-3": 3.0, "2-1": 10.0, "3-2": 5.0, "3-1": 4.0}}}


@pytest.fixture
def proc():
    return PathStateProcessor(k=20)


# ----------------------------------------------------------------------------- link metrics
def test_used_and_available_bandwidth(proc):
    m = proc.link_metrics(triangle_nd())
    assert m[(1, 2)]["bwu_mbps"] == pytest.approx(5.0)   # (b_t2 - b_t1)/p
    assert m[(1, 2)]["bwa_mbps"] == pytest.approx(5.0)   # cap - bwu
    assert m[(2, 3)]["bwu_mbps"] == pytest.approx(2.0)
    assert m[(2, 3)]["bwa_mbps"] == pytest.approx(8.0)
    assert m[(2, 1)]["bwu_mbps"] == 0.0 and m[(2, 1)]["bwa_mbps"] == 10.0


def test_loss_ratio_interval_bytes(proc):
    m = proc.link_metrics(triangle_nd())
    assert m[(1, 2)]["loss"] == pytest.approx(0.10)      # (6.25e6 - 5.625e6) / 6.25e6
    assert m[(2, 3)]["loss"] == pytest.approx(0.0)
    assert m[(2, 1)]["loss"] == 0.0                      # nothing sent: defined as 0


def test_counters_with_offset_and_per_switch_timestamps(proc):
    """Formulas use differences only; p comes from the transmitting switch's own timestamps."""
    m = proc.link_metrics(triangle_nd(t1=100.0, t2=110.0, base=123_456_789))
    assert m[(1, 2)]["bwu_mbps"] == pytest.approx(5.0)
    assert m[(1, 2)]["loss"] == pytest.approx(0.10)
    m = proc.link_metrics(triangle_nd(t2=10.0, t_per_switch={1: 12.5, 2: 10.0, 3: 10.0}))
    assert m[(1, 2)]["bwu_mbps"] == pytest.approx(6.25e6 * 8 / 12.5 / 1e6)  # p = 12.5 s for switch 1


def test_delay_from_lldp_and_echo(proc):
    m = proc.link_metrics(triangle_nd())
    assert m[(1, 2)]["delay_ms"] == pytest.approx(7.0)   # 10 - 2/2 - 4/2
    assert m[(2, 3)]["delay_ms"] == pytest.approx(0.0)   # 5 - 4/2 - 6/2
    assert m[(3, 1)]["delay_ms"] == pytest.approx(0.0)   # 4 - 3 - 1 = 0


def test_clamping_is_applied_and_counted(proc):
    from drsir.processing.path_state import ClampCounter

    c = ClampCounter()
    m = proc.link_metrics(triangle_nd(), c)
    assert m[(1, 3)]["bwa_mbps"] == pytest.approx(0.001)   # 10 - 10 = 0 -> floor
    assert m[(1, 3)]["loss"] == 0.0                        # -0.04 -> 0
    assert m[(1, 3)]["delay_ms"] == 0.0                    # -1 -> 0
    assert c.counts["bwa_low"] == 1 and c.counts["loss_low"] == 1 and c.counts["delay_neg"] == 1
    assert c.counts["total_links"] == 6


def test_clamping_can_be_disabled():
    raw = PathStateProcessor(k=20, clamp=False).link_metrics(triangle_nd())
    assert raw[(1, 3)]["loss"] == pytest.approx(-0.04)
    assert raw[(1, 3)]["delay_ms"] == pytest.approx(-1.0)
    assert raw[(1, 3)]["bwa_mbps"] == pytest.approx(0.0)


def test_loss_greater_than_one_is_clamped():
    nd = triangle_nd()
    nd["port_stats"][1]["switches"]["2"]["ports"]["2"]["rx_bytes"] = -10_000_000  # counter reset on rx side
    p = PathStateProcessor(k=20)
    m = p.link_metrics(nd)
    assert 0.0 <= m[(1, 2)]["loss"] <= 1.0


def test_authors_variants():
    cum = PathStateProcessor(k=20, loss_formula="cumulative_packets").link_metrics(triangle_nd())
    assert cum[(1, 2)]["loss"] == pytest.approx((6250 - 5625) / 6250)
    both = PathStateProcessor(k=20, used_bw_direction="tx_plus_rx").link_metrics(triangle_nd())
    # port 2 of switch 2 received 5.625e6 B toward switch 1: counts for link 2->1 under tx+rx
    assert both[(2, 1)]["bwu_mbps"] == pytest.approx(5.625e6 * 8 / 10 / 1e6)


def test_first_cycle_without_previous_sample(proc):
    nd = triangle_nd()
    nd["port_stats"] = nd["port_stats"][-1:]
    m = proc.link_metrics(nd)
    assert all(v["bwu_mbps"] == 0.0 and v["loss"] == 0.0 for v in m.values())


def test_missing_lldp_keeps_last_delay(proc):
    proc.link_metrics(triangle_nd())
    nd = triangle_nd()
    del nd["delay"]["lldp_ms"]["1-2"]
    assert proc.link_metrics(nd)[(1, 2)]["delay_ms"] == pytest.approx(7.0)


# ----------------------------------------------------------------------------- path metrics
def test_path_metrics_equations_2_3_4(proc):
    m = proc.link_metrics(triangle_nd())
    bwa, d, l = proc.path_metrics([1, 2, 3], m)
    assert bwa == pytest.approx(5.0)          # min(5, 8)
    assert d == pytest.approx(7.0)            # 7 + 0
    assert l == pytest.approx(0.10)           # 1 - (1-0.1)(1-0)
    links = {(1, 2): {"bwa_mbps": 4, "delay_ms": 1, "loss": 0.1},
             (2, 3): {"bwa_mbps": 9, "delay_ms": 2, "loss": 0.2},
             (3, 4): {"bwa_mbps": 6, "delay_ms": 3, "loss": 0.5}}
    assert proc.path_metrics([1, 2, 3, 4], links) == pytest.approx((4, 6, 1 - 0.9 * 0.8 * 0.5))
    with pytest.raises(ValueError):
        proc.path_metrics([1], links)


def test_min_max_normalisation():
    n = PathStateProcessor.normalize
    assert n([2, 4, 6]) == pytest.approx([0, 0.5, 1])
    assert n([2, 4, 6], 0, 100) == pytest.approx([0, 50, 100])
    assert n([2, 4, 6], 0.1, 1.0) == pytest.approx([0.1, 0.55, 1.0])
    assert n([3, 3, 3], 0, 100) == [50.0, 50.0, 50.0]  # authors' convention for equal values


# ----------------------------------------------------------------------------- k paths
def test_k_shortest_paths_triangle(proc):
    paths = proc.all_k_paths(triangle_nd())
    assert paths[(1, 3)] == [[1, 3], [1, 2, 3]]
    assert len(paths) == 6


def test_k_paths_are_loop_free_sorted_and_capped():
    from drsir.topology.model import load_topology

    t = load_topology("debug8", REPO_ROOT)
    nd = {"topology": {"switches": t.nodes, "links": [list(x) for x in t.link_tuples()]}}
    proc = PathStateProcessor(k=20)
    paths = proc.all_k_paths(nd)
    assert len(paths) == 56
    for (s, d), ps in paths.items():
        assert 1 <= len(ps) <= 20
        assert all(p[0] == s and p[-1] == d and len(set(p)) == len(p) for p in ps)   # loop-free
        assert [len(p) for p in ps] == sorted(len(p) for p in ps)                     # hop order
        assert len({tuple(p) for p in ps}) == len(ps)                                 # distinct
    # a failed link disappears from every candidate path
    nd_down = {"topology": {"switches": t.nodes, "links": [list(x) for x in t.link_tuples(down={(1, 5)})]}}
    paths_down = proc.all_k_paths(nd_down)
    assert all((1, 5) not in zip(p, p[1:]) and (5, 1) not in zip(p, p[1:])
               for ps in paths_down.values() for p in ps)


AUTH_K = os.path.join(REPO_ROOT, "third_party", "drsir_authors", "SDNapps_proac", "RoutingGeant", "DRL",
                      "dRSIR", "%snodos", "k_paths.json")


@pytest.mark.parametrize("topo,n", [("geant23", 23), ("ba48", 48)])
def test_k_paths_match_authors_hop_lengths(topo, n):
    """Our k=20 hop-count paths have the same length profile as the authors' k_paths.json.
    Paths of the longest included length may differ when there are ties (any choice is valid)."""
    from drsir.topology.model import load_topology

    path = AUTH_K % n
    if not os.path.exists(path):
        pytest.skip("authors' repository not fetched")
    try:
        t = load_topology(topo, REPO_ROOT)
    except FileNotFoundError:
        pytest.skip("run make data")
    with open(path) as fh:
        theirs = json.load(fh)
    proc = PathStateProcessor(k=20)
    ours = proc.all_k_paths({"topology": {"switches": t.nodes, "links": [list(x) for x in t.link_tuples()]}})
    sample_pairs = [(s, d) for (s, d) in ours if (s * 7 + d) % 5 == 0] if n == 48 else list(ours)
    for s, d in sample_pairs:
        a = ours[(s, d)]
        b = theirs[str(s)][str(d)]
        assert Counter(len(p) for p in a) == Counter(len(p) for p in b), (s, d)
        longest = max(len(p) for p in a)
        assert {tuple(p) for p in a if len(p) < longest} == {tuple(p) for p in b if len(p) < longest}, (s, d)


# ----------------------------------------------------------------------------- repository document
def test_build_produces_path_state_document(proc):
    doc = proc.build(triangle_nd())
    entry = doc["pairs"]["1-3"]
    assert entry["paths"] == [[1, 3], [1, 2, 3]]
    assert entry["bwa"] == pytest.approx([0.001, 5.0])
    assert entry["delay"] == pytest.approx([0.0, 7.0])
    assert entry["loss"] == pytest.approx([0.0, 0.1])
    assert doc["k"] == 20 and doc["clamps"]["bwa_low"] == 1
    assert set(doc["links"]) == {"1-2", "2-1", "2-3", "3-2", "1-3", "3-1"}


def test_loss_from_pair_rule_counters_flow_offered():
    """Mininet drops in the egress qdisc BEFORE the port tx counter: the offered bytes come from
    the pair rules that output to the port. On switch 1, port 2 faces switch 2. Rules outputting
    to port 2: (1,2) +4e6 B and (1,4), new, 2.25e6 B -> offered 6.25e6 B; rule (1,3) uses port 3.
    Switch 2 received 5e6 B on port 2 -> loss 0.2 (port tx would have shown fewer bytes)."""
    nd = triangle_nd()
    nd["port_stats"][0]["switches"]["1"]["flows"] = {"1-2": [2, 1_000_000, 0], "1-3": [3, 0, 0]}
    nd["port_stats"][1]["switches"]["1"]["flows"] = {"1-2": [2, 5_000_000, 0], "1-4": [2, 2_250_000, 0],
                                                     "1-3": [3, 9_000_000, 0]}
    nd["port_stats"][1]["switches"]["2"]["ports"]["2"]["rx_bytes"] = 5_000_000
    auto = PathStateProcessor(k=20).link_metrics(nd)
    assert auto[(1, 2)]["loss"] == pytest.approx(0.2)                 # (6.25e6 - 5e6) / 6.25e6
    assert auto[(1, 2)]["bwu_mbps"] == pytest.approx(5.0)            # bwu still from the port tx counter
    forced = PathStateProcessor(k=20, loss_formula="interval_bytes").link_metrics(nd)
    assert forced[(1, 2)]["loss"] == pytest.approx((6.25e6 - 5e6) / 6.25e6)
    # without rule counters (sim backend) auto falls back to the report's port formula
    assert PathStateProcessor(k=20).link_metrics(triangle_nd())[(1, 2)]["loss"] == pytest.approx(0.10)


def test_offered_bytes_handles_counter_reset():
    prev = {"1-2": [2, 900, 0]}
    curr = {"1-2": [2, 100, 0], "5-2": [2, 50, 0], "7-2": [3, 999, 0]}
    assert PathStateProcessor.offered_bytes(prev, curr, 2) == 150     # reset rule counts 100, new rule 50


def test_half_discovered_link_is_not_a_candidate(proc):
    """While a restored link is rediscovered, only one direction may be known: it must not be used."""
    nd = triangle_nd()
    nd["topology"]["links"] = [l for l in LINKS if (l[0], l[2]) != (3, 1)]   # 1->3 known, 3->1 not yet
    paths = proc.all_k_paths(nd)
    assert paths[(1, 3)] == [[1, 2, 3]]
    doc = proc.build(nd)
    assert doc["pairs"]["3-1"]["paths"] == [[3, 2, 1]]
