#!/bin/sh
# The clean-server proof (ADR-115). Runs inside a fresh ubuntu:24.04 container started with no network:
#   docker run --rm --network none -v "$PWD:/w" -w /w ubuntu:24.04 sh tools/release/proof.sh <fetched> <engine.tar.gz>
# <fetched> is what fetch_lock.py downloaded (debs/, wheels/). Installs only those files, makes the venv where the
# IAP worker keeps it, unpacks the engine tarball, then runs the JSON command line: version, then reexport.
set -eu
FETCHED="$1"
TARBALL="$2"
dpkg -i "$FETCHED"/debs/*.deb > /tmp/dpkg.log 2>&1 || { tail -40 /tmp/dpkg.log; exit 1; }
python3.12 -m venv /srv/scad-drawing/venv
/srv/scad-drawing/venv/bin/pip install --no-index --find-links "$FETCHED/wheels" --quiet "$FETCHED"/wheels/*.whl
mkdir -p /srv/scad-drawing/engine
tar -xzf "$TARBALL" -C /srv/scad-drawing/engine
ENGINE=$(ls -d /srv/scad-drawing/engine/sr-drawing-engine-*)
/srv/scad-drawing/venv/bin/python -I tools/release/proof_run.py "$ENGINE"
