# Drawing file schema (`.srdrawing`, version 0)

The editable drawing file (ADR-059, SPEC "Design lifecycle" step 5). One JSON file per drawing, named
`<part number>.srdrawing`, or `DRAFT-<title>.srdrawing` while the drawing has no part number; once numbered, Save
renames the draft to `<part number>.srdrawing` (ADR-075; `sheet2d.drawingfile.file_name`, `numbered_path`).
SR Drawing writes this file in its work folder and opens the editor on it. PDF and DXF are exports of it. It opens without the
STEP: every view's 2D lines are inside it. The engine reads and writes it; the editor and the Fusion add-in use the
same functions or commands:

| Python | Command (`sheet2d.commands.execute`) |
| --- | --- |
| `drawingfile.write_drawing_file(path, document, step_path=...)` | `save_drawing_file` (`path`, optional `step`, or `step_sha256` + `step_name`) |
| `drawingfile.read_drawing_file(path)` | `open_drawing_file` (`path`) |
| `drawingfile.check_fingerprint(info, step_path)` | none yet |
| `drawingfile.step_fingerprint(step_path)` | none |

`read_drawing_file` loads each view's lines into the engine (`sheet2d.viewsheet` geometry keys), so the sheet draws
and exports at once. `check_fingerprint` answers `match`, `changed` (the model changed: lifecycle step 8) or
`unknown` (the file records no fingerprint). It never guesses.

## Top level

```json
{
 "format": "srdrawing",
 "version": 0,
 "source": {"step_name": "PRT-0042.step", "step_sha256": "<64 hex>", "model_sha256": "<64 hex>"},
 "document": { ... },
 "views": { "<geometry key>": { ... } }
}
```

| Key | Meaning |
| --- | --- |
| `format` | Always `srdrawing`. Any other value is refused. |
| `version` | `0`. A reader refuses a version it does not know. |
| `source.step_name` | File name of the STEP the views came from (no folder). `null` when not known. |
| `source.step_sha256` | sha256 of that STEP's bytes (ADR-060). The vault compares it; the STEP cache uses the same hash (ADR-053). `null` when not known. |
| `source.model_sha256` | Optional (ADR-173). sha256 of the STEP's geometry only: the DATA section without names, dates and white space. The same model exported twice has the same value although `step_sha256` differs. |
| `source.outside` | Optional, `true`: something other than SR Drawing changed the file, and no Rebuild has put it right yet (ADR-319). |
| `document` | The drawing: everything the editor changes (below). |
| `views` | The 2D lines of each view, keyed by the view's geometry key (below). |
| `seal` | sha256 of the rest of the file, always the last key (ADR-319). When it doesn't fit, `read_drawing_file` says `outside`; the file still opens. |

Keys are written sorted, as compact JSON (no spaces) on one line with an LF at the end, so the same drawing gives
the same bytes. Pretty-print it to read it (`python -m json.tool`).
Numbers are rounded to 4 decimals (0.1 micron in model mm; 0.0001 mm on paper). Units: `document` coordinates are
sheet millimetres, origin at the bottom-left corner of the sheet, y up. `views` coordinates are model millimetres in
the view plane.

## `document`

The drawing dict the command API works on (`sheet2d.model.DrawingDocument.to_dict`). Every command takes it and
returns a new one. The parts other apps need:

