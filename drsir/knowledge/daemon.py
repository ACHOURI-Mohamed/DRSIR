"""Knowledge process: Processing + Routing Modules in their own process (never inside Ryu).

    DRSIR_CONFIG=<run>/config.resolved.json python -m drsir.knowledge.daemon

Loop: watch the Network Data Repository (seq); for every new document run
KnowledgeService.handle() (steps 2-3), wait for the Installation Module's status of the
routes just written (steps 4-5), then append one row per cycle to the time-series store.

Topology changes: a document with trigger == "topology_change" carries the detection
time; the matching command time comes from the data plane (dataplane_events.jsonl on
Mininet, the event itself on the sim). The reaction is recorded as
  t_chad = t_detect - t_event, t_lear = Algorithm 1 run time (+ processing, recorded apart),
  t_inst = installation time (first flow-mod -> last barrier reply), total = sum,
in repos/reactions.jsonl and in the time series.

Control: repos/control.json {"algorithm": ..., "seq": n} lets the dashboard switch algorithm.
"""
from __future__ import annotations

import json
import os
import signal
import sys
import time
from typing import Any, Dict, Optional

from drsir.knowledge.service import KnowledgeService
from drsir.repositories.store import Repositories, TimeSeriesStore, append_jsonl, read_json, read_jsonl


def find_command_event(repos: Repositories, change: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The data-plane command (link_down / link_up) that caused a detected change."""
    t_detect = change.get("t_detect", time.time())
    want = "link_down" if "down" in change.get("kind", "") else "link_up"
    cands = []
    for path in (repos.path("dataplane_events.jsonl"), repos.path("events.jsonl")):
        for ev in read_jsonl(path):
            if ev.get("kind") == want and "t_event" in ev and ev["t_event"] <= t_detect + 0.001 \
                    and t_detect - ev["t_event"] < 30:
                cands.append(ev)
    return max(cands, key=lambda e: e["t_event"]) if cands else None


class KnowledgeDaemon:
    def __init__(self, cfg: Dict[str, Any]):
        self.cfg = cfg
        self.repos = Repositories(os.path.join(cfg["run"]["dir"], "repos"))
        self.ts = TimeSeriesStore(self.repos.path("timeseries.sqlite"))
        self.ks = KnowledgeService(cfg, self.repos, self.ts)
        self.last_seq = 0
        self.control_seq = 0
        self.events_seen = len(self.repos.read_events())
        self.pending_changes = []      # detected topology changes not yet reacted to
        self.running = True

    def check_control(self) -> None:
        ctl = read_json(self.repos.path("control.json"))
        if ctl and ctl.get("seq", 0) > self.control_seq:
            self.control_seq = ctl["seq"]
            algo = ctl.get("algorithm")
            if algo and algo != self.ks.algorithm:
                self.ks.set_algorithm(algo)
                self.repos.log_event("algorithm_switch", algorithm=algo)

    def wait_install(self, seq: int, timeout: float = 30.0) -> Optional[Dict[str, Any]]:
        t0 = time.time()
        while time.time() - t0 < timeout:
            st = self.repos.read_install_status()
            if st and st.get("seq") == seq:
                return st
            time.sleep(0.02)
        return None

    def poll_changes(self) -> None:
        """Detected changes are read from the append-only event log, so that a change document
        overwritten by a later periodic one (while Algorithm 1 was running) is never lost."""
        evs = self.repos.read_events(self.events_seen)
        self.events_seen += len(evs)
        self.pending_changes += [e for e in evs if str(e.get("kind", "")).endswith("_detected")]

    def step(self, nd: Dict[str, Any]) -> Dict[str, Any]:
        trigger = nd.get("trigger", "periodic")
        if self.pending_changes:
            nd = dict(nd, change_event=self.pending_changes[0])
            self.pending_changes = []          # one reaction covers every change seen so far
        else:
            nd = dict(nd)
            nd.pop("change_event", None)
        if nd.get("change_event"):
            trigger = "topology_change"
        elif trigger == "topology_change":     # change already handled: just a topology refresh
            trigger = "topology_update"
        summary = self.ks.handle(nd, trigger=trigger)
        st = self.wait_install(self.ks.seq)
        summary["t_inst"] = st.get("t_inst") if st else None
        summary["t_install_lag"] = (st or {}).get("t_read_lag")
        if trigger == "topology_change":
            ch = nd["change_event"]
            cmd = find_command_event(self.repos, ch)
            t_chad = (ch["t_detect"] - cmd["t_event"]) if cmd else ch.get("t_chad")
            summary["t_chad"] = t_chad
            reaction = {"t": time.time(), "change": ch.get("kind"), "algorithm": self.ks.algorithm,
                        "backend": nd.get("backend"), "link": [ch.get("dpid"), ch.get("peer")],
                        "t_chad": t_chad, "t_proc": summary["t_proc"], "t_lear": summary["t_lear"],
                        "t_inst": summary["t_inst"], "t_install_lag": summary["t_install_lag"],
                        "t_snap": (st or {}).get("t_snapshot"), "snapshot_ok": (st or {}).get("snapshot_ok"),
                        "total": sum(x for x in (t_chad, summary["t_proc"], summary["t_lear"],
                                                 summary["t_inst"], summary["t_install_lag"]) if x),
                        "t_end_to_end": (st["t_done"] - cmd["t_event"]) if (st and cmd) else None,
                        "n_changed": summary["n_changed"], "command_event_found": cmd is not None,
                        "simulated_timing": nd.get("backend") == "sim"}
            append_jsonl(self.repos.path("reactions.jsonl"), reaction)
            self.repos.log_event("reaction", **{k: v for k, v in reaction.items() if k != "t"})
        self.ts.add_cycle(summary)
        return summary

    def run(self) -> None:
        print("[knowledge] watching %s (algorithm %s)" % (self.repos.dir, self.ks.algorithm), flush=True)
        while self.running:
            self.check_control()
            self.poll_changes()
            nd = self.repos.read_network_data()
            if nd and nd.get("seq", 0) > self.last_seq and nd["topology"]["links"]:
                self.last_seq = nd["seq"]
                try:
                    s = self.step(nd)
                    print("[knowledge] cycle %s %-15s %s delay %.3f ms loss %.4f thr %.3f stretch %.3f "
                          "t_lear %.3f t_inst %s changed %d" % (
                              s["cycle_id"], s["trigger"], s["algorithm"], s["mean_delay_ms"], s["mean_loss"],
                              s["mean_throughput_mbps"], s["mean_stretch"], s["t_lear"],
                              "%.3f" % s["t_inst"] if s["t_inst"] is not None else "-", s["n_changed"]), flush=True)
                except Exception as exc:  # noqa: BLE001 - log and keep the loop alive
                    import traceback

                    traceback.print_exc()
                    self.repos.log_event("error", source="knowledge", message="%s: %s" % (type(exc).__name__, exc))
            time.sleep(0.05)


def main() -> int:
    path = os.environ.get("DRSIR_CONFIG")
    if not path:
        print("DRSIR_CONFIG must point to config.resolved.json", file=sys.stderr)
        return 1
    cfg = json.load(open(path))
    d = KnowledgeDaemon(cfg)

    def stop(*_):
        d.running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    d.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
