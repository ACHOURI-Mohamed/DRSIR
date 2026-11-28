"""The three DRSIR repositories (report section D) plus an append-only time-series store.

Files on disk, as in the paper. Every write is atomic (temporary file in the same
directory, fsync, then os.replace) because the controller, knowledge and dashboard
processes read them concurrently. Each document carries a monotonically increasing
`seq` so readers can tell whether anything changed without parsing timestamps.

Standard library only, Python 3.9 compatible (imported by the Ryu apps).

Layout of a repository directory:
    network_data.json     Network Data Repository   (Monitoring -> Processing)
    topology.csv          same topology tuples as CSV (switch, port, neighbor, neighbor_port)
    events.jsonl          append-only topology-change / control events
    path_state.json       Path-state Data Repository (Processing -> Routing)
    path_state.csv        flat CSV export of the same
    routing_paths.json    Routing Paths Repository  (Routing -> Installation)
    routing_paths.csv     flat CSV export of the same
    install_status.json   written by the Installation Module after each installation
    timeseries.sqlite     append-only per-cycle metrics for the dashboard and reports
"""
from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import tempfile
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

NETWORK_DATA = "network_data.json"
TOPOLOGY_CSV = "topology.csv"
EVENTS = "events.jsonl"
PATH_STATE = "path_state.json"
PATH_STATE_CSV = "path_state.csv"
ROUTING_PATHS = "routing_paths.json"
ROUTING_PATHS_CSV = "routing_paths.csv"
INSTALL_STATUS = "install_status.json"
TIMESERIES = "timeseries.sqlite"


# ----------------------------------------------------------------------------- atomic I/O
def _atomic_write_bytes(path: str, data: bytes) -> None:
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=directory)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def atomic_write_json(path: str, obj: Any) -> None:
    _atomic_write_bytes(path, json.dumps(obj, indent=1, sort_keys=False).encode("utf-8"))


def atomic_write_csv(path: str, header: Sequence[str], rows: Iterable[Sequence[Any]]) -> None:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    for row in rows:
        writer.writerow(row)
    _atomic_write_bytes(path, buf.getvalue().encode("utf-8"))


def read_json(path: str, default: Any = None) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default


def append_jsonl(path: str, obj: Dict[str, Any]) -> None:
    """Append one JSON line. O_APPEND writes below PIPE_BUF are atomic on Linux."""
    line = (json.dumps(obj, sort_keys=False) + "\n").encode("utf-8")
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(fd, line)
    finally:
        os.close(fd)


def read_jsonl(path: str, since_line: int = 0) -> List[Dict[str, Any]]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except FileNotFoundError:
        return []
    out = []
    for line in lines[since_line:]:
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except ValueError:  # a partially written last line: skip, read next time
                break
    return out


def pair_key(src: int, dst: int) -> str:
    return "%d-%d" % (src, dst)


def split_pair(key: str) -> Tuple[int, int]:
    a, b = key.split("-")
    return int(a), int(b)


# ----------------------------------------------------------------------------- repositories
class Repositories:
    """Read/write helpers for the three repositories of one run directory."""

    def __init__(self, directory: str):
        self.dir = os.path.abspath(directory)
        os.makedirs(self.dir, exist_ok=True)

    def path(self, name: str) -> str:
        return os.path.join(self.dir, name)

    # -- Network Data Repository (Monitoring Module writes, Processing Module reads)
    def write_network_data(self, doc: Dict[str, Any]) -> None:
        """doc keys: seq, cycle_id, t_wall, backend, topology{links:[(s,p,n,np)], hosts, version},
        capacities{"s-n": Mbps}, port_stats{window of samples}, delay{lldp, echo}."""
        doc = dict(doc)
        doc.setdefault("t_written", time.time())
        atomic_write_json(self.path(NETWORK_DATA), doc)
        links = doc.get("topology", {}).get("links", [])
        atomic_write_csv(
            self.path(TOPOLOGY_CSV),
            ["switch", "port", "neighbor", "neighbor_port"],
            [tuple(link[:4]) for link in links],
        )

    def read_network_data(self) -> Optional[Dict[str, Any]]:
        return read_json(self.path(NETWORK_DATA))

    # -- events (topology changes, algorithm switches, traffic starts, errors)
    def log_event(self, kind: str, **fields: Any) -> Dict[str, Any]:
        event = {"t": time.time(), "kind": kind}
        event.update(fields)
        append_jsonl(self.path(EVENTS), event)
        return event

    def read_events(self, since_line: int = 0) -> List[Dict[str, Any]]:
        return read_jsonl(self.path(EVENTS), since_line)

    # -- Path-state Data Repository (Processing writes, Routing reads)
    def write_path_state(self, doc: Dict[str, Any]) -> None:
        """doc keys: seq, cycle_id, k, pairs{"s-d": {paths, bwa, delay, loss}}, links{...}, clamps{...}."""
        doc = dict(doc)
        doc.setdefault("t_written", time.time())
        atomic_write_json(self.path(PATH_STATE), doc)
        rows = []
        for key, entry in doc.get("pairs", {}).items():
            src, dst = split_pair(key)
            for idx, path in enumerate(entry["paths"]):
                rows.append((src, dst, idx, " ".join(str(n) for n in path),
                             entry["bwa"][idx], entry["delay"][idx], entry["loss"][idx]))
        atomic_write_csv(self.path(PATH_STATE_CSV),
                         ["src", "dst", "path_index", "path", "bwa_mbps", "delay_ms", "loss"], rows)

    def read_path_state(self) -> Optional[Dict[str, Any]]:
        return read_json(self.path(PATH_STATE))

    # -- Routing Paths Repository (Routing writes, Installation reads)
    def write_routing_paths(self, doc: Dict[str, Any]) -> None:
        """doc keys: seq, cycle_id, algorithm, paths{"s-d": [s,...,d]}, timings{...}."""
        doc = dict(doc)
        doc.setdefault("t_written", time.time())
        atomic_write_json(self.path(ROUTING_PATHS), doc)
        rows = []
        for key, path in doc.get("paths", {}).items():
            src, dst = split_pair(key)
            rows.append((src, dst, " ".join(str(n) for n in path)))
        atomic_write_csv(self.path(ROUTING_PATHS_CSV), ["src", "dst", "path"], rows)

    def read_routing_paths(self) -> Optional[Dict[str, Any]]:
        return read_json(self.path(ROUTING_PATHS))

    # -- Installation status (Installation writes, knowledge/dashboard read)
    def write_install_status(self, doc: Dict[str, Any]) -> None:
        atomic_write_json(self.path(INSTALL_STATUS), doc)

    def read_install_status(self) -> Optional[Dict[str, Any]]:
        return read_json(self.path(INSTALL_STATUS))