| Key | Meaning |
| --- | --- |
| `version` | Drawing dict version, `1`. |
| `properties` | Title fields: `project`, `title`, `pn` (part number), `rev`, `material`, `scale` (the sheet scale), `units`, `date`, `drawn`, `source`, `tol`, `tol_tiers`, `tol_angle`; and drawing options: `projection` (`third` default, or `first`), `view_preset` (the drawing-wide View quality, `draft` or `high`, absent = `high`; the quality every new view starts at, ADR-077; an older file's `hq` reads as `high`), `min_line_mm`, `small_feature_mm`; `model_views`, the design's custom views for the editor's Model views panel (ADR-120): `[{"label", "view"}]`, a label (the Fusion Named View's name in capitals) and a view name as in `views` below, read from the design's Named Views by SR Drawing (directions only); `shop_files`, the answer in Save to vault: `attached`, `later` or `none` (ADR-166); and `part_type`, a sparkCAD Part type key (`part`, `assembly`, `cable`, or one sparkCAD adds; an older file's process pick such as `laser` or `print_mjf` reads as `part`; absent = the kind's default). How a part is made is the numbered note that starts with `PROCESS` (ADR-166); the tolerance block takes that process's values (ADR-218). `new_view_style` and `new_view_scale`: what a newly placed view starts at (ADR-177). `customer`: `{"name", "logo": {"name", "data"}}` when a customer owns the design, absent on a Spark one; `spark_logo`: the Spark logo as SVG text, carried so the server draws the same title block (ADR-204). `process_confirmed` is `false` on a part's first drawing until the engineer says how the part is made (ADR-221); absent on older drawings, which never ask. `studs`: a part's threads on the outside, as `tapped` has the holes; `design`: the Fusion file the drawing belongs to; `words_mean`: `{"is", "of"}`, what the engineer said changed words mean and a hash of exactly those words (ADR-319). |
| `draft` | Draft number, or `null` once released. |
| `revlog` | Rev rows: `rev`, `desc`, `by`, `date` (dd/mm/yy). |
| `bom` | BOM rows: `key` (stable), `item`, `qty`, `pn`, `desc`, `mat`, `shown`, optional `thumbnail`, `component`. |
| `notes` | Numbered notes: `key`, `text`, and `sheet` (optional, ADR-180): the sheet the note is for; without it the note is a general one. The number is the order in the sheet's own list. |
| `sheets` | Ordered sheets (below). Sheet 1 uses the full title block and rev table; sheets 2 and on use the continuation block. |
| `sizes` | Extra sheet sizes registered on this drawing. |
| `formats` | Title-block formats saved on this drawing, keyed by size (`B`) or `B:continuation`. |
| `hole_tol` | One size and position tolerance for every hole, or `null`. |
| `suggestions` | Detail-view suggestions for the engineer (never printed). |
| `seq` | Id counter. New ids are larger. |

### Sheets

`{"id", "name", "size", "scale", "elements": [...]}`. All sheets share one `size` (`set_sheet_size` changes every
sheet). `scale` is the sheet's own scale, or `null` to follow `properties.scale`.

### Elements

Every element has `id` and `type`. Positions are sheet mm.

| `type` | Fields |
| --- | --- |
| `view` | `x`, `y`, `w`, `h` (frame, bottom-left corner and size); `kind` (`standard`, `section`, `auxiliary`, `detail`); `label`; `letter`; `scale` (own scale like `2:1`, or absent to follow the sheet); `show_label`; `caption_drop` (mm its caption sits lower than usual, below its balloons, ADR-205); the view's display (ADR-074, below): `style`, `quality`; `link` (projection link, below); `geom` (key into `views`); `components` (BOM keys shown in it); `parent` and `detail` (detail views only, below). |
| `dim` | `x1`, `y1`, `x2`, `y2`, `orient` (`h`, `v`, `aligned`), `offset`, `value`, `prefix`, `view`, `decimals`, `role`, `tol`. |
| `hole` | Hole callout: leader point and text position, `count`, `dia` or `thread` + `tap_drill`, depths, `tol`. |
| `balloon` | `x`, `y` (balloon), `ax`, `ay` (leader end), `bom_key`. The number shown is that row's `item`. |
| `note_flag` | `x`, `y`, `ax`, `ay`, `note_key`. |
| `notes` | `x`, `y`, `width`, `text_h`: where the notes list prints. |
| `bom` | A BOM table piece: `anchor` (`bottom_left`, `above_title`, `free`), and for a free piece `x1` (right edge), `ytop`, `max_height`; `start_key` on a split piece; `colw`, `text_h`. Which rows land in each piece is worked out, not stored. |
| `magline` | A magnetic line: `x1`, `y1`, `x2`, `y2`. |

Annotations are the `dim`, `hole`, `balloon`, `note_flag` and `notes` elements; there is no second list of them.

**View display** (ADR-074; set per view in the editor, command `set_view_style`). A field that is absent has its
default.

| Field | Values |
| --- | --- |
| `style` | Display mode: `shaded` (shaded with edges: a shaded picture under the visible edges), `shaded_plain` (shaded: the picture and no lines), `visible` (hidden lines removed; default), `hidden_dashed` (hidden lines visible: hidden edges added as dashed lines), `wireframe` (every edge, solid). |
| `quality` | `high` (default; Exact Lines) or `draft` (Quick Look: a coarser depth picture, no arc fitting). A new view takes the drawing's `view_preset` unless it is given its own (ADR-077). |

Tangent edges have no setting: they always print dashed, except in a `shaded_plain` view (ADR-164). A `tangent` field in
an older file is ignored; a view saved with them hidden shows them after its lines are made again.

A detail view has its own lines, drawn again from the model at its own scale (ADR-165). It takes its parent's display
unless it has its own `style` / `quality`. Its saved view keeps `clip` (the boundary, model units) and `detail_sig`
(what it was drawn for); a detail whose `detail_sig` no longer matches draws blank with "Out of date".

