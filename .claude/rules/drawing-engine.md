---
paths: ["SRDrawing/**", "tests/**", "dev/**"]
description: How the drawing engine must draw (exact lines, view modes, hardware outline, speed limits, sheet items). Read before changing SRDrawing.
---
# Drawing engine (how the engine must draw)

Source: Daniel's drawing rules as handed over from sr-drawing-pdf (2026-11-26) and that repo's AGENTS.md.
Where this file and `docs/DECISIONS.md` disagree, DECISIONS wins (its short list counts too; full text: `docs/DECISIONS-ARCHIVE.md`). Sheet layout rules are in `drawing-style.md`.

## Lines and views
- Lines come from exact solid edges (XQ), on the SR Drawing button too: it draws from the STEP it exports (ADR-083).
  A mesh is only the GPU visibility (depth) buffer. The mesh engine and the Fusion mesh read are deleted.
- Two view qualities: draft = XQ Quick, high = XQ Exact; set per view (ADR-074).
- Five display modes per view (ADR-074, ADR-164): hidden lines
  removed (default), hidden lines visible (dashed `hid` lines, none under a visible line), wireframe, shaded with
  edges (a shaded picture under the visible edges), shaded (the picture and no lines). Names and checks live in `sheet2d.engines` only.
- Small parts draw as their outline only, by SIZE: largest box side under `small_part_pct` % (default 2) of the
  model's longest side (ADR-114). Names never decide how a part is drawn; the hardware name rule
  (`sheet2d.meshparts.is_hardware`) is for BOM, part numbers and the IAP viewer's Hide hardware only.
- Tangent edges are always drawn, dashed, in every view and mode but shaded; there is no setting (ADR-164). Every
  other view option is picked when a view is placed and stays editable on it (ADR-084).
- The user picks each view's scale. Lines shorter than the minimum paper length are dropped.
- No stray lines (ADR-119): a fitted curve is kept only if it stays within 1 px of its samples (2 px for
  silhouettes); every curve is sampled within the deflection, S-bends included; a line drawn twice is drawn once (a
  circle only when it lies on another within 0.35 px, so a counterbore keeps both rings; ADR-122); a short line with a free end
  is dropped. A patch-made round body (no flat face, 8+ faces, smooth joints: a segmented o-ring) draws as outline.
- Line tidy (ADR-122), every view but wireframe: a line that runs back over itself is drawn once; ends within 4 px
  meet (a true curve never moves), ends that touch nothing within 8 px are bridged, a sharp tip closes at its point;
  touching polylines of one style become one and a laser outline is closed loops; a short piece lying on drawn
  lines, a staple on one line or a speck touching nothing is dropped; a tangent curve on a drawn edge is dropped;
  a fitted arc must run the chain's way round. No line moves more than 4 px.
- Adding a view reuses the model's saved build; a large model's views run in parallel (ADR-119). A view drawn
  before with the same build, display and engine code is reused as drawn; a speed-up never changes a line
  (same math, proven by a line-by-line diff on the four test models, ADR-124).
- Exact views re-check every line bit the depth picture is unsure of against the true faces (ADR-125). Contact lines
  (a part against another's face) and fillet curves passing just behind their own round stay; draft views skip it.
- Drawings come from solid or surface bodies (mostly F3D to STEP), never meshes. A mesh-made body (many flat facets)
  draws as its outline (sharp edges plus silhouette seams) and the drawing check names it; a modeled thread draws as
  the ISO 6410 / ASME Y14.6 simplified symbol, never its teeth (ADR-096, ADR-114).
- Detail and section views are linked to their parent (id + circle or cut line, never a picture). "Show real threads"
  is a per-view switch on them (default off). A parent out of date makes them draw blank with "Out of date: parent
  view changed", never old lines (ADR-114).
- Section views are cut from the model and hatched (ADR-117). A feature hidden inside a part is shown with a section,
  never with hidden lines mixed into a hidden-lines-removed view (Daniel, 2026-12-09).
- Round edges print round: circles, arcs and ellipses are drawn within 0.005 mm of the true curve on paper
  (`sheet2d.engines.curves.segments_for`, ADR-095); never a fixed piece count.
- Detail and section views: the first generation adds one where a fit is hidden inside (an o-ring groove, a press fit;
  ADR-085); after that, the engine only suggests them and the engineer adds them.
- First generation of an assembly makes the whole package: sheet 1 trimetric + BOM (+ front/top/right if readable),
  then exploded install steps found from the model, balloons only on visible parts, small parts one balloon per sheet
  (ADR-085). Every made part gets its own drawing (ADR-086).

## Tests (ADR-080)
- Every engine or editor change is tested on one part, the FH-200 fuel hanger and the AOI enclosure (3+ sheets),
  from the SparkleBots hub, every display mode side by side, and the run is written into `docs/RENDER-LOG.md`.
- Never call a drawing change working without those renders (Daniel, 2026-12-02).

## Speed
- More than 120 s to make the views of any assembly is a fail. Targets on the AOI test assembly: Exact cached
  <= 60 s, Exact cold < 120 s.

## Sheet items
- Title block has its own editor: editable layout (tolerance boxes), company logo, saved templates per sheet size.
- Sheet 1 title block signs DRAWN and APPROVED BY (initials, no CHECKED) and shows the approval date in DATE (ADR-306), with the company logo in its own box;
  a drawing uses its own format, else the company's saved format for that size, else the built-in one (ADR-097).
- "Parts list" means BOM.
- Adding a drawing item: offer the options the SOLIDWORKS drawing editor offers for it (PropertyManager or table
  menu) and cite the SOLIDWORKS help page.
- No assembly instructions such as tightening torque or threadlocker notes.
