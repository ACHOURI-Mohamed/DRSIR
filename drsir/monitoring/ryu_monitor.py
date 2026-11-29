"""Monitoring Module as a Ryu application (report E.1; paper III).

Run inside ryu-manager (Python 3.9, eventlet), together with drsir.installation.ryu_install:
    DRSIR_CONFIG=<run>/config.resolved.json ryu-manager drsir.monitoring.ryu_monitor drsir.installation.ryu_install

Network Discovery: timestamped LLDP probes sent by packet-out on every inter-switch port;
    the packet-in at the neighbour yields the tuple (switch, port, neighbour, neighbour port)
    and d_lldp (controller -> si -> sj -> controller). Ryu's topology/switches.py is not used
    and nothing in Ryu is patched.
Delay: d(si,sj) = d_lldp - rtt_echo(si)/2 - rtt_echo(sj)/2 (computed by the Processing Module
    from the raw values stored here).
Network Statistics: OFPPortStatsRequest to every switch every t_mon; the replies (cumulative
    counters + arrival time per switch) go to the Network Data Repository.
Change detection: OFPPortStatus events (immediate) plus a port-description poll every t_chad.
    A detected change rewrites the repository at once with a `change_event`.

Only cheap work happens here: no learning, no path computation (eventlet must stay responsive,
otherwise the echo and LLDP timings would be corrupted).
"""
import json
import os
import struct
import time

from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, DEAD_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
from ryu.lib import hub
from ryu.lib.packet import ethernet, lldp, packet
from ryu.ofproto import ofproto_v1_3

from drsir.monitoring.netdata import make_network_data, OfferedAccumulator
from drsir.repositories.store import Repositories
from drsir.topology.model import HOST_PORT, load_topology

LLDP_COOKIE = 0x11
ETH_LLDP = 0x88CC
OUI = b"\x00\xd5\x1a"          # private OUI used for our timestamp TLV
TS_SUBTYPE = 1


def load_cfg():
    path = os.environ.get("DRSIR_CONFIG")
    if not path:
        raise RuntimeError("DRSIR_CONFIG must point to the run's config.resolved.json")
    with open(path) as fh:
        cfg = json.load(fh)
    return cfg


