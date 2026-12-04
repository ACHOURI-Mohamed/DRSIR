#!/usr/bin/env bash
# Export the campaign results shown in the dashboard's « Résultats » tab into deploy/results/,
# so a checkout or a Docker image without runs/ can display them (DRSIR_RESULTS_DIR).
#
#     bash scripts/export_results.sh
#
# Copies ONLY results.csv, campaign.json and reactions.csv of each runs/campaign-* holding a
# results.csv (our own measurements, nothing third-party). RESULTATS.md and figures already
# live in docs/results/ and are not duplicated. index.json keeps each campaign directory's
# original modification time, which the dashboard uses to order campaigns (git does not keep it).
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=deploy/results
rm -rf "$OUT"
mkdir -p "$OUT"
n=0
for d in runs/campaign-*/; do
  d=${d%/}
  [[ -f "$d/results.csv" ]] || continue
  name=$(basename "$d")
  mkdir -p "$OUT/$name"
  for f in results.csv campaign.json reactions.csv; do
    [[ -f "$d/$f" ]] && cp "$d/$f" "$OUT/$name/$f"
  done
  n=$((n + 1))
done
python3 - "$OUT" <<'EOF'
import json, os, sys
out = sys.argv[1]
mtime = {n: os.path.getmtime(os.path.join("runs", n)) for n in sorted(os.listdir(out))
         if n.startswith("campaign-")}
with open(os.path.join(out, "index.json"), "w") as fh:
    json.dump({"source": "runs/campaign-*", "files": ["results.csv", "campaign.json", "reactions.csv"],
               "mtime": mtime}, fh, indent=1, sort_keys=True)
    fh.write("\n")
EOF
echo "exported $n campaigns into $OUT ($(du -sh "$OUT" | cut -f1))"
