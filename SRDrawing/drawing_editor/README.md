# Drawing editor

The editor window where a generated drawing is reviewed and edited (lifecycle steps 4 and 5 in `docs/SPEC.md`;
ADR-024, ADR-037, ADR-059). It runs outside Fusion as a local page and a small Python server on 127.0.0.1,
standard library only. It lives inside the add-in folder so the add-in can start it from the same clone folder.

It grew out of the editor slice (`research/editor-slice/`, 2026-11-22). The slice drew with the handbuilt-cad
engine; this editor uses this repo's engine (`sheet2d`), and the screen, the PDF are all drawn from
the engine's one sheet item list (`sheet2d.render.render_sheets`), so they cannot drift apart.

## Run it

From Fusion: the **SR Drawing** button reads the design, `generate_sheet.py` builds the drawing, then starts this
editor with the drawing and the read folder (`--drawing ... --fusion ... --open`). It opens in
SR Drawing's own window, one for each drawing, with no browser (ADR-276). A drawing that is open already comes to the
front instead of opening again.

### Its own window

`window_engine.py` sets up the window program once per Windows user, in `%LOCALAPPDATA%\SRDrawing\window-engine`;
`own_window/main.js` is what it runs, from this clone. When it can't be used, the page opens in the browser and the
editor says why (`failed.txt` and `setup.log` in that folder).

A newer engine: set `VERSION` and `SHA256` in `window_engine.py` (the sum of `electron-v<VERSION>-win32-x64.zip` in the
release's `SHASUMS256.txt` on github.com/electron/electron). GitHub's Windows run opens a real window with it. Every PC
fetches it by itself at the next start of Fusion after the SR Tools update.

By hand, from the repo folder:

```
python SRDrawing/drawing_editor/server.py --sample
python SRDrawing/drawing_editor/server.py --drawing PRT-0001.srdrawing     (no model needed)
python SRDrawing/drawing_editor/server.py --drawing DRAFT-BRACKET.srdrawing --fusion READ_FOLDER   (what SR Drawing opens)
python SRDrawing/drawing_editor/server.py --step model.step        (needs OCP)
```

Then open http://127.0.0.1:8770/ (or pass `--open`). A busy port is refused; with `--open` a free one is used.

## Screen layout (ADR-163)

Nothing moves while you work. A tool that does not apply goes grey; it is never hidden or shifted.
- **Top bar**: files (Open, From vault, Save, Save as, PDF), Undo, the file name, who is signed in, Save to vault, settings.
- **Tool ribbon**: Annotate, Projected view, Section view, Selected view, Revisions. Icon over a one or two word name.
- **Side tabs**: Views, Properties, BOM, Sheet, Checks. Clicking a view, dimension, note or rev marker opens Properties;
  letting go returns to the tab before. Checks opens itself when the model has changed. A badge counts BOM and check items.
- **Bottom bar**: sheet tabs, messages, zoom.
Help text goes in a tooltip, not a paragraph.

## What you can do

- Sheets drawn at true scale: zoom Fit, 50 %, 100 % (paper size on screen), 150 %, 200 %. Sheet tabs,
  **+ Sheet**, **Remove sheet** (sheet 1 has the full title block and stays).
- **Model views** panel (ADR-120): small pictures of the eight standard views (front, top, right, left, back,
  bottom, isometric, trimetric) and the design's own Fusion Named Views (custom, kept in the drawing as
  `properties.model_views`). With the model, they are drawn from the STEP in a background process as soon as the
  editor opens (views already on the drawing are reused); the page reads them from `/api/model-views`. Drag one onto
  the sheet, or double-click it for the sheet middle: command `place_model_view` `{view, x, y}`, one undo step, a free
  view at the sheet scale. A picture shows the same visible and tangent lines as the placed view (ADR-163). `palette_panel.py`; directions in `sheet2d/project.py`, pictures in `sheet2d/palette.py`.
