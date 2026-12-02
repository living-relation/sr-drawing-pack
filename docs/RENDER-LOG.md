# Render log (SR Drawing engine tests)

Every render run gets one entry: date, model, engine path, every setting, code version, machine, time, result, defects.
Newest first. Images live in the SparkCAD project files, `renders/<run folder>/`. -- Claude Code, 2026-12-02

## Test matrix (Dan, 2026-12-02)
Every engine change is tested on all three, from the Sparkle Bots hub:

| Slot | Model | Sheets | Status |
|---|---|---|---|
| Part | TBD (pick from hub) | 1 | not run |
| Small assembly | FH-200 Fuel Hanger Billet Assembly rev A | 1 | run Dec 1, Dec 2 |
| Large assembly, more than 2 sheets | AOI enclosure (Daniel's pick) | 3+ | views run Dec 2; 3-sheet test running |

Checks on every run: views (each display mode), BOM rows link to every component, item balloons can be added to any
component, note flags point to the right sheet and note, rev table rows and rev marks on changed items, title block
fields from file properties and the signed-in user's initials.

## Settings key
- Engine: `mesh` = today's button path (`generate_sheet.build_view_sheet` → `sheet2d.project.project_view`, Fusion
  'low' mesh). `XQ` = exact B-rep edges + VTK GPU depth buffer (`sheet2d.viewsheet.build_step_sheet`).
- Quality: `exact` (high) or `quick` (draft). Style: `visible` (hidden lines removed), `hidden_dashed`, `wireframe`,
  `shaded`. Tangents: `visible`, `hidden`, `dashed`.
- Views on every sheet: front, top, right, trimetric. Sheet B (11x17). Scale 1:3 unless noted.

---

## 2026-12-02 · AOI enclosure (large assembly) · every display mode, before/after
- Folder: `2026-12-02-aoi/` (project files)
- Model: SparkleBots hub > Dan > `_drawing-engine-test` > "Enclosure Assy, AOI Prototype, PSU-Jetson-FluidNC" v1.
  STEP exported with cloud Fusion (Fusion_Compute, MCP.IO export step, 88 MB), because the local Fusion Desktop lock
  was held by another project's session. ADR (H36a) asks for local desktop Fusion exports; this run deviates.
- Machine: cloud container, 4 CPU, no GPU (software OpenGL under `xvfb-run`). Times are slow on purpose: real times
  come from the work PC GPU run.
- Code: before = main `4b2433e`; after = the full-rim fix + fastener-name fix (scratch, now in the Phase 1 PR).
- Times (s, whole sheet, cold then cached STEP read): exact tangents hidden 121.0 (cold) / 87.6; tangents visible
  88.4; dashed 87.5; hidden lines visible 125.9; wireframe 108.1; shaded 91.0; quick 62.4; mesh path 46.3.
- Results: exact modes draw clean outlines; hidden lines visible and wireframe are dense (85k to 110k lines per view)
  and read as near-black at 1:3, as expected for a full enclosure.
- Defect found: top view shows a large internal circle through the lid in every exact mode, before and after the fix;
  the mesh path does not. The STEP read warns that some faces were skipped for null triangulation; a gap in the depth
  mesh is the likely cause (not yet confirmed).

## 2026-12-02 · FH-200 · Dan's marked bugs, before/after
- Folder: `2026-12-02-fuel-hanger-fixes/`
- Input STEP: `research/_local/out/render-tests/fuelhanger/` (git-ignored)
- Machine: cloud container, 4 CPU, `xvfb-run -a`, cadquery-ocp + vtk from pip.
- Code: sr-drawing-pack main `4b2433e` (before) vs scratch branch `scratch/fix-full-rim` (after, not pushed).
  Change: `vieweng/xq.py _analytic_lines`: a closed circle edge is drawn whole only when 100% visible (was 80%);
  hidden gaps of 3 samples or fewer are closed first (depth noise). Patch: `full-rim-fix.diff.txt`.
  Also `FIXNAMES=1`: fastener-name rule without bare `FH`, with `SFHCS`, and `_` as separator (scratch only).
- Script: `2026-12-01-fuel-hanger/render_all.py.txt`, run with `SRPATH=<scratch>/SRDrawing FIXNAMES=1`.
- Tests: 37 passed (`test_xq_golden, test_edge_on_arc, test_analytic_curves, test_xq_tangents, test_xq_robust,
  test_display_modes`).
- Times (s, whole sheet): XQ exact tangents visible 19.8, hidden 16.5, dashed 18.9, hidden lines visible 21.1,
  wireframe 16.9, shaded 18.8; XQ quick 6.4; mesh 2.9.
- Crops: PDFs to PNG at 600 dpi with `pdftoppm`; joint crop `-x 6050 -y 3250 -W 800 -H 700`, upright crop
  `-x 6050 -y 1750 -W 600 -H 800`; top view at 300 dpi `-x 120 -y 300 -W 900 -H 800`.
- Results:
  - Bug B (stray arc where bracket foot meets base plate, all exact modes): fixed.
  - Bug A (broken upright outline at clamp block, mesh path): not in exact lines; fixed by switching the button to XQ.
  - Top view: no change from the fix. Holes still octagons (open defect).
- Open defects: octagon holes (top view), hose clamp band prints solid black, fastener-name rule (fix in scratch only).

## 2026-12-01 · FH-200 · all display modes, first comparison
- Folder: `2026-12-01-fuel-hanger/`
- Input, machine, script: as above. Code: sr-drawing-pack main at that time, no patches.
- Cases: mesh (button today), mesh + name fix, XQ exact × {tangents visible, hidden, dashed, hidden lines visible,
  wireframe, shaded}, XQ quick.
- Times (s): XQ exact 21.9 to 32.7, XQ quick 8.0, mesh 4.6.
- Result: Dan picked "Exact: tangents hidden" as the preferred look (2026-12-02). Found: fastener-name bug, octagon
  holes, solid-black clamp; Dan marked bugs A and B on image 00.
