"""Docker diagnostic: throughput of the Mininet data plane against the configured link capacities (debug8),
to compare the Open vSwitch datapaths of the drsir-mininet image (OVS_DATAPATH=kernel | user).
Not part of the project's results; written for DEPLOIEMENT.md.

    docker compose run --rm drsir-mininet /app/.venv/bin/python docker/datapath_check.py
    docker compose run --rm -e OVS_DATAPATH=user drsir-mininet /app/.venv/bin/python docker/datapath_check.py

Starts debug8 with the bootstrap routes only (dijkstra_hops, no knowledge process), so every pair of
neighbours u-v is routed over its direct link. For each load factor, offers load x capacity of UDP from h<u>
to h<v> and from h<v> to h<u> on all 12 links at once (24 flows), and measures the receivers' rate over a
window (Ethernet frame bytes, the unit of the HTB shaper) and the end-to-end loss.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Any, Dict, List

from drsir.config import REPO_ROOT
from drsir.repositories.store import read_json
from drsir.topology.dp_client import DataPlaneClient
from drsir.topology.model import load_topology

FRAME_BYTES_PER_PAYLOAD = (1470 + 8 + 20 + 14) / 1470.0


def receivers(run_dir: str, nodes: List[int]) -> Dict[int, Dict[str, Any]]:
    return {n: read_json(os.path.join(run_dir, "traffic", "recv_h%d.json" % n), {}) or {} for n in nodes}


def measure(dp: DataPlaneClient, run_dir: str, topo, load: float, warmup: float, window: float) -> Dict[str, Any]:
    flows = []
    for u, v in topo.links():
        cap = topo.link_capacity(u, v)
        rate = load * cap / FRAME_BYTES_PER_PAYLOAD          # payload Mbps so that frames = load x capacity
        flows += [[u, v, rate], [v, u, rate]]
    dp.traffic_start(flows=flows, tm="explicit")
    time.sleep(warmup)
    a = receivers(run_dir, topo.nodes)
    time.sleep(window)
    b = receivers(run_dir, topo.nodes)
    dp.traffic_stop()
    rows, ratios = [], []
    for u, v in topo.links():
        for s, d in ((u, v), (v, u)):
            ra, rb = a[d].get("sources", {}).get(str(s)), b[d].get("sources", {}).get(str(s))
            dt = float(b[d].get("t", 0)) - float(a[d].get("t", 0))
            if not ra or not rb or dt <= 0:
                rows.append({"link": "%d->%d" % (s, d), "error": "no receiver data"})
                continue
            frame_mbps = (rb["bytes"] - ra["bytes"]) * FRAME_BYTES_PER_PAYLOAD * 8 / dt / 1e6
            sent = rb["max_seq"] - ra["max_seq"]
            loss = 1 - (rb["packets"] - ra["packets"]) / sent if sent > 0 else None
            cap = topo.link_capacity(s, d)
            offered = load * cap
            ratio = frame_mbps / min(cap, offered)
            ratios.append(ratio)
            rows.append({"link": "%d->%d" % (s, d), "capacity_mbps": cap, "offered_mbps": round(offered, 3),
                         "received_mbps": round(frame_mbps, 3), "received_over_expected": round(ratio, 4),
                         "loss": None if loss is None else round(loss, 4)})
    expected_loss = max(0.0, 1 - 1 / load)
    losses = [r["loss"] for r in rows if r.get("loss") is not None]
    return {"load": load, "expected_loss": round(expected_loss, 4), "window_s": window,
            "received_over_expected_min": round(min(ratios), 4) if ratios else None,
            "received_over_expected_max": round(max(ratios), 4) if ratios else None,
            "loss_min": min(losses) if losses else None, "loss_max": max(losses) if losses else None,
            "links": rows}


def main(argv: List[str] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--loads", default="0.8,1.5")
    ap.add_argument("--warmup", type=float, default=15.0)
    ap.add_argument("--window", type=float, default=20.0)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    from drsir import launcher

    dp = DataPlaneClient()
    dp.status()
    launcher.stop(None)
    if launcher.main(["start", "--backend", "mininet", "--topology", "debug8", "--algorithm", "dijkstra_hops",
                      "--no-knowledge"]):
        return 1
    run_dir = read_json(launcher.STACK)["run_dir"]
    topo = load_topology("debug8", REPO_ROOT)
    report: Dict[str, Any] = {"datapath": os.environ.get("DRSIR_OVS_DATAPATH", "kernel"), "topology": "debug8",
                              "run_dir": run_dir, "results": []}
    try:
        time.sleep(5)                                   # bootstrap routes
        for load in [float(x) for x in a.loads.split(",")]:
            r = measure(dp, run_dir, topo, load, a.warmup, a.window)
            report["results"].append(r)
            print("datapath=%s load=%.2f received/expected %s..%s loss %s..%s (expected loss %.3f)" % (
                report["datapath"], load, r["received_over_expected_min"], r["received_over_expected_max"],
                r["loss_min"], r["loss_max"], r["expected_loss"]), flush=True)
            time.sleep(3)
    finally:
        launcher.stop(None)
    out = a.out or os.path.join(run_dir, "datapath_check.json")
    with open(out, "w") as fh:
        json.dump(report, fh, indent=1)
    print("written %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
