#!/bin/bash
# Engine-neutral glTF export of Beit Romano / Teder -> build/export/beit_romano_teder.glb (+ .markers.json,
# .stats.json, .validation.json). docs/export.md.
#   tools/export/export.sh [--profile real|cs] [--tex DIR] [--out FILE.glb] [--max-tex PX] 
#                          [--bake [--samples N] [--bake-res F] [--bake-dir DIR]] [--lightmaps DIR]
# --bake: baked lighting as an optional layer in the same file (docs/export.md "Baked lighting"): stage export with
#   lightmap UVs -> Blender Cycles bake (GPU) -> denoise + encode -> final export with the lightmaps embedded.
#   Work files in --bake-dir (default build/export/bake). --lightmaps DIR: embed an existing bake (no re-bake;
#   fails if the geometry changed since).
set -euo pipefail
cd "$(dirname "$0")/../.."
BAKE=0
SAMPLES=256
BAKE_RES=1.0
BAKE_DIR=build/export/bake
BLENDER=${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}
ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --bake) BAKE=1 ;;
    --samples) SAMPLES="$2"; shift ;;
    --bake-res) BAKE_RES="$2"; shift ;;
    --bake-dir) BAKE_DIR="$2"; shift ;;
    *) ARGS+=("$1") ;;
  esac
  shift
done
PY=.venv/bin/python
[ -x "$PY" ] || PY=python3
OUT=build/export/beit_romano_teder.glb
for ((i = 0; i < ${#ARGS[@]}; i++)); do
  if [ "${ARGS[$i]}" = "--out" ]; then OUT="${ARGS[$((i + 1))]}"; fi
done
PROFILE=real
for ((i = 0; i < ${#ARGS[@]}; i++)); do
  if [ "${ARGS[$i]}" = "--profile" ]; then PROFILE="${ARGS[$((i + 1))]}"; fi
done
# every door / opening must be open at both ends (a fine snap grid can leave a skin of wall in a doorway)
TEDER_PROFILE="$PROFILE" "$PY" tools/export/door_check.py
if [ "$BAKE" = 1 ]; then
  mkdir -p "$BAKE_DIR"
  STAGE_ARGS=()
  for ((i = 0; i < ${#ARGS[@]}; i++)); do
    if [ "${ARGS[$i]}" = "--out" ]; then i=$((i + 1)); continue; fi
    STAGE_ARGS+=("${ARGS[$i]}")
  done
  T0=$(date +%s)
  "$PY" tools/export/export_gltf.py --uv2 --out "$BAKE_DIR/stage.glb" ${STAGE_ARGS[@]+"${STAGE_ARGS[@]}"} --max-tex 1024
  "$BLENDER" -b --factory-startup -P tools/export/bake_lightmaps.py -- "$BAKE_DIR/stage.glb" \
    "$BAKE_DIR/stage.lightmap_layout.json" "$BAKE_DIR" --samples "$SAMPLES" --res "$BAKE_RES" 2>&1 \
    | grep -v -e "| INFO:" -e "^Read " -e "^$" || true
  [ -f "$BAKE_DIR/raw/bake_info.json" ] || { echo "bake failed"; exit 1; }
  "$PY" tools/export/lightmap_post.py "$BAKE_DIR/stage.lightmap_layout.json" "$BAKE_DIR"
  ARGS+=(--lightmaps "$BAKE_DIR")
  echo "bake pipeline: $(( $(date +%s) - T0 )) s"
fi
"$PY" tools/export/export_gltf.py ${ARGS[@]+"${ARGS[@]}"}
if command -v node >/dev/null; then
  if [ ! -d build/export/.validator/node_modules/gltf-validator ]; then
    npm install --silent --prefix build/export/.validator gltf-validator >/dev/null
  fi
  node tools/export/validate.cjs "$OUT" "${OUT%.glb}.validation.json"
else
  echo "node not found: skipped the glTF validator"
fi
