# Drawing editor

The editor window where a generated drawing is reviewed and edited (lifecycle steps 4 and 5 in `docs/SPEC.md`;
ADR-024, ADR-037, ADR-059). It runs outside Fusion as a local page and a small Python server on 127.0.0.1,
standard library only. It lives inside the add-in folder so the add-in can start it through the AddIns junction.

It grew out of the editor slice (`research/editor-slice/`, 2026-11-22). The slice drew with the handbuilt-cad
engine; this editor uses this repo's engine (`sheet2d`), and the screen, the PDF and the DXF are all drawn from
the engine's one sheet item list (`sheet2d.render.render_sheets`), so they cannot drift apart.

## Run it

From Fusion: the **SR Sheet** button reads the design, `generate_sheet.py` builds the drawing, then starts this
editor with the drawing and the read folder (`--drawing ... --fusion ... --open`). The page opens in the
default browser.

By hand, from the repo folder:

```
python SRDrawingPDF/drawing_editor/server.py --sample
python SRDrawingPDF/drawing_editor/server.py --drawing drawing.json --fusion READ_FOLDER
python SRDrawingPDF/drawing_editor/server.py --step model.step        (needs OCP)
```

Then open http://127.0.0.1:8770/ (or pass `--open`). A busy port is refused; with `--open` a free one is used.

## What you can do

- Sheets drawn at true scale: zoom Fit, 50 %, 100 % (paper size on screen), 150 %, 200 %. Sheet tabs,
  **+ Sheet**, **Remove sheet** (sheet 1 has the full title block and stays).
- Views: drag to move. Projected views follow their parent. A view projected left or right of its parent slides
  only left-right; above or below, only up-down. A dashed blue line shows a live link.
  Select a view for **Break link**, **Delete view** (Delete key; its projected views stay as free views) and
  **Make a projected view** (above, below, left, right, where the engine can draw that view).
- Scale: sheet scale and each view's own scale. Views keep their positions when a scale changes (ADR-037).
- BOM rows, split / move tables, balloons, detail suggestions, view quality and small-line settings, as in the
  sheet page (`dev/sheet_demo.py`) this replaces as the window the add-in opens.
- Undo (Ctrl+Z, 50 steps), Save (Ctrl+S), Save as, Open, Export PDF, Export DXF. Exports are written beside
  the drawing file.

## Files

| File | What it is |
|---|---|
| `links.py` | View links, projection, sheet and scale rules on the engine's drawing dict |
| `docio.py` | The one load / save module. Every drawing file read or write goes through it |
| `exports.py` | PDF through the engine; DXF (R12, mm, one file per sheet) from the same item list |
| `session.py` | One editing session: drawing, undo, selection, file, model |
| `server.py` | The local server and command line |
| `static/` | The page (`index.html`, `editor.js`): no framework, no build step |

Tests: `tests/test_drawing_editor.py`.

## The drawing file

Today Save writes the engine's drawing JSON with each view's projection link on its view element
(`link: {parent, side, linked}`). View lines are not stored in it; with the model (`--fusion` or `--step`) the
editor draws them again on open. The editable drawing file `.srdrawing` (ADR-059) is defined in
`docs/engine/srdrawing-schema.md`. When that is on main, its reader and writer go in `docio._read_srdrawing` /
`docio._write_srdrawing`; nothing else in the editor changes. Until then a `.srdrawing` path is refused with
that message.

## Not done yet

- Projections the engine cannot draw (left, bottom, back of front, and views of views): the buttons are greyed.
- Moving a view to another sheet; snap and align; multi-select; keep-out areas.
- Opening and saving use typed paths, not a file dialog.
- DXF: no true arcs and circles (polylines), no logo picture (R12 has no picture entity).
