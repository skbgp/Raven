#!/usr/bin/env bash
# Raven · two-arm benchmark (Raven + Meko vs context-stuffing baseline)
#
#   ./scripts/bench.sh              # 10 default seeds (takes ~10 minutes on the local Meko engine)
#   ./scripts/bench.sh --seeds 4217 # a single explicit seed
#
# Runs against throw-away datapacks (raven-bench-*) so the live demo datapacks are untouched,
# and removes them afterwards. Results land in backend/raven/data/benchmark_latest.json.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
"$ROOT/scripts/meko.sh" start >/dev/null

cd "$ROOT/backend"
# The Python runner owns per-seed datapacks for both CLI and console runs.
exec python3 -u -m raven.cli bench "$@"
