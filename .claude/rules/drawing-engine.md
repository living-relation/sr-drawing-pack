---
paths: ["SRDrawing/**", "tests/**", "dev/**"]
description: How the drawing engine must draw (exact lines, view modes, hardware outline, speed limits, sheet items). Read before changing SRDrawing.
---
# Drawing engine (how the engine must draw)

Source: Daniel's drawing rules as handed over from sr-drawing-pdf (2026-11-26) and that repo's AGENTS.md.
Where this file and `docs/DECISIONS.md` disagree, DECISIONS wins. Sheet layout rules are in `drawing-style.md`.

## Lines and views
- Lines come from exact solid edges (XQ), on the SR Drawing button too: it draws from the STEP it exports (ADR-083).
  A mesh is only the GPU visibility (depth) buffer. The mesh engine and the Fusion mesh read are deleted.
- Two view qualities: draft = XQ Quick, high = XQ Exact; set per view (ADR-074).
- Four display modes per view (ADR-074): hidden lines
  removed (default), hidden lines visible (dashed `hid` lines, none under a visible line), wireframe, shaded with
  edges (a shaded picture under the visible edges). Names and checks live in `sheet2d.engines` only.
- Hardware (screws, nuts, washers, standoffs, inserts) draws as its outline only. Hardware is
  found by name with the same rules everywhere (`sheet2d.meshparts.is_hardware`, used by `vieweng.xq.name_is_fastener`).
- Tangent edges per view: visible (default, ADR-084), hidden or dashed (`tand` lines). Picked when a view is placed
  and editable on any placed view, like every other view option (ADR-084).
- The user picks each view's scale. Lines shorter than the minimum paper length are dropped.
- Drawings come from solid or surface bodies (mostly F3D to STEP), never meshes. A mesh-made body (many flat facets)
  draws as its outline (sharp edges plus silhouette seams) and the drawing check names it; a modeled thread draws as
  the thin thread symbol (`thr`), never its helix edges (ADR-096).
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
- Sheet 1 title block signs DRAWN and APPROVED BY (initials + date, no CHECKED), with the company logo in its own box;
  a drawing uses its own format, else the company's saved format for that size, else the built-in one (ADR-097).
- "Parts list" means BOM.
- Adding a drawing item: offer the options the SOLIDWORKS drawing editor offers for it (PropertyManager or table
  menu) and cite the SOLIDWORKS help page.
- No assembly instructions such as tightening torque or threadlocker notes.
