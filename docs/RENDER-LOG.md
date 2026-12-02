# Render log (SR Drawing engine tests)

Every render run gets one entry: date, model, engine path, every setting, code version, machine, time, result, defects.
Newest first. Images live in the SparkCAD project files, `renders/<run folder>/`. -- Claude Code, 2026-12-02

## Test matrix (Dan, 2026-12-02)
Every engine change is tested on all three, from the Sparkle Bots hub:

| Slot | Model | Sheets | Status |
|---|---|---|---|
| Part | TBD (pick from hub) | 1 | not run |
| Small assembly | FH-200 Fuel Hanger Billet Assembly rev A | 1 | run Dec 1, Dec 2 |
| Large assembly, more than 2 sheets | TBD (pick from hub; AOI is the candidate) | 3+ | not run |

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
