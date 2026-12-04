# syntax=docker/dockerfile:1
# DRSIR images, two targets sharing the same data/ stage (see DEPLOIEMENT.md):
#
#   app      drsir-app: simulator + knowledge process + dashboard. Works on Linux, Windows, macOS.
#   mininet  drsir-mininet: full emulation (Mininet + Open vSwitch + Ryu). Linux host only, privileged.
#
#     docker compose --profile sim up --build
#     docker compose --profile mininet up --build
#
# Build locally only. The `data` stage downloads the authors' repositories and the TOTEM traffic
# matrices (no licence for redistribution); only the converted data/ reaches the final images.
# Never push these images to a public registry.
ARG PYTHON_IMAGE=python:3.12-slim
ARG UBUNTU_IMAGE=ubuntu:24.04
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.9

FROM ${UV_IMAGE} AS uv

# ---------------------------------------------------------------- data/ (third-party, converted)
FROM ${PYTHON_IMAGE} AS data
RUN apt-get update && apt-get install -y --no-install-recommends git curl ca-certificates bzip2 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
# only what scripts/fetch_data.sh needs (standard library), so code changes keep this layer cached
COPY scripts/fetch_data.sh scripts/
COPY drsir/__init__.py drsir/config.py drsir/data_prep.py drsir/
COPY drsir/repositories/ drsir/repositories/
RUN bash scripts/fetch_data.sh && rm -rf third_party

# ---------------------------------------------------------------- Python 3.12 environment (CPU torch)
FROM ${PYTHON_IMAGE} AS venv
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
COPY pyproject.toml uv.lock ./
# --frozen: exactly uv.lock (torch from the pytorch-cpu index, no CUDA); no test dependencies
RUN uv sync --frozen --no-dev --no-install-project

# ================================================================ target: app
FROM ${PYTHON_IMAGE} AS app
RUN useradd --create-home --uid 10001 drsir
WORKDIR /app
COPY --from=venv /app/.venv /app/.venv
COPY --from=data /src/data /app/data
COPY config/ config/
COPY drsir/ drsir/
COPY deploy/results/ deploy/results/
COPY docker/entrypoint-app.sh docker/
RUN mkdir runs && chown drsir:drsir runs
USER drsir
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    DRSIR_RESULTS_DIR=/app/deploy/results TOPO=geant23 ALGO=drsir TM=TM-11
EXPOSE 8050
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8050/api/state', timeout=4)"
ENTRYPOINT ["bash", "/app/docker/entrypoint-app.sh"]

# ================================================================ target: mininet
# Same layout as the native install (scripts/install_system.sh + scripts/install_user.sh):
#   system python3 + apt Mininet  -> data-plane daemon (root)
#   .venv-ryu  Python 3.9 + Ryu 4.34 + eventlet 0.30.2 (versions pinned to the measurement machine)
#   .venv      Python 3.12 + project (uv.lock, CPU torch)
FROM ${UBUNTU_IMAGE} AS mininet
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      mininet openvswitch-switch iproute2 net-tools ethtool iperf3 iputils-ping procps kmod \
      python3 python3-yaml ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    UV_PROJECT_ENVIRONMENT=/app/.venv UV_NO_CACHE=1
WORKDIR /app
COPY docker/ryu-constraints.txt docker/
# Ryu 4.34 ships as an sdist whose setup.py imports setuptools.command.easy_install (removed in
# setuptools >= 68): old setuptools first, then build without isolation (as install_user.sh does)
RUN uv python install 3.9 3.12 \
    && uv venv --python 3.9 --seed .venv-ryu \
    && uv pip install --python .venv-ryu/bin/python -c docker/ryu-constraints.txt "setuptools<68" wheel pbr \
    && uv pip install --python .venv-ryu/bin/python -c docker/ryu-constraints.txt --no-build-isolation \
         "ryu==4.34" "eventlet==0.30.2" \
    && .venv-ryu/bin/python -c "from eventlet.wsgi import ALREADY_HANDLED; import ryu; from ryu.ofproto import ofproto_v1_3; print('ryu', ryu.version)"
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --python 3.12
COPY --from=data /src/data /app/data
COPY config/ config/
COPY drsir/ drsir/
COPY deploy/results/ deploy/results/
COPY docker/entrypoint-mininet.sh docker/datapath_check.py docker/
RUN mkdir runs
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DRSIR_RESULTS_DIR=/app/deploy/results \
    TOPO=geant23 ALGO=drsir TM=TM-11 OVS_DATAPATH=kernel
EXPOSE 8050
HEALTHCHECK --interval=15s --timeout=5s --start-period=120s --retries=3 \
    CMD /app/.venv/bin/python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8050/api/state', timeout=4)"
ENTRYPOINT ["bash", "/app/docker/entrypoint-mininet.sh"]
