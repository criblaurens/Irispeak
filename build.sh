#!/usr/bin/env bash
# Rebuild the mind sidecar bundle from the vendored Irises pipeline (mind/pipeline).
set -euo pipefail
cd "$(dirname "$0")"
ESBUILD=""
for c in node_modules/.bin/esbuild ../IrisesWeb/node_modules/.bin/esbuild; do
  if [ -x "$c" ]; then ESBUILD="$c"; break; fi
done
if [ -z "$ESBUILD" ] && command -v esbuild >/dev/null 2>&1; then ESBUILD="$(command -v esbuild)"; fi
if [ -z "$ESBUILD" ]; then
  echo "esbuild not found — run 'npm install' here (package.json pins it), then ./build.sh" >&2
  exit 1
fi
"$ESBUILD" mind/bridge.ts --bundle --platform=node --format=esm --outfile=mind/bundle.mjs --log-level=warning
echo "built mind/bundle.mjs with $ESBUILD"
