#!/bin/sh
# Build the explode planner the drawing editor runs (ADR-123, W4a): sparkCAD's own planner (IAP
# apps/spark_cad/src/features/viewer3d/data/*.ts, never edited here) plus drawing.ts, as one plain script.
# The built copy is committed (SRDrawing/drawing_editor/static/explode-planner.js) and ships with the editor and the
# engine release. Its banner names the IAP commit and the sha256 of each sparkCAD file it holds; the IAP's
# scripts/deploy_scad_drawing_worker.sh refuses a pinned release whose copy differs from sparkCAD's planner, so
# rebuild and commit it whenever those files change on IAP dev (same PR as the next engine release).
#
#   tools/explode_bundle/build.sh <IAP viewer3d data folder> <IAP commit> [out.js]
#
# Needs Node and esbuild (esbuild on PATH, else npx esbuild). The IAP files are copied into
# tools/explode_bundle/iap/ (git-ignored).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
src=$1
commit=$2
out=${3:-$here/../../SRDrawing/drawing_editor/static/explode-planner.js}
mkdir -p "$here/iap"
for f in cad-model explode-plan explode-groups explode-file explode-steps view-copy; do
  cp "$src/$f.ts" "$here/iap/$f.ts"
done
sums=$(cd "$here/iap" && sha256sum cad-model.ts explode-plan.ts explode-groups.ts explode-file.ts explode-steps.ts view-copy.ts | sed 's/^/\/\/   /')
banner="// SR Drawing explode planner (ADR-123): sparkCAD's explode planner, groups and smart lines (IAP commit $commit,
// apps/spark_cad/src/features/viewer3d/data) and tools/explode_bundle/drawing.ts. Built by tools/explode_bundle/build.sh.
// sha256 of the sparkCAD files:
$sums"
esb="npx --yes esbuild"; command -v esbuild >/dev/null && esb=esbuild
$esb "$here/drawing.ts" --bundle --format=iife --global-name=SRExplode --target=es2020 \
  --banner:js="$banner" --outfile="$out" --log-level=warning
echo "built $out"
