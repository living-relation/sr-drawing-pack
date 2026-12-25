# Engine release (ADR-115, IAP "Engine release contract")

The IAP server runs a pinned release of this engine for unattended jobs (ADR-103). This page is how a release is
made and what the server installs. Every tag waits for Daniel's yes to that version (ADR-250).

## Version
- `SRDrawing/VERSION` holds the version: `0.1.0` in a release commit, `0.2.0-dev` on main between releases.
- The add-in checks it against IAP `scad_engine_release()` at sign-in and right before Save to vault
  (`SRDrawing/engine_version.py`): no tag -> skip; same -> go; a `-dev` build -> warning; an older or newer release
  -> Save to vault blocked with "SR Drawing is out of date: run pull.cmd".
- Every hand-over record carries `engine_version`.

## Make a release
1. On the integration branch: set `SRDrawing/VERSION` to `X.Y.Z` (drop `-dev`).
2. Make the server lock again in a clean Ubuntu 24.04 (Ubuntu drops old .deb URLs when it ships updates). apt lists the
   .debs before pip is installed, or it would leave out what pip brings (python3, libssl):
   `docker run --rm -v "$PWD:/w" -w /w ubuntu:24.04 sh -c "apt-get update && apt-get install --print-uris -qq --no-install-recommends -y $(grep -v '^#' release/server-debs.txt) > /tmp/uris && apt-get install -y python3-pip && SERVER_LOCK_URIS=/tmp/uris python3 tools/release/server_lock.py"`
   It writes `release/server-wheels.txt`.
3. On a PC with the IAP: `git fetch`, a clean checkout of what is about to run on the server, then
   `python tools/release/check_planner.py <IAP checkout>`. It compares the explode planner copy with sparkCAD's files as
   the server's install does, and writes `release/planner-check.json` for this version. Without that record no release is
   built (ADR-242; the server refused v0.2.1 for this). On a difference, rebuild the copy
   (`tools/explode_bundle/build.sh`) and check again.
4. Commit that as its own commit (the release commit), then in the next commit set `VERSION` to `X.Y.(Z+1)-dev`. Both go
   into main in the same batched PR (merge commit, never squash), so main's tip is never a release build. A release
   build on main's tip would block Save to vault on every updated PC until the server runs the same tag.
5. Merge the batched PR into main (CI's `engine-release / server-container-proof` must be green).
6. With Daniel's yes: an annotated tag on the release commit (not on the merge commit),
   `git tag -a vX.Y.Z -m "SR Drawing engine vX.Y.Z" <release commit>`, then push the tag. The `engine-release` workflow
   proves the install again, checks the tag matches `VERSION` and is on main, and publishes the release with
   `sr-drawing-engine-vX.Y.Z.tar.gz`, `server-wheels.txt` and `SHA256SUMS`.
7. Hand the tag to the IAP thread (their pin file `infra/server-setup/scad-drawing-engine.txt`). They run
   `scripts/deploy_scad_drawing_worker.sh --check` before the pin is committed.

## What the server installs (IAP's worker does this)
- The .deb files and wheels listed in `server-wheels.txt` (`<file> <sha256> <url>` per line), with no internet:
  `dpkg -i` the .debs, `python3.12 -m venv /srv/scad-drawing/venv`, `pip install --no-index` the wheels.
- The engine tarball, unpacked anywhere; run `<venv>/bin/python <engine>/SRDrawing/engine_cli.py`.
- No display is needed: `version` and `reexport` use neither OCP nor VTK. OCP's wheel needs VTK's libraries and
  `libgl1` to load, so both are in the lock.
- `tools/release/proof.sh` is the same install in a fresh container with no network; CI runs it.

## Command line (JSON in on stdin, JSON out on stdout; exit 0 when "ok" is true)
| Command | Request | Answer |
|---|---|---|
| `version` | `{"command": "version"}` | `version`, `tag` (null for -dev), `dev`, `handover_schema_version`, `commands`, `ocp` |
| `reexport` | `{"command": "reexport", "drawing": "<x>.srdrawing", "out_folder": "<dir>", "title": {"rev": "B", "approved": "DG", "approved_date": "2026-12-09"}, "draft": false}` | `drawing`, `pdf`, `pages`, `missing_glyphs`, `engine_version` |

`reexport` fills only the title fields the vault stamps (`rev`, `approved`, `approved_date`, `drawn`; DATE prints
`approved_date`, ADR-306), then writes the drawing file and the PDF. The engine writes no DXF (ADR-127): a request with `"dxf"` set is refused. Release stamping does not use it (ADR-126).
Later commands: `apply` (ADR-094 chat edits), `redraw` (a changed model).

## Hardware name rule
`SRDrawing/sheet2d/hardware_names.json` is the one rule for which component names are hardware (BOM, part numbers,
Hide hardware). The IAP keeps a copy, replaced at each pin. Its `cases` are tested in Python and JavaScript
(`tests/test_engine_release.py`).
