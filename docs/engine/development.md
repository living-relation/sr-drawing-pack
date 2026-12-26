# Development

**SR Drawing** is a Fusion add-in written in Python (not an add-in).

## Clone

```
git clone https://github.com/living-relation/sr-tools.git
```

Load the `SRDrawing` folder into Fusion as described in [Install](install.md).

## Layout

- `SRDrawing/` — the Fusion add-in (Fusion loads this folder straight from the clone). Entry point: `SRDrawing.py` and `SRDrawing.manifest`.
- `SRDrawing/sheet2d/` — the size B sheet editor. Pure Python, no Fusion import. The command API is `sheet2d.commands.execute`. See [Sheet editor](sheet-editor.md).
- `tests/` — checks that do not need Fusion (manifest, the sheet model, rev letters, BOM split, balloons).
- `dev/fusion_smoke.py` — live test that runs inside Fusion.
- `dev/shop_mark_trial.py`: live trial inside Fusion of the ways to make a cut file without marking a just saved design as changed (ADR-311), on a saved test plate it closes unsaved.
- `dev/render_sample.py` — writes a sample two-sheet PDF with the command API. It does not need Fusion.
- `dev/title_editor.py` — a separate page for the title block format (boxes, logo, one template per sheet size). It does not need Fusion.
- `dev/time_views.py` — times front, top, right and trimetric views with the exact-edge engine and writes a PNG. It does not need Fusion. The full set must finish in 120 seconds. It needs OCP and VTK (`pip install cadquery-ocp vtk`). On Windows the depth picture uses the graphics card. OSMesa is only for a Linux machine with no display (`libosmesa6`), or when `SRDP_GL=osmesa` is set and OSMesa is installed. A missing OSMesa library is an error, not a crash. Add `--step assembly.step` to time a real assembly. Keep STEP files outside this repo.
- `SRDrawing/fusion_read.py` — reads the open Fusion design's component list (visible bodies and placements) into a folder in one short step. See [Sheet editor](sheet-editor.md#real-views-from-the-open-fusion-design).
- `SRDrawing/sheet_job.py` — the read step, under 5 seconds, no sleeping. When the read is done it starts `generate_sheet.py` in another process.
- `SRDrawing/generate_sheet.py` — builds the sheet from that folder, with views drawn by XQ from the exported STEP, and opens the drawing editor (`SRDrawing/drawing_editor/`, see its README). It does not run inside Fusion.
- `SRDrawing/drawing_job.py` — the SR Drawing button's steps in their one fixed order (prepare: part numbers and checks; list; capture: hidden STEP + bom.json, the views' source and Save to vault's). `SRDrawing.py` only queues them, one Fusion event each.
- `SRDrawing/fusion_door.py` — the add-in's side of Rebuild (ADR-298): a listener on 127.0.0.1 whose requests run in Fusion's main thread through a custom event. `ASKS` lists them, `SRDrawing.py` `_asked` answers them, `drawing_editor/fusion_link.py` asks. One Fusion did not take in 6 s is taken back, so it never runs late.
- `SRDrawing/model_stamp.py` — a short text that changes with the design; kept with each read (`srdrawing-work.json`: `model_stamp`, and `model_moved` when the design was changed during the read).
- `SRDrawing/vault_lock.py` — stops a save over a vault model that is not checked out (ADR-219): the status bar text, the three places a save is watched, the message with its ways on (`srdp_lifecycle/checkout.py`). Anything of ours that writes into the design asks `locked()` first.
- `dev/compare_engines.py` — runs each view engine on one STEP file and writes `engines.png` plus `engines.json` (read time and view time, cold and cached).
- `tools/check.py` — secret/path scan plus pytest. CI runs the same command.

## Coding notes

- This repository is public. Do not commit secrets, tokens, passwords, personal email addresses, machine-specific paths, or vendor CAD files.
- Keep Spark Robotic / SR- naming in user-visible text and repository docs.
- Work on a branch and open a pull request against `main`. Never commit to `main` directly.
- Run `python tools/check.py` before every push. See [AGENTS.md](../AGENTS.md).

## Drawing editor

The window SR Drawing opens. Save to vault is a button in it. From the repo folder: `python SRDrawing/drawing_editor/server.py --sample`,
then open http://127.0.0.1:8770/ . See `SRDrawing/drawing_editor/README.md`.

## Tests

```
python tools/check.py
```

`dev/fusion_smoke.py` is a live test. It opens a new scratch design, loads the add-in module, and checks that `run`, `stop` and `begin` are present, then closes the design without saving. Your open documents are not touched.

## Contributing

1. Create a branch from `main`.
2. Add or update documentation in `docs/` when behavior changes.
3. Run `python tools/check.py`.
4. Open a pull request against `main`. CI must stay green.
