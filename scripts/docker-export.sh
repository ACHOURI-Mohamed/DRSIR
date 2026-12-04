#!/usr/bin/env bash
# Save the two locally built DRSIR images into one compressed archive, for an install without Internet
# (DEPLOIEMENT.md, section « Installation sans Internet »). Restore with: docker load -i <archive>
#
#     bash scripts/docker-export.sh [OUTPUT_DIR]          # default: dist/ (git-ignored)
#
# PRIVATE SHARING ONLY: the images contain data converted from the authors' repositories and the TOTEM
# traffic matrices, which have no redistribution licence. Never publish this archive.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-dist}"
IMAGES=(drsir-app:local drsir-mininet:local)
for img in "${IMAGES[@]}"; do
  docker image inspect "$img" >/dev/null 2>&1 || {
    echo "image $img not found: build it first (make docker-build)" >&2
    exit 1
  }
done
mkdir -p "$OUT"
ARCHIVE="$OUT/drsir-images-$(date +%Y%m%d).tar.gz"
echo "== docker save ${IMAGES[*]} -> $ARCHIVE (a few minutes)"
docker save "${IMAGES[@]}" | gzip -6 > "$ARCHIVE.part"
mv "$ARCHIVE.part" "$ARCHIVE"
( cd "$OUT" && sha256sum "$(basename "$ARCHIVE")" > "$(basename "$ARCHIVE").sha256" )
echo "archive : $ARCHIVE ($(du -h "$ARCHIVE" | cut -f1))"
echo "sha256  : $(cut -d' ' -f1 "$ARCHIVE.sha256")"
echo "PRIVATE: contains third-party data without a redistribution licence; share it privately only."
