"""Dashboard API on a simulated run (no root, no network services needed)."""
import os

import pytest
from fastapi.testclient import TestClient

from drsir.config import REPO_ROOT, load_config, save_resolved
from drsir.knowledge.service import KnowledgeService
from drsir.repositories.store import Repositories, TimeSeriesStore
from drsir.topology.model import load_topology
from drsir.topology.sim_backend import SimControlPlane
from drsir.topology.traffic import uniform_demands


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    run = str(tmp_path_factory.mktemp("run"))
    cfg = load_config(overrides=["backend=sim", "topology=debug8", "algorithm=drsir"])
    cfg["run"] = {"dir": run, "label": "SIMULATED"}
    save_resolved(cfg, os.path.join(run, "config.resolved.json"))
    repos = Repositories(os.path.join(run, "repos"))
    ts = TimeSeriesStore(repos.path("timeseries.sqlite"))
    topo = load_topology("debug8", REPO_ROOT)
    cp, ks = SimControlPlane(cfg, topo, repos), KnowledgeService(cfg, repos, ts)
    cp.bootstrap()
    for _ in range(3):
        s = ks.handle(cp.monitor_cycle(uniform_demands(topo.nodes, 0.5)))
        cp.poll_routes()
        ts.add_cycle(s)
    os.environ["DRSIR_RUN_DIR"] = run
    from drsir.dashboard.app import app

    yield TestClient(app)
    os.environ.pop("DRSIR_RUN_DIR", None)


def test_state_and_snapshot(client):
    st = client.get("/api/state").json()
    assert st["backend"] == "sim" and st["topology"] == "debug8" and len(st["links"]) == 12
    snap = client.get("/api/snapshot").json()
    assert snap["cycle_id"] == 3 and len(snap["links"]) == 24 and snap["last_cycle"]["algorithm"] == "drsir"


def test_pair_has_candidates_with_q_values(client):
    p = client.get("/api/pair", params={"src": 1, "dst": 5}).json()
    assert p["installed"][0] == 1 and p["installed"][-1] == 5
    assert p["shortest"] == [1, 5] and p["q_available"]
    assert all(c["cost"] is not None and c["q"] is not None for c in p["candidates"])
    assert client.get("/api/pair", params={"src": 1, "dst": 1}).status_code == 400


def test_timeseries_training_events(client):
    assert len(client.get("/api/timeseries").json()["cycles"]) == 3
    tr = client.get("/api/training").json()
    assert tr["algorithm"] == "drsir" and len(tr["episodes"]) == 40
    kinds = [e["kind"] for e in client.get("/api/events").json()]
    assert "bootstrap" in kinds


def test_controls_validate_inputs(client):
    assert client.post("/api/algorithm", json={"algorithm": "rm -rf"}).status_code == 400
    assert client.post("/api/algorithm", json={"algorithm": "rsir"}).json()["ok"]
    assert client.get("/api/state").json()["algorithm"] == "rsir"
    assert client.post("/api/link", json={"u": 1, "v": 3, "up": False}).status_code == 400   # no such link
    assert client.post("/api/link", json={"u": "1", "v": 2, "up": False}).status_code == 400
    assert client.post("/api/traffic/start", json={"tm": "../../etc/passwd"}).status_code == 400
    assert client.get("/api/campaign/..%2F..%2Fetc").status_code in (400, 404)


def test_index_and_vendored_assets(client):
    assert "DRSIR" in client.get("/").text
    for f in ("cytoscape-3.30.2.min.js", "uPlot-1.6.31.iife.min.js", "uPlot-1.6.31.min.css"):
        assert client.get("/static/vendor/" + f).status_code == 200
