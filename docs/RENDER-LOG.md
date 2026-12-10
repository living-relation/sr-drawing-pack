# Render log (SR Drawing engine tests)

Every render run gets one entry: date, model, engine path, every setting, code version, machine, time, result, defects.
Newest first. Images live in the SparkCAD project files, `renders/<run folder>/`. -- Claude Code, 2026-12-02

## Test matrix (Dan, 2026-12-02)
Every engine change is tested on all three, from the Sparkle Bots hub:

| Slot | Model | Sheets | Status |
|---|---|---|---|
| Part | FH-201 flange (one solid cut from the FH-200 STEP) | 1 | run Dec 6 (x2) |
| Small assembly | FH-200 Fuel Hanger Billet Assembly rev A | 1 | run Dec 1, Dec 2 (x2) |
| Large assembly, more than 2 sheets | AOI enclosure (Daniel's pick) | 3+ | run Dec 2 (3 sheets) |

Checks on every run: views (each display mode), BOM rows link to every component, item balloons can be added to any
component, note flags point at the right thing and number a note on the same sheet (ADR-098), rev-log rows and rev markers
from New Rev (ADR-098), title block
fields from file properties and the signed-in user's initials.

## Settings key
- Engine: `XQ` = exact B-rep edges + VTK GPU depth buffer (`sheet2d.viewsheet.build_step_sheet`); since ADR-083
  (PR #74) the SR Drawing button uses it too. `mesh` = the button path before PR #74 (`build_view_sheet` →
  `sheet2d.project.project_view`, Fusion 'low' mesh), now deleted; it appears only in older entries.
- Quality: `exact` (high) or `quick` (draft). Style: `visible` (hidden lines removed), `hidden_dashed`, `wireframe`,
  `shaded`. Tangents: `visible`, `hidden`, `dashed`.
- Views on every sheet: front, top, right, trimetric. Sheet B (11x17). Scale 1:3 unless noted.

---

## 2026-12-10 · Logo jig plate + resonator V2 plates (SparkleBots hub, Ammortal) · cut DXF and arcs, before/after (ADR-116)
- Why: the real models behind IAP's Soft Goods pilot blockers 1-3.
- Models: "logo jig" v2 (Ammortal / Jigs and Tooling; the visible body, 352.45 x 372.7 x 6.35 mm, 50 faces; the
  PRT-0022 part) and "resonator V2" v13 (Ammortal / Chamber, vX.0): side plate Body1 (260.35 x 6.35 x 414.02, thin
  along Y, so the FRONT view) and end plate Body8 (6.35 x 241.36 x 414.02, thin along X, so the RIGHT view), each cut
  out of the visible-body STEP as its own file. STEPs exported read-only through Fusion Compute (cloud), documents
  closed without saving; nothing in the hub changed. Working copies kept outside the repo.
- Engine: XQ exact, visible, tangents visible, auto sheet scale (1:2.5, 1:2.5, 1:4). Machine: cloud container.
  Separate XQ caches for old and new code.
- Code: `4aabe91` (before) vs PR 108 head (after).
- Folder: `2026-12-10-laser-cut-hub/` (1 logo DXF, 2 logo PDF top view, 3 and 4 resonator plates; both logo DXFs).
- Results (`tools/dxf_check.py`, 0.01 mm / 0.2 mm):
  - Logo jig, before: 3 files; TOP 266 ends, 259 loose (221 at 0.2 mm), 9 of 62 ARCs off the true outline (wrong
    way round): exactly IAP's numbers. After: 1 file, 0 loose ends, 14 closed contours (6 CIRCLE, 8 POLYLINE).
    The PDF top view's wrong-way rings are gone too (picture 2).
  - Resonator side plate, before: 3 files; FRONT 48 of 96 ends loose (8 at 0.2 mm). After: 1 file, 0 loose, 12
    closed contours.
  - Resonator end plate, before: 3 files; RIGHT 46 of 66 ends loose (34 at 0.2 mm), counterbores drawn as double
    rings. After: 1 file, 0 loose, 23 closed contours; counterbored holes cut at their through size.

## 2026-12-09 · Stand-in laser plate (synthetic) · cut DXF and arc direction, before/after (ADR-116)
- Why: IAP Soft Goods pilot blockers 1-3 (wrong-way arcs, loose DXF ends, one DXF per view).
- Model: a synthetic stand-in, not a hub model: 220 x 140 x 6 mm plate, R12 corners, 4 x 6 mm holes, an obround
  slot, an S cutout of arcs turning both ways, an ellipse-edged cutout, a blind 2 mm pocket (built by a scratch
  script with OCP; not committed, vendor CAD files are banned here). The real PRT-0022 logo jig plate and a resonator
  plate are still to run (their STEPs are not in the cloud session); FH-201 / FH-200 / AOI are unaffected by the cut
  DXF (assemblies get no cut outline) and only the arc fit changed for them: run them on Dan's PC.
- Engine: XQ exact, visible, tangents visible, sheet scale 1:1. Machine: cloud container (Linux, xvfb).
- Code: `4aabe91` (before) vs branch `claude/project-thread-bfgkq3` (after). Tests: 598 passed, 2 skipped.
- Folder: `2026-12-09-laser-cut/` (standin_before_after.png; both DXFs).
- Results (`tools/dxf_check.py`): before, 3 files (FRONT, RIGHT edge strips; TOP 20 of 38 ends loose at 0.01 mm,
  12 at 0.2 mm; 2 of 19 ARCs off the true outline; the blind pocket would be cut). After, one file
  `PRT-TEST_A.dxf`: 0 ends loose, 8 closed contours (4 CIRCLE, 4 closed POLYLINE, 11 arcs as bulges), 220.0 x 140.0
  mm, pocket not cut. Section time 0.05 s. The PDF sheet looks the same before and after on this model.

## 2026-12-06 · Part FH-201, FH-200, AOI · title block: Spark logo, DRAWN + APPROVED BY (ADR-097)
- Why: Q5a (Daniel): Spark logo plus DRAWN and APPROVED BY boxes, no CHECKED; saved formats that always get used.
- Folder: `2026-12-06-title-block/` (01 title block before, 02 before / after draft / after mock release,
  03 part FH-201 sheet, 04 AOI sheet 1). The logo comes from a company format file in the PC formats folder
  (`SR_DRAWING_FORMATS`), never from this repo.
- Code: main `046a8e6` (before) vs branch `claude/q5a-title-block` (after). Tests: 528 passed, 2 skipped
  (6 new in test_title_block_signoff).
- Results: logo fits its box and keeps its shape; DRAWN shows Rev A's initials and date, APPROVED BY the vault's
  stamp (blank on drafts); projection label prints "3RD ANGLE" once. Views unchanged.

## 2026-12-06 · Part FH-201, FH-200, AOI · mesh-made bodies as outlines, modeled threads as the symbol (ADR-096)
- Why: Q4a (Daniel). The FH-200 hose clamp is a body of 814 flat facets (mesh-made); FH-201's two M6 tapped holes
  have modeled helical thread faces. Both printed black.
- Folder: `2026-12-06-mesh-bodies-threads/` (01 clamp band crops, 02 clamp in all 4 display modes, 03 FH-201
  tapped holes at 1200 dpi, 04-06 whole sheets before / after). Scripts as in the round-holes entry.
- Machine: cloud container, 4 CPU, no GPU, `xvfb-run -a`. Code: main `046a8e6` (before) vs branch
  `claude/q4a-faceted-bodies` (after). Tests: 530 passed, 2 skipped (8 new in test_faceted_and_threads).
- Times (s, whole package, cold = empty build cache / cached), before -> after:
  FH-201 10.7 / 9.7 -> 10.3 / 9.5; FH-200 20.2 / 17.0 -> 21.1 / 13.6; AOI 97.9 / 54.2 -> 108.6 / 56.9 (3 sheets).
  AOI cold +11 s is the thread search on 11,000 free-form faces (still under the 120 s limit; cached under 60 s).
- Results: clamp band = clean outline + rims in every view and display mode; FH-201 holes = clean rings (the helix
  is gone; the model's chamfer ring already marks the thread size, so no extra thin circle there). AOI: 58 threads
  found, sheets unchanged except a few connector pins; no mesh-made bodies. Drawing check names mesh-made bodies.
- Open: the FH-200 O-ring (segmented tube, 1,439 seams) still draws every seam (BACKLOG).

## 2026-12-06 · Part FH-201, FH-200, AOI · round holes (ADR-095), checked against Fusion's PDF
- Why: "octagon holes" defect (2026-12-01). The engine already hands exact circles to the sheet; the sheet drew each
  with `r * 4` straight pieces (12 for a 19 mm hole at 1:3). Fix: as many pieces as keep every chord within
  0.005 mm of the true curve on paper (`sheet2d.engines.curves.segments_for`), for circles, arcs and ellipses.
- Folder: `2026-12-06-round-holes/` (05 FH-200 top, 06 AOI front connectors, 07-08 part FH-201, 09-10 clamp band
  ours vs Fusion at 600 dpi). Scripts: `bom_render.py.txt` (button background step), `part_extract.py.txt`.
- Part slot: FH-201 flange, cut out of the FH-200 STEP as one solid (first run of the Part slot).
- Machine: cloud container, 4 CPU, no GPU, `xvfb-run -a`. Code: main `4e1990b` (before) vs branch
  `claude/round-holes-clamp-band-*` (after). Tests: 522 passed, 2 skipped (4 new in test_round_curves_print_round).
- Times (s, whole package; before = empty build cache, after = cached, so the gap is the cache, not the fix):
  FH-201 11.3 / 9.5; FH-200 20.9 / 16.1; AOI 100.2 / 54.0 (3 sheets). PDF size FH-200 539 / 516 KB, AOI 960 / 847 KB.
- Results: holes, connector rings and arcs print round on all three; nothing else changed.
- Clamp band: Fusion's own PDF at 600 dpi also prints the band's packed facet edges black (image 10). A rule that
  prints packed visible lines thin was tried: at that density thin lines still merge, so it was left out.
- Open defects: clamp band black (both engines); tapped holes on FH-201's block print as filled black dots (modeled
  thread edges packed tight, image 08), not changed by this fix.

## 2026-12-06 · FH-200 · Fusion's own automatic drawing vs ours (time and curve read-out)
- Why: Dan asked (2026-12-06) whether Fusion's drawing engine could be the compare point or the source of our views.
- Folder: `2026-12-06-fusion-vs-ours/` (00 side by side, 01-02 Fusion PDF sheets, 03-04 Fusion API curves plotted).
- Fusion: Fusion Desktop on the work PC (fusion-desktop lock held), local MCP `fusion_mcp_execute`,
  `DrawingManager.createDrawingInput(Automatic, ASME)`. Cloud Fusion Compute cannot make drawings (hung > 300 s).
- Ours: SR Drawing button path, exact lines, tangents hidden (2026-12-02 BOM overflow run, cloud, no GPU).
- Times: Fusion create + open 89 to 105 s; reading all view curves through the API 140 s more; PDF export 1.1 s.
  Ours whole package 13.5 s cached, about 20 s cold, on a slower machine.
- Fusion output: 2 sheets, 4 views (iso + front, right, top), parts list with time-stamp part numbers, no rev table,
  generic title block. Round holes. Correction (600 dpi check, same day): its hose clamp band also prints as a black patch.
- Curve read-out: 11,634 curves; no hidden/visible flag; splines give only end points (1,284) and ellipses give no
  shape (1,041), so about 20% of curves cannot be rebuilt. The plot (03-04) shows hidden lines mixed in and stray
  large circles. Drawing DXF export exists (`createDXFExportOptions`), not tried.
- Result: Fusion is slower and its view curves cannot be lifted into our engine. Its PDF is the answer key for line
  accuracy (Q1a, ADR-093); octagon holes fixed in the next entry.
- Cleanup: the 2 scratch Fusion drawings were deleted (Fusion trash) on 2026-12-06.

## 2026-12-02 · FH-200, ST185 fusebox, AOI · assembly-plan finder (ADR-091), no sheets yet
- Why: ADR-085 step 2, the install order found from the STEP. Nothing is drawn yet; the step sheets are next.
- Method: `vieweng.asmplan.assembly_plan(step)` on each test STEP, cloud container (no GPU). Code: branch
  `claude/project-thread-7e38xx` on `86a8786`. Tests: `tests/test_asmplan.py` (9).
- Part: not run (one solid, no order).
- Results:
  - FH-200: 3.4 s, base FH-201 flange, 2 steps (strut + saddle + hose clamp + O-ring with their screws; then the
    foot with its screws), 2 guesses (O-ring, hose clamp). The O-ring would really go in before the strut.
  - ST185 fusebox: 52 s, 815 solids, 30 steps, 137 guesses (wires and crimp terminals that overlap).
  - AOI: 68 s, 1086 solids, 22 steps, 43 guesses; late steps hold 40 to 60 parts each (too many for one view).
- Draft 1 (axis directions only) guessed every FH-200 part; notes in project files `research/asmplan/FINDINGS.md`.
- Also: hardware names now read `_` as a space (`Power_Nut_Keps_M5`); no FH-200 or AOI name changes class, so their
  drawings are unchanged; the fusebox's nuts, bolts and washers now draw as outlines, as the rule says.
- Plans: project files `research/asmplan/plan-*.json`.

---

## 2026-12-02 · FH-200 · part number and description from the file name, name checks (ADR-090)
- Why: Daniel's marked BOM: `FH-201_Flange_revA` showed whole in DESCRIPTION with PART NUMBER blank, and a stray
  `COMPOUND` row.
- Method: the button's background step (`generate_sheet.generate`), exact, Sheet B, FH-200 flow records (a
  `COMPOUND` record added, as Fusion would list it). Script as `2026-12-02-bom-overflow-balloons/bom_render.py.txt`.
