"""Installation Module as a Ryu application (report E.4; paper III).

Reads the Routing Paths Repository and installs the selected paths PROACTIVELY.

Rules (OpenFlow 1.3, table 0):
  host delivery  : eth_type=IPv4, ipv4_dst=10.0.0.i -> output port 1          (cookie HOST, prio 200)
  pair rule      : eth_type=IPv4, ipv4_src=s, ipv4_dst=d -> next hop         (cookie ROUTE, prio 100)
  LLDP to controller is installed by the Monitoring Module (cookie 0x11). Anything else is
  dropped (no table-miss rule): never flood, the topologies have cycles.

Loop- and black-hole-free updates: for every pair whose path changed, the rules of the NEW
path are written from the egress side back to the ingress switch, round by round (round r
writes, for all changed pairs, the rule at the r-th switch from the end), with a barrier on
every touched switch between rounds. A packet that meets an already-updated switch therefore
always continues on a fully installed suffix. Stale rules (switches only on the old path) are
deleted after the ingress switches have been updated. Only changed pairs are touched.

t_inst = time from the start of install() to the last barrier reply (rules actually applied);
it includes the pre-install read of the rule counters (t_snapshot, a few ms).
Bootstrap: hop-count shortest paths on the discovered topology, installed once discovery is
complete (or after a timeout), before any DRSIR decision.
"""
import os
import time

from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, DEAD_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
from ryu.lib import hub
from ryu.ofproto import ofproto_v1_3

from drsir.monitoring.ryu_monitor import load_cfg
from drsir.repositories.store import Repositories, pair_key, read_json, split_pair
from drsir.topology.model import HOST_PORT, Topology, bootstrap_routes, load_topology, norm_link

ROUTE_COOKIE = 0xD5
HOST_COOKIE = 0x22
ALL = 0xFFFFFFFFFFFFFFFF


