"""DRSIR dashboard backend (FastAPI). Local only: 127.0.0.1:8050 (dashboard.host / dashboard.port).

    uv run python -m drsir.dashboard.app                 # follows the running stack (runs/.stack.json)
    DRSIR_RUN_DIR=runs/<run> uv run python -m drsir.dashboard.app   # or a given run directory

Reads the repositories of the active run, pushes a notification over Server-Sent Events
(/api/stream) whenever they change, and forwards a fixed set of validated controls to the
backend's control API (link fail/restore, traffic start/stop) or to the knowledge process
(algorithm switch, via repos/control.json).
"""
from __future__ import annotations

import asyncio
import csv
import glob
import json
import os
import re
import sqlite3
import time
from typing import Any, Dict, List, Optional

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from drsir.config import REPO_ROOT
from drsir.knowledge.service import ALGORITHMS
from drsir.repositories.store import atomic_write_json, read_json, read_jsonl, split_pair
from drsir.topology.dp_client import DataPlaneError, backend_client
from drsir.topology.model import load_topology, norm_link
from drsir.topology.traffic import list_matrices, resolve_tm_scale

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
STACK = os.path.join(REPO_ROOT, "runs", ".stack.json")
RUNS_DIR = os.path.join(REPO_ROOT, "runs")
EXPORTED_RESULTS = os.path.join(REPO_ROOT, "deploy", "results")
PAPER_REACTION = {"geant23": {"t_chad": 1.0, "t_lear": 5.3, "t_inst": 1.6, "total": 7.9},
                  "ba48": {"t_chad": 1.0, "t_lear": 7.2, "t_inst": 1.6, "total": 9.8}}

app = FastAPI(title="DRSIR dashboard", docs_url=None, redoc_url=None)


# ----------------------------------------------------------------------------- run context
def run_dir() -> Optional[str]:
    forced = os.environ.get("DRSIR_RUN_DIR")
    if forced:
        return os.path.abspath(forced)
    st = read_json(STACK)
    return st.get("run_dir") if st else None


def ctx() -> Dict[str, Any]:
    d = run_dir()
    if not d or not os.path.isdir(d):
        raise HTTPException(503, "aucune exécution active")
    cfg = read_json(os.path.join(d, "config.resolved.json")) or {}
    return {"dir": d, "repos": os.path.join(d, "repos"), "cfg": cfg}


def repo(c: Dict[str, Any], name: str, default: Any = None) -> Any:
    return read_json(os.path.join(c["repos"], name), default)


def db_rows(c: Dict[str, Any], sql: str, args: tuple = ()) -> List[Dict[str, Any]]:
    path = os.path.join(c["repos"], "timeseries.sqlite")
    if not os.path.exists(path):
        return []
    con = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=5)
    try:
        cur = con.execute(sql, args)
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    except sqlite3.Error:
        return []
    finally:
        con.close()


def events(c: Dict[str, Any], limit: int = 200) -> List[Dict[str, Any]]:
    evs = read_jsonl(os.path.join(c["repos"], "events.jsonl")) + \
        read_jsonl(os.path.join(c["repos"], "dataplane_events.jsonl"))
    evs.sort(key=lambda e: e.get("t", 0))
    return evs[-limit:]


# ----------------------------------------------------------------------------- read API
@app.get("/api/state")
def state() -> Dict[str, Any]:
    c = ctx()
    cfg = c["cfg"]
    topo = load_topology(cfg["topology"], REPO_ROOT).scaled(float(cfg["traffic"]["scale"]))
    ctl = repo(c, "control.json") or {}
    try:
        dp = backend_client(cfg).status()
    except DataPlaneError as exc:
        dp = {"error": str(exc)}
    return {"run_dir": c["dir"], "backend": cfg.get("backend"), "label": cfg.get("run", {}).get("label"),
            "topology": cfg["topology"], "algorithm": ctl.get("algorithm", cfg.get("algorithm")),
            "algorithms": list(ALGORITHMS), "t_mon": cfg["monitoring"]["t_mon"], "scale": cfg["traffic"]["scale"],
            "matrices": list_matrices(REPO_ROOT, cfg["topology"]),
            "nodes": topo.nodes,
            "links": [{"u": u, "v": v, "capacity_mbps": topo.capacity[(u, v)]} for u, v in topo.links()],
            "dataplane": dp, "paper_reaction": PAPER_REACTION.get(cfg["topology"])}


