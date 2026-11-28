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
         atomically every `interval` seconds.

Packet header (24 bytes): magic 'DRSR', src host id (uint16), pad (uint16),
sequence (uint64), send time (float64); padded to --size bytes of UDP payload.
"""
import argparse
import json
import os
import socket
import struct
import sys
import time

PORT = 5001
HDR = struct.Struct("!4sHHQd")
MAGIC = b"DRSR"


def cmd_send(a):
    with open(a.spec) as fh:
        spec = json.load(fh)
    src = int(spec["src"])
    flows = [(ip, float(mbps)) for ip, mbps in spec["flows"] if float(mbps) > 0]
    size = a.size
    pad = b"\0" * (size - HDR.size)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 << 20)
    bits_per_pkt = size * 8.0
    tokens = [0.0] * len(flows)
    seq = [0] * len(flows)
    sent_bytes = 0
    t_end = time.time() + a.duration if a.duration > 0 else float("inf")
    nxt = time.time()
    while True:
        now = time.time()
        if now >= t_end:
            break
        for i, (ip, mbps) in enumerate(flows):
            tokens[i] += mbps * 1e6 * a.tick
            while tokens[i] >= bits_per_pkt:
                tokens[i] -= bits_per_pkt
                try:
                    sock.sendto(HDR.pack(MAGIC, src, 0, seq[i], time.time()) + pad, (ip, PORT))
                    sent_bytes += size
                except OSError:  # ENOBUFS when the host link queue is full: the packet is lost at the source
                    pass
                seq[i] += 1
        nxt += a.tick
        delay = nxt - time.time()
        if delay > 0:
            time.sleep(delay)
        else:
            nxt = time.time()  # running late: do not try to catch up with a giant burst
    return 0


def _write(path, obj, uid, gid):
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(obj, fh)
    if uid >= 0:
        os.chown(tmp, uid, gid)
    os.replace(tmp, path)


def cmd_recv(a):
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
        if now >= t_next:
            _write(a.out, {"t": now, "port": PORT, "sources": {str(k): v for k, v in stats.items()}}, a.uid, a.gid)
            t_next = now + a.interval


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
    r.add_argument("--uid", type=int, default=-1)
    r.add_argument("--gid", type=int, default=-1)
    a = ap.parse_args(argv)
    return cmd_send(a) if a.cmd == "send" else cmd_recv(a)


if __name__ == "__main__":
    sys.exit(main())
