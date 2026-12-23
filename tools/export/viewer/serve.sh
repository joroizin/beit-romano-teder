#!/bin/bash
# Walk-through viewer for the glTF export: serves the repo on localhost and opens the page.
#   tools/export/viewer/serve.sh            (PORT=8780 by default; Ctrl+C to stop)
# Needs build/export/beit_romano_teder.glb (tools/export/export.sh). Browsers refuse ES modules and
# fetch() from file://, so the page has to come from a local web server.
set -euo pipefail
cd "$(dirname "$0")/../../.."
PORT="${PORT:-8780}"
URL="http://localhost:$PORT/tools/export/viewer/"
if [[ ! -f build/export/beit_romano_teder.glb ]]; then
  echo "build/export/beit_romano_teder.glb is missing: put the file from the GitHub release there, or run"
  echo "  tools/export/export.sh --lightmaps textures/lightmap"; exit 1
fi
echo "Viewer: $URL   (Ctrl+C to stop)"
( sleep 1; open "$URL" 2>/dev/null || true ) &
exec python3 -m http.server "$PORT" --bind 127.0.0.1