**Projected views.** `link` is `{"parent": <view id or null>, "side": "left" | "right" | "top" | "bottom" | null,
"linked": true | false}`, the same field the drawing editor keeps (`SRDrawing/drawing_editor/links.py`). A view
with a linked parent was projected from it and sits on that `side` of it (SPEC "Views"). The generator links the
top and right views to the front view: sides `top` and `right` in third angle, `bottom` and `left` in first angle
(`set_projection` updates them). A view with no `link`, or `parent: null`, is free. Deleting a parent frees its
children (ADR-037). Moving children with their parent is the editor's job.

**Detail views.** `kind: detail`, `parent` = the view it enlarges, `letter`, and `detail`: `boundary` (`circle` with
`cx`, `cy`, `r` in sheet mm on the parent; or `profile` with `points`), `style`, `outline`, `scale_mode` (`sheet`,
`parent`, `custom`) and `scale`, `jagged_intensity`, `pin_position`, `scale_hatch`, `label_x`, `label_y`
(SOLIDWORKS Detail View options; `docs/engine/sheet-editor.md`). A detail view has no `geom`: it draws the parent
view's lines inside the boundary, at its own scale. So it needs no lines of its own in the file.

## `views`

One entry per geometry key used by a view element.

```json
"step:front": {
 "name": "front",
 "direction": {"toward": [0.0, -1.0, 0.0], "right": [1.0, 0.0, 0.0], "up": [0.0, 0.0, 1.0]},
 "style": "visible",
 "quality": "high",
 "extent": [u0, u1, v0, v1],
 "px_per_model_mm": null,
 "lines": [ ... ],
 "shade": {"png": "<base64 PNG>", "extent": [u0, u1, v0, v1]}
}
```

| Key | Meaning |
| --- | --- |
| `name` | The view's direction name (ADR-120): one of the eight standard views `front`, `top`, `right`, `left`, `back`, `bottom`, `isometric`, `trimetric` (model origin axes, Z up, front seen from -Y), or `dir|tx,ty,tz|ux,uy,uz` (toward the viewer, then up on the paper) for a custom view from a Fusion Named View or a projected view of one. |
| `direction` | Unit vectors in model space: `toward` points from the model to the viewer; `right` and `up` are the paper axes. A model point `p` lands at `u = p . right`, `v = p . up`. `null` for a name the engine does not know. |
| `style`, `quality` | The display these lines were made with (same values as the view element's, above). When they differ from the element's, the lines are made again from the model. |
| `extent` | `[u0, u1, v0, v1]`, model mm. The frame's centre is the extent's centre. |
| `px_per_model_mm` | Depth-buffer resolution the lines were found at, or `null`. |
| `lines` | The view's lines (below). |
| `shade` | Only for `style: shaded` and `shaded_plain`: the shaded picture, an RGBA PNG (top row first; transparent where there is no model) as base64 text, and the model-mm box it covers in the view plane. It is placed in the frame exactly like the lines and printed under them in the PDF and on screen. DXF has no pictures: a DXF export of a shaded view has the lines only. |

The frame shows a view at its scale `s` (view `scale`, else the sheet scale): a line point `(u, v)` is drawn at
`x = frame.x + frame.w / 2 + (u - (u0 + u1) / 2) * s`, `y = frame.y + frame.h / 2 + (v - (v0 + v1) / 2) * s`.

### Lines

Every line has `kind` and `style`. `style` is `vis` (visible edge), `thin` (tangent edge, printed dashed;
`tand` in older files), `hid` (hidden edge, dashed; only in a `hidden_dashed` view) or `ctr` (centre line). A hidden tangent
edge is `hid` with `tangent: true`.

| `kind` | Fields |
| --- | --- |
| `poly` | `pts`: `[[u, v], ...]`; optional `closed`. |
| `circle` | `c`: `[u, v]`, `r`. |
| `arc` | `c`, `r`, `a0`, `a1` (radians, counter-clockwise from +u; `a1` may be less than `a0`). |
| `ellipse` | `c`, `rx`, `ry`, `rot` (radians). |

An `analytic: true` flag marks a curve taken from the model's own circle or ellipse rather than fitted.

## Rules

- A reader ignores keys it does not know. Extra keys on an element, BOM row or note survive a save; extra keys at
  the top level, in `source` or in `document` itself do not. Ask for a new key in the schema instead.
- Change the meaning of a key, or remove one: bump `version` and keep a reader for the old one.
- The file is written under a temporary name and renamed, so a stopped save never leaves half a file.
- A drawing with no part number is `DRAFT-<title>.srdrawing` (characters a file name cannot hold become `_`).
  Save never overwrites another drawing's `<part number>.srdrawing`.