- Code: branch `claude/project-thread-7e38xx` on `0fa2fff`. Tests: 487 passed (`tools/check.py` under xvfb).
- Part: not run; this change is in the BOM and the drawing checks only, no views.
- Time (cloud): FH-200 17.5 to 24 s, as before.
- Result: rows 1 to 4 now read `FH-201 / Flange` and so on. `COMPOUND` stays: it is a real part with that name, now
  flagged. Drawing checks (04-fh200-drawing-checks.txt): each `_revA` name blocked, each FH number a legacy warning,
  `FH-200` blocked for no description, `COMPOUND` blocked for no number or description.
- Renders: `renders/2026-12-02-file-names/` 01 before, 02 after (BOM crops), 03 whole sheet, 04 checks.

---

## 2026-12-02 · FH-200 and AOI · BOM onto added sheets, balloons only on visible parts (ADR-089)
- Why: AOI showed 53 of 166 rows on sheet 1 with the table over the front view, and 164 balloons (ADR-085 asks for
  balloons only on visible parts, leader tip on the part).
- Method: the button's background step (`generate_sheet.generate`), exact, tangents visible, Sheet B; FH-200 with
  its flow records, AOI with none. Visible parts from the new ID picture (`vieweng.owners.visible_parts`, 1400 px,
  12 px minimum). Script: project files `renders/2026-12-02-bom-overflow-balloons/bom_render.py.txt`.
