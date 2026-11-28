"""Configuration loading.

Shared by every process, so standard library only (PyYAML is optional: the root
Mininet process and the Ryu process read the resolved JSON written by the
launcher instead of the YAML files).
"""
from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Iterable, Optional

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG = os.path.join(REPO_ROOT, "config", "default.yaml")


def _load_file(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()
    if path.endswith(".json"):
        return json.loads(text)
    try:
        import yaml  # type: ignore
    except ImportError as exc:  # pragma: no cover - only hit in a stripped env
        raise RuntimeError(
            "PyYAML is required to read %s; pass the resolved JSON config instead" % path
        ) from exc
    return yaml.safe_load(text) or {}


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Return base updated recursively with override (neither is modified)."""
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def parse_override(item: str) -> Dict[str, Any]:
    """Turn 'dqn.gamma=0.5' into {'dqn': {'gamma': 0.5}} (value parsed as JSON when possible)."""
    if "=" not in item:
        raise ValueError("override must look like section.key=value, got %r" % item)
    dotted, raw = item.split("=", 1)
    try:
        value: Any = json.loads(raw)
    except ValueError:
        value = raw
    node: Dict[str, Any] = {}
    cursor = node
    keys = dotted.strip().split(".")
    for key in keys[:-1]:
        cursor[key] = {}
        cursor = cursor[key]
    cursor[keys[-1]] = value
    return node


def load_config(
    files: Optional[Iterable[str]] = None,
    overrides: Optional[Iterable[str]] = None,
    base: Optional[str] = DEFAULT_CONFIG,
) -> Dict[str, Any]:
    """Load default.yaml, then each extra file, then dotted overrides, in order."""
    cfg: Dict[str, Any] = _load_file(base) if base else {}
    for path in files or []:
        cfg = deep_merge(cfg, _load_file(path))
    for item in overrides or []:
        cfg = deep_merge(cfg, parse_override(item))
    resolve_scale(cfg)
    return cfg


AUTO_SCALE = {"ba48": 0.1}


def resolve_scale(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """traffic.scale 'auto' -> number for the configured topology (kept in traffic.scale_mode)."""
    tr = cfg.get("traffic", {})
    if tr.get("scale") == "auto" or tr.get("scale_mode") == "auto":
        tr["scale_mode"] = "auto"
        tr["scale"] = AUTO_SCALE.get(cfg.get("topology"), 1.0)
    return cfg


def save_resolved(cfg: Dict[str, Any], path: str) -> None:
    from drsir.repositories.store import atomic_write_json

    atomic_write_json(path, cfg)


def resolve_path(cfg: Dict[str, Any], key: str) -> str:
    """Absolute path for cfg['paths'][key] (relative paths are relative to the repo root)."""
    value = cfg["paths"][key]
    return value if os.path.isabs(value) else os.path.join(REPO_ROOT, value)


def episodes_for(cfg_section: Dict[str, Any], n_nodes: int, small: int, large: int) -> int:
    """Resolve 'auto' episode counts using the authors' operational values."""
    value = cfg_section.get("episodes", "auto")
    if value == "auto":
        return small if n_nodes <= 32 else large
    return int(value)
