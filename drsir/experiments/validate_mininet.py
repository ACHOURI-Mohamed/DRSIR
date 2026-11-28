"""Phase 4 validation on Mininet (debug8). Needs the data-plane daemon (sudo bash scripts/dataplane.sh).

    uv run python -m drsir.experiments.validate_mininet

Checks, each with a stated tolerance, written to <run>/validation.json and validation.md:
  1. bootstrap routes installed; all hosts reach each other (pingall 0 % loss)
  2. Network Data Repository topology tuples == the real topology (24 directed tuples)
  3. measured link delay (LLDP - echo/2 - echo/2) vs configured netem delay: |err| <= 1 ms + 10 %
  4. measured throughput (port counters) vs a known UDP flow: |err| <= 5 % (frame overhead accounted)
  5. loss on an overloaded link: rule-counter loss vs end-to-end receiver loss, |err| <= 5 points
     (the paper's port-counter formula is reported too: on Mininet it cannot see qdisc drops)
  6. installed rules visible with ovs-ofctl -O OpenFlow13 dump-flows
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
from typing import Any, Dict, List

from drsir.config import REPO_ROOT
from drsir.processing.path_state import PathStateProcessor
from drsir.repositories.store import Repositories, read_json
from drsir.topology.dp_client import DataPlaneClient
from drsir.topology.model import load_topology

FRAME_OVERHEAD = (1470 + 8 + 20 + 14) / 1470.0   # UDP payload -> Ethernet frame bytes counted by OVS


def wait_for(pred, timeout: float, step: float = 0.5):
    t0 = time.time()
    while time.time() - t0 < timeout:
        v = pred()
        if v:
            return v
        time.sleep(step)
    return None


def next_cycles(repos: Repositories, n: int, timeout: float = 60) -> List[Dict[str, Any]]:
    """Collect the next n periodic Network Data documents."""
    out, last = [], (repos.read_network_data() or {}).get("seq", 0)
    t0 = time.time()
    while len(out) < n and time.time() - t0 < timeout:
        nd = repos.read_network_data()
        if nd and nd["seq"] > last:
            last = nd["seq"]
            if nd.get("trigger") == "periodic":
                out.append(nd)
        time.sleep(0.3)
    return out


def receiver_snapshot(run_dir: str, dst: int, src: int) -> Dict[str, float]:
    st = read_json(os.path.join(run_dir, "traffic", "recv_h%d.json" % dst), {}) or {}
    return st.get("sources", {}).get(str(src)) or {"packets": 0, "max_seq": 0}


def interval_loss(a: Dict[str, float], b: Dict[str, float]) -> float:
    """End-to-end loss between two receiver snapshots: 1 - received / sent (by sequence numbers)."""
    sent = b["max_seq"] - a["max_seq"]
    return 1 - (b["packets"] - a["packets"]) / sent if sent > 0 else float("nan")


def receiver_loss(run_dir: str, dst: int, src: int) -> Dict[str, float]:
    st = read_json(os.path.join(run_dir, "traffic", "recv_h%d.json" % dst), {}) or {}
    s = st.get("sources", {}).get(str(src))
    if not s:
        return {"received": 0, "loss": 1.0}
    expected = s["max_seq"] - s["first_seq"] + 1
    return {"received": s["packets"], "expected": expected, "loss": 1 - s["packets"] / expected,
            "mean_delay_ms": s["delay_sum_ms"] / max(1, s["packets"])}


def main() -> int:
    from drsir import launcher

    dp = DataPlaneClient()
    dp.status()
    launcher.stop(None)
    rc = launcher.main(["start", "--backend", "mininet", "--topology", "debug8", "--algorithm", "dijkstra_hops",
                        "--no-knowledge"])
    if rc:
        return rc
    run_dir = read_json(launcher.STACK)["run_dir"]
    repos = Repositories(os.path.join(run_dir, "repos"))
    topo = load_topology("debug8", REPO_ROOT)
    report: Dict[str, Any] = {"run_dir": run_dir, "checks": {}}

    def check(name: str, ok: bool, **detail: Any) -> None:
        report["checks"][name] = dict(ok=bool(ok), **detail)
        print("[%s] %s %s" % ("PASS" if ok else "FAIL", name, json.dumps(detail, default=str)[:300]))

    try:
        boot = wait_for(lambda: [e for e in repos.read_events() if e["kind"] == "bootstrap"], 60)
        check("1a_bootstrap", bool(boot), event=boot[0] if boot else None)
        loss = dp.pingall()["loss_percent"]
        check("1b_pingall", loss == 0, loss_percent=loss)

        nds = next_cycles(repos, 2)
        nd = nds[-1] if nds else repos.read_network_data()
        got = {tuple(l) for l in nd["topology"]["links"]}
        exp = set(topo.link_tuples())
        check("2_topology_tuples", got == exp, discovered=len(got), expected=len(exp),
              missing=sorted(exp - got), extra=sorted(got - exp))

        # 3. delay, averaged over 3 cycles without traffic
        nds = next_cycles(repos, 3)
        proc = PathStateProcessor()
        per_link: Dict[tuple, List[float]] = {}
        for x in nds:
            for e, m in proc.link_metrics(x).items():
                per_link.setdefault(e, []).append(m["delay_ms"])
        rows, ok = [], True
        for (u, v), vals in sorted(per_link.items()):
            conf = topo.link_delay(u, v)
            meas = statistics.mean(vals)
            good = abs(meas - conf) <= 1.0 + 0.1 * conf
            ok &= good
            rows.append({"link": "%d->%d" % (u, v), "configured_ms": conf, "measured_ms": round(meas, 3), "ok": good})
        echo = nds[-1]["delay"]["echo_rtt_ms"] if nds else {}
        check("3_delay", ok, links=rows, echo_rtt_ms=echo)
        rtt = dp.ping(1, 2, 10)["output"].strip().splitlines()[-1]
        report["checks"]["3_delay"]["ping_h1_h2"] = rtt

        # 4. throughput: 5 Mbps of payload on h1 -> h2 (path 1-2, capacity 10 Mbps)
        dp.traffic_start(flows=[[1, 2, 5.0]], tm="explicit")
        next_cycles(repos, 1)
        nds = next_cycles(repos, 2)
        m = proc.link_metrics(nds[-1])[(1, 2)]
        expected = 5.0 * FRAME_OVERHEAD
        err = (m["bwu_mbps"] - expected) / expected
        check("4_throughput", abs(err) <= 0.05, measured_mbps=round(m["bwu_mbps"], 3),
              expected_mbps=round(expected, 3), rel_error=round(err, 4), bwa_mbps=round(m["bwa_mbps"], 3))
        dp.traffic_stop()

        # 5. loss: 4 Mbps into link 1-8 (capacity 2 Mbps), true loss ~ 50 %
        dp.traffic_start(flows=[[1, 8, 4.0]], tm="explicit")
        next_cycles(repos, 2)                      # let the 1000-packet queue fill (~6 s at 2 Mbps)
        nds = next_cycles(repos, 1)
        r0 = receiver_snapshot(run_dir, 8, 1)
        nds += next_cycles(repos, 1)
        r1 = receiver_snapshot(run_dir, 8, 1)
        flow_m = PathStateProcessor(loss_formula="flow_offered").link_metrics(nds[-1])[(1, 8)]
        port_m = PathStateProcessor(loss_formula="interval_bytes").link_metrics(nds[-1])[(1, 8)]
        e2e = {"loss": interval_loss(r0, r1)}
        p1 = nds[-1]["port_stats"][-1]["switches"]["1"]["ports"][str(topo.port(1, 8))]
        check("5_loss", abs(flow_m["loss"] - e2e["loss"]) <= 0.05,
              rule_counter_loss=round(flow_m["loss"], 4), end_to_end_loss=round(e2e["loss"], 4),
              paper_port_counter_loss=round(port_m["loss"], 4), port_tx_dropped=p1.get("tx_dropped"),
              link_bwu_mbps=round(flow_m["bwu_mbps"], 3),
              note="tolerance 5 points vs receiver ground truth; the port formula is reported, not used")
        dp.traffic_stop()

        # 6. rules
        flows = dp.dumpflows(1)
        n_route = flows.count("cookie=0xd5")
        check("6_dump_flows", n_route > 0 and "cookie=0x22" in flows and "cookie=0x11" in flows,
              route_rules_s1=n_route, sample=flows.strip().splitlines()[1:4])
        report["dump_flows_s1"] = flows
    finally:
        with open(os.path.join(run_dir, "validation.json"), "w") as fh:
            json.dump(report, fh, indent=1, default=str)
        launcher.stop(None)
    ok = all(c.get("ok") for c in report["checks"].values())
    print("validation %s -> %s/validation.json" % ("PASSED" if ok else "FAILED", run_dir))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
