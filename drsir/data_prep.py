"""Fetch-and-convert step for third-party data (run through scripts/fetch_data.sh).

Neither authors' repository has a licence, so nothing of theirs is committed:
this script reads third_party/ and writes our own formats into data/ (git-ignored).

Sources
  * Authors' DRSIR repo (commit 27a5118): 23-node link list + capacities
    (SDNapps_proac/bw_r.txt), 48-node BA graph (SDNapps_proac/graph_48Nodes.json),
    48-node TMGen traffic matrices (trafficMatrices_iperf3Scripts/48nodos.zip,
    read from the iperf3 client scripts: the .pkl files are never unpickled).
  * TOTEM GÉANT dataset (Uhlig et al., CCR 2006), 15-min traffic matrices in kbps.

23-node matrix identification (docs/ecarts.md): the 16 hours of the paper's Fig. 4
are the full-hour bins of 2005-01-02 with paper hour h = dataset hour (h+12) mod 24.
Their off-diagonal totals equal the totals the authors list in
trafficMatrices_iperf3Scripts/generate_tms.py (to < 0.05 Mbps). Self traffic
(src == dst) is dropped because it never crosses the network.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tarfile
import zipfile
from typing import Dict, List, Tuple

from drsir.config import REPO_ROOT
from drsir.repositories.store import atomic_write_json

AUTHORS = os.path.join(REPO_ROOT, "third_party", "drsir_authors")
TOTEM_ARCHIVE = os.path.join(REPO_ROOT, "third_party", "totem", "traffic-matrices-anonymized-v2.tar.bz2")
TOTEM_SHA256 = "1d0551f6db9ae8d0f2fb109803f2bfe7ecc2c2f08e6fe0d7891e5c6db602261d"
DATA = os.path.join(REPO_ROOT, "data")

# Paper Fig. 4 x-axis (hours) and generated traffic (Mbps) printed under it.
GEANT_HOURS = [0, 1, 3, 5, 7, 8, 9, 10, 11, 12, 13, 15, 17, 19, 21, 23]
GEANT_PAPER_TOTAL_MBPS = [5488.4, 5043.3, 5095.3, 6880.5, 9581.0, 9377.5, 9705.1, 9625.5,
                          9725.8, 9466.9, 9276.8, 8453.3, 7917.1, 7522.3, 6322.6, 5872.4]
GEANT_DAY = "2005-01-02"
GEANT_HOUR_SHIFT = 12
# Paper Fig. 5 x-axis and generated traffic (Mbps); the authors' scripts total less (see ecarts).
BA48_PAPER_TOTAL_MBPS = {0: 15021.3, 1: 14530.7, 3: 13146.9, 5: 13945.9, 7: 16713.6, 9: 18311.5,
                         10: 18521.9, 11: 18311.5, 12: 17694.7, 14: 15434.9, 16: 12347.9,
                         18: 13891.4, 20: 15021.3, 22: 15434.9}

CREDIT_AUTHORS = ("D. M. Casas-Velasco, O. M. Caicedo Rendon, N. L. S. da Fonseca, "
                  "github.com/danielaCasasv/DRSIR-DRL-routing-approach-for-SDN @27a5118")
CREDIT_TOTEM = ("S. Uhlig, B. Quoitin, S. Balon, J. Lepropre, 'Providing public intradomain traffic "
                "matrices to the research community', ACM CCR 36(1), 2006 (TOTEM project)")


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ----------------------------------------------------------------------------- topologies
def build_geant23() -> Dict:
    caps: Dict[Tuple[int, int], float] = {}
    with open(os.path.join(AUTHORS, "SDNapps_proac", "bw_r.txt")) as fh:
        for line in fh:
            if not line.strip():
                continue
            a, b, _unused, cap = line.strip().split(",")
            key = tuple(sorted((int(a), int(b))))
            if key in caps and caps[key] != float(cap):
                raise ValueError("asymmetric capacity on %s" % (key,))
            caps[key] = float(cap)
    links = [{"u": u, "v": v, "capacity_mbps": c, "delay_ms": 0.0} for (u, v), c in sorted(caps.items())]
    nodes = sorted({n for key in caps for n in key})
    assert len(nodes) == 23 and len(links) == 37, (len(nodes), len(links))
    return {"name": "geant23",
            "description": "GÉANT 2004 (TOTEM), 23 nœuds, 37 liens, capacités ÷100 (100/25/1,55 Mbit/s)",
            "source": CREDIT_AUTHORS + "; topology = " + CREDIT_TOTEM,
            "nodes": nodes, "links": links}


def build_ba48() -> Dict:
    with open(os.path.join(AUTHORS, "SDNapps_proac", "graph_48Nodes.json")) as fh:
        g = json.load(fh)
    edges = sorted({tuple(sorted((int(a), int(b)))) for a in g for b in g[a] if a != b})
    nodes = sorted({n for e in edges for n in e})
    assert len(nodes) == 48 and len(edges) == 92, (len(nodes), len(edges))
    links = [{"u": u, "v": v, "capacity_mbps": 100.0, "delay_ms": 0.0} for u, v in edges]
    return {"name": "ba48",
            "description": "Barabási-Albert 48 nœuds (m=2), 92 liens à 100 Mbit/s (graphe des auteurs)",
            "source": CREDIT_AUTHORS, "nodes": nodes, "links": links}


# ----------------------------------------------------------------------------- matrices
_SRC = re.compile(rb'<src id="(\d+)">(.*?)</src>', re.S)
_DST = re.compile(rb'<dst id="(\d+)">([0-9.eE+-]+)</dst>')


def _parse_totem_tm(data: bytes) -> List[List[float]]:
    """Return [[src, dst, Mbps]] for off-diagonal entries (TOTEM unit: kbps)."""
    out = []
    for src, body in _SRC.findall(data):
        for dst, val in _DST.findall(body):
            if src != dst and float(val) > 0:
                out.append([int(src), int(dst), float(val) / 1000.0])
    return out


def build_geant_tms(out_dir: str) -> List[Dict]:
    if not os.path.exists(TOTEM_ARCHIVE):
        raise FileNotFoundError(TOTEM_ARCHIVE)
    digest = _sha256(TOTEM_ARCHIVE)
    if digest != TOTEM_SHA256:
        raise ValueError("TOTEM archive checksum mismatch: %s" % digest)
    wanted = {}
    for hour, paper_total in zip(GEANT_HOURS, GEANT_PAPER_TOTAL_MBPS):
        ds_hour = (hour + GEANT_HOUR_SHIFT) % 24
        wanted["traffic-matrices/IntraTM-%s-%02d-00.xml" % (GEANT_DAY, ds_hour)] = (hour, paper_total)
    summary = []
    with tarfile.open(TOTEM_ARCHIVE, "r:bz2") as tar:
        for member in tar:
            name = member.name.lstrip("./")
            if name not in wanted or not member.isfile():
                continue
            hour, paper_total = wanted[name]
            demands = _parse_totem_tm(tar.extractfile(member).read())
            total = sum(d[2] for d in demands)
            rel_err = abs(total - paper_total) / paper_total
            doc = {"name": "TM-%02d" % hour, "topology": "geant23", "hour": hour, "unit": "Mbps",
                   "source": CREDIT_TOTEM, "source_file": os.path.basename(name),
                   "paper_total_mbps": paper_total, "total_mbps": total,
                   "rel_error_vs_paper": rel_err, "demands": demands}
            atomic_write_json(os.path.join(out_dir, "TM-%02d.json" % hour), doc)
            summary.append({k: doc[k] for k in ("name", "source_file", "paper_total_mbps", "total_mbps",
                                                 "rel_error_vs_paper")})
    if len(summary) != len(wanted):
        raise RuntimeError("found %d of %d GÉANT matrices" % (len(summary), len(wanted)))
    return sorted(summary, key=lambda s: s["name"])


_IPERF = re.compile(r"iperf3 -c 10\.0\.0\.(\d+) .*?-b ([0-9.]+)k")


def build_ba48_tms(out_dir: str) -> List[Dict]:
    """Read rates from the authors' iperf3 client scripts (text), never from the pickles."""
    zpath = os.path.join(AUTHORS, "trafficMatrices_iperf3Scripts", "48nodos.zip")
    per_tm: Dict[int, List[List[float]]] = {}
    with zipfile.ZipFile(zpath) as zf:
        for name in zf.namelist():
            m = re.match(r"48nodos/TM-(\d\d)/Clients/client_(\d+)\.sh$", name)
            if not m:
                continue
            hour, src = int(m.group(1)), int(m.group(2))
            text = zf.read(name).decode("utf-8", "replace")
            for dst, kbps in _IPERF.findall(text):
                per_tm.setdefault(hour, []).append([src, int(dst), float(kbps) / 1000.0])
    summary = []
    for hour, demands in sorted(per_tm.items()):
        total = sum(d[2] for d in demands)
        doc = {"name": "TM-%02d" % hour, "topology": "ba48", "hour": hour, "unit": "Mbps",
               "source": CREDIT_AUTHORS + " (TMGen modulated gravity model)",
               "source_file": "48nodos.zip TM-%02d/Clients/*.sh" % hour,
               "paper_total_mbps": BA48_PAPER_TOTAL_MBPS.get(hour), "total_mbps": total,
               "n_flows": len(demands), "demands": sorted(demands)}
        atomic_write_json(os.path.join(out_dir, "TM-%02d.json" % hour), doc)
        summary.append({"name": doc["name"], "n_flows": len(demands), "total_mbps": round(total, 1),
                        "paper_total_mbps": doc["paper_total_mbps"]})
    if len(summary) != 14:
        raise RuntimeError("expected 14 BA-48 matrices, found %d" % len(summary))
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.parse_args(argv)
    os.makedirs(os.path.join(DATA, "topologies"), exist_ok=True)
    for build in (build_geant23, build_ba48):
        topo = build()
        atomic_write_json(os.path.join(DATA, "topologies", topo["name"] + ".json"), topo)
        print("topology %-8s %d nodes, %d links" % (topo["name"], len(topo["nodes"]), len(topo["links"])))
    g_dir = os.path.join(DATA, "tms", "geant23")
    b_dir = os.path.join(DATA, "tms", "ba48")
    os.makedirs(g_dir, exist_ok=True)
    os.makedirs(b_dir, exist_ok=True)
    g = build_geant_tms(g_dir)
    worst = max(s["rel_error_vs_paper"] for s in g)
    print("geant23: %d matrices, worst relative error vs paper totals %.2e" % (len(g), worst))
    for s in g:
        print("   %s <- %s  %.2f Mbps (paper %.1f)" % (s["name"], s["source_file"], s["total_mbps"],
                                                     s["paper_total_mbps"]))
    b = build_ba48_tms(b_dir)
    for s in b:
        print("   ba48 %s  %4d flows  %.1f Mbps (paper axis %s)" % (s["name"], s["n_flows"], s["total_mbps"],
                                                                   s["paper_total_mbps"]))
    atomic_write_json(os.path.join(DATA, "MANIFEST.json"),
                      {"geant23_tms": g, "ba48_tms": b, "credits": [CREDIT_AUTHORS, CREDIT_TOTEM]})
    return 0


if __name__ == "__main__":
    sys.exit(main())