@app.get("/api/snapshot")
def snapshot() -> Dict[str, Any]:
    c = ctx()
    nd = repo(c, "network_data.json") or {}
    ps = repo(c, "path_state.json") or {}
    rp = repo(c, "routing_paths.json") or {}
    inst = repo(c, "install_status.json") or {}
    links = {}
    for key, m in (ps.get("links") or {}).items():
        u, v = split_pair(key)
        links[key] = {"u": u, "v": v, **{k: m[k] for k in ("capacity_mbps", "bwu_mbps", "bwa_mbps", "loss", "delay_ms")}}
    down = [list(x) for x in (nd.get("topology") or {}).get("down", [])]
    last = db_rows(c, "SELECT * FROM cycles ORDER BY t DESC LIMIT 1")
    t_mon = float(c["cfg"]["monitoring"]["t_mon"])
    t_next = None
    if nd.get("t_wall") and nd.get("trigger", "periodic") == "periodic":
        t_next = max(0.0, nd["t_wall"] + t_mon - time.time())
    return {"seq": nd.get("seq"), "cycle_id": nd.get("cycle_id"), "t_wall": nd.get("t_wall"), "t_next": t_next,
            "links": links, "down": down, "routing": {"seq": rp.get("seq"), "algorithm": rp.get("algorithm"),
                                                      "n_changed": rp.get("n_changed"), "timings": rp.get("timings")},
            "install": inst, "last_cycle": last[0] if last else None, "clamps": ps.get("clamps")}


@app.get("/api/pair")
def pair(src: int, dst: int) -> Dict[str, Any]:
    c = ctx()
    if src == dst or not (1 <= src <= 254 and 1 <= dst <= 254):
        raise HTTPException(400, "paire invalide")
    key = "%d-%d" % (src, dst)
    ps = repo(c, "path_state.json") or {}
    entry = (ps.get("pairs") or {}).get(key)
    rp = repo(c, "routing_paths.json") or {}
    qv = (repo(c, "q_values.json") or {})
    q = (qv.get("q_values") or {}).get(key) if qv.get("algorithm") == rp.get("algorithm") else None
    cands = []
    if entry:
        for i, path in enumerate(entry["paths"]):
            cands.append({"index": i, "path": path, "hops": len(path) - 1, "bwa_mbps": entry["bwa"][i],
                          "delay_ms": entry["delay"][i], "loss": entry["loss"][i],
                          "cost": q["cost"][i] if q else None, "q": q["q"][i] if q else None})
    shortest = min((x["path"] for x in cands), key=len) if cands else None
    return {"pair": key, "installed": (rp.get("paths") or {}).get(key), "shortest": shortest,
            "candidates": cands, "algorithm": rp.get("algorithm"), "q_available": q is not None}


@app.get("/api/timeseries")
def timeseries(limit: int = 360) -> Dict[str, Any]:
    c = ctx()
    limit = max(10, min(int(limit), 5000))
    rows = db_rows(c, "SELECT cycle_id, t, algorithm, trigger, mean_delay_ms, mean_loss, mean_throughput_mbps, "
                      "mean_stretch, t_lear, t_inst, n_changed FROM cycles ORDER BY t DESC LIMIT ?", (limit,))
    rows.reverse()
    marks = [{"t": e["t"], "kind": e["kind"], "text": _event_text(e)} for e in events(c, 500)
             if e["kind"] in ("link_down", "link_up", "algorithm_switch", "traffic_start", "traffic_stop")]
    return {"cycles": rows, "marks": marks}


@app.get("/api/training")
def training() -> Dict[str, Any]:
    c = ctx()
    last = db_rows(c, "SELECT cycle_id, t, algorithm FROM training ORDER BY t DESC LIMIT 1")
    if not last:
        return {"episodes": []}
    rows = db_rows(c, "SELECT episode, reward, epsilon, loss, duration_s FROM training WHERE t = ? ORDER BY episode",
                   (last[0]["t"],))
    return {"algorithm": last[0]["algorithm"], "cycle_id": last[0]["cycle_id"], "t": last[0]["t"], "episodes": rows,
            "duration_s": sum(r["duration_s"] or 0 for r in rows)}


