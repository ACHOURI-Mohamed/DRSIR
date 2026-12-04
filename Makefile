# DRSIR - main entry points. `make help` lists them.
SHELL := /bin/bash
UV ?= uv
TOPO ?= geant23
ALGO ?= dijkstra_hops
CYCLES ?= 3

.PHONY: docker-build docker-sim docker-mininet docker-stop demo-ba48 demo-ba48-sim help install-user data test sim-run clean-runs start stop status demo demo-sim dataplane campaign

help:
	@echo "make install-user        # Ryu venv (py3.9) + main venv (py3.12), no root"
	@echo "sudo bash scripts/install_system.sh   # Mininet + Open vSwitch (root, once)"
	@echo "make data                # fetch third-party data and convert into data/"
	@echo "make test                # test suite (no root needed)"
	@echo "make sim-run TOPO=geant23 ALGO=dijkstra_hops CYCLES=3"
	@echo "make start BACKEND=sim|mininet TOPO=geant23 ALGO=drsir TM=TM-11   # whole stack + dashboard"
	@echo "make stop                # stop everything (Mininet cleaned by the data-plane daemon)"
	@echo "make demo                # Mininet, GEANT-23, peak hour TM-11, DRSIR, dashboard"
	@echo "make demo-sim            # same on the simulator (no root needed)"
	@echo "make campaign PROFILE=quick|standard|full BACKEND=sim|mininet"
	@echo "make docker-build        # build the drsir-app and drsir-mininet images (DEPLOIEMENT.md)"
	@echo "make docker-sim          # simulated demo in Docker, dashboard on 127.0.0.1:8050"
	@echo "make docker-mininet      # Mininet emulation in Docker (Linux host, privileged)"
	@echo "make docker-stop         # stop the Docker demo"

install-user:
	bash scripts/install_user.sh

data:
	bash scripts/fetch_data.sh

test:
	$(UV) run pytest

sim-run:
	$(UV) run python -m drsir.cli sim-run --topology $(TOPO) --algorithm $(ALGO) --cycles $(CYCLES)

clean-runs:
	rm -rf runs/*

BACKEND ?= sim
TM ?= TM-11
PROFILE ?= quick

dataplane:
	sudo bash scripts/dataplane.sh

start:
	$(UV) run python -m drsir.launcher start --backend $(BACKEND) --topology $(TOPO) --algorithm $(ALGO) --tm $(TM) --dashboard

stop:
	$(UV) run python -m drsir.launcher stop

status:
	$(UV) run python -m drsir.launcher status

demo:
	$(UV) run python -m drsir.launcher start --backend mininet --topology geant23 --algorithm drsir --tm TM-11 --dashboard

demo-sim:
	$(UV) run python -m drsir.launcher start --backend sim --topology geant23 --algorithm drsir --tm TM-11 --dashboard

demo-ba48:
	$(UV) run python -m drsir.launcher start --backend mininet --topology ba48 --algorithm drsir --tm TM-10 --dashboard

demo-ba48-sim:
	$(UV) run python -m drsir.launcher start --backend sim --topology ba48 --algorithm drsir --tm TM-10 --dashboard

campaign:
	$(UV) run python -m drsir.experiments.campaign run --profile $(PROFILE) --backend $(BACKEND) --yes

# Docker (DEPLOIEMENT.md). TOPO/ALGO/TM given on the make command line or in .env are passed to compose;
# the Makefile defaults above are not exported, so the images' defaults apply (geant23, drsir, TM-11).
docker-build:
	docker compose --profile sim --profile mininet build

docker-sim:
	bash scripts/docker-demo.sh sim

docker-mininet:
	bash scripts/docker-demo.sh mininet

docker-stop:
	bash scripts/docker-demo.sh stop
