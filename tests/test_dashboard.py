"""Dashboard API on a simulated run (no root, no network services needed)."""
import json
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


def _fake_campaign(root, name, value):
    d = os.path.join(root, name)
    os.makedirs(d)
    with open(os.path.join(d, "results.csv"), "w") as fh:
        fh.write("backend,topology,tm,algorithm,mlu\nsim,geant23,TM-11,drsir,%s\n" % value)
    with open(os.path.join(d, "campaign.json"), "w") as fh:
        json.dump({"label": "SIMULATED", "profile": {"name": "quick"}}, fh)
    return d


def test_campaigns_fall_back_to_exported_results(client, tmp_path, monkeypatch):
    import drsir.dashboard.app as dash

    runs, exported = tmp_path / "runs", tmp_path / "exported"
    runs.mkdir()
    exported.mkdir()
    _fake_campaign(str(exported), "campaign-old", 1)
    _fake_campaign(str(exported), "campaign-new", 2)
    with open(exported / "index.json", "w") as fh:   # order comes from index.json, not directory times
        json.dump({"mtime": {"campaign-old": 100.0, "campaign-new": 200.0}}, fh)
    monkeypatch.setattr(dash, "RUNS_DIR", str(runs))
    monkeypatch.setenv("DRSIR_RESULTS_DIR", str(exported))
    assert [c["name"] for c in client.get("/api/campaigns").json()] == ["campaign-new", "campaign-old"]
    assert client.get("/api/campaign/campaign-old").json()["rows"][0]["mlu"] == 1.0
    assert client.get("/api/campaign/campaign-nope").status_code == 404


def test_campaigns_prefer_local_runs(client, tmp_path, monkeypatch):
    import drsir.dashboard.app as dash

    runs, exported = tmp_path / "runs", tmp_path / "exported"
    runs.mkdir()
    exported.mkdir()
    _fake_campaign(str(runs), "campaign-local", 3)
    _fake_campaign(str(exported), "campaign-exported", 4)
    monkeypatch.setattr(dash, "RUNS_DIR", str(runs))
    monkeypatch.setenv("DRSIR_RESULTS_DIR", str(exported))
    assert [c["name"] for c in client.get("/api/campaigns").json()] == ["campaign-local"]
    assert client.get("/api/campaign/campaign-exported").status_code == 404


def test_exported_results_match_docs():
    """deploy/results/ (scripts/export_results.sh) holds the same numbers as docs/results/."""
    import filecmp

    root = os.path.join(REPO_ROOT, "deploy", "results")
    names = sorted(n for n in os.listdir(root) if n.startswith("campaign-"))
    assert "campaign-standard-mininet-v2" in names
    for n in names:
        for f in ("results.csv", "reactions.csv"):
            assert filecmp.cmp(os.path.join(root, n, f), os.path.join(REPO_ROOT, "docs", "results", n, f),
                               shallow=False), (n, f)
