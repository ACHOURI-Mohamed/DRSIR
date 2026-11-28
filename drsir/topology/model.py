"""Topology definition shared by the sim backend, the Mininet builder and the controller.

Standard library only (imported by the root Mininet process and the Ryu process).

Conventions (identical on both backends, so repositories are comparable):
  * switch i has datapath id i and exactly one host h<i> (IP 10.0.0.i, MAC 00:00:00:00:00:<i>)
  * port 1 of every switch connects its host
  * the inter-switch ports follow the neighbour ids in ascending order: 2, 3, ...
  * every link is full duplex with the same capacity in each direction
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

HOST_PORT = 1
Link = Tuple[int, int]


def norm_link(u: int, v: int) -> Link:
    return (u, v) if u < v else (v, u)


class Topology:
    def __init__(self, name: str, nodes: Iterable[int], links: Iterable[Dict[str, Any]],
                 description: str = "", source: str = ""):
        self.name = name
        self.description = description
        self.source = source
        self.nodes: List[int] = sorted(int(n) for n in nodes)
        self.capacity: Dict[Link, float] = {}
        self.delay: Dict[Link, float] = {}
        for link in links:
            key = norm_link(int(link["u"]), int(link["v"]))
            if key[0] == key[1]:
                raise ValueError("self loop on node %d" % key[0])
            if key in self.capacity:
                raise ValueError("duplicate link %s" % (key,))
            self.capacity[key] = float(link["capacity_mbps"])
            self.delay[key] = float(link.get("delay_ms", 0.0))
        self.adj: Dict[int, List[int]] = {n: [] for n in self.nodes}
        for u, v in self.capacity:
            if u not in self.adj or v not in self.adj:
                raise ValueError("link (%d,%d) uses an unknown node" % (u, v))
            self.adj[u].append(v)
            self.adj[v].append(u)
        for n in self.adj:
            self.adj[n].sort()
        # port numbering: host on 1, neighbours in ascending id order from 2
        self._port: Dict[Tuple[int, int], int] = {}
        self._peer: Dict[Tuple[int, int], int] = {}
        for n, neigh in self.adj.items():
            for i, m in enumerate(neigh):
                self._port[(n, m)] = i + 2
                self._peer[(n, i + 2)] = m

    # ---------------------------------------------------------------- construction
    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Topology":
        return cls(d["name"], d["nodes"], d["links"], d.get("description", ""), d.get("source", ""))

    @classmethod
    def load(cls, path: str) -> "Topology":
        with open(path, "r", encoding="utf-8") as fh:
            if path.endswith(".json"):
                return cls.from_dict(json.load(fh))
            import yaml  # type: ignore

            return cls.from_dict(yaml.safe_load(fh))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "source": self.source,
            "nodes": self.nodes,
            "links": [
                {"u": u, "v": v, "capacity_mbps": self.capacity[(u, v)], "delay_ms": self.delay[(u, v)]}
                for (u, v) in sorted(self.capacity)
            ],
        }

    # ---------------------------------------------------------------- queries
    @property
    def n(self) -> int:
        return len(self.nodes)

    def links(self) -> List[Link]:
        return sorted(self.capacity)

    def port(self, u: int, v: int) -> int:
        """Port of switch u that faces neighbour v."""
        return self._port[(u, v)]

    def peer(self, u: int, port: int) -> Optional[int]:
        return self._peer.get((u, port))

    def link_capacity(self, u: int, v: int) -> float:
        return self.capacity[norm_link(u, v)]

    def link_delay(self, u: int, v: int) -> float:
        return self.delay[norm_link(u, v)]

    def link_tuples(self, down: Optional[Set[Link]] = None) -> List[Tuple[int, int, int, int]]:
        """Directed tuples (switch, port, neighbour, neighbour_port), as in the report E.1.1."""
        down = down or set()
        out = []
        for u, v in self.links():
            if (u, v) in down:
                continue
            out.append((u, self.port(u, v), v, self.port(v, u)))
            out.append((v, self.port(v, u), u, self.port(u, v)))
        return out

    def pairs(self) -> List[Tuple[int, int]]:
        """Ordered source-destination pairs, |S| = N(N-1), in itertools.permutations order."""
        return [(s, d) for s in self.nodes for d in self.nodes if s != d]

    def scaled(self, factor: float) -> "Topology":
        """Copy with every capacity multiplied by factor (traffic.scale)."""
        d = self.to_dict()
        for link in d["links"]:
            link["capacity_mbps"] = link["capacity_mbps"] * factor
        return Topology.from_dict(d)

    @staticmethod
    def host_ip(node: int) -> str:
        if not 1 <= node <= 254:
            raise ValueError("host numbering supports 1..254")
        return "10.0.0.%d" % node

    @staticmethod
    def host_mac(node: int) -> str:
        return "00:00:00:00:00:%02x" % node

    @staticmethod
    def node_of_ip(ip: str) -> int:
        return int(ip.rsplit(".", 1)[1])


def find_topology_file(name: str, repo_root: str) -> str:
    """Our own topologies live in config/topologies, generated ones in data/topologies."""
    for directory in ("config/topologies", "data/topologies"):
        for ext in (".yaml", ".json"):
            path = os.path.join(repo_root, directory, name + ext)
            if os.path.exists(path):
                return path
    hint = " (run scripts/fetch_data.sh first)" if name in ("geant23", "ba48") else ""
    raise FileNotFoundError("topology %r not found%s" % (name, hint))


def load_topology(name: str, repo_root: str) -> Topology:
    return Topology.load(find_topology_file(name, repo_root))


def bfs_path(topo: Topology, src: int, dst: int, down: Optional[Set[Link]] = None) -> Optional[List[int]]:
    """Hop-count shortest path, deterministic (neighbours visited in ascending id order).

    Standard library only: used for bootstrap routes inside the Ryu process.
    """
    down = down or set()
    if src == dst:
        return [src]
    parent = {src: src}
    frontier = [src]
    while frontier:
        nxt = []
        for u in frontier:
            for v in topo.adj[u]:
                if v in parent or norm_link(u, v) in down:
                    continue
                parent[v] = u
                if v == dst:
                    path = [v]
                    while path[-1] != src:
                        path.append(parent[path[-1]])
                    return path[::-1]
                nxt.append(v)
        frontier = nxt
    return None


def bootstrap_routes(topo: Topology, down: Optional[Set[Link]] = None) -> Dict[Tuple[int, int], List[int]]:
    routes = {}
    for s, d in topo.pairs():
        p = bfs_path(topo, s, d, down)
        if p:
            routes[(s, d)] = p
    return routes
