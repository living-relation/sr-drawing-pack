# Sheet editor

The add-in folder contains a sheet editor, `sheet2d`. It draws size B sheets (11 by 17 inches, 431.8 by 279.4 mm) and writes a PDF. It does not use Fusion's drawing sheets. The SR Drawing button builds its sheet with it and opens the drawing editor.

The same commands serve a future Fusion panel and an agent. A command takes the drawing as a dict and returns a new dict. Nothing here imports Fusion.

## Drawing dict

`execute(None, ...)` starts a new drawing. After that, keep the `document` from each result and pass it back.

The dict holds:

- `properties` — project, title, part number (`pn`), rev, material, scale, units, date, drawn, source, and an optional `tol` string
- `draft` — a draft number, or null
- `revlog` — release rows (rev, description, by, date)
- `bom` — rows with a stable `key` and a display `item` number
- `notes` — notes with a stable `key`
- `sheets` — ordered sheets, each with elements (view frame, dimension, hole callout, BOM region, notes block, balloon, note flag)
- `sizes` — extra sheet sizes. Size B is always available.
- `hole_tol` — the size and position tolerance for every hole in the file, or null
- `suggestions` — open, accepted or dismissed suggestions for the engineer (never printed)

`save` writes that dict as JSON. `load` reads it back. The editable drawing file is `save_drawing_file`: one
`<part number>.srdrawing` file with that dict, every view's 2D lines and the STEP fingerprint, so it opens without
the STEP (`open_drawing_file`). Its schema is [srdrawing-schema.md](srdrawing-schema.md).

Title fields are linked. `set_title` changes the document, and every sheet shows the new value on the next export. `SHEET` is `n OF m` from the sheet order. A sheet can set its own scale. The SCALE box always prints a ratio, so words such as `AS SHOWN` are refused (ADR-332).

