#!/bin/sh
# Build the two scripts the drawing editor runs from sparkCAD's own viewer code (ADR-123, ADR-129, W4a):
#   - explode-planner.js (global SRExplode): sparkCAD's explode planner, groups and smart lines (viewer3d/data) plus
#     drawing.ts; the editor runs it in a Web Worker to plan exploded views.
#   - explode-editor.js (global SRExplode3D): sparkCAD's 3D scene (viewer3d/presentation/cad-scene.ts, with three.js)
#     plus explode3d.ts; the editor's 3D explode window (ADR-108 Phase 2).
# sparkCAD's files are copied unchanged (never edited here). Both built scripts are committed in
# SRDrawing/drawing_editor/static and ship with the editor and the engine release. Each banner names the IAP commit and
# the sha256 of every sparkCAD file it holds; the IAP's scripts/deploy_scad_drawing_worker.sh refuses a pinned release
# whose planner copy differs from sparkCAD's planner, so rebuild and commit both whenever those files change on IAP dev.
#
#   tools/explode_bundle/build.sh <IAP apps/spark_cad/src/features/viewer3d folder> <full IAP commit> [out folder]
#
# Needs Node; esbuild 0.24.2 is used (on PATH when that version, else npx esbuild@0.24.2). three.js is installed into tools/explode_bundle/node_modules
# (git-ignored) at THREE_VERSION, which must match "three" in IAP apps/spark_cad/package.json. The sparkCAD files are
# copied into tools/explode_bundle/iap/ (git-ignored).
set -eu
THREE_VERSION=0.186.1
here=$(cd "$(dirname "$0")" && pwd)
src=$1
commit=$2
out=${3:-$here/../../SRDrawing/drawing_editor/static}
DATA="cad-model explode-plan explode-groups explode-file explode-steps view-copy"
# What the 3D scene brings beside those (the viewer's horizon, edges, camera, dashed lines and view cube).
SCENE="data/horizon.ts data/topo.js data/topo.d.ts presentation/cad-scene.ts presentation/camera-rig.ts
  presentation/dashed-lines.ts presentation/view-cube.ts"
rm -rf "$here/iap"
mkdir -p "$here/iap/data" "$here/iap/presentation"
for f in $DATA; do cp "$src/data/$f.ts" "$here/iap/data/$f.ts"; done
for f in $SCENE; do cp "$src/$f" "$here/iap/$f"; done
if [ "$(node -p "try{require('$here/node_modules/three/package.json').version}catch(e){''}")" != "$THREE_VERSION" ]; then
  npm install --prefix "$here" --no-save --no-audit --no-fund "three@$THREE_VERSION" >/dev/null
fi
# -t: Git Bash marks a file with "*" otherwise, and the server matches the whole line.
sums() { (cd "$here/iap" && for f in "$@"; do sha256sum -t "$f" | sed 's#^\([0-9a-f]*\)  .*/\(.*\)$#//   \1  \2#'; done); }
# One esbuild version, so the same sources always build the same bytes (a newer esbuild writes class fields
# differently, and the planner copy's bytes would change with nothing changed in sparkCAD).
ESBUILD_VERSION=0.24.2
esb="npx --yes esbuild@$ESBUILD_VERSION"
command -v esbuild >/dev/null && [ "$(esbuild --version)" = "$ESBUILD_VERSION" ] && esb=esbuild

# The shell adds the banner: it has line breaks, and npx on Windows (cmd.exe) cuts a command at the first one, so
# esbuild lost --outfile and nothing was written. The old files go first, so a build that wrote nothing is an error.
top() {
  [ -s "$1" ] || { echo "not built: $1" >&2; exit 1; }
  { printf '%s\n' "$banner"; cat "$1"; } > "$1.tmp"
  mv "$1.tmp" "$1"
  echo "built $1"
}
mkdir -p "$out"
rm -f "$out/explode-planner.js" "$out/explode-editor.js"

data_sums=$(sums $(for f in $DATA; do echo "data/$f.ts"; done))
banner="// SR Drawing explode planner (ADR-123): sparkCAD's explode planner, groups and smart lines (IAP commit $commit,
// apps/spark_cad/src/features/viewer3d/data) and tools/explode_bundle/drawing.ts. Built by tools/explode_bundle/build.sh.
// sha256 of the sparkCAD files:
$data_sums"
$esb "$here/drawing.ts" --bundle --format=iife --global-name=SRExplode --target=es2020 \
  --outfile="$out/explode-planner.js" --log-level=warning
top "$out/explode-planner.js"

scene_sums=$(sums $SCENE data/cad-model.ts data/explode-steps.ts data/view-copy.ts data/explode-groups.ts)
banner="// SR Drawing 3D explode window (ADR-129): sparkCAD's 3D viewer scene (IAP commit $commit,
// apps/spark_cad/src/features/viewer3d) with three.js $THREE_VERSION (MIT) and tools/explode_bundle/explode3d.ts.
// Built by tools/explode_bundle/build.sh. sha256 of the sparkCAD files:
$scene_sums"
$esb "$here/explode3d.ts" --bundle --format=iife --global-name=SRExplode3D --target=es2020 --minify \
  --legal-comments=inline --outfile="$out/explode-editor.js" --log-level=warning
top "$out/explode-editor.js"