def _event_text(e: Dict[str, Any]) -> str:
    k = e.get("kind")
    if k in ("link_down", "link_up"):
        return "Lien %s-%s %s" % (e.get("u"), e.get("v"), "en panne" if k == "link_down" else "rétabli")
    if k in ("link_down_detected", "link_up_detected"):
        return "Changement détecté (s%s port %s)" % (e.get("dpid"), e.get("port", "?"))
    if k == "routes_installed":
        return "Routes installées : %s paires modifiées en %.0f ms" % (e.get("n_changed"), 1000 * (e.get("t_inst") or 0))
    if k == "bootstrap":
        return "Routes initiales (plus court chemin) : %s paires" % e.get("n_routes")
    if k == "traffic_start":
        return "Trafic démarré : %s (%.1f Mbit/s)" % (e.get("tm"), e.get("total_mbps") or 0)
    if k == "traffic_stop":
        return "Trafic arrêté"
    if k == "algorithm_switch":
        return "Algorithme : %s" % e.get("algorithm")
    if k == "reaction":
        return "Réaction : détection %.3f s + apprentissage %.3f s + installation %.3f s" % (
            e.get("t_chad") or 0, e.get("t_lear") or 0, e.get("t_inst") or 0)
    if k == "error":
        return "Erreur : %s" % e.get("message")
    if k in ("net_start", "net_stop"):
        return "Réseau Mininet %s" % ("démarré" if k == "net_start" else "arrêté")
    return k


@app.get("/api/events")
def get_events(limit: int = 100) -> List[Dict[str, Any]]:
    c = ctx()
    out = []
    for e in events(c, max(1, min(int(limit), 1000))):
        out.append({"t": e["t"], "kind": e["kind"], "text": _event_text(e)})
    return out[::-1]


@app.get("/api/reactions")
def reactions() -> Dict[str, Any]:
    c = ctx()
    rs = read_jsonl(os.path.join(c["repos"], "reactions.jsonl"))
    return {"reactions": rs[-20:][::-1], "paper": PAPER_REACTION.get(c["cfg"].get("topology"))}


