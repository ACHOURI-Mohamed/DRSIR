# syntax=docker/dockerfile:1
# DRSIR - image drsir-app: simulator + knowledge process + dashboard (works on Linux, Windows, macOS).
#
#     docker compose --profile sim up --build          (see DEPLOIEMENT.md)
#
# Build locally only. The `data` stage downloads the authors' repositories and the TOTEM traffic
# matrices (no licence for redistribution) and only the converted data/ reaches the final image:
# never push this image to a public registry.
ARG PYTHON_IMAGE=python:3.12-slim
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

# ---------------------------------------------------------------- runtime
FROM ${PYTHON_IMAGE}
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