- **Dimensions** (ADR-135, ADR-137): **Smart dimension** picks like SOLIDWORKS Smart Dimension. It lights the
  edge, corner, circle or arc under the mouse and names it. A hole, circle, arc or chamfer shows its own dimension
  at once (hole callout, diameter, radius, C note) as a live preview on the pointer: click to place it, or pick a
  second item. A plain edge, corner or point shows nothing until a second pick (the same edge again = its length).
  Two picks preview the distance (hole centre to centre, hole from a corner, wall or point, edge to edge) or, for two
  lines that are not parallel, the angle; move the pointer to choose horizontal, vertical or aligned (or the
  angle's side), right-click to lock it, click to place. Shift on a circle measures to its near side; the panel
  sets each round end to Centre, Near side (min) or Far side (max). Ctrl+click puts the text on a line. Esc undoes
  the last pick, and stops the tool when nothing is picked. Hole callouts use the model's holes with ISO
  symbols (⌴ counterbore, ⌵ countersink, ↧ depth, M6x1 - 6H threads). Click a dimension's text to select it,
  drag to move it, Delete to remove it; set a second unit in the panel. Decimals, beside the tolerance of any
  size, adds zeros for a tighter row of the tolerance block (ADR-326); fewer than the model has is refused. Every dimension is tied to
  the model: it follows its view and shows the true size at any scale. The drawing's units come from the model. A 3D view
  (isometric, trimetric, most exploded views) takes no size; a section, or a front, top or side view does (ADR-302).
- **Rebuild** (ADR-298, `fusion_link.py`, in Fusion `fusion_door.py`; Ctrl+B): the model in Fusion changed, saved or not.
  SR Tools reads the design in front again, then properties, BOM and every view follow in one undo step. Views keep place
  and scale, notes follow their edges, typed values stay; a note whose edge is gone is outlined orange and listed under
  Drawing checks, and Save to vault waits until it is picked again or deleted. It says which design to open when Fusion is
  closed, another design is in front or a command is open, and never reads another design. The editor finds the add-in
  through `fusion.json` in the settings folder (port and token, this PC only). A save in Fusion makes the button yellow;
  nothing is rebuilt by itself. Save to vault asks Fusion whether the design changed since it was read (`model_stamp.py`).
- **Views drawn in the background** (ADR-176, `view_jobs.py`): placing or changing a section, exploded or detail view, a
  view's display mode, and the views of a **Rebuild** answer at once. The view shows a "Drawing…" badge until its lines land; notes,
  dimensions and moves work meanwhile (while every view is drawn again: looking only). Save to vault and PDF wait until all are in.
  One worker process keeps the model loaded for the next view and ends after ten quiet minutes. `/api/drawing` says how
  far it is.
- **Detail view** (ADR-176): select a view, press **Detail**, click the middle, the edge of the circle and the place. It is
  drawn at twice its parent's scale; change that under Scales. Commands `add_detail_view`, `set_detail`.
- **Arranging** (ADR-177, `arrange.py`, `static/arrange.js`): drag snaps to other views (Alt: off), Ctrl-click or a box picks
  several, **Line up** and **Sheet** in Properties, or drop a view on a sheet tab. Arrows nudge, Ctrl+Y redoes, the wheel
  zooms, the middle button pans, F fits. Commands `move_items`, `delete_items`, `line_up`, `views_to_sheet`, `redo`.
- **Numbered notes** (ADR-180, `static/notes.js`): the Notes list in the Sheet tab, one list per sheet, and each note's flag.
  A picked balloon, flag or note shows a dot on its leader's tip: drag it onto another part or edge.
- **The design's one drawing** (ADR-173): the SR Drawing button opens the drawing a design already has with the new model
  beside it. The editor that has it open takes the model itself (`POST /api/new-read`, with the token the editor wrote
  into the drawing folder's `link.json`), keeps unsaved work, and the page opens again; the older page says so.
- **Exploded views** (ADR-123, under the Model views panel): with the model, the engine writes its copy of the STEP
  for sparkCAD's explode planner in the background (`/api/explode/copy.glb`, cached by fingerprint); the page runs the
  planner script (`/explode-planner.js`: the copy in `static/`, built by `tools/explode_bundle/build.sh`, or
  `SRDP_EXPLODE_PLANNER`) in a Web Worker and sends
  its answer (`explode_plan`). Cards: Exploded, Exploded every part, one per subassembly. Drag or double-click places
  one (`place_exploded_view`), drawn from the model with the parts moved. A selected exploded view has Explode lines
  (Simple / All / Off), Looks from, Draw explode line (two clicks, bent onto a model axis), Edit lines by hand, Delete
  last hand line. A model change leaves it "Out of date" until the new plan comes in (`replan_exploded`).
  `explode_panel.py`; drawing in `sheet2d/exploded.py`, `vieweng.xq.render_exploded`, copy in `vieweng/explode_copy.py`.
- **3D explode window** (ADR-129): **Edit explode in 3D…** on a selected exploded view opens sparkCAD's own 3D scene
  (`/explode-editor.js`, `static/explode-editor.js`, built by `tools/explode_bundle/build.sh`) over the editor with the
  view's parts. Click picks a part (its subassembly when the view moves it as a block; Alt alone), Ctrl/Shift adds;
  dragging a picked part along a model axis adds one step (X/Y/Z switch, Shift 5 mm, Esc cancels). Step list (axis,
  length, order, delete), Back to planner steps, per-part explode line (as mode / always / never), Undo / Redo. Done
  sends `set_explode_steps` and the view is drawn again; Cancel changes nothing. Data: `explode_editor_data`.
  A handle on the selection (ADR-142): arrows move along an axis; parts never turn. **Use this angle** keeps the window's viewing direction and Done
  draws the sheet view from it (same undo step).
- Views: drag to move. Projected views follow their parent. A view projected left or right of its parent slides
  only left-right; above or below, only up-down. The Properties tab shows
  **Linked to FRONT** or **Free**; no link line is drawn on the sheet (ADR-163).
  Select a view for **Break link**, **Delete view** (Delete key; its projected views stay as free views) and
  **Make a projected view** (above, below, left, right; any view that looks along one direction, ADR-120).
- **Section view** (ADR-140, cut from the model ADR-117): select a view, then Horizontal, Vertical (one click),
  Auxiliary (two clicks, Shift 15 degree steps) or Stepped (click the corners, double-click or Enter ends). Clicks
  snap to hole centres and corners; a live preview shows the cut, arrows, letter and frame. Move to the side the
  section goes (third angle: the arrows point away from it; F flips them), click to place it in line with the parent
  (Ctrl: anywhere). A selected section has Arrows (look either way), Letter, Arrow size, Letter height, Cut line style
  and Edit cut line. Commands `add_section_view`, `set_section`.
- **Notes** (ADR-141): Note, click the note's place, then an edge for its leader (Enter: no leader). Bold, italic,
  underline, superscript, subscript, bullets, size and symbol buttons (diameter, plus-minus, degree, counterbore,
  countersink, depth). The leader is tied to the model and follows the view. Double-click to edit, drag to move,
  Delete removes. The PDF prints notes exactly as shown.
- **Revisions** (ADR-098, ADR-148): **New Rev…** adds the next rev-log row (your initials, a description you can edit
  any time, today's date as a draft until sparkCAD stamps the approval date) and turns on **Rev marker**. Click beside
  each thing that changed (a balloon, BOM row, note or a spot on a view): the triangle goes in the nearest free spot
  and follows that thing. Drag to move, Delete removes. Every rev after A needs a marker; old ones stay; Save to vault
  refuses a drawing with one missing. New Rev waits until the newest rev is approved.
- Scale: sheet scale and each view's own scale. Views keep their positions when a scale changes (ADR-037).
- BOM rows, split / move tables, balloons, detail suggestions, view quality and small-line settings.
- BOM cells are locked to the part files (ADR-134). Click a row: its cells show as locked; only **MFR P/N** can be
  typed (Enter applies; a blue * marks it). Right-click a row: **Edit MFR P/N**, **Reset to linked**, **Mark
  checked**. Opened beside a Fusion read of the same design, the BOM refreshes from it and lists what changed.
- Add balloons (view tools): click parts in a standard or exploded view; each balloon takes the part's BOM item and
  follows the part (ADR-131). Click a balloon, then Delete, to remove it.
- 3D explode window: hide parts (eye, H, Shift+H shows all) and "Save as new state"; saved states sit in the side
  panel, drag one onto the sheet for a view, and editing a state redraws all its views (ADR-131).
- Undo (Ctrl+Z, 50 steps), Save (Ctrl+S), Save as, Open, Export PDF. Exports are written beside
  the drawing file.
- **From vault** (ADR-112, ADR-303): pick a part and open its drawing here, its model in Fusion (`SRDrawing/vault_open.py`), or
  both. Checked out to you in sparkCAD first: the `.srdrawing` and STEP come down into `vault-work/<part number>` in the
  settings folder, to change; Save to vault sends only what changed. Anything else opens view only from a temporary folder: the
  mark is in the drawing itself, so no copy of it ever goes to the vault. Which version opens is sparkCAD's answer (ADR-338). Command `open_from_vault` (`what`).
- Explode states to sparkCAD (ADR-136): when the drawing has named explode states planned on this model, Save to
  vault also sends `<name>.explode.glb` (the 3D copy they were made on) and `<name>.explode-states.json`; sparkCAD's
  3D viewer lists the states in its explode picker. States made on an older model are not sent; the message says so.
- No DXF (ADR-127, Daniel 2026-12-12): the machines run on the DXF Fusion exports itself. SR Drawing has
  Fusion write it with the STEP (ADR-311); nobody attaches one, and no 3MF is made (ADR-335).
- One universal Part (ADR-166): how it is made is the PROCESS note, edited on the Sheet tab or in Save to vault, with a
  suggestion from the model to accept (command `set_process`). **Pick steps…** ticks more than one, each kept on its own (ADR-314). Save to vault shows the cut file that
  goes along, or that the part is made from the STEP: the steps decide alone (ADR-335). A type list shows only when sparkCAD offers more than one
  type for the item (`set_part_type`); the last list read is kept in `sparkcad-part-types.json` for offline use.
- View quality: the quality every new view starts at; each view's own Quality overrides it (ADR-077).
- Tolerance (ADR-146): select a dimension; its Tolerance box sets General, Basic, Bilateral, Limit, Symmetric,
  Reference or an ISO 286 fit (class like H7/g6, with or without typed deviations). Command `set_dimension_tol`. Every size
  takes one (ADR-295): click a table cell, a slot, radius or flat pattern size; an ordinate's menu has **Tolerance and text…**. A callout with
  more than one number asks which. None is filled in, and the number itself comes from the model.
- Text (ADR-190): words before and after a dimension's or hole callout's value, and a line below it (`2X`, `TYP`,
  `DEBURR`). The value itself always comes from the model. Command `set_dimension_text`.
- Checks tab (ADR-190): also names views on top of each other and anything on the title block, tolerance block, revision
  table, BOM table or border (`sheetchecks.py`). A click selects the item on its sheet. It never stops a save.
- Bolt circle centerline (ADR-145): Dimensions panel > Bolt circle, click 3+ holes of a view, Enter. Right-click a
  view, dimension, note or blank sheet for its menu. Pick dots keep their screen size at any zoom.
- Agent helpers (ADR-144): four commands for an AI agent or a script, through the same sign-in and undo.
  `agent_query` (`what`: summary, views, geometry of a `view`, holes, notes, dimensions, free_space) answers with
  stable ids made from the model geometry; `agent_apply` runs a list of `{name, args}` commands as one undo step
  (`dry_run` puts the drawing back; a failing command keeps nothing); `agent_render` gives a sheet as a PNG;
  `agent_check` gives the export checks plus overlapping views and notes. An MCP server over them:
  `python -m drawing_editor.mcp_server [--port 8770]` (run from `SRDrawing`, with the editor open and signed in).

## Files

| File | What it is |
|---|---|
| `links.py` | View links, projection, sheet and scale rules on the engine's drawing dict |
| `docio.py` | The one load / save module. Every drawing file read or write goes through it |
| `exports.py` | PDF through the engine. No DXF (ADR-127) |
| `session.py` | One editing session: drawing, undo, selection, file, model |
| `palette_panel.py` | The Model views panel: background run, pictures, `place_model_view` (ADR-120) |
| `explode_panel.py` | Exploded views: the planner's model copy, the plan from the page, `place_exploded_view` (ADR-123) |
| `server.py` | The local server and command line |
| `agent.py` | Agent helpers: batch apply, query, PNG render, layout check (ADR-144) |
| `mcp_server.py` | MCP server (stdio) over the agent helpers, talking to a running editor (ADR-144) |
| `static/` | The page (`index.html`, `editor.js`): no framework, no build step |

Tests: `tests/test_drawing_editor.py`.

## The drawing file

Save to a `.srdrawing` path writes the editable drawing file (ADR-059, `docs/engine/srdrawing-schema.md`) through
the engine's own reader and writer (`sheet2d.drawingfile`): the drawing, each view's projection link
(`link: {parent, side, linked}`), every view's 2D lines and the fingerprint of the STEP the views came from
(known when the editor was started with `--step`, or kept from the `.srdrawing` it opened). So a saved drawing
reopens with its view lines and without the STEP or Fusion.

File names (ADR-075): `<part number>.srdrawing`, or `DRAFT-<title>.srdrawing` while the drawing has no part
number. Save on a `DRAFT-` file whose drawing now has a part number writes `<part number>.srdrawing` beside it and
removes the draft file; if that name is already taken by another drawing, nothing is written and Save says so.

Any other name writes the engine's drawing JSON, which has the links but no view lines; with the model
(`--fusion` or `--step`) the editor draws them again on open.

## Projection

The drawing's projection (`set_projection`) decides where a projected view goes. Third angle: the top view above
the front, the right view to its right. First angle: the top view below the front, the right view to its left.
**Make a projected view** offers every side of a view that looks along one direction (ADR-120): in third angle the view drawn on a side is the one seen from that side, in first angle the one seen from the opposite side. Isometric, trimetric, detail and section views offer none.

## Not done yet

- Moving a view to another sheet; snap and align; multi-select; keep-out areas.
- Opening and saving use typed paths, not a file dialog.
