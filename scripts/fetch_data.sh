#!/usr/bin/env bash
# Download the third-party sources into third_party/ (read-only, git-ignored) and
# convert them into data/ (git-ignored). No root needed. Needs internet once.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p third_party/totem

clone() {  # clone <url> <dir> <commit>
  if [[ ! -d "third_party/$2/.git" ]]; then
    git clone -q "$1" "third_party/$2"
  fi
  git -C "third_party/$2" fetch -q --depth 1 origin "$3" 2>/dev/null || true
  git -C "third_party/$2" checkout -q "$3"
}
clone https://github.com/danielaCasasv/DRSIR-DRL-routing-approach-for-SDN drsir_authors 27a511853b4d71240800a80ae21f32e43010dc02
clone https://github.com/danielaCasasv/RSIR-Reinforcement-Learning-and-SDN-Intelligent-Routing rsir_authors e0d1db707103748fdd0d519da324ebc55f2de728

ARCH=third_party/totem/traffic-matrices-anonymized-v2.tar.bz2
if [[ ! -f "$ARCH" ]]; then
  curl -fsSL -o "$ARCH.part" https://totem.run.montefiore.ulg.ac.be/files/data/traffic-matrices-anonymized-v2.tar.bz2
  mv "$ARCH.part" "$ARCH"
fi

PY=python3
[[ -x .venv/bin/python ]] && PY=.venv/bin/python
"$PY" -m drsir.data_prep