The top row of the title block is the COMPANY box, the full block width (ADR-149). It shows who owns the design (`formats.owner_of`, ADR-204): the Spark logo, locked, unless the drawing's `customer` property has a name; then the customer's logo, else their name. sparkCAD serves the Spark logo at sign-in (`spark-logo.svg` in the formats folder), and a saved drawing carries it in `spark_logo`. Without a copy the row reads SPARK ROBOTIC. There is no PROJECT box in the built-in format (a saved company format that has one still fills it from the design's project).

## Commands

Call `execute(document, name, args)`. `args` is a dict. The result is always:

```python
{'document': {...}, 'result': {...}}
```

The dict you passed is not changed.

Pass an `id` or `key` when you create something. Sending the same command again updates that item instead of adding a second one. Removing a missing id does nothing.

| Command | What it does |
| --- | --- |
| `list_commands` | The command names |
| `add_sheet` | Add a sheet. It takes the size the other sheets have (`B` for the first). Optional `scale` |
| `remove_sheet` | Remove a sheet and the items placed on it |
| `reorder_sheets` | `order` lists every sheet id once |
| `add_sheet_size` | Register another size on this drawing (`name`, `width`, `height`, `label`) |
| `set_sheet_size` | Change the size of every sheet (`size`). All sheets share one size. The generated views are laid out again for the new room; the sheet scale steps down only when they no longer fit (ADR-222) |
| `set_projection` | `projection`: `third` (default) or `first`, for the whole drawing. Generated views are laid out again |
| `set_title` | Set one linked field (`field`, `value`) |
| `title_block` | The values one sheet will draw, including `n OF m` |
| `add_revision` | Add or update a rev-log row. Needs `rev`, `desc`, `by`, `date` |
| `revision_table` | The rows sheet 1 will draw |
| `load_revlog` / `save_revlog` | Read or write `REVLOG.md` |
| `set_draft` | `n` is the draft number, or null to clear it |
| `add_bom_row` / `remove_bom_row` | BOM rows, for builders (the model, samples, tests); an existing row's locked cells never change (ADR-134) |
| `edit_bom_row` | Type a MFR P/N (`mfr`); every other cell is locked to the part file and refused (ADR-134) |
| `reset_bom_mfr` | Reset to linked: the part's own MFR P/N comes back |
| `refresh_bom` | `components`: the model's list again; locked cells refresh, typed MFR P/N stay, rows keep keys and items, added / changed / removed rows are flagged |
| `check_bom_row` | Clear a flag: `key` (a row), `removed` (a removed-row note), or neither (all) |
| `renumber_bom` | New item numbers in list order. Balloons follow the row key |
| `load_bom_components` | A list of records with `part_number`, `description`, `material`, `qty` |
| `bom_from_components` | Roll the assembly component list up to one row per part and place the table (`anchor`: `bottom_left` default, or `above_title`) |
| `place_bom` / `move_bom` / `remove_bom` | A BOM table piece: `sheet`, `anchor` (`bottom_left` default, `above_title`, `free`); a free piece also takes `x1`, `ytop`, `max_height` (mm) |
| `split_table` | Split a BOM piece `above` or `below` a `row`. The new piece keeps its header; `anchor` or `x1`/`ytop`/`max_height` place it |
| `merge_tables` | Merge a split piece back into the piece before it |
| `select_bom_row` | A row's `thumbnail`, and the balloons and views to highlight for it |
| `layout_bom` | Which rows fit in each region |
| `place_balloon` / `move_balloon` / `delete_balloon` | An item balloon. Stores `bom_key`, not a frozen number. Dragging keeps `ax` and `ay` |
| `auto_balloons` | Balloons with leaders on one view (trimetric by default). `layout`, `reverse`, `ignore_multiple`, `magnetic` |
| `add_note` / `edit_note` / `delete_note` | Numbered notes; `sheet` makes it that sheet's own note and places its notes block (ADR-180) |
| `place_notes` / `move_notes` / `delete_notes` | Where the notes block sits |
| `place_note_flag` / `move_note_flag` / `delete_note_flag` | A flag balloon. Stores `note_key` |
| `place_view` / `move_view` / `delete_view` | A view frame: `kind` (`standard`, `section`, `auxiliary`), `label`, `letter`, `scale`, `show_label`, `style`, `link` (`{parent, side, linked}`: the view it was projected from and the side it sits on; `null` frees it). Deleting a view leaves its projected children as free views. A detail view is not added here |
| `set_view_style` | A view's display (ADR-074): `style` (`shaded` (with edges), `shaded_plain` (no lines), `visible` default, `hidden_dashed`, `wireframe`), `quality` (`high` default, `draft`). Tangent edges have no setting (ADR-164). A setting left out keeps its value. `update_needed` says the lines must be projected again (`viewsheet.refresh_views` from a STEP; the drawing editor does it from the model) |
| `view_caption` | The caption lines a view will print. Empty for a view at the sheet scale |
| `set_view_scale` | Set a view's `scale` (`1:30`, `2:1`, any ratio) or `sheet` to follow the sheet scale. Its projected views and sections take it too; a view that follows a parent refuses it (ADR-209). Generated views are laid out again; `problems` lists anything that no longer fits |
| `set_sheet_scale` | Set one `sheet`'s scale (title block; every sheet when none is named). Every view on it moves the same number of steps on the standard list (ADR-209). Generated views are laid out again |
| `set_view_options` | `min_line_mm` and `small_feature_mm` for generated views (see "Small lines and hardware") |
| `add_detail_view` | Engineer only: add or edit a detail view with the SOLIDWORKS Detail View options (below) |
| `suggest_details` / `add_suggestion` | Record suggestions for the engineer. Changes no sheet |
| `list_suggestions` / `status_bar` | The suggestions, and the yellow `!` indicator for the status bar |
| `accept_suggestion` / `dismiss_suggestion` | The engineer's answer. Accept adds the detail view |
| `set_tolerance_tiers` | The block tolerance by decimals (`tiers`), and `angle`. `clear` goes back to the unit defaults |
| `set_hole_tolerance` | One `size` and `position` tolerance for every hole, and `show` (`note`, `callout`, `both`). `clear` removes it |
| `place_dimension` / `move_dimension` / `delete_dimension` | A linear dimension with an optional `tol` |
| `place_hole_callout` / `move_hole_callout` / `delete_hole_callout` | A hole callout with a leader: `count`, `dia` or `thread` + `tap_drill`, depths |
| `sheet_marks` | Balloons and note flags on one sheet, with the numbers they show now |
| `check` | Warnings. Export still runs |
| `export_pdf` | Write the PDF (`path`) |
| `save` / `load` | The drawing JSON |
| `save_drawing_file` / `open_drawing_file` | The `.srdrawing` file: the drawing, every view's lines and the STEP fingerprint (`step`, or `step_sha256` + `step_name`) |

Named functions do the same thing: `api.set_title(document, field='title', value='BRACKET')`.

Rev letters skip I, L, O and Q (ADR-164). `add_revision` refuses a clerical rev such as `C.01` (use `set_title` for that; it does not add a log row). Rev A is always "Initial", and that row sets DRAWN. The sheet shows the newest rows when the log is long. Dates in the log are dd/mm/yy.

`set_draft` prints `DRAFT n, NOT RELEASED` and a light watermark. It does not change the rev letter and it does not add a `.01` row.

A BOM region that fills continues into the next region, on the same sheet or another. The continuation is labeled `BILL OF MATERIALS (CONT.)`. Rows that still do not fit are listed in `overflow` and are not drawn.

`load_bom_components` takes plain records. It does not read Fusion. A later stage can fill those records from SR BOM properties on the components.

`check` warns if the title rev letter does not match the newest log row, if initials look wrong, if two BOM rows share an item number, if the tolerance text needs more lines than its block holds, if a BOM region has no height, overlaps the title block or the rev table, or runs off the sheet, if BOM rows do not fit, or if a balloon points at a missing row. The PDF is still written, so a drawing can be saved in the middle of an edit. `place_bom` rejects a `max_height` of 0 or less.

The PDF embeds DejaVu Sans (the same family as the filed drawings), subset to the glyphs that PDF uses (the font name carries the usual six-letter subset tag), with a ToUnicode map so the text stays searchable. Diameter (⌀), ≤, and ≥ draw as themselves. A character the font does not have is named in the export warnings. BOM text uses the handbuilt BOM size: 2.0 mm, drawn at 7.874 pt.

## Sheets, projection and view styles

- **Sheets.** Sheet 1 draws the full title block and the rev table. Sheets 2 and on draw one thin
  strip (10 mm, ADR-155): `TOLERANCES + NOTES: SEE SHEET 1`, COMPANY, PART / DWG NO., REV, SIZE, SCALE (that sheet's
  scale, ADR-075), UNITS and SHEET n OF m; no rev table. The strip names the notes only when they are on sheet 1. Only sheet 1 uses
  the full block. All sheets share one size; `set_sheet_size` changes every sheet, and `check` warns about an old
  drawing that mixes sizes. A drawing can keep its own continuation format under `formats['B:continuation']`.
- **Projection.** Third angle (default): top above front, right to the right. First angle (`set_projection`): top
  below front, right view to the left of front. A box across the bottom of the tolerance block names it (`3RD ANGLE` /
  `1ST ANGLE`, ADR-218) and draws the matching symbol: the cone's narrow end points toward the circles in third angle, away from them in first angle
  (ISO 5456-2, ASME Y14.3).
- **Projected views.** The generated top and right views are linked to the front view (`link`, the drawing
  editor's field): sides `top` / `right` in third angle, `bottom` / `left` in first angle.
- **View display (ADR-074).** Each view has a mode, like a SOLIDWORKS drawing view: shaded with edges (`shaded`: a
  shaded picture under the visible edges; the PDF and the screen show the picture), shaded (`shaded_plain`: the
  picture and no lines, ADR-164), hidden
  lines removed (`visible`, the default), hidden lines visible (`hidden_dashed`: hidden edges added as dashed lines,
  except where a visible line covers them) and wireframe (every edge and silhouette, solid). Each view also has a
  quality (`high` = Exact Lines, `draft` = Quick Look). Tangent edges always print dashed (ADR-164).
  In the drawing editor, select a view and pick Mode and Quality under "Display"; its lines are made
  again from the model. A drawing opened without the model asks for the design to be opened from Fusion. `viewsheet.build_step_sheet(step, ...,
  styles={'right': 'wireframe'}, qualities=...)` makes a sheet from a STEP with the exact-edge engine;
  `viewsheet.refresh_views(doc, step)` projects again the views whose display changed.

## Title block format

The title block is a template for the sheet size, edited on its own page (`python dev/title_editor.py`, then http://127.0.0.1:8766/). That page is not the sheet editor. Drag a box to move it, set its width and height to resize it, add or remove a box, and drop in a company logo (PNG or SVG). The PDF draws that picture, not an empty frame. Save keeps a file per size: A, B, C, D, and the metric sizes A4, A3, A2, A1 and A0. A sheet draws the template saved for its size. Company and project still come from the design, and stay blank when the design has neither.

The options follow SOLIDWORKS Edit Sheet Format ([sheet formats](https://help.solidworks.com/2021/english/SolidWorks/sldworks/c_sheet_formats.htm)): move and resize the format geometry, and keep a different format for each sheet size.

## View labels and scale

The sheet scale is set per sheet: sheet 1's is the title-block `scale`, another sheet has its own `scale`. Views follow these rules (`annotate.view_caption`):

- A view with no `scale`, or the same scale as the sheet, prints no view label and no scale label.
- Default views never print their name: front, top, bottom, left, right, back, side, isometric, trimetric, dimetric, pictorial. `FRONT VIEW` counts too.
- A view at a different scale gets a subtitle: `SCALE 1:1`. A view with its own name (not a default name) at a different scale also prints the name above it.
- `show_label: true` prints the view's `label` even at the sheet scale. Use it only when the user wants that label. `check` warns when a default view asks for one.
- Detail and section views (`kind` `detail` or `section`, with a `letter`) always print `DETAIL B` or `SECTION A-A`. They add `SCALE 2:1` only when their scale differs.
- The engine never adds a detail view, and `place_view` cannot create one. See "Detail views" and "Suggestions" below.
- A sheet with no scale of its own prints the drawing's, which is sheet 1's, or 1:1 when that has none either (ADR-332).

The caption sits under the view frame. The small bracketed name in the frame corner marks an empty frame for the editor; it is not a view label.

`check` warns about a detail or section with no letter, a letter used twice, a scale that is not a ratio.

## Drawing options follow SOLIDWORKS

When a drawing item is added, the options offered to the user follow the SOLIDWORKS drawing editor (its PropertyManagers and table menus). SOLIDWORKS is the reference for what options to give. Name the SOLIDWORKS help page in the code or docs when an item is added.

## Block tolerance

The block tolerance prints in its own box joined to the title block (`BLOCK TOLERANCE`). Every block reads the same (ADR-218,
handbuilt-cad DRAWING-RULES 58): the unit, `TOLERANCES:`, a row per number of decimals, `ANGLES ±1°`, `INTERPRET PER ASME Y14.5-2018`.
Until the engineer picks a new part's process the box prints `TOLERANCES: NOT SET`, `PROCESS NOT PICKED`, and Save to vault stops (ADR-301).
The values follow how the part is made (the process note); a note that names several ways takes the loosest of each row.

| Made by | Read from | `X` (inch `.X`) | `X.X` (inch `.XX`) | `X.XX` (inch `.XXX`) |
| --- | --- | --- | --- | --- |
| nothing named, assembly, milled, turned, routed, laser, CO2 laser, punched, circuit board | ISO 2768-m | ±2 (.1) | ±0.3 (.01) | ±0.20 (.008) |
| waterjet; press brake; MJF, SLS, SLA or other print; machined plastic or wood | ISO 2768-c | ±4 (.2) | ±0.8 (.03) | ±0.50 (.020) |
| FDM / FFF print; plasma | ISO 2768-v | ±8 (.3) | ±1.5 (.06) | ±1.00 (.039) |
| welded | ISO 13920-B | ±6 (.2) | ±2.0 (.08) | ±1.00 (.039) |

As of handbuilt-cad 0108 (ADR-222): every row is a value from the standard's own table, in mm (`X.XX`: over 6 up to 30 mm,
`X.X`: over 30 up to 120 mm, `X`: over 2000 up to 4000 mm); the inch block prints them converted. The values are locked: they
change only in handbuilt-cad, and only to follow a different standard. The block is the loose, general tolerance; a tighter
one is written beside the dimension that needs it (own tolerance on a dimension, ADR-190), never in the block. The block
names no standard. The handbuilt-cad template id this copy matches is in `hb-drawing-template.json` in this folder.

Metal cut over .13 thick takes the ISO 2768-c row at least; a bend longer than 24 in makes the angles ±2°. A harness has length rows
of its own and no angle row. Engraved marks in the process note add one row for their position. An assembly gets the first row
unless it is a harness or a circuit board. With no unit read the block has no length rows and the drawing check says so. The
table is `sheet2d/processes.py` (`TOL_STD`, `TOL_CLASS`), copied from handbuilt-cad, which changes first.

A dimension that needs a tighter tolerance gets its own (ADR-146). `set_tolerance_tiers` with `tiers: [{'decimals': 1, 'value': 0.3}, ...]` and `angle` sets rows by decimals instead (an override; `clear` goes back to the rows above). The values are shop values for general manufacturing, not taken from a standard. A `tol` text set with `set_title` replaces the generated box text (`check` warns when both are set, and when it names other units than the drawing's; Save to vault refuses the second). Inch values print without a leading zero (`.500`).

The sheet size has its own box in the title block and shows the size letter only (`B`). `title_block` returns `size` (`B`) and `size_label` (`B (11x17)`).

## Dimensions tied to the model (ADR-135)

Every dimension, hole callout, balloon and note flag that touches a view stores the model point it touches
(`anchors`: corner, circle or arc centre and radius, point on an edge) and the view placement it was drawn at
(`bind`). After every command its paper points are put where the view now shows them, so moving, rescaling or
redrawing a view carries its notes, and a dimension's value is the model's true size at any scale.

| Command | What it does |
|---|---|
| `smart_dimension` | `picks` (1 or 2 sheet points on one view) and `at` (the text spot). One pick: hole callout, diameter, radius, chamfer note or edge length; two: a distance. Optional `orient`, `measure`, `tol`, `decimals`, `alt_units`, `alt_decimals`, `features` or `step` (the model's holes). |
| `snap_at` | What a click at `x`, `y` would pick and what it is; changes nothing (the editor's hover). |
| `move_annotation` | Drag a dimension's or hole callout's text to `x`, `y`. |
| `set_dimension_units` | A dimension's alternate unit (`mm`, `in` or none): `25.30 [.996]`. `decimals` (any size, `part` as below) adds zeros to the model's number, see "Decimals of a size". |
| `set_dimension_tol` | The engineer's own tolerance on a dimension or on one number of a hole callout (`part`: `size`, `depth`, `cbore0`...; ADR-146, ADR-295). |
| `set_dimension_text` | Own words round a dimension's or hole callout's value: `before`, `after`, `below` (ADR-190). |
| `set_drawing_units` | The drawing's units from the model's own unit name (Fusion or STEP); unknown is flagged. |
| `place_center_mark` / `delete_center_mark` | Centre mark on a circle: a small cross inside it (ADR-167). |
| `update_views` | The model changed: draw every view again from `step` where it stands and find every note again (kept, moved, lost). |

## Dimension tolerances

Every dimension takes an optional `tol`. A dimension that follows the block tolerance prints no tolerance text: with no `tol`, or with a `tol` equal to the block value for its decimals, it prints the value only. A `tol` prints only when it is tighter than, or different from, the block (`check` warns about one that matches the block and so does not print).

| `tol` | Prints |
| --- | --- |
| `{'kind': 'pm', 'value': 0.02}` | `25.00 ±0.02` |
| `{'kind': 'dev', 'plus': 0.1, 'minus': 0}` | `6.6 +0.1/-0` (equal plus and minus print as ±) |
| `{'kind': 'limits', 'plus': 0.05, 'minus': 0}` or `{'kind': 'limits', 'upper': 20.1, 'lower': 19.9}` | the upper limit over the lower limit |
| `{'kind': 'basic'}` | the value in a box |
| `{'kind': 'ref'}` | `(50.00)` |

Add `decimals` to set the digits; they also pick the block tier. Plus and minus are sizes (0 or more); both 0 is refused. `tol: null` on `move_dimension` goes back to the block tolerance.

`place_dimension` takes two points (`x1`, `y1`, `x2`, `y2`, sheet mm), `orient` (`h`, `v`, `aligned`) and `offset`. `value` is the printed number or text. Without `value`, the length is measured on the sheet and divided by the scale of the linked `view`, or the sheet scale.

## Hole callouts

A hole callout prints what the model has: diameter, depth or THRU, counterbore, countersink, and the thread Fusion names. There is no tolerance for all holes at once: a hole follows the title block unless the engineer types a tolerance on it (ADR-295). A thread cut in the model that Fusion gives no name for prints what it measures (`THREAD ⌀6.0 X 1 PITCH`), never a guessed size, pitch or class. The bore under a thread has its own line only when it is deeper than the thread, with its modeled diameter.

## Decimals of a size

The model gives them (ADR-295, `sheet2d/units.py`): the decimals the engineer typed in Fusion on that very feature (`properties.typed_sizes`, `typed_for`), else those of the model's exact number (up to 3 in mm, 4 in inches; a 64th prints 4), else 1 in mm and 2 in inches. Never fewer than those two. A tolerance never changes them.

The engineer can add zeros to any one size to pick a tighter row of the tolerance block (ADR-326, handbuilt-cad DRAWING-RULES 50c): 20.0 prints 20.00, and the part does not change. Only zeros: fewer decimals than the model's are refused with the model's size named, and a size with no exact number shows its own next decimal (143.04698 prints 143.0, 143.05 or 143.047). They are kept as `decimals`, or `places` {part: decimals}, beside the size's own tolerance. A thread's name and a bend's allowance and deduction take none; an angle's change no tolerance. An agent adds them only when the engineer asks.
 Checks lists a size with more decimals than the tolerance block has rows, and one typed two ways in Fusion where nothing tells which feature it is.

## Detail views

Detail views are never added automatically, and `place_view` cannot create one. The engineer adds one with `add_detail_view`, or accepts a suggestion. Both ways use the same options. The options follow the SOLIDWORKS Detail View PropertyManager ([help](https://my.solidworks.com/reader/onlinehelp/2021%252Fenglish%252Fsolidworks%252Fsldworks%252Fhidd_dve_detail_circle.htm/detail-view-propertymanager), [detail circle styles](https://my.solidworks.com/reader/onlinehelp/2021%252Fenglish%252Fswconnected%252Fswdotworks%252Fr_detail_circle_styles.htm/detail-circle-styles)):

| Option | Values |
| --- | --- |
| `parent` | the view the detail is taken from |
| `boundary` | `circle` (`cx`, `cy`, `r`, sheet mm on the parent) or `profile` (`points`) |
| `style` | `per_standard` (default), `broken_circle` (circle only, as in SOLIDWORKS), `with_leader`, `no_leader`, `connected` |
| `letter` | the label; omitted, the next free letter (I, O and Q are skipped) |
| `scale_mode` | `sheet`, `parent`, or `custom` (+ `scale`). Custom with no scale uses twice the parent scale |
| `outline` | `full` (default), `jagged` (+ `jagged_intensity` 1-5), `none` |
| `pin_position` | keep the view where it is when its scale changes |
| `scale_hatch` | scale the hatch with the detail view (for details of section views) |
| `label_x`, `label_y` | where the letter goes |

The detail circle and letter draw on the parent view; the outline draws in the detail frame. Inside the frame the
detail draws the model again at the detail's own scale (ADR-165): only the parts under the circle (or profile), with
mesh, edges and depth pixels sized for the detail's paper, in the parent's display, then cut to the boundary. A
detail of a section is cut again; a detail of an exploded view draws its moved parts. A circle cuts the lines
exactly; a profile cuts them at about 1/400 of its size. The detail is drawn again when its circle, scale, display,
parent or model changes; until then it is blank with "Out of date". Here `per_standard` draws the ASME look used by these drawings (circle, leader, letter). In SOLIDWORKS the drafting standard picks it; that exact look was not checked. The twice-the-parent default follows a SOLIDWORKS course text, not the help page. View frames do not move when a scale changes, so `pin_position` is stored for the Fusion side. Hatching is not drawn yet, so `scale_hatch` is stored only.

`check` warns about a detail view whose parent is missing.

## Suggestions

The engine, or an outside AI pass, may suggest a detail view to the engineer. It never adds one.

- `suggest_details` takes feature records `{'id', 'view', 'x', 'y' (sheet mm), 'size' (model mm), 'kind'}` and flags:
  - a section feature (`o_ring_groove`, `groove`, `seal_gland`, `undercut`, `thread_relief`, `snap_ring_groove`), best shown as a detail of a section view;
  - three or more features smaller than 2.5 mm on the sheet within 15 mm of each other, too crowded to dimension at the view's scale. The suggested scale makes the smallest one at least 5 mm.
- `add_suggestion` records one suggestion from an outside pass (`text` is required).
- `status_bar` returns `{'indicator': {'symbol': '!', 'color': 'yellow'}, 'open': n, 'items': [...]}` while any are open, for the app's status bar. `indicator` is null when none are open.
- `accept_suggestion` (with the frame `sheet`, `x`, `y`, `w`, `h`) adds the detail view. `dismiss_suggestion` closes it. The same suggestion is not added twice.

Suggestions never print on the PDF.

## BOM anchors and split tables

A BOM piece's `anchor` sets where it sits. Both anchors follow SOLIDWORKS table anchors ([working with annotation tables](https://my.solidworks.com/reader/onlinehelp/2021%252Fenglish%252Fsolidworks%252Fsldworks%252Fc_working_annotation_tables.htm/working-with-annotation-tables)):

- `bottom_left` (default): the bottom-left corner of the sheet frame; the table grows up. With no `colw` it uses narrower columns (140 mm) so it clears the block tolerance box on size B.
- `above_title`: the right corner directly above the title block, as a parts list, as tall as its rows. On sheet 1 it stops 25 mm under the rev log. An assembly's first drawing uses it, and the views are laid out clear of it.
- `free`: dragged. `x1` is the right edge, `ytop` the top, `max_height` the height limit. `move_bom` with `x1`/`ytop` makes a piece free.

Every piece reads down, header row on top, and prints `BOM CONTINUED ON SHEET n` under its last row when the list goes on on another sheet (ADR-346).

Anchored pieces need no `max_height`; they may use the height of the sheet.

`split_table` splits a piece above or below the selected row, as SOLIDWORKS **Split > Horizontally Above / Below** does. The new piece starts at that row, keeps its header (`BILL OF MATERIALS (CONT.)` and the column heads), goes `above_title` by default, and can be moved like any piece. `merge_tables` merges a piece back (SOLIDWORKS **Merge Tables**). Rows that a fixed-height piece cannot hold before the next split are listed in `overflow`.

## BOM from the assembly, and balloons

`bom_from_components` builds the table from the assembly's component list. Each part is one row. `qty` is how many times that part appears. The columns are item, qty, part number, description, and material when the record has a material. A missing part number or description stays blank. The component name is used as the description only when the record has a name and no description. The table is placed on `sheet` at `bottom_left` (the default) or `above_title` (the corner above the title block). Split and drag are the same as any other BOM piece.

`auto_balloons` puts a balloon with a leader on one view. The default view is the trimetric view. Each balloon stores the BOM row key, so the number on the balloon is that row's item number. Options follow the SOLIDWORKS Auto Balloon PropertyManager ([help](https://my.solidworks.com/reader/onlinehelp/2021%252Fenglish%252Fswconnected%252Fswdotworks%252Fhidd_dve_auto_balloon.htm/auto-balloon-propertymanager)):

| Option | Values |
| --- | --- |
| `view` | the view to balloon; omitted, the trimetric view |
| `layout` | `square` (default), `circular`, `top`, `bottom`, `left`, `right` |
| `reverse` | reverse the order around the view |
| `ignore_multiple` | true (default): one balloon per BOM row. false: one balloon per instance, still showing that row's item number |
| `magnetic` | a straight line through the balloons. Ignored for `circular`, as in SOLIDWORKS |

A component record may include `at` as fractions of the view (`[0.3, 0.6]`) or as sheet millimetres (`{'x': 210, 'y': 150}`). That point is where the leader ends. With no point, the leaders are spread inside the view. Balloons are moved so they do not sit on each other, on a view, on the title block, or on the BOM. In the editor, drag a balloon to move it. The leader end stays put. `move_balloon` does the same.

`select_bom_row` is the hook for clicking a row. It returns the row's `thumbnail` (a path or data URI stored on the row, for example from a Fusion export) and `highlight`: the balloons that point at the row and the views whose `components` list holds the row key or its `component` token. Set `thumbnail` and `component` with `add_bom_row`, `edit_bom_row` or `load_bom_components`, and a view's `components` with `place_view`.

The drawing editor (`SRDrawing/drawing_editor/`) draws that highlight and the thumbnail. Making thumbnails during a Fusion export, filling a view's `components` from Fusion, and splitting the rev table or vertical splits are not done.

## Tolerance block text

The tolerance box does not add an edge-break line. Put that text in the `tol` field only when you want it on that drawing. A `tol` line wider than the box wraps inside it. Lines that already fit are kept as written, so aligned columns keep their spaces.

Sheet rules that this package draws are in `SRDrawing/sheet2d/SHEET-RULES.md`.

## Part dimensions (ADR-160)

`part_dimensions` with `step` (or `features` and `rounds`) makes the sheet `dims`, or brings it up to date with a changed model. Each view there has a `part_dims` element that holds what the model knows about that view (holes, round faces) and the engineer's `edits`; the ordinates, slots, bosses and radii are worked out at each render. Hole callouts are ordinary `hole` elements. `part_tables` draws the hole tables and the note. With `id`, `axis` (`u` across, `v` up) and `at` (the distance in mm) it edits one ordinate: `name` (null restores ours) and `hidden`.

## Weldments (ADR-161)

`weldment` with `on` true and `step` marks an assembly as welded: `vieweng.cutlist.cuts_of` reads each piece's stock, length and cut angles into `properties.weldment.cuts`, and the notes and the weld symbol key are placed on free paper or on a new sheet. `on` false takes it all back. `material` sets process and quality; `notes` true with `note` and `text` rewords a note. The BOM rows stay as they are: `weldment.table` only prints other columns. `place_weld`, `move_weld` and `delete_weld` handle the symbols (element type `weld`, sizes kept in mm, anchor `a` tied to the model). In the editor: the Weldment block, and the Weld symbol tool, which is the Note tool with its own last step.

## Sheet metal (ADR-158)

`sheet_metal` with `facts` (what `fusion_read.sheet_metal_facts` read) turns the drawing into a sheet metal drawing: it sets the MATERIAL line, the tolerance box and the notes, and adds the sheet `flat`. With `key` (`material`, `gauge`, `cut`, `mode`) and `value` it answers one question; `null` clears it. With no arguments it reports. It returns the questions, the first open one, the model problems, and why the drawing may not go to the vault. `accept_limit` (`check`, `where`, `by`, `reason`; `on` false takes it back) accepts one shape limit as designed (ADR-255). Facts, answers and acceptances are kept in `properties.sheet_metal`; every text is worked out from them at each render, never stored.

## View engines

Lines come from exact model edges. A mesh is only the depth picture that decides which of those edges are visible. The old engine that drew the mesh's own edges is not a choice.

Every view has its own quality (ADR-074). The drawing-wide **View quality** (`set_view_preset`, stored as
`view_preset`) is the quality every new view starts at; a view's own Quality overrides it, and views already on the
drawing keep theirs (ADR-077). The same two words:

| Quality | What it asks for |
| --- | --- |
| Draft | XQ Quick Look: a coarser depth picture, no fitted arcs. A screw's outline matches Exact. |
| High | XQ Exact Lines: full depth picture, arcs and trimetric ellipses |

Older drawings that say `hq` read as `high`.

`xq` needs OCP, VTK and numpy, reads a STEP file, and caches the shape by its hash. Parts inside an assembly keep their position, including turned copies. Loose faces that are not part of a solid are ignored, so they cannot stretch the view. The depth picture is drawn in tiles so one buffer never gets big enough to crash the graphics driver. `fusion` only runs inside Fusion; anywhere else it says so and does not wait or create a drawing. A screw, nut, washer, standoff, or other SR Fastener name (also small, and its round faces share one axis, within 30 mm of that axis and 200 mm long) draws its outline only. A socket, chamfer ring, or cone inside the head is left out. The outer silhouette stays. A connector, handle, or rail keeps every edge, even when it is round. Both keep visible edges only (no dashed back edges). A round edge is the real circle or ellipse from the model, not a fit through short straight pieces. In a tilted view that circle is an ellipse, turned to its long axis. A partial round edge is an arc. An open chain becomes an arc only when the radius is sane; a gentle curve stays a polyline, not a giant circle. A circle or arc bigger than the view is left out. Copies of the same part are meshed once and then placed. Edge samples of those copies are taken together, on every core. A tangent edge is always shown, as a thin dashed line (ADR-164). Short gaps in a visible edge are closed. Small features keep their outline, and lines shorter than the minimum are dropped.

## View generation

The speed check builds the several-hundred-part assembly as a temporary STEP file and draws it with the exact-edge engine (XQ Exact). The four views together must finish in 120 seconds. Hidden edges are not drawn. A round part seen on its end is a circle. The check needs OCP, VTK, and OSMesa (`pip install cadquery-ocp vtk`, and the `libosmesa6` package). VTK's usual window needs a display and crashes without one. OSMesa draws the depth picture on the CPU, so the check machine does not need a screen.

```text
python dev/time_views.py views.png
```

To time a real assembly, export it from Fusion as STEP to a folder outside this repo, then:

```text
python dev/time_views.py views.png --step assembly.step
```

The STEP read time is printed on its own line. The add-in draws from the same kind of STEP (ADR-083).

## Views from the open Fusion design

`SRDrawing/fusion_read.py` reads the open design without changing it, in one short step. `list_step(out_dir)` writes `occurrences.json`: each visible body once (by component), and every visible placement with its 4x4 transform. Hidden bodies and hidden occurrences are left out. It also writes `company` and `project` when the design has those names, and leaves them blank when it does not.

The **SR Drawing** button runs it after the automatic part numbers and drawing checks (ADR-072), then writes a hidden STEP and sr-export's `bom.json` into the work folder. Each step is its own Fusion event and stays under 5 seconds. Fusion then starts `generate_sheet.py` in another process and does not wait. That process draws front, top, right and trimetric with XQ from the STEP (`sheet2d.viewsheet.build_step_sheet`; Exact Lines unless the SR Drawing setting is Quick Look, ADR-083), writes the drawing file and `sheet.pdf` in the temp folder, and opens the drawing editor on it (`SRDrawing/drawing_editor/server.py --drawing <file>.srdrawing --fusion READ_FOLDER --open`; see its README). The drawing file is `<part number>.srdrawing` when the design has a vault number, else `DRAFT-<title>.srdrawing`; Save in the editor renames a draft to its part number once it has one (ADR-075). Fusion's window is free the whole time the sheet is built.

XQ keeps each STEP's triangles and sampled edges (the build) by fingerprint, in memory for the editor's later views and on disk for the next click; the disk keeps the 3 most recently used builds. A second click on the same model skips meshing and edge sampling.

With no STEP, or one cut short, the sheet still has front, top, right and trimetric frames, a BOM from the component names (part number blank when the read has none), balloons on the trimetric view, and the company / project line from the design.

### Scales

The default is one sheet scale for front, top and right: the largest standard scale where they fit together with 16 mm gaps, with the top view clear of the rev table. Top sits above front and right sits to the right of front (third angle). The trimetric takes the largest standard scale that fits the space left over, to the right of the top view or of the right view, and prints `SCALE` when that differs from the sheet scale. The standard list runs 10:1 to 1:50 and includes 1:20, 1:30 and 1:50 for machines.

Any view that follows no other can then take its own scale, standard or custom (`set_view_scale`); the views projected from it and the sections cut from it take it too, on any sheet, and its details move the same number of steps (ADR-209). Each sheet has its own scale (`set_sheet_scale`): every view on it moves the same number of steps up or down the standard list, or by the same factor when a scale is not on it. The title block always shows the sheet scale, which is the scale of the sheet's main view: changing that view changes the title block, and the 3D view keeps its size. A view at another scale prints `SCALE 1:16` under it. After a change the generated views are laid out again in the same pattern; when a view no longer fits, the command still applies and `problems` says what overlaps or runs off. From Python: `build_step_sheet(step, title, sheet_scale='1:30', view_scales={'trimetric': '1:16'})`.

### Small lines and hardware

Hardware draws as its outline only. A part whose component name is hardware (`meshparts.is_hardware`: SR Fastener style codes such as `SBH-`, `NHX-`, `WSL-`, PEM `SO-` / `FHS-`, words such as screw, nut, washer, standoff, and ISO / DIN screw standards; connector screw plugs and terminals are not hardware) keeps only the edges on its own silhouette. An edge with the part's own face on both sides of it in that view (a hex socket, a chamfer ring, a cone line, a thread line) is left out. A socket or hole counts as part of the silhouette.

Two size rules on paper back this up for every part, set per drawing with `set_view_options`:

- `min_line_mm` (default 0.3): a joined line smaller than this across is not drawn.
- `small_feature_mm` (default 3.0): a group of touching lines smaller than this across keeps only the lines that reach the group's edge. 0 turns a rule off.

An edge is hidden by the part's own faces only past a slack of about two buffer pixels (for sloped faces on a coarse view). Another part's face hides it past about one pixel, so parts under a lid or a standoff under a screw head stay hidden.

## Preview outside Fusion

```text
python dev/render_sample.py sample-sheet.pdf
```

That writes a two-sheet sample through the same commands. The view frames are empty. Sheet 1 shows default views with no labels, a section at the sheet scale, dimensions that follow the block tolerance (no tolerance text) and one tighter one, hole callouts, and a BOM on the bottom-left anchor split below item 8 into a piece above the title block. It adds no detail view; it records two suggestions for the status bar. Sheet 2 shows a requested label and a view at 1:1. The parts are stand-ins, not a filed package.

## Driving from an agent

The owner's Fusion MCP (https://github.com/living-relation/autodesk-fusion-mcp) is a separate add-in. This repo does not include it. That add-in has an `execute_python` tool that runs code on Fusion's main thread. A call should finish well under its 120 second limit. These commands are local drawing math and a PDF write.

Do not call the add-in's `run()` or `stop()` from `execute_python`. `stop()` froze Fusion's main thread in testing. Use `editor_api()` and the commands below. Nothing else.

Fusion keeps simple variables between calls, not imported modules. Keep the drawing dict in `drawing_doc`. If the add-in folder is also junctioned into Fusion's AddIns folder (not the install method; see install.md), Fusion can load two copies of this file (the junction path and the real folder). They are the same add-in. Ask every loaded copy for the API; `editor_api()` follows the link and returns the one command module.

```python
import sys
copies = [m for m in sys.modules.values() if getattr(m, 'CMD_ID', None) == 'srDrawingCmd']
if not copies:
    raise RuntimeError('SR Drawing is not loaded. Start the add-in. Do not call run() or stop().')
api = None
err = None
for addin in copies:
    try:
        api = addin.editor_api()
        break
    except RuntimeError as exc:
        err = exc
if api is None:
    raise err
drawing_doc = globals().get('drawing_doc')
```

Set a title:

```python
step = api.execute(drawing_doc, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})
drawing_doc = step['document']
step = api.execute(drawing_doc, 'set_title', {'field': 'title', 'value': 'SAMPLE BRACKET ASSEMBLY'})
drawing_doc = step['document']
step = api.execute(drawing_doc, 'set_title', {'field': 'pn', 'value': 'SR-SAMPLE-100'})
drawing_doc = step['document']
_mcp_result = step['result']
```

Use the same id on a retry. `add_sheet` with `id` `s1` again does not add a second sheet.

Export:

```python
pdf_path = globals().get('pdf_path')  # a path you chose
step = api.execute(drawing_doc, 'export_pdf', {'path': pdf_path})
drawing_doc = step['document']
_mcp_result = {'pages': step['result']['pages'], 'warnings': step['result']['warnings']}
```

`by` on `add_revision` is the initials of the person who asked for the change (2 to 4 letters). Do not send an agent or tool name.
