# Development

**SR Drawing PDF** is a Fusion add-in written in Python (not an add-in).

## Clone

```
git clone https://github.com/living-relation/sr-drawing-pack.git
```

Load the `SRDrawingPDF` folder into Fusion as described in [Install](install.md).

## Layout

- `SRDrawingPDF/` — the Fusion add-in (junction this folder into Scripts). Entry point: `SRDrawingPDF.py` and `SRDrawingPDF.manifest`.
- `SRDrawingPDF/sheet2d/` — the size B sheet editor. Pure Python, no Fusion import. The command API is `sheet2d.commands.execute`. See [Sheet editor](sheet-editor.md).
- `tests/` — checks that do not need Fusion (manifest, the sheet model, rev letters, BOM split, balloons).
- `dev/fusion_smoke.py` — live test that runs inside Fusion.
- `dev/render_sample.py` — writes a sample two-sheet PDF with the command API. It does not need Fusion.
- `dev/sheet_demo.py` — a local page for the sample sheet. It does not need Fusion.
- `dev/title_editor.py` — a separate page for the title block format (boxes, logo, one template per sheet size). It does not need Fusion.
- `dev/time_views.py` — times front, top, right and trimetric views with the exact-edge engine and writes a PNG. It does not need Fusion. The full set must finish in 120 seconds. It needs OCP and VTK (`pip install cadquery-ocp vtk`). On Windows the depth picture uses the graphics card. OSMesa is only for a Linux machine with no display (`libosmesa6`), or when `SRDP_GL=osmesa` is set and OSMesa is installed. A missing OSMesa library is an error, not a crash. Add `--step assembly.step` to time a real assembly. Keep STEP files outside this repo.
- `SRDrawingPDF/fusion_read.py` — reads the open Fusion design in short steps (visible bodies, placements, meshes) into a folder. See [Sheet editor](sheet-editor.md#real-views-from-the-open-fusion-design).
- `SRDrawingPDF/sheet_job.py` — one read step at a time, each under 5 seconds, no sleeping. When the read is done it starts `generate_sheet.py` in another process.
- `SRDrawingPDF/generate_sheet.py` — builds the sheet from that folder and opens the drawing editor (`SRDrawingPDF/drawing_editor/`, see its README). It does not run inside Fusion.
- `SRDrawingPDF/sheet_command.py` — the SR Sheet button. It only queues those short steps.
- `dev/fusion_sheet.py` — four real views on a size B sheet at one standard scale, to PDF, from a Fusion dump or a STEP file. Prints the times.
- `dev/compare_engines.py` — runs each view engine on one STEP file and writes `engines.png` plus `engines.json` (read time and view time, cold and cached).
- `tools/check.py` — secret/path scan plus pytest. CI runs the same command.

## Coding notes

- This repository is public. Do not commit secrets, tokens, passwords, personal email addresses, machine-specific paths, or vendor CAD files.
- Keep Spark Robotic / SR- naming in user-visible text and repository docs.
- Work on a branch and open a pull request against `main`. Never commit to `main` directly.
- Run `python tools/check.py` before every push. See [AGENTS.md](../AGENTS.md).

## Drawing editor

The window the add-in opens after SR Sheet. From the repo folder: `python SRDrawingPDF/drawing_editor/server.py --sample`,
then open http://127.0.0.1:8770/ . See `SRDrawingPDF/drawing_editor/README.md`.

## Sheet editor demo

The older sample page. The drawing editor above has its features and is what the add-in opens.

From the repo folder, in a terminal:

```
python dev/sheet_demo.py
```

Open http://127.0.0.1:8765/ . Add `--drawing drawing.json` to open a sheet written by `generate_sheet.py` instead of the sample. The page draws the sample sheet. To show real views instead, add `--fusion DUMP_FOLDER` (written by `fusion_read.py`) or `--step assembly.step` (needs OCP). Reset goes back to those views. The Scale panel sets the sheet scale and each view's scale (standard list or Custom); views are laid out again and a view at another scale prints its SCALE caption. Small lines sets the minimum line and the small-feature size. Click a BOM row to highlight that part and show its thumbnail. Drag the top band of a BOM piece to move it. Drag a balloon to move it; the leader stays where it was. Split above or below the selected row. The yellow ! in the status bar is an open detail-view suggestion; Accept adds the view.

## Tests

```
python tools/check.py
```

`dev/fusion_smoke.py` is a live test. It opens a new scratch design, loads the add-in module, and checks that `run`, `setup_drawing` and `add_dimensions` are present, then closes the design without saving. A full PDF export still needs the New Drawing confirmation dialog, so the smoke test does not click through that dialog. Your open documents are not touched.

`run()` also accepts an optional `pdf_path` so a test can skip the Save dialog. The normal Scripts Run still shows the Save dialog.

## Contributing

1. Create a branch from `main`.
2. Add or update documentation in `docs/` when behavior changes.
3. Run `python tools/check.py`.
4. Open a pull request against `main`. CI must stay green.