# ----------------------------------------------------------------------------- controls
@app.post("/api/link")
def link(body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    c = ctx()
    u, v, up = body.get("u"), body.get("v"), body.get("up")
    if not (isinstance(u, int) and isinstance(v, int) and isinstance(up, bool)):
        raise HTTPException(400, "u, v (entiers) et up (booléen) requis")
    topo = load_topology(c["cfg"]["topology"], REPO_ROOT)
    if norm_link(u, v) not in topo.capacity:
        raise HTTPException(400, "lien inexistant")
    try:
        return backend_client(c["cfg"]).link(u, v, up)
    except DataPlaneError as exc:
        raise HTTPException(502, str(exc))


@app.post("/api/traffic/start")
def traffic_start(body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    c = ctx()
    tm = str(body.get("tm", ""))
    if tm not in list_matrices(REPO_ROOT, c["cfg"]["topology"]) and not re.fullmatch(r"uniform:[0-9]+(\.[0-9]+)?", tm):
        raise HTTPException(400, "matrice inconnue")
    cfg = c["cfg"]
    try:
        return backend_client(cfg).traffic_start(tm=tm, tm_scale=resolve_tm_scale(cfg, cfg["topology"]),
                                                  scale=float(cfg["traffic"]["scale"]))
    except DataPlaneError as exc:
        raise HTTPException(502, str(exc))


@app.post("/api/traffic/stop")
def traffic_stop() -> Dict[str, Any]:
    c = ctx()
    try:
        return backend_client(c["cfg"]).traffic_stop()
    except DataPlaneError as exc:
        raise HTTPException(502, str(exc))


@app.post("/api/algorithm")
def algorithm(body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    c = ctx()
    algo = body.get("algorithm")
    if algo not in ALGORITHMS:
        raise HTTPException(400, "algorithme inconnu")
    path = os.path.join(c["repos"], "control.json")
    ctl = read_json(path) or {"seq": 0}
    atomic_write_json(path, {"seq": int(ctl.get("seq", 0)) + 1, "algorithm": algo, "t": time.time()})
    return {"ok": True, "algorithm": algo}


# ----------------------------------------------------------------------------- campaigns
def campaign_dirs() -> Dict[str, Dict[str, Any]]:
    """Campaign directories holding a results.csv: runs/campaign-* when there is any (this machine),
    otherwise the exported copies (DRSIR_RESULTS_DIR, default deploy/results, see scripts/export_results.sh)
    dated by their index.json because a git checkout does not keep directory times."""
    found = {}
    for d in sorted(glob.glob(os.path.join(RUNS_DIR, "campaign-*"))):
        if os.path.exists(os.path.join(d, "results.csv")):
            found[os.path.basename(d)] = {"dir": d, "mtime": os.path.getmtime(d)}
    if found:
        return found
    root = os.environ.get("DRSIR_RESULTS_DIR") or EXPORTED_RESULTS
    index = (read_json(os.path.join(root, "index.json")) or {}).get("mtime", {})
    for d in sorted(glob.glob(os.path.join(root, "campaign-*"))):
        name = os.path.basename(d)
        if os.path.exists(os.path.join(d, "results.csv")):
            found[name] = {"dir": d, "mtime": float(index.get(name, os.path.getmtime(d)))}
    return found


@app.get("/api/campaigns")
def campaigns() -> List[Dict[str, Any]]:
    out = []
    for name, info in campaign_dirs().items():
        meta = read_json(os.path.join(info["dir"], "campaign.json")) or {}
        out.append({"name": name, "label": meta.get("label"),
                    "profile": (meta.get("profile") or {}).get("name"), "mtime": info["mtime"]})
    return sorted(out, key=lambda x: -x["mtime"])


@app.get("/api/campaign/{name}")
def campaign(name: str) -> Dict[str, Any]:
    if not re.fullmatch(r"campaign-[A-Za-z0-9_-]+", name):
        raise HTTPException(400, "nom invalide")
    info = campaign_dirs().get(name)
    if info is None:
        raise HTTPException(404, "campagne introuvable")
    d = info["dir"]
    path = os.path.join(d, "results.csv")
    with open(path) as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        for k, v in r.items():
            try:
                r[k] = float(v) if k not in ("backend", "topology", "tm", "algorithm") else v
            except ValueError:
                r[k] = None
    rx = []
    if os.path.exists(os.path.join(d, "reactions.csv")):
        with open(os.path.join(d, "reactions.csv")) as fh:
            rx = list(csv.DictReader(fh))
    meta = read_json(os.path.join(d, "campaign.json")) or {}
    return {"name": name, "label": meta.get("label"), "rows": rows, "reactions": rx}


# ----------------------------------------------------------------------------- push channel
@app.get("/api/stream")
async def stream() -> StreamingResponse:
    async def gen():
        last = None
        while True:
            d = run_dir()
            sig = None
            if d:
                parts = []
                for name in ("network_data.json", "routing_paths.json", "install_status.json", "events.jsonl",
                             "dataplane_events.jsonl", "control.json"):
                    try:
                        parts.append(os.stat(os.path.join(d, "repos", name)).st_mtime_ns)
                    except OSError:
                        parts.append(0)
                sig = (d, tuple(parts))
            if sig != last:
                last = sig
                yield "event: update\ndata: %s\n\n" % json.dumps({"t": time.time(), "run": d})
            else:
                yield ": keep-alive\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/")
def index() -> FileResponse:
    return FileResponse(os.path.join(STATIC, "index.html"))


app.mount("/static", StaticFiles(directory=STATIC), name="static")


def main() -> None:
    import uvicorn

    from drsir.config import load_config

    cfg = load_config()
    # 127.0.0.1 unless the launcher passes another dashboard.host (0.0.0.0 inside a Docker container,
    # whose published port is itself bound to the host's 127.0.0.1)
    host = os.environ.get("DRSIR_DASHBOARD_HOST") or str(cfg["dashboard"]["host"])
    port = int(os.environ.get("DRSIR_DASHBOARD_PORT") or cfg["dashboard"]["port"])
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
