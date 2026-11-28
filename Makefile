# DRSIR - main entry points. `make help` lists them.
SHELL := /bin/bash
UV ?= uv
TOPO ?= debug8
ALGO ?= dijkstra_hops
CYCLES ?= 3

.PHONY: help install-user data test sim-run clean-runs

help:
	@echo "make install-user        # Ryu venv (py3.9) + main venv (py3.12), no root"
	@echo "sudo bash scripts/install_system.sh   # Mininet + Open vSwitch (root, once)"
	@echo "make data                # fetch third-party data and convert into data/"
	@echo "make test                # test suite (no root needed)"
	@echo "make sim-run TOPO=geant23 ALGO=dijkstra_hops CYCLES=3"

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