class DrsirInstaller(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super(DrsirInstaller, self).__init__(*args, **kwargs)
        self.cfg = load_cfg()
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.topo = load_topology(self.cfg["topology"], root)
        self.repos = Repositories(os.path.join(self.cfg["run"]["dir"], "repos"))
        self.priority = int(self.cfg["installation"]["priority"])
        self.datapaths = {}
        self.installed = {}            # (s, d) -> path currently in the switches
        self.installed_seq = 0
        self.barrier_waiters = {}      # (dpid, xid) -> hub.Event
        self.bootstrapped = False
        self.busy = False
        hub.spawn(self._bootstrap_loop)
        hub.spawn(self._poll_loop)

    # ------------------------------------------------------------------ switches
    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def features_handler(self, ev):
        dp = ev.msg.datapath
        ofp, parser = dp.ofproto, dp.ofproto_parser
        for cookie in (ROUTE_COOKIE, HOST_COOKIE):   # our own leftovers only
            dp.send_msg(parser.OFPFlowMod(dp, cookie=cookie, cookie_mask=ALL, table_id=ofp.OFPTT_ALL,
                                          command=ofp.OFPFC_DELETE, out_port=ofp.OFPP_ANY, out_group=ofp.OFPG_ANY))
        match = parser.OFPMatch(eth_type=0x0800, ipv4_dst=Topology.host_ip(dp.id))
        self._flow(dp, match, HOST_PORT, 200, HOST_COOKIE)
        # this switch lost every pair rule: forget them so they are re-installed
        for pair in [p for p, path in self.installed.items() if dp.id in path[:-1]]:
            del self.installed[pair]

    @set_ev_cls(ofp_event.EventOFPStateChange, [MAIN_DISPATCHER, DEAD_DISPATCHER])
    def state_handler(self, ev):
        if ev.state == MAIN_DISPATCHER:
            self.datapaths[ev.datapath.id] = ev.datapath
        elif ev.datapath.id in self.datapaths:
            del self.datapaths[ev.datapath.id]

    @set_ev_cls(ofp_event.EventOFPBarrierReply, MAIN_DISPATCHER)
    def barrier_handler(self, ev):
        waiter = self.barrier_waiters.pop((ev.msg.datapath.id, ev.msg.xid), None)
        if waiter is not None:
            waiter.set()

    # ------------------------------------------------------------------ flow-mod helpers
    def _flow(self, dp, match, out_port, priority, cookie, modify=False):
        """ADD a new rule, or MODIFY_STRICT an existing one: in OpenFlow 1.3 an ADD over an existing
        rule resets its counters, MODIFY keeps them (the Monitoring Module reads them for loss)."""
        ofp, parser = dp.ofproto, dp.ofproto_parser
        inst = [parser.OFPInstructionActions(ofp.OFPIT_APPLY_ACTIONS, [parser.OFPActionOutput(out_port)])]
        dp.send_msg(parser.OFPFlowMod(dp, cookie=cookie, cookie_mask=ALL if modify else 0, priority=priority,
                                      match=match, instructions=inst,
                                      command=ofp.OFPFC_MODIFY_STRICT if modify else ofp.OFPFC_ADD))

    def _pair_match(self, dp, s, d):
        return dp.ofproto_parser.OFPMatch(eth_type=0x0800, ipv4_src=Topology.host_ip(s), ipv4_dst=Topology.host_ip(d))

    def _delete(self, dp, s, d):
        ofp, parser = dp.ofproto, dp.ofproto_parser
        dp.send_msg(parser.OFPFlowMod(dp, cookie=ROUTE_COOKIE, cookie_mask=ALL, priority=self.priority,
                                      match=self._pair_match(dp, s, d), command=ofp.OFPFC_DELETE_STRICT,
                                      out_port=ofp.OFPP_ANY, out_group=ofp.OFPG_ANY))

    def _barrier(self, dpids, timeout=5.0):
        events = []
        for n in dpids:
            dp = self.datapaths.get(n)
            if dp is None:
                continue
            msg = dp.ofproto_parser.OFPBarrierRequest(dp)
            dp.set_xid(msg)
            e = hub.Event()
            self.barrier_waiters[(n, msg.xid)] = e
            dp.send_msg(msg)
            events.append(e)
        ok = True
        for e in events:
            ok = e.wait(timeout=timeout) and ok
        return ok

    # ------------------------------------------------------------------ installation
    def install(self, routes, label):
        """Install `routes` ({(s,d): path}); returns the status document."""
        t0 = time.time()
        changed = sorted(p for p, path in routes.items() if self.installed.get(p) != path)
        missing_dp = 0
        over_down = 0
        monitor = app_manager.lookup_service_brick("DrsirMonitor")
        up_links = None
        snapshot_ok = None
        if monitor is not None:
            up_links = {norm_link(a, c) for a, _b, c, _d in monitor.current_links()}
            # read the rule counters of every switch about to change, so the bytes forwarded so far
            # are credited to the OLD output ports (Monitoring Module, OfferedAccumulator)
            touched_all = set()
            for p in changed:
                touched_all.update(routes[p][:-1])
                touched_all.update((self.installed.get(p) or [])[:-1])
            for p in self.installed:
                if p not in routes:
                    touched_all.update(self.installed[p][:-1])
            if changed or touched_all:
                snapshot_ok = monitor.snapshot_flows(sorted(touched_all))
        t_snapshot = time.time() - t0
        rounds = max([len(routes[p]) - 1 for p in changed] or [0])
        for r in range(1, rounds + 1):                  # r-th switch counted from the egress side
            touched = set()
            for p in changed:
                path = routes[p]
                if len(path) - 1 < r:
                    continue
                u, v = path[-1 - r], path[-r]
                dp = self.datapaths.get(u)
                if dp is None:
                    missing_dp += 1
                    continue
                if up_links is not None and norm_link(u, v) not in up_links:
                    over_down += 1
                old = self.installed.get(p)
                exists = bool(old) and u in old[:-1]
                self._flow(dp, self._pair_match(dp, p[0], p[1]), self.topo.port(u, v), self.priority, ROUTE_COOKIE,
                           modify=exists)
                touched.add(u)
            self._barrier(touched)
        stale = set()
        for p in changed:                               # after every ingress switch is updated
            old = self.installed.get(p)
            if not old:
                continue
            for u in set(old[:-1]) - set(routes[p][:-1]):
                dp = self.datapaths.get(u)
                if dp is not None:
                    self._delete(dp, p[0], p[1])
                    stale.add(u)
        # A pair absent from the routing document keeps its installed rules (M8): it is unreachable in
        # the knowledge process's view, which can be a stale topology at start-up; deleting its rules
        # blackholed it until the next routing document.
        unrouted_kept = sum(1 for p in self.installed if p not in routes)
        self._barrier(stale)
        t_inst = time.time() - t0
        for p in changed:
            if p in routes:
                self.installed[p] = list(routes[p])
            else:
                self.installed.pop(p, None)
        return {"label": label, "t_inst": t_inst, "t_snapshot": t_snapshot, "snapshot_ok": snapshot_ok,
                "n_changed": len(changed), "rounds": rounds, "unrouted_kept": unrouted_kept,
                "stale_switches": len(stale), "paths_over_down_links": over_down,
                "missing_switches": missing_dp, "t_done": time.time(), "backend": "mininet"}

    # ------------------------------------------------------------------ loops
    def _bootstrap_loop(self):
        t0 = time.time()
        while not self.bootstrapped:
            hub.sleep(0.2)
            monitor = app_manager.lookup_service_brick("DrsirMonitor")
            if monitor is None or not self.datapaths:
                continue
            complete = monitor.discovery_complete()
            if complete or (time.time() - t0 > 30 and len(self.datapaths) == self.topo.n):
                down = set(self.topo.links()) - {norm_link(a, c) for a, _b, c, _d in monitor.current_links()}
                routes = bootstrap_routes(self.topo, down)
                status = self.install(routes, "bootstrap")
                status.update({"seq": 0, "algorithm": "bootstrap_hops", "discovery_complete": complete})
                self.repos.write_install_status(status)
                self.repos.log_event("bootstrap", n_routes=len(routes), t_inst=status["t_inst"],
                                     discovery_complete=complete, t_since_start=time.time() - t0)
                self.bootstrapped = True
                self.logger.info("bootstrap: %d routes in %.3f s (discovery complete: %s)",
                                 len(routes), status["t_inst"], complete)

    def _poll_loop(self):
        path = self.repos.path("routing_paths.json")
        last_mtime = 0.0
        while True:
            hub.sleep(0.1)
            if not self.bootstrapped:
                continue
            try:
                mtime = os.stat(path).st_mtime
            except OSError:
                continue
            if mtime == last_mtime:
                continue
            last_mtime = mtime
            doc = read_json(path)
            if not doc or doc.get("seq", 0) <= self.installed_seq:
                continue
            t_seen = time.time()
            routes = {split_pair(k): v for k, v in doc["paths"].items()}
            status = self.install(routes, doc.get("algorithm"))
            self.installed_seq = doc["seq"]
            status.update({"seq": doc["seq"], "cycle_id": doc.get("cycle_id"), "algorithm": doc.get("algorithm"),
                           "trigger": doc.get("trigger"), "t_read_lag": t_seen - doc.get("t_written", t_seen)})
            self.repos.write_install_status(status)
            self.repos.log_event("routes_installed", seq=doc["seq"], algorithm=doc.get("algorithm"),
                                 n_changed=status["n_changed"], t_inst=status["t_inst"],
                                 t_snapshot=status["t_snapshot"], snapshot_ok=status["snapshot_ok"])