- Code: branch `claude/project-thread-7e38xx` on `63a4030`. Tests: 452 passed (`tools/check.py` under xvfb).
- Part: not run; a part drawing has no BOM or balloons.
- Times (cloud, no GPU): FH-200 21 to 24 s; AOI 60 s cached, 117 s with an empty cache (under the 120 s fail line,
  over the 60 s cached target on this machine). ID picture alone: FH-200 2 s.
- Result:
  - FH-200: 9 balloons; item 6 (SFHCS M4, hidden behind the bracket) correctly gets none. Tips land on their parts.
  - AOI: 3 sheets. Sheet 1 has 12 rows below the views; sheets 2 and 3 carry the rest in two columns that clear the
    title and tolerance blocks. 19 balloons, none over REVISIONS or each other.
- Open: some leaders cross; tips sit inside the face, not on the part's line; internal parts wait for the exploded
  steps.
- Renders: `renders/2026-12-02-bom-overflow-balloons/` 01-02 FH-200, 03-05 AOI sheets 1-3.

---

## 2026-12-02 · FH-200 and AOI · BOM columns MFR P/N and MATERIAL / FINISH (N4)
- Why: Daniel's BOM column list (ITEM / QTY / PART NUMBER / DESCRIPTION / MFR P/N / MATERIAL / FINISH) and N4: MFR P/N
  only for bought parts, from the part's Fusion number; SR Fastener parts show the add-in's universal number and
  finish, no MFR P/N; every cell stays editable.
