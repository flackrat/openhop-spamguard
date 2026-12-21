#!/usr/bin/env bash
# Runs the attack simulation on seeds 1 to 10 (one after another) and prints one line per seed, then a table of
# figures that docs/test-scorecard.md quotes. Takes about 10 to 20 minutes. Usage: bash tools/redteam_seeds.sh [outdir]
set -u
cd "$(dirname "$0")/../tests"
out="${1:-/tmp/redteam-seeds}"; mkdir -p "$out"
for s in 1 2 3 4 5 6 7 8 9 10; do
  SEED=$s python3 redteam.py > "$out/seed$s.log" 2>&1
  printf 'seed %-2s ' "$s"; grep -E '^(PASS|FAIL):' "$out/seed$s.log" | cut -c1-200
done
python3 ../tools/scorecard_figures.py "$out"
