#!/bin/bash
# de_teder build: generator -> SDHLT (CSG/BSP/VIS/RAD) -> build/de_teder.bsp + limit report + light audit.
#   ./build.sh            fast greybox compile (VIS -fast, RAD -fast -bounce 2)
#   ./build.sh --final    full quality (VIS -full, RAD -extra -bounce 8); fails if the light audit finds dark rooms
#   ./build.sh --gen      generator only (map, WAD, plan SVGs)
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
[[ -x tools/sdhlt/bin/sdHLCSG ]] || { echo "SDHLT missing: run tools/build_sdhlt.sh"; exit 1; }
"$PY" src/build_map.py
[[ "${1:-}" == "--gen" ]] && exit 0
"$PY" src/compile.py "$@"
if [[ "${1:-}" == "--final" ]]; then
  "$PY" tools/light_audit.py --quiet
else
  "$PY" tools/light_audit.py --quiet || echo "(fast compile: light audit is indicative only; run --final)"
fi