- Method: the button's background step (`generate_sheet.generate`) on each STEP, exact, Sheet B, with flow component
  records. FH-200 records: FH-201 to FH-204 made and unnumbered; the three screws built with sr-fastener's own
  `bom_fields` (SS); the O-ring bought with Parker number `2-153 V1263-75` from its STEP name. AOI: no records (166
  names straight from the STEP). Script: project files `renders/2026-12-02-bom-columns/bom_render.py.txt`.
- Part: not run; a part drawing has no BOM.
- Result: FH-200 rows fill as the rule says (screws: SR number, no MFR P/N, `18-8 Stainless Steel`; O-ring: blank
  PART NUMBER, MFR P/N `2-153 V1263-75`, `FKM`). First run had `ITEM` and `MATERIAL / FINISH` wider than their
  columns; widths now come from the bold header widths (test `test_every_header_fits_its_column`).
- Times (cloud, no GPU): FH-200 15.2 s, AOI 45.6 s cached.
- Seen on AOI, not from this change (next PR): only 53 of 166 rows fit on sheet 1 with no second sheet; the table
  grows up over the front view; 164 balloons crowd the sheet (needs one balloon per visible item, ADR-085).
- Renders: `renders/2026-12-02-bom-columns/` 01-02 FH-200, 03-04 AOI.

