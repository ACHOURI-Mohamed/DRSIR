#!/usr/bin/env bash
# DRSIR - unprivileged install (Phase 0 deliverable). Run WITHOUT sudo:
#
#     bash scripts/install_user.sh
#
# Creates two isolated environments with uv, never touching the system Python:
#   .venv-ryu  Python 3.9 + ryu 4.34 + eventlet 0.30.2   (controller process)
#   .venv      Python 3.12 + project deps                (knowledge, dashboard,
#                                                         simulator, tests)
# The data-plane process uses the system python3 + apt Mininet (stdlib only).
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ $EUID -eq 0 ]]; then
  echo "Do not run this script as root." >&2
  exit 1
fi
command -v uv >/dev/null || { echo "uv not found (expected in ~/.local/bin)"; exit 1; }

echo "== [1/3] Controller env: Python 3.9 + Ryu"
uv python install 3.9
uv venv --python 3.9 --seed .venv-ryu
RYU_PY=.venv-ryu/bin/python
# Ryu 4.34 ships as an sdist whose setup.py imports setuptools.command.easy_install,
# removed in setuptools >= 68. Pre-install an old setuptools and build without
# isolation so pip does not pull a recent one into the build env.
uv pip install --python "$RYU_PY" "setuptools<68" wheel "pbr"
uv pip install --python "$RYU_PY" --no-build-isolation \
  "ryu==4.34" "eventlet==0.30.2"
# Smoke test: imports that break on bad eventlet/Ryu combos.
"$RYU_PY" - <<'EOF'
import eventlet
from eventlet.wsgi import ALREADY_HANDLED  # removed in eventlet >= 0.31
import ryu
from ryu.base import app_manager
from ryu.ofproto import ofproto_v1_3, ofproto_v1_3_parser
from ryu.lib.packet import lldp, ethernet
print("eventlet", eventlet.__version__, "| ryu", ryu.version)
EOF
.venv-ryu/bin/ryu-manager --version

echo "== [2/3] Main env: Python 3.12 + project deps"
if [[ -f pyproject.toml ]]; then
  uv python install 3.12
  uv sync
  uv run python -c "import torch, numpy, networkx, fastapi; print('torch', torch.__version__, '| numpy', numpy.__version__)"
else
  echo "pyproject.toml not present yet (created in Phase 1) - skipping main env."
fi

echo "== [3/3] done"
