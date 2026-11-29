#!/usr/bin/env python3
"""udpgen: lightweight UDP traffic generator for Mininet hosts (standard library only).

One sender and one receiver per host replace one iperf3 client/server pair per flow.

  send:  python3 udpgen.py send --spec flows.json --duration 600 --tick 0.005
         flows.json = {"src": 3, "flows": [["10.0.0.7", 2.5], ...]}   (Mbps per destination)
         Every `tick` seconds, each flow's token bucket is credited rate*tick and the
         accumulated packets are sent back to back: no pacing inside a tick, like iperf3
         -u -b without --fq-rate (the paper's "burstiest possible" UDP).
  recv:  python3 udpgen.py recv --out stats.json --interval 1
         Counts, per source host: packets, bytes, sequence gaps (end-to-end loss) and
         one-way delay (all Mininet hosts share the kernel clock), and rewrites `out`
         atomically every `interval` seconds. On SIGTERM it keeps receiving for `--drain`
         seconds (packets still queued in the network), then writes `out` a last time.
  Sender counters: when the spec file is named spec_<x>.json, the sender writes
         sent_<x>.json next to it every second and on SIGTERM (it stops sending first):
         per destination, `attempted` (packets due by the token bucket, = next sequence
         number), `sent` (accepted by the kernel) and `enobufs` (refused by the host's
         socket buffer, i.e. lost at the source). A flow whose rate never fills one packet
         has attempted = 0.

Packet header (24 bytes): magic 'DRSR', src host id (uint16), pad (uint16),
sequence (uint64), send time (float64); padded to --size bytes of UDP payload.
"""
import argparse
import json
import os
import signal
import socket
import struct
import sys
import time

PORT = 5001
HDR = struct.Struct("!4sHHQd")
MAGIC = b"DRSR"


class _Stop:
    """SIGTERM sets a flag; the loops finish cleanly and write their last counters."""

    def __init__(self):
        self.at = None
        signal.signal(signal.SIGTERM, self._handler)
        signal.signal(signal.SIGINT, self._handler)

    def _handler(self, _signum, _frame):
        if self.at is None:
            self.at = time.time()


def cmd_send(a):
    stop = _Stop()
    with open(a.spec) as fh:
        spec = json.load(fh)
    base = os.path.basename(a.spec)
    stats_path = None
    if base.startswith("spec_"):
        stats_path = os.path.join(os.path.dirname(a.spec), "sent_" + base[len("spec_"):])
        st = os.stat(a.spec)
        owner = (st.st_uid, st.st_gid)
    src = int(spec["src"])
    flows = [(ip, float(mbps)) for ip, mbps in spec["flows"] if float(mbps) > 0]
    size = a.size
    pad = b"\0" * (size - HDR.size)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 << 20)
    bits_per_pkt = size * 8.0
    tokens = [0.0] * len(flows)
    seq = [0] * len(flows)
    sent = [0] * len(flows)
    enobufs = [0] * len(flows)
    t_start = time.time()
    t_end = t_start + a.duration if a.duration > 0 else float("inf")
    nxt = time.time()
    t_stats = t_start + 1.0

    def write_stats(final):
        if stats_path is None:
            return
        _write(stats_path, {"t": time.time(), "t_start": t_start, "src": src, "final": final, "size": size,
                            "flows": {ip: {"attempted": seq[i], "sent": sent[i], "enobufs": enobufs[i], "mbps": mbps}
                                      for i, (ip, mbps) in enumerate(flows)}}, owner[0], owner[1])

    while True:
        now = time.time()
        if now >= t_end or stop.at is not None:
            break
        if now >= t_stats:
            write_stats(False)
            t_stats = now + 1.0
        for i, (ip, mbps) in enumerate(flows):
            tokens[i] += mbps * 1e6 * a.tick
            while tokens[i] >= bits_per_pkt:
                tokens[i] -= bits_per_pkt
                try:
                    sock.sendto(HDR.pack(MAGIC, src, 0, seq[i], time.time()) + pad, (ip, PORT))
                    sent[i] += 1
                except OSError:  # ENOBUFS when the host link queue is full: the packet is lost at the source
                    enobufs[i] += 1
                seq[i] += 1
        nxt += a.tick
        delay = nxt - time.time()
        if delay > 0:
            time.sleep(delay)
        else:
            nxt = time.time()  # running late: do not try to catch up with a giant burst
    write_stats(True)
    return 0


def _write(path, obj, uid, gid):
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(obj, fh)
    if uid >= 0:
        os.chown(tmp, uid, gid)
    os.replace(tmp, path)


def cmd_recv(a):
    stop = _Stop()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8 << 20)
    sock.bind(("0.0.0.0", PORT))
    sock.settimeout(0.2)
    stats = {}
    t_next = time.time() + a.interval
    while True:
        try:
            data, _ = sock.recvfrom(65535)
            now = time.time()
            if len(data) >= HDR.size:
                magic, src, _pad, seq, ts = HDR.unpack_from(data)
                if magic == MAGIC:
                    s = stats.get(src)
                    if s is None:
                        s = stats[src] = {"packets": 0, "bytes": 0, "first_seq": seq, "max_seq": seq,
                                          "delay_sum_ms": 0.0, "delay_max_ms": 0.0}
                    s["packets"] += 1
                    s["bytes"] += len(data)
                    if seq > s["max_seq"]:
                        s["max_seq"] = seq
                    d = (now - ts) * 1e3
                    s["delay_sum_ms"] += d
                    if d > s["delay_max_ms"]:
                        s["delay_max_ms"] = d
        except socket.timeout:
            now = time.time()
        done = stop.at is not None and now >= stop.at + a.drain
        if now >= t_next or done:
            _write(a.out, {"t": now, "port": PORT, "final": done,
                           "sources": {str(k): v for k, v in stats.items()}}, a.uid, a.gid)
            t_next = now + a.interval
        if done:
            return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="DRSIR UDP traffic generator")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("send")
    s.add_argument("--spec", required=True)
    s.add_argument("--duration", type=float, default=0.0, help="seconds, 0 = until killed")
    s.add_argument("--tick", type=float, default=0.005)
    s.add_argument("--size", type=int, default=1470, help="UDP payload bytes")
    r = sub.add_parser("recv")
    r.add_argument("--out", required=True)
    r.add_argument("--interval", type=float, default=1.0)
    r.add_argument("--drain", type=float, default=1.5, help="seconds to keep receiving after SIGTERM")
    r.add_argument("--uid", type=int, default=-1)
    r.add_argument("--gid", type=int, default=-1)
    a = ap.parse_args(argv)
    return cmd_send(a) if a.cmd == "send" else cmd_recv(a)


if __name__ == "__main__":
    sys.exit(main())