---

## 2026-12-02 · FH-200 and AOI · SR Drawing button on exact lines (PR #74, ADR-083), before/after and times
- Why: the button drew from the Fusion mesh read; it now draws exact lines (XQ) from the STEP it exports, with the
  new build cache. Folder: `2026-12-02-button-exact/` (01 FH-200, 02 AOI: before = mesh path, after = button path).
- Path: `generate_sheet.generate` (the button's background step), fed an `occurrences.json` built from the STEP's
  solid names and a work file pointing at the STEP, Exact Lines, tangents hidden (the ADR-078 default that day; ADR-084 shows them). Script
  `button_after.py.txt` in the folder. Code: branch `claude/project-thread-7e38xx` at `1ef615e`.
- Machines: cloud (software GL) and the work PC (RTX 5060, as above). Cold = empty cache folder; cached = a new
  process, so only the disk build is reused. Fusion not used, no lock needed.
- Times (s, `generate` only; the work PC's wall time adds about 25 s of test-only name reading and Python start):

| Model | Cloud cold | Cloud cached | Work PC cold | Work PC cached | Before (exact, no build cache, work PC) |
|---|---|---|---|---|---|
| FH-200 | 19.8 | 13.5 | - | - | - |
| AOI (1087 solids) | 123.7 | 43.8 | 95.6 | **25.3** | 68.7 |

- Result: AOI cached on the work PC is 25.3 s, inside the 60 s target; cold 95.6 s is inside the 120 s limit. Lines
  match the approved "Exact: tangents hidden" look on both models. The AOI build on disk is 473 MB (3 kept).
- Defects seen, not from this change (Phase 1 list): on the AOI the BOM (164 rows from raw STEP names) runs over the
  views and sheet, and 164 balloons crowd the trimetric with leaders ending off their parts; on FH-200 several
  leaders end in empty space and the trimetric's SCALE label touches balloon 6. Real Fusion names will shorten the
  BOM, but BOM overflow to more sheets and leader tips on parts are still needed.

## 2026-12-02 · AOI enclosure · timing on Daniel's work PC GPU
- Why: real times on an engineer's PC, not the cloud (Daniel, 2026-12-02). Folder: none (times only; same PDFs as the
  cloud run below).
- Machine: work PC, AMD Ryzen 7 5700X (8 cores, 16 threads), NVIDIA GeForce RTX 5060 (driver 621.40; VTK reports
  "NVIDIA GeForce RTX 5060/PCIe/SSE2", OpenGL 4.5, so the depth buffer runs on the card), 32 GB RAM, Python 3.14,
  VTK 9.6.2. Fusion was not used (STEP from the cloud export below), so no Fusion lock was needed.
- Input: the same 88 MB AOI STEP. Code: after = PR #73 head `c5f35e5`; before = main `4b2433e`. One process per
  code version, cases run in order, so only the first case reads the STEP cold.
- Times (s, whole sheet; cloud in brackets):

| Case | Work PC | Cloud | Split on the work PC |
|---|---|---|---|
| exact, tangents visible (cold read) | 97.6 | - | read 25.2, mesh 18.0, edges 14.0, views 25.5 (6-7 per view) |
| exact, tangents hidden (preferred) | 68.7 | 87.6 (121.0 cold) | read 0.6, mesh 17.4, edges 13.7, views 23.4 |
| exact, tangents dashed | 70.1 | 87.5 | views 24.9 |
| hidden lines visible | 109.1 | 125.9 | views 58.5 (85k-110k lines per view) |
| wireframe | 95.7 | 108.1 | views 44.6 |
| shaded with edges | 70.8 | 91.0 | views 25.4 |
| quick (draft) | 58.7 | 62.4 | views 13.5 (2048 px) |
| mesh path (today's button) | 57.2 | 46.3 | single-threaded Python |
| main `4b2433e`, exact tangents hidden | 69.9 | - | same as after: the fixes cost no time |

- Result: the GPU makes exact views about 20% faster than the cloud. The card does only the views (about 6 s each);
  mesh (17 s) and edges (14 s) are processor work and are redone on every run. Exact cached is 68.7 s, over the
  60 s target in `.claude/rules/drawing-engine.md` "Speed".
- Fix planned: keep the mesh and edge results with the STEP's hash (in memory for editor changes, on disk for a new
  click). Expected cached time about 30-40 s; to be measured on this PC.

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