class DrsirMonitor(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super(DrsirMonitor, self).__init__(*args, **kwargs)
        self.cfg = load_cfg()
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.topo = load_topology(self.cfg["topology"], root).scaled(float(self.cfg["traffic"]["scale"]))
        self.repos = Repositories(os.path.join(self.cfg["run"]["dir"], "repos"))
        self.t_mon = float(self.cfg["monitoring"]["t_mon"])
        self.t_chad = float(self.cfg["monitoring"]["t_chad"])
        self.datapaths = {}            # dpid -> datapath
        self.port_up = {}              # dpid -> {port_no: bool}
        self.links = {}                # (src, sport) -> (dst, dport)
        self.lldp_ms = {}              # "src-dst" -> ms (last measurement)
        self.echo_rtt = {}             # "dpid" -> ms
        self.pending_stats = {}        # dpid -> {"t": ..., "ports": {...}, "flows": {...}} for the current cycle
        self.flow_done = set()         # dpids whose (possibly multipart) flow-stats reply is complete
        self.echo_samples = {}         # "dpid" -> [rtt_ms, ...] for the current cycle
        self.lldp_samples = {}         # "src-dst" -> [ms, ...] for the current cycle
        self.n_echo = int(self.cfg["monitoring"].get("echo_samples", 3))
        self.n_lldp = int(self.cfg["monitoring"].get("lldp_rounds", 3))
        # snapshot: pair-rule counters are also read right before every installation (see
        # OfferedAccumulator); interval (campaign v1): offered bytes from two periodic readings only
        self.attribution = self.cfg["monitoring"].get("offered_attribution", "snapshot")
        self.offered = OfferedAccumulator()
        self.snapshot_waiters = {}     # (dpid, xid) -> hub.Event, pre-install flow-stats requests
        self.samples = []
        self.seq = 0
        self.cycle_id = 0
        self.topo_version = 1
        self.expected_links = set()
        for u, v in self.topo.links():
            self.expected_links.add((u, self.topo.port(u, v), v, self.topo.port(v, u)))
            self.expected_links.add((v, self.topo.port(v, u), u, self.topo.port(u, v)))
        self.capacities = {}
        for (u, v), c in self.topo.capacity.items():
            self.capacities["%d-%d" % (u, v)] = c
            self.capacities["%d-%d" % (v, u)] = c
        hub.spawn(self._monitor_loop)
        hub.spawn(self._chad_loop)
        self.logger.info("DrsirMonitor: topology %s (%d switches), t_mon=%s t_chad=%s",
                         self.cfg["topology"], self.topo.n, self.t_mon, self.t_chad)

    # ------------------------------------------------------------------ switch life cycle
    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def features_handler(self, ev):
        dp = ev.msg.datapath
        ofp, parser = dp.ofproto, dp.ofproto_parser
        # remove our own leftovers (cookie-scoped: never touches the Installation Module's rules)
        dp.send_msg(parser.OFPFlowMod(dp, cookie=LLDP_COOKIE, cookie_mask=0xFFFFFFFFFFFFFFFF,
                                      table_id=ofp.OFPTT_ALL, command=ofp.OFPFC_DELETE,
                                      out_port=ofp.OFPP_ANY, out_group=ofp.OFPG_ANY))
        match = parser.OFPMatch(eth_type=ETH_LLDP)
        actions = [parser.OFPActionOutput(ofp.OFPP_CONTROLLER, ofp.OFPCML_NO_BUFFER)]
        inst = [parser.OFPInstructionActions(ofp.OFPIT_APPLY_ACTIONS, actions)]
        dp.send_msg(parser.OFPFlowMod(dp, cookie=LLDP_COOKIE, priority=65000, match=match, instructions=inst))

    @set_ev_cls(ofp_event.EventOFPStateChange, [MAIN_DISPATCHER, DEAD_DISPATCHER])
    def state_handler(self, ev):
        dp = ev.datapath
        if ev.state == MAIN_DISPATCHER:
            self.datapaths[dp.id] = dp
            self.port_up.setdefault(dp.id, {})
            dp.send_msg(dp.ofproto_parser.OFPPortDescStatsRequest(dp, 0))
        elif ev.state == DEAD_DISPATCHER and dp.id in self.datapaths:
            del self.datapaths[dp.id]
            removed = [k for k, v in self.links.items() if k[0] == dp.id or v[0] == dp.id]
            for k in removed:
                del self.links[k]
            self._topology_changed("switch_down", dpid=dp.id)

    # ------------------------------------------------------------------ ports
    @set_ev_cls(ofp_event.EventOFPPortDescStatsReply, MAIN_DISPATCHER)
    def port_desc_handler(self, ev):
        dp = ev.msg.datapath
        ofp = dp.ofproto
        changed = []
        for p in ev.msg.body:
            if p.port_no > ofp.OFPP_MAX:
                continue
            up = not (p.state & ofp.OFPPS_LINK_DOWN) and not (p.config & ofp.OFPPC_PORT_DOWN)
            old = self.port_up.setdefault(dp.id, {}).get(p.port_no)
            self.port_up[dp.id][p.port_no] = up
            if old is not None and old != up:
                changed.append((p.port_no, up))
            if up and p.port_no != HOST_PORT and (old is None or old != up):
                self._send_lldp(dp, p.port_no)
        for port_no, up in changed:
            self._port_changed(dp.id, port_no, up, via="port_desc_poll")

    @set_ev_cls(ofp_event.EventOFPPortStatus, MAIN_DISPATCHER)
    def port_status_handler(self, ev):
        msg = ev.msg
        dp = msg.datapath
        ofp = dp.ofproto
        p = msg.desc
        if p.port_no > ofp.OFPP_MAX:
            return
        up = not (p.state & ofp.OFPPS_LINK_DOWN) and not (p.config & ofp.OFPPC_PORT_DOWN)
        if msg.reason == ofp.OFPPR_DELETE:
            up = False
        old = self.port_up.setdefault(dp.id, {}).get(p.port_no)
        self.port_up[dp.id][p.port_no] = up
        if old != up:
            self._port_changed(dp.id, p.port_no, up, via="port_status")

    def _port_changed(self, dpid, port_no, up, via):
        if port_no == HOST_PORT:
            return
        if up:
            dp = self.datapaths.get(dpid)
            if dp is not None:
                self._send_lldp(dp, port_no)      # rediscovery; the change is reported when LLDP returns
            return
        removed = [k for k, v in self.links.items() if k == (dpid, port_no) or v == (dpid, port_no)]
        for k in removed:
            del self.links[k]
        if removed:
            self._topology_changed("link_down_detected", dpid=dpid, port=port_no,
                                   peer=self.topo.peer(dpid, port_no), via=via)

    # ------------------------------------------------------------------ LLDP probes
    def _send_lldp(self, dp, port_no):
        ofp, parser = dp.ofproto, dp.ofproto_parser
        pkt = packet.Packet()
        pkt.add_protocol(ethernet.ethernet(dst=lldp.LLDP_MAC_NEAREST_BRIDGE, src="02:d5:00:00:00:01",
                                           ethertype=ETH_LLDP))
        ts = struct.pack("!d", time.time())
        tlvs = (lldp.ChassisID(subtype=lldp.ChassisID.SUB_LOCALLY_ASSIGNED, chassis_id=b"dpid:%d" % dp.id),
                lldp.PortID(subtype=lldp.PortID.SUB_PORT_COMPONENT, port_id=struct.pack("!I", port_no)),
                lldp.TTL(ttl=1),
                lldp.OrganizationallySpecific(oui=OUI, subtype=TS_SUBTYPE, info=ts),
                lldp.End())
        pkt.add_protocol(lldp.lldp(tlvs))
        pkt.serialize()
        out = parser.OFPPacketOut(datapath=dp, buffer_id=ofp.OFP_NO_BUFFER, in_port=ofp.OFPP_CONTROLLER,
                                  actions=[parser.OFPActionOutput(port_no)], data=pkt.data)
        dp.send_msg(out)

    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in_handler(self, ev):
        now = time.time()
        msg = ev.msg
        pkt = packet.Packet(msg.data)
        lp = pkt.get_protocol(lldp.lldp)
        if lp is None:
            return
        src = sport = ts = None
        for tlv in lp.tlvs:
            if isinstance(tlv, lldp.ChassisID) and tlv.chassis_id.startswith(b"dpid:"):
                src = int(tlv.chassis_id[5:])
            elif isinstance(tlv, lldp.PortID):
                sport = struct.unpack("!I", tlv.port_id)[0]
            elif isinstance(tlv, lldp.OrganizationallySpecific) and tlv.oui == OUI:
                ts = struct.unpack("!d", tlv.info)[0]
        if src is None or sport is None:
            return
        dst, dport = msg.datapath.id, msg.match["in_port"]
        if ts is not None:
            key = "%d-%d" % (src, dst)
            self.lldp_samples.setdefault(key, []).append((now - ts) * 1e3)
            self.lldp_ms[key] = min(self.lldp_samples[key])
        new = self.links.get((src, sport)) != (dst, dport)
        self.links[(src, sport)] = (dst, dport)
        # a link is (re)usable once BOTH directions are known: report the change at that moment only
        bidirectional = self.links.get((dst, dport)) == (src, sport)
        if new and bidirectional and self.samples:   # initial discovery is not a "change"
            self._topology_changed("link_up_detected", dpid=src, port=sport, peer=dst)

    # ------------------------------------------------------------------ echo RTT
    def _send_echo(self, dp):
        dp.send_msg(dp.ofproto_parser.OFPEchoRequest(dp, data=struct.pack("!d", time.time())))

    @set_ev_cls(ofp_event.EventOFPEchoReply, MAIN_DISPATCHER)
    def echo_reply_handler(self, ev):
        now = time.time()
        data = ev.msg.data
        if data and len(data) == 8:
            key = str(ev.msg.datapath.id)
            self.echo_samples.setdefault(key, []).append((now - struct.unpack("!d", data)[0]) * 1e3)
            self.echo_rtt[key] = min(self.echo_samples[key])

    # ------------------------------------------------------------------ port statistics
    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def port_stats_handler(self, ev):
        now = time.time()
        dp = ev.msg.datapath
        entry = self.pending_stats.setdefault(dp.id, {"t": now, "ports": {}})
        entry["t"] = now
        for st in ev.msg.body:
            if st.port_no > dp.ofproto.OFPP_MAX:
                continue
            entry["ports"][str(st.port_no)] = {"tx_bytes": st.tx_bytes, "rx_bytes": st.rx_bytes,
                                               "tx_packets": st.tx_packets, "rx_packets": st.rx_packets,
                                               "tx_dropped": st.tx_dropped, "rx_dropped": st.rx_dropped}

    @set_ev_cls(ofp_event.EventOFPFlowStatsReply, MAIN_DISPATCHER)
    def flow_stats_handler(self, ev):
        """Bytes matched by each pair rule = bytes the switch handed to the output port
        (counted BEFORE the egress queue, unlike the port tx counter)."""
        dp = ev.msg.datapath
        msg_flows = {}
        for st in ev.msg.body:
            try:
                src = int(st.match["ipv4_src"].rsplit(".", 1)[1])
                dst = int(st.match["ipv4_dst"].rsplit(".", 1)[1])
                port = st.instructions[0].actions[0].port
            except (KeyError, IndexError, AttributeError):
                continue
            msg_flows["%d-%d" % (src, dst)] = [int(port), int(st.byte_count), int(st.packet_count)]
        last_part = not (ev.msg.flags & dp.ofproto.OFPMPF_REPLY_MORE)
        if self.attribution == "snapshot":
            self.offered.absorb(dp.id, msg_flows)      # in arrival order = reading order per switch
        waiter = self.snapshot_waiters.get((dp.id, ev.msg.xid))
        if waiter is not None:                          # pre-install snapshot, not a periodic sample
            if last_part:
                self.snapshot_waiters.pop((dp.id, ev.msg.xid), None)
                waiter.set()
            return
        entry = self.pending_stats.setdefault(dp.id, {"t": time.time(), "ports": {}})
        entry.setdefault("flows", {}).update(msg_flows)
        if last_part:
            if self.attribution == "snapshot":
                entry["offered"] = self.offered.cut(dp.id)
            self.flow_done.add(dp.id)

    def snapshot_flows(self, dpids, timeout=0.5):
        """Read the pair-rule counters of `dpids` now (called by the Installation Module right
        before it modifies rules). Returns True if every switch answered in time."""
        if self.attribution != "snapshot":
            return True
        from drsir.installation.ryu_install import ROUTE_COOKIE

        events = []
        for n in dpids:
            dp = self.datapaths.get(n)
            if dp is None:
                continue
            ofp, parser = dp.ofproto, dp.ofproto_parser
            msg = parser.OFPFlowStatsRequest(dp, 0, ofp.OFPTT_ALL, ofp.OFPP_ANY, ofp.OFPG_ANY,
                                             ROUTE_COOKIE, 0xFFFFFFFFFFFFFFFF, parser.OFPMatch())
            dp.set_xid(msg)
            e = hub.Event()
            self.snapshot_waiters[(n, msg.xid)] = e
            dp.send_msg(msg)
            events.append(e)
        ok = True
        for e in events:
            ok = e.wait(timeout=timeout) and ok
        return ok

    # ------------------------------------------------------------------ loops
    def _monitor_loop(self):
        from drsir.installation.ryu_install import ROUTE_COOKIE

        hub.sleep(2.0)
        while True:
            t_start = time.time()
            dps = list(self.datapaths.values())
            if dps:
                self.cycle_id += 1
                # (a) echo RTT alone, n samples, keep the minimum (queueing behind packet-ins inflates RTTs)
                self.echo_samples, self.echo_rtt = {}, {}
                for _ in range(self.n_echo):
                    for dp in dps:
                        self._send_echo(dp)
                    hub.sleep(0.05)
                # (b) LLDP probes, paced, n rounds, keep the minimum per directed link
                self.lldp_samples = {}
                for _ in range(self.n_lldp):
                    for dp in dps:
                        for port_no, up in sorted(self.port_up.get(dp.id, {}).items()):
                            if up and port_no != HOST_PORT:
                                self._send_lldp(dp, port_no)
                        hub.sleep(0.002)
                    hub.sleep(0.05)
                # (c) statistics: ports + pair-rule counters
                self.pending_stats, self.flow_done = {}, set()
                for dp in dps:
                    ofp, parser = dp.ofproto, dp.ofproto_parser
                    dp.send_msg(parser.OFPPortStatsRequest(dp, 0, ofp.OFPP_ANY))
                    dp.send_msg(parser.OFPFlowStatsRequest(dp, 0, ofp.OFPTT_ALL, ofp.OFPP_ANY, ofp.OFPG_ANY,
                                                           ROUTE_COOKIE, 0xFFFFFFFFFFFFFFFF, parser.OFPMatch()))
                deadline = time.time() + min(3.0, self.t_mon / 2)
                while time.time() < deadline and (
                        len([d for d in self.pending_stats.values() if d["ports"]]) < len(dps)
                        or len(self.flow_done) < len(dps)):
                    hub.sleep(0.02)
                self.samples.append({"cycle_id": self.cycle_id, "switches": {str(k): v for k, v in self.pending_stats.items()}})
                self.samples = self.samples[-2:]
                self._write(trigger="periodic", t_stats=time.time() - t_start)
            hub.sleep(max(0.1, self.t_mon - (time.time() - t_start)))

    def _chad_loop(self):
        while True:
            hub.sleep(self.t_chad)
            for dp in list(self.datapaths.values()):
                dp.send_msg(dp.ofproto_parser.OFPPortDescStatsRequest(dp, 0))

    # ------------------------------------------------------------------ repository
    def current_links(self):
        out = []
        for (src, sport), (dst, dport) in sorted(self.links.items()):
            if (src, sport, dst, dport) in self.expected_links and self.port_up.get(src, {}).get(sport, True) \
                    and self.port_up.get(dst, {}).get(dport, True):
                out.append((src, sport, dst, dport))
        return out

    def discovery_complete(self):
        return len(self.datapaths) == self.topo.n and set(self.current_links()) == self.expected_links

    def _topology_changed(self, kind, **fields):
        self.topo_version += 1
        ev = self.repos.log_event(kind, t_detect=time.time(), topo_version=self.topo_version, **fields)
        self.logger.info("topology change: %s %s", kind, fields)
        if self.samples:
            self._write(trigger="topology_change", change_event=ev)

    def _write(self, trigger, **extra):
        self.seq += 1
        links = self.current_links()
        up = {(min(a, c), max(a, c)) for a, _b, c, _d in links}
        down = sorted(set(self.topo.links()) - up)
        nd = make_network_data(
            seq=self.seq, cycle_id=self.cycle_id, backend="mininet", topo_version=self.topo_version,
            switches=sorted(self.datapaths), links=links, hosts={d: HOST_PORT for d in self.datapaths},
            down=down, capacities=self.capacities, samples=self.samples,
            delay={"t": time.time(), "echo_rtt_ms": dict(self.echo_rtt), "lldp_ms": dict(self.lldp_ms)},
            extra=dict(trigger=trigger, discovery_complete=self.discovery_complete(), **extra))
        self.repos.write_network_data(nd)
