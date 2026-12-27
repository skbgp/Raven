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
export RAVEN_SIGNALS_DATAPACK=raven-bench-signals
export RAVEN_INTEL_DATAPACK=raven-bench-intel

python3 -u -m raven.cli bench "$@"

# clean up the throw-away benchmark datapacks
python3 - <<'PY'
from raven import config, meko_setup
s = config.load_settings(); c = meko_setup.connect(s)
for d in c.list_datapacks():
    if "bench" in (d.get("datapack_name") or ""):
        c.delete_datapack(d["datapack_id"])
PY
echo "✓ benchmark datapacks cleaned up"