# ----------------------------------------------------------------------------- time series
_SCHEMA = """
CREATE TABLE IF NOT EXISTS cycles (
    cycle_id INTEGER, t REAL, backend TEXT, algorithm TEXT, trigger TEXT,
    mean_delay_ms REAL, mean_loss REAL, mean_throughput_mbps REAL, mean_stretch REAL,
    t_chad REAL, t_lear REAL, t_inst REAL, n_changed INTEGER, extra TEXT
);
CREATE TABLE IF NOT EXISTS links (
    cycle_id INTEGER, t REAL, src INTEGER, dst INTEGER,
    throughput_mbps REAL, bwa_mbps REAL, delay_ms REAL, loss REAL, up INTEGER
);
CREATE TABLE IF NOT EXISTS training (
    cycle_id INTEGER, t REAL, algorithm TEXT, episode INTEGER,
    reward REAL, epsilon REAL, loss REAL, duration_s REAL
);
CREATE INDEX IF NOT EXISTS idx_cycles_t ON cycles(t);
CREATE INDEX IF NOT EXISTS idx_links_cycle ON links(cycle_id);
CREATE INDEX IF NOT EXISTS idx_training_cycle ON training(cycle_id);
"""


class TimeSeriesStore:
    """Append-only SQLite store (WAL mode, safe for one writer + many readers across processes)."""

    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        self.conn = sqlite3.connect(path, timeout=10, isolation_level=None)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(_SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def add_cycle(self, row: Dict[str, Any]) -> None:
        cols = ["cycle_id", "t", "backend", "algorithm", "trigger", "mean_delay_ms", "mean_loss",
                "mean_throughput_mbps", "mean_stretch", "t_chad", "t_lear", "t_inst", "n_changed"]
        extra = {k: v for k, v in row.items() if k not in cols}
        values = [row.get(c) for c in cols] + [json.dumps(extra) if extra else None]
        self.conn.execute(
            "INSERT INTO cycles (%s, extra) VALUES (%s)" % (", ".join(cols), ", ".join("?" * (len(cols) + 1))),
            values,
        )

    def add_links(self, cycle_id: int, t: float, rows: Iterable[Dict[str, Any]]) -> None:
        self.conn.executemany(
            "INSERT INTO links VALUES (?,?,?,?,?,?,?,?,?)",
            [(cycle_id, t, r["src"], r["dst"], r.get("throughput_mbps"), r.get("bwa_mbps"),
              r.get("delay_ms"), r.get("loss"), int(r.get("up", 1))) for r in rows],
        )

    def add_training(self, cycle_id: int, t: float, algorithm: str, rows: Iterable[Dict[str, Any]]) -> None:
        self.conn.executemany(
            "INSERT INTO training VALUES (?,?,?,?,?,?,?,?)",
            [(cycle_id, t, algorithm, r["episode"], r.get("reward"), r.get("epsilon"), r.get("loss"),
              r.get("duration_s")) for r in rows],
        )

    def cycles(self, limit: int = 1000) -> List[Dict[str, Any]]:
        cur = self.conn.execute("SELECT * FROM cycles ORDER BY t DESC LIMIT ?", (limit,))
        names = [d[0] for d in cur.description]
        rows = [dict(zip(names, r)) for r in cur.fetchall()]
        rows.reverse()
        return rows
