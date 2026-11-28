"""Client for the data-plane daemon API (127.0.0.1:8051, token in runs/.dataplane/token)."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

from drsir.config import REPO_ROOT

TOKEN_PATH = os.path.join(REPO_ROOT, "runs", ".dataplane", "token")


class DataPlaneError(RuntimeError):
    pass


class DataPlaneClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 8051, token_path: str = TOKEN_PATH):
        self.base = "http://%s:%d" % (host, port)
        self.token_path = token_path

    def _token(self) -> str:
        try:
            with open(self.token_path) as fh:
                return fh.read().strip()
        except OSError as exc:
            raise DataPlaneError("data-plane daemon not started? (no token at %s): run "
                                 "`sudo bash scripts/dataplane.sh`" % self.token_path) from exc

    def call(self, path: str, body: Optional[Dict[str, Any]] = None, timeout: float = 600.0) -> Dict[str, Any]:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method="GET" if body is None else "POST",
                                     headers={"X-DRSIR-Token": self._token(), "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            raise DataPlaneError("%s %s: %s" % (path, exc.code, exc.read().decode(errors="replace"))) from exc
        except urllib.error.URLError as exc:
            raise DataPlaneError("data-plane daemon unreachable at %s (%s)" % (self.base, exc.reason)) from exc

    def available(self) -> bool:
        try:
            self.call("/status", timeout=2)
            return True
        except DataPlaneError:
            return False

    def status(self) -> Dict[str, Any]:
        return self.call("/status")

    def net_start(self, topology: str, scale: float, run_dir: str, queue_pkts: Optional[int] = None) -> Dict[str, Any]:
        body: Dict[str, Any] = {"topology": topology, "scale": scale, "run_dir": run_dir}
        if queue_pkts:
            body["queue_pkts"] = queue_pkts
        return self.call("/net/start", body)

    def net_stop(self) -> Dict[str, Any]:
        return self.call("/net/stop", {})

    def link(self, u: int, v: int, up: bool) -> Dict[str, Any]:
        return self.call("/link", {"u": u, "v": v, "up": up})

    def traffic_start(self, **body: Any) -> Dict[str, Any]:
        return self.call("/traffic/start", body)

    def traffic_stop(self) -> Dict[str, Any]:
        return self.call("/traffic/stop", {})

    def pingall(self) -> Dict[str, Any]:
        return self.call("/check/pingall", {})

    def ping(self, src: int, dst: int, count: int = 5) -> Dict[str, Any]:
        return self.call("/check/ping", {"src": src, "dst": dst, "count": count})

    def dumpflows(self, switch: int) -> str:
        return self.call("/check/dumpflows", {"switch": switch})["output"]


def backend_client(cfg) -> DataPlaneClient:
    """Client for the running backend: Mininet daemon (8051) or sim daemon (8052)."""
    if cfg.get("backend") == "sim":
        return DataPlaneClient(port=int(cfg.get("sim_api", {}).get("port", 8052)),
                               token_path=os.path.join(REPO_ROOT, "runs", ".simnet", "token"))
    return DataPlaneClient(port=int(cfg["dataplane_api"]["port"]))
