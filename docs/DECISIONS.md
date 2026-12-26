# Decisions

Append only. A change is a new entry that names the one it supersedes.
Entry format: ID, Status, Context, Decision, Rejected, Supersedes, Reopen if.

## ADR-001: Architecture (2026-11-19)
- Status: Under review (open question Q1, editing surface)
- Context: Drawings must match the handbuilt-cad sheet style and be editable after generation.
- Decision: Thin Fusion add-in plus the handbuilt-cad drawing engine outside Fusion.
- Rejected: none yet; spikes A (native Fusion drawing) and B (custom editor) run first (ADR-016).
- Supersedes: none
- Reopen if: a spike shows this cannot give drag-and-drop views, linked projected views or linked BOM copies.

## ADR-002: BOM source (2026-11-19)
- Status: Accepted
- Context: BOM fields can be wrong or missing in the Fusion model.
- Decision: Read both Fusion's component tree and a spec file. The spec file overrides Fusion.
- Rejected: Fusion only; spec file only.
- Supersedes: none
- Superseded in part by ADR-134 (2026-12-12): BOM cells come only from the part files; nothing overrides them
  (the spec-file override was never built).
- Reopen if: the two sources disagree often enough to confuse users.

## ADR-003: Thumbnails (2026-11-19)
- Status: Accepted
- Context: BOMs and lists show a picture per row.
- Decision: Shaded isometric view. Clicking a thumbnail in a list or BOM expands it.
- Rejected: line-art thumbnails.
- Supersedes: none
- Reopen if: where "click to expand" happens (Q4) rules this out.

## ADR-004: Export formats (2026-11-19)
- Status: Accepted, format list open (see ADR-013)
- Context: Each drawing has a purpose (review, cutting, records) and may need more than one file type.
- Decision: PDF, DXF and DWG as check boxes, any combination.
- Rejected: one fixed format.
- Supersedes: none
- Reopen if: DWG needs a paid or restrictive converter.

## ADR-005: Name (2026-11-19)
- Status: Accepted
- Context: The project needed a name.
- Decision: SR Drawing Pack.
- Rejected: none recorded.
- Supersedes: none
- Reopen if: handed to Spark Robotic under another name.

## ADR-006: Dimensions (2026-11-19)
- Status: Accepted
- Context: Assemblies and parts need different dimension sets.
- Decision: Assemblies get overall sizes as reference dimensions (in parentheses). Parts always get full manufacturing dimensions. The user can add any dimension type by hand on any drawing.
- Rejected: full dimensions on assemblies.
- Supersedes: none
- Reopen if: a drawing type needs a different default.

## ADR-007: Output style (2026-11-19)
- Status: Accepted
- Context: Existing drawings set the house style.
- Decision: Match the existing handbuilt-cad drawings in the models folder.
- Rejected: Fusion's default templates.
- Supersedes: none
- Reopen if: Spark Robotic adopts a different template.

## ADR-008: Source files (2026-11-19)
- Status: Accepted
- Context: f3d skips a conversion step; STEP is the fallback.
- Decision: Generate from f3d when possible, STEP if needed. A STEP used this way is saved with the drawing as a non-editable reference.
- Rejected: STEP only.
- Supersedes: none
- Reopen if: f3d cannot be read outside Fusion for the chosen architecture.

## ADR-009: handbuilt-cad is read-only (2026-11-19)
- Status: Accepted
- Context: handbuilt-cad is a separate working toolkit.
- Decision: Never change it. Copy and modify its tools into this repo instead.
- Rejected: editing it in place; importing it as a dependency.
- Supersedes: none
- Reopen if: Daniel asks for a shared library.

## ADR-010: Target Fusion account (2026-11-19)
- Status: Accepted
- Context: The tool is for Spark Robotic engineers.
- Decision: Target the Spark Robotic team account on the work PC. Access is granted later. Personal repo now, handed to Spark Robotic later.
- Rejected: none.
- Supersedes: none
- Reopen if: the hand-over plan changes.

## ADR-011: Revision format (2026-11-19)
- Status: Accepted; skip set changed by ADR-152 (2026-12-18): letters now skip I, L and O only
- Context: Three sources listed three different skip sets. Daniel chose the one sr-drawing-pdf and handbuilt-cad already use.
- Decision: Full revs A, B, C ... Z, AA, AB ..., skipping I, L, O and Q. A clerical rev adds a two-digit decimal (A.01, A.02 ...): "clerically revised this many times at this letter". The decimal resets when the letter goes up (C.02 becomes D). Clerical revs are never in the rev log table. A draft has no rev at all: the rev stays blank until the moment of approval in the PDM. The app formats and checks revs and refuses bad ones; it never assigns one.
- Rejected: Fusion's skip set (I, O, Q, S, X, Z); decimals as pre-release markers.
- Supersedes: none
- Reopen if: the Spark Robotic engineering data rules (which list I, L, O) are confirmed as different on purpose.

## ADR-012: Scope boundary with the PDM (2026-11-19)
- Status: Accepted
- Context: Daniel's PDM handles file states (Initial, Awaiting approval, Rejected, Production, Under change), approval, visibility, check-in/out and document history. Fusion's cloud is what is being worked around.
- Decision: This app only makes drawings that follow the drawing rules and template, gives the editing features, and exports the needed file types. It does not approve, assign revs, track states, hide files or lock them.
- Rejected: building PDM features into the drawing app.
- Supersedes: none
- Reopen if: Daniel asks the app to take over a PDM job.

## ADR-013: Outputs open without Fusion (2026-11-19)
- Status: Accepted
- Context: Users without a Fusion seat must download and view drawings.
- Decision: Every released output is a standard file that opens without Fusion. A Fusion-only drawing file (.f2d) is never the deliverable. Which formats each drawing purpose needs is still open.
- Rejected: Fusion-native drawings as the released file.
- Supersedes: none
- Reopen if: none.

## ADR-014: Release package and data card (2026-11-19)
- Status: Proposed. Package contents not final (Daniel, 2026-11-19).
- Context: Data is lost on f3d export, and the PDM viewer needs a data card.
- Decision: Working shape: locked STEP + drawing + `<PN> <Desc>.sr.json` data card, all sharing one number and description, told apart by extension. Some items (CNC, 3D printed) will carry up to 4 file types, including controlled sliced files and G-code. Card fields match sr-bom's keys (part_number, description, material). Draft: `docs/DATA-CARD.md`.
- Rejected: none yet.
- Supersedes: none
- Reopen if: the package is finalised.

## ADR-015: Users and profile (2026-11-19)
- Status: Accepted
- Context: 5 to 6 engineers install the app. Title block and rev log need a name and initials.
- Decision: No sign-in. The app keeps a local profile with preferred name and initials. Google sign-in is optional later (everyone has a Google enterprise account).
- Rejected: a required login.
- Supersedes: none
- Reopen if: the PDM needs a verified identity from the app.

## ADR-016: Decide the editing surface by spikes (2026-11-19)
- Status: Accepted
- Context: Model views are the hardest part for every approach.
- Decision: Run spike A (native Fusion drawing) and spike B (custom editor) before choosing. Each gets a "views" row: base + projected + iso, plus section and detail. Re-test Fusion's preview revision table and title block API in a scratch document first.
- Rejected: choosing now without evidence.
- Supersedes: none
- Reopen if: none.

## ADR-017: One agent rules file (2026-11-19)
- Status: Accepted
- Context: Sibling repos use AGENTS.md only.
- Decision: `AGENTS.md` is the only agent rules file. No CLAUDE.md.
- Rejected: per-tool rules files.
- Supersedes: none
- Reopen if: none.

## ADR-018: No DWG export (2026-11-19)
- Status: Accepted
- Context: DWG from our own engine would need an outside converter with its own license. Daniel does not need DWG.
- Decision: The app exports PDF and DXF. DWG is dropped. Other formats may be added per drawing purpose; that list is still open.
- Rejected: DWG through a converter.
- Supersedes: the DWG part of ADR-004
- Reopen if: a customer or shop requires DWG.

## ADR-019: The PDM issues part and assembly numbers (2026-11-19)
- Status: Accepted
- Context: Numbers must be unique and simple, and serve as both drawing number and model number. Two PCs each generating the "next" number could hand out the same one.
- Decision: The PDM hands out every part and assembly number from its single counter. The app never generates a number; it uses the one it is given.
- Rejected: the app generating numbers; a shared counter file; hand-typed numbers.
- Supersedes: none
- Reopen if: the app must work before the PDM can issue numbers.

## ADR-020: Repo scope and split with sr-drawing-pdf (2026-11-19)
- Status: Accepted
- Context: Planning had started to reach into PDM work, and two repos were at risk of doing the same spike.
- Decision: This repo is only the drawing generator. Vault, numbering, approval workflow, check-in/out, rev stamping and fab-floor viewing belong to the separate sparkCAD / PDM app; this repo only exposes clean hooks for it. This repo owns requirements, rules, decisions and the plan. sr-drawing-pdf proves out the editor core (sheet engine, template, title block, BOM table, subset-font PDF output); its results are evidence and that spike is not repeated here.
- Rejected: PDM features here; a second editor-core spike.
- Supersedes: narrows ADR-012 and the spike B wording of ADR-016
- Reopen if: Daniel changes the split.

## ADR-021: Views come from saved model orientations (2026-11-19)
- Status: Accepted. How a view becomes 2D geometry is open.
- Context: Views must be picked, not rotated by hand on the sheet.
- Decision: A side panel lists the home view, standard views (front, top, side, back, bottom, iso), variations (trimetric and so on) and the user's saved custom-named orientations. The user drags them onto the sheet, SolidWorks-style. The 3D model is never rotated inside the 2D drawing. Saved orientations are read through Fusion's API: Autodesk's reference documents `Design.namedViews`, a `NamedViews` collection with `itemByName` and `add(camera, name)`, and `NamedView.camera` (introduced September 2023). Verified against the docs only, not yet run in Fusion. The docs list four built-in views (TOP, FRONT, RIGHT, HOME), so back, bottom, iso and the variations must be computed by the app. If a live test shows named views cannot be read, a small "save drawing orientation" tool ships inside this package, not as a separate add-in.
- Rejected: rotating the model in the drawing; a separate orientation add-in.
- Supersedes: none
- Reopen if: the live test fails. Open: 2D hidden-line geometry from (a) Fusion's native drawing engine on a saved cloud design, then extracting lines, or (b) out-of-process projection from exported STEP with the handbuilt-cad build123d engine. Both are being tested in sr-drawing-pdf; do not commit yet.

## ADR-022: Identity, data card and the rev hook (2026-11-19)
- Status: Accepted
- Context: Answers to the open data card questions.
- Decision: The part number is the identity; Fusion's hidden component ID is kept only as a trace. The app writes the trimmed data card in `docs/DATA-CARD.md`. At approval the PDM calls the app to re-export with the rev filled in. STEP, sliced files and G-code are package files the PDM handles.
- Rejected: a hidden ID as identity; a hash-chained history in the app; the PDM stamping files itself.
- Supersedes: the Proposed parts of ADR-014
- Reopen if: the PDM app needs a different hand-off.

## ADR-023: License, skills, thumbnail expand (2026-11-19)
- Status: Accepted
- Context: Plan questions Q2, Q3 and Q4.
- Decision: MIT license. Skills are declared in `AGENTS.md`, not committed. "Click a thumbnail to expand" happens in the editor.
- Rejected: committed skill copies; expand in a Fusion palette or in the PDF.
- Supersedes: none
- Reopen if: Spark Robotic needs a different license at hand-over.

## ADR-024: Editing surface is a custom editor, worked as a hybrid (2026-11-22)
- Status: Accepted. Where the editor runs and how views are made are open.
- Context: Spike A showed a native Fusion drawing cannot carry the house style through the API. Spike B showed the handbuilt-cad engine can make the views and sheet from STEP (docs/RESEARCH.md). Daniel chose a custom editor on 2026-11-20 and set how it works on 2026-11-22.
- Decision: Build our own editor, using Fusion's API as a toolbox where it helps. At creation the user picks the style, sheets, sheet size, default views and an auto-dimension scheme, and the app generates most of the drawing: default views placed, automatic dimensions and automatic annotation. The engineer then has full control over everything already on the sheet, and adds sheets and detail views as needed. The editor has built-in agent help or automation for when the engineer wants help while editing.
- Rejected: a native Fusion drawing as the editing surface; fully automatic output with no editing.
- Supersedes: the "Under review" status of ADR-001. Closes spikes A and B of ADR-016; spike C has not been run.
- Reopen if: the editor slice shows the editor screen cannot be built at a reasonable cost. Open: a panel inside Fusion or a separate window; views from STEP with the engine (spike B evidence) or another route.

## ADR-025: Visible edges only (2026-11-22)
- Status: Accepted. A per-view switch is open.
- Context: The first spike B sheet drew hidden lines dashed. Daniel's review asked for visible edges only.
- Decision: Views show visible edges only: no hidden lines in any view, including the pictorial. A hidden feature is shown with a section or a detail.
- Rejected: hidden lines on by default.
- Supersedes: none
- Reopen if: Daniel asks for hidden lines on a view. Open: whether the editor offers a per-view "show hidden" switch that is off by default.

## ADR-026: View labels and scale (2026-11-22)
- Status: Accepted. Section view labels to confirm.
- Context: The test sheets put a label, a scale or a group label under the views. Daniel set the rule.
- Decision: The drawing template sets one scale for the sheet, shown in the title block. A view at the sheet scale gets no scale label. Default views (front, top, right, left, back, bottom, trimetric, isometric and the like) get no view label. A view gets a subtitle only when it is placed at a different scale or the user wants it labelled. Detail views are labelled with their letter and scale.
- Rejected: a label under every view; one group label per row of views; a `TRIMETRIC VIEW` label by default.
- Supersedes: none in this file. It replaces the group-label and pictorial-label lines of the 2026-11-22 style note.
- Reopen if: none. Open: section views are assumed to keep their letter label (`SECTION A-A`), like details.

## ADR-027: Tolerances on dimensions and holes (2026-11-22)
- Status: Accepted. Per-hole overrides are open.
- Context: The title block carries one general tolerance block. Holes usually need a tighter or different tolerance, depending on their purpose.
- Decision: The title block tolerance applies unless a dimension says otherwise. The engineer can set a separate tolerance for hole positions and hole sizes; it applies to all holes in the file and is called out in the hole annotation. Every dimension the user adds has a tolerance option.
- Rejected: one tolerance for everything; hole tolerances fixed by the app.
- Supersedes: none
- Reopen if: none. Open: whether one hole or one group of holes can carry its own tolerance, different from the file-wide hole tolerance.

## ADR-028: STEP plus a Fusion data file, exported together (2026-11-22)
- Status: Accepted
- Context: A STEP gives the engine exact geometry and the component tree, but not the BOM description or material, and not which holes are tapped or how deep the thread is. Engineers who make drawings always have Fusion. An `.f3d` cannot be read outside Autodesk software.
- Decision: When a drawing is made, the add-in exports the STEP and a data file from the open Fusion design in the same step. The engine draws views from the STEP and takes BOM fields and hole / thread definitions from the data file. The `.f3d` is never read by the engine. Views come from the STEP with the engine (spike B), which settles the open point of ADR-021.
- Rejected: STEP alone (BOM and thread data missing); reading the `.f3d` directly (no open reader); Fusion's drawing engine for views (spike A).
- Supersedes: the open point of ADR-021 (how a view becomes 2D geometry). Works with ADR-002 (the spec file still overrides Fusion).
- Reopen if: a real hub design shows data the export cannot reach. Evidence: docs/RESEARCH.md, "Fusion data file with the STEP".

## ADR-029: sr-export's data file, and the drawing's own BOM (2026-11-23)
- Status: Accepted
- Context: sr-export already writes `<name>.bom.json` next to every STEP (schema `sr-bom-sidecar` v1): BOM rows with occurrence paths, linked source and version, holes, threads, tap drills, mass and thumbnails. Our own export script repeated part of it.
- Decision: The engine reads sr-export's `bom.json` as its data file (the "data file" of ADR-028). `research/fusion-data/export_step_and_data.py` is retired as a research script. The drawing still carries its own BOM: it can be moved around the sheets, and every row links to the actual part in every view, so balloons and other annotations can be placed on that part. Part visibility is added to sr-export's file so each view can have its own hide list (sr-export change).
- Rejected: our own export script; a BOM that is only an external file.
- Supersedes: the "data file" source in ADR-028. Works with ADR-002 (the spec file still overrides Fusion fields).
- Reopen if: sr-export's schema changes in a breaking way.

## ADR-030: View quality, fast by default (2026-11-23)
- Status: Accepted
- Context: On a real 147-part assembly the exact hidden-line removal did not finish a view in 7 minutes; the polygonal ("fast") method took 2.5 to 7.3 s per view (docs/RESEARCH.md). SolidWorks, FreeCAD and Creo offer the same choice.
- Decision: Views are made with the fast method by default. Exact edges are snapped in where dimensions, hole callouts and DXF need true circles and arcs. A full-fast option (no snapping) is offered. The engineer can switch any single view between the methods in the drawing.
- Rejected: exact only (too slow on real assemblies).
- Supersedes: none
- Reopen if: the fast method misses edges that matter on real drawings.

## ADR-031: Real test design (2026-11-23)
- Status: Accepted
- Context: Tuning needs a real, typical assembly.
- Decision: `custom-pdm-enclosure-v2c-F1` (custom-pdm project, 147 parts, linked parts, a sub-assembly, PCBs) is the reference assembly for speed and quality tests.
- Rejected: only small test assemblies.
- Supersedes: none
- Reopen if: Daniel names another reference design.

## ADR-032: Data card and output formats (2026-11-23, Daniel's answers of 2026-11-20)
- Status: Accepted. DXF is open.
- Context: Daniel's 2026-11-20 answers were not recorded (workstation-core coordinator-kit: record every answer in its home the same turn).
- Decision: The data card is not the app's job: the PDM makes and keeps it, pulls most data from the imported files, and the user fills in the rest; its history is the PDM's too. File control and locking are the PDM's. The app's lane is the STEP and the drawing, ready for a PDM, with a hand-off modelled on Fusion Manage and SOLIDWORKS PDM. Output: PDF for sure, no DWG. DXF is undecided; Daniel expects it for CNC laser and router cutting.
- Rejected: the app writing the data card (ADR-014, ADR-022).
- Supersedes: the data-card parts of ADR-014 and ADR-022; the "PDF and DXF" export of ADR-018 becomes "PDF; DXF open".
- Reopen if: the PDM needs the app to write a card.

## ADR-033: Hidden lines never drawn, no per-view switch (2026-11-23)
- Status: Accepted
- Context: Question H4. handbuilt-cad DRAWING-RULES 14 and its AGENTS.md rule 5 say never show hidden lines; ADR-007 makes that house style the target.
- Decision: No view ever shows hidden lines. There is no per-view "show hidden" switch; a hidden feature is shown with a section or detail.
- Rejected: a per-view switch, off by default.
- Supersedes: the open point of ADR-025.
- Reopen if: Daniel asks for hidden lines on a view.

## ADR-034: Sub-assemblies, hole positions, tapped holes (2026-11-23)
- Status: Accepted
- Context: Questions H15, H16, H17. handbuilt-cad skill cad-drawing and DRAWING-RULES 21a and 40; Daniel's 2026-11-22 drawing instruction.
- Decision: A finished sub-assembly is one installation item (one balloon) in its parent package; its own parts are ballooned on the step that builds it, or in its own package. Hole positions and other fabrication-critical sizes go in dimensioned assembly sections and details, never on separate part sheets. Tapped holes are called out with thread and tap drill; through holes (plain or tapped) are THRU with no depth; blind holes show the real thread depth and the drill depth when it is deeper.
- Rejected: ballooning every child on sheet 1; separate part sheets for hole positions; thread-only callouts.
- Supersedes: none
- Reopen if: a hole table is wanted as well as the sections and details.

## ADR-035: Sheet scale and section labels (2026-11-23)
- Status: Accepted
- Context: Questions H18, H20. Daniel's 2026-11-22 instruction to follow the drawing style note (scale that fills the sheet; sections lettered and labelled). ADR-026 dropped labels only for default views.
- Decision: The sheet scale is the largest standard scale that fits the views with room for dimensions. Section views keep their label (`SECTION A-A`) and letters, like detail views; the label adds a scale only when it differs from the sheet.
- Rejected: a fixed 1:1; unlabelled sections.
- Supersedes: none
- Reopen if: none.

## ADR-036: Thumbnails may live outside the drawing (2026-11-23, Daniel's answer of 2026-11-22)
- Status: Accepted. Thumbnail source is open (H25).
- Context: Daniel: thumbnails can live in a separate external BOM file; they are not required on the drawing sheet.
- Decision: BOM thumbnails go in an external BOM file; the drawing's own BOM (ADR-029) does not need them. F3D tested at 45 of 45 parts, about 0.5 s each, on the reference assembly.
- Rejected: thumbnails required on the drawing sheet.
- Supersedes: the "on the drawing" reading of ADR-003.
- Reopen if: Daniel wants thumbnails on the sheet.

## ADR-037: Editor window, view moves, deletes (2026-11-23)
- Status: Accepted
- Context: Questions H3, H12, H13.
- Decision: The editor is a separate window opened from a button in Fusion. When the sheet scale changes, placed views keep their positions; if views overlap, the user moves them. Deleting a parent view leaves its projected children as free views.
- Rejected: a panel inside Fusion; keeping the parent-child gap on a scale change (what the editor slice built); deleting children with the parent.
- Supersedes: the "where the editor runs" open point of ADR-024.
- Reopen if: none.

## ADR-038: Tolerance by decimal places, per dimension (2026-11-23)
- Status: Accepted
- Context: Question H21. Builds on ADR-027.
- Decision: Any feature dimension can carry its own tolerance. The title block's tolerance block sets the tolerance for each number of decimal places, so the number of decimals shown on a dimension sets its tolerance. Each dimension shows the default number of decimals, or more or fewer as the user sets it. In a hole table the decimals can be set per row or for the whole table.
- Rejected: one fixed tolerance per file for holes.
- Supersedes: the open point of ADR-027.
- Reopen if: a dimension needs an explicit ± tolerance that no decimal count gives.

## ADR-039: Thumbnails from F3D; view lines must look like a drawing (2026-11-23)
- Status: Accepted. The view method per model type is being tested.
- Context: Questions H25 and H32 (DRAWING-RULES 16 against the fast method of ADR-030).
- Decision: BOM thumbnails come from F3D, bundled with the app. For views, the test is the result: every view shows smooth, continuous lines and never looks like a mesh, whatever the model is made of (solids, surfaces, B-rep bodies or mesh bodies). A drawing that shows thousands of triangle edges from a mesh body is a defect. The method that meets this per model type is chosen from example drawings.
- Rejected: Fusion screenshots for thumbnails; a method chosen by name rather than by how the drawing looks.
- Supersedes: refines ADR-030.
- Reopen if: the example drawings show no method meets the test for a model type.

## ADR-040: Render modes per view (2026-11-23)
- Status: Accepted. FAST DRAFT reading to confirm; more tests on simple and large models first (H34b).
- Context: Daniel reviewed the view-method example sheet (docs/RESEARCH.md, "View methods compared") and named the modes.
- Decision: Four render modes, chosen per view:
  - UHQ: exact B-rep hidden-line removal (row 1 of the example).
  - HQ: fast polygonal method with the pieces joined into continuous lines (row 3).
  - DRAFT: fast polygonal method, raw pieces (row 2).
  - FAST DRAFT: mesh creases and silhouettes (row 5), optional, for very large files with many parts or sheets.
  Lower modes can be used while editing, so the drawing loads, saves and redraws quickly. At the final save the user
  chooses HQ or UHQ and the views are converted then. The mode picker shows a thumbnail of each mode (first set from
  the example sheet). Any placed view can be switched to another mode from its right-click menu ("Change render mode").
  All three of UHQ, HQ and DRAFT are acceptable on screen.
  Tangent edges have their own three settings per view, to speed up rendering or improve the look: hidden, drawn,
  or partial (what "partial" draws is to be confirmed). Default: drawn, in every view (Daniel, 2026-11-23). This
  differs from handbuilt-cad DRAWING-RULES 16, which drops tangent edges from orthographic views; for this app
  Daniel's default wins.
- Rejected: one fixed method for all views; a mesh body drawn from its triangles.
- Supersedes: refines ADR-030 and ADR-039.
- Reopen if: tests on simple and large models show a mode that looks wrong.

## ADR-041: ADR-028 supersedes ADR-008 (2026-11-23)
- Status: Accepted
- Context: ADR-028 dropped reading the .f3d, but did not name ADR-008 ("generate from f3d when possible"), so the two read as a conflict (drift watcher, 2026-11-23).
- Decision: Views and data come from the STEP plus sr-export's `<name>.bom.json` (ADR-028, ADR-029). The app never reads the .f3d. This entry only records the lineage; no new choice.
- Rejected: editing ADR-008 or ADR-028 in place (DECISIONS is append-only).
- Supersedes: ADR-008.
- Reopen if: ADR-028 is reopened.

## ADR-042: Render-test inputs, Fusion host, tangent "partial", anti-aliasing (2026-11-23, Daniel)
- Status: Accepted
- Context: Render tests (ADR-040) needed models, a Fusion host, and the meaning of "partial" tangent edges (H35-H38, H40).
- Decision: Test models come from Daniel's Spark hub: filament cabinet, RTR, AOI, PDM, fuse boxes and the fuel hanger (H35c). Tests and exports run in local desktop Fusion, the way engineers will use the app (H36a). "Partial" tangent edges hide the start and end segments of each tangent edge, as SOLIDWORKS "Hide ends" does (H37, from SOLIDWORKS help "Tangent Edge Display Overview"). FAST DRAFT is row 5: mesh creases plus silhouettes (H38a). The render tests include the anti-aliasing fixes: mesh made finer as the view scale grows, true arcs and circles, and supersampled PNG and thumbnail output (H40a).
- Rejected: Fusion Compute for tests (the workstation root guide prefers it in general; this repo's use is desktop); a thin phantom-font style as "partial" (that is SOLIDWORKS "Use font").
- Supersedes: refines ADR-040 (what "partial" draws).
- Reopen if: engineers use the app with no window, or "Hide ends" looks wrong in tests.

## ADR-043: Keep the data card draft as reference (2026-11-23, Daniel, H39)
- Status: Accepted
- Context: ADR-032 moved the data card to the PDM, so this repo no longer uses `docs/DATA-CARD.md`. Where it should go was open (H39).
- Decision: Keep `docs/DATA-CARD.md` in this repo with its superseded banner, as reference for any repo that wants it. Nothing in this repo writes or reads it.
- Rejected: deleting it; moving it to another repo now.
- Supersedes: none; refines ADR-032.
- Reopen if: another repo takes ownership of the data card.

## ADR-044: Line endings: LF everywhere, Windows scripts CRLF (2026-11-23, Daniel, H42)
- Status: Accepted
- Context: Windows `core.autocrlf` rewrote copied gate scripts, so `.github/registry-check.py` on disk no longer matched the workstation copy. Daniel answered this in another session as "answer T" (relayed in PR #31 by Grok Bot); it is numbered H42 here on the one question counter.
- Decision: A root `.gitattributes` (PR #31) sets `* text=auto eol=lf`, CRLF for `.bat/.cmd/.ps1/.psd1/.vbs`, and marks images, PDF, zip, xlsx and CAD files (STEP, STL, 3MF, f3d) binary. Same base rules as workstation and handbuilt-cad. `.gitattributes` is the enforcer.
- Rejected: per-clone `core.autocrlf` settings.
- Supersedes: none.
- Reopen if: a tool needs CRLF files.

## ADR-045: Render mode chosen from results, per model (2026-11-24, Daniel, H46)
- Status: Accepted. No fixed default yet.
- Context: The render tests (docs/RESEARCH.md, "Render tests on real models", PR #34) recommended HQ by default, UHQ in the background, and asked whether DRAFT stays its own mode (H46).
- Decision: No default mode is set yet. Every render test shows Daniel the results of all four modes side by side (compare sheet, mode picker, times, sizes), and he picks the mode for that model. All four modes stay until the results settle a default.
- Rejected: fixing HQ as the default now; dropping DRAFT now.
- Supersedes: none; refines ADR-040.
- Reopen if: Daniel's picks over the H43 models point to one default.

## ADR-046: More render-test models (2026-11-24, Daniel, H43)
- Status: Accepted
- Context: ADR-042 named the test models; the RTR file was not found, and the AOI and PDM picks were open (H43).
- Decision: Test all three AOI designs ("Assembly Fixture, AOI XY", "AOI v3", "AOI Assembly, Prototype Fixture, DRG") and all three PDM designs (custom-pdm-enclosure-v2c-F1, CPDM-ENC-109, CPDM-HAR-203). For RTR, look for big models in Daniel's OneDrive models folder and his Fusion hubs. Hub folder "RTR v2" (SparkleBots / Dan) is empty, so RTR is replaced by the biggest STEP models found there until Daniel names the RTR file.
- Rejected: one pick per family.
- Supersedes: none; refines ADR-042 (test models).
- Reopen if: Daniel names the RTR file.

## ADR-047: Test models from the OneDrive models folder only, for now (2026-11-24, Daniel, H48)
- Status: Accepted
- Context: Hub files are being moved and work is still happening on the PDM; a live open of the PDM assembly froze Fusion (BACKLOG 2026-11-24).
- Decision: Until Daniel says otherwise, render tests use STEP files from his OneDrive models folder only. No hub files and no opens in Fusion.
- Rejected: opening hub designs by file id; using STEP files from other folders.
- Supersedes: the hub-file parts of ADR-042 and ADR-046 (models), for now.
- Reopen if: Daniel says the hub and PDM work have settled.

## ADR-048: Two render modes, named by what they give (2026-11-24, Daniel, H52)
- Status: Accepted. Which two, and their names, open (H55).
- Context: The four mode names (UHQ, HQ, DRAFT, FAST DRAFT) do not match the results (docs/RESEARCH.md, "All render tests compared").
- Decision: Keep two modes: one very fast that may give up line quality, one with accurate, high-quality lines that may take longer. Pick them from the compiled results and rename them by what they actually give.
- Rejected: four modes; the current names.
- Supersedes: the four-mode list of ADR-040 and the per-model pick of ADR-045.
- Reopen if: none.

## ADR-049: Every method must make working views before the pick (2026-11-24, Daniel, H56)
- Status: Accepted
- Context: UHQ and FAST lost outlines on the CC-500 pendant; HQ bowed the AOI yoke slots. Daniel will not pick two modes (ADR-048, H55) until every method has had the chance to make working views.
- Decision: Each method is fixed until it makes complete, correct views on every test model, then all models are re-run with the fixed code. A method that cannot be made to work is out of the running. Fixes so far (`research/render-tests/render_modes.py`): HQ arc fitting checks the arc between points (no bowed lines); UHQ adds the polygonal outlines that exact tracing drops on free-form faces; FAST uses a per-edge depth tolerance (face depth span, capped at 20 px) so silhouettes are not hidden. UHQ timeout raised to 600 s per view for the re-run.
- Rejected: picking from results where a method failed for a fixable reason.
- Supersedes: none; works with ADR-048.
- Reopen if: none.

## ADR-050: PDM shell STEP skipped for now (2026-11-24, Daniel, H53)
- Status: Accepted
- Context: The PDM STEP in the models folder (`custom-pdm-enclosure-revF`) holds only the assembly tree; its parts are external references to `Parts/*.stp`, which render_modes.py does not read.
- Decision: Skip the PDM model in the render tests for now (H53b). The renderer is not changed to load external references.
- Rejected: teaching the renderer to load external references now (H53a).
- Supersedes: the PDM part of ADR-046.
- Reopen if: the PDM work settles (ADR-047) or the drawing app must read STEP files with external references.

## ADR-051: A drawing that takes over 2 minutes fails (2026-11-24, Daniel)
- Status: Accepted
- Context: UHQ timed out or ran 6-20 minutes on large assemblies (docs/RESEARCH.md, "All render tests compared"). Daniel: any size model must become an engineering drawing; size is never the reason, the method or the code is.
- Decision: Any render mode that takes longer than 2 minutes from the STEP file to finished views on any test model is an automatic fail. Speed work uses the whole PC (all CPU cores, the GPU), not one core. The XQ method (exact B-rep edges, visibility from a GPU depth buffer, `research/render-tests/xq_render.py`) is the first method that meets this on all 16 models.
- Rejected: per-view timeouts that leave views empty; judging speed with the STEP read left out.
- Supersedes: the 600 s per-view UHQ timeout of ADR-049, as a pass mark.
- Reopen if: none.

## ADR-052: Two render modes: Exact Lines and Quick Look (2026-11-25, Daniel, B1a)
- Status: Accepted
- Context: The fix2 and XQ runs (docs/RESEARCH.md) left one method that is both the fastest and the most exact: XQ, exact
  B-rep edges with visibility from the GPU depth buffer. UHQ and FAST fail ADR-051; HQ and DRAFT are mesh-based.
- Decision: Two modes, named by what they give. **Exact Lines**: XQ at full depth-buffer resolution with true arcs; used
  for released files. **Quick Look**: XQ at a 2048 px depth buffer with no arc fitting; for previews while editing.
  Code: `research/render-tests/xq_render.py --mode exact|quick`.
- Rejected: XQ with HQ as the fast mode (B1b); XQ only (B1c).
- Supersedes: the four modes of ADR-040 and the per-model pick of ADR-045; settles ADR-048.
- Reopen if: a model shows a defect Exact Lines cannot fix, or Quick Look is not much faster on large models.

## ADR-053: STEP read cached by file hash (2026-11-25, Daniel, B5a)
- Status: Accepted
- Context: The STEP read was 48 % of the worst XQ time (CC-000: 42 s of 88 s), on one core; open-source OCCT has no
  parallel STEP reader.
- Decision: A STEP is read once. Its shape is kept as `<cache>/<sha256 of the file>.brep` (cache folder: `SRDP_CACHE`,
  else `~/.cache/sr-drawing-pack`). The file content, not its name or date, decides a cache hit. The file is written
  under a temporary name and renamed, so a stopped run never leaves a half-written cache.
- Rejected: parallel STEP read in worker processes (B5b, kept as a later option); no cache (B5c).
- Supersedes: none.
- Reopen if: the cache folder grows too large (no clean-up yet; BACKLOG).

## ADR-054: Fusion Desktop app lock is back (2026-11-25, Daniel, B3a)
- Status: Accepted
- Context: AGENTS.md said the Fusion lock was retired (2026-11-22), but the workstation session hook now adds a
  `fusion-desktop` app lock, separate from the harness.design lock.
- Decision: Use the workstation `fusion-desktop` lock before a script run in the Fusion app or driving the app
  (acquire, check in every 10 min, release). Fusion Compute and Fusion Data MCP need no lock.
- Rejected: keeping the lock retired in this repo (B3b).
- Supersedes: the 2026-11-22 "Fusion lock retired" line in AGENTS.md.
- Reopen if: the workstation drops the lock.

## ADR-055: Act on the one real choice (2026-11-25, Daniel)
- Status: Accepted
- Context: Daniel: no reason to ask everything.
- Decision: When only one choice really moves the project forward, the agent takes its recommendation and reports it.
  Questions are asked only for real trade-offs, listed by ID only (never numbered).
- Rejected: asking every decision.
- Supersedes: none; works with the question-ID rule in AGENTS.md.
- Reopen if: none.

## ADR-056: Drawings and maker files (2026-11-25, Daniel)
- Status: Accepted
- Context: Spark Robotic cuts DXF on CNC laser, plasma and router tables, runs .nc files (CNC machine G-code) and prints from sliced G-code files. ADR-032 left DXF open.
- Decision:
  - Every item we make gets a drawing by default, for reference and to check the made part against.
  - "Maker files" are any files used to make or fabricate a part: DXF, .nc, G-code, sliced files, and so on.
  - Not every item needs every file: the user picks the outputs for each item when generating.
  - DXF is an output (closes ADR-032's open DXF point).
  - Only drawings are editable. Maker files made by other software (sliced G-code, most .nc) are brought into sparkCAD paired with their item and controlled the same as drawings, because they make parts. An ID or fingerprint binds each maker file to its item and rev, so they always match and always change together.
  - A drawing can be reopened and edited after export; the user never has to remake it from scratch (Daniel's main concern; how is open, C7).
- Rejected: maker files kept outside the vault; every item forced to carry every file type.
- Supersedes: the open DXF point of ADR-032.
- Reopen if: none.

## ADR-057: Assemblies link their parts in the vault (2026-11-25, Daniel)
- Status: Accepted
- Context: Daniel wants to find every part inside an assembly, and every assembly a part is used in.
- Decision:
  - The hand-over JSON carries the assembly's BOM items, so every custom part and sub-assembly we make is linked to each assembly that uses it.
  - Every custom part and sub-assembly in an assembly, and the custom parts inside those sub-assemblies, has its own drawing and paired maker files in the vault.
  - The vault answers two queries: "contains" (what is in this assembly) and "where used" (which assemblies use this part).
- Rejected: links kept only on the drawing's parts list.
- Supersedes: none; works with ADR-029 (BOM from sr-export's bom.json) and ADR-032 (the vault keeps the record).
- Reopen if: none.

## ADR-058: Part numbers from the vault counter, written into Fusion first (2026-11-25, Daniel, D1a, C8a)
- Status: Accepted
- Context: The title block and BOM must carry the vault's number from the start; Fusion is where the BOM is made.
- Decision: A Fusion add-in button "Get part numbers" takes the next numbers, by kind, from the vault counter for every custom component with a blank part number and writes them into the Fusion components. The drawing title block and the BOM read them from Fusion; nobody types a number on a drawing. The vault accepts only numbers it issued. Vault unreachable: the drawing stays DRAFT with no number and cannot be uploaded. Format: PRT / SUB / ASY / CBL / WIR-####, plus MFR (purchased) and CUS (customer).
- Rejected: engineers type numbers by a rule; the vault numbers at upload.
- Supersedes: refines ADR-019 (the vault's single counter still hands out every number).
- Reopen if: none.

## ADR-059: Editable drawing file (2026-11-25, Daniel, C7a)
- Status: Accepted
- Context: A PDF cannot be edited; drawings must be reopened and edited later (ADR-056).
- Decision: The editor saves its own drawing file (sheets, view positions, dimensions, notes, parts-list placement, the STEP fingerprint). PDF and DXF are exports of it. It is stored in the vault beside the PDF. Editing later: check out, open in the editor with Fusion on the model, edit, check in.
- Rejected: regenerating from scratch.
- Supersedes: none.
- Reopen if: none.

## ADR-060: Maker-file pairing and binding (2026-11-25, Daniel, C9a, C4a)
- Status: Accepted
- Context: Maker files must always match their item's rev (ADR-056).
- Decision: Outside maker files are paired in the drawing tool's "Save to vault" window or later in the vault, same rules. Every drawing and maker file records the sha256 fingerprint of the STEP it was made from; G-code and .nc get a stamp comment line (number, rev, fingerprint), DXF a text note.
- Rejected: fingerprint in the JSON only; vault-only pairing.
- Supersedes: none.
- Reopen if: a machine controller rejects the stamp line.

## ADR-061: Child revs and the release check (2026-11-25, Daniel, C5a, C6a)
- Status: Accepted
- Context: Assemblies must not release with stale or missing child documents (ADR-057).
- Decision: A new child rev flags each parent "review needed", never an automatic parent rev. An assembly cannot release until every custom child, all the way down, has its drawing and needed maker files with matching fingerprints.
- Rejected: parent follows the latest child; warn only.
- Supersedes: none.
- Reopen if: none.

## ADR-062: Build order (2026-11-25, Daniel, D2a, D3b, B9a, C3a, C2a)
- Status: Accepted
- Context: Many open steps; Daniel's usage is near its limit.
- Decision: Write and approve the full steps 1-9 lifecycle section in SPEC before building more features (D2a). One work stream at a time until Daniel's usage resets, then parallel agents (D3b, for now). First features: more sheets, first angle, detail views, wireframe (B9a). First BOM style on the sheet: indented (C3a). Exploded views: exploded positions added to the data file the Fusion export writes (C2a; an sr-export change).
- Rejected: features before the lifecycle plan; parallel streams now.
- Supersedes: none.
- Reopen if: usage resets (switch to parallel streams).

## ADR-063: The vault plan lives in the EasyPDM fork (2026-11-25, Daniel, D4a)
- Status: Superseded by ADR-079 and ADR-102 (2026-12-08): the IAP sparkCAD vault is the one vault; EasyPDM is reference only.
- Context: The sparkCAD agent must build this plan, not fall back to something else.
- Decision: The vault side is written into the EasyPDM fork (research655/EasyPDM) on the workstation-core template: its docs/DECISIONS.md V-001 to V-009 and docs/SPEC.md milestones V0 to V8 restate ADR-056 to ADR-061, with a rule that the SPEC is binding. Agents work there on branches and PRs. Open there: D5 rev format, D6 approval rule, D7 purchased parts.
- Rejected: only Daniel's sparkCAD sessions touch it.
- Supersedes: none.
- Reopen if: none.

## ADR-064: Vault answers D5a, D6a, D7 (2026-11-25, Daniel)
- Status: Accepted
- Context: Questions recorded in the EasyPDM fork (its V-010 to V-012).
- Decision: Vault revs follow ADR-011 (D5a). Anyone who did not make the change approves; admins and app owners may approve their own (D6a). Only controlled files go in the vault: bought (off-the-shelf) and customer parts get no vault item and no drawing and appear only as BOM rows with their maker or customer number; live Fusion models stay in the Fusion hub as "living" or "prototype" files (D7). So the drawing's BOM lists bought parts by maker number, and "Get part numbers" (ADR-058) numbers only made items (PRT, SUB, ASY, CBL, WIR).
- Rejected: plain A, B, C revs; admin-only approval; vault items for bought or customer parts.
- Supersedes: the MFR and CUS kinds in ADR-058.
- Reopen if: none. Open: D8, STEP files in the vault (EasyPDM fork SPEC).

## ADR-065: One repo; sr-drawing-pdf joined here; Claude owns the engine (2026-11-27, Daniel, E1a)
- Status: Accepted
- Context: Rules lived in sr-drawing-pack and code in sr-drawing-pdf, and the split kept drifting. Daniel handed both repos to Claude.
- Decision: sr-drawing-pdf is merged into this repo with its full git history (main at 780ea75): `SRDrawing/`, `tests/`, `tools/`, `dev/`, `pull.cmd` at the root; its docs under `docs/engine/`; its agent rules folded into AGENTS.md and `.claude/rules/drawing-engine.md`. sr-drawing-pdf is archived, read-only. Claude owns engine and editor work (was Grok). The work-PC Fusion add-in junction is re-pointed at this repo's `SRDrawing/` folder (later renamed from `SRDrawingPDF/`, ADR-070).
- Rejected: moving these docs into sr-drawing-pdf (E1b); keeping two repos (E1c).
- Supersedes: the "who owns what" split in ADR-020 (sr-drawing-pdf as evidence-only spike).
- Reopen if: none.

## ADR-066: 3D model viewer for vault items (2026-11-27, Daniel, E2a)
- Status: Superseded by ADR-105 (2026-12-08): the viewer page and GLB export were deleted; sparkCAD's viewer does this job.
- Context: Daniel wants an interactive 3D viewer for vault models: orbit like Fusion, explode, hide and show parts, no editing.
- Decision: This repo exports a GLB (compact web 3D file) beside the STEP, keeping the part tree and names, plus one stand-alone viewer page (three.js: orbit, explode, hide/show, part tree). The vault (EasyPDM fork, ADR-063) embeds the page; it does not build its own.
- Rejected: building it inside the EasyPDM fork (E2b); parking it (E2c).
- Supersedes: none.
- Reopen if: GLB export of the AOI assembly is too slow or too large to open in a browser.

## ADR-067: Viewer selects, explodes and drags parts (2026-11-27, Daniel)
- Status: Accepted; these tools now live in sparkCAD's viewer (IAP PR #212, T1a, ADR-105).
- Context: Daniel wants users to select one or many components and explode or drag just those.
- Decision: The model viewer (ADR-066) has multi-select (Ctrl/Shift click, tree rows, a Multi-select toggle for touch), an explode slider that acts on the selection (or the whole model when nothing is selected), and a Move mode that drags the selection in the screen plane. Moves and explodes are for looking only: they never change the GLB or STEP, and Reset positions undoes them.
- Rejected: none.
- Supersedes: "view-only, explode the whole model" in ADR-066.
- Reopen if: users need saved exploded views (would need a file format for them).

## ADR-068: Lifecycle approved; parallel streams; one coordinator (2026-11-30, Daniel, E5a, E6a)
- Status: Accepted
- Context: The steps 1-9 lifecycle section (PR #49) was written for approval, and two coordinator chats had been working this repo.
- Decision: The SPEC section "Design lifecycle, steps 1-9" is approved as written, its gaps stay marked (E5a). Daniel's usage has reset, so ADR-062's parallel streams start: S1 Fusion add-in, S2 engine, S3 editor (each its own branch, worktree under the scratch folder, PR), S4 vault V1 in the EasyPDM fork. The coordinator chat that merged PRs #41 to #48 stays the one coordinator for this repo's root STATE (E6a); the SR Drawing Pack project chat launched the streams and hands their tracking to it.
- Rejected: changes to the lifecycle section first (E5b); this chat as sole coordinator (E6b); two coordinators (E6c).
- Supersedes: "one stream at a time" in ADR-062 (it lasted until the usage reset).
- Reopen if: none.

## ADR-069: Third angle is the template default (2026-11-30, Daniel)
- Status: Accepted
- Context: PR #53 added first-angle projection as a drawing setting.
- Decision: Every new drawing uses third-angle projection unless the user picks first angle for that drawing. The template, the engine defaults and the editor all start in third angle.
- Rejected: first angle as default.
- Supersedes: none.
- Reopen if: none.

## ADR-070: Add-in named SR Drawing (2026-11-30, Daniel)
- Status: Accepted
- Context: Daniel wanted a better name than SR Drawing PDF after the engine moved into this repo.
- Decision: The Fusion add-in is named **SR Drawing**. The add-in folder, module and AddIns junction are `SRDrawing`. The main toolbar command is `srDrawingCmd`, shown as "SR Drawing". Settings live in `%APPDATA%\SRDrawing`. The GitHub repo stays `sr-drawing-pack`.
- Rejected: keeping the SR Drawing PDF / SRDrawingPDF name.
- Supersedes: the `SRDrawingPDF` junction and display name in ADR-065.
- Reopen if: none.

## ADR-071: SR buttons only on the SR Tools tab, each with its own icon (2026-11-30, Daniel)
- Status: Accepted
- Context: The add-in put its buttons on the Add-Ins, Make and Insert panels as well as the SR Tools tab, and all five buttons (SR Drawing, SR Sheet, Get part numbers, Make drawing, Save to vault) used the same icon. Daniel: buttons go nowhere until the add-in is enabled, then only on the SR Tools tab; every icon different and showing what the button does; text labels if possible.
- Decision: Each button sits on its own panel on the shared SR Tools tab (Design workspace), named after the button so the name shows under the icon; Fusion has no text option for toolbar buttons. No other panel, tab or toolbar. Pinned by default only (`isPromotedByDefault`), so Fusion keeps the user's pin choice. `panels.json` is no longer read. Each button has its own icon folder under `SRDrawing/resources/` (`dev/draw_icons.py`). The same placement code is in sr-bom, sr-export and sr-fastener.
- Rejected: the configurable multi-panel list (`panels.json`); one shared icon.
- Supersedes: the multi-panel placement from PR #1 (sr-drawing-pdf history).
- Reopen if: Fusion adds a text option for toolbar buttons.

## ADR-072: One SR Drawing button; every step automatic; Save to vault in the editor (2026-11-30, Daniel)
- Status: Accepted
- Context: The add-in had five toolbar buttons: SR Drawing (Fusion's own drawing engine, four views to PDF), SR Sheet
  (our engine and the editor, PR #15), and Get part numbers, Make drawing, Save to vault (PR #51, SPEC steps 2, 3, 6
  turned into buttons). They overlapped, could be pressed in any order, and Make drawing exported a STEP and a BOM
  before any drawing existed. Daniel: one fluid flow on our engine, part numbers and checks automatic, Save to vault
  inside the editor when the engineer decides the drawing is ready, and rules so this does not happen again.
- Decision: The add-in has one button, **SR Drawing**. One click runs, in a fixed order (`SRDrawing/drawing_job.py`):
  automatic part numbers for blank made parts (no vault, failed login or refusal: carry on, flag it), drawing checks
  (number, description, material), the Fusion mesh read for the views, a hidden STEP + sr-export `bom.json` into the
  work folder, then the sheet is built outside Fusion and the editor opens with every problem under Drawing checks.
  The views do not use the STEP (they come from the mesh read); the STEP and `bom.json` exist only because Save to
  vault needs the fingerprint (ADR-060) and the children, and the editor runs outside Fusion. The hand-over record is
  built when Save to vault is pressed, never shown as a step. Save to vault is a button inside the editor. The
  Fusion-drawing path is removed. Rules in AGENTS.md "Buttons and workflow".
- Rejected: separate step buttons (out-of-order presses give garbage); keeping the Fusion-drawing button beside ours;
  exporting STEP/BOM before the drawing as a user step; automatic Save to vault.
- Supersedes: the buttons in ADR-068's approved SPEC steps 2, 3 and 6 (the steps stay, as automatic steps and an
  editor action); the five-button part of ADR-071 (the SR Tools tab placement stays); the Fusion-drawing button
  from the start of sr-drawing-pdf (PR #1, ADR-070's `srDrawingCmd` id now runs our engine).
- Reopen if: Daniel asks for another button by name.

## ADR-073: Numbers taken before a refusal are listed, not hidden (2026-11-30, F5, ADR-055)
- Status: Accepted
- Context: Automatic part numbering asks the vault once per kind (ASY, SUB, PRT, ...). If a later kind is refused or
  answered badly, the earlier kinds' numbers are already reserved in the vault, but nothing is written into Fusion,
  and the vault never reissues them. The message only gave the refusal, so those numbers were lost from sight.
- Decision: The Drawing checks line names every number already taken, with its component, and says it stays unused;
  the engineer can note it or type it into that component's part number in Fusion. Still nothing is written into
  Fusion on a refusal. Taken as the one real choice (ADR-055): every kind is already reserved before any is
  written, and the vault has no all-kinds-at-once call and no way to hand numbers back, so listing them is the
  only fix on this side.
- Rejected: writing the earlier kinds into Fusion (a half-numbered design); hiding the numbers.
- Supersedes: none.
- Reopen if: the vault gets one reserve call for several kinds, or a release call that hands numbers back.

## ADR-074: View display modes like SolidWorks, per view (2026-11-30, Daniel, F3)
- Status: Accepted; ADR-164 adds the plain Shaded mode and removes the tangent-edge setting.
- Context: PR #53 added wireframe, which clashed with ADR-033 ("no hidden lines"). Daniel wants the full set of SolidWorks drawing display modes.
- Decision: Every view has a display mode the user switches in the editor, per view: shaded with edges, hidden lines removed, hidden lines visible (dashed), and wireframe. Each mode offers draft or high quality. Each view also sets tangent edges: visible, hidden, or dashed. Every mode projects edges as they would look viewed in real life. Hidden lines removed stays the default.
- Rejected: hidden lines never shown (ADR-033); wireframe dropped.
- Supersedes: ADR-025 (visible edges only) and ADR-033 (hidden lines never drawn, no per-view switch); answers F3.
- Reopen if: none.

## ADR-075: Draft file names and the sheet 2+ scale box (2026-11-30, Daniel, F1b, F2a)
- Status: Accepted
- Context: A draft drawing has no part number, so `<part number>.srdrawing` cannot name it; continuation sheets had no scale box.
- Decision: A drawing with no part number saves as `DRAFT-<title>.srdrawing` and is renamed to `<part number>.srdrawing` once numbered (F1b). The continuation title block (sheet 2 and later) gets a SCALE box (F2a).
- Rejected: refuse to save drafts; name drafts after the Fusion design; no scale box on sheet 2+.
- Supersedes: the continuation-sheet field list in SPEC "Sheets" (adds SCALE).
- Reopen if: none.

## ADR-076: Editor window and STEP type (2026-11-30, Daniel, E7, E9)
- Status: the editor window part is superseded by ADR-276 (its own window, no browser). The STEP part stands.
- Status: Accepted
- Context: The editor opens in a browser tab; Fusion exports AP214 STEP only, and handbuilt-cad rule 23 asks for AP242.
- Decision: Build both editor windows, a browser tab and a browser app-mode window with no address bar, and let Daniel pick after using them (E7). Keep Fusion's AP214 export as the fingerprinted STEP and also write an AP242 copy beside it with the engine's STEP tools; the hand-over records both (E9).
- Rejected: one editor window chosen now; a real desktop window for now; AP214 only; AP242 only.
- Supersedes: none.
- Reopen if: Daniel picks one editor window.

## ADR-077: DXF content picked at export; View quality is the default for new views (2026-12-01, Daniel, E8c)
- Status: the DXF part is superseded by ADR-127 (2026-12-12): the engine writes no DXF. The view-quality default stands.
- Status: Accepted
- Context: E8 asked what the DXF holds for CNC cutting. The drawing-wide "View quality" setting (draft / high) only
  recorded a word next to the per-view Quality of ADR-074 and redrew nothing (BACKLOG 2026-11-30).
- Decision:
  - DXF export offers both, picked at export in the editor and in Save to vault: **full sheet** (frame, title block,
    notes, dimensions, views; matches the PDF) or **views only at true 1:1 size** (part outline lines; no frame,
    text or dimensions; for laser, plasma and router tables) (E8c). Views only is the default for the plate, laser,
    plasma and router part types, the full sheet for the rest.
  - Amended 2026-12-11 (IAP U5, Daniel 2026-12-10): no part type defaults to views only any more; the DXF content
    starts at the full sheet and the engine's DXF is not ticked by default (the shop DXF is Fusion's export, NC and sliced
    files come from the shop's own software; all are uploaded in sparkCAD). The engineer may still tick it and pick views only by hand.
  - Views only is one DXF per view, `<name>-<view label>.dxf`: the visible outline of a front, top or right view
    in model millimetres, the part's lower-left corner on the origin, true CIRCLE and ARC entities. Centre, hidden
    and tangent lines are left out; pictorial and detail views are left out and named. One file per view because a
    cutting table cuts every line in a file: three views in one file would cut three parts. Save to vault sends
    every file, each its own hand-over entry with role `drawing_dxf`.
  - The drawing-wide View quality (draft / high) is the default quality of every new view; a view's own Quality
    (ADR-074) overrides it. Views already on the drawing keep theirs. Same words as the per-view quality; an older
    drawing's `hq` reads as `high`.
- Open: G8, the AP242 copy (ADR-076) needs a Python with OCP on the work PCs (answered by ADR-092, G8a).
- Rejected: full sheet only (E8a); views only (E8b); one views-only DXF holding every view; removing the drawing-wide
  View quality.
- Supersedes: answers E8; settles the 2026-11-30 "View quality preset" overlap (BACKLOG).
- Reopen if: a cutting table needs one file per part of an assembly, or a flat pattern of a sheet-metal part.

## ADR-078: Tangent edges hidden by default (2026-12-02, Daniel)
- Status: Superseded by ADR-084 the same day (tangent edges are shown by default; Daniel confirmed again 2026-12-07,
  ADR-098). Kept as history. Old code note: `sheet2d.engines.DEFAULT_DISPLAY` tangent 'hidden'; XQ and the mesh engine take it when no
  tangent setting is given; True or a per-view setting still shows them.
- Context: Daniel compared every display mode on the FH-200 fuel hanger (Dec 1 renders, SparkCAD project) and ticked
  "Exact: tangents hidden" as the look he wants.
- Decision: A new view's tangent edges are hidden. Visible and dashed stay as per-view choices (ADR-074). This now
  matches handbuilt-cad DRAWING-RULES 16.
- Rejected: visible by default (ADR-040's default).
- Supersedes: the tangent default in ADR-040 ("drawn, in every view") and in ADR-074.
- Reopen if: none.

## ADR-079: The vault is built into the IAP SparkCAD module (2026-12-02, Daniel, K5, N3a, N1a)
- Status: Accepted
- Context: The vault was planned as a hard fork of EasyPDM (ADR-063, EasyPDM V-019). Daniel wants the part users reach
  from the Internal Apps Platform dashboard to live in the SparkCAD module he started, next to SparkPDM.
- Decision:
  - The vault (storage, part-number counter, states, check-out and check-in, approvals, PDF stamp, history) is built in
    the IAP SparkCAD module, reusing SparkPDM's workflow. EasyPDM and its SPEC V1 to V8 are reference designs only.
  - It runs on the IAP staging server (the clone's deploy steps), then production (K5).
  - The SR Drawing add-in stays in this repo, installed on each PC, and Save to vault posts to SparkCAD.
  - Two working repos (N1a): this repo for the add-in, engine and editor; the IAP repo for SparkCAD (`dev` is its trunk; work lands through its integration branch
    `feat/claude/sparkcad`, ADR-113 note).
    Until Daniel has push access to the IAP repo, that work is committed on a local branch in a separate git worktree
    of the work PC clone, cut from origin/dev, never pushed; pushed and PR'd into dev when access arrives.
- Rejected: the EasyPDM fork as the vault (ADR-063); a separate server for the vault.
- Supersedes: ADR-063. The vault client (`srdp_lifecycle/vault_client.py`) is re-pointed when SparkCAD has its API.
- Reopen if: none.

## ADR-080: Test set and render log for every engine change (2026-12-02, Daniel)
- Status: Accepted
- Context: Daniel judges drawings by eye and wants proof, not claims, on large real models, with every method written
  down so mistakes are caught and not repeated.
- Decision: Every engine or editor change is tested on three models from the SparkleBots hub: one part, one small
  assembly (FH-200 fuel hanger) and one large assembly of 3 or more sheets (the AOI enclosure, Daniel's pick). Each run
  shows every display mode side by side, and checks BOM links to every component, balloons, note flags (leader on the right thing, number
  matching a note on the same sheet, ADR-098), the rev table and rev marks, and the title block fields. Each run is written into `docs/RENDER-LOG.md` (model,
  engine path, every setting, code version, machine, time, result, defects).
- Rejected: one small test model; renders without a written record.
- Supersedes: none.
- Reopen if: none.

## ADR-081: Revision marks are placed automatically and stay editable (2026-12-02, Daniel, M1a)
- Status: Superseded by ADR-098 (2026-12-07): the rev log is never filled from the vault's history, and rev markers
  are placed by the engineer with the rev-marker tool that New Rev turns on. Kept as history.
- Context: Daniel wants the rev log filled and revision marks on changed items. The rev table exists; marks do not.
- Decision: At a new rev the engine compares the model with the last released rev (each part's fingerprint and the
  BOM rows) and puts a rev triangle with the new letter next to each changed part's balloon or BOM row. The engineer
  can move, add or delete marks in the editor. The rev table row comes from the vault's history.
- Rejected: the engineer places every mark by hand (M1b).
- Supersedes: none.
- Reopen if: none.

## ADR-082: Initials come from the user's IAP login; the vault stamps them at release (2026-12-02, Daniel, M2a)
- Status: Accepted. Needs the SparkCAD module (ADR-079); until then `sheet2d.settings` initials stay as they are.
- Context: Title block DRAWN / CHECKED / APPROVED initials come from a local file or an environment variable on each PC.
- Decision: Users sign in to SparkCAD with their IAP account. The vault stamps the initials from the IAP profile of the
  person who made, checked and approved the change when it stamps the PDF at release (with ID, rev and date, J1).
- Rejected: keep the local initials file until Phase 4 (M2b).
- Supersedes: the local initials file as the source of record (kept only as an offline fallback until SparkCAD runs).
- Reopen if: the IAP profile has no initials field.

## ADR-083: SR Drawing draws exact lines from the STEP; the mesh view path is deleted (2026-12-02, J4, ADR-072)
- Status: Accepted. Code: `generate_sheet.build_drawing` calls `sheet2d.viewsheet.build_step_sheet`;
  `drawing_job.ORDER` is prepare, list, capture; the build cache is in `vieweng/xq.py` (`BUILD_TAG`, `BUILD_DISK_KEEP`).
- Context: ADR-072 had the button draw its views from a Fusion mesh read (3 second chunks), while the editor, the tests
  and the renders Daniel approved (Exact: tangents hidden, ADR-078) use the XQ engine on a STEP. That was two view
  paths for one result, and the mesh path gave the mesh look and missing lines Daniel marked. J4 already chose XQ for
  every view, and the button already wrote the STEP for Save to vault.
- Decision: One path. The button writes the hidden STEP (capture step); the background process draws front, top,
  right and trimetric from it with XQ at the drawing's quality (Exact Lines, or Quick Look when the setting says so).
  The Fusion mesh read is deleted (`fusion_read.mesh_step`, the mesh phase, `build_view_sheet`, `load_fusion_dump`,
  `reproject_sharper`, `dev/fusion_sheet.py`, `dev/step_mesh.py`, `dev/sheet_demo.py`). A missing or cut-short STEP
  gives empty view frames and the drawing is still made, with the problem listed. XQ keeps each STEP's triangles and
  sampled edges (the build) in memory and on disk by fingerprint, so a second click on the same model skips meshing
  and edge sampling. The disk keeps the 3 most recently used builds (one AOI build is about 470 MB).
- Rejected: keeping the mesh read as a fast preview (two looks for one drawing; Quick Look is the preview); a cache
  with no size cap.
- Supersedes: ADR-072's "the Fusion mesh read for the views" and "the views do not use the STEP"; the rest of ADR-072
  stands.
- Reopen if: the STEP export alone breaks the 2 minute limit (ADR-051) on a real model.

## ADR-084: Tangent edges shown by default; every view option stays editable after placing (2026-12-02, Daniel)
- Status: Accepted; its tangent-edge setting is superseded by ADR-164 (always drawn, always dashed). Code: `sheet2d.engines.DEFAULT_DISPLAY` tangent 'visible'; XQ takes it when no setting is given.
- Context: ADR-078 hid tangent edges by default after Daniel ticked "Exact: tangents hidden" on the FH-200 renders.
  His Dec 2 note sets the rule for the default instead: "Default tangent lines are shown. User can pick a different
  style for tangent lines per view when placing on drawing sheet. Any options that are available before placing a
  drawing view must also be editable on any placed drawing view."
- Decision: New views show tangent edges as thin solid lines. Hidden and dashed stay per-view choices (ADR-074),
  offered when a view is placed. Every option a view offers before it is placed (display mode, quality, tangent
  edges, scale, label, projection link) is also editable on a placed view, as in SOLIDWORKS' Drawing View
  PropertyManager.
- Rejected: hidden by default (ADR-078).
- Supersedes: ADR-078. handbuilt-cad DRAWING-RULES 16 drops tangent edges in orthographic views; this repo is
  stricter by Daniel's word and DECISIONS wins here.
- Reopen if: none.

## ADR-085: First generation makes the whole assembly package, exploded install steps included (2026-12-02, Daniel, N6)
- Status: Accepted. The first generation adds an exploded view by itself since ADR-201; the numbered install steps are not built.
  Spec below; the engine work is in BACKLOG.
- Context: Daniel: the handbuilt-cad drawing engine's output as a whole (its rules and packages such as
  CPDM-ENC-100-F1, ST185-FB-100L, CPDM-JIG-100) is about 95% of the final product he wants. In handbuilt-cad the install steps (which parts move, how far, the step titles) were written by hand, by the
  agent, in each job spec (`asm.exploded_shapes`, `add_stage_sheets`); the engine only draws them. Daniel (N6): use that
  approach, but SR Drawing must find a likely assembly order itself and offer the whole package when the drawing is made,
  everything editable after.
- Decision: At drawing creation the engineer can tick "Exploded install steps" (on by default for assemblies). The engine
  then builds, with no AI needed, in this order:
  1. Sheet 1: an assembled trimetric (or isometric) view, plus the BOM (split onto sheet 2 when it runs out of room),
     plus front, top and right views in third angle when they fit there at a readable sheet scale; else they go on
     sheet 2. Sheet 1 balloons only the primary (large, outside) parts; no balloon-every-item.
  2. An assembly plan found from the STEP: a base part (the largest one most others touch), a contact graph, and a
     removal direction per part (the first of the six axis directions, or a screw's own axis, that slides it out without
     hitting anything). Installing is the reverse of taking apart. A finished sub-assembly is one unit (ADR-034).
     Screws, washers and nuts install in the step of the part they hold. Fusion joint axes, when the add-in can read
     them, override the guessed directions.
  3. Install steps, as few as possible so that every BOM item is ballooned at least once and shows where it goes:
     parts not yet installed are hidden, new parts are pulled out along their removal direction with dotted trail
     lines back to their place, up to 4 steps per sheet (2 x 2, as handbuilt-cad), each at a readable scale, in
     assembly order, with a step title and a one-line note made from the plan ("Install 4 x M3 x 8 into the standoffs").
  4. Balloons only on visible parts, leader tip on that part's own visible line (handbuilt-cad DRAWING-RULES 24). A
     small part (screw, washer, nut, o-ring, gasket) gets one balloon per sheet, mostly on the exploded steps.
  5. A section or detail view where a fit is hidden inside (an o-ring groove, a press fit), cut through that feature.
- The plan is saved in the drawing file as data (steps, parts, directions, distances, titles, notes). The engineer can
  edit it in the editor (move a part to another step, change a direction or distance, retitle, delete or add a step),
  move views between sheets, and regenerate one step. An engineer's Claude can edit the same plan through a repo skill
  and regenerate it; the result is the same every time for the same plan, so it is repeatable and goes to the vault
  like any other drawing.
- Rejected: steps written by hand only (slow, the handbuilt-cad way); an AI-only step finder (not repeatable, not
  available to every user offline); one exploded view for the whole assembly (hidden parts get no balloon).
- Supersedes: the drawing-engine rule "Never add a detail view on its own; only suggest one" for the first generation
  (the engineer can still delete it). ADR-062's single explode stays the editor's manual tool.
- Reopen if: the plan finder gets the order wrong on more than a few parts of AOI or RTR V2.

## ADR-086: Every part we make gets its own drawing (2026-12-02, Daniel, N7)
- Status: Accepted.
- Context: Daniel's N6 note: in-house parts "will also have a pdf drawing and step file saved in the vault, with
  additional paired files linked as needed: nc files (for cnc parts), dxf (for laser cut, cnc router, or plasma table
  cut parts), gcode/sliced file for 3d printed parts". K2 (Dec 1) and handbuilt-cad DRAWING-RULES 40 said assembly
  drawings only. This repo's SPEC already said "Every assembly and machined part gets a drawing".
- Decision: Every made part (machined, cut, printed, modified bought part) gets a part drawing: views, dimensions,
  hole and thread callouts, title block, rev table; plus its STEP and maker files, all under one part number and rev
  (J5). Bought (off-the-shelf) parts get no drawing (J7).
- Rejected: assembly drawings only (K2, handbuilt-cad rule 40, which stays as written for Daniel's personal models).
- Supersedes: K2 for SparkCAD.
- Reopen if: none.

## ADR-087: Which machine file each made part gets (2026-12-02, Daniel)
- Status: Accepted.
- Context: Daniel shared his 2026-11-18 file-types email to Max (project files
  `reference/2026-11-18-file-types-email.md`). He said it is out of date in places; use it only for the machine file
  types of made parts (CNC, laser, plasma, 3D print). He added: "Step files are better than stl".
- Decision: a made part's package (ADR-086, J5) holds the file its machine takes, under the part's number and rev:
  - 3D printed (Bambu Lab H2S, HP 4200): STEP plus the sliced file / gcode. No STL unless a machine requires it.
  - CO2 laser (LightBurn), fiber laser deck, fiber engraver: DXF.
  - Router: `.nc` / `.gcode`.
  - Tube fiber laser: STEP.
  - The engineer's cut type pick (G9a) decides which machine file is packaged.
- Rejected: STL as the default print file (Daniel: STEP is better). Everything else in the email (Daniel: outdated).
- Reopen if: the shop adds a machine.

## ADR-088: BOM columns and who gets a MFR P/N (2026-12-02, Daniel, N4)
- Status: Accepted.
- Context: Daniel's Dec 2 feature list names the BOM columns ITEM / QTY / PN / DESC / MFR P/N / MATERIAL-FINISH. N4:
  only off-the-shelf / purchased items (motors, gearboxes, McMaster and other non-SR hardware, drives) get a MFR P/N,
  from the part's Fusion properties, typed by the engineer if missing. In-house parts, assemblies and cables: blank.
  SR Fastener parts: universal part number (contains the size), description and finish fixed by the add-in, no exact
  MFR P/N; the engineer may type one in the drawing cell.
- Checked: Fusion's component properties hold only Part Number, Part Name and Description (live, 2026-12-02,
  `Component.propertyGroups` has one group, General). There is no MFR field to read.
- Decision: six columns ITEM, QTY, PART NUMBER, DESCRIPTION, MFR P/N, MATERIAL / FINISH (`sheet2d.canvas.BOM_HEADS`).
  Filled by `srdp_lifecycle.part_numbers.bom_cells`:
  - bought part (classify): its Fusion part number goes in MFR P/N; PART NUMBER stays blank (J7, never in the vault);
  - SR Fastener part (its `srfastener` attributes): the add-in's part number, no MFR P/N, the add-in's finish name
    (it already says the material, e.g. `18-8 Stainless Steel`);
  - made and customer parts: their own number (blank until numbered), no MFR P/N.
  Every cell stays editable (`edit_bom_row` field `mfr`); a CSV reads `MFR P/N` and `MATERIAL / FINISH`.
  A width list saved before the new column is ignored.
- Rejected: a separate MFR field in Fusion (none exists); repeating the Fusion material before the fastener finish.
- Reopen if: Fusion adds a manufacturer property, or the edited-cell asterisk and relink (K1) lands.
- Amended by ADR-134 (2026-12-12): "Every cell stays editable" is replaced; only MFR P/N can be typed, with the
  edited mark and Reset to linked; the CSV loader is deleted.
- Amended by ADR-201 (2026-12-22): hardware named by type, size and material fills PART NUMBER, DESCRIPTION and MATERIAL / FINISH
  from its name.

## ADR-089: BOM continues on added sheets; balloons only on parts that show (2026-12-02, Daniel, ADR-085 follow-up)
- Status: Accepted.
- Context: on AOI only 53 of 166 BOM rows fit on sheet 1, the table grew up over the front view, and 164 balloons
  crowded the sheet. ADR-085 asks for balloons only on visible parts with the leader tip on the part.
- Decision:
  - The first generation places the sheet-1 BOM bottom left and stops it below the lowest view frame over it
    (`commands._room_below_views`, 4 mm gap). Rows that do not fit go onto added sheets (`continue_sheets`), each with
    up to two full-height columns headed "BILL OF MATERIALS (CONT.)"; a column that shares width with the title and
    tolerance blocks stops above them. Every row is drawn once; no row is dropped.
  - Which parts show in the trimetric view comes from a flat-colour ID picture, one colour per solid, drawn from the
    same camera as the shaded picture (`vieweng.owners.visible_parts`). A part with fewer than 12 of 1400 px showing
    gets no balloon; each leader tip is a pixel well inside its own colour. On any failure the old placement is kept.
  - Balloons grow to fit 3-digit numbers (`canvas.balloon_radius`) and the layout keeps that size clear of other
    balloons and sheet items.
- Rejected: shrinking the BOM font to fit one sheet (unreadable at 166 rows); ray-casting each part's centre (misses
  parts whose centre is covered); counting hidden parts from the hidden-line pass (lines, not areas).
- Known limits: leaders can still cross; the tip sits inside the part's visible face, not on its line; rows are tied
  to STEP solids by component name; internal parts get no balloon until the exploded install steps (ADR-085) exist.
- Reopen if: the exploded steps land (balloon internal parts there), or a model's STEP names differ from Fusion's.

## ADR-090: Fusion file names carry the part number and description, never a revision (2026-12-02, Daniel)
- Status: Accepted.
- Context: Daniel: the Fusion models are the working copies everything is made from, and we cannot control them, so
  their names must follow our rules before any drawing or STEP goes to the vault. FH-200's parts are named like
  `FH-201_Flange_revA` with Fusion's Part Number and Description fields blank, so the BOM showed the whole name as the
  description and no part number. "Any file name that contains a revision or something similar should get flagged."
- Decision:
  - Name = `<part number> <description>`. The space comes from Daniel's 2026-11-19 rule (RESEARCH.md, "Model and
    drawing share one filename, `<part number> <part description>`"); `_` and `;` are read too. The number is a vault
    number (PRT/SUB/ASY/CBL/WIR-####) or a legacy prefix such as `FH-201` (accepted, with a warning).
  - Descriptions read generic to specific, military style (`BRACKET, MOUNTING, MOTOR`). Advice only: a multi-word
    description without commas gets a warning.
  - Where Fusion's Part Number or Description is blank, SR Drawing takes them from the name
    (`part_numbers.with_name_fields`); a number read from our own name counts as made, not bought.
  - Drawing checks (`preflight.check`, each problem now `block` or `warn`) flag a made part whose name has no number,
    no description, or a number that differs from its Part Number, and any name (fasteners excepted) with a
    revision, version, copy word or date (`revA`, `_rB`, `-R1`, `_v2`, `final`, `copy`, `2026-11-30`). Fusion's own
    ` v3` on the end of a design name is not counted. The vault owns the rev.
  - The drawing is still made (DRAFT) so the engineer sees it; Save to vault refuses while any blocking name problem
    remains (`flow.handover_record`) and names the fix ("rename it in Fusion to ...").
- Rejected: refusing to make the drawing at all (the engineer needs to see what is wrong); ignoring the rev in the
  name and only warning on a mismatch with the vault (Daniel: flag it); `;` as the main separator (the 11-19 rule
  already names a space, and the coordinator's "semicolon" may be dictation; `;` is still read).
- Found while testing: FH-200's `COMPOUND` BOM row is a real solid named `COMPOUND` in the model (70 x 47 x 15 mm,
  about 4.8 cm3); the new check flags it for a proper name.
- Reopen if: the vault defines another number format, or Fusion names cannot hold the description Daniel wants.

## ADR-091: How the assembly-plan finder works (ADR-085 step 2) (2026-12-02, Claude Code, clear-winner call)
- Status: Superseded by ADR-108 (2026-12-08): IAP's `explode-plan.ts` is the one planner. `vieweng/asmplan.py` was
  deleted with ADR-123 (2026-12-12, Phase 3).
- Context: ADR-085 asks for an install order found from the STEP with no AI, the same every time, editable after.
- Decision:
  - Depth maps: every solid's surface is sampled about one grid cell apart (edges too, so thin triangles count) and
    projected along a set of directions; per cell and solid the nearest and farthest depth are kept. The cell grows
    on a big assembly to stay under 2 million samples.
  - Directions: X, Y, Z and up to 12 slanted ones (parts' large flat face normals, most shared first), plus each
    screw's own axis for the parts it holds; each tried both ways.
  - Base: the biggest part by volume (most contacts on a near tie). Contacts: depths meet in two or more cells.
  - Hardware (name rule, now reading `_` as a space) comes out first along its exact axis (a screw toward its
    head) and is never tested: it overlaps its tapped hole. It installs in the step of the part it holds.
  - Rounds: a part is free when under 3 % of its inner cells have other material ahead; parts that come straight
    off (away from the base) go first. When nothing is free, the least blocked tenth is taken and each is flagged
    "placed by guess" for the engineer.
  - Install = removal reversed, then every part must touch something already in place (a floating part waits), then
    steps whose parts do not touch each other are joined. Titles and notes come from the names.
- Results (cloud, no GPU): FH-200 3.4 s, 2 steps, 2 guesses; ST185 fusebox (815 solids) 52 s, 30 steps, 137 guesses
  (mostly wires and crimp terminals); AOI (1086 solids) 68 s, 22 steps, 43 guesses. Plans in project files
  `research/asmplan/`.
- Rejected: an AI step finder (ADR-085); axis-only directions (FH-200 mates on slanted faces: every part guessed);
  testing screws for blocking (they always overlap their holes); one guessed part per round (700 steps on the fusebox).
- Reopen if: the order is wrong on more than a few parts of AOI or RTR V2 once drawn (ADR-085), or Fusion joints and
  the grounded component become readable (they override the guess).

## ADR-092: Part type picked in Save to vault; SR Drawing sets up its own Python per user (2026-12-04, Daniel, G9a, G8a)
- Status: Accepted. Code: `srdp_lifecycle/package.py` (`PART_TYPE_LABELS`), the editor's `set_part_type`,
  `SRDrawing/runtime_python.py`, `runtime-requirements.txt`, `sheet_job.find_python`, `srdp_lifecycle/stepcopy.py`.
- Context: G9 (BACKLOG 2026-12-01): no part type was ever picked, so Save to vault's ticks (ADR-056) and the
  views-only DXF default (ADR-077) only knew assembly or other. G8 (ADR-077 Open): the AP242 copy (ADR-076) needs a
  Python with OCP, and Fusion's own Python has none. Daniel, 2026-12-04: G9a, G8a, and G8a "must work for every user
  who uses it, on their computers", not only on a PC that has a handbuilt-cad clone. Found while building it: the
  sheet build itself needs OCP and VTK too (exact lines from the STEP, ADR-083), so on a PC with only Fusion's Python
  the views could not be drawn at all.
- Decision:
  - G9a: Save to vault has a **Part type** list: Plate, Laser cut, Plasma cut, Router cut, Machined, 3D printed,
    Cable, Assembly, Other. It sets the ticked outputs (ADR-056 defaults; Cable ticks the PDF only) and what the DXF
    holds (views only at 1:1 for plate, laser, plasma and router; the full sheet for the rest, ADR-077). Before a
    pick the type follows the item's kind: ASY / SUB assembly, CBL cable, else other. The pick is one undo step and
    is kept in the drawing file (`document.properties.part_type`, docs/engine/srdrawing-schema.md).
  - G8a: SR Drawing sets up its own Python for each Windows user the first time it is needed, with no admin rights
    and no setting to make: `%LOCALAPPDATA%\SRDrawing\python`, uv (pinned version, checked by sha256) downloads a
    pinned CPython and installs the pinned, hash-checked packages of `runtime-requirements.txt` (cadquery-ocp, VTK,
    numpy). `ready.json` is written last, after an import check; a pin change sets up a new environment. The sheet
    build, the editor and the AP242 copy then run in it.
  - First click on a PC: Fusion says the setup is running (a few minutes, once); the setup runs in the background
    with Fusion's own Python, then builds the sheet and opens the editor. If it fails, the editor still opens with
    empty view frames and the reason under Drawing checks; the next click tries again.
  - While it is not ready, Save to vault starts it (once), sends the AP214 STEP only and says why.
  - `SRDRAWING_PYTHON` stays the one setting name, as an optional override (a python.exe with OCP and VTK); nothing
    is set up when it is set. No environment variable is set on any PC.
- Rejected: pointing `SRDRAWING_PYTHON` at a handbuilt-cad venv on each PC (only Daniel's PC has one); a venv made
  from Fusion's Python (its folder changes with every Fusion update, and it is 3.14); packages installed into
  Fusion's own Python; an installer the engineer runs by hand; unpinned or unhashed packages.
- Supersedes: answers G8 (ADR-077 Open) and G9 (BACKLOG 2026-12-01); the Python order in docs/engine/usage.md.
- Reopen if: a work PC cannot reach github.com or pypi.org (then a shared offline copy of the pinned files is
  needed), or the shop adds a part type.

## ADR-093: Fusion's own drawing is a test answer key only (2026-12-06, Daniel, Q1a)
- Status: Accepted
- Context: Fusion Desktop's automatic drawing was timed against ours on FH-200 (project render log, 2026-12-06).
  Fusion took 89 to 105 s to create and open the drawing; ours makes the whole package in 13.5 to 20 s. Its PDF draws
  round holes and the hose clamp band cleanly, where ours still shows octagon holes and a solid black band. Its view
  curves cannot be lifted into our engine: no hidden or visible flag, splines give only end points and ellipses no
  shape (about 20% of the curves), as spike A also found (docs/RESEARCH.md). Cloud Fusion cannot make drawings.
- Decision: a Fusion drawing PDF of a test model may be used as the answer key when checking our views (outlines,
  holes, edges). It is made by hand or by a test script outside this repo's add-in, and never becomes a step of the
  SR Drawing button, the editor or the server job. ADR-072 and rule 01 stand.
- Rejected: hybrid (Fusion makes the views, we import its DXF or curves): slow, needs Fusion open, and the curve read
  loses shapes; none (no comparison at all): loses a free, trusted reference for line accuracy.
- Supersedes: none.
- Reopen if: Fusion's API gains section/detail creation and typed, flagged view curves.

## ADR-094: The IAP server may call Claude for drawing help, locked down, staging first (2026-12-06, Daniel, P19a)
- Status: Accepted
- Context: Dan wants Claude in the drawing process: a server job makes most of each drawing, then chat edits for what
  the editor cannot do yet (project REQ 2026-12-06). The IAP already runs Claude for Electrical Inventory quotes in
  locked containers on the IAP server, with a company key set by a Platform Admin and drafts a person promotes.
- Decision: the SparkCAD drawing job and the editor's chat edits may call Claude from the IAP server, using that same
  locked setup (company key in the app, egress gateway, no direct client calls, a person accepts every change). Chat
  edits go through a fixed list of edit commands and the drawing rules checker. Staging first; production only after
  staging testing is finished (P5a). The key is its own admin setting for SparkCAD, swappable without code changes.
  - Until the company has an Anthropic API account, the key is Daniel's own Console API key, on staging only.
  - Release gate (Daniel, 2026-12-06): no drawing-AI release to main or production while the key is Daniel's
    personal one; it is removed from the setting (and revoked in his Console) and replaced by a company key first.
- Rejected: calls from the engineer's PC or browser with a personal key; free-form edits outside the command list.
- Supersedes: none (answers P19).
- Reopen if: the company changes its AI or data policy, or the Electrical Inventory setup changes.

## ADR-095: Round edges print round; the clamp band check against Fusion (2026-12-06, Claude Code, clear-winner call)
- Status: Accepted
- Context: holes printed as 10- to 12-sided shapes (RENDER-LOG 2026-12-01 "octagon holes"). The engine already
  hands exact circles, arcs and ellipses to the sheet (ADR-083); the sheet drew a circle with `r * 4` straight pieces
  (at least 12), so a 19 mm hole at 1:3 became a 12-sided shape. Checked against Fusion's FH-200 PDF (ADR-093).
- Decision: the sheet draws circles, arcs and ellipses with as many straight pieces as it takes to stay within
  0.005 mm of the true curve on paper (`sheet2d.engines.curves.segments_for`, `CHORD_TOL_MM`). The editor's picture
  and the PDF both come from these pieces; the DXF keeps true circles and arcs.
- Correction to ADR-093's context: at 600 dpi, Fusion's own PDF also prints the FH-200 hose clamp band's packed
  facet edges as a black patch, so the band is not a defect of our engine alone. A packed-lines-print-thin rule was
  tried and left out: at that density thin lines still merge, so it changed little.
- Rejected: a fixed piece count per curve (too coarse for big holes, wasted on tiny ones).
- Supersedes: none.
- Reopen if: PDFs grow too large from curve pieces, or the PDF writer gains true arc output.

## ADR-096: Drawings come from solid bodies; mesh-made bodies draw as outlines, modeled threads as the symbol (2026-12-06, Daniel, Q4a)
- Status: Accepted
- Context: the FH-200 hose clamp band printed as a black patch (ours and Fusion's, ADR-095) and FH-201's two M6
  tapped holes printed as black dots. Checked in the STEP: the clamp is a body of 814 flat facets (a mesh turned
  into a solid, as bought); FH-201's holes have modeled helical thread faces. F3D to STEP keeps exact solids
  (planes, cylinders, cones, B-splines); it does not make meshes. Daniel: drawings are made from parametric solid or
  surface bodies (mostly F3D); a mesh body most likely started as a solid.
- Decision:
  - Drawings are made from solid or surface bodies only. A body of many flat facets (at least 40 faces, 90% flat,
    a quarter of its edges between nearly level facets) is drawn as its outline: its sharp edges (facets meeting
    at 30 degrees or more) always, and a smooth facet seam only where it is the silhouette in that view. The drawing
    check names each such body and asks for a solid (`sheet2d.model._faceted_warnings`).
  - A modeled thread (free-form faces with helix edges) draws as the standard thread symbol (ASME Y14.6
    simplified, the SOLIDWORKS cosmetic thread look): the helix edges are left out; a thin line (`thr` style,
    0.18 mm, DXF layer THREAD) marks the other thread diameter: a 3/4 circle in the end view, a full circle at the
    open end in a slanted view, two lines along the thread in a side view. Inside a tapped hole the side lines are
    hidden like any edge. No end circle where the model already has a round edge of that size (a chamfer to the
    thread diameter).
  - Shading stays a per-view display mode (ADR-074 "shaded with edges"); no per-body shading.
- Rejected: hiding the facets by drawing packed lines thin (ADR-095, still black); shading only the mesh body
  (a new view feature; the outline already reads clearly, Daniel's idea kept as a fallback).
- Supersedes: the packed-edges BACKLOG line of 2026-12-06.
- Reopen if: a needed part only exists as a mesh, or an O-ring-style segmented tube (many tangent pieces) still
  prints dark.

## ADR-097: Title block signs DRAWN and APPROVED BY, carries the company logo, and uses the company's saved formats (2026-12-06, Daniel, Q5a)
- Status: Accepted
- Context: sheet 1's title block had one initials box (DRAWN), a DATE box, no approval box and no logo place; a
  logo could only float in the sheet corner. Daniel (Q5a, then "only drawn and approved by"): add the Spark logo and
  DRAWN and APPROVED BY boxes, no CHECKED box. He also asked for saved templates that always get used.
- Decision:
  - Sheet 1 bottom row: SCALE, UNITS, SIZE, SHEET, DRAWN, APPROVED BY. Each sign-off box shows initials then the
    date (since ADR-209 the drawn date has its own DATE box again). DRAWN comes from Rev A's BY and date; APPROVED BY is stamped by the vault from the approver's IAP login at
    release (ADR-082) and stays blank on drafts. The DATE box leaves the default format (the field stays for formats
    that want it). The projection box's label is PROJECTION, so "3RD ANGLE" prints once.
  - The company row starts with a logo box (52 mm on size B). A logo set without a position fits that box, keeps
    its own shape and is centred.
  - A drawing uses, in order: its own saved format, the company's saved format for that size, the built-in one.
    The company formats are `<size>.json` and `<size>-continuation.json` in one folder per PC
    (`~/.sr-drawing/formats`, or `SR_DRAWING_FORMATS`) until the SparkCAD vault serves them as controlled,
    revisioned files (J5, N3a). The logo lives only in those format files, never in this public repo.
- Rejected: a CHECKED box (Daniel); a logo in the sheet corner (crowds views and the rev table); committing the logo.
- Supersedes: the DATE box and the floating-logo default of the format editor.
- Reopen if: the vault serves formats (switch the folder for the vault copy), or a customer format needs CHECKED.

## ADR-098: Corrections from Daniel: New Rev starts the rev-log row and the rev-marker tool; note flags point at things on their own sheet; tangent edges shown (2026-12-07, Daniel)
- Status: Accepted. New Rev and the rev-marker tool are built (ADR-148, 2026-12-15). Notes per sheet: ADR-180 (2026-12-22).
- Context: the SparkCAD system map, ADR-080 and ADR-081 said the rev table is filled from the vault's history, that
  note flags "point to the right note" and name another sheet, and (from ADR-078) that tangent edges are hidden by
  default. Daniel, 2026-12-07: "Rev log in drawing is NEVER filled from the vault history. ... Note flags never POINT
  TO notes. They point to THINGS in the drawing ... The numbered flag corresponds to one note in the note section on
  that SAME drawing sheet. ... Default tangent edges are always SHOWN."
- Decision:
  - Rev log. The engineer starts a change in SparkCAD, opens the drawing and clicks **New Rev** (an editor action,
    named by Daniel). New Rev adds a rev-log row whose rev letter (ADR-011), date and initials (the signed-in IAP
    user, ADR-082) fill automatically, and turns on the rev-marker tool. The engineer places as many rev markers
    (triangle with the rev letter, filled automatically) as the change needs; they can be moved or deleted. The row's
    description cell is free text, editable any number of times.
  - Vault history. SparkCAD's history holds only the comments users type on vault actions (submit, approve, reject
    and so on). It is never copied into the drawing's rev log.
  - Note flags. A note flag is a numbered flag with a leader whose tip sits on a thing in a view (a part, edge or
    feature). Its number is one note in the notes block on the same sheet. A flag never points at a note and never
    refers to a note on another sheet. Notes therefore belong to a sheet; `check` warns when a flag's note is not on
    the flag's sheet (to build: notes per sheet).
  - Tangent edges. Shown (thin solid) by default in every view (ADR-084). Every view can set tangent edges to shown,
    hidden or dashed, and its display style to shaded with edges, visible edges only (default), hidden edges visible
    or wireframe (ADR-074). Hiding tangents was only an idea to try for views made from meshes, which are hard to draw
    cleanly; it is not a default.
- Rejected: rev-log rows from the vault's history; rev marks placed by the engine from a model compare (ADR-081);
  note flags that point at a note or at another sheet; tangent edges hidden by default (ADR-078).
- Supersedes: ADR-081; the note-flag wording in ADR-080 ("right note and sheet"). Confirms ADR-084 over ADR-078.
- Reopen if: none.

## ADR-099: Plain text callouts, with or without a leader; every leader snaps to any edge or vertex (2026-12-07, Daniel)
- Status: Accepted. Not built yet: the engine has numbered notes, note flags, balloons and hole callouts, but no free
  text callout, and leader ends are free points (`ax`, `ay`) that do not snap.
- Context: Daniel, 2026-12-07: "Also a plain text call-out or annotation is needed, with or without a leader. Any
  annotation that uses a leader, the leaders must snap to any object edge or vertex in the drawing."
- Decision:
  - A text callout is plain text the engineer types and places anywhere on the sheet, with no leader or with one or
    more leaders. It is an editor action, editable and movable like every other annotation.
  - Every annotation with a leader (text callout, note flag, item balloon, hole callout and any later one) snaps its
    leader tip to any edge or vertex in the drawing while it is placed or dragged, as in SOLIDWORKS. The leader
    stays attached to that edge or vertex when the view moves or is redrawn.
- Rejected: free leader tips that only look attached.
- Supersedes: none. Adds to ADR-098 (note flags) and Daniel's Dec 2 ask that every automatic annotation is editable
  and snappable (BACKLOG 2026-12-02).
- Reopen if: none.

## ADR-100: What each annotation's leader is linked to; rev markers have no leader (2026-12-07, Daniel)
- Status: Accepted. Partly built: a balloon stores a BOM key and shows that row's item number, and a note flag stores
  a note key. A balloon placed on a part (ADR-131, 2026-12-12) takes the part's row and its tip follows the part;
  dragging a tip onto another part to re-link it is not built (ADR-099). Rev markers are not built.
- Context: Daniel, 2026-12-07: "leaders for item number balloons should be linked to the BOM item number of whatever
  it's snapped to. so the number in the balloon changes if it's dragged from one part to another. Note flags should
  stay linked to the same note they were originally linked to, regardless of which object they are snapped to. rev
  markers get no leaders."
- Decision:
  - Item balloon: its number comes from what its leader tip is snapped to. Drag the tip from one part to another
    and the balloon takes the new part's BOM row key, so its number changes to that row's item number. A renumbered
    BOM changes the number too.
  - Note flag: it keeps the note it was first linked to, whatever its leader tip is snapped to or dragged onto. Only
    an explicit "link to note" edit changes it. The note stays on the flag's sheet (ADR-098).
  - Rev marker: a triangle with the rev letter and no leader. It is placed next to the change.
  - Every other leader (text callout, hole callout) snaps per ADR-099 and keeps its own text.
- Rejected: a balloon that keeps its first number after its leader moves to another part; a note flag that changes
  note when moved; leaders on rev markers.
- Supersedes: none. Adds to ADR-098 and ADR-099.
- Reopen if: none.

## ADR-101: One explode planner for drawings and the 3D viewer, picked by a side-by-side test (2026-12-08, Daniel, S4a)
- Status: Accepted. Side-by-side test run 2026-12-08 (render log entry and project files
  `renders/2026-12-08-explode-bakeoff/`). Winner picked by Daniel 2026-12-08 (T2a): the IAP planner; see ADR-108.
- Context: Two planners find how a model comes apart: this repo's `vieweng/asmplan.py` (ADR-091, depth maps, Python,
  for the exploded install sheets of ADR-085) and IAP sparkCAD's `viewer3d/data/explode-plan.ts` (ray casts,
  TypeScript, for the 3D viewer's explode, 2026-12-07). Daniel's explode rules of 2026-12-07 apply to both: screws
  move along their own axis away from the mating face, attached parts stay in line with where they install, o-rings
  come out last, straight off the flange face. Two planners give two different explodes of one model (rule 01: one
  path per result). Found in the merge report of 2026-12-08.
- Decision:
  - Both planners run on the ADR-080 test set (FH-200, AOI, RTR V2). Their explodes are rendered side by side,
    judged against the 2026-12-07 rules and logged in the render log.
  - The winner becomes the only planner. It runs on the IAP server, where every stored STEP already gets its view
    copy, and saves the plan as data beside the model. The viewer's explode and the drawing's install sheets both
    read that one plan; the drawing keeps its own editable copy (ADR-091).
  - The loser is deleted in the same PR that wires the winner, and the ADR and SPEC rows it obsoletes are updated.
    The winner is ported to the other language only if the server cannot run it as it is.
- Rejected: keeping two planners (S4b); using the viewer's planner for both without a test (S4c).
- Supersedes: none. ADR-091's method stands until the test picks a winner.
- Reopen if: neither planner meets the 2026-12-07 rules on the test set.
- Results 2026-12-08 (same view-copy triangles for both, cloud 4 CPU; IAP planner vs asmplan): plan time FH-200
  0.9 s vs 2.4 s, AOI 14.1 s vs 135.7 s, RTR V2 4.2 s vs 29.5 s; stuck or guessed 1/33/0 vs 2/38/9; screws head
  first FH-200 6/6 vs 4/6, AOI 131/153 vs 149/153; parts landing on each other at full explode 0/13/3 vs 0/1,293/19.
  asmplan's moves are install-step clearances, so a full explode barely opens. Its exact-axis screw rule is the
  one thing the IAP planner lacks.

## ADR-102: The IAP sparkCAD vault stays the one vault; EasyPDM's tests and code are reused where they help (2026-12-08, Daniel, S6a)
- Status: Accepted
- Context: ADR-079 (N3a) put the vault in IAP sparkCAD. EasyPDM V-021 (2026-12-04) then said the fork "is not
  reference only" and left open how it joins the IAP (merge plan P1 and P2, docs/RESEARCH.md 2026-12-04). Since then
  the IAP built the workflow, approvals and part types on staging (migrations 0204 to 0207).
- Decision: the IAP sparkCAD vault is the one vault, with one part-number counter (J2a). EasyPDM is not run as a
  second service. Its code is used where it helps: the `EasyPDM.Api.Tests` cases become the checklist for the IAP's
  SQL and unit tests, and pieces are ported to the IAP stack as needed. The fork is archived once nothing more is
  taken from it. This repo's vault client talks only to sparkCAD (ADR-079).
- Rejected: EasyPDM as its own service behind the IAP (S6b); EasyPDM's code moved into the IAP repo as a reference
  folder (S6c).
- Supersedes: answers merge plan P1 (route B) and P2 (docs/RESEARCH.md 2026-12-04). EasyPDM records the same answer
  as V-022, closing V-021's open question.
- Reopen if: none.

## ADR-103: The drawing editor stays a desktop app on each PC; the IAP server runs the same engine only for unattended jobs (2026-12-08, Daniel, S3a)
- Status: Accepted. Not built: the server's engine jobs (IAP's worker). Built since: the version check and pinned
  release (ADR-115), check-out as Open from vault (ADR-112).
- Context: The merge report (2026-12-08) first proposed moving the editor to the IAP server as a sparkCAD page.
  Daniel asked whether a desktop app would be faster and more powerful. Evidence (docs/RESEARCH.md, project render
  log): making views is mostly processor work (STEP read, mesh, edge tracing); the graphics card speeds only the
  hidden-line pictures, about 20% on the AOI view step; editing redraws flat 2D lines, which any window does at once.
  The editor already opens as its own window (ADR-076), runs the engine on the PC and works offline. Claude chat
  edits and the release re-export must run on the server (ADR-094, ADR-082).
- Decision:
  - The drawing editor stays a desktop app on each engineer PC, on the PC's own processor and graphics card, with
    SR Drawing's own Python (ADR-092).
  - The vault links it: check-out sends the `.srdrawing` to the PC editor; check-in stores the new version through
    Save to vault (SPEC steps 6 and 9, vault V7).
  - The IAP server runs a pinned release of the same engine only for jobs nobody sits at: the release re-export
    with rev and initials filled (ADR-082, Q5a), Claude chat edits through the fixed command list (ADR-094), and
    redraws when a model changes. Their results come back to the engineer as a new version to review.
  - One engine, two hosts: the server and every PC run the same engine release. The add-in checks its version
    against the server's before Save to vault and asks for an update (`pull.cmd`) when they differ.
  - How a checked-out drawing reaches the editor (an "Open from vault" action, a file association or another way) is
    a new user-facing control: it needs Daniel's OK by name before it is built (ADR-072, SPEC step 9).
- Rejected: every editing session on the server with a sparkCAD editor page (S3b: slower to build, network-bound,
  shared processor); PC only with no engine on the server (S3c: no Claude chat edits or release re-export there).
- Supersedes: none. Narrows ADR-094's "server drawing job" to the unattended jobs above.
- Reopen if: engineers need to edit drawings from a PC without Fusion and SR Drawing, or the server's processor
  proves faster than the PCs for view making.

## ADR-104: sr-drawing-pack stays its own repo and moves to the Spark-Robotic organization as private at the release gate (2026-12-08, Daniel, S5a)
- Status: Accepted. Not done: the transfer (waits for the release gate).
- Context: The drawing engine is company work kept in a public repo under Daniel's personal GitHub account
  (living-relation; LICENSE holder until hand-over, J1b). The add-in must stay a light clone each PC can load
  (ADR-103), so folding it into the IAP monorepo does not fit. The release gate already holds the API key swap
  (ADR-094).
- Decision: this repo stays its own repo (N1a). At the release gate (before anything SparkCAD goes to production),
  it is transferred from living-relation to the Spark-Robotic GitHub organization and made private, and the
  LICENSE holder is updated. Until then the public-repo rules in AGENTS.md stand (no secrets, machine paths, vendor
  CAD files or the company logo).
- Rejected: staying public under living-relation (S5b); folding the code into the IAP repo (S5c).
- Supersedes: none.
- Reopen if: the transfer would cut cloud agent access that the work still needs; then set up that access first.

## ADR-105: Retire viewer/ and vieweng/glb.py once sparkCAD's 3D viewer covers every use (2026-12-08, Daniel, S8a)
- Status: Accepted and done. Gaps closed in IAP PR #212 (T1a, Chrome-tested on FH-200); `viewer/` and `vieweng/glb.py`
  deleted in this repo's PR #98.
- Context: Two 3D viewers and two GLB makers do the same job. sparkCAD's own viewer (IAP
  `apps/spark_cad/src/features/viewer3d/`) reads STEP in the browser, and the IAP server makes a light GLB view copy of
  big models on upload (`scad_view_convert.py`, P21a). This repo's `viewer/index.html` (ADR-066, ADR-067) opens a GLB
  made by `vieweng/glb.py`, an optional `glb` role in the Save to vault package.
- Check 2026-12-08 (IAP origin/dev 69dc619): sparkCAD has orbit, preset views, display modes and edges, explode by
  install direction, section, measure, part tree hide / show / isolate / focus. It lacks four ADR-067 uses:
  multi-select (Ctrl / Shift / Cmd click, tree rows, touch Multi-select toggle), explode only the selected parts, Move
  mode (drag the selection in the screen plane, Reset positions) and Hide hardware (name rule of
  `sheet2d.meshparts.is_hardware`).
- Decision: add those four to sparkCAD's viewer (IAP PR into dev). Once they are on staging and checked, delete
  `viewer/`, `vieweng/glb.py`, `tests/test_glb_export.py`, the `step-to-glb` automation entry and the `glb` package
  role (`srdp_lifecycle/package.py`, `docs/engine/handover-schema.md`, SPEC step 6) in one PR, per ADR-072 "one
  path per result".
- Rejected: keeping both viewers; deleting now and losing the four ADR-067 uses.
- Supersedes: ADR-066 (this repo's viewer page and GLB export) once the delete lands; ADR-067's uses move to sparkCAD.
- Reopen if: a use of the old viewer turns up that sparkCAD cannot do, such as opening a GLB with no vault.

## ADR-106: Every repo in the SparkCAD system becomes Spark-Robotic owned at release (2026-12-08, Daniel)
- Status: Accepted (rule). Not done: transfers wait for the release gate.
- Context: Daniel, 2026-12-08: "each will have to be spark robotic owned repos when it's time."
- Decision: at the release gate every repo this system ships from is owned by the Spark-Robotic GitHub organization:
  this repo (ADR-104), the IAP (already there) and the EasyPDM fork if any part of it is still kept (V-022 plans to
  archive it). Checked on the release checklist with the API key swap (ADR-094).
- Rejected: leaving any shipping repo under a personal account.
- Supersedes: none; widens ADR-104 to every repo.
- Reopen if: a repo is only a public upstream the system reads from and never ships.

## ADR-107: Save to vault talks to sparkCAD through one new call that takes the hand-over record as is (2026-12-08, Claude, under ADR-102 and ADR-103)
- Status: Accepted (clear-winner pick: it follows ADR-102 and the merge report's plan of one new IAP call; nothing
  user-facing is added).
- Context: `vault_client.HttpVault` still called the EasyPDM fork's routes (`/api/auth/login`, `/api/part-numbers/*`,
  `/api/packages`), which no running vault serves (ADR-102). sparkCAD already has the part-number counter, items,
  check-out / check-in and the file service its page uses.
- Decision:
  - The add-in signs in with the engineer's own platform login (email and password, as the sparkCAD page does) and
    keeps the session only in memory, renewing it while the editor is open. `vault.json` holds the platform address
    and its public API key, never a password.
  - Numbers come from `scad_reserve_numbers` (50 at a time).
  - Save to vault hands the hand-over record, unchanged, to the one new call `scad_addin_save` (IAP migration 0211).
    sparkCAD checks it, opens the item (new item, a change on a released item, or a check-out) and asks only for
    files it does not already hold with the same SHA-256; the add-in checks each file's bytes still match the record,
    sends it through the file service, records it (`scad_file_stored`) and checks the item in ("Saved from SR Drawing").
  - Made children with a package folder beside the parent are saved right after it (sparkCAD names the ones it has no
    item for); a child that fails is named and the parent stays saved.
  - The number lookup (`part_number_info`) and the EasyPDM multipart package are removed (one path per result).
  - Submit, approval, release, stamping and Rev letters stay in sparkCAD. Check-out of a drawing back into the editor
    ("Open from vault", SPEC step 9) is not part of this: it still needs Daniel's OK by name (ADR-103).
- Rejected: an IAP edge function that takes the whole multipart package (a second path for bytes beside the file
  service); keeping EasyPDM's routes (ADR-102).
- Supersedes: the EasyPDM paths of ADR-063's vault client settings (`login_path`, `reserve_path`, `lookup_path`,
  `packages_path`).
- Reopen if: platform logins become single sign-on only (the add-in then needs a device sign-in like Electrical
  Inventory's), or packages exceed what the file service takes.

## ADR-108: The IAP planner is the one explode planner; explodes are saved as orthogonal step lists in an explode file (2026-12-08, Daniel, T2a + T3a)
- Status: Accepted. Daniel answered T2a and T3a on 2026-12-08.
- Context: The ADR-101 side-by-side test (render log 2026-12-08) found that IAP sparkCAD's `viewer3d/data/explode-plan.ts`
  plans AOI in 14 s against asmplan's 136 s, with 13 parts landing on each other against 1,293. asmplan was better
  only at backing every screw out along its exact axis. Daniel's rules of 2026-12-08: explodes and smart explode
  lines are orthogonal step paths, like SolidWorks (BACKLOG 2026-12-08). Every screw's path starts and ends with a
  move along its own axis. Hand edits happen only in the desktop drawing editor (ADR-103); the sparkCAD viewer is
  read-only.
- Decision (T2a):
  - `explode-plan.ts` is the only explode planner. It takes asmplan's rule that a screw backs out along its exact
    axis, and it saves each part's path as a list of steps, not just one end offset.
  - `SRDrawing/vieweng/asmplan.py` and its tests are deleted in the PR that wires the drawing's exploded views to
    the saved steps. ADR-091's method is retired in that same PR, and its SPEC and BACKLOG rows are updated.
- Decision (T3a), built in three phases:
  - Phase 1 (IAP): the planner writes an explode file. It holds each part's orthogonal step list. A screw's first
    and last step run along its own axis, and lines start at the hole or the mating face. The file is checked into
    the vault next to the model. The sparkCAD viewer plays it back read-only, with a slider and auto step lines.
  - Phase 2 (this repo, desktop editor): a 3D explode window with drag locked to one axis, multi-select, a step list
    and undo. Each drag adds one step. The result is saved to the same explode file.
  - Phase 3 (this repo): the drawing's exploded views and smart lines come from the explode file. Hand-drawn sketch
    lines stay in the drawing file.
  - When the model changes, steps for removed parts are flagged for review, and new parts get auto steps. Steps
    that were edited by hand are kept.
  - The target for every phase is Daniel's FH-200 sketch (2026-12-08). Seat and saddle go out one way and their
    screws the other way. The clamp drops down from the saddle, the O-ring goes up and then sideways, and the flange
    goes down with its screws backing out along their axis.
- Rejected: asmplan.py as the planner, ported to the server (T2b); reworking both planners (T2c); auto explodes
  only, with no editor drag (T3b).
- Supersedes: ADR-091's planner. ADR-085's install-step sheets get their steps from the explode file.
- Reopen if: the explode file cannot hold an edited explode that the drawing editor needs.
- 2026-12-12: Phase 3 built first (Daniel W1a), ADR-123: the drawing plans on the engine's own copy with the same
  planner, and keeps its plan in the drawing; asmplan deleted.

## ADR-109: Save to vault's Part type list is sparkCAD's own list, and the pick is set on the item (2026-12-08, Claude, under Q6a and R2a)
- Status: Accepted (clear-winner pick: Q6a makes sparkCAD's part types the recipes of required files, kept as data
  its Engineers edit (R2a); two lists for one thing break ADR-072 "one path per result").
- Context: Save to vault had its own Part type list (ADR-092: Plate, Laser cut, Plasma cut, Router cut, Machined,
  3D printed, Cable, Assembly, Other), while sparkCAD keeps its own (IAP migration 0205: assembly, laser, router,
  tube_laser, print_mjf, print_fff, cable, other) and blocks Submit until the item has a type and every required file
  of it. Items saved from the add-in (ADR-107) came in with no part type.
- Decision:
  - The Part type list in Save to vault is sparkCAD's list (`scad_part_types`), read when the engineer signs in and
    kept in `sparkcad-part-types.json` in the settings folder for offline use; `package.SEED_PART_TYPES` (a copy of
    0205's list) shows only when neither is there. Only active types whose kinds include the item's kind are shown.
  - Ticks and DXF content come from the type's required files: the drawing PDF always; the DXF when it needs one;
    the NC program or G-code slot when it needs one; the parts list for an assembly type; views-only DXF when it
    needs a DXF or an NC program. A type sparkCAD adds later works with no add-in change.
  - Before a pick: the one type made for the kind (ASY / SUB assembly, CBL cable), else `other`.
  - The pick is kept in the drawing (`properties.part_type`) and sent in the hand-over record (`part_type`);
    `scad_addin_save` sets it on the item when it differs (IAP migration 0214) and says so; a type sparkCAD refuses
    leaves the item's type as it was and the save message says why. Older drawings' picks read as sparkCAD keys
    (`plate` and `plasma` as `laser`, `machined` as `other`, `printed` as `print_fff`).
- Rejected: keeping the add-in's own list with a mapping table (two lists to keep in step); setting the type with a
  second call after the save (two history lines, not in the same transaction).
- Supersedes: ADR-092's G9a list and its fixed ticks (ADR-056 defaults by type); ADR-077's CUT_TABLE_TYPES.
- Open: every Spark-modeled type needs an F3D archive (P10a), which the add-in does not send yet (BACKLOG).
- Reopen if: sparkCAD's part types stop being recipes of required files.
- 2026-12-21: read each time the window opens, and a part's type is guessed from the model before a pick (ADR-162).

## ADR-110: SR Drawing writes Fusion's F3D archive with the STEP and sends it with every Save to vault (2026-12-08, Claude, under P10a and Q6a)
- Status: Accepted (clear-winner pick: P10a keeps a read-only F3D archive with every released rev, and sparkCAD's
  required-files checklist (Q6a) asks for it on every Spark-modeled type, so an add-in save without it can never be
  submitted).
- Context: Save to vault sent the STEP, its AP242 copy, bom.json and the drawing files, never the design itself, so
  sparkCAD refused Submit ("Required files missing: F3D archive") until someone added the .f3d by hand.
- Decision: the SR Drawing run's hidden capture step (ADR-072: internal, no button) also writes Fusion's own archive of
  the whole design (`ExportManager.createFusionArchiveExportOptions` on the root component) as `<part number>.f3d` in
  the work folder, right after the STEP, from the same design at the same moment. Save to vault always sends it (role
  `f3d`, `made_from` = the STEP fingerprint, like the other files of that moment). A failed archive export is flagged
  in the editor and never stops the rest; the engineer then adds the .f3d in sparkCAD.
- Rejected: an outputs-checklist tick for the archive (P10a wants it with every version); asking the engineer to
  attach it by hand (the run already holds the design).
- Supersedes: none.
- Limit (checked 2026-12-08 in cloud Fusion 2707): for a design with linked (external) components the archive holds
  only links to them (RTR V2: 94 of 124 occurrences linked; re-importing its .f3d fails with "cannot be created from a
  local file containing external references"). A self-contained .f3z cannot be written by the API (Fusion makes true
  f3z files only in the cloud). Each linked Spark part keeps its own F3D in its own sparkCAD item, so the set is
  complete across items; restoring an assembly from the vault means re-linking those parts. A part or an assembly with
  no links round-trips whole (checked: 1 body + 1 component back).
- Reopen if: archives of big assemblies make the click too slow (then write it only at Save to vault), the file
  service refuses their size, or the API gains a true f3z export (then send that for assemblies with links).

## ADR-111: Explode lines are simplified by default, big assemblies explode in groups, and the auto explode keeps installed order (2026-12-08, Daniel)
- Status: Accepted. Daniel's requests of 2026-12-08 after the first AOI step-line renders ("too many lines makes
  explode unusable"). Built in IAP sparkCAD's viewer first (follow-up PR to IAP #214); the desktop editor (ADR-108
  Phase 2) and the drawing's exploded views (Phase 3) use the same rules.
- Lines:
  - Three line modes: Simple (default), All, Off. Simple draws one line per part, only for the part's own steps
    (no line while it rides with the part it sits on).
  - A screw's line runs through the holes of every part it holds down; a held part moving out along that same line
    draws no line of its own.
  - Lines that lie on top of each other are merged into one; very short lines are dropped.
  - Each part's line can be turned on or off by hand (parts list button, right-click Show/Hide explode line, works
    on a selection or a group). These picks win over the mode and are saved in the explode file.
- Groups:
  - The whole-model view moves each top subassembly as one block with one line. A "Whole model, every part" view
    keeps every part's own path.
  - Each top subassembly is an automatic group that is planned and shown on its own. The engineer can build more
    groups by picking parts in the list or on the model ("Group selected"); a pick highlights in both places.
  - Groups are saved in the explode file (the viewer keeps them per browser until that file exists).
- Installed order (auto explode only; the engineer's own drags are never limited):
  - Parts never pass through other parts.
  - A cover (for example the AOI lid) comes off first and ends past every part it covered, so the stack reads in
    installed order, top to bottom. No order swaps unless there is no other way to show it.
  - Parts never ride on a screw. Goal: the engineer needs as few edits as possible.
- Not done: one line per repeated pattern (for example "x8" on one of eight screws). It clashes with the rule that
  a screw's line runs through the holes it holds; reopen if Daniel wants it.
- Reopen if: Simple still leaves a large assembly too busy to read.

## ADR-112: "Open from vault" in the drawing editor checks a sparkCAD drawing out back into the desktop editor (2026-12-08, Daniel, T4a)
- Status: Accepted. Daniel's answer to T4 (2026-12-08): a) "Open from vault" in the editor's file controls, beside
  Open. This is the S3a hybrid route (ADR-103): the editor stays on each PC, linked to the vault by check-out/in.
- On screen: **Open from vault…** beside Open in the editor header (the editor has no menu bar; this is its file
  area). A small dialog asks for the part number (for example PRT-0017) and, when the vault wants it, the sparkCAD
  email and password. No other button, command or dialog is added (ADR-072).
- Behind it (one platform call, IAP migration 0215 `scad_addin_open`): sparkCAD finds the item, refuses one that is
  hidden, obsolete, never saved from SR Drawing, without a stored `.srdrawing`, or checked out to someone else; a
  released item gets a new change ("Opened in SR Drawing"); an item in work is checked out to the engineer. It
  answers the working files and the newest hand-over record it holds.
- The editor downloads the `.srdrawing` and the STEP it was drawn from into `vault-work/<part number>` in the
  settings folder (an older copy is kept as `.old-<time>`), checks each file's SHA-256 against sparkCAD's list and
  the STEP against the record's fingerprint, and opens the drawing. Views can be redrawn from that STEP with no
  Fusion.
- Save to vault on an opened drawing reuses the stored hand-over record (same fingerprint, children and kind), so
  sparkCAD asks only for the files that changed and checks the item back in. A model change still goes through
  Fusion and the SR Drawing button (SPEC step 8).
- Save to vault now always sends the drawing file (`.srdrawing`, role `drawing_source`), so every saved item can be
  opened again; the outputs checklist no longer lists it.
- Reopen if: engineers need to open a drawing whose STEP sparkCAD lacks, or want a list to pick from instead of
  typing the number.

## ADR-113: This repo uses integration-branch mode (2026-12-08, Daniel, T5a)
- Status: Accepted. Daniel's card answer T5a, 2026-12-08, after more merge conflicts between parallel PRs: "Can we
  do less merges, more commits into a single PR to reduce the number of merge and branches i have to delete?".
  The two modes are workstation-core decision D-2026-12-08-branch-modes.
- Decision: one long-lived integration branch, `feat/claude/drawing-pack` (named like IAP's `feat/claude/sparkcad`),
  holds all work. One batched PR from it into `main` stays open; workers add commits to it instead of opening their
  own branches. It merges when a batch is ready and CI is green, with a merge commit; the branch is never deleted
  and is refreshed from `main` right after each merge. Saved in `repo-profile.json` (`branch_mode`).
- First use: the first worker after this merges creates the branch from `main` and opens the batched PR. A PR
  already open on its own branch when this merges finishes as it is.
- Not chosen: short-lived branches (one PR per change), which kept conflicting when several threads worked at once.
- Reopen if: a batch gets too big to review, or two lines of work need separate releases.

## ADR-114: Small parts are simplified by size; threads draw as the ISO 6410 / ASME Y14.6 symbol, real threads per detail view; detail and section views stay linked (2026-12-09, Daniel, T7a + T8a + T9, under Q4a)
- Status: Accepted (Daniel's IAP handoff addendum T7a and T8a, 2026-12-09; T9 "link now, cut next batch"). Builds on
  ADR-096 (Q4a: drawings from solids, modeled threads as the symbol).
- Context: parts were drawn outline-only by NAME (`name_is_fastener`), so a ball screw or rail named like hardware
  lost its edges and a small unnamed part kept all of its. Modeled threads drew only a thin line (ADR-096); their
  tooth silhouettes still showed in slanted views. Detail views clipped the parent's lines at render time but could
  show lines made for an older parent display; section views stored nothing linked.
- Decision:
  - Size, not name: a part whose largest box side is under `small_part_pct` percent of the model's longest box side
    (default 2, a drawing setting in the editor's Small lines box, 0 = off; `sheet2d.engines.small_part_pct`) draws
    as its outline only, no inner edges (`vieweng.xq._is_small`). Large non-fasteners (ball screws, rails) draw
    normally. The name rule (`sheet2d.meshparts.is_hardware`, hardware_names.json) is kept only for BOM, part numbers
    and the IAP viewer's Hide hardware; `vieweng.xq.name_is_fastener` is left only for the explode planner's hardware
    groups. It never decides how a part is drawn.
  - Thread symbol in normal views: the modeled teeth (helix edges, tooth silhouettes, leftover core seams) are left
    out in every view. Side view: external = thick major + thin minor over the thread length; internal = thick
    minor + thin major; a thick thread-end line where the thread stops against material (probed in the solid, not
    at a screw tip or hole mouth). Hidden parts are dropped, or dashed in "hidden lines visible". End view: thin 3/4
    arc (ADR-096), plus a screw's thick major circle; slanted view: a screw's thick outline lines. Thread size goes
    in the hole callout. Each thread line carries `thread` / `thread_part`; each view keeps its side-view threads'
    2D facts (`threads`: axis ends, radii, measured pitch, internal, ends).
  - "Show real threads" per detail or section view (default off): on, each side-view thread is drawn real where its
    symbol was visible: 60 degree V profile on both sides and crest (thick) and root (thin) lines at the measured
    pitch, slanted half a pitch (ISO coarse pitch if none was measured), inside the view's region only. Pure 2D from
    the parent's lines, no model read; true helix geometry was not needed. A thread whose symbol is hidden stays a
    dashed symbol (a tapped hole needs a section to show real threads).
  - Linked views: a detail view stores its parent view id and circle or profile; a section view stores its parent
    view id and cut line (`place_view kind=section parent cut`). Neither keeps a picture. A detail draws from the
    parent's current lines at every render, so a parent change (model, rev, scale, display, hidden parts, cutoff)
    shows in it once the parent is redrawn. While the parent's lines are out of date (redraw running or failed:
    `viewsheet.mark_view_stale`; or made with another display or cutoff than the parent now asks for) the linked
    view draws BLANK with "Out of date: parent view changed", never old lines. Detail marks, leaders and
    annotations stay attached (ADR-099).
  - Time budget: thread symbol work is logged per view (`thread_s`); real threads add no measurable redraw time
    (RENDER-LOG 2026-12-09).
- Not done here: section cut geometry and hatch (T9: next BACKLOG item, renders on FH-200 and AOI when built).
- Supersedes: the "Hardware ... found by name" line of `.claude/rules/drawing-engine.md`; ADR-096's thread bullet
  where it differs (the thick lines and end lines are new).
- Reopen if: the 1/2/4 % proof renders on FH-200, AOI or RTR V2 show a needed part lost to the cutoff, or a real
  thread needs a true helix.
- Added 2026-12-24 (test vault: ASY-0029's second sheet was blank and nothing said so): a view that prints "Out of date" stops Save to vault, by view and
  sheet, and is first in Checks with a Rebuild button (`sheetchecks.blank_views`, the same `render.out_of_date` that prints it). Nothing is said while views are being drawn.

## ADR-118: Long outline chains are judged in numpy and thinned where they are made (2026-12-10, Daniel, 120 s render limit)
- Status: Accepted (Daniel, 2026-12-10: renders must come in under 120 s; timings are taken on the work PC).
- Context: on the work PC RTR V2 took 143 to 151 s cold and AOI 107 to 122 s. The profile showed the time was code,
  not the machine: about 100 silhouette chains of 100k to 1.2 M points each were run through plain-Python circle and
  arc fits (57 M `hypot` calls), then thrown away as "not a real arc".
- Decision: `xq._fit_chain_fast` takes chains of 200 or more points, runs the same circle/arc tests as
  `curves.fit_circle` / `fit_arc` in numpy, and returns a thinned polyline at once when the chain is no curve; a
  true curve or a short chain goes the old way (`fit_chain`, with `not_circle` / `not_arc` skipping fits already
  failed). `sheet2d/engines/curves.py` stays numpy-free (Fusion cannot bundle it). The result is the same lines: all
  12 views of FH-200, AOI and RTR V2 match the old code exactly.
- Cold build (after the work-PC re-time showed 131 s RTR V2 and 130 s AOI cold): `_facet_edges` asked OCC for each
  face's normal again for every edge (41 s on one 2,460-face part, two such parts in RTR V2); the normals are now kept
  from the first pass (3 s). Copy detection (`_repeat_key`, one OCC call per face) now runs only for solids whose box
  size and face count repeat. Same lines on every view.
- Work-PC re-time of that: RTR V2 cold 93.5 s (pass), AOI cold 126.4 s (6 s over). So each repeated solid's mesh,
  faceted edges and thread search now run in the worker pool with its edge sampling (`_proto_job`), not one after
  another in the main process (AOI: mesh 19 s, threads 12 s, copy keys 14 s of cloud time). Side effect: the mesh is
  made on the worker's copy of the solid, so a handful of outline points move by a rounding step (RTR V2 front 5013
  to 5014 lines; AOI top and trimetric same count, different decimals). Repeatable run to run.
- Not done: `bridge_gaps`, `_visible`, STEP read (about 42 s in the cloud, native OCC), depth render.
- Reopen if: the work-PC re-time of AOI or RTR V2 is still over 120 s cold.

## ADR-117: Section views are cut from the model and hatched; a hidden feature gets a section, not a detail (2026-12-09, Daniel, review of the ADR-114 proof)
- Status: Accepted (Daniel, 2026-12-09, on the thread proof: "You're using detail views in places where you should
  use section views"; brings T9's "cut next batch" forward). Builds on ADR-114 (linked views, thread symbol).
- Context: ADR-114 linked section views to their parent and cut line but drew nothing real for them, so the proof
  showed a tapped hole as a detail of hidden lines, and that front view mixed hidden lines into a hidden-lines-
  removed sheet.
- Decision:
  - A section view cuts the model (`vieweng.xq.render_section`): the plane holds the cut line and the parent's line
    of sight; the half toward the viewer is taken away; the view looks the way the arrows point (`flip` turns them
    round). Its up is the model's +Z where it can be. Parts under the small-part cutoff (ADR-114) are not cut, like
    fasteners on a drawing, and draw whole.
  - Cut faces are hatched at 2.5 mm on paper (smaller for a small face), 45 degrees, the next part at 135, then 45 at
    a wider spacing (`sheet2d.section.hatch_lines`); a face's holes stay clear.
  - Threads in a section: the cut is always of the real solid. Default: the thread symbol (thick minor + thin major
    for a hole, thread-end line) with the hatch running to the minor diameter (to the major for a screw), the cut
    teeth dropped. "Show real threads" on: the cut teeth are drawn as they are.
  - On the parent: thin chain cut line, thick ends, arrows and letters (ASME Y14.3 / ISO 128-40); caption
    SECTION A-A. The section's lines record the cut they were made for (`cut_sig`): a moved cut, a new parent, a flip
    or the switch draws it BLANK with "Out of date" until it is cut again (`viewsheet.refresh_sections`, the editor
    does it at once when the model is open), never old lines (ADR-114).
  - Normal views stay hidden-lines-removed by default; a feature hidden inside a part is shown with a section, never
    with hidden lines mixed into one view (Daniel, 2026-12-09).
- Not done here: an editor tool to draw the cut line (a new editor action needs Daniel's OK, ADR-072; today
  `place_view kind=section parent cut` and the drawing chat place it); stepped (offset) cuts use the first and last
  points only; renders of sections on FH-200 and AOI. (The tool and stepped cuts: ADR-140.)
- Reopen if: a cut takes over the 120 s view budget on a big assembly, or Daniel wants fasteners chosen by name
  again for "not cut".

## ADR-115: The engine release follows IAP's "Engine release contract": version file, version check, pinned release, one hardware name rule (2026-12-09, Daniel, IAP handoff rev 2: T7a, S3a, S5a, U1)
- Status: Accepted. Built: the version file and check, `engine_version` in the hand-over record, the JSON command line
  (`version`, `reexport`), the release tools and CI proof, `hardware_names.json`. Not done: the first tag (needs
  Daniel's yes), IAP's `scad_engine_release()` and worker (IAP's side).
- Context: ADR-103 has the IAP server run a pinned release of this engine and the add-in check its version before
  Save to vault, but named no format. The IAP thread wrote the contract into IAP `docs/spark_cad_design/DECISIONS.md`
  "Engine release contract with sr-drawing-pack" (IAP dev d844004, rolling branch 5a9e966); Daniel approved it.
  This ADR points at that record and says how this repo meets it. Where the two differ, the IAP record wins and
  this ADR is corrected.
- Decision:
  - Version: one file, `SRDrawing/VERSION`. A release is an annotated tag `vMAJOR.MINOR.PATCH` on main whose commit
    has that version; between releases main carries the next version with `-dev`.
  - Check (`SRDrawing/engine_version.py`): the add-in reads IAP `scad_engine_release()` -> `{"tag": "vX.Y.Z" | null}`
    at sign-in and right before Save to vault. Null, or no such call yet (HTTP 404 / PGRST202) -> skip. Same tag ->
    go. A `-dev` build -> warn only. A release build with another tag -> Save to vault is blocked with
    "SR Drawing is out of date: run pull.cmd"; the package folder is kept.
  - Hand-over record: extra key `engine_version`; `schema_version` stays 2.
  - Release assets (`.github/workflows/engine-release.yml`, on the tag): (a) `sr-drawing-engine-vX.Y.Z.tar.gz`,
    engine only (`SRDrawing/` without the Fusion glue and the Windows per-user Python; same bytes on every rebuild);
    (b) `server-wheels.txt` in IAP's lock format, `<file> <sha256> <url>` per line: the Python 3.12 manylinux
    x86_64 wheels (OCP stays 8.0.1.1.0) and every .deb a bare Ubuntu 24.04 needs for them. Made by
    `tools/release/server_lock.py` from `release/server-requirements.txt` and `release/server-debs.txt`.
  - No display on the server: the `version` and `reexport` commands use no OCP and no VTK. OCP's Linux wheel loads
    VTK's libraries and libGL, so the lock carries the VTK wheel and `libgl1`, but no server command draws with VTK.
  - One command line, JSON in and out, no Fusion import: `SRDrawing/engine_cli.py` (`version`, `reexport`; later
    `apply` for ADR-094 and `redraw`). No code here talks to the IAP database or runs as a service: the worker is IAP's.
  - Proof before every tag: CI installs only the lock's files in a fresh `ubuntu:24.04` container with no network
    and runs `version` and `reexport` (`tools/release/proof.sh`). It runs on pull requests that touch the release
    files, by hand, and on each tag before the release is published.
  - Hardware NAME rule (T7a): one rule, owned here, in `SRDrawing/sheet2d/hardware_names.json` (patterns that work
    the same in Python `re` and JavaScript `RegExp`, flags, `underscore_is_space`, test cases run in both). It adds
    the old viewer's ADR-067 exclusions (ball nut, ball screw, lead screw, plate, housing, bracket, rail). It is used
    only for the BOM, part numbers and the viewer's Hide hardware, never for how a part is drawn (the size cutoff,
    ADR-114, decides that). The IAP keeps a copy replaced at each engine pin. The bare FH code is never hardware.
  - The tests' fake vault is test-only (U1): `tests/fake_vault.py`; `vault.json` modes are `off` and `http`.
- Rejected: the server copying engine code (ADR-103); version from git describe (no tag on a fresh clone of a
  branch); snapshot.ubuntu.com URLs in the lock (they never move, but the service answered 5xx on 2026-12-09).
- Supersedes: none. Fills ADR-103's "version check" and "pinned release".
- Reopen if: the IAP record changes, or the server needs a command that draws with VTK.

## ADR-116: Arcs turn the way their chain goes; .3mf and .gcode.3mf attach as one outside role (2026-12-10, Daniel, IAP handoff rev 2 of 2026-12-10, revising the 2026-12-09 Soft Goods pilot handoff)
- Status: Accepted (built on the feeder PR into `feat/claude/drawing-pack`).
- Context: IAP's staging pilot (PRT-0021 MJF, PRT-0022 laser logo jig plate) found that 9 of 62 arcs in the engine's
  views-only DXF and in the PDF top view swept the wrong way (`curves.fit_arc` took the turn from the chain's middle
  sample; a chain that runs out and back puts that sample behind the start), and that the add-in could not attach
  `.3mf` or `.gcode.3mf` (`OUTSIDE_ROLES` was only `nc`, `gcode`). The first handoff also asked for closed laser
  outlines and one cut DXF; IAP's second handoff dropped both: the laser DXF now comes from Fusion's own DXF export,
  NC from Fusion CAM and sliced files from the slicer apps. A first version of this ADR built a closed cut outline
  from a section of the solid; it was removed from the PR before merge.
- Decision:
  - Arc direction is the unwrapped angle extent: the sum of the wrapped steps along the chain (`curves.sweep_of`).
    A chain that runs back past its own start or end by more than the fit tolerance (out along an arc and back
    again) is not one arc and stays the points it was. The analytic arc path uses the same function (one path).
    This replaces ADR-114's stopgap `_one_way` check in `fit_arc` (same bug, found on the AOI as stray near-full
    circles) and the old middle-sample `_sweep`: one path, `sweep_of`. A chain that zigzags but stays between its
    ends is now one arc over its extent (before, `_one_way` turned it into a polyline).
  - New hand-over role `print_3mf` (`.3mf`, which also holds `.gcode.3mf`): an MJF print file or a sliced Bambu file,
    attached by the engineer like `nc` and `gcode`. Additive to hand-over schema v2.
- Not done, by IAP's revision: closed laser contours and one cut DXF named `<part number>_<rev>`. The engine's
  views-only DXF (ADR-077) stays as it is, and is a retirement candidate (BACKLOG 2026-12-10): it is a second path to
  a result the vault now gets from Fusion's DXF export. Retiring it is Daniel's call.
- Rejected: folding `.3mf` into the `gcode` role (an MJF file is not G-code); closed-loop and one-file DXF work in
  this repo (IAP's second handoff).
- Supersedes: none.
- Reopen if: the vault wants the engine to write cut DXFs after all, or a drawing's arcs still turn the wrong way.

## ADR-119: No stray lines: true fits, smooth-body outlines, a cleanup pass, S-bend sampling; views reuse one build and run in parallel (2026-12-12, Daniel: "Stray lines have to be totally absent from all views ... better and faster without lower quality")
- Status: Accepted (built on `claude/project-thread-vlq8hm`, PR into `feat/claude/drawing-pack`).
- Context: XQ views had stray, bent and doubled lines. Measured against OCCT's exact hidden-line removal
  (HLRBRep, about 30x slower, used only as a reference) on FH-201 and FH-200, and checked by eye on AOI and RTR V2.
  Causes found, one per defect kind:
  - Bent arcs: `curves.fit_chain` limits are size-relative (sagitta 0.11 r, residual 0.02 of the box), so a wavy
    groove became a circle and a trimetric rim became an arc that overshoots the outline.
  - Straight shortcuts across S-bends: OCCT's `GCPnts_QuasiUniformDeflection` checks only each chord's middle, so on
    an S-shaped curve it skips the bend (4.6 mm shortcut on the FH-201 groove). The exact reference had the same
    shortcuts, because it was sampled the same way; its "strays" on FH-201 top were this bug, not HLR.
  - Rib lines on a segmented o-ring (FH-200: 252 cylinders + 252 spheres, joints up to 10 degrees): every patch edge
    drawn, the part looks black.
  - Doubled lines (a hole's top and bottom rims in a top view, coincident edges of touching parts) and loose specks
    or end-on stubs (a tangent edge seen nearly end-on).
- Decision:
  - True fits: a fitted circle, arc or ellipse is kept only if every sample and chord middle of its chain is within
    1 px (edges) or 2 px (silhouettes) of it (`_true_fit`); else the chain stays a thinned polyline. A curve never
    moves a line. Analytic curves (ADR-095) are unchanged.
  - S-bend sampling: every sampled curve is checked at its chords' quarter points and split until each chord is
    within the deflection (`_deflect_points`, one path for edges, faceted bodies and section cuts). Build tag `b6`.
  - Smooth bodies draw as outline: a solid with no flat face, 8 or more faces, and every shared edge a seam or under
    the 30 degree crease (`_is_smooth_body`) carries no edges; its silhouette draws it. This extends ADR-096 (a
    mesh-made body draws as outline) to patch-made round bodies and matches the CAD rule "smooth bodies, no mesh".
    It is not an exception to ADR-084: a real rounded part (one rounded rod, a filleted box) has a flat face or fewer
    patches and keeps its tangent edges. On FH-200, AOI and RTR V2 only the o-ring is caught.
  - Cleanup pass per view (`_clean_lines`, not in wireframe): a stretch drawn twice is drawn once (within 1 px,
    stretches over 6 px); a circle or arc is dropped only when it lies on a kept one within 0.1 px (a counterbore's
    two rings 0.3 mm apart both stay); a short open line (under 15 px) with an end touching nothing is dropped.
  - Views reuse one build: the build key no longer depends on which views are asked for, so adding a view to a
    drawing reuses the saved build (AOI: 61.5 s to 15.4 s for one added view). For the editor's add-view.
  - Parallel views: when a model has 50,000 or more triangles, the views of one request run in the worker pool
    (`SRDP_VIEW_WORKERS`, 1 = off), each from the saved build. Same lines as one by one (test).
- Results (cloud, 4 cores; FH-201 and FH-200 stray runs over 4 px against the exact reference, sampled the new way):
  FH-201 230 + 31 + 1 to 1; FH-200 162 to 3. AOI and RTR V2: no strays found by eye on the zoomed side-by-sides.
  Views time: AOI 61 to 40 s, RTR V2 47 to 33 s, FH-200 14.5 to 10.5 s, FH-201 11.9 to 8.8 s. Renders and numbers:
  `docs/RENDER-LOG.md` 2026-12-12.
- Left (BACKLOG 2026-12-12): FH-201 trimetric, one 0.6 mm arc seen through a 0.17 mm fillet that is finer than the
  depth mesh; FH-200 trimetric, two screw-head rims sunk about 0.1 mm below the plate face showing as thin crescents.
  An exact ray test on the mesh was tried for both, found nothing in front (the mesh is coarser than the fillet),
  doubled the view time, and was removed.
- Rejected: tightening the depth slack (2.5 px to 1 px changed nothing); a mesh ray test on every near-visible sample
  (above); dropping all edges of bodies with no flat face (would drop real tangent edges, ADR-084).
- Supersedes: none. Tests: `tests/test_xq_stray_lines.py`; `test_section_views` now measures the real-thread teeth by
  drawn length, since repeated tooth flanks are drawn once.
- Reopen if: a stray line shows on any test model, or a real line goes missing in the cleanup.

## ADR-120: Model views panel: every standard view and the design's Named Views, drawn in the background, dragged onto the sheet (2026-12-12, Daniel, V6a, builds ADR-021)
- Status: Accepted (built on `claude/project-thread-2f978c`, PR into `feat/claude/drawing-pack`).
- Context: Daniel asked for SOLIDWORKS-style view handling: the standard views (front, left, right, back, top,
  bottom, isometric, trimetric) made in the background from the part's origin and orientation, custom views set and
  saved in the model first, and all of them in a side panel of the drawing editor to pick, drag onto the sheet, or
  project from. ADR-021 already chose this (side panel, saved model orientations, `Design.namedViews`), but the engine
  drew only front, top, right and trimetric, and the editor greyed out left, bottom and back.
- Decision:
  - Directions (`sheet2d/project.py`): eight standard views from the model's origin axes, Z up, front seen from -Y
    (the first sheet's four views are unchanged). Bottom is turned so its front edge faces the front view. Any other
    direction is a view name that carries it, `dir|tx,ty,tz|ux,uy,uz` (toward the viewer, then up), so the engine,
    its worker processes, the drawing file and the DXF all draw it with no lookup table. A direction equal to a
    standard view gets the standard name.
  - Custom views are the design's Fusion Named Views. SR Drawing's model read (`fusion_read.named_view_cameras`)
    takes only each camera's eye, target and up (never a picture, never Fusion's drawing views; Fusion's built-in
    HOME, FRONT, TOP, RIGHT are left out); `generate_sheet` keeps them in the drawing as `properties.model_views`
    (`[{label, view}]`), so they go to the vault with the .srdrawing and come back with Open from vault. No IAP
    change: no RPC, no hand-over field.
  - When: inside the one button's flow. The editor opens at once with the first sheet; the panel's other views are
    drawn from the STEP by our XQ engine in one background process (spawned like the engine's own workers, so the CAD
    kernel and VTK never share the editor's threads). Views already on the drawing are reused. The page shows a small
    picture of each as it is ready (`/api/model-views`).
  - Placing: drag a picture onto any sheet, or double-click for a free place (ADR-192): `place_model_view {view, x, y}`,
    one undo step, a free view at the sheet scale, labelled with the panel label.
  - Projected views: any view that looks along one direction projects on all four sides (the parent's view turned
    90 degrees about its paper axis; third angle shows the side seen from, first angle the opposite). Isometric,
    trimetric, detail and section views make none. A projected view uses the panel's lines when they are ready.
- Rejected: building views on every Fusion save (a second trigger outside the one button, ADR-072); Fusion's own
  views or drawing engine (ADR-072); saving every panel view's lines in the .srdrawing (bigger files for views not
  used; the STEP plus the directions rebuild them, and the engine's build cache makes that quick); a thread for the
  background run (the CAD kernel crashed reading a STEP on a second thread in the test suite).
- Supersedes: README "Not done yet" line on greyed left / bottom / back buttons; the editor's fixed projection table.
- Reopen if: Daniel wants the views made on Fusion save, or a Named View's direction does not match the STEP's axes
  on a real design (Y-up designs: check on the next live Fusion test).

## ADR-121: The first draft is laid out the handbuilt-cad way: overall dims, hole callouts, centre marks, balloons on their part's line with no crossing leaders, DRAWN filled (2026-12-12, Daniel, V5a)
- Status: Accepted (built on `claude/project-thread-ewlphj`, PR into `feat/claude/drawing-pack`).
- Context: the 2026-12-11 test (handbuilt-cad exact HLR vs our XQ views) found the lines nearly the same but
  handbuilt-cad's automatic drafts far more finished: clean balloon leaders, overall dimensions, hole callouts. Daniel
  (V5a): port its automatic drafting into our fast engine so the SR Drawing button's first draft is nearly done; the
  engineer polishes in the editor. Daniel: "Dimensions must follow rules in handbuilt CAD drawings engine. Same rules
  for most drawing elements ... Only parts get full dimensions. Assemblies may get reference dimensions overall only."
  And: "Title block only shows a blank rev block until approval. The rest of the title block should be complete
  except for the approved by and approved date and Rev letter."
- Decision (each item names the handbuilt-cad rule or function it follows; ported with credit, never imported, ADR-009):
  - Part or assembly: one solid with quantity 1 is a part drawing. A part drawing has no BOM and no balloon
    (`part.make_part`); its material goes in the title block, and MATERIAL says SEE BOM only when there is a BOM.
  - Overall dimensions (`part.make_part`, CAD-RULES 9 and 10, ADR-006): width below the front view, height left of
    it, depth below the right view, 9 mm out. A part's are real sizes (two decimals, trailing zeros dropped); an
    assembly's are reference sizes in parentheses (one decimal) and the only dimensions it gets. A side that runs
    into the border, title block, tolerance block, rev log, BOM, another view or a view caption gives way to the
    opposite side (`sheet2d.autodims.overall_dims`).
  - Hole callouts on part drawings (`feat.analyze`, `part.hole_callouts`, DRAWING-RULES 21a): round holes along the
    model axes are grouped by axis, entry side and text, each group called out once with its count (`4X`), in the
    view that looks down its axis (Z top, Y front, X right). THRU has no depth; a blind hole gets its real depth;
    counterbores and countersinks are extra lines (⌴ and ⌵ symbols drawn as lines since ADR-135); a
    counterbore on the far side says FAR SIDE. Thread depth is never invented. The text goes where nothing else is
    (`part.place_leaders` cost search, `sheet2d.autodims.place_text`). Hole finding is `vieweng.holes` (OCP).
  - Centre marks (DRAWING-RULES 15): on every circle and on arcs of 150 degrees or more in the flat views, one per
    centre (`viewsheet.center_marks`, `dwg.centermark`). A view can turn them off (`center_marks: false`).
  - Balloons (DRAWING-RULES 24 and 27, `asm.choose_anchors`, `asm.place_balloons`): each leader tip sits on its own
    part's drawn outline (rim pixels of the part in the ID picture, snapped to a drawn line within 0.6 mm), tips at
    least 4 mm apart; balloons take ring places in the order of their tips round the view, then any two crossing
    leaders swap balloons until none cross. The view's SCALE caption is kept clear like any other blocker.
  - STEP names: a type name a STEP writer gives an unnamed shape (COMPOUND, SOLID, ... with or without `:1`) never
    names a BOM row; the parent's name is used (`vieweng.xq._generic`). The brep cache tag goes to r3.
  - Title block: DRAWN (initials and today's date) is filled when the drawing is made, from the drawing-initials
    setting (ADR-082's offline fallback until the IAP login gives them). REV, APPROVED BY and its date stay blank
    until the vault stamps them at release; everything else is filled.
  - Checks (DRAWING-RULES 13a, 27, 30): the drawing check now lists any element that touches the title block,
    tolerance block, rev log or border, and per view the balloon pairs that overlap, crowd (tips under 2.4 mm) or
    cross (`sheet2d.layoutcheck`).
- Rejected: handbuilt-cad's exact HLR or build123d in the button (FH-200 744 s vs 9 s, 2026-12-11 test); hand-written
  specs per drawing (the agent wrote those in handbuilt-cad; ours must be automatic); full dimensions on assemblies
  (Daniel).
- Supersedes: ADR-089 "Known limits" (leaders crossing, tip inside the face); ADR-097's "DRAWN comes from Rev A's BY
  and date" (DRAWN is now filled at generation).
- Reopen if: a part needs dimensions beyond the overall sizes and holes (ordinate or feature dimensions, threads,
  off-axis holes: BACKLOG 2026-12-12), or the IAP login gives initials (switch DRAWN's source).

## ADR-122: Line tidy before drawing: one line per edge, ends that meet, loops that close (2026-12-12, Daniel: "Stray lines must be totally absent"; his idea 5)
- Status: Accepted (built on `claude/project-thread-pqipb9`, PR into `feat/claude/drawing-pack`). Builds on ADR-119.
- Context: after ADR-119 the views had no stray lines against the exact reference, but each line was still many
  pieces: an edge traced out and back (or a loop traced twice) came through as one polyline over itself, touching
  pieces of one outline stayed separate, and ends stopped a hair short of the line they meet. Loose ends per 4 views
  (an open end touching no other line): FH-201 350, FH-200 1,205, AOI 2,272, RTR V2 4,022. A views DXF of a laser
  plate (logo jig, 6.35 mm, from the Sparkle Bots hub) had 58 loose ends, so its cut outlines did not close.
  Fitted arcs were checked for the wrong sweep (ADR-116): 0 wrong of 20 / 56 / 154 on FH-201 / FH-200 / RTR V2.
- Decision: a tidy pass per view, every display mode but wireframe, on visible and tangent lines (`vieweng/tidy.py`):
  - Retraces drawn once (`drop_retraces`, before `_clean_lines`): a stretch of a polyline that passes within 0.5 px of
    an earlier part of the same polyline (more than 4 px back along it, for 6 px or more) is cut out, and the short
    hook where the second pass starts is cut off, so the kept pass ends at its turn. The test is tight on purpose:
    the two sides of an engraved letter's stroke lie a pixel or more apart and both stay.
  - Ends meet (`join_ends`, after `_clean_lines`): same-style ends within 4 px meet at their middle (a polyline end
    moves onto an arc end; arcs never move); two ends that touch nothing at all, within 8 px, are bridged; an end
    short of a line's side is extended onto it, or onto that line's loose end when one lies within 30 px along it
    (a sharp tip closes at its point).
  - One polyline per chain: polylines whose ends meet two by two, same style, become one, closed when it comes back
    to its start. A tee (an end on another line's side) never joins through.
  - Specks and staples: an open polyline under 15 px is dropped when no end touches another line, or when both ends
    touch the same line close together along it (a staple); a rung across a loop stays.
  - `_clean_lines`: a tangent arc lying on a drawn line is dropped; a ring copy within 0.35 px is dropped (was 0.1 px:
    fitted copies sit up to 0.3 px off; a counterbore's rings are 0.8 px or more apart and both stay); a short piece
    lying on drawn lines along its whole length is dropped; a half-covered repeat of a ring keeps only its new part.
  - `_true_fit` keeps a fitted arc only when every point of its chain lies inside the arc's sweep (guard for ADR-116).
  - Thread symbol lines (ADR-096) and hidden lines are left as made.
- Results (cloud, 4 cores, XQ exact, visible; before = PR #115 head): loose ends over 4 views FH-201 350 to 17,
  FH-200 1,205 to 21, AOI 2,272 to 108, RTR V2 4,022 to 27. Lines per sheet FH-201 548 to 290, FH-200 1,687 to 1,080,
  AOI 6,839 to 3,875, RTR V2 15,809 to 5,502. Logo jig views DXF 58 to 0 loose ends (test plate 6 to 0). No real line
  lost: every before-line stretch farther than 2 px from all after-lines was checked; what is left is under 5 px
  (0.1 mm on paper), mostly a tiny triangulated scribble on RTR V2. Views time unchanged (FH-201 7.4 s, FH-200 9.5 s,
  AOI 37 s, RTR V2 32 s). Renders: `docs/RENDER-LOG.md` 2026-12-12 (line tidy).
- Scope: the closed laser loops come from the same view lines that feed the views-only DXF (ADR-116); no new DXF
  path. A tidied end moves at most 4 depth px (about 0.08 mm on paper), so the views DXF is still a drawing, not a
  cut file: a true cut file comes from the model's exact flat outline (BACKLOG).
- Rejected: cutting lines into fixed-length pieces and splitting at every turn-back (left jogs and fragments); a
  "hair beside a drawn line" cover test (ate engraved letters on AOI and real lines on RTR V2). Both removed.
- Supersedes: ADR-119's 0.1 px ring test (now 0.35 px). Tests: `tests/test_line_tidy.py` (18).
- Reopen if: a real line goes missing, a loop that should close stays open, or a view grows a jog at a joint.

## ADR-125: Exact re-check of doubtful line bits on the true faces; contact lines and fillet curves kept; sharp detail views prototyped (2026-12-12, Daniel: "Your ideas ... Starting with your suggested 1")
- Status: Accepted (built on `claude/project-thread-j6fhtd`, PR into `feat/claude/drawing-pack`). Detail-view part:
  prototype only (`dev/detail_sharp.py`), not wired into the editor. Built and the prototype deleted: ADR-165.
- Context: ADR-119 left two strays. Re-measured: FH-200 trimetric's two screw-head rims (233 px each) sit about one
  pixel under the head's own round, too thin for the depth picture (a mesh) to see. FH-201 trimetric's 0.6 mm arc is
  NOT a stray: three independent checks (B-rep ray test on every face, solid classifier along the ray, a 4x sharper
  local depth picture) find it visible. It is the tangent edge where a fillet meets the floor; OCCT's exact HLR
  reference drops it (the reference is wrong there; its tangent test marks it sharp at 0.01 rad).
- Decision (Daniel's idea 1, "hybrid"): keep XQ's depth test for every line; re-check only the samples it is unsure of
  (Exact quality only; Draft skips it).
  - Doubtful = a kept sample behind every surface drawn around it (its pixel and the 8 beside it) by more than 0.25 px.
    Most doubtful first, at most 3,000 a view (`EXACT_MAX`), the rest keep the depth answer.
  - Each doubtful sample casts a ray toward the viewer against the faces whose box covers it (grid-bucketed). Flat
    faces are tested exactly; curved faces exactly at first, then (after 0.5 s of tests on one face) on that face's own
    mesh 4x finer than the view's, the true face deciding only when the mesh is too close to call (Daniel's idea 2,
    "sharper picture only near doubtful edges").
  - Kept on purpose: a ray that only grazes a face (under 0.1 cosine); a sample still visible 1.5 px to either side of
    its line (it draws the outline of what is in front); a sample within 1 px of another part's flat face (a contact
    line: FH-200 front, pin ends seated in the bracket); a stretch under 20 px hidden only by a curved face less than
    2.5 px in front (a fillet curve passing just behind its own round, FH-201). A longer such stretch goes (the rims).
  - From each hidden sample the check walks along its edge both ways (gallop, then halve) so a hidden stretch goes
    whole, tips included.
- Results (cloud, 4 cores, views in parallel; renders and numbers in `docs/RENDER-LOG.md` 2026-12-12 "exact re-check"):
  FH-200 trimetric strays 3 to 1 (the 1 left is the real FH-201 tangent arc the reference drops); FH-201 1 to 1 (same
  arc). Lines missing against the reference: unchanged on every view of both (no real line lost). AOI and RTR V2: 7 and
  33 small bits removed (2 to 21 px); every one checked with the solid classifier: material in front of all of them.
  Views time: FH-201 8.5 to 11.4 s, FH-200 10.5 to 15.9 s, AOI 39.7 to 46.1 s, RTR V2 38.1 to 43.6 s.
- Detail views (Daniel's "accuracy follows view scale"): thinning per scale already exists (lines under 0.3 mm on paper
  dropped, `thin_small_features`). A detail view today is the parent's lines clipped and enlarged, so a 4:1 detail
  shows lines made for 1:1. `dev/detail_sharp.py` redraws only the circle's faces at the detail's own scale (mesh,
  samples and depth pixels sized for it): FH-201 4:1 detail in 3.2 s, smooth curves instead of enlarged broken ones.
  Wiring it into the editor's add-detail step replaces the enlarge path (one path per result) and needs Daniel's OK.
- Rejected: a minimum hide distance of 2.5 px for every face (brought the rims back: they are under 2.5 px too);
  "drop a sliver-hidden line only where it doubles another line" (the rims' neighbour line is 5 px away, fillet curves
  are 6 px from theirs: no clean cut); a coarse view-mesh pre-test (slower on RTR V2); meshing every curved face
  before testing (FH-200 top spent 1.4 s meshing two B-spline faces for 49 tests).
- Supersedes: ADR-119's "Left" item (rims, arc) and its rejected "exact ray test on the mesh" (this tests true faces).
- Reopen if: a real line goes missing on a test model, or Exact views pass the ADR-074 time limits.

## ADR-124: Views reuse finished work and run faster with the same math (2026-12-12, Daniel: cache each part's data so changing or adding one view does not redo the rest; run views on separate cores without losing quality; add a view fast enough to use live)
- Status: Accepted (built on `claude/project-thread-xhy5y5`, PR into `feat/claude/drawing-pack`).
- Context: after ADR-119 the model's build (triangles and sampled edges) was already saved and shared, yet every view
  request still fingerprinted the STEP, read its shape back, and drew every asked view again, even one drawn a moment
  before with the same display. Timed on the four test models (cloud, 4 cores, software GL), the views themselves are
  the cost: one AOI view about 25 s alone, RTR V2 front 30 s; parallel workers each fingerprinted and re-read the model.
  Inside one view the time is the depth test of every edge and silhouette sample (RTR V2 front: 17.5 million samples),
  Douglas-Peucker thinning, the hidden-line cover, the clean-up pass and the depth picture itself.
- Decision (every change keeps the exact same lines: same formulas, same order of the same numbers):
  - Finished views are kept (`_VIEW_MEMO` in memory, `views/` in the cache folder on disk, newest 64), keyed by the
    build key, view name, display mode, tangent setting, quality, depth size and a fingerprint of the engine code
    (every `.py` in `vieweng/` and `sheet2d/`, plus numpy and VTK versions). Changing one view's display draws only that
    view; adding back a view, undo, reopening a drawing or the next SR Drawing click on the same model takes the others
    as they were drawn. Any code change draws them again. `SRDP_VIEW_REUSE=0` turns reuse off. Sections are not kept
    here (their own cut cache, ADR-117).
  - The model's box is saved beside its brep (`<sha>.f1.facts.json`), and the STEP fingerprint is kept per file, size
    and change time: once a model's build is saved, a view request reads neither the STEP nor the shape.
  - Parallel views (ADR-119): workers get the fingerprint and box from the caller (no hash, no shape read), only views
    not already kept go to workers, and every core draws a view (the caller only waits).
  - Same-math speed-ups: the 3 x 3 nearest-depth block is made once per depth picture when enough samples use it
    (instead of 9 lookups per sample); in hidden-lines-visible mode each sample is projected once for the depth test
    and the cover; gap joining drops joined pieces from its search grid; silhouette densify, the cover and the clean-up
    grid do their numpy passes in batches; `np.clip` in Douglas-Peucker is the same min/max without its wrapper.
- Results (cloud, 4 cores; `docs/RENDER-LOG.md` 2026-12-12 view speed): every line of every view in all four display
  checks identical before and after (1,291,943 lines on FH-201, FH-200, RTR V2, AOI; line renders pixel-identical).
  AOI 4 views 59.9 to 34.7 s, hidden lines visible 89.9 to 40.1 s, wireframe 60.5 to 32.4 s, one new view 26.8 to
  18.3 s, a view drawn before 26.8 to 0.2 s. RTR V2 hidden lines visible 49.0 to 41.1 s, one new view 30.5 to 26.8 s,
  a view drawn before 0.03 s. FH-200 and FH-201 about the same (a few seconds; small models).
- Added 2026-12-23, same rule (same lines): an edge is tested for lying on a modeled thread only when it starts there, and
  only tangent edges are tested for lying on the outline. AOI, one new view, cloud: top 34.5 to 20.4 s, right 19.4 to 14.2 s,
  front 17.2 to 13.8 s, trimetric 21.4 to 20.7 s; every line identical.
- Not done here: a brand-new exact view on a big assembly still takes 13 to 27 s on this machine (draft quality only
  halves it), so "live" add-a-view needs one view split across cores (BACKLOG 2026-12-12). Re-time on Daniel's PC.
- Rejected: reusing each part's sampled edges across model versions (the sampling size follows the whole model's size,
  so a changed model rarely matches; the saved build already covers an unchanged model); faster but different
  arithmetic (squared distances, hand-written dot products), because the lines must stay the same to the last bit.
- Supersedes: none (extends ADR-119's reuse and parallel views). Tests: `tests/test_xq_view_reuse.py`.
- Reopen if: a reused view differs from a freshly drawn one, or the view cache grows past its limit.

## ADR-126: The engine says where the vault stamps REV, APPROVED BY and its date (2026-12-12, Daniel, V4a, W5a, W6a)
- Context: a PDF made at Save to vault has the rev, approved-by and approved-date boxes empty until the vault approves
  (ADR-011); the title block is otherwise complete. At release sparkCAD writes those three into that PDF and does not
  re-export it (Daniel, V4a, 2026-12-12; the server `reexport` of ADR-115 stays for chat edits and redraws). The vault
  cannot find the boxes by looking at the PDF, and a company format can move them.
- Decision: every Save to vault writes `stamp_map` into the hand-over record, built by `sheet2d/stampmap.py` from the
  same format and sizes the PDF was drawn with (schema stays v2; extra key; sparkCAD stores the record whole). Per page
  and field (`rev` on every sheet, `approved` on sheet 1; the APPROVED BY box holds the initials then the date, as
  `field_text` draws it): the box, the text centre, the width the text must fit, the engine's own text size and weight,
  and `blank` (the PDF holds no text there; the vault stamps only a blank box). Points, origin bottom left.
  A format with no such box gives no entry, and the vault falls back to its corner line (older saves).
  Every save replaces the map; Open from vault never reuses an older one (`flow.VAULT_SAVE_FIELDS`).
- The revision table (Rev | Description | By | Date, top right) is the rev log of REVLOG.md, not part of V4a: the vault
  does not add a row to it at release.
- Daniel (W5a): once the title block is stamped, the vault's red "RELEASED PN REV" corner line is retired; it stays only
  as the fallback for records with no `stamp_map`.
- Rejected: finding the boxes by reading the PDF (breaks on a moved format box); a server re-export at release
  (a second drawing path; Daniel, V4a); stamping a second copy beside the original without filling the title block.
- Reopen if: the stamped text must match the engine's own font (the vault draws with a standard PDF font; the width it
  must fit is given, the glyph shapes differ slightly).

## ADR-127: The engine writes no DXF; the shop DXF is Fusion's own export (2026-12-12, Daniel; replaces U6c)
- Daniel (2026-12-12): "We don't need to make dxf. Fusion already exports working dxf. The machine relies on it so we
  shouldn't even be trying to make dxf because any error at all will break it."
- Clarified (Daniel 2026-12-12 14:09Z and 14:13Z): the DXF comes from Fusion's own export (not our editor). NC, G-code and sliced files
  come from the shop's own software (slicers, NC programs), not from Fusion and not from the engine. Engineers upload all of
  them, later or with the part.
- Decision: every DXF path in the engine and editor is deleted now, not after the Soft Goods pilot (replaces U6c, which
  said to retire the views-only DXF after the pilot):
  - `exports.export_dxf`, `export_sheet_dxf`, `export_views_dxf` and the R12 writer are gone; `exports.py` is the PDF only.
  - The editor has no Export DXF button and no "DXF holds" choice (Save to vault and the toolbar); the session commands
    `export_dxf` and the `drawing_dxf` output are gone; `scene.dxf` is gone.
  - `engine_cli reexport` writes the drawing file and the PDF only. A request with `"dxf"` set is refused with a clear
    error (never silently skipped), so a worker still asking for one finds out at once.
  - Save to vault can still send the DXF, as Fusion made it: a new outside role `dxf` beside `nc`, `gcode` and
    `print_3mf`, an optional path field in the same dialog (`.dxf` only; no new button). The engine never opens,
    rewrites or restamps that file; its bytes are the controlled file. sparkCAD also takes it in the browser (IAP U5b).
    The IAP files it by its `.dxf` ending (role `dxf`), so no IAP change is needed for laser, plasma or router parts.
  - The handover role `drawing_dxf` is retired. Older records that hold it stay readable; nothing writes it.
- The arc-direction fix of ADR-116 stays: it makes the PDF views right. Only its DXF output is gone.
- The vault never edits a DXF (ADR-060's plan to stamp a text note into each DXF is dropped): the file the machine reads
  is the file Fusion wrote.
- Supersedes: ADR-077 (DXF content), the DXF part of ADR-018's export boxes, SPEC M3 DXF lines, the "views-only DXF
  retirement" BACKLOG items of 2026-12-10 and 2026-12-11, and U6 / U6c.
- Release: the engine's command line and Save to vault change, so the next tag is v0.2.0, not v0.1.1 (a breaking
  change to `reexport`'s `dxf` key). The IAP pin moves in a later IAP PR after the tag.
- Reopen if: Daniel wants a DXF the machine cannot get from Fusion (for example a flat pattern of a part Fusion cannot
  unfold). Then it is a separate, tested tool, never a path in this engine's PDF flow.

## ADR-123: Exploded views on the sheet from sparkCAD's planner, with smart and hand-drawn explode lines (2026-12-12, Daniel, W1a, builds ADR-108 Phase 3)
- Status: Accepted (built on `claude/project-thread-vtliso`, PR into `feat/claude/drawing-pack`). Where the planner
  script comes from: W4a (Daniel 2026-12-12: the planner is not private), a built copy ships in this repo.
- Context: Daniel picked W1a: ADR-108 Phase 3 first (automatic exploded views and smart explode lines on the drawing
  sheet, plus hand-drawn sketch lines), then Phase 2 (the editor's 3D explode window). The editor had no exploded
  view; this repo's own planner (`vieweng/asmplan.py`) lost the ADR-101 test and waited to be deleted in this PR.
- Decision:
  - One planner: sparkCAD's own `explode-plan.ts`, groups and smart-line code (IAP `viewer3d/data`), never a port.
    `tools/explode_bundle/build.sh` bundles those files unchanged, with `drawing.ts`, into one script
    (`SRExplode.planDrawing`) whose banner records the IAP commit and each sparkCAD file's sha256. The editor page
    runs it in a Web Worker. W4a: the built script is committed (`SRDrawing/drawing_editor/static/explode-planner.js`,
    about 66 KB) and ships with the editor and the engine release, so exploded views work on any PC with no sign-in
    and no network. `SRDP_EXPLODE_PLANNER` points the editor at another build.
  - Kept in step with sparkCAD: the IAP's `scripts/deploy_scad_drawing_worker.sh` compares the banner's sha256s with
    sparkCAD's own planner files (as committed) and refuses a pinned engine release whose copy differs, as it does
    for `hardware_names.json`. So when sparkCAD's planner changes on IAP dev, the copy is rebuilt here and goes out in
    the next engine release before the IAP can deploy it. A placed view keeps the planner version it used; when the
    editor opens it with a newer planner, the page's new plan replaces it (`replan_exploded`, hand lines stay).
  - The model it plans: the engine writes its own view copy of the STEP (`vieweng/explode_copy.py`), in the format
    sparkCAD's view worker writes and its reader takes (GLB, Z up, mm, B-rep face ranges, the server's mesh sizes),
    with one node per engine solid in the engine's solid order and the STEP's assembly tree around them. So planner
    part `p<i>` is engine solid `i` (a split piece `p<i>.<k>` moves with its solid), and the planner's groups are the
    model's top subassemblies, as in the viewer. Written in a background process, cached by the STEP fingerprint.
  - Offered views, as the viewer offers them: "Exploded" (subassemblies move as blocks; one that is a row of the parts list always, ADR-317), "Exploded, every part", and
    "Exploded: <subassembly>" for each listed group (3+ parts, not only hardware; hardware = `meshparts.is_hardware`).
    They show as cards under the Model views panel (ADR-120); drag or double-click places one
    (`place_exploded_view`), one undo step, a free view at the sheet scale.
  - The drawing keeps what it needs to draw the view without the planner (the server's re-export at release,
    ADR-115): view element `kind: 'exploded'` with `view` (direction, default trimetric), `explode` {variant, label,
    planner version, model key, STEP fingerprint, moves per solid, parts shown, smart lines per mode as 3D
    polylines}, `explode_lines` (simple / all / off) and `sketch` (hand lines). Its drawn lines go in the drawing
    file like any view's, with the projected smart lines.
  - Drawing: `xq.render_exploded` moves the engine's solids by their location only (no geometry copied) and draws
    them with exact lines from the view's direction, the whole model's small-part cutoff, and the repeated-solid
    build (AOI cold 122 s -> 66 s). Smart lines are the viewer's own lines at full explode (`pickedTrailLines`,
    from each part's box centre, `blockTrails` for subassemblies), projected onto the view, thin chain (`expl`).
    Every step runs along one model axis (ADR-111), so every line is orthogonal.
  - Hand lines: "Draw explode line" (two clicks on the sheet) adds a line bent onto the nearest model axis as seen on
    the view; "Edit lines by hand" copies the smart lines shown into hand lines and turns the smart lines off, so
    each can be deleted; "Delete last hand line". Kept in the view's model units on the element, so they stay put
    over a redraw, a move or a scale change. Turning a view with hand lines is refused until they are deleted.
  - Out of date (ADR-114): a new plan, direction or display draws the view again; a changed model (another STEP
    fingerprint) leaves it blank with "Out of date: model or explode plan changed" until the editor's planner runs
    on the new copy, then `replan_exploded` gives every such view the new plan of its variant (hand lines stay).
    Since 2026-12-25 it is blank only when the other views show another model than it does. After one Undo of a Rebuild every
    view shows the earlier model again, this one too (it came back empty in work Fusion); Checks still says that the model changed.
  - Phase 2 (later) edits the same plan the drawing keeps and also writes sparkCAD's explode file. ADR-108 said Phase
    3 reads that file. It is made by the same planner from the same kind of copy, so it holds the same steps by
    construction, but a drawing made from Fusion has no vault copy yet and its part ids are the server's, not the
    engine's solids. Planning on the engine's own copy works offline and on the first drawing.
- New editor controls (Daniel's W1a asked for hand sketch lines; flagged per ADR-072): the Exploded views cards;
  for a selected exploded view, Explode lines (Simple / All / Off), Looks from (trimetric, isometric, front, right,
  top), Draw explode line, Edit lines by hand, Delete last hand line.
- Results (cloud 4 CPU, render log 2026-12-12): copy FH-200 1.6 s, RTR V2 91 s, AOI 103 s (background, then cached);
  plan (Node) FH-200 1.5 s, RTR V2 20 s, AOI 85 s; one exploded view FH-200 about 6 s, AOI 66 s cold / 25 s cached.
- Rejected: porting the planner to Python (two planners again, ADR-108); reading the vault's explode file for Phase
  3 (above); a picture of the viewer's explode (never a picture, ADR-114); new geometry for moved parts (moving the
  location reuses the engine's repeated-solid build).
- Supersedes: ADR-091's planner code (`vieweng/asmplan.py`, `tests/test_asmplan.py` deleted here, with
  `xq.name_is_fastener`, the name rule kept only for it); SPEC GAP "exploded views on sheets".
- Rejected (W4): the editor downloading the script from sparkCAD at sign-in (W4b, picked first, then dropped the same
  day once Daniel said the planner is not private: it added an IAP route and a sign-in step for no gain); making
  this repo private (W4c).
- Reopen if: the planner becomes private, or the explode file must be the source for drawings once Phase 2 saves
  engineer edits there.
- Added 2026-12-24 (ASY-0029 in the test vault): Fusion writes every export new, so a renamed linked file, or the same model exported again, counted as
  another model for exploded views and they went blank until planned again. When the geometry is the same (`model_fingerprint`), plans and lines now move over to
  the new file (`exploded.same_model_again`). A sub-assembly's view whose plan has another id is found by its name, then by its parts.

## ADR-128: Only sparkCAD Engineers use the drawing editor; sign in once, kept in memory for 12 hours (2026-12-12, Daniel, X1a)
- Status: Accepted; its Read-only "view only" mode is replaced by ADR-132 (Read-only users get nothing in the editor).
  Its "memory only, 12 hours" sign-in and the hand-over to the editor are replaced by ADR-212 (the PC remembers it).
- Daniel (X1a, 2026-12-12): "Only engineers will install and have the editor, but just in case anyone does get it, it
  should have sign in once and remember you until you close the app or after a time frame."
- Decision:
  - The editor asks for the platform sign-in (the same sparkCAD email and password as Save to vault) before it shows
    the drawing (`drawing_editor/access.py`). The server decides the level, never the PC: `vault_client.access()` asks
    `/auth/v1/user` who the token is, then the platform's own `is_app_admin(uid, 'spark_cad')` (the check every vault
    call makes through `scad__engineer`) and, if that says no, the user's own `app_memberships` row for `spark_cad`.
    No new IAP endpoint is needed.
  - Engineer: everything. Read-only: view only (sheet tabs, zoom; edit buttons and the side panel hidden; every other
    command refused with "Only sparkCAD Engineers can edit, save or send drawings to the vault."). No sparkCAD row:
    told so, the drawing is not shown. No `http` vault in `vault.json`: told the PC has no sign-in set up, nothing can
    be edited (fails closed). `Session` used as a library (tests) has no gate.
  - Sign in once: the Fusion add-in's sign-in (once per Fusion session) is handed to the editor it opens in the
    environment variable `SRDRAWING_SIGN_IN` (access token, its expiry, sign-in time, email), read and removed at
    start, never a file. Only the access token goes over: the platform turns a refresh token over each time it is used,
    so two processes sharing one would sign each other out. The add-in renews its session first when less than 30
    minutes are left, so a handed token reaches the vault for about an hour; after that, Save to vault or Open from vault
    signs the editor out and its card asks for the password once more (the drawing and its changes stay).
  - The sign-in lasts until the app closes (memory only, in Fusion and in each editor window) or `sign_in_hours` pass
    since the sign-in, whichever is first. `sign_in_hours` is a `vault.json` key, default 12 (one workday), so it is
    easy to change. Fusion's dialog asks again after the limit too.
  - The Save to vault and Open from vault dialogs lose their own email and password boxes: the editor's sign-in is the
    one login (one path per result).
  - The vault still refuses non-Engineers on every call (IAP `scad__engineer`); this gate is the second lock.
- Not done: a level change on the server mid-session is seen at the next sign-in (vault calls are refused at once by
  the server anyway). No sign-out button (none asked for; closing the editor signs out).
- Reopen if: the platform turns off refresh token rotation (then one shared session could be handed over), or Daniel
  wants a single editor window for all drawings (then one sign-in per Fusion session covers vault calls too).

## ADR-129: The 3D explode window edits an exploded view's steps in the drawing editor (2026-12-12, Daniel, W1a, builds ADR-108 Phase 2)
- Status: Accepted (built on `claude/project-thread-vtliso`, PR into `feat/claude/drawing-pack`). Daniel's W1a: Phase 3
  first (ADR-123), then Phase 2; T3a asked for the 3D explode window with axis-locked drag, multi-select, a step list
  and undo.
- Decision:
  - One new editor control: **Edit explode in 3D…** under a selected exploded view's tools. It opens a full-window
    3D explode window over the editor (not a second OS window): parts list on the left, the model in the middle,
    selection, steps and the part's explode line on the right, Lines / Undo / Redo / Fit / Cancel / Done on top.
  - The 3D part is sparkCAD's own viewer scene (`viewer3d/presentation/cad-scene.ts`, unchanged, with three.js at
    the IAP's pinned version), so the window looks and moves like the sparkCAD viewer (same shading, edges, triad,
    dashed smart lines). `tools/explode_bundle/build.sh` builds it with `explode3d.ts` into
    `SRDrawing/drawing_editor/static/explode-editor.js` (global `SRExplode3D`), committed and shipped like the
    planner (W4a); its banner lists the sparkCAD files' sha256s. It shows the engine's view copy of the model
    (ADR-123), so a planner part `p<i>` is engine solid `i`.
  - Editing: click a part to pick it (a part of a subassembly that the view moves as one block picks the whole
    block; Alt-click the part alone); Ctrl or Shift-click adds. Dragging a picked part moves every picked part along
    one model axis: the axis is the one whose picture on screen runs most like the mouse; X, Y or Z changes it while
    dragging, Shift snaps to 5 mm (else 1 mm), Esc cancels. Each drag adds one step (ADR-108). The step list edits a
    step's axis, length (minus turns it round, 0 deletes), order, or deletes it; "Back to planner steps" undoes a
    part's hand edits. A screw's planned steps run along the screw's own axis (ADR-108) and keep it ("Own axis").
    Undo and Redo work inside the window (Ctrl+Z / Ctrl+Y); Cancel leaves the drawing as it was.
  - Explode lines: the window shows the smart lines Simple / All / Off; each part's own line can be set Always or
    Never (ADR-111 line picks), kept per part.
  - Done sends `set_explode_steps` (one drawing undo step): the view element's `explode` gets `paths` (every solid's
    steps), `moves` (their sums, what the engine draws), `picks` and `pick_names`, `edited` (solid -> part name for
    every hand-edited part) and the smart lines for those steps, worked out by the same sparkCAD code as the planner
    (`tools/explode_bundle/lines.ts`; a test checks the window's lines equal the planner's for unchanged steps). The
    engine then draws the view again from the model.
  - Model change (ADR-108): when the editor re-plans a view for a new model, hand-edited steps and line picks are kept,
    matched to the new model's solids by part name (the k-th solid of a name to the k-th); parts that never had hand
    edits take the new plan; edited parts that are gone are named in a warning for the engineer to check. The page
    then works the smart lines out again for the kept steps (`SRExplode3D.linesFor`, no window).
- Not done here (BACKLOG 2026-12-12): sending the edited explode to sparkCAD so its viewer plays the engineer's
  explode (ADR-108 "saved to the same explode file": the server's explode file is planned on the server's own view
  copy, whose part ids are not the engine's solids; plan: Save to vault also sends the engine's view copy and an
  explode file planned on it, and the viewer prefers that pair; needs an IAP change); engineer-made groups ("Group
  selected", ADR-111); a step's own start point for a line (lines start at the part's box centre, as in the viewer).
- Rejected: a separate 3D viewer of our own (two viewers, ADR-105); a free drag in the screen plane (steps must run
  along one axis, ADR-111); editing the explode on the 2D sheet (no depth, no axis lock).
- Supersedes: SPEC GAP "editing the explode itself (Phase 2)".
- Reopen if: the window is too slow on AOI-size models, or sparkCAD's viewer must show the engineer's edits.

## ADR-130: Read-only users can export the drawing PDF to download or print it (2026-12-12, Daniel; amends ADR-128)
- Status: Superseded by ADR-132 the same day (Daniel: Read-only users get nothing in the editor; compliance).
- Daniel (2026-12-12): "Read only can download all vault files." In sparkCAD a Read-only user already downloads every
  file of a released item (checked on staging the same day). In the editor ADR-128 also refused Export PDF, the only
  way there to get a PDF to save or print.
- Decision: Export PDF is a view command (`access.VIEW_COMMANDS`), and its button stays in view-only mode. The PDF is
  written beside the drawing and opened from the "open" link (`/api/file?kind=pdf`), where the browser saves or prints
  it. The drawing itself is not changed. Edit, Save, Save as, Open, Open from vault, Save to vault and every sheet edit
  stay Engineers only.
- Supersedes: ADR-128's "every other command refused" for `export_pdf` only.
- Reopen if: a Read-only export should carry a "not a controlled copy" mark, or the released PDF in sparkCAD should be
  the only one people print.

## ADR-131: Hide/show and named explode states live in the editor first; every part in every view links to its BOM row (2026-12-12, Daniel, X4a)
- Status: Accepted. Built 2026-12-12 (editor side), see "Built" below. sparkCAD's viewer side is not built.
- Context: Daniel's X4 answer and his BOM rule of 2026-12-12, given while the 3D explode window (ADR-129) and the
  exploded views on the sheet (ADR-123) were being built.
- Decision:
  - X4a: part hide/show and named explode states (a saved set of hidden parts plus explode steps, picked by name for
    a view) are made and kept in the drawing editor first. sparkCAD's viewer shows them later (ADR-105 stays: one
    3D viewer; the editor's 3D window is an editing tool, ADR-129).
  - BOM link: every part in every view, exploded views included, links to its BOM row. Balloons take their item
    number from that row (they store the BOM key, never a typed number; ADR-089, ADR-100), so renumbering or a BOM
    change moves the numbers on every sheet.
  - Branch habits here follow workstation D-2026-12-12-branch-delete-by-mode (X3): feeder branches into
    `feat/claude/drawing-pack` are deleted after they merge; the integration branch is kept and reused (ADR-113).
- Rejected: building named states in sparkCAD's viewer first (the editor is where the engineer makes the drawing).
- Reopen if: sparkCAD's viewer must show the engineer's named states before the editor has them.
- Built (2026-12-12, check first): before this, nothing tied a clicked part to its BOM row. Only the first build's
  auto balloons on the trimetric view found rows (by name); the editor could not place a balloon on a part, exploded
  views had no balloons, and a leader tip stayed on the paper when a view moved.
  - Part under the cursor (`sheet2d/partpick.py`): engine solid i is the same part in every view, exploded views
    included (the planner's p<i>, ADR-123). A flat-colour picture of the view (one colour per solid, from the owned
    mesh `vieweng.owners`) says which solid is at a sheet point; exploded views move each solid by its steps first.
    Cached per model, direction, moves and shown parts.
  - BOM row: each BOM row keeps the component names it rolled up (`names`, from bom.json `component_name`); a solid's
    cleaned STEP name finds its row by those names, then by `name:` key or description. A part with no row gets no
    balloon and the editor says why (no typed numbers, ADR-089).
  - The balloon stores its BOM key (number from the row, ADR-100) and a link `{view, solid, u, v}`: the point on the
    part in the view's own frame, without the explode move. The leader tip is worked out at draw time, so it follows
    a view drag, a scale change and new explode steps. "Add balloons" (view tools) is the editor action: click parts in
    any standard or exploded view; the bubble goes to a free spot off the parts, the BOM and the other balloons; click
    a balloon then Delete removes it. Section and detail views say "balloon the parent view" (not built).
  - Hide/show: the 3D explode window (ADR-129) hides parts (eye in the parts list, Hide selected or H, Show all or
    Shift+H). Hidden parts are not drawn in the view, get no explode line and are not in its part picture. They are
    kept by index and by cleaned name, so they stay hidden over a model change (`exploded.carry_edits`).
  - Named explode states: "Save as new state" in the 3D window keeps a name, the steps, hidden parts, line picks and
    line mode in the drawing (`properties.explode_states`, so it goes to the vault with the drawing). The side panel
    lists them under "Saved explode states": drag one onto the sheet or double-click it for a view, 3D edits it,
    Rename, delete (its views stay as plain exploded views). A view made from a state is linked to it; editing the
    state draws every linked view again (one undo step). A model change re-plans states first, then their views.
  - Tested in the browser 2026-12-12: FH-200 10 balloons, AOI (1,087 parts, 166 rows, 1:8) 12 balloons, every number
    matched its BOM row, about 0.1 s a click on FH-200 and 0.3 to 0.5 s on AOI after a 10.6 s first read. States:
    hide, save, second view from the state, edit the state, both views redrawn, on FH-200 and AOI.
- Since 2026-12-25 (found in work Fusion on ASY-0029 and ASY-0052: one block moved 25 mm, Rebuild, and its balloon's arrow stayed where the block had been): a balloon goes by its part, not by
  a spot. Its record keeps the part's place in the file and a point on it, and both can change with the model. So each time a view gets new lines, in an exploded view when its new plan is
  drawn, `partpick.rejoin` looks which part is under each arrow. One that is not on its own BOM item goes to that item's best spot. Its bubble, when the program placed it, goes
  along to a free spot, and so does one that a part now covers; a bubble the engineer placed or dragged keeps its distance from its arrow, and takes a free spot only when a part or the
  edge of the paper is there. The picture of the parts is centred on what shows: before, one end of an exploded view could be cut off it and count as free paper. All in the Rebuild's one undo step. A part that does not show in the view any more: a line in Checks, never a silent arrow.
  Fixed the same day: when the exploded view's own middle moved with the parts, a bubble the engineer had placed ended up that much off its spot (12 mm in the test). And Checks asked to pick a balloon again that was on its part.
  Tests: `tests/test_balloons_follow_parts.py`.

## ADR-132: Read-only users get nothing in the drawing editor; they view and download drawings in sparkCAD (2026-12-12, Daniel; replaces ADR-130 and ADR-128's view-only mode)
- Status: Accepted (built on `claude/project-thread-rdv8jw`, PR into `feat/claude/drawing-pack`).
- Daniel (2026-12-12): "Read only users shouldn't be able to do anything in the drawing editor so there's no reason
  they should even be using it. That's compliance risk."
- Decision: only a sparkCAD Engineer gets past the editor's sign-in card. A Read-only login is treated like no access:
  the card shows "The drawing editor is for sparkCAD Engineers. View and download drawings in sparkCAD." and a link
  to sparkCAD (the vault URL from `vault.json` + `/spark_cad/`); nothing of the drawing loads (no sheets, no PDF,
  every `/api/` read and every command refused with 403), and no token is kept for a non-Engineer. The view-only bar,
  the `edit` classes and `access.VIEW_COMMANDS` are deleted (one path). Read-only users view, download and print
  released drawings and files in sparkCAD, which they already can (checked on staging 2026-12-12).
- Supersedes: ADR-130; ADR-128's "Read-only: view only" line. ADR-128's sign-in, 12 h limit and Fusion hand-over stand.
- Reopen if: someone other than an Engineer needs the editor for a job sparkCAD cannot do.

## ADR-133: The Fusion Desktop app lock now lives in handbuilt-cad (2026-12-12, Daniel; first written 2026-12-10 in an unpushed workstation-core 7759ae2 refresh)
- Status: Accepted
- Context: ADR-054 points at the workstation `fusion-desktop` lock and AGENTS.md at workstation
  `instructions/projects-AGENTS.md` section 5. Workstation D-2026-12-09-app-locks-moved-out moved both app locks
  (Fusion Desktop, harness.design) to the handbuilt-cad plugin and dropped that section. The 12-10 refresh that
  recorded this (then numbered ADR-118) was never pushed; the work-PC cleanup on 2026-12-12 found it (Daniel's pick:
  keep what newer workstation-core installs do not cover, drop the rest).
- Decision: The ADR-054 rule is unchanged (take `fusion-desktop` before a script run in the Fusion app or driving the
  app, check in every 10 min, release when done). Only its home moves: handbuilt-cad `CAD-RULES.md` "App locks",
  tool `tools/app-lock/app-lock.ps1`. AGENTS.md also gets the two question rules from that refresh (the ⭐ marker,
  clear-winner picks), which the later 6da010d install did not carry into AGENTS.md.
- Rejected: keeping the dead workstation pointer.
- Supersedes: the lock location in ADR-054 (its rule stays).
- Reopen if: the lock moves again or handbuilt-cad drops it.

## ADR-134: Every BOM cell is locked to the part files except MFR P/N; a model change refreshes the BOM (2026-12-12, Daniel; replaces K1 and N4's "any cell editable")
- Status: Accepted (built on `claude/project-thread-37yzkw`, PR into `feat/claude/drawing-pack`).
- Daniel (2026-12-12): "Lock all cells in the bom from direct edits except the mfr part number field. There's no
  reason to edit anything else. The mfr part number is optional so it'll only populate if that property is saved for
  a part, otherwise it'll be blank. All other cells should be tied to the part files data and not editable." Why:
  "This forces engineers to use the correct parts in any model": a BOM error is fixed in the model, never on the
  drawing.
- Decision:
  - ITEM, QTY, PART NUMBER, DESCRIPTION, MATERIAL / FINISH (and the shown flag) come from the part files only.
    `edit_bom_row` refuses them with "locked to the part file: change it in the model, then click SR Drawing";
    `add_bom_row` on an existing row cannot change them. The typed CSV BOM loader (`load_bom_csv`) is deleted (one
    path: rows come from the model, `generate_sheet.model_bom_rows`).
  - MFR P/N is the one typed cell. Its linked value is the N4 rule (ADR-088: a bought part's own Fusion part number,
    else blank). An engineer types it in the BOM item panel; the row keeps the part's value beside it
    (`mfr_linked`, `mfr_edited`). The editor shows a blue * after a typed MFR P/N (screen only; the PDF prints the
    value without a mark) and the row's right-click menu has **Reset to linked**. Typing the part's value back is a
    reset.
  - Model changes (SPEC step 8, BOM part): when the editor opens a drawing beside a Fusion read of the same design
    (same part number, or the drawing was made in that read), every locked cell is refreshed from the read
    (`refresh_bom`). Rows match by component name, then row key, then part number, so they keep their key and balloons keep following them
    (ADR-131). Item numbers stay, except that a removed row's gap is closed (1..n again; balloon numbers follow). Typed MFR P/N stay; the part's new value goes beside them.
    New parts are added at the end, parts gone from the model are removed with their balloons.
    Each added, changed or removed row is flagged: green or orange tint on the sheet (screen only), a "BOM changes
    from the model to check" list in the BOM panel saying what changed, and **Mark checked** in the right-click menu.
    The drawing's recorded STEP fingerprint (`drawingfile.check_fingerprint`) adds "Model changed since this
    drawing was saved". A refresh is not an undo step: the BOM always follows the model.
  - Rows from the model now key a part with no part number by its component name (`name:<component>`), not by its
    place in the list, so a refresh finds them again.
  - No new toolbar button or dialog: the MFR box sits in the existing BOM item panel and the right-click row menu
    is the one Daniel asked for in N4.
- Supersedes: K1 (asterisk + relink on any edited cell) and ADR-088's "every cell stays editable"; ADR-002's spec-file
  override.
- Left open: the views are not redrawn from the new model when an old drawing is reopened (SPEC step 8 views part,
  still a GAP); a drawing opened from the vault without a Fusion read is not refreshed (no model data beside it).
- Reopen if: a BOM cell other than MFR P/N must legitimately differ from the part file.

## ADR-135: Dimensions and notes are tied to the model; smart dimension tool; units from the model; views updated in place on a model change (2026-12-12, Daniel X6a)
- Context: a dimension was two sheet points. Changing a view's scale moved the view but not its dimensions, and
  the value was read off the paper at the new scale (FH-201: 80 read 40 at 2:1). There was no click-and-snap
  dimension tool, no hole, chamfer or fillet notes from the model, units were always mm, and a model change could
  not update the views in place (SPEC step 8, GAP). Daniel X6a (2026-12-12): anchor every dimension and note to
  model geometry, a smart dimension tool that snaps to edges, corners, circles and arcs in every view type and
  recognises threaded, clearance, counterbore, countersink, blind and through holes, chamfers, fillets and hole
  centres with ISO symbols; units inherited from the model with an optional alternate unit per dimension; views
  updated in place on a model change, attached notes kept, lost ones flagged. X6a is Daniel's OK for the new
  editor tool (ADR-072).
- Decision:
  - Anchors (`sheet2d/anchors.py`): a dimension's two points, a hole callout's, balloon's and note flag's leader
    tip and a centre mark store the model point they touch in the view's own model units (corner with its edge
    directions, circle or arc centre and radius, a point on an edge, a bare point) plus the view placement they
    were drawn at. After every command, every render and every editor edit the paper points are put where the view
    now shows them (`reanchor`): a view moved, rescaled or redrawn carries its notes. Text spots move with their
    view; a length dimension's offset stays paper mm. Old sheet-point dimensions bind to the view they touch when
    placed or moved (`place_dimension` with `view`; `free` keeps a paper-only one). Detail circles and section cut
    lines follow their parent the same way.
  - Values: a dimension tied to the model reads its true model length from its anchors, at any scale and in
    detail views; a pictorial view (isometric, trimetric, exploded) only takes a length along a model axis.
  - Smart dimension (`sheet2d/smartdim.py`, commands `smart_dimension`, `snap_at`, `move_annotation`,
    `set_dimension_units`, `place_center_mark`): one pick on a hole makes its callout, on a circle a diameter, on
    an arc a radius (R, a fillet when tangent to both lines), on a short 45 degree cut between square edges a
    chamfer note (C2, or 2 X 30 degrees), on an edge its length; two picks make a distance (edge to edge, point to
    edge, centre to centre), horizontal, vertical or aligned by where the text goes. Diameters and radii add an
    ISO 128 centre mark. The editor's **Smart dimension** button (Dimensions panel) lights the target under the
    mouse and names it; Shift+click puts the text on a line; Esc stops. Dimensions and hole callouts are selected
    and dragged by their text, deleted with Delete.
  - Holes come from the model (`vieweng/features3d.py`: `vieweng.holes` plus modeled threads from XQ): ISO notes,
    `M6x1 - 6H ↧ 12` with the tap drill line, `⌀6.6 THRU`, `⌴ ⌀11 ↧ 6.5` (counterbore, FAR SIDE when it is), `⌵ ⌀12.4
    X 90°` (countersink), `4X` for the matching holes of the view. ⌴ and ⌵ are drawn as lines (`symbols.py`): the
    sheet font has no glyph for them. The first-draft hole callouts (ADR-121) use the same symbols. Cosmetic
    threads are not in the STEP: a plain hole is never guessed to be tapped (rule 21a). [2026-12-22, ADR-172: the
    add-in now reads them from Fusion.]
  - Units (`sheet2d/units.py`): the drawing's units come from the model, never assumed: Fusion's design unit
    (`FusionUnitsManager.distanceDisplayUnits`, read by the add-in into `occurrences.json`), else the STEP file's
    length unit. mm, cm and m draw in mm; inches and feet in inches (3 decimals, ASME leading zero dropped, as the
    tolerance block says ASME Y14.5). A model whose unit cannot be read keeps mm and the drawing check says so.
    Lines stay model mm; values convert when printed. Any dimension can add an alternate unit in brackets, ISO
    style (`25.30 [.996]`), with its own decimals, in the Dimensions panel.
  - Model change (`sheet2d/modelchange.py`, command `update_views`, SPEC step 8): when the editor's model is not
    the one the views were drawn from, a banner offers **Update views**. Every view is drawn again from the new
    model where it stands (centre, scale, display, quality, tangents, links kept); sections are cut again; detail
    views follow; exploded views wait for the planner's new plan. Each anchor is found again: kept (same spot),
    moved (the same kind of geometry, nearest within a quarter of the view, nothing else nearly as near, and not
    a feature that was already there before the change) or lost. Smart hole callouts re-read size and count. Lost
    notes are outlined orange in the editor, listed under Drawing checks, and Save to vault refuses the drawing
    until each is picked again or deleted. One undo step, old lines included.
  - The editor reads the model's holes in a spawned process (the STEP reader is not safe beside another read in
    one process; a thread crashed the test run).
- Proof (renders `renders/2026-12-12-dims-anchors/` in project files, `docs/RENDER-LOG.md`): FH-201 at 1:1 and 2:1,
  FH-200, AOI and RTR V2 at two scales, values unchanged and dimensions on their edges; FH-201 model change (a hole
  filled, a hole moved 4 mm, one of nine holes filled): filled = lost and flagged, moved = followed, 9X became 7X,
  centre distance 25.30 became 29.28. The AOI STEP is in inches: its drawing now dimensions in inches.
- Left open (BACKLOG 2026-12-12): clicking SR Drawing on a design that already has a drawing still makes a new
  drawing; it should open the existing one with the fresh STEP so the banner offers the update (needs the vault
  lookup). Angle dimensions, ordinate and baseline sets, and tolerance editing per dimension in the panel.
- Supersedes: SPEC step 8 "GAP: re-attach method unproven" and SPEC GAP "annotation re-attach after a model change".
- Changed by ADR-137 (2026-12-13): the tool now picks like SOLIDWORKS (one pick only for a feature's own dimension,
  a plain edge waits for a second pick, angles, arc conditions, a live preview, Esc undoes a pick).

## ADR-136: Save to vault sends the drawing's named explode states with their 3D copy; sparkCAD's viewer plays them (2026-12-12, Daniel X4a "editor first, sparkCAD viewer later"; format picked by Claude as the clear winner)
- Context: ADR-129's edits and ADR-131's named explode states lived in the drawing only. sparkCAD's 3D viewer
  played the server's own plan, so the floor never saw the engineer's explode. Part ids differ between the server's
  view copy and the engine's copy, so a plan made on one cannot be played on the other.
- Decision:
  - Save to vault adds two files to the package when the drawing has at least one explode state planned on this
    model (`drawing_editor/explode_export.py`): `<name>.explode.glb` (role `explode_copy`: the engine's view copy,
    `vieweng/explode_copy.py`, one node per engine solid, part `p<i>` = solid i) and `<name>.explode-states.json`
    (role `explode_states`). Both carry `made_from` = the STEP fingerprint like every made file. States planned on
    another version of the model are left out; if none is left, or the copy is not ready, nothing is sent and the
    Save to vault message says why.
  - States file, schema `sparkcad-explode-states` version 1: `{schema, version, copy, copy_sha256, step_sha256,
    parts, planner, states: [{id, name, line_mode, hidden, picks, blocks, plan: {offsets, paths, holds}}]}`.
    `plan` is sparkCAD's `explode-file.ts` StoredPlan (steps in mm along model axes, in order, adding up to the
    offset; hidden parts have none). `hidden` lists every part the state does not draw; `picks` are the engineer's
    explode-line picks; `blocks` are subassemblies whose lines are drawn as one. The same text is recorded in IAP
    `docs/spark_cad_design/DECISIONS.md` and read by IAP `viewer3d/data/engineer-states.ts`.
  - sparkCAD stores them as ordinary rev files (no new table or migration): they follow check-out, rev and release
    like every vault file and are part of what the approvers see. The viewer prefers the pair when the same upload
    holds a STEP whose fingerprint equals `step_sha256` and a copy whose sha256 equals `copy_sha256`; it then opens
    the copy and lists the states (by name) in its explode picker, the first one shown on open. Otherwise it keeps
    its own plan. The viewer never edits a state.
- Why this way: the copy and its plan travel together, so ids always match; ordinary files need no vault change and
  are controlled by the rev like the drawing they come from; the plan format is the one sparkCAD already reads.
- Supersedes: BACKLOG 2026-12-12 lines "ADR-129: the 3D explode window's edits live in the drawing only" and
  "ADR-131, IAP side" (closed when the IAP viewer side merges); SPEC GAP "the edited explode and named states in
  sparkCAD's viewer".

## ADR-137: Smart dimension picks like SOLIDWORKS: one pick shows only a feature's own dimension, two picks a distance or angle, a live preview, Esc undoes a pick (2026-12-13, Daniel)
- Context: ADR-135's tool made a dimension from one pick on anything (an edge gave its length at once) and showed
  nothing until it was placed. Daniel 2026-12-13: "Rather than one click on a feature it should let you choose one
  point then another. Clicking on a hole or round feature starts with the smart dim showing for the feature,
  unless you select a second point or hole", so a hole, centre to centre between holes, or a hole's position from a
  vertex, wall or point; and "Selecting an edge, point or wall shouldn't do anything until you select a second.
  Unless you're selecting a chamfer, fillet, radius, or hole." He asked to match SOLIDWORKS Smart Dimension.
- SOLIDWORKS behaviour used (help.solidworks.com 2025: "Dimensioning a 2D Sketch", "Creating Angular Dimensions
  Between Two Lines", "Locking Dimensions", "Changing the Way the Distance is Measured", "Creating Circular
  Dimensions"; SOLIDWORKS tech blog 2020-03 on arcs and circles): the type comes from what is picked; the place
  the text goes decides point-to-point, angular and circular types; Esc undoes the last pick; the dimension snaps
  to the nearest orientation as the pointer moves and is semi-transparent while placed; right-click locks it; two
  lines (or a line and a model edge) make an angle whose side follows the pointer; two parallel lines a distance; a
  point and a line the square distance; a distance to an arc or circle goes to its centre by default (arc condition
  Center, with Min and Max per end, Shift-pick for the near side).
- Decision (`sheet2d/smartdim.py`, `sheet2d/anchors.py`, `sheet2d/canvas.py`, editor `static/editor.js`):
  - First pick on a hole, circle, arc, fillet or chamfer: its own dimension (hole callout, diameter, R, C note) shows
    at once as a live preview on the pointer; a click on empty sheet places it; a pick on a second item turns it into
    a distance. A circle's centre point counts as the circle. `snap_at` says `alone: true` for these.
  - First pick on a plain edge, corner or point: nothing shows; the engine refuses one pick on them. The same edge
    picked twice is its length (SOLIDWORKS takes a line's length from one pick; Daniel's rule wins here).
  - Two picks: two straight lines that are not parallel make an angle (`measure: angle`, new): an arc round the
    corner across the side the text is on, arrows on both lines, extension lines where an edge stops short, the value
    from the model edges; dragging the text across a line measures that side (`bis`, a model direction, kept so a
    redrawn edge with its ends swapped keeps the side). Flat views only. Anything else is a distance, horizontal,
    vertical or aligned by where the text goes (ADR-135), or locked with right-click (`orient`, `side_at`).
  - Arc conditions: each round end of a distance is `center` (default), `min` or `max`, moved by its radius along the
    direction measured (`anchors.cond_points`); Shift on a circle pick sets `min`; the Dimensions panel's First end /
    Second end lists change it (`set_arc_condition`). The value and the extension lines follow.
  - `smart_preview` (read only, no undo step) runs the same command on a copy and returns the SVG of what a click
    would place; the editor draws it at 55 % opacity while the pointer moves. Ctrl+click places on a line (Shift
    moved to the arc condition, as in SOLIDWORKS). Esc drops the last pick; with nothing picked it stops the tool.
  - Kept from ADR-135: model anchors, true size, units and alternate units, ISO hole notes, pictorial-view rules.
- Proof (`docs/RENDER-LOG.md` 2026-12-13, project files `renders/2026-12-13-smartdim-two-picks/`): the real editor in
  Chromium on FH-201, FH-200, AOI and RTR V2: a plain edge waits, a hole previews its callout, hole to hole, hole
  from a corner, hole from a wall, an angle; no page errors. Tests `tests/test_smartdim_two_picks.py`.
- Not built (BACKLOG 2026-12-13): midpoint picks, arc length, three-point angles, a circle shown as a linear
  diameter by placement, dragging an end handle to another min/max spot.
- Supersedes: ADR-135's "one pick ... on an edge its length" and "Shift+click puts the text on a line"; BACKLOG
  2026-12-12 "angle dimensions".

## ADR-138: One SR Tools package: SR Export, SR BOM and SR Fastener join this repo; one install switches on all four (2026-12-14, Daniel)
- Status: Accepted
- Context: Daniel 2026-12-14: "Everything we use needs to be included in a single package so that my other engineers
  can install it." Engineers had to clone four repos and link four add-ins, and SR Drawing stopped with "SR Export
  add-in not found" when the separate sr-export clone was missing (it writes the hidden `bom.json`, ADR-029). The
  CAD rules require SR Fastener for every fastener, and its part number and finish feed the drawing BOM. Daniel's
  pick on the bundling card: "One SR Tools package".
- Decision:
  - sr-export, sr-bom and sr-fastener are merged into this repo with their full git history (as ADR-065 did for
    sr-drawing-pdf): add-in folders `SRExport/`, `SRBom/`, `SRFastener/` at the root beside `SRDrawing/`; tests in
    `tests/addins/<srexport|srbom|srfastener>/` (each run in its own pytest process by `tools/check.py`, since each
    has its own `fake_fusion` and `test_panels`; the main suite skips `tests/addins/`); SR Fastener's catalog builder
    in `tools/srfastener/` (its catalog check moved into `tools/check.py`; `.claude/sot.json` entry); smoke scripts in
    `dev/sr*/`; docs, decisions and READMEs in `docs/addins/<repo>/`; old STATE and BACKLOG in `archives/addins/`.
    Their agent rules are folded into `.claude/rules/addins-bundled.md`; their old repo files (CI, rules copies,
    profile, LICENSE, pull.cmd) are dropped and stay in history. The three repos are archived, read-only.
  - One install: engineers clone this repo and link only `SRDrawing` in Fusion. On start SR Drawing adds SR Export,
    SR BOM and SR Fastener from the same clone to Fusion's Scripts and Add-Ins list, sets them to run on startup and
    runs them (`SRDrawing/bundle.py`, Fusion's `Scripts.addExisting`, `Script.isRunOnStartup`, `Script.run`). A
    copy of the same add-in linked from another folder (an old separate clone) is stopped and its run on startup
    turned off, so nothing loads twice. Fusion refuses to unlink those old entries through the API ("script is not
    linked"; work PC 2026-12-14), so they stay listed, off. Checked live on the work PC 2026-12-14: the packaged
    SR Export, SR BOM and SR Fastener run from the clone, the old clones' entries are off.
  - SR Drawing writes `bom.json` only through the SR Export beside it in the package (`lifecycle_fusion.bundled_srexport`).
    The old search (settings folder, `SREXPORT_DIR`, the sibling sr-export clone, Fusion's AddIns folder) is deleted:
    one path per result.
  - Each add-in keeps its own one button on the SR Tools tab (ADR-071, ADR-072) and its own `sr_fusion_common/` copy,
    so each folder still loads straight from the clone.
- Rejected: copying only SR Export's sidecar code into SR Drawing and keeping three separate installs (Daniel's card
  option b); leaving four repos (option c); an installer the engineer runs by hand (ADR-092).
- Dev-only tools (Fusion360DevTools, FusionAPIReference) are not in the package: Daniel picked "list only, install by
  hand" for them (docs/REFERENCES.md "Tool sweep picks").
- Supersedes: the separate install of sr-bom, sr-export and sr-fastener in AGENTS.md and
  `skills/fusion-addin-install`; the sr-export search order in `lifecycle_fusion.srexport_candidates` (deleted);
  sr-fastener's `docs/TEAM-FUSION-ADDINS.md` TL;DR (four clones, four links).
- Reopen if: Fusion stops honoring `Scripts.addExisting` for a folder outside its AddIns path, or an engineer PC must
  run one of the three without SR Drawing.

## ADR-139: The vault's PDF carries no "DRAFT n, NOT RELEASED" mark (2026-12-14, Daniel W7a)
- Status: Accepted
- Context: the W9a staging walk-through (2026-12-14) released FH-200 as ASY-0004 Rev A. The release stamp put REV "A"
  and APPROVED BY "AT 2026-12-14" in the title block, but the same PDF still printed "DRAFT 1, NOT RELEASED" in the
  title block's top band and as a grey diagonal watermark. The engine bakes the mark into the PDF at Save to vault, the
  release stamp (IAP `stamp.ts`) only adds text and cannot remove it, and the editor has no control that clears it
  (`set_draft` is a command only). Daniel picked option a on W7: "Vault PDFs carry no DRAFT mark".
- Decision:
  - Save to vault makes its PDF, and the stamp map saved with it, from a copy of the drawing with the draft number
    cleared (`Session._save_to_vault`). The `.srdrawing` the vault keeps still holds its draft number.
  - `engine_cli reexport` (the server's re-export) also clears it unless the request says `"draft": true`.
  - The editor's own Export PDF always carries the mark (Daniel Z1b, 2026-12-14: "handy to make physical copies to check
    drawings in process"), even when the drawing has no draft number (it then prints "DRAFT 1"). Drafts are saved
    only in the vault.
  - sparkCAD already shows Draft or Approved per file, and the blank REV and APPROVED BY boxes show an unapproved
    sheet, so the vault PDF needs no mark of its own.
- Consequences: without the draft band the sheet has 7 mm more room above the title block (`model.py`), so tables and
  the title block sit 7 mm lower in the vault PDF than on screen while a draft number is set. Stamp boxes follow
  because the map is made from the same cleared copy. The vault PDF is made by the editor on the engineer's PC at
  Save to vault, so it reaches staging when an engineer pulls main; the server engine's `reexport` (which also clears
  the mark) matters only once a server job calls it, and then needs an engine release (v0.2.1) and the IAP pin.
- Reopen if: Daniel wants unapproved vault PDFs to say draft again (then the server must re-make the PDF at release,
  option b of W7).

## ADR-140: The editor draws section views like SOLIDWORKS: cut line tool with live preview, stepped cuts, each cut line's own look (2026-12-14, Daniel f1a; builds ADR-117)
- Status: Accepted. Daniel, 2026-12-14 (f1a): features SOLIDWORKS has are in scope without asking him; the
  coordinator's build list put the section view tool first. This is his OK for the new editor tool (ADR-072); it is
  inside the editor's View panel, not a new toolbar button.
- Context: ADR-117 cut sections from the model but only a command could place one, and a cut of 3+ points used its
  first and last points only.
- Decision:
  - View panel, on a selected view (not exploded or detail): **Horizontal**, **Vertical** (one click; the cut runs
    across the whole view), **Auxiliary** (two clicks, any angle, Shift for 15 degree steps) and **Stepped** (click the
    corners; legs and jogs alternate square to each other; double-click or Enter ends it; the first and last legs run
    out past the view). Clicks snap to hole centres and corners (`snap_at`). Esc takes back the last point, then
    stops. A live preview shows the cut line, arrows, letter and the section's frame.
  - Placing: the pointer's side decides the arrows. Third angle: the section goes on the side it is seen from, so
    the arrows point away from it; first angle: toward it (ASME Y14.3; SOLIDWORKS does the same). F flips them
    (SOLIDWORKS Flip direction). The section lines up with its parent along the arrows; Ctrl places it anywhere. It
    gets the next free letter, is cut from the model at once and its frame fits its lines. Without the model the
    tool says it needs the model. Editor commands `add_section_view`, `set_section` (one undo step each).
  - A selected section shows **Arrows** (two buttons, one per direction, named by where they point), **Letter**
    (unique on the drawing), **Arrow size**, **Letter height**, **Cut line** style and **Edit cut line** (draw it again).
  - Stepped cut in the engine (`vieweng.xq.render_section` `profile`, `sweep`): the cutter is the cut line swept
    along the parent's line of sight, so each leg cuts on its own plane; every leg's face is hatched, and the line
    where the planes step is left out (ASME Y14.3, ISO 128-44). The arrows are square to the first leg.
  - Each section's `mark`: `arrow` (1.5 to 10 mm, default 3), `letter` (2 to 10 mm, default 3.4), `line`:
    `chain` (thin chain, thick ends and a thick mark at each step; default, ISO 128-44 / ASME Y14.3), `ends` (thick
    ends and steps only, ISO simplified) or `thick` (thick chain all along, ASME Y14.2). Only changed values are
    kept. The PDF and the screen draw from the same item list, so they match.
- Not done: aligned (revolved) sections, half and broken-out sections; the section does not stay locked in line with
  its parent after it is placed (it is a free view, like a SOLIDWORKS view with alignment broken).
- SOLIDWORKS behaviour used (help.solidworks.com 2025: "Section View PropertyManager", "Section View Assist").
- Tests: `tests/test_section_tool.py`.

## ADR-141: Rich-text notes with symbols and a model-tied leader, drawn the same on screen and in the PDF (2026-12-14, Daniel f1a)
- Status: Accepted. Daniel, 2026-12-14 (f1a): SOLIDWORKS features are in scope without asking; notes were second on
  the coordinator's build list. The tool sits in the editor's side panel (ADR-072), not a new toolbar button.
- Context: the editor had only the general notes block and balloon/dimension text; engineers could not add their own
  formatted note with an arrow to a feature.
- Decision:
  - Side panel **Notes > Note**: click where the note's top-left goes, then click an edge for its leader, or press
    Enter/right-click for a note with no leader. A small text box opens with **B**, *I*, U, superscript, subscript,
    bullets, text size and symbol buttons: diameter, plus-minus, degree, counterbore, countersink, depth, square and
    centreline (SOLIDWORKS Note PropertyManager "Text Format" and "Add Symbol"). Double-click a note to edit it; drag
    to move it; Delete removes it. A selected note has Height, Width (0 = no wrap), Edit text, Leader on/off, Delete.
  - The note is stored as paragraphs of runs (`text`, `b`, `i`, `u`, `sup`, `sub`), not HTML. The engine
    (`sheet2d/richtext.py`) lays it out into the same item list the screen and the PDF both draw, so they match;
    italic is a 12 degree slant in both. Counterbore and countersink are drawn as lines (the font lacks them,
    `symbols.py`).
  - The leader tip snaps to a model edge and is tied to it like a dimension (ADR-135, `anchors.py`): it follows the
    view when the view moves or the model changes; a lost edge shows the note in the lost colour. Arrowhead on an
    edge, dot on a face point (ASME Y14.2). The leader leaves the note's nearer side with a short shoulder.
  - Commands `place_text_note`, `move_text_note`, `delete_text_note`; each is one undo step. Engineers only (ADR-128).
- Not done: multiple leaders per note, balloon-style borders, hyperlinks and linked properties in notes.
- SOLIDWORKS behaviour used (help.solidworks.com 2025: "Note PropertyManager", "Notes Overview", "Formatting Toolbar").
- Tests: `tests/test_rich_notes.py`.

## ADR-142: The 3D explode window's "Use this angle" and a move-and-rotate handle on parts (2026-12-14, Daniel f1a; builds ADR-129)
- Status: Accepted; the turning half is withdrawn by ADR-147 (parts never turn). Use this angle and the move arrows stay. Daniel, 2026-12-14 (f1a): SOLIDWORKS features are in scope without asking; item 3 of the
  coordinator's build list. Both live inside the existing 3D explode window (ADR-129), no new toolbar button (ADR-072).
- Context: an exploded view could only be drawn from a standard view or a direction picked from a list, not the angle
  the engineer had turned the 3D window to; and parts could only move along an axis, not turn (SOLIDWORKS Explode
  PropertyManager has a triad with arrows and rotation rings).
- Decision:
  - **Use this angle** (window top bar, a view only, not a saved state): keeps the window's viewing direction and up
    in model axes at that click; **Done** sends it as `angle` with `set_explode_steps`, and the view is drawn from that
    direction (`project.direction_name`: a standard view when it matches, else a `dir|` direction) in the same undo
    step. The engine draws true lines from that direction; the window's perspective does not matter.
  - **Handle** on the selected parts (SOLIDWORKS triad): drag an arrow to move along that model axis (one step, as a
    part drag does, ADR-111); drag a ring to turn the parts about that model axis, each about its own centre (SOLIDWORKS
    "Rotate about each component origin"), 1 degree steps, Shift 15, Esc cancels. Each turn is one window undo step.
    **Turns** lists the first selected part's turns; **Clear turns** takes them off.
  - Each turned solid gets `explode.turns[solid] = {at, r}`: `at` its own centre (assembled, model mm, from the window's
    copy) and `r` a list of [axis, degrees] applied in order before its steps. A turn about the same axis as the last
    adds to it; whole turns drop out. The engine (`vieweng.xq.render_exploded`, `_turn_trsf`) turns the B-rep the same
    way, so the sheet's lines are exact. Turns join the view's signature and cache key, are kept with hand edits over a
    model change (matched by part name, ADR-129) and travel with saved explode states. Explode lines still start at
    the part's box centre, which a turn about that centre does not move.
- sparkCAD's viewer (ADR-136 file pair): each state in `<name>.explode-states.json` carries
  `turns: [[part id, {at, r}], ...]` for its drawn, turned parts (optional; the version stays 1, so an older viewer
  plays the steps only). sparkCAD's viewer turns each part about `at` by the same list, scaled by the explode slider,
  so a state looks the same there as on the sheet (IAP PR #240).
- Not done: turning about the handle's own centre for a group; typing an angle.
- SOLIDWORKS behaviour used (help.solidworks.com 2025: "Explode PropertyManager", "Exploding Assemblies with the
  Triad", "Rotate Components in Explode Views").
- Tests: `tests/test_explode_angle.py`.

## ADR-143: Title block defaults: units follow the model; DESCRIPTION; one value size; no surface-finish line (2026-12-14/15, Daniel)
- Daniel's pinned comments on the HB-versus-SR and before/after title-block renders, applied to the template (not to the sample file):
  - **Units follow the model, never fixed (2026-12-15, replaces "inches by default").** `units` starts blank and is set
    from the model by `set_drawing_units` (ADR-135: Fusion's design unit, or the STEP file's). The UNITS box reads
    `inches` or `mm` from that property; the tolerance note's `DIMENSIONS ARE IN ...` line and the tier decimals
    follow it. A model whose unit cannot be read leaves the box blank, the note without a unit line, and the drawing
    check (and Save to vault) says so. Only the math falls back to the engine's mm; nothing shows a guessed unit.
  - **Tolerance rows match their decimals.** Block tiers are `.X ±.1`, `.XX ±.01`, `.XXX ±.005` (inches) and
    `X.X ±0.2`, `X.XX ±0.05`, `X.XXX ±0.005` (mm); no whole-number row. Angles ±1°. Every value stays editable
    (`set_tolerance_tiers`). The values are the coordinator's pick on Daniel's say-so; change them in `DEFAULT_TIERS`.
  - **No surface-finish line on any template.** The note is units, tolerances and the ASME Y14.5 line only.
  - **Labels:** TITLE is now DESCRIPTION; DRAWN is now DRAWN BY; the PROJECTION word is gone (the symbol and 3RD ANGLE
    say it).
  - **Description never repeats the part number (2026-12-15):** when the part number box has a number, a number the
    design name starts with ("FH-200 Filament Holder Assembly") is left out of the description
    (`generate_sheet.description_of`). Without a part number the name stays whole.
  - **Source (2026-12-15):** SOURCE shows the model's full file name as Fusion has it, with `.f3d`, minus Fusion's
    ` v12` version suffix (`generate_sheet.source_file_name`); not the name of the STEP copy the flow exports.
  - **Material:** an assembly shows SEE BOM; a part shows its Fusion material (the component's `material`).
  - **Fonts:** one value size (`VALUE_H` 3.2) for every box, the title larger, the part number always bold, the
    source file name smaller (`SOURCE_H` 2.2). `formats.value_size` is the one place that decides.
- Vault company formats saved before this change keep their own labels; they pick up the new text and sizes when
  re-saved from the built-in format. HB's own template is a different repo and is unchanged.
- Open: the company logo (image upload or plain text) is asked of Daniel; not built here.
- Tests: `tests/test_title_block_signoff.py`, `tests/test_details_tables_tiers.py`; fixtures that make a drawing
  without a model now set the unit explicitly.

## ADR-144: Agent helpers in the drawing editor, and a small MCP server over them (2026-12-14, Daniel f1a)
- Context: the coordinator's build list (item 4) asks for helpers an AI agent can drive the editor with: apply a batch
  with dry run and undo, query the sheet with stable ids, render a sheet, check the drawing, then an MCP server.
  SOLIDWORKS has the same idea as its API and macros (help.solidworks.com 2025: "SOLIDWORKS API Help", "Recording
  and Playing Back Macros"): scripts drive the same document the user edits, and a macro's changes undo with Edit >
  Undo. So, per Daniel's f1a rule, it is built without a question.
- Decision:
  - Four editor commands in `drawing_editor/agent.py`, run by the session like every other command, so the sign-in
    (Engineers only, ADR-128/132), the locked BOM (ADR-134) and every command's own checks still apply. No new button,
    menu or dialog (ADR-072).
  - `agent_apply`: up to 200 `{name, args}` commands in order, as ONE undo step (the batch never trims the undo list
    halfway; it is trimmed once after). The first failing command stops the batch and nothing of it is kept;
    `dry_run` runs it and puts the drawing back, view lines included. Undo, save, open, vault, sign-in, export and the
    agent commands themselves cannot run inside a batch.
  - `agent_query`: summary, views, a view's geometry (corners and centres, circles and arcs, straight edges),
    the model's holes, rich notes, dimensions, free space (empty rectangles inside the border, clear of the title
    block, tolerance block, rev log, views and captions, dimensions, balloons, notes and BOM tables). Ids come from the
    model geometry (`<view>/c/u,v,r`, `<view>/e/u1,v1,u2,v2`, `hole/x,y,z`), so a redraw or a moved view keeps them.
  - `agent_render`: a sheet as a PNG (matplotlib, already in the runtime), drawn from the same item list as the PDF,
    without the DRAFT mark. `agent_check`: the export's warnings, the model-link checks (ADR-135) and views, notes and
    BOM tables overlapping each other.
  - The read commands answer without a new sheet picture (server `QUICK_READS`).
  - `drawing_editor/mcp_server.py`: MCP over stdio, standard library only, tools `drawing_query`, `drawing_apply`,
    `drawing_render` (an image), `drawing_check`, `drawing_commands`. It only talks to an editor already open on this PC
    (`127.0.0.1`, `--port`, default 8770), so an agent can never edit a drawing nobody has open or signed in to.
- Not done: picking an edge by id inside a command (commands still take sheet x, y; the query gives both); a
  write-to-file option for the PNG (left out so the local server writes no new file paths).
- Tests: `tests/test_agent_helpers.py`.

## ADR-145: Bolt circle centerline, right-click menus on the sheet, and screen-size pick dots (2026-12-14, Daniel f1a)
- Context: the coordinator's build list (item 5, small wins). SOLIDWORKS has each one, so per Daniel's f1a rule they
  are built without a question (help.solidworks.com 2025: "Bolt Circle Centerlines", "Shortcut Menus", "Inference
  Lines and Pointers").
- Decision:
  - **Bolt circle** (Dimensions panel, beside Smart dimension; no Fusion toolbar button, ADR-072): click 3 or more holes
    (full circles) of one view, then Enter, a double-click or a right-click. Engine command `place_bolt_circle`
    (`sheet2d/boltcircle.py`): a least-squares circle through the hole centres (refused when a hole is more than 2 %
    of the radius off it, or the holes lie on a line), drawn as a chain circle with a centre cross and a radial chain
    line through each hole (ISO 128 holes on a pitch circle). The centres are kept in model units on their view, so it
    follows the view when it moves or changes scale. `delete_bolt_circle` removes it. One undo step each.
  - **Right-click menus**: on a view (project above, below, left, right; section view; break alignment; delete view),
    on a dimension (properties, delete), on a note (edit text, delete), on blank sheet (smart dimension, note, bolt
    circle, add sheet). BOM rows keep their own menu (ADR-134). Each item runs an existing editor command.
  - **Pick dots and highlights stay the same size on screen** at any zoom (`dotR`, `vector-effect:
    non-scaling-stroke`), like SOLIDWORKS inference points; they no longer grow to blobs at 200 %.
  - Hover view frames were already there (a view's frame shows faintly on hover, fully when selected): kept as is.
- Not done here: ISO fit tolerances on dimensions (next PR).
- Tests: `tests/test_bolt_circle.py`.

## ADR-146: A dimension's own tolerance in the editor, including ISO 286 fits (2026-12-14, Daniel f1a)
- Context: build list item 5 asks for ISO fit tolerances on dimensions. The engine already held per-dimension
  tolerances (pm, dev, limits, basic, ref) but the editor had no way to set one. SOLIDWORKS has both in the dimension
  PropertyManager's Tolerance/Precision box (help.solidworks.com 2025: "Dimension PropertyManager - Tolerance/
  Precision": None, Basic, Bilateral, Limit, Symmetric, Fit, Fit with tolerance, Fit (tolerance only)), so per
  Daniel's f1a rule it is built without a question.
- Decision:
  - Engine command `set_dimension_tol` (one undo step): tol null for the general (title block) tolerance, or a
    tolerance dict. New kind `fit`: `cls` an ISO 286 hole class (H7), shaft class (g6) or both (H7/g6), checked
    against the ISO 286 letter and grade codes; `show` fit (`25 H7/g6`), fit_tol (`25 H7 (+0.021/0)`) or tol_only
    (`25 +0.021/0`); `upper` and `lower` signed deviations in drawing units, both shown with the same digits. Inch
    drawings drop the leading zero as everywhere else.
  - Editor: the selected dimension's panel gets a Tolerance box with the SOLIDWORKS list (General, Basic, Bilateral,
    Limit, Symmetric, Reference, Fit, Fit with tolerance, Fit (tolerance only)), a Class field and the value fields
    each type needs. Angles keep the general tolerance.
  - The ISO 286 deviation tables are NOT built in: no licensed copy is in reach (ISO 286-2 is a paid standard; its
    publisher's sample refuses reuse), and repo rules forbid made-up values. The engineer types the deviations for
    "with tolerance" displays; "Fit" alone needs none. Filling them from the table is in BACKLOG, waiting on a
    licensed ISO 286-2 copy.
- Tests: `tests/test_dimension_fits.py`.

## ADR-147: Parts never turn in an exploded view (2026-12-15, Daniel; withdraws the turning half of ADR-142)
- Status: Accepted. Daniel, 2026-12-15: "parts shouldn't turn"; on the follow-up card Daniel picked "No turning anywhere"
  over keeping turns without the spin, or keeping them on the sheet only.
- Decision: an exploded view only moves parts (ADR-111 steps); nothing turns a part.
  - Editor 3D explode window: the handle keeps its three move arrows; the rotation rings, the Turns list and Clear
    turns are gone (`tools/explode_bundle/explode3d.ts`, rebuilt `explode-editor.js`; the planner copy is unchanged).
    **Use this angle** stays: it turns the view, not the parts.
  - Engine: `render_exploded` moves solids only; `_turn_trsf` and the turns in the view signature and cache key are
    gone. `set_explode_steps` takes no `turns`; `set_steps` drops a `turns` entry an older drawing kept, and a model
    change carries none, so a drawing saved with turns draws its parts unturned the next time the view is drawn.
  - Save to vault's states file (ADR-136) carries no `turns`; sparkCAD's viewer plays moves only (IAP: the turn
    playback of PR #240 is taken out again).
- Tests: `tests/test_explode_angle.py`, `tests/test_explode_states.py`.

## ADR-148: Rev markers are never missing, stay on the sheet, follow what they mark; the rev-log date is the approval date (2026-12-15, Daniel; builds ADR-098 and ADR-100)
- Status: Accepted. Code: `SRDrawing/sheet2d/revmarks.py` (commands `new_rev`, `new_rev_info`, `edit_rev_desc`,
  `approve_rev`, `place_rev_mark`, `move_rev_mark`, `delete_rev_mark`, `rev_marks`), the editor's Revisions panel
  (New Rev, Rev marker), the Save to vault block in `drawing_editor/session.py`, the `revdate` stamp-map field
  (`sheet2d/stampmap.py`) and `revlog_dates` in `engine_cli.py` `reexport`.
- Context: handbuilt-cad's drawing rules (DRAWING-RULES 12a and 33, 2026-12-15) now fail a drawing whose rev letters
  have no revision triangle and whose rev-log dates differ from the release record. ADR-098 had New Rev and rev
  markers but neither was built, and said nothing about missing or old markers or which date the row keeps. Daniel,
  2026-12-15: "there can't be missing rev balloons in the drawing"; on the date card he picked "Approval date".
  Keeping old markers, pinning them and placing them clear of everything follow the SOLIDWORKS parity rule (Daniel
  F1a, 2026-12-14: SOLIDWORKS revision symbols stay on the sheet as annotations) and handbuilt-cad's rule 33.
- Decision:
  - No missing markers. Every full letter in the rev log after Rev A needs at least one rev marker on the drawing,
    the drawing's own letter included. Rev A (a new drawing) and clerical revs (C.01, never rows) need none. A missing
    marker is a Drawing check, and Save to vault refuses the drawing until it has one.
  - Old markers stay: Rev C keeps the Rev B markers on the sheet, so the history shows.
  - A marker is the rev letter in a triangle, with no leader (ADR-100). The rev-marker tool puts it beside what the
    click is on: a balloon, a BOM row, a note in the notes block or a spot on a view, and it follows that thing when
    it moves; a click on empty sheet gives a free marker. The engine picks the nearest spot round it that touches no
    line, text, other marker, the title block, tolerance block, rev log or border (a balloon or note marker also stays
    out of view frames); with no room the tool says so and places nothing. Markers can be dragged and deleted.
  - New Rev adds the next letter's row: today's date, the engineer's initials (BY; the box starts from this PC's
    initials setting because the IAP profile has no initials yet, ADR-082) and a free-text description that can be
    edited any time. Only one rev is open at a time: New Rev waits until sparkCAD approves the newest rev.
  - Date: New Rev's date is a draft date (marked "(draft)" in the editor). The PDF that goes to the vault prints that
    cell blank and the stamp map names it (`revdate`, dd/mm/yy), so sparkCAD stamps the approval date at release, like
    REV and APPROVED BY (ADR-126). `approve_rev` / `reexport` `revlog_dates` write the approval date into the drawing
    file, so the next New Rev keeps the real date.
- Rejected: warn only (Daniel: none may be missing); only the current letter's markers on the sheet (history lost,
  not SOLIDWORKS); markers with leaders (ADR-100); New Rev's click date as the final date (Daniel picked approval).
- To do outside this repo (IAP, Daniel merges): stamp `revdate` with the approval date at release, and send the
  approval dates back with `reexport` `revlog_dates` so the vault's drawing file keeps them (BACKLOG).
- Tests: `tests/test_rev_marks.py`.

## ADR-149: Title block top row is the company: a logo picture or plain text; no PROJECT box (2026-12-15, Daniel)
- Status: the picture and name kept per PC (`company.json`) and the free logo upload are replaced by ADR-204; the full-width row stays.
- Context: Daniel pinned the SPARK ROBOTIC text and asked for the company logo: upload a picture of the logo (company
  font in the picture) or use plain text, either. The block had an empty logo box and a COMPANY / PROJECT text box.
  He picked "Logo left, project right" on the coordinator's card, which is also the OK by name for the editor control
  (ADR-072).
- Decision:
  - The `logo` box (label COMPANY) shows the uploaded picture, else the company name in bold text. First cut had it
    on the left with a PROJECT box on the right; Daniel then said (pin on company-logo.png) "I want this whole top
    line to be the company logo, and company name. No project": the box now spans the full block width and the
    built-in template has no PROJECT box. New drawing property `company` (set from the design's company at
    generation). The `project` field stays valid for saved company formats that still have a PROJECT box.
  - The picture and the plain-text name are saved on this PC beside the company formats, in `company.json` in the
    formats folder (`formats.company_identity`, `save_company_identity`), so every size and every drawing uses
    them; until the vault serves formats (ADR-097) this is the only place. PNG or SVG, under 1 MB; a drawing's own
    saved format picture wins.
  - Editor: a "Title block" panel (company name, Upload logo picture, Remove picture), command `company_logo`
    (Engineers only, like every command; not a drawing edit, so no undo).
- Not built: the vault serving the logo to every PC (with the formats); a logo scanner for the font.
- Tests: `tests/test_company_logo.py`.

## ADR-150: Block tolerance is one industry standard: ISO 2768-1 on metric drawings, the common inch rows on inch drawings (2026-12-17, Daniel)
- Context: handbuilt-cad changed its drawing template on 2026-12-16 (its DECISIONS 2026-12-16, `drawing/dwg.py`
  `tol_block`): metric sheets print `GENERAL TOLERANCES ISO 2768-m` (machined parts, assemblies) or `ISO 2768-c`
  (printed parts) instead of mm rows, because `X.XXX ±0.005` mm is a grinding tolerance, not a general one. Daniel:
  "handbuilt cad updated the tolerance block in the drawing template. use it." and "we won't input any manually. i
  just need a generic, industry standard acceptable block tolerance to use on everything. anything that needs more
  specific gets the tolerance on the dimension annotation."
- Decision (supersedes ADR-143's mm rows `X.X ±0.2`, `X.XX ±0.05`, `X.XXX ±0.005`):
  - **Metric drawings:** `DIMENSIONS ARE IN MILLIMETERS`, `GENERAL TOLERANCES ISO 2768-m`, `INTERPRET PER ASME
    Y14.5-2018`. Class `c` (coarse) when the drawing's Part type is a 3D print (`print_mjf`, `print_fff`, older
    `printed`); `m` (medium) for everything else, assemblies included. No mm rows and no angle line: ISO 2768-1
    covers linear and angular sizes (ISO 2768-1:1989, https://www.iso.org/standard/7748.html). The class is picked
    from the Part type automatically; nobody types it.
  - **Inch drawings:** unchanged, `.X ±.1`, `.XX ±.01`, `.XXX ±.005`, `ANGLES ±1°`. No ISO or ASME standard sets
    inch general tolerances; these are the common title-block values (handbuilt-cad keeps the same rows).
  - **Unit not read:** no tolerance lines, only the ASME line; the drawing check already says the unit is missing
    (ADR-143). Nothing is guessed.
  - A tighter need goes on that dimension's own tolerance (ADR-146), which now always prints on a metric drawing
    (ISO 2768 has no rows by decimals to match against).
  - Tiers set on a drawing with `set_tolerance_tiers` still print as rows in either unit (an override; nothing
    sets them by default).
  - A custom tolerance text (`tol`) that names other units than the drawing's (mm, millimeters or ISO 2768 on an inch
    drawing; inches on a metric one) is a drawing-check warning, and Save to vault refuses it
    (`annotate.tol_units_mismatch`, from handbuilt-cad `dwg.check_tol`).
- Not taken from handbuilt-cad's same commit: its file-name-only SOURCE (ours keeps the full Fusion file name, ADR-143)
  and its part-drawing rule (ours already makes part drawings, ADR-086).
- Tests: `tests/test_details_tables_tiers.py`, `tests/test_title_block_signoff.py`, `tests/test_view_labels_tolerances.py`.

## ADR-151: Daniel's 2026-12-18 document-control decisions, as they touch this repo (2026-12-18, Daniel)
- Status: Accepted (recorded from Daniel's "iap" channel account of 2026-12-17/18; the full list and the IAP side
  live in the IAP repo's sparkCAD DECISIONS). Nothing in the engine changes with this ADR; it records what binds us.
- Context: Daniel settled how Spark PDM and SparkCAD control documents (doc control + change SOP, the PDM file-control
  SOP merged into it). Most of it is vault work in the IAP. These points touch the drawing engine, the add-ins or how
  we test them.
- Decision:
  - **Engine on engineers' PCs only.** The drawing engine and editor install on engineers' PCs; the IAP server runs
    the pinned engine only for unattended jobs. Confirms ADR-103; no change.
  - **Who approves.** Only engineers and app admins approve; there is no operator role. In SparkCAD the Engineer
    approves, and engineer self-approval (small shop) is planned but not built: today only a platform admin
    self-approves, so the Fusion-button test approves with Daniel's own (admin) login. Spark PDM keeps its as-built
    roles (Write access never approves its own files; Document Controller and admin may; Daniel's correction later on
    2026-12-18). Approval stays a vault job (ADR-012).
  - **Nests and NC are outside the vault.** Nests and NC programs are made at the machine from approved DXFs
    (LightBurn or the batch's own nesting program) and are never vaulted or approved. Fits ADR-127 (our engine writes
    no DXF; shop DXF is Fusion's own export).
  - **Doc numbers.** The vault gives every document a Spark number at upload; a customer number is kept only as a
    second number. Fits ADR-019 (the PDM issues numbers).
  - **Customer drawings and models go to SparkCAD**, customer documents to Spark PDM. The SparkCAD customer path
    (part-number alias P8a, title-block scan, new-rev detection, drawing-only release) is backlog, not started.
  - **Changes may start without an ECR** (one should usually follow).
  - **Files leave only to customers**, never vendors; vault files are never edited and re-uploaded as they are; control
    ends when a file leaves the vault.
- C3 rev letters, open when this was written, was decided the same day: ADR-152.
- Supersedes: none.
- Reopen if: Daniel's IAP decision record for customer provided documents changes any point above.

## ADR-152: Rev letters skip I, L and O, matching the vault and the doc control SOP (2026-12-18, Daniel, C3b)
- Status: Superseded by ADR-164 (2026-12-21): Q is skipped again. Daniel's pick b) on C3, 2026-12-18 (from his "iap" channel). Changes ADR-011's skip set.
- Context: ADR-011 skipped I, L, O and Q; the IAP vault and the doc control SOP skip I, L and O (ADR-011's "Reopen if",
  BACKLOG 2026-11-19 and 2026-12-18). One rule was needed so the engine and the vault never disagree on the next letter.
- Decision: rev letters run A to Z skipping I, L and O, then AA, AB ... with the same skips. Q is a normal letter
  (P then Q then R). Clerical decimals, blank-until-approval and every other part of ADR-011 are unchanged.
- Effect: `SRDrawing/sheet2d/revs.py` (`LETTERS`), so New Rev, rev markers and the rev-log checks all follow it.
  Letters before Q are unchanged; only a drawing past Rev P would be affected, and none is near it.
- Rejected: keeping Q skipped (a) and changing the vault and the SOP instead.
- Supersedes: ADR-011's skip set only.
- Tests: `tests/test_revs.py`.

## ADR-153: Rev type decides the rev tools: clerical revs get no row and no markers; the marker tool works only during a letter rev; drawing and model letters must match (2026-12-19, Daniel)
- Status: Accepted. Engine part built (`SRDrawing/sheet2d/revmarks.py` `open_letter`, `markable_letters`; the editor's
  Rev marker button). The Submit block is sparkCAD's (IAP), handed to that work.
- Context: Daniel's comment on the SparkCAD system map's "New Rev, in the editor" card, 2026-12-19: "If only the
  drawing is being edited (no model changes, no bom part number, qty, material, or finish changes, no physical
  properties of the design changing, no changes to fit, form, or function of the design) for a clerical Rev (decimal
  revision), a new line is NOT added to the log, And Rev markers are NOT used. The Rev marker tool shall activate for
  full letter revisions only, adding a row to the log, and activating the tool so the engineer making the edits can
  place Rev markers as needed. They need to be able to deactivate and reactivate the tool as many times as needed
  during these types of change. The engineer should be blocked from submitting for approval, any drawing and/or model
  who's revision letters do not match each other." ADR-011 and ADR-148 already kept clerical revs out of the rev log
  and out of the marker check, but the rev-marker tool stayed usable on any drawing with a rev after A.
- Decision:
  - Clerical rev (C.01, drawing-only): no rev-log row (ADR-011, unchanged) and no rev-marker changes. Placing or
    deleting a marker is refused while no letter rev is open; moving one (so it stays clear when views move) is
    still allowed, and pinned markers keep following what they mark.
  - Letter rev: New Rev adds the row (ADR-098, ADR-148) and opens it. While it is open (until sparkCAD approves it)
    the Rev marker button works and the engineer turns it on and off as often as needed; markers can be placed for
    the open letter and for older letters (to fix a gap) and deleted. Approval closes it; the button is off with a
    tip saying why.
  - Matching letters: sparkCAD refuses Submit for a drawing or model whose rev letter differs from its partner's.
    That check lives in the vault (IAP sparkCAD), not in this repo.
- Rejected: the marker tool always on (Daniel: letter revs only); a one-shot tool that closes after the first
  marker (Daniel: on and off as many times as needed).
- Added 2026-12-24 (Daniel's answer to N8): "Finish as a note in the drawing". A made part's finish has no box in the title block and no field in the vault's record. A finish change still takes a full letter, and the engineer says so.
- Supersedes: none. Narrows ADR-148's "Markers can be dragged and deleted" to drag any time, delete during a letter rev.
- Tests: `tests/test_rev_marks.py` (`test_markers_change_only_while_a_letter_rev_is_open`).

## ADR-154: Every annotation type has its own shape; note flags are a flag pentagon (2026-12-20, Daniel, E1a)
- Status: Accepted. Built: `SRDrawing/sheet2d/canvas.py` (`note_flag_shape`, `note_flag_box`, `draw_note_flag`) and
  `layoutcheck.py` (the flag's keep-out box).
- Context: rev markers (ADR-100, ADR-148) and note flags were both triangles; ADR-100 told them apart only by letter
  vs number and leader vs none. Daniel's system-map comment, 2026-12-19: "note flags have to use a different shape
  than Rev flags. Annotation balloons may not share the same shape across types". Card E1, 2026-12-20: he picked
  "Flag pentagon".
- Decision: item balloon = circle, rev marker = triangle (unchanged), note flag = flag pentagon: a box holding the
  note number with a point on one end, as SOLIDWORKS' "Flag Pentagon" note border
  ([Note PropertyManager](https://help.solidworks.com/2026/English/SolidWorks/Sldworks/HIDD_DVE_ANNOTATION_NOTE.htm),
  [Creating Flag Notes](https://help.solidworks.com/2017/english/solidworks/sldworks/t_creating_flag_notes.htm)). The
  point faces the leader's side and the leader starts at the point. Any new annotation type gets a shape no other
  type uses.
- Rejected: square box (reads like a GD&T datum box, R4a backlog); hexagon.
- Supersedes: the "both triangles" note of ADR-100.
- Tests: `tests/test_annotation_shapes.py`. Render: project files `renders/2026-12-20-note-flag-shape/`.

## ADR-155: Sheets 2 and on carry one thin strip; metric drawings print the ISO 2768 rows (2026-12-21, Daniel)
- Status: Accepted. Built: `SRDrawing/sheet2d/formats.py` (`_continuation_template`, `block_rects`), `annotate.py`
  (`ISO2768_ROWS`), `layoutcheck.py` and `commands.py` (the freed room).
- Context: Daniel, 2026-12-21: "HB drawing templates updated. Make sure SR drawing gets those changes." Since the last
  port (ADR-150) handbuilt-cad's sheet template changed twice: its DRAWING-RULES 58 (2026-12-17, Daniel chose to print
  the ISO rows) and 98 (2026-12-21, his pick on that project's card T1, option B: the strip).
- Decision:
  - **Sheets 2 and on:** one strip, 10 mm tall and as wide as the tolerance and title blocks together, replaces both. It
    holds the drawing number, scale, company, size and sheet number (the ASME Y14.1 continuation-sheet minimum, as
    handbuilt-cad cites it) plus REV and UNITS, and `TOLERANCES + NOTES: SEE SHEET 1`. Views, tables and balloons may
    use the room above it. The vault still stamps REV on every sheet (ADR-126).
  - The strip says only `TOLERANCES: SEE SHEET 1` when sheet 1 has no notes or the sheet has its own notes block: our
    notes belong to their sheet (ADR-098), which handbuilt-cad's do not.
  - COMPANY is the logo picture or the plain name, as on sheet 1 (ADR-149).
  - **Metric tolerance block:** `GENERAL TOLERANCES ISO 2768-m:` (or `-c`) and that class's rows from ISO 2768-1:1989
    tables 1 to 3, so the reader needs no copy of the standard. An angle the engineer sets replaces the angle rows.
  - A notes block with no notes prints no NOTES heading (handbuilt-cad rule 56).
- Kept as ours: units from the model and DESCRIPTION (ADR-143), the full-width company row (ADR-149), SOURCE with the
  full Fusion file name (ADR-143).
- Not taken here: the sheet metal and weldment template (DRAWING-RULES 74-97, 99) and the part-drawing layout rules
  (44-55, 62-73); see BACKLOG 2026-12-21.
- Supersedes: ADR-150's "no mm rows and no angle line"; the two-row continuation block of ADR-062 / ADR-075.
- Company continuation formats saved earlier keep their own layout until re-saved.
- Tests: `tests/test_sheets_projection_detail.py`, `tests/test_details_tables_tiers.py`,
  `tests/test_bom_continue_sheets.py`. Render: project files `renders/2026-12-21-hb-template/`.

## ADR-156: SR Export writes a BOM file only for assemblies (2026-12-21, Daniel)
- Status: Accepted. Built: `SRExport/export_ops.py`, `SRExport/sidecar_ops.py` (`is_assembly`).
- Context: SR Export wrote `<name>.bom.json` beside every STEP. Daniel, 2026-12-21: it "exports a BOM for every file,
  even single body parts".
- Decision: the BOM file is written only when the exported design, or the component picked in the dialog, holds other
  components. A part gets none, however many bodies it has. The checkbox reads "BOM JSON next to STEP (assemblies
  only)". SR Export never deletes a BOM file left by an earlier export.
- Unchanged: SR Drawing's own hidden `bom.json` (ADR-029, ADR-138) is still written for every design, parts included.
  It calls the writer directly, so single-part drawings and Save to vault work as before.
- Rejected: counting bodies (a multi-body part is still one part).
- Supersedes: none. Narrows ADR-029's "next to every STEP" for SR Export's button.
- Tests: `tests/addins/srexport/test_sidecar.py` (the three `test_export_writes_*`).

## ADR-157: This repo is renamed from sr-drawing-pack to sr-tools (2026-12-21, Daniel)
- Status: Accepted. GitHub renamed 2026-12-21; the old address redirects. Work PC folder and notes folder renamed the same day.
- Context: the repo holds the whole SR Tools package (ADR-138), not only drawings. Daniel, 2026-12-21: "I would rather
  change the repo name sooner because it helps me remember what we have changed."
- Decision: the GitHub repo, its clone folder on each PC and its notes-store folder are named `sr-tools`.
- Kept: older ADRs, archives and research keep the old name as history. The engine release files
  (`sr-drawing-engine-*`), the STEP cache folder, `SRDP_ROOT` and the integration branch `feat/claude/drawing-pack`
  keep their names; renaming them would break pins or open work for no gain.
- Never create a new repo named `sr-drawing-pack` under the same owner: that ends GitHub's redirect from the old name.
- Rejected: waiting for the move to the Spark-Robotic organization (ADR-104). That move still stands, under the new name.
- Supersedes: only the repo name in earlier ADRs.

## ADR-158: Sheet metal drawings follow the handbuilt-cad template (2026-12-21, Daniel, E4a)
- Status: Accepted. Built: `SRDrawing/sheet2d/gauges.py`, `sheetmetal.py`, `flatsheet.py`; `fusion_read.py`
  (`sheet_metal_facts`), `generate_sheet.py`, editor panel "Sheet metal". The Fusion read passed on two live
  parts in Fusion Desktop on 2026-12-21, after two fixes (RENDER-LOG).
- Context: Daniel, 2026-12-21: "HB drawing templates updated. Make sure SR drawing gets those changes", then card E4a
  "All of it, sheet metal first", which also OKs the editor's questions; and "that's the basis of all my drawing
  templates". Source: handbuilt-cad DRAWING-RULES 74-86, 99 and 100 at 9eaa315 (read-only, ADR-009).
- Decision:
  - **When:** the open design is one sheet metal body with no child components. Nothing to turn on, no new button.
  - **Sheet 1:** MATERIAL is the gauge line (gauge, thickness with its standard tolerance, material and ASTM spec); the
    tolerance box holds the sheet metal rows (cut features by cut process, bend rows, bend angles); two notes say
    that formed sizes govern.
  - **FLAT PATTERN sheet:** the flat pattern Fusion made, long side across; ordinates from the blank's lower left
    corner, bend lines and their distances on their own sides, one callout per hole or slot size, bend table (direction,
    angle, inside radius, K, allowance, deduction), a hole table instead of callouts past 12 holes, rolling direction
    arrow when most bend length runs one way.
  - **Asked once in the editor, never assumed:** material and thickness when the model's do not match one stock size, and
    how the blank is cut. "Later" is allowed; Save to vault waits for the answers.
  - **Model checks:** hole size, hole to edge, hole to bend, flange at least 4t, bend relief, stock sheet size. Nothing
    tied to one shop's tooling: the model's own bend radius is drawn, not flagged. A model that fails is never changed by the drawing. The engineer picks: fix it in Fusion, print a
    marked draft with each problem numbered in a square on the flat pattern, or draw it as modeled with no tolerances.
    Save to vault takes neither of the last two.
  - **Notes:** the generated notes are a starting point. The engineer rewords, drops or adds notes in the Sheet metal
    panel; a reworded note is flagged when the model changes under it; a draft's note stays last.
  - Bends with more than one inside radius: the bend table says SEE MODEL, as the flat pattern does not say which bend
    has which.
  - Everything else printed is worked out from the model's facts and the answers at each render, so nothing stale can stay. A
    changed model refreshes the sheet when the drawing opens beside its read and asks about new problems again.
  - **Metric sizes never print as a bare whole number** (`50.0`, not `50`), as handbuilt-cad prints them. This is for
    all drawings, and replaces the "trailing zeros dropped" text of ADR-121's port.
  - Bug fixed on the way: an inch drawing printed its automatic overall sizes and hole callouts in millimetres.
- Kept as ours: units from the model (ADR-143); a square for problem numbers because no two annotations share a
  shape (ADR-154); no DXF of the flat pattern (it comes from Fusion's own export).
- Rejected: making a flat pattern in the design when it has none (it would change the design); a separate sheet metal
  button.
- Tests: `tests/test_sheet_metal.py`, `tests/test_auto_layout.py`. Render: project files `renders/2026-12-21-sheet-metal/`.
- Reopen if: handbuilt-cad's sheet metal rules change again.

## ADR-159: SR Tools updates itself when Fusion closes, the same on every PC (2026-12-21, Daniel, E5)
- Status: Accepted. Built: `SRDrawing/self_update.py`, started by `SRDrawing.py`.
- Context: Updating meant running `pull.cmd`, and the work PC sat five days behind. Daniel, 2026-12-21: updates "have to
  work the same for all other engineers that install this package", long term, reliable and automatic, not every 30
  minutes and not done by Claude, "or at least tell the user in fusion to do something to update it".
- Decision:
  - When Fusion starts, SR Drawing starts one hidden helper outside Fusion. It downloads the latest `main` at once, and
    once a day while Fusion stays open.
  - The files change only after Fusion and every Python running from the clone (editor, sheet build) are closed, by a
    fast-forward only. The next Fusion start loads the new version.
  - Just before that it downloads once more, so a version released while Fusion was open needs one restart, not two.
    Offline at that moment: it applies the last download. (Added the same day.)
  - The editor's server ends a minute after its page closes (`drawing_editor/server.py` `PageWatch`), so it cannot hold
    an update up. Never during a command; changes left unsaved are kept for 12 hours. (Added the same day: the server used
    to run until Windows restarted.)
  - A clone on another branch is left alone. Local edits are never overwritten.
  - Fusion shows a message only when updating has failed for three days, at most once a day: the reason, and to close
    Fusion and run `pull.cmd`.
  - It ships inside the package: nothing to install or set up in Windows.
- Rejected: a Windows scheduled task (needs its own setup on every PC, runs with no Fusion in sight); pulling at Fusion
  start (the old code is already loading, so old and new would mix); an update button (ADR-072).
- Open: once this repo is private (ADR-104), each PC needs a saved GitHub sign-in with read access; without it the helper
  asks nothing and the three-day message appears. Decide the sign-in at the release gate.
- Open: every PC follows `main`. Whether engineers should follow releases only is also for the release gate (ADR-115).
- Tests: `tests/test_self_update.py`, `tests/test_editor_ends.py`.

## ADR-160: Part drawings get a Dimensions sheet with named ordinates (2026-12-21, Daniel, E4a)
- Status: Accepted. Built: `SRDrawing/sheet2d/partdims.py`, `vieweng/holes.py` (`round_faces_of`), `generate_sheet.py`
  (`place_part_dimensions`), `modelchange.py`, editor (click a dimension on that sheet).
- Context: card E4a covers all of handbuilt-cad's template changes; Daniel, 2026-12-21: "that's the basis of all my
  drawing templates". Source: handbuilt-cad DRAWING-RULES 45, 49-55, 62-65 and 70 at 9eaa315 (read-only, ADR-009).
- Decision:
  - **Sheet 1** introduces the part: standard views, trimetric, overall sizes. Hole callouts are no longer on it.
  - **Dimensions sheet** (second): the front, top and right views again at the largest standard scale with room for
    dimensions. A view that adds nothing is left out; a part with nothing to add has no such sheet.
  - **Ordinates** from each view's lower left 0,0 below and left of it: straight edges, holes, slot centres, bosses, each
    with a name (EDGE, HOLE, SLOT, BOSS). An edge two views show is given once, where most of it shows. The far end repeats
    the overall size in parentheses. At most 12 edges per direction; a note says the 3D model defines the rest.
    An edge within 0.3 mm of a longer one, a hole or the end is an edge break and gets no ordinate.
  - **Hole callouts** once per size. Six or more of one size go to a hole table (X LOC, Y LOC, size line) instead.
    Forty or more of one size are a vent pattern (ours, not handbuilt-cad's): one callout with PLACES PER 3D MODEL.
    A long table goes on in the next column and the views shrink to make room; its hole tags shrink where they crowd.
  - **Slots** as width by length, bosses as a diameter, corner radii as OUTSIDE and INSIDE. No depth is made up.
    Radii under 1 mm on paper are left out, and at most 6 sizes per view are called out. Slot ends are never holes.
  - Every distance is worked out from the model's lines at each render. A changed model moves them, adds the callout of a
    new hole size, and does not bring back a callout the engineer deleted.
  - **Editor:** click a dimension to rename it, go back to our name, or hide it; right-click its view to show it again.
    A name whose edge is gone is flagged.
  - **Drawing check:** a hole that the front, top and right views do not show from its open side is flagged.
- Addendum 2026-12-22 (two printed parts from live Fusion): overall sizes and ordinates start from the model's true outer
  edges. They were read from sampled lines, so a clip printed 15.86 high instead of 16.0 with its heights off by the same
  amount, and a 302.6 disc printed 302.59. A chamfer on the outside of a boss is no countersink of the hole in it. An inch
  size kept as mm no longer loses its last digit (3/16 is .188, not .187). Tests: `tests/test_true_sizes.py`.
- Supersedes: ADR-121's hole callouts on sheet 1 (its text placement and overall dimensions stay).
- Not ported: automatic details of small features and snap features (rules 47, 48, 68-73); the engineer adds a detail view.
- Rejected: storing the ordinates as ordinary dimensions (they would go stale and could not renumber or respace).
- Tests: `tests/test_part_dimensions.py`. Render: project files `renders/2026-12-21-part-dimensions/`.
- Reopen if: handbuilt-cad changes these rules, or Daniel wants the callouts on sheet 1.

## ADR-161: Weldment drawings from the HB template (2026-12-21, Daniel, E4a)
- Status: Accepted. Built: `SRDrawing/sheet2d/weldment.py`, `vieweng/cutlist.py`, commands `weldment`, `place_weld`,
  `move_weld`, `delete_weld`, editor (Weldment block, Weld symbol tool).
- Context: card E4a covers all of handbuilt-cad's template changes. Source: handbuilt-cad DRAWING-RULES 87-97 and
  `drawing/sheetmetal.py` at 9eaa315 (read-only, ADR-009).
- Decision:
  - The engineer ticks **Welded assembly**; Fusion has no mark for it. Unticking takes everything below back.
  - **Cut list:** the BOM table prints ITEM, QTY, DESCRIPTION, MATERIAL / STOCK, LENGTH, ANGLE 1 and ANGLE 2; MATERIAL
    says SEE CUT LIST. Stock size, length (long point to long point) and cut angles are read from each solid and nothing
    is typed (ADR-134; handbuilt-cad types them). A changed model refreshes them. The BOM data sent to the vault does
    not change. A piece that is neither a length of stock nor flat shows a dash and its material.
  - **Tolerance block** ISO 13920-BF, inch or mm rows. **Notes** (reworded or dropped as for sheet metal, ADR-158) and
    the **weld symbol key** go on free paper, on a Weld notes sheet when sheet 1 is full.
  - **Weld symbols** ISO 2553 system B: fillet, square, V, bevel; arrow, other or both sides; size letter z, a (mm
    drawings only) or s; intermittent, all around, field, flat, places, process number. The arrow is tied to the model
    (ADR-135). They go only on a weldment drawing.
  - **Drawing check:** no weld symbol, a fillet without a size, a piece without a material. The Checks tab lists them too, since 2026-12-25; they stop no save.
- Addendum 2026-12-22 (a tube frame from live Fusion: every length, angle and profile right): pieces of the same material as
  the whole design had no material in the cut list and were flagged with no way out, since Fusion cannot tell a chosen
  material from the default. The cut list prints it and the drawing check asks for a look; the BOM keeps its rule.
- Rejected: guessing that an assembly is welded from its materials; typing lengths into the cut list.
- Tests: `tests/test_weldment.py`. Render: project files `renders/2026-12-21-weldment/`.
- Reopen if: handbuilt-cad changes these rules, or cut lengths can be read from Fusion itself.

## ADR-162: Save to vault guesses the part type, browses for files, and shows its answer in the window (2026-12-21, Daniel)
- Status: Accepted; the type list and the guess are replaced by ADR-166. Built: `srdp_lifecycle/partguess.py` (removed), `drawing_editor/filedialog.py`, `vieweng/features3d.py`
  (`flat_thickness`), the editor page.
- Context: Daniel, 2026-12-21, on PRT-0033: "choices are too limited. should be able to guess this from the model, too.
  this is an mjf 3d printed part"; "never ask user to type in file path like this. you must allow them to browse for
  it"; "save to vault does nothing". Causes: tests run on that PC had written a two-line test list over the kept
  sparkCAD list; the window showed the kept list because a sign-in handed over by Fusion never read the real one
  before the save; and a refused save closed the window and put its reason in small text at the foot of the page.
- Decision:
  - **List:** read from sparkCAD each time the window opens. The kept copy records the vault it came from and is not used
    for another. Tests always use their own settings folder.
  - **Guess, until the engineer picks:** how it is made, in the description, name or material ("MJF", "laser cut"); then
    a print material (PA12, PLA); then a sheet metal body; then a flat plate up to 13 mm of one thickness (metal laser, wood
    and plastic sheet router). The window says why. No clue, no guess: "other". Saving accepts the guess shown.
  - A printed part whose model still has a metal set gets a warning, because MATERIAL prints it. Nothing changes it.
  - A guess from words sets ISO 2768-c on a printed part's metric sheet before the pick (ADR-150).
  - **Never a typed file path**, anywhere: the editor's local server shows Windows' own Open and Save windows (Save to
    vault, Open, Save as). SR Export and SR BOM already have a Choose folder button.
  - **The answer stays in the window:** saved, or why not. A file name that will be refused (ADR-090) is said when the
    window opens. The suggested name uses only the description's leading words.
- Rejected: the browser's own file picker (it hides the folder, so Open and Save as could not write back to the file);
  guessing from the material first (PRT-0033 says Aluminum 6061 and is printed); guessing from a bare "router" or "laser"
  (they name things, as in "ROUTER MOUNT").
- Tests: `tests/test_part_guess_and_browse.py`.
- Reopen if: sparkCAD drops or renames a part type key.

## ADR-163: The editor screen stays put, with icons instead of paragraphs (2026-12-21, Daniel)
- Status: Accepted. Built: `drawing_editor/static/index.html`, `static/editor.js`, `sheet2d/palette.py`.
- Context: Daniel's marked-up screenshot, 2026-12-21: "stuff should stay put"; "view previews do not represent the actual
  sheet views once dragged into place. previews are missing details"; "i need to not see this dotted blue line"; "less text
  and paragraphs. polish the UI. use buttons with icons and text ... take cues from Fusion and Solidworks".
- Decision:
  - **Fixed frame:** top bar, tool ribbon, five side tabs (Views, Properties, BOM, Sheet, Checks) and a bottom bar with the
    sheet tabs. Bars never wrap. A tool that does not apply goes grey; it is not hidden. **Open as** is in the settings menu.
  - **Selection opens Properties**, as in SOLIDWORKS; letting go returns to the tab before.
  - **Words:** a tool is an icon with one or two words. Help is a tooltip, never a paragraph in the side panel.
  - **No link lines** between views. Properties says "Linked to FRONT" or "Free".
  - **A failed command** shows its reason in a red box over the sheet, not only in the small bottom line.
  - **Pictures match the sheet:** a Model views picture draws the visible and tangent lines the placed view draws.
    A very large model drops its smallest lines first. Before, tangent lines were left out and large models were cut off.
- Supersedes: the link line and the top bar place of Open as in ADR-076's editor; the panel layout of ADR-120.
- Not here: smaller center marks. They print, so handbuilt-cad changes first and SR Drawing syncs (Daniel, 2026-12-21).
- Rejected: a ribbon that swaps tools by selection (tools would move again).
- Tests: `tests/test_editor_layout.py`, `tests/test_model_views.py`. Render: project files `renders/2026-12-21-editor-polish/`.
- Reopen if: Daniel wants a tool moved, or a link shown another way.

## ADR-164: One drawing template with handbuilt-cad: tangent edges always dashed, a plain Shaded mode, rev letters skip Q (2026-12-21, Daniel)
- Status: Accepted. Built: `sheet2d/engines`, `sheet2d/viewsheet.py`, `vieweng/xq.py`, `sheet2d/revs.py`, the editor's Mode list.
- Context: Daniel, 2026-12-21: the template must be the same everywhere, handbuilt-cad leads and this repo follows until
  it moves to the company. handbuilt-cad merged his list as version 0078 (its PR 146, DRAWING-RULES 12a, 14, 16, 43, 46,
  98, 101, 102). Most points were here already: units from the model, company row full width, DESCRIPTION, source file name,
  MFR P/N column, numbered note flags, optional first angle, rev date from the approval.
- Decision:
  - **Tangent edges** are always drawn, thin and dashed (handbuilt-cad's dash), in every view and every mode with lines,
    wireframe included. The per-view setting (visible, hidden, dashed) is gone. Hatch stays solid.
    Straight ones that lie on each other print as one line, so two dashes out of step never read as solid.
  - **Shaded** is a new mode: the picture and no lines, automatic centre marks and hatch included. Explode lines and
    the engineer's own dimensions and notes still print. In files it is `shaded_plain`; `shaded` stays shaded with edges.
  - **Hidden lines** never turn on by themselves. Hidden lines removed stays the default, as in handbuilt-cad.
  - **Rev letters** skip I, L, O and Q. A Rev Q made earlier still reads and steps to R.
  - **Unread units** print handbuilt-cad's lines: UNITS NOT SET: SEE MODEL and the angle tolerance only.
- Effect on old drawings: tangent edges print dashed at once. A view saved with them hidden shows them after its lines are
  made again.
- Supersedes: ADR-152 (Q is skipped again; the vault changed the same way), the tangent-edge setting of ADR-074 and ADR-084.
- Rejected: a per-view switch to hide tangent edges (handbuilt-cad's scripts keep one; Daniel wants them always shown).
- Tests: `tests/test_display_modes.py`, `test_xq_tangents.py`, `test_revs.py`, `test_title_block_signoff.py`.
- Reopen if: handbuilt-cad changes these rules, or this repo moves to the company and leads.

## ADR-165: Detail views are drawn again from the model at their own scale (2026-12-21, Daniel, F7a)
- Status: Accepted. Daniel's pick a) on F7 (2026-12-21): "Yes, swap to sharp views", deleting the enlarged path.
  Built: `sheet2d/detailview.py`, `vieweng/xq.py` (`render_detail`, the `window` of `_render`, `render_section` and
  `render_exploded`), `sheet2d/viewsheet.py` (`refresh_details`, `refresh_linked`), `sheet2d/modelchange.py`.
- Context: a detail view was its parent's lines clipped and enlarged (ADR-114 linked views), so a 4:1 detail printed
  lines made for the parent's scale, four times coarser: broken ends, kinks and stubs at small features. ADR-125
  prototyped drawing the circle's part again at the detail's scale (`dev/detail_sharp.py`); wiring it in replaced a
  path and needed Daniel's OK.
- Decision:
  - **One path:** every detail view is drawn again from the model inside its boundary, at its own scale. The mesh,
    edge samples and depth pixels are sized for the detail's paper (0.02 mm, like every view); only the parts whose
    box falls on the window are drawn (straight-on views: nothing outside it on paper can hide anything inside it).
    The lines are then cut to the circle or profile. The enlarged-parent path (`render._detail_geometry`) and the
    prototype are deleted.
  - **Same rules as every view:** the detail takes its parent's display mode and quality unless it has its own;
    tangent edges dashed, small parts and threads as in the parent (ADR-164, ADR-114). The small-part cutoff is the
    whole model's. "Show real threads" draws over the detail's own threads, cut to the boundary. A cut piece of a
    line keeps what it was (tangent, hatch, part).
  - **Sources:** a detail of a standard or named view redraws that direction; of a section, the section is cut
    again and drawn in the window, hatch cut to the boundary; of an exploded view, its moved parts (its explode lines
    are not shown in the detail); a detail of a detail looks into the same source. A flat pattern has no model behind
    it (exact 2D curves), so its lines are cut, not drawn again.
  - **Kept and refreshed like a section:** its lines are kept under its own geometry key and saved in the drawing
    file with `clip` and `detail_sig`. It is drawn again when its circle, scale, display, parent or model changes;
    until then it draws blank with "Out of date", never old lines (ADR-114). Without the model (a drawing opened with
    no STEP) a detail that was never drawn stays blank.
  - **No exact re-check in a detail:** its depth pixels are already detail-sized, so the ADR-125 re-check (costly on
    curved faces at that fine a mesh) is left out; FH-200 trimetric detail 16.5 s to 7.7 s, same lines.
- Measured (cloud, 4 CPUs, 4:1): FH-200 front 5.7 s, trimetric 7.7 s; AOI front (USB-C connectors) 31 s, 6 parts
  meshed at the detail's fine mesh. Renders: project files `renders/2026-12-21-sharp-detail/`.
- Not here (BACKLOG): mesh only the faces under the window (the prototype's 3.2 s; needs the small-part and hardware
  rules to work on faces, not solids); draw details in the background like the Model views panel.
- Supersedes: the ADR-114 rule that a detail draws from its parent's lines at every render.
- Rejected: keeping the enlarged lines for drafts (two paths to one result).
- Tests: `tests/test_detail_sharp.py`; `tests/test_sheets_projection_detail.py`, `tests/test_threads_and_linked_views.py`.
- Reopen if: a detail must show something its parent's model does not have.

## ADR-166: One universal Part; the process is a drawing note (2026-12-21, Daniel, E8a)
- Status: Accepted. Built: `srdp_lifecycle/processnote.py`, `package.py`, `sheet2d/model.py`, the editor's Sheet tab and
  Save to vault window. sparkCAD's side is its own change (migration 0231).
- Context: Daniel, 2026-12-21: "Parts can be anything ... we do have multi-axis CNC machines"; "use one universal part
  number for everything and the user can input the processes into the drawing notes". He picked E8 a: yes, plus one files
  question.
- Decision:
  - **Types:** Part, Assembly, Cable. The process types (laser, plasma, router, tube laser, MJF, FFF, other) are gone; an
    old pick reads as Part. A type list shows only when sparkCAD offers more than one type, so either side can ship first.
  - **Process note:** a numbered note that starts with PROCESS. SR Drawing puts the model's best clue on a new part
    drawing; the engineer edits it on the Sheet tab, in Save to vault or as a note on the sheet. No clue, no note. Sheet
    metal and weldment drawings keep their own notes.
  - **Tolerance:** a 3D print process there prints ISO 2768-c, else m. The note decides, not a type.
  - **Shop files, one question:** attached, coming later, or not needed. Any file kind. Coming later keeps a pending flag
    in sparkCAD.
  - Every part needs a drawing.
- Supersedes: the type list and guess of ADR-162, the Part type pick of ADR-092 and ADR-109 for parts, Q6a's files per type.
- Rejected: adding Machined to the list (the list would always be short of something); a free text type (no drawing prints
  it).
- Tests: `tests/test_part_guess_and_browse.py`, `tests/test_part_type_and_own_python.py`, `tests/test_lifecycle_package.py`.
- Reopen if: the shop needs to filter parts by process rather than by the files they carry.

## ADR-167: Centre marks are a small cross inside the circle (2026-12-21, Daniel)
- Status: Accepted. Built: `sheet2d/canvas.py` (`draw_center_mark`), `viewsheet.py`, `render.py`.
- Context: Daniel, 2026-12-21: "need to make circle center marks and lines smaller. they take up too much space in the view.
  keep them "inside" the middle of the circle". handbuilt-cad leads the template and changed first (0079, DRAWING-RULES 15).
- Decision: a thin solid cross, each arm 0.6 x the circle's radius on paper and 2.5 mm at most. Holes, arcs of 150 degrees or
  more and the marks a dimension or hole callout adds all look the same. Circles that share a centre get one size, from the
  smallest. Bolt circle centrelines are not centre marks and do not change.
- Supersedes: the size and line of the centre marks in ADR-121 and the "ISO 128 centre mark" of ADR-135's smart dimension.
- Tests: `tests/test_center_marks.py`. Render: project files `renders/2026-12-21-center-marks/`.
- Reopen if: handbuilt-cad changes rule 15.

## ADR-168: Inch drawings of 3D-printed parts print ISO 2768-c in inches (2026-12-21, Daniel)
- Status: Accepted. Built: `sheet2d/annotate.py` (`iso2768_inch`, `uses_iso2768`), `sheet2d/canvas.py` (`tol_height`).
- Context: Daniel, 2026-12-21: anything that changes the template comes from handbuilt-cad and syncs here. Its 0080
  (DRAWING-RULES 43, 58) gives inch drawings of printed parts their own block. Here they printed the machined rows
  (.XXX ±.005), tighter than a printed part is held to on a metric drawing.
- Decision: an inch drawing whose part is 3D printed prints the class c rows with sizes in inches to 2 decimals and
  tolerances to 3; angle tolerances stay. The heading says `(IN INCHES)`, so the units check reads it as inches. Such a
  drawing has no rows by decimals. An engineer's own rows, angle or text still win. Machined parts and assemblies keep
  `.X`, `.XX`, `.XXX`.
- The block's rows are longer in inches, so a table whose rows run a little past the box prints slightly smaller (2.0 mm
  at least, 2.2 mm normally) before any row wraps.
- Addendum 2026-12-21 (Daniel: "All tolerance blocks need to be standardized and added to templates in HB CAD"):
  every block here was compared with handbuilt-cad 0080, all units, thicknesses, cut processes and part types. Every
  value matches. The row layout now matches too: one row per number of decimals, and the sheet metal values in a column.
  New or changed blocks start in handbuilt-cad.
- Addendum 2026-12-22 (Daniel, card Y7a): a flat part that is only cut by laser, plasma or waterjet prints the sheet metal
  block's cut row for its process, without the bend rows. handbuilt-cad builds it first; it is copied here after that.
- Addendum 2026-12-22 (handbuilt-cad 0081, its rule 58 table): built. The process note's laser, plasma, waterjet or punch
  picks the cut row; the thickness is the thinnest size in the part's straight-on views, and with none known the machined
  rows stay. A note that also names machining, or says tube, keeps the machined block; handbuilt-cad does not make those
  two exceptions yet (handoff sent). `printed` counts as a printing word. Sheet metal and weldment blocks with no unit read
  say UNITS NOT SET: SEE MODEL and print no length rows. All 115 block cases compared with 0081 are the same.
  Tests: `tests/test_cut_only_block.py`.
- Supersedes: in ADR-150, "inch drawings print rows by decimals" for 3D-printed parts only.
- Tests: `tests/test_details_tables_tiers.py`. Render: project files `renders/2026-12-21-printed-inch-block/`.
- Reopen if: handbuilt-cad changes rule 43 or 58.

## ADR-169: SR Drawing renames the Fusion design, the engineer approves (2026-12-21, Daniel)
- Status: Accepted. Built: `srdp_lifecycle/naming.py`, `rename_dialog.py`, `lifecycle_fusion.rename`, `drawing_job.py`.
- Context: Daniel, 2026-12-21, on a design named "poop": "make it mostly automatic, so engineer just approves the change. But
  can see that the vault part number is getting used to rename it. What about getting a proper description on it too".
- Decision:
  - **When:** right after the click on SR Drawing, before the STEP is written, and only when a name breaks ADR-090. So the
    model, drawing, BOM and vault all carry the new name from the start.
  - **Window:** name now, vault part number (read only), description (editable), new name. **Rename** or **Not now**.
    Not now still makes a draft; Save to vault stays refused. Several parts of one design share one table.
  - **Description:** from Fusion's Description, the component's name, or its one part or body, turned generic to specific
    ("motor bracket" gives BRACKET, MOTOR), without process, material and revision words. If nothing names a part, the box
    is empty and must be filled in; none is made up, and the old name is refused when it says nothing.
  - **Written to Fusion:** the file name, then Part Number and Description. The order matters: a file rename makes Fusion
    reload those two fields, so values written just before it are lost (seen live).
  - A linked part is renamed from its own design. A bought part is not renamed.
- Checked live 2026-12-21, Fusion 2707.1.38, throwaway files: the open design shows the new name in about 0.2 s; an assembly
  that uses the part shows the new name, number and description, also after closing and opening again.
- Rejected: a Rename button in the editor (it runs outside Fusion, and the STEP would already carry the old name).
- Tests: `tests/test_rename_in_fusion.py`.
- Reopen if: Fusion links files by name, or the suggested descriptions are mostly retyped.

## ADR-170: Save to vault opens sparkCAD on the item (2026-12-22, Daniel)
- Status: Accepted. Built: `drawing_editor/session.py` (`_open_in_sparkcad`), `vault_client.item_url`, the Save to vault window.
- Context: Daniel, 2026-12-22: "Save to vault must open the next interface to continue." Until now a save ended with a line of
  text, and the engineer had to open sparkCAD and look for the item.
- Decision: when the upload reached the vault, the default browser opens `<vault>/spark_cad/?item=<part number>`: that item with
  its checklist and Submit in front (the page is sparkCAD's half). The window keeps an **Open in sparkCAD** button. A draft
  kept on the PC or a refused save opens nothing. A browser that does not open never fails a save.
- A sparkCAD older than this link opens its list instead; nothing breaks.
- Rejected: submit and approve inside the editor (they stay in sparkCAD, ADR-107); an app window (the sign-in is in the browser).
- Tests: `tests/test_save_opens_sparkcad.py`.
- Reopen if: engineers save several drawings in a row and the extra tabs get in the way.

## ADR-171: GitHub blocks a merge into main until the checks pass (2026-12-22, Daniel, Y8a)
- Status: Accepted. Set on GitHub as the ruleset `main needs green checks`; the scan is `.github/workflows/secret-scan.yml`.
- Context: the checks ran on every pull request, but GitHub still allowed a merge with a failed one, and nothing scanned for
  leaked passwords or keys.
- Decision:
  - `main` takes a change only through a pull request with these jobs green: `checks`, `windows-depth-window`, `gate`,
    `fresh`, `scan`. Nobody is exempt, admins included.
  - Not on `feat/claude/drawing-pack`: agents push merges of `main` straight to it (ADR-113).
  - Renaming or removing one of these jobs needs the ruleset changed first, or every pull request into `main` stays blocked.
  - `check` is not required: two workflows use that job name, so GitHub cannot tell them apart.
- Rejected: requiring a branch to be up to date with `main` (the agents' merge guard already does that).
- Reopen if: a required job is renamed, or a needed merge gets stuck.

## ADR-172: Tapped holes take their thread from Fusion; hidden parts stay in the BOM; tilted holes are flagged (2026-12-22)
- Status: Accepted. Picked overnight for Daniel from logged decisions ("Use already logged decisions or choose for me",
  2026-12-22); each pick is marked. Built: `fusion_read.py` (`tapped_holes`, `parts`), `sheet2d/tapped.py`,
  `sheet2d/features.py`, `vieweng/features3d.py`, `vieweng/holes.py` (`tilted_holes`), `generate_sheet.component_rows`.
- Context: a hole tapped in Fusion with a cosmetic thread is a plain bore in the STEP, so it printed as `⌀5.04`. Parts hidden
  in Fusion are not in the STEP either, and the BOM listed the STEP's parts, so they dropped out against the SPEC
  ("Part visibility never changes the parts listed or their quantities").
- Decision:
  - **Tapped holes:** the add-in reads Fusion's Hole and Thread features (size, class, thread length, tap drill, where)
    into `occurrences.json`. Each record goes on the model hole with the same axis, size and place. The callout is ADR-034's:
    thread and depth, then tap drill and its depth, THRU when through. Cut and cosmetic threads of one size share a callout.
  - **Tap drill (pick):** Fusion's own table for the thread, not the bore's size. Fusion bores a cosmetic hole to the
    thread's minor diameter (5.035 for M6x1), which is not a drill.
  - **Copies (pick):** a pattern or mirror copy has no thread of its own in Fusion. It takes the thread of the tapped hole it
    repeats, matched by bore size. If two threads fit, neither is used and Drawing checks says so (never guess, rule 21a).
  - **A tapped hole that finds no hole in the model** is named in Drawing checks, and so is a failed read.
  - **BOM:** every placed part that has a body is listed and counted, shown or hidden. The views and balloons stay on what
    is shown. A part made of several bodies counts once; it counted once per body before (pick: a quantity is parts).
  - **Tilted holes (pick):** a hole along none of the model's X, Y or Z shows round in no flat view, so it gets no callout.
    Drawing checks counts them and asks for a note. No callout is made up for them.
  - A cut thread's crest is a short cylinder; it is no longer read as a counterbore.
- Read-only: nothing rolls the timeline back. Fusion refuses a feature's inputs without that, so its result faces are used.
- Rejected: guessing threads from bore sizes; tapped holes as an engineer's typed note only.
- Checked live 2026-12-22, Fusion 2707.1.38, scratch design: 8 of 8 tapped holes (cosmetic, cut, inch, pattern, mirror) and
  7 of 7 parts. Renders: project files `renders/2026-12-22-tapped-and-hidden/`.
- Supersedes: ADR-135's "Cosmetic threads are not in the STEP" limit; the visible-only part list of ADR-083.
- Tests: `tests/test_tapped_and_hidden.py`.
- Reopen if: Daniel wants a part left out of the BOM by hiding it, or Fusion gives pattern copies their own thread.

## ADR-173: Clicking SR Drawing opens the drawing a design already has (2026-12-22, SPEC step 8, Daniel)
- Status: Accepted. Built: `srdp_lifecycle/existing.py`, `generate_sheet.open_existing`, `Session._take_context`,
  `Session.new_read`, `HttpVault.find_drawing`, `/api/new-read`.
- Context: every click made a new drawing, so edits were lost to a second file. After Open from vault the BOM followed Fusion
  while the STEP was the vault's old copy, and Save to vault sent that pair (ADR-134 notes of 2026-12-12).
- Decision:
  - Each design has one drawing folder under the SR Drawing settings folder, found by part number and by the Fusion file's
    id, so a draft is still found after it gets its number and new name. `link.json` there holds where the drawing was last
    saved and which sparkCAD copy it matches.
  - A click opens, in this order: the drawing already open in an editor (that editor takes the new model; unsaved work and
    undo stay, and the older page says so), this PC's file, sparkCAD's newest one. sparkCAD's is also taken when it is newer
    and this PC's file has no changes. When both changed, this PC's opens with a warning; nothing is thrown away.
  - A drawing made by an earlier click that nobody saved, edited or sent is made new: it loses nothing and is up to date.
  - The lookup (`scad_bundles`) only reads. Nothing is checked out before Save to vault.
  - Title, material, source file and part number follow the model until the engineer types over them. The BOM follows as
    before (ADR-134). Views wait for **Update views**, and Save to vault is refused until then.
  - A drawing only ever goes with its own design's model: open another design's drawing and Save to vault is refused.
  - `source.model_sha256` tells a changed model from the same model exported again (Fusion writes the time into the STEP).
- Rejected: redrawing the views without asking (annotations can lose their geometry, so the engineer looks first); a "New or
  existing?" question at each click (the answer is known).
- Tests: `tests/test_existing_drawing.py`.
- Reopen if: engineers move drawing files by hand often, or want more than one drawing per design.

## ADR-174: Imported parts count once, every made part gets a vault number, Fusion stays awake (2026-12-22, Claude Code, picks made overnight at Daniel's word)
- Status: Accepted. Built: `srdp_lifecycle/imported.py`, `part_numbers.py`, `lifecycle_fusion.py`, `drawing_job.py`, SR Export
  `sidecar_ops.py`. Amends ADR-090 (old numbers) and ADR-169 (order of the writes).
- Context: the FH-200 fuel hanger (a STEP import) run through SR Drawing on the work PC. Fusion brings each part in as two or
  three nested components with one name, so parts were counted twice, screws printed `Compound` as MFR P/N, the O-ring and hose
  clamp took SUB numbers, and Save to vault refused names the rename window never offered. `FH-201` was "accepted with a
  warning", yet sparkCAD takes no made part without a vault number (ADR-058), so that assembly could never be saved. Fusion
  froze for about 70 s: each Part Number or Description read asks the cloud (0.4 s measured) and all were read three times.
- Decision:
  - **One imported part = one part.** An outer component with no body that holds only one component of the same name (or same
    number, or a shape word such as COMPOUND) is not a part. Its part takes the number, the name and the one BOM row, and
    `bom.json` lists it where the outer one stood. A sub-assembly whose name says something else stays.
  - **Equal screws in one component count each** (`fusion_read.pieces`): the import brings "2x screw" in as one component with
    two equal bodies, and the BOM said 1. Only for hardware names; other parts of several bodies stay one part (ADR-172).
  - `SOLID`, `COMPOUND` and `<name> (1)` as Part Number count as blank. O-rings and hose clamps are hardware (bought).
  - **An old number (`FH-201`) is replaced by a vault number**; the rename window shows the old name beside the new one. Without
    a vault it still prints, as before.
  - **A design with no body** gets a message and takes no number.
  - **Part by part:** reading and renaming take one short Fusion event each, with a line in Fusion's status bar. Every field is
    read once per click, and a renamed part's number is written once, with its name (a write takes 2 to 5 s). No nested event loop (`adsk.doEvents`) in the rename any more.
- Rejected: keeping FH numbers and letting sparkCAD take them (two number systems in one vault); a modal progress window
  (an error could leave Fusion locked).
- Not covered: a design whose only content is one imported part still counts as an assembly of one (BACKLOG).
- Tests: `tests/test_rename_in_fusion.py`, `tests/addins/srexport/test_sidecar.py`, `tests/test_file_names.py`.
- Reopen if: Fusion changes how it brings in a STEP, or an engineer needs the old number searchable in sparkCAD.

## ADR-175: Faster hole reading and detail views, same lines (2026-12-22)

- Where: `SRDrawing/vieweng/inside.py` (new), `holes.py`, `xq.py` (`_near_rects`, `_clean_start`, `_near_window`), `tidy.py` (`_Hash`).
- Context: Open CASCADE took up to 0.3 s to say whether one point is inside a part with modeled threads, and a sharp detail
  view (ADR-165) prepared every edge and line of the parts in its circle, then threw most of them away.
- Decision:
  - **Inside or outside:** two slightly leaning rays count the faces they cross. When the two disagree or a ray grazes an
    edge, Open CASCADE's own answer is used, as before.
  - **Detail views:** only the edges near the circle, the edges those may end on, and the outermost edges (the clean-up grid
    starts there) are sampled. Only the lines near the circle are cleaned up.
- Rule: a speed change is accepted only when every line is compared, old code against new. Differences no bigger than
  floating point rounding (0.000002 mm) and a line stored in the opposite direction are allowed.
- Times and comparison: `docs/RENDER-LOG.md`, 2026-12-22.
- Rejected: a coarser mesh or fewer samples in details (changes lines).
- Tests: `tests/test_faster_same_lines.py`.
- Reopen if: a detail misses a line that the full view shows.

## ADR-176: Slow views are drawn in the background; the editor has a Detail view tool (2026-12-22, Daniel)
- Status: Accepted. Built: `drawing_editor/view_jobs.py`, `Session.lines_landed`, `/api/drawing`, the page's Detail tool.
- Context: the editor stood still while a view of a big assembly was drawn. Measured on the engineer PC with the AOI
  enclosure (88 MB STEP), 2026-12-21: exploded view 60 s (28 s the second time), section 114 s. Daniel, 2026-12-22: "the app really
  isn't useable yet". There was also no way to add a detail view by hand, only to accept a suggested one (SPEC: the engineer
  "adds sheets and detail views as needed").
- Decision:
  - Section, exploded and detail views, a view's display change and **Update views** change the drawing at once. One worker
    process, with the model kept loaded, draws the lines; they land under the server's lock when they are ready.
  - Lines made for something the engineer changed meanwhile are dropped. Landing is not an undo step: undo goes back past it,
    and brings old lines back without drawing them again.
  - While Update views runs the drawing can be looked at, not changed. Save to vault and PDF are refused until every view is
    in, so nothing goes out with a blank view.
  - A view that cannot be drawn says so on the view and is tried again only when it is changed.
  - Agent batches, scripts and tests draw at once, as before.
  - **Detail** works like SOLIDWORKS Detail View: middle, edge of the circle, place. Twice the parent's scale.
- Checked: AOI in the browser: a section answers in 0.1 s; a note and a view move done while it is drawn take under 0.1 s.
- Rejected: threads in the editor process (the CAD kernel crashes on two threads); one process per view (each loads the
  model again).
- Tests: `tests/test_background_views.py`.
- Reopen if: engineers have PCs with under 16 GB memory (the worker holds about 3 GB for the AOI).

## ADR-177: Views are arranged as in SOLIDWORKS: snap, line up, pick several, move to another sheet (2026-12-22, Claude Code, picks made overnight at Daniel's word)
- Status: Accepted. Built: `drawing_editor/arrange.py`, `static/arrange.js`, `Session.redo`.
- Context: views could only be moved one at a time and by eye, never to another sheet, and there was no redo or mouse zoom.
  SOLIDWORKS has all of it (F1a: that makes it a yes).
- Decision:
  - A dragged view snaps to the middle or edge of another view, with a pink guide line. Alt turns snapping off.
  - Ctrl or Shift and a click, a box drawn round things, or Ctrl+A picks several. They move, line up, spread and delete
    together, in one undo step. The first one picked stays; a linked view moves only along its line.
  - A view goes to another sheet by dropping it on the sheet's tab or with **Sheet** in Properties. What is tied to it and
    the views linked to it go along; it lands clear of what is there.
  - Arrow keys nudge 1 mm (10 with Shift). Ctrl+Y redoes. The wheel zooms at the pointer, the middle button pans, F fits.
  - **New view** in the Views tab sets the display, quality and scale a view gets when it is placed. The pictures match it.
- Rejected: a grid to snap to (nothing on a drawing sits on a grid).
- Tests: `tests/test_arrange.py`.
- Reopen if: none.

## ADR-178: New rev asks sparkCAD whether the last rev was approved (2026-12-22, Claude Code, pick made overnight at Daniel's word; completes ADR-148)

- Where: `srdp_lifecycle/vault_client.py` `release_dates`, `drawing_editor/session.py` `take_approvals`, `static/editor.js`.
- Context: approval happens in sparkCAD, so the engineer's drawing never heard of it. Its newest rev stayed a draft, New
  rev was greyed out, and Rev B could never be started from the drawing that made Rev A.
- Decision: clicking **New rev** asks sparkCAD, with the editor's own sign-in, which revs it has released. Each waiting
  row takes its approval date and stops being a draft; then the next letter is offered. The button is never greyed out:
  while the rev still waits, or sparkCAD cannot be reached, the click says so and changes nothing.
- It uses the item list the sparkCAD page already reads (`scad_bundles`). Reading it checks nothing out, and IAP needs no
  change.
- Rejected: writing the date into the vault's stored drawing at release (the server would have to rewrite an approved
  file); asking at every open (slower, and the drawing would change without a click).
- Tests: `tests/test_new_rev_after_approval.py`, `tests/test_vault_client.py`.
- Reopen if: sparkCAD's item list changes shape, or a rev is released without an approval date.

## ADR-179: The first save starts the rev log and signs it with the sparkCAD user's initials (2026-12-22, Claude Code, from the staging test; completes ADR-082 and ADR-148)
- Context: a new drawing went to the vault with an empty rev table, no DRAWN BY and an empty COMPANY box, and its dates came
  in two styles.
- Decision:
  - **Save to vault** adds rev A, "Initial", today, when the log is empty. Later revs still need **New rev**.
  - The initials are worked out from the signed-in person's sparkCAD name exactly as sparkCAD's approval stamp does it, so
    both boxes match. A name that gives fewer than two letters is asked for; nothing is saved until then. This PC's own
    setting counts only when nobody is signed in.
  - Title block dates are yyyy-mm-dd, as the stamp prints them. The rev table keeps dd/mm/yy (the HB template's rule).
  - COMPANY prints SPARK ROBOTIC until a logo or another name is set; a name cleared on purpose stays blank.
- Tests: `tests/test_first_rev.py`, `tests/test_company_logo.py`.
- Reopen if: sparkCAD changes how it makes initials.

## ADR-180: Numbered notes belong to a sheet; a flag and its note are on the same one (2026-12-22, Claude Code; builds what ADR-098 left open)
- Decision:
  - A note may carry the sheet it is for. One without is a general note and prints on the sheet with the general notes, as
    before; old drawings print the same. Each sheet numbers its own notes from 1. Automatic notes stay with the general ones.
  - The **Notes** list in the Sheet tab shows this sheet's notes: type to add, clear to delete. The flag button beside a note
    puts its number on a view: click the thing, then the place. The notes block finds free paper by itself and can be dragged.
  - Deleting a note deletes its flags; deleting a sheet deletes its own notes. `check` warns when a flag's note is elsewhere.
  - A balloon, flag or note that is picked shows a dot on its leader's tip. Dragging it moves the tip: onto another edge, or
    for a balloon onto another part, whose item number it takes (ADR-100).
- Rejected: one list per sheet in the file (older versions could not read it).
- Tests: `tests/test_sheet_notes.py`.
- Reopen if: none.

## ADR-181: A tangent edge on the outline is drawn as outline (2026-12-22, Claude Code; "do what SOLIDWORKS does", 2026-12-21)
- Context: seen edge-on, the flat side of a rounded box ends in a tangent edge, so part of the part's outline printed thin and
  dashed (FH-201's flange), and vanished with tangent edges hidden.
- Decision: a tangent edge with 80 percent or more of its visible length on the outline (part on one side, nothing on the
  other) is a visible edge. The depth picture of the view decides. Wireframe is unchanged.
- Tests: `tests/test_outline_and_layout.py`.
- Reopen if: a template rule asks for thin outlines.

## ADR-182: The first views share out the free width; every part gets a balloon where it shows (2026-12-22, Claude Code, from the staging test)
- Decision:
  - The views of a new drawing no longer sit against the left border: the free width is shared left of them, between them and
    right of them. Scales and heights do not change, and the old places are kept when the new ones would touch something.
  - A part the trimetric hides gets its balloon on the front, right or top view, at most eight a view. An assembly that hides
    more than sixteen (a closed cabinet) is left to section and exploded views.
  - Leaders keep clear of the view's SCALE text and of other balloons: balloons swap or move the shortest way.
- Tests: `tests/test_outline_and_layout.py`.
- Reopen if: none.

## ADR-183: The automatic overall sizes follow a changed model (2026-12-22, Claude Code, found in the Rev B run; completes ADR-121 and ADR-135)

- Where: `sheet2d/anchors.py` `_overall_again`, used by `reattach`.
- Context: an overall size measures the outline of its view, and the corners of that outline often have no line. After
  any model change **Update views** called all three sizes lost and Save to vault refused the drawing. Where the corners
  did have a line, the size moved but kept printing its old number.
- Decision: the ends of `ad-w`, `ad-h` and `ad-d` go to the same corners of the new outline, and the printed number is
  measured again. A size the engineer typed stays, and a size the engineer moved to something else is found again like
  any other dimension.
- Rejected: letting Save to vault pass with lost sizes (a wrong size could be released).
- Tests: `tests/test_overall_sizes_follow.py`.
- Reopen if: an overall size prints a number that is not the view's outline.

## ADR-184: Save to vault on an assembly also saves the made parts inside its file (2026-12-22, coordinator's pick at Daniel's word to choose for him overnight; REPLACED by ADR-213: such a file is refused)

- Where: `srdp_lifecycle/flow.py` (`inside_parts`, `capture_inside`, `inside_rows`, `save_inside`), `vault_client.py`
  (`saved_inside`), `drawing_job.py` step `inside`, `lifecycle_fusion.Inside`, the Save to vault window. Amends ADR-107
  (children were sent only when a package folder happened to lie beside the parent; that path is removed) and ADR-112.
- Context: the fuel hanger's four made parts live only inside the assembly's Fusion file. Save to vault said "save each
  from its own design", and they have none, so they could never get into sparkCAD.
- Decision:
  - The window lists each made part and sub-assembly that lives only in this file, with number and description, ticked.
    Bought and customer parts are never listed. A part from a linked design is saved from that design.
  - Each ticked part becomes its own item with Fusion's STEP, archive and `bom.json` of that part alone, and an empty
    drawing file marked `not_drawn` (sparkCAD opens only items that have one). It has no PDF, so sparkCAD does not take
    its Submit. **From vault** on it makes the first drawing. A drawing sparkCAD already has is never replaced by an empty one.
  - **What sparkCAD has from its own design is never touched.** sparkCAD's check-in comment tells the two apart
    (`Saved from inside ASY-0007`). A part saved from inside a file has no other source, so when its model changes in the
    assembly it is offered again, marked "model changed"; the save opens a change, and nothing is released by it.
  - The editor starts first; Fusion then reads the parts one at a time, so a big assembly does not wait for them.
- Rejected: never updating a part that is already in the vault (the assembly would show a new hole and the part's own model
  would not); cutting the parts out of the assembly's STEP (no Fusion archive, which sparkCAD requires).
- Tests: `tests/test_parts_inside_a_file.py`, `tests/test_vault_client.py`.
- Reopen if: reading the parts slows Fusion on a real large assembly, or engineers want every part in its own file.

## ADR-185: Design review of the editor: pick from the vault, short prompts, one look (2026-12-22, Claude Code; Dan asked for a polished editor overnight, review with the ui-design-review plugin)
- Decision:
  - **From vault** shows sparkCAD's items to pick from and finds as you type; nobody types a part number from memory. Items with
    a drawing or a model, no obsolete ones. The list only reads (`scad_bundles`); opening checks out as before (ADR-112).
  - Status prompts are one short line. The Save to vault result says what was saved; a development build is no longer named
    there (the check itself and a refused old version are unchanged, ADR-115).
  - The BOM list is plain rows that never run past the panel. Windows, menus and lists use the same colors and corners. On a
    small window the ribbon keeps every tool, icons only after Annotate. The note box stays over the sheet.
  - The notes block goes to the best free place: room to grow, then a tight fit, then under a balloon's leader; on a full
    sheet over a view, never over a table.
  - Checks shows one entry for each part; a click finds it. A BOM change says the old and the new value and has its own
    Mark checked button, with one for all.
  - A long part name in a table breaks after a `_`, `-`, `/` or `,` when that takes no extra line.
- Tests: `tests/test_vault_client.py`, `tests/test_sheet_notes.py`, `tests/test_engine_release.py`.
- Reopen if: the vault list gets slow (sparkCAD sends each item's full history with it).

## ADR-186: Views of a big model are drawn only as many at once as the free memory holds (2026-12-22, Claude Code; found in the overnight test of the editor on the AOI)
- Context: views drawn side by side (ADR-119) used every processor core. One AOI view takes 3.4 to 3.9 GB while it is drawn, one
  FH-200 view 1.9 GB. The view previews of the AOI filled a 15 GB machine and the system ended the editor page. A PC with
  more cores, and Fusion open, would run out sooner.
- Decision: before drawing, the engine reads the free memory, keeps 2 GB of it for Fusion and the editor, and draws as many
  views at once as fit (always at least one). A small model is drawn as fast as before where memory allows.
- Checked: AOI previews, all eight in 60 s, 10.1 GB at the most for everything running (before: over 12.8 GB, then ended).
- Added 2026-12-24 (a real machine, 0.97 million triangles, 3.7 GB for its front view): the depth window is closed once its picture is
  copied, and line samples are tested a million at a time. The front view takes 2.7 GB, with every line the same.
- Not covered: two runs that start at the same moment both count the same free memory.
- Tests: `tests/test_view_memory.py`.
- Reopen if: a PC still runs out of memory while previews are drawn.

## ADR-187: One install guide, and a new PC says at once what is missing (2026-12-22, Claude Code; Dan: a second engineer installs SR Tools without help)
- Context: the guide was followed word for word on the work PC with an empty profile. The download, the add-in's own Python and the
  updater worked. Three things could not: the guide never named `vault.json`, so the first drawing ended on a sign-in card with
  no way in; it did not ask for Git, and "cloned or downloaded" allowed a zip, which never updates and never said so;
  a `vault.json` saved with a byte-order mark (Notepad, PowerShell) was silently taken as missing.
- Decision:
  - `docs/engine/install.md` is the only install guide; the other pages point to it. Exact commands, no zip, no copy.
  - A click on SR Drawing with no usable `vault.json` says what is wrong, the folder and what to do, and stops before the
    model is read: without sparkCAD the editor shows nothing (ADR-130). Missing, wrongly named, unreadable and empty differ.
  - No Git, or a copy that is not a clone, is told at Fusion's start at once and then once a day. Waiting does not fix
    them, so the three-day rule (ADR-159) stays for network failures only.
  - `pull.cmd` refuses while Fusion is open and says so when Git is missing.
- Rejected: shipping the platform's address in this public repo; asking for it in a Fusion window (a new dialog).
- Tests: `tests/test_editor_sign_in.py`, `tests/test_self_update.py`.
- Reopen if: the package is handed out another way than a clone (a release installer, a private repo).

## ADR-188: Balloons on section and detail views; leaders stay off other views (2026-12-22, Claude Code; completes ADR-131 and ADR-182)

- Where: `sheet2d/partpick.py`, `vieweng/owners.py` (`part_picture`), `sheet2d/callouts.py` (`settle`).
- Decision:
  - **Section views:** the part picture behind a click is cut on the section's own plane, or on each leg's plane for a
    stepped cut. A cut face reads as its part. What the cut takes away cannot be picked. Small parts the section
    draws whole are read whole.
  - **Detail views:** the picture is the source view's (standard, section or exploded), drawn for the detail's window. Only
    points inside the detail's boundary count, and the bubble stands outside it.
  - **Automatic balloons:** a leader that would run over another view, a dimension or a table moves to the free place
    nearest its tip. That place may be a white corner of its own view's rectangle, outside the outline of the lines.
  - **A new balloon by click** keeps its bubble and leader off the balloons and leaders already on the view's sheet,
    and its bubble off the circle that marks a detail. It takes the shortest leader left.
  - **A detail's outline** is drawn where its lines are cut. It was 1 mm smaller, so lines stuck out past it.
- Rejected: balloons linked by the parent view only (a part may show in the section and not in the parent).
- Tests: `tests/test_part_balloons.py`, `tests/test_outline_and_layout.py`.
- Reopen if: an engineer wants every part of a section ballooned in one click.

## ADR-189: Detail views read a big part's edges in one pass (2026-12-22, Claude Code; continues ADR-175)

- Where: `vieweng/xq.py` (`_edge_faces`, `_sample_edges`, `_rects_meet`, `_edge_lines`).
- Decision: same lines, less waiting. An edge's two faces are read from the ends of its list, not by a loop through the CAD
  kernel's Python binding (0.35 ms an edge, now 0.003 ms). All edges are tested against the detail's window together,
  and only against the boxes that reach them.
- Checked: every line of the FH-200 and AOI views and details, old code against new (`docs/RENDER-LOG.md`).
- Left out: a faster way to smooth the mesh corners. Its sums could round differently, and a speed-up never changes a line.
- Reopen if: the first detail of a big part still takes too long for the engineers.

## ADR-190: One selection, own text on dimensions, and checks that see the sheet (2026-12-22, Claude Code; Dan asked for a polished editor overnight, found by using it as a first-time engineer)
- Context: picking a view left the last dimension selected, so the panel showed both and the Delete key took the wrong one. A
  hole callout read from the model silently ignored a size tolerance. A Limit tolerance could round away (6.6 +0.05 printed
  6.6 / 6.6). The Checks tab said "No problems found" with one view lying on another.
- Decision:
  - One thing is selected at a time (several only with Ctrl or a box, ADR-177). Every pick goes through one function,
    `pickOnly`; Esc lets go of whatever is picked. A tool keeps its prompt until it ends; then the line says Ready.
  - A dimension or hole callout takes the engineer's own words: before, after, and a line below (`set_dimension_text`). The
    value stays the model's and cannot be typed over. SolidWorks has it, so F1a covers it.
  - A plain hole callout and an angle take a tolerance; a tapped hole does not (its class is the fit), nor does a chamfer note.
    Basic is for lengths, diameters and radii, and its box goes round the value only. A tolerance equal to the title
    block's is not printed twice, and the editor says so. Limits print with the digits the tolerance needs.
  - The Checks tab names views on top of each other and items on the title block, tolerance block, revision table, BOM table or
    border, in plain words; a click selects the item. It tells, it never blocks a save.
  - A detail dropped where its title would print over the title block moves just clear of it.
  - A view's scale is with its other settings under Properties; the list of every view's scale on the Sheet tab is gone. A
    drawing of one part shows no exploded views. Delete on the ribbon is the Delete key: it removes whatever is selected.
    After a good Save to vault only the answer and the next step stay.
- Tests: `tests/test_dimension_text.py`, `tests/test_sheet_checks.py`.
- Reopen if: engineers want a check to stop Save to vault, or need a typed-over value.

## ADR-191: A drawing-only change keeps its rev letter, and every refusal says what to do (2026-12-22, Claude Code, pick made overnight at Daniel's word; found releasing a sheet metal part, a welded frame and a printed part)
- Context: sparkCAD gives a change the next letter only when the model changed (ADR-011, IAP 0229), and it knows a model by its
  STEP file's bytes. Fusion writes the time into every export, so clicking SR Drawing on an unchanged part made sparkCAD ask
  for Rev B. The other way round, the editor let New rev start Rev B with no model change; sparkCAD then refused the
  Submit and said to remove Rev B, which the editor could not do.
- Decision:
  - Save to vault compares the model with the one sparkCAD released last. Same geometry and names: the released STEP file
    goes with the save again, so sparkCAD sees an unchanged model and releases the next decimal (A.01).
  - New rev on an unchanged model is refused with that reason. A rev already started stops the save.
  - **Remove** beside a rev that is not approved yet, on the Sheet tab, takes its row and its rev markers off (one undo step).
  - A model that changed with no new rev is still saved; the answer says to click New rev before Submit.
  - Save to vault asks the open sheet metal questions first, then opens its window.
  - Messages from the vault say what to do next, in plain words.
  - The PDF for the vault leaves REV blank on every sheet, as ADR-011 and ADR-126 say, and sparkCAD stamps it. Since the
    first save writes rev A by itself (ADR-179) the letter was printed, so the A.01 release still read REV A.
- When sparkCAD cannot be asked, nothing is blocked: it checks again at Submit.
- Rejected: changing the fingerprint in sparkCAD (it would have to read STEP files; every stored one would need it).
- Tests: `tests/test_same_model_keeps_letter.py`.
- Reopen if: Fusion's STEP export changes more than its time and version for an unchanged model.

## ADR-192: A double-clicked view goes where there is room (2026-12-22, Claude Code; Dan asked for a polished editor overnight)
- Context: a double-click on a model view or an exploded view put it in the middle of the sheet, on top of the views already
  there. While it was drawn it said "Waiting" the whole time, with an "Out of date" warning printed under the badge.
- Decision: without a point, a view goes in the free place nearest the middle that holds it and its caption. On a full sheet it
  goes where it covers the least, and the Checks tab says what it covers. An exploded view is placed again once its size is
  known, unless it was dragged meanwhile. Dragging works as before. The badge says Drawing as soon as the drawing starts.
- Tests: `tests/test_free_place.py`, `tests/test_model_views.py`.
- Reopen if: engineers want other views moved to make room.

## ADR-193: A round side keeps its whole outline on every graphics card (2026-12-22, Claude Code; found in work Fusion on the test mount)
- Context: on the work PC the LEFT view of a mount lost the lower 5 mm of its boss's right side; the same model drew right in the
  cloud. The line the engine draws for a round side runs up to one mesh deflection inside the outline in the depth picture,
  where the round itself bends in front of it. Whether the check reached past the outline hung on the graphics card's rounding.
- Decision: a point of such a line that is hidden only by a hair (its own round) is asked again as far out as the mesh can be off, at
  most 4 pixels. What lies behind something else stays hidden, and a stretch won back counts only when it joins two seen
  ones or is long enough to be a line.
- Checked: the mount on the work PC (whole outline); FH-200 and the mount in the cloud draw the same lines as before.
- Tests: `tests/test_outline_depth.py`.
- Reopen if: a round side is still cut short on some PC.

## ADR-194: The edge around a round boss has no breaks, long material names stay readable, a welded name is pointed out (2026-12-22, Claude Code; found on the released bracket PRT-0040, frame ASY-0008 and mount PRT-0047; continues ADR-125, ADR-161 and ADR-193)
- Context: on the mount one side line of the round boss stopped short of the plate, and the edge around its foot had two small
  breaks. MATERIAL printed Fusion's whole name in tiny text. A design named "cart frame welded" opened as a plain assembly
  and nothing said so.
- Decision:
  - The side line is fixed by ADR-193; the test here covers it too.
  - The true-face re-check tests a circular edge on its true circle, not on the mesh's straight steps, which lie a hair
    inside the round body and were hidden by it. Other curves are still tested on the mesh.
  - Saved views, details, sections and exploded views from before are drawn again.
  - A material name that would print under 1.75 mm high and ends in brackets prints on two lines, the brackets on the
    second. Brackets still too small there are left off the sheet; the record keeps the full name.
  - An assembly whose description or model file name says weldment, welded, or ends in weld gets a line under Welded assembly
    and in Checks. Nothing turns on by itself; a weld nut or a welding cart gets no hint.
- Tests: `tests/test_round_boss_lines.py`, `tests/test_weldment.py`, `tests/test_title_template.py`.
- Reopen if: a break shows in a curve that is no circle.

## ADR-195: The window opens at once, and one line fixes every file name (2026-12-22, Claude Code; Dan asked for a polished editor overnight, found on the AOI in work Fusion)
- Context: on the AOI (788 pieces) the sheet came 169 s after the click, with only a line in Fusion's status bar until then, and a
  drawing that failed said nothing at all. Its parts list showed Fusion's own time stamps (`2026-09-08-17-50-23-663_1`) as maker
  numbers. After "Not now" in the rename window the Checks tab asked for 80 names to be typed in Fusion by hand.
- Decision:
  - A new drawing opens the editor's window as soon as Fusion has handed over the model. It shows three steps and the time,
    and the same window turns into the editor. Closed early, the editor opens its own. A failure is shown there.
    A design that already has a drawing opens as before. It is the editor's window, not a new dialog (ADR-072).
  - A time stamp with `_1`, `_2` on the end prints nowhere. Fusion gives one to the pieces of an imported STEP, so such a piece stays a bought
    one that lacks its maker's number, and takes no number of ours. Clearing its Part Number in Fusion makes it ours.
  - A part without a description shows its Fusion name in Save to vault's list.
  - One line on top of the Checks tab and in Save to vault says how to fix all names SR Drawing can rename itself: click SR Drawing
    again, then Rename. Save to vault lists five names and counts the rest. A linked part is still named in its own design.
- Tests: `tests/test_wait_page.py`, `tests/test_file_names.py`.
- Reopen if: engineers want to keep working in an old window while the new one loads.

## ADR-196: A screw behind a part never hides its outline, and a lost part number comes back from the name (2026-12-22, Claude Code; found in work Fusion on the AOI and the frame ASY-0008; corrects ADR-114's silhouette rule, continues ADR-169)
- Context: the RIGHT view of the AOI lost a piece of its handle's lower edge. ADR-195's render log blamed the graphics card; that was
  wrong. The rule that drops the lines inside a fastener looked only at the flat picture, so a small screw deep inside the box took
  away the edge of the handle in front of it. Apart from that, after the frame was closed and opened again Fusion gave its pieces their
  old Part Numbers back (`LONG RAIL`) while their names kept `PRT-0041 RAIL, LONG`, and the parts list went blank.
- Decision:
  - A line inside a fastener's shape is dropped only when it is also as near and as far as that fastener. Saved views, details,
    sections and exploded views from before are drawn again.
  - When Fusion's Part Number is no vault number and the component's name starts with one, the name's number counts, and SR Drawing
    writes it back into Fusion. A linked part is still numbered in its own design.
- Tests: `tests/test_xq_hardware.py`, `tests/test_file_names.py`.
- Reopen if: an engineer renames a part on purpose to take its vault number away and it comes back.

## ADR-197: Fusion asks to save after SR Drawing writes a number (2026-12-22, Claude Code; found on the frame ASY-0008; continues ADR-169 and ADR-196)
- Context: Fusion does not count a written Part Number or Description as a change. Measured in work Fusion: the design is "not
  modified" after a number is written, and is modified after an attribute is added; once the design is saved the number stays. So an
  engineer who clicked SR Drawing and closed Fusion was never asked to save, and the new numbers were gone.
- Decision:
  - After a number or description is written, SR Drawing leaves a note (an attribute) on the design, so Fusion asks to save on
    closing.
  - A description typed or gone in Fusion no longer counts as a changed model: the frame's STEP files differed only in that, and
    the editor asked to draw every view again. A drawing saved before this without a description asks once more.
  - Checks names a changed model once: the bar with Update views, no second line under Problems.
  - Open and From vault ask about unsaved changes once a drawing is picked, not before.
- Tests: `tests/test_lifecycle_flow.py`, `tests/test_same_model_keeps_letter.py`; the frame saved, closed and opened again in work Fusion.
- Reopen if: Fusion starts to count these fields itself.

## ADR-198: An outline of a near part is never pulled back to a far one (2026-12-22, Claude Code; found on the AOI in work Fusion; continues ADR-193 and ADR-196)
- Context: after ADR-196 the AOI's handle in the RIGHT view still missed 11 mm of its top edge. The box has two handles, one behind
  the other. Outline pieces are joined where their ends meet on paper, and the joined point kept only one place in the model:
  the far handle's. The near piece then ran from the back of the box to the front and counted as hidden.
- Decision: where two pieces meet on paper but not in the model, both ends stay. Pieces are joined in the same order as before. Saved
  views, details, sections and exploded views from before are drawn again.
- Tests: `tests/test_gap_join.py`.
- Reopen if: an outline still breaks where two parts lie behind each other.

## ADR-199: Tools end cleanly, and Undo shows what it changed (2026-12-22, Claude Code; found on the fuel hanger; continues ADR-176 and ADR-177)
- Context: a first-time walk with Section, Detail and Undo. Dragging the Detail circle was ignored, and the next click made a circle
  over the whole sheet. Undo or another sheet left the tool on, with its circle over the wrong sheet. Undo and Redo went to Sheet 1
  when the sheet shown was gone, and changed things on sheets nobody was looking at.
- Decision:
  - The Detail circle is drawn with two clicks or one drag (as in SOLIDWORKS) and never reaches past its view.
  - A tool with clicks on a sheet ends when another sheet shows, and a section or detail tool when its view is gone.
  - Undo and Redo show the sheet that changed. When the sheet shown is gone, the one in front of it shows.
  - The Drawing badge of a new view stands clear of its caption.
- Tests: `tests/test_arrange.py`; the tools in a browser on FH-200.
- Reopen if: engineers want Undo to stay on the sheet they are looking at.

## ADR-200: Save to vault sends a print of the model's geometry (2026-12-22, Claude Code; the owner's test list of 12-22)
- Context: the same model was saved and released under two part numbers without a word. sparkCAD compared the STEP files, and Fusion
  writes the time into every export, so two exports of one model never match.
- Decision: every hand-over record carries `model_sha256`, the geometry print the add-in already uses to see that a model has not
  changed (ADR-191). sparkCAD warns in its Review when another item has the same print; it never refuses the save. A drawing
  opened from the vault gets the print too, also when its last save had none.
- Tests: `tests/test_lifecycle_handover.py`, `tests/test_lifecycle_flow.py`.
- Reopen if: the warning shows for parts that are meant to share a model.

## ADR-201: A complete first assembly sheet: exploded view, hardware rows, materials (2026-12-22, Daniel; fulfils ADR-085, amends ADR-088)
- Context: Daniel, 2026-12-22, on the released fuel hanger sheet: "Where's the o ring? Where's the exploded view? Why are fastener
  part numbers missing? Why are fasteners part numbers in the description? Why is material missing?" The exploded view had to be
  placed by hand, imported screws printed their whole coded name as the description, and no part had a material in Fusion.
- Decision:
  - Exploded view: a new assembly drawing gets one by itself on a last sheet, as large as fits, with a balloon on every BOM item
    it shows; one Undo takes it away. Over 40 BOM items it gets several (ADR-205). A PDF or a save waits for it. A drawing made before keeps what it has. Checks names the BOM items without a balloon.
  - Hardware rows: a component named type, size, material (`SFHCS_M6x1.0x16_A2-70_SS`) fills PART NUMBER (that name),
    DESCRIPTION ("Hex-Drive Flat Head Screw, M6x1.0x16") and MATERIAL / FINISH ("A2-70 SS"). Only words in the name are used; a name
    that does not start with a known type code stays as it was, and a maker's number is never made up. What an engineer typed as the
    description wins, and a number typed in Fusion stays in MFR P/N (ADR-088).
  - Hardware is never a sparkCAD item (Daniel, 2026-12-22: SR Fasteners "don't actually exist outside of the assembly they're used
    in"): its hand-over row is `bought` with `hardware: true` (`docs/engine/handover-schema.md`), whatever was chosen on it before.
  - Material: Fusion gives every body its default material, so only another one, or the default picked by an engineer, counts. The
    rename window (ADR-169, no new window) also opens for a made part without one and offers a list: the design's own, the
    favorites, common shop materials, then every Fusion material, and one choice for all parts. The pick goes into the Fusion bodies
    that have none (a body with its own keeps it), so title block, BOM and vault read it from the model (ADR-134). "Not now" still
    makes the draft; Save to vault waits until every made part has a material. A linked part is set in its own design.
  - From handbuilt-cad 0084 and 0085: a rev triangle never lands inside a table, empty cells too (rule 33). Its false hidden edge
    does not happen here (tested), and a cleared company name already stayed blank. The SIZE column of its hole tables: BACKLOG.
- Replaced: a part counted as having no material when it matched the whole design's; a design all of one chosen material was then
  asked for it.
- Same day, handbuilt-cad 0087 (its DRAWING-RULES 104): a fastener put in with SR Fastener prints the number SR Fastener wrote,
  in both. A screw, nut or washer with any other number and no maker's number is one line in Checks ("insert it with SR
  Fastener"); handbuilt-cad stops the build there, SR Drawing only says it, because the engineer can fix it in Fusion with the
  drawing open. The number is never rewritten from an imported name (ADR-088).
- Tests: `tests/test_first_explode.py`, `tests/test_hardware_rows.py`, `tests/test_missing_material.py`, `tests/test_rename_in_fusion.py`.
- Reopen if: engineers want another view in the explosion, or hardware arrives with names in another order.

## ADR-202: Save to vault needs the part checked out first (2026-12-22, Daniel in words; amends ADR-107, ADR-112, ADR-170 and ADR-184)
- Context: Save to vault and Open from vault started a change on a released part, or checked an open one out, without asking.
  Daniel: "A new save can not start a change. Changes are blocked unless an engineer goes into the vault, starts a change, THEN
  checks out the vault file. No change can begin unless the vault file is checked out by that user. Same rules as spark PDM".
- Decision:
  - A save or an open goes through only when the part is new, or its open change is checked out to that engineer. sparkCAD refuses
    it otherwise; SR Drawing asks first (`checkout_state`), so nothing is exported for a save that cannot go in. It says what to
    do and opens the part in sparkCAD. Each made part saved along with an assembly follows the same rule.
  - As in Spark PDM: a new part stays with its author after the first save, and a save does not check the part in. The engineer
    checks it in and submits it in sparkCAD.
  - An assembly always sends its parts list; there is no box to untick.
  - SR Fastener hardware (Daniel, same day) is a parts-list row, never an item: it gets no vault number whatever its name or
    number says, and its row is marked `hardware`.
  - A part whose number is not a vault number counts as bought. One that Spark makes under an old or customer number would slip
    past the vault's checks, so the save window lists them and says how to correct one.
  - The record carries what Fusion measures on each made part (volume, area, center). sparkCAD names the parts whose own last save
    was another model. Fusion's version number goes up on every save, so it would warn when nothing changed.
- Tests: `tests/test_vault_client.py`, `tests/test_open_from_vault.py`, `tests/test_parts_inside_a_file.py`,
  `tests/test_lifecycle_handover.py`.
- Reopen if: engineers want a save to check the part in as well.

## ADR-203: Fusion stops edits and saves on a vault model that is not checked out (2026-12-22, Daniel: card B7a and in words; continues ADR-202, ADR-169, ADR-170; the edit block and the part-in-assembly rule are replaced by ADR-219)
- Context: ADR-202 refuses the save into the vault, but an engineer could still change and save the Fusion file of a released part
  and find out at the end. Daniel: "Changes are blocked unless an engineer goes into the vault, starts a change, THEN checks out the
  vault file", and "don't block save as so they are able to start a new version of a part or modify a part to create a different part".
- Decision:
  - When a vault model comes to the front, SR Tools asks sparkCAD who has it and says so in Fusion's status bar: LOCKED and why, or
    checked out by you. A command that changes or saves a locked model is stopped before it runs, with the reason and a way to open the
    item in sparkCAD. sparkCAD is asked again at that moment, so a check-out made just before counts at once.
  - Looking, measuring, sections, export and Save As always work. A design without a vault number, or whose number sparkCAD does not
    know yet, is never locked. A part edited inside an assembly needs its own check-out as well as the assembly's.
  - Save As: the design carries the file it belongs to, so the copy knows it is one. It is free to edit, and the next SR Drawing click
    gives it and the parts inside its file new numbers; linked parts keep theirs. If the engineer has the first model checked out, SR
    Drawing asks whether this file takes its place.
  - sparkCAD cannot be reached, or nobody is signed in: the model stays locked, except that an answer already given in this Fusion
    session still counts, so an outage does not stop the engineer who has the part out.
  - SR Drawing itself writes no numbers or names into a locked design; it still makes the drawing.
- Tried and dropped: Fusion's own Read-Only For Me (it opens a box on each model, and still lets the model be changed); a text on the
  canvas (Fusion then counts the design as changed); stopping the save event (Fusion does not support it).
- Limits: Fusion only lets an add-in stop commands. A change made by another add-in or a script, or by a command SR Tools does not know,
  gets through; it can then not be saved to the file or to the vault.
- Tests: `tests/test_vault_lock.py`; live in work Fusion on test parts (locked part, locked assemblies, checked-out part, Save As copy).
- Reopen if: Fusion lets an add-in cancel a save, or engineers miss the status bar text.

## ADR-204: The Spark logo is locked on Spark's own drawings (2026-12-22, Daniel in words; replaces the per-PC logo of ADR-149, amends ADR-097)
- Context: Daniel: "Title block logo needs to be locked in for spark owned designs". Any engineer could upload a picture, type another
  company or clear it, and each PC showed what was saved on it, so two PCs could print different title blocks.
- Decision:
  - A design is Spark's unless its Customer field names someone else. A Spark design always shows the Spark logo in the COMPANY row,
    on sheet 1 and on every later sheet. The editor shows it with a lock and offers no way to change, clear or replace it. A picture
    or name saved earlier, on the PC or in a company format, does not win over it.
  - A customer's design shows the customer's name, or their logo once one is uploaded. That is kept in the drawing, not on the PC, and can
    be undone. Emptying the Customer field makes it a Spark design again.
  - sparkCAD holds the logo and hands it to SR Drawing at sign-in; the PC keeps a copy, so work goes on when sparkCAD is
    away. A saved drawing carries the logo with it, so the sheet drawn on the server at release is the same. Until a PC has the logo,
    the row reads SPARK ROBOTIC. The logo is never in this public repo.
- Rejected: the logo inside this repo (public); a file each engineer puts on the PC (they would differ); guessing the customer from the
  part number.
- Tests: `tests/test_company_logo.py`, `tests/test_logo_pdf.py`.
- Reopen if: Spark changes its logo (change it in sparkCAD), or the vault's own customer field should fill in Customer by itself.

## ADR-205: A big assembly gets as many exploded views as it takes for a balloon on every item (2026-12-22, Daniel's standing rule; amends ADR-201)
- Context: ADR-201 stopped at 40 balloons on one sheet, so the AOI (176 BOM items) left most items without one. Daniel's rule: progressive
  exploded views, as few as possible, and every part gets a balloon.
- Decision, for a new drawing of an assembly with more than 40 BOM items:
  - First the whole machine with its subassemblies in one piece and the loose parts ballooned; then each subassembly on its own. Two
    small ones (20 items or fewer) share a sheet. One with more than 40 items is cut into neighboring stretches, "1 of 3".
  - An item none of these views shows (it sits inside or behind something) gets another view with one piece of each such item, tried
    twice. A part under 3 % of the size of the largest one beside it gets a view of its own; views of up to 3 items share half a sheet.
  - An item gets its balloon once, in the first of these views that can show it. All views are one Undo.
  - A caption that would sit under balloons or their lines moves below them. Its width is now measured, not estimated.
- Update 2026-12-25 (a real machine and its enclosure, 6 and 7 rows by ADR-317): on an exploded view a leader ends on an edge with
  no other item within about 1 mm, on the part or copy of the row that has one. Before, two leaders of seven ended in the gap
  between two parts. A view title wider than 110 mm goes over more lines; a long sub-assembly name ran over the border.
- Limits: 40 and 20 are our picks for what stays readable on an 11x17 sheet. A subassembly inside a subassembly has no view of its own.
- Tests: `tests/test_first_explode.py`, `tests/test_balloon_tips_clear.py`. Pictures: `renders/2026-12-22-aoi-exploded-sheets/`.
- Reopen if: engineers want the sheets in build order, or find 40 balloons too many.

## ADR-206: A dimension goes where its feature can clearly be seen (2026-12-22, Daniel in words; continues ADR-160, ADR-190)
- Context: Daniel: "Dims must only be placed in views where the feature can clearly be seen. I.e. a view where the feature would have been
  created or sketched, typically. Some exceptions are section views, and detail views for complex holes or features, and similar".
- What was true already: the sizes SR Drawing places by itself (overall sizes, the Dimensions sheet, hole callouts) use only lines
  the view really shows, a hole only from its open side; a hole that no view shows, or a tilted one, is listed in Checks.
- Decision: the engineer may still dimension anything, but Checks lists a dimension or hole callout that sits on a hidden (dashed) line,
  and a click goes to it. It is a warning, never a block: a section or detail that shows the feature clears it. A line that also
  shows as a visible one in the same place is fine.
- Limit: a wireframe view draws hidden edges solid and does not keep which ones they are, so nothing is listed there.
- Checked: FH-201 with its Dimensions sheet and FH-200, with and without hidden lines: none of the automatic sizes is on a hidden line.
- Tests: `tests/test_sheet_checks.py`.
- Reopen if: engineers want it to stop the release, or two like features behind each other in one view are still mixed up.

## ADR-207: A design keeps the part numbers it was given, saved or not (2026-12-22; amends ADR-072, ADR-169)
- Context: SR Drawing takes a number for every made part of a design as soon as it is clicked. Fusion forgets them when the design is
  closed without saving, so the next click took new ones. In the tests of 2026-12-22, five clicks on designs that were not saved used up
  233 part, 152 sub-assembly and 4 assembly numbers.
- Decision:
  - The numbers sparkCAD gives are noted on the PC per Fusion file and component. The next click on that file uses them again.
  - A design that was never saved in Fusion gets no number: the drawing opens as a DRAFT and says to save the design first.
  - A Save As copy is another file, so it still gets its own numbers.
  - When sparkCAD refuses halfway, the numbers already given are used by the next click instead of listed for typing in.
- Rejected: taking numbers only once Rename is pressed (the engineer should see the number they approve); one pool of unused numbers
  (a number could end up in two designs); saving the engineer's design for them.
- Limit: the note is on the PC. Another PC that opens the same unsaved-number design takes new numbers.
- Tests: `tests/test_drawing_job.py`.
- Reopen if: two PCs working on one large new assembly use up numbers often enough to need the note in sparkCAD.

## ADR-208: A tolerance block for every process (2026-12-22, handbuilt-cad 0096, its DRAWING-RULES 58; amends ADR-166, ADR-168)
- Context: Daniel: every tolerance block is standardized in handbuilt-cad and copied here. Its new version has a block for every process he
  named, with ranges shops publish, "as appropriate for various materials also".
- Decision: the process note's words pick the block (`sheet2d/processes.py`), the same words and values as handbuilt-cad:
  - FDM: ±0.5% of size, never under ±.020 in / ±0.5 mm. MJF, SLS and SLA keep ISO 2768-c.
  - Machined plastic and wood: ISO 2768-c, by the model's material. Machined metal is unchanged.
  - CNC router and CO2 laser: cut rows of their own (±.005), called CUT PART on a flat part. "CNC ROUTED" printed the machined rows before.
  - Circuit board and harness: shop rows; they name no standard. Engraved marks add one row for their position.
  - An assembly gets the general block whatever its note says (Daniel: "Assemblies always require the same generic block").
- Our pick: an assembly whose note says harness or circuit board gets that block, because here a harness is always an assembly.
- Not copied: handbuilt-cad stops before a part's first drawing and asks how it is made (rule 58a). Here the note is suggested from the
  model and the engineer edits it (ADR-166). In BACKLOG.
- Checked: 1,440 combinations of process, material, unit and thickness print the same text as handbuilt-cad 0096.
- Tests: `tests/test_process_blocks.py`, `tests/test_cut_only_block.py`. Pictures: `renders/2026-12-22-process-blocks/`.
- Reopen if: handbuilt-cad changes rule 58.

## ADR-209: A parent view drives its children; each sheet has its own scale; DATE is back in the title block (2026-12-22, Daniel in words; amends ADR-037, ADR-077, ADR-097)
- Context: Daniel, on two marked-up screenshots: "parent view drives the children, always. children scale did not change when i edited the
  parent scale - it must. children can be "orphaned" from parent views, allowing them to behave as fully independent, separate
  drawing views"; "child views must match parent view Display settings"; "I need to be able to change the sheet scale per sheet. if
  sheet scale changes, all views on that sheet must change with it, respectively (larger or smaller in the same number of steps)";
  "ADD DATE TO THIS ROW. MAKE DRAWN AND APPROVED SMALLER TO FIT". His title block said 5:1 while the front view was at 2:1.
- Decision:
  - A child is a projected view or a section. It always shows its parent's scale, mode and quality, on any sheet. Its own
    controls are grey and say which view it follows. Break link makes it independent (a section keeps its cut line).
  - A new projected view or section starts as its parent, no longer at the drawing's View quality.
  - A detail draws its parent's lines; its scale stays its own and moves the same number of steps as its parent's.
  - Real threads on a section goes to the details and sections made from it.
  - A sheet's scale is that sheet's only. Every view on it moves the same number of steps on the standard list; a scale that is
    not on the list, or would leave it, changes by the same factor.
  - The scale of the sheet's main view (the one that drives the others, or the only straight-on one) is the sheet's scale, so the
    title block always agrees with it. The 3D view then keeps its size and prints its own scale.
  - Double-click SCALE in the title block opens that sheet's scale.
  - Views stay where they are when a scale changes (ADR-037).
  - The title row ends DRAWN BY (initials), APPROVED BY (initials and date, stamped at release), DATE (the day it was drawn).
- Rejected: a child that may differ until the next change of its parent ("always"); moving children closer or apart by themselves.
- Limit: a drawing saved before this keeps its views as they were until its parent view or sheet scale is changed once.
- With handbuilt-cad first, then here: values centered in the dimension line, extension lines from the feature, no balloons on the first
  3D view, the 3RD ANGLE box under the tolerances (handoff of 2026-12-22, BACKLOG).
- Tests: `tests/test_view_family.py`, `tests/test_title_block_signoff.py`. Pictures: `renders/2026-12-22-parent-views/`.
- Reopen if: engineers want one child at another scale while it still lines up with its parent.

## ADR-210: A part number Fusion shares between files never changes a vault part's own number (2026-12-22, Daniel in words; continues ADR-203, ADR-207)
- Context: Daniel: "if a part we save to the vault has a "shared" part number, will it be ignored and we can go on our merry way?"
  Fusion can put several files under one part number. Autodesk's help says a new number on one of them goes to all of them, and that
  only the primary file may change the number and description. A Save As copy kept under the shared number would so give its new
  vault number to the released part it was made from.
- Decision:
  - The number a design notes for itself (ADR-203) wins over the number Fusion shows, for the design and for a linked part in an assembly.
  - When Fusion shows another vault number for it, nothing is written back (that would change the other file). The editor says which
    number counts and which click takes the file out of the group.
  - When Fusion refuses a number, the design notes it and the drawing and the save go on with it.
  - A number typed over by hand on the design's own file is told apart from a shared one by the file's note (2026-12-25). Rebuild and Checks then say that it was changed by hand, that the
    drawing keeps its number, and to put that number back in Fusion's Properties.
  - A design taken out of the group gets its own number written back by the next SR Drawing click.
- Not used: Fusion's own BOM export and "used in" list; SR Drawing's parts list already has what sparkCAD needs.
- Limit: built from Autodesk's help and tested with stand-ins, not yet in Fusion. Another file in the group may still show the
  wrong number in Fusion. Autodesk documents a call that gives one file a number of its own; try it live before using it.
- Tests: `tests/test_shared_part_numbers.py`.
- Reopen if: the live test shows Fusion behaves otherwise.

## ADR-211: SR Tools keeps the Fusion preferences sparkCAD needs, on every connection (2026-12-22, Daniel in words; cards K7a, K8a)
- Context: Daniel: the add-in must apply the required settings "no matter what", for a new user or another PC, "only overwrite
  those settings", and "double check every time it connects to SR tools", because "fusion randomly loses settings all the time,
  like after an update". "You have to allow modification of fusion settings for everything else unrelated." The required values are
  his own: "auto save on close" disabled, "default type is set to part or assembly, and i do not use hybrid by default", "all
  internal parts are saved as external files", and his reference and timeline settings. Fusion already carries a user's preferences
  to every PC they sign in to (Autodesk help, "Work with Fusion preferences"), so no copy of anyone's file is kept (no backups).
- Decision:
  - One required set lives in the add-in (`srdp_lifecycle/fusion_settings.py`). At Fusion start, at every SR Drawing click and each
    time a model comes to the front, SR Tools sets each one that is wrong, reads it back from Fusion, and counts it as done only when
    Fusion returns an accepted value.
  - The set: Default design type is never Hybrid (Hybrid becomes Part; Part, Assembly and the electronics types are left alone);
    Automatic save on close = off; Default Edit-in-Place behavior = Associative (Fusion's default and Daniel's value).
  - A put-back is said once per Fusion session, with the note that nothing else was touched. A preference Fusion does not take, or
    an older Fusion that does not have it, is said once per session with where to set it by hand; it is tried again on every connection.
    (Changed by ADR-213: nothing is said; a preference that is not in place stops Save to vault instead.)
  - No other preference is ever written, the Preferences window is never locked, and no preferences file is restored.
- Not yet enforced (Daniel's values, read from his preferences file on the work PC, written 2026-12-22 16:20 ET): "Assembly
  reference type" = `Legacy` (read as Timeline-based context), "In Hybrid designs create new components as" = `1` (External by his
  words), "New in-place component relationship behavior" = `CreateAutomatically`. Autodesk's API lists none of them. Fusion keeps
  that file in memory, rewrites it and syncs it to the Autodesk account with a checksum; a write under a running Fusion is lost and
  a bad write can reset every preference, so writing it was not built. Default Modeling Mode (the timeline) has an API property, but
  his file does not record it (Fusion's default), so its value waits for a read in Fusion.
- Open conflict, told to Daniel, not changed: with Associative edits and the Timeline-based context, an in-place edit that
  references a neighbor adds a feature to the assembly and reserves it, so a part's own check-out is not enough for it (H4a).
- Limit: built from Autodesk's API help and tested with stand-ins, not yet in Fusion. That `isAllowReferencesDuringEditInPlace` is the
  "Default Edit-in-Place behavior" preference is read from its description, not tried.
- Why the preferences get lost (found 2026-12-23 in Fusion's logs on the work PC): a Fusion session in the cloud, started for an
  agent, puts a nearly empty preferences file (1,956 bytes) in the engineer's Autodesk account. The next Fusion start on a PC takes
  the account's file when it is newer than the last one that PC recorded, and the full one (155 KB) is gone. Proven for one file, the other
  losses fit. No Fusion update and nothing in SR Tools did it. So: no cloud Fusion session under an engineer's account. The
  full file, written back with Fusion closed, held over two starts and was uploaded; SR Tools' three preferences were right after it.
- Tests: `tests/test_fusion_settings.py`.
- Reopen if: the live test shows a preference does not hold, or Autodesk opens the missing preferences to add-ins.

## ADR-212: The PC remembers the sparkCAD sign-in, so the password is typed once (2026-12-22, Daniel in words; replaces part of ADR-128)
- Context: Daniel: "i need the SR addin to remember my login so i only have to enter my password once. our PCs are all locked with
  credentials, so unattended computers are secured. the app doesn't require sign in every time SR drawing is used. so make it remember."
  ADR-128 kept the sign-in in memory only: gone when Fusion closed or after 12 hours, and the editor asked again after an hour.
- Decision:
  - The password is never stored. What is kept is the platform's session (its renewable sign-in), in one file in the SR Drawing
    settings folder (`sparkcad-sign-in.bin`), locked with Windows' own per-user protection (DPAPI): only the same Windows login on the
    same PC can read it (`srdp_lifecycle/kept_sign_in.py`). It is tied to the vault address in `vault.json`.
  - Fusion, the sheet process and every editor window use that one file, so one sign-in covers them all, also after Fusion or the
    PC restarts. The platform turns the renewal token over at each use and ends a session whose old token is used again, so
    only one program renews at a time (a lock file beside it) and the others take what it kept.
  - No time limit: `sign_in_hours` is gone from `vault.json` (an old file's key is ignored). It ends on Sign out, or when the
    platform refuses the renewal (access removed, password changed, a session limit set on the platform); then the password is asked again.
  - Only an Engineer's sign-in is kept: the server is asked first, in Fusion's sign-in window and in the editor (ADR-132 stays). Each
    time the editor opens, the server is asked again; a login that is no longer an Engineer's is forgotten on the PC.
  - Sign out: a small link beside the name in the editor's header (picked by the project coordinator for Daniel, who can still say
    no). It forgets the sign-in on this PC for Fusion and every editor window and ends that one session on the platform; sparkCAD in
    a browser and other PCs stay signed in.
  - The hand-over of an access token from Fusion to the editor (the `SRDRAWING_SIGN_IN` environment variable, and in the new-read
    call) is deleted: one path per result.
- Limits: a PC that cannot protect the file (not Windows) keeps nothing; the sign-in then lasts until the program closes. Another
  program running under the same Windows login could read the file, as it could a browser's saved sign-in. When sparkCAD does not
  answer, nothing is forgotten and the editor stays closed until it does.
- Tests: `tests/test_kept_sign_in.py`, `tests/test_editor_sign_in.py`.
- Reopen if: engineers share one Windows login (then a sign-in per person at each start is needed again), or the platform sets a
  session time limit that makes the password come back too often.

## ADR-213: Save to vault takes only a file built the vault's way; the preferences are put back silently (2026-12-22, Daniel in words; card K7a; replaces ADR-184, amends ADR-211)
- Context: Daniel: "it is not good enough for it to simply 'put back' the settings it needs on every connection. the model being
  saved to the vault must have been created with those settings in place. assemblies may not contain internal only parts except
  for sr fasteners. any other fasteners must be external files. all components and parts must be external files. all subassemblies
  must be external files... there needs to be checks for these... the settings override should happen silently". Earlier the same
  day: inside-only parts "must be blocked hard because it'll break everything", "unless it's being saved as a multi body part";
  no "hybrid" files "unless it's a single part"; no file with more than one assembly or configuration.
- Decision: Fusion does not record which preferences were set when a model was made, so the file itself is checked. Save to vault
  is refused (`flow.built_blockers`, first in `flow.vault_blockers`, shown when the window opens and checked again at the save) when:
  - a part, sub-assembly or fastener lives only inside the file. Only SR Fastener hardware (its `srfastener` mark) may. The line
    names up to five and counts the rest. A part with several bodies is one file and goes through.
  - the design is Hybrid and holds components (`Design.designIntent`; a Hybrid design that is one part is taken);
  - the design is a configured design or one of its configurations;
  - a required preference (ADR-211) is not in place when the model is read.
- The preferences are put back without a message (replaces ADR-211's once-per-session boxes). Nothing else changed in ADR-211.
- Replaced and deleted (one path per result): ADR-184's path that saved inside parts as items of their own (the "Parts inside
  this file" list in the Save to vault window, the extra Fusion read per inside part, the "Saved from inside" check-in note).
  Kept: opening an item that was saved that way before still starts its first drawing.
- Limits: a model made under wrong preferences but built right passes, and that is meant. Tried in work Fusion 2707.1.38 on
  2026-12-22: all three preferences exist there, were put back from wrong values and read back right; a Part design cannot hold
  a second component at all; an Assembly and a Hybrid design with a part inside were refused with the right lines. A Fusion
  older than November 2026 has no default-design-type preference and would be stopped at every save. FH-200, the AOI and weldments with pieces inside are refused until split.
- Not built yet: the one-click split into linked files (K7a; trial on a copy of the AOI first); the same checks inside linked
  files (each is checked at its own save); the vault writing number, description and file name back into Fusion, with a block
  when Fusion refuses (thread "Fix part types in Save to vault").
- Tests: `tests/test_built_for_the_vault.py`, `tests/test_fusion_settings.py`.

## ADR-214: One question turns the parts inside a file into linked files of their own (2026-12-22, Daniel's card K7a; continues ADR-213)
- Context: K7a, Daniel's pick: "Block, offer one-click split": Save to vault refuses parts that live only inside a file
  (ADR-213), and the add-in offers to split them. Fusion has no "make external" command (Autodesk forum, staff replies 2023 and
  2025); its API can save a component as a new file (`Component.saveCopyAs`) and insert a file as a link
  (`Occurrences.addByInsert`, same project only).
- Decision: at an SR Drawing click, after the names and numbers are in place and before the model is read, a design with such
  parts gets one Yes/No question that names them (Fusion's own message box; no new button, command or window). Yes: each part,
  deepest in the tree first, is saved under its name into the design's own folder, then every placement of it is replaced by the
  linked file at the same spot (shown or hidden and grounded carried over) and the inside copy is deleted. A sub-assembly is saved
  after the parts in it are links. SR Fastener hardware stays inside. Then the parts are read again and the drawing goes on.
- No: nothing changes; the drawing is made and Save to vault stays refused.
- Never asked on a vault model that is not checked out to the engineer (ADR-203) or on a design never saved in Fusion.
- A part is changed only once its new file is in Fusion's folder: a save that fails, or does not finish in 60 s, leaves that
  part and every part after it as they were. The first failure stops the split, and the editor's note says which case it is:
  nothing changed (the first file never arrived), or how many parts are linked now, where it stopped and which are still
  inside. Clicking SR Drawing again goes on with the rest; closing the design without saving takes the split back (the new
  files stay in the folder, unused). Added 2026-12-23; before that a stopped split broke the editor's list of notes.
- While SR Drawing waits for one new file (90 s at most), the save lock (ADR-219) lets that save through: it writes a new
  file, never the protected model. Added 2026-12-23 as the likely fix for the trial below; not yet tried in Fusion.
- Limits, known before the live trial: joints and references to the inside copy are expected to be lost; the question says so.
  Not known: whether the new file carries the part number and description, what a timeline design records, time on a big import.
- Tried in work Fusion 2707.1.38 on 2026-12-22 (the split calls run by a script, not through the SR Drawing click):
  - A scratch Assembly design with a sub-assembly, a part in it and a part placed twice (once hidden): all three became linked
    files, about 10 s each; every placement kept its position and its shown or hidden state; the timeline stayed valid; the
    design saved; Save to vault's check (ADR-213) then found nothing inside.
  - The new file keeps the description but gets a new date-style Fusion part number: its vault number has to be written in its
    own design (thread "Fix part types in Save to vault").
  - NOT passed: on a Save As copy of the fuel hanger test assembly (an imported STEP, vault notes copied with it) no part's save
    ever finished and nothing was changed. Settled by the second trial below.
  - The AOI test copy could not be used: its links into another project are broken, and Fusion then refuses to list the parts
    (`allOccurrences` fails), which stops every read of such a file, not only the split.
- Tried again in work Fusion 2707.1.38 on 2026-12-22 21:34 ET, under the save-only lock (ADR-219), split calls run by a script:
  - On the same fuel hanger copy one part's save now finished in 9.5 s; no command was cancelled. The earlier failure happened
    under the old lock (ADR-203, edits blocked too) and did not come back, so that lock is taken as the cause.
  - A fresh import of the same STEP, saved under a plain name (imported as Hybrid, set to Assembly): all 19 inside components
    became linked files, 6 to 22 s each, under 4 minutes in all; nothing was left inside, the timeline stayed healthy, the
    design saved.
  - Seen: an imported STEP wraps each part "NAME" in a one-part sub-assembly "NAME (1)"; both become files (19 files for about
    10 real parts), and bought hardware from the STEP becomes files too (ADR-213 wants that).
    That trial listed raw components. In the click itself the wrapper was never asked about (ADR-174), but the file went into
    it, so the next read took the leftover wrapper for a new sub-assembly inside the file and Save to vault stayed shut.
- Tried at a real SR Drawing start in work Fusion on 2026-12-22 23:30 to 23:50 ET (integration build, test login): the question
  comes up after the names window; No makes the draft and keeps the save blocked. Yes showed two faults, both fixed here:
  - The save lock let the split's save through but afterwards said "Fusion saved PRT-0322, and SR Tools could not stop it";
    the box held Fusion past the 60 s limit, so nothing was split. The check after a save now skips the split's own files.
  - Fusion's cloud gives every new file a date-style number, so a bought gearbox lost its maker's number (PLE60-10) and the
    next click would have counted it as made (ADR-232). A number written right after the split is overwritten a few seconds
    later; one written later stays in the cloud, without saving the file. SR Drawing now waits 15 s after the last part,
    writes each part's number and description into its new file, and looks again until nothing had to be written (six looks
    at most, then it says which file to fix). This replaces "its vault number has to be written in its own design" above.
- **One imported part = one file** (2026-12-23, continues ADR-174): the linked file takes the place of the outermost component
  that only holds the part, at the combined position; hidden when any of them was hidden. The file has the part's own name, also
  when the innermost component is called COMPOUND, and takes a number or description typed only on the outermost one. A
  sub-assembly whose name says something else stays. A wrapper that also holds a sketch, a joint, a mesh or construction
  geometry is kept, because removing it would lose that.
- **Same place or not at all** (2026-12-23): when Fusion gives the box of the old and of the new placement and they differ by
  more than 0.01 mm, the new one is taken out, the old one stays and the split stops. Since 2026-12-25 for every placement of that part: one part is never half linked, half inside.
- **Remove, not Delete, in a design with history** (2026-12-25, seen in work Fusion on ASY-0042): Fusion's Delete takes back the step that made a part. A part made from a loose solid
  (ADR-316) went away, but the solid was back in the assembly beside the linked file. Remove is a step of its own: the solid stays gone, also after the design is computed again (tried with
  one and two solids, in the design itself and in a part, and placed twice). A design without history has no such step, so Delete stays there. After each part the solids in the assembly are
  counted: one too many, or a part that did not go, takes the linked file out again, and the engineer reads how to do it by hand.
- Tried in work Fusion 2707.1.38 on 2026-12-23 00:49 ET (script, fresh import of the fuel hanger): stopped at the first part, "did
  not land in the same place", and nothing moved. Measured at 00:52: the part was in the right place; `boundingBox` of a file
  just linked in is all zeros for about a second, while `preciseBoundingBox` is right at once. The check reads that one now.
- Passed in work Fusion on 2026-12-23 00:57 ET with that check: the fuel hanger import became 9 linked files (19 before), the
  clamp with two components round it included; 7 to 11 s each, 2.5 minutes in all. No body moved, nothing was left inside, the
  save check found nothing, and a maker's number typed only on the outer component was in the new file. Not tried live: a part
  that is turned or placed more than once (tests only; the place check refuses a miss), and reading the number after a reopen.
- **A finished split is saved** (2026-12-23): until the design itself is saved, its file in the hub still holds the parts inside
  and nothing uses the new files, while sparkCAD may already hold the split version. So once every part and its number is in,
  SR Drawing saves the design once, with the engineer's other changes in it (the question says so), and waits for Fusion to have
  it. The rule of the Save button applies to every file that save writes (ADR-219); a refused or failed save is said in the
  editor, with "Save the design in Fusion too". A stopped split is not saved, so it can still be taken back, and its note says
  that.
  Passed in work Fusion on 2026-12-23 05:11 ET (this build run as an add-in, signed out; a new Assembly design with a block and
  a pin placed twice, once turned 90 degrees): one new version, an earlier unsaved change saved along, no box but the question,
  49 s in all. Reopened from the hub: both are linked files with their numbers, and no placement moved. Not seen: a close by hand.
- Tests: `tests/test_split_inside_parts.py`, `tests/test_vault_lock.py` (stand-ins).

## ADR-217: A part's old number goes to sparkCAD when it takes its vault number (2026-12-22, Claude Code, built overnight at Daniel's word; continues ADR-174)
- Context: ADR-174 replaces an old number of ours in a part's name (`FH-201`) with a vault number, and from then on nobody could
  find the part by the number people still say. sparkCAD now keeps old numbers per part and searches by them (IAP DECISIONS
  "OLDNUMBERS", database step 0276, `scad_note_old_number`).
- Decision: when step 2 gives a vault number to a part whose name carried an old number, SR Drawing tells sparkCAD that old
  number for it (`flow.note_old_numbers`, `HttpVault.note_old_number`). No button, no question (ADR-072). The vault accepts it
  only for a number that engineer reserved or has checked out, keeps one copy, and refuses a number in the vault's own format.
- It never stops a drawing: a server without the call, a refusal or no answer is skipped silently and told again on the next
  click, as long as the name still holds the old number. The engineer can also type old numbers on the part's Data Card.
- Limits: stand-in tests only; not tried from Fusion against staging (the IAP change waits for Daniel's merge). A number that
  was reserved and then left unused keeps the old number until it is typed away on the Data Card of the part that has it.
- Tests: `tests/test_lifecycle_flow.py`.
- Reopen if: engineers want to confirm old numbers before they are stored.

## ADR-218: handbuilt-cad's new drawing style: value in a broken dimension line, the projection box under the tolerances, one simple tolerance block, no balloons on the assembled view (2026-12-22, Daniel in words and by handbuilt-cad 0098 to 0103; amends ADR-121, ADR-150, ADR-155, ADR-158, ADR-161, ADR-168, ADR-182, ADR-201, ADR-208)
- Context: Daniel's notes on two editor screenshots: "center on the dimension line. break the line under and just next to the value";
  "extension line just past the dim line arrows, and a few pixels away from arrow head"; "extension lines must all be this distance
  from the measured feature line, with a small offset between them so they do not touch. extension lines should avoid crossing
  drawing edges or boundaries if possible"; "don't put item balloons on the initial 3d view unless there's no other place to show
  them"; and a 3RD ANGLE box drawn at the bottom of the tolerance block. On the tolerance block, in handbuilt-cad: "I liked it
  better when we just used this" (the .X / .XX / .XXX rows). handbuilt-cad leads the template (ADR-164) and built all of it first
  (DRAWING-RULES 26, 43, 58, 62, 77, 92).
- Decision:
  - A linear dimension's value is level and sits in the middle of its line, which is broken 1 mm each side of it, on vertical
    dimensions too. A value too long for its line goes just past the far end and the arrows turn inward from outside.
  - An extension line starts 1 mm from the measured edge and ends 1 mm past the arrow. Ordinate lines use the same gap.
  - An overall size measures from the drawn edge nearest its side, not from the corner of the view's box, and takes the side where
    its extension lines cross the fewest drawn lines, then run the least alongside the view. A tie keeps below and left.
  - The projection symbol and `3RD ANGLE` or `1ST ANGLE` are one box across the bottom of the tolerance block, level with SOURCE,
    the words at the title block's value size. SOURCE takes the title block's full width.
  - Every tolerance block reads the same: the unit, `TOLERANCES:`, a row per number of decimals (`.X`, `.XX`, `.XXX`; metric
    `X.X`, `X.XX`), `ANGLES ±1°`, the ASME line. The values follow how the part is made; a note naming several ways takes the
    loosest of each row. Sheet metal names its cut and the press brake, a weldment names welding. Metal cut over .13 thick holds
    `.XXX` to ±.015 at best; a bend longer than 24 in makes the angles ±2°. A harness keeps length rows of its own; engraved
    marks add one row. The table is `sheet2d/processes.py` `DEC_TOL`, copied from handbuilt-cad `dwg.DEC_TOL`.
  - So a dimension that follows its row prints no tolerance of its own on any drawing, metric ones included.
  - When the exploded views are on the drawing, the first sheet's assembled 3D view loses every automatic balloon whose item has a
    balloon on another view. An item no other view shows, and a balloon the engineer placed, stay.
- Removed in the same change: the ISO 2768 rows in mm and in inches, the ISO 13920 rows, the sheet metal rows by feature, the
  cut-only block, and the FDM and circuit board blocks (ADR-150, ADR-155, ADR-161, ADR-168 and ADR-208 printed them).
- Rejected: keeping a second block style for any process ("pick and choose, or combine them" is one table).
- Limit: a drawing made before this keeps its balloons and its dimensions' places; its tolerance block and dimension style change
  the next time it is opened. A format an engineer saved before this keeps the small projection box in the title block.
- Not copied yet (BACKLOG, Next): inch drawings at 2 places, the BOM on top of the title block, overall sizes as ordinates on sheet
  1, a listing in Checks when an overall size crosses a line on every side, leftover balloons moved to the front, top or right view
  before the assembled view.
- Tests: `tests/test_dimension_style.py`, `tests/test_process_blocks.py`, `tests/test_first_explode.py`. Pictures:
  `renders/2026-12-22-hb-style/`. Checked in a browser on FH-201, FH-200 and the AOI; not yet in Fusion.
- Reopen if: handbuilt-cad changes a value or the layout; it changes there first.

## ADR-219: Fusion stops only the save over a vault model that is not checked out (2026-12-22, Daniel in words and card H4a; replaces the edit block of ADR-203)
- Context: ADR-203 stopped every command that changes a model the engineer has not checked out. Daniel, the same day: "you can open
  and edit any file on your own PC, just like a document. but you cannot SAVE over the protected copy ... i can edit it, but i will
  either have to save it to my PC as a private file, or discard changes. so what fusion should actually do is block SAVES to protected
  files". And card H4a: each file belongs to whoever checked it out first; a part's position belongs to the assembly's engineer.
- Decision:
  - Anyone can open and edit any model. Nothing pops up while editing; the status bar says `PROTECTED` and why, or checked out by you.
  - A save over a vault model is stopped unless that engineer has it checked out. The message says why and offers the ways on: Save As
    (the work becomes a file of their own), open the part in sparkCAD to check it out, or keep working. To drop the changes, the file
    is closed without saving. Save on a model with nothing to save says nothing.
  - A save is watched in three places: the save commands before they run (so the message comes before Fusion's description
    window), the save itself (Save on Fusion's "unsaved changes" prompt, automatic saves), and after a save, where one that got
    through is reported and never hidden.
  - A part changed inside an assembly: Fusion saves the assembly together with the parts changed in it, or none of them. So every
    file of that save needs the engineer's check-out, and the message names the one that stops it. When only their own parts
    changed and the assembly is someone else's, the message offers to save those parts on their own; the assembly is not written.
  - Unchanged from ADR-203: Save As and its copies, designs that are not in the vault, what counts when sparkCAD cannot be reached,
    and that SR Drawing writes no names or numbers into a model that is not checked out.
- Deleted with it: the lists of commands that count as a change.
- Tried in work Fusion v2707.1.38 on scratch files, 2026-12-22 (answers made up, sparkCAD not changed):
  - Save button and saves by script on a protected part: stopped, version unchanged, changes kept.
  - The save itself, with the command watch off: `isOperationCancelled` stops it, version unchanged. (ADR-203 called this
    unsupported; that was wrong.)
  - Save on the "unsaved changes" prompt at close: stopped; Fusion then asks "Failed to save document. Close document without
    save?", and our message follows only if the file stays open.
  - A part changed in place, both files the engineer's: one save writes a new version of both, although Fusion does not mark the
    assembly as changed. The part someone else's: nothing is written. Stopping only the part at the save itself stops the whole
    save, so a save cannot leave one file out. The assembly someone else's: nothing is written either; the same part saved from its
    own window writes only the part.
  - A checked-out part saves as usual.
- Limits: tried with Daniel's preferences only (Associative edit in place, timeline-based assembly reference); the "Timeless"
  reference type has no API and was not tried. Automatic versioning and save on close are off on Daniel's PC and required off
  (ADR-211); they go through the same save and were not tried on their own. A save through a path SR Tools does not see is
  reported afterwards, and the vault refuses such a file in any case (ADR-202).
- Tests: `tests/test_vault_lock.py`.
- Reopen if: a save path turns up that cannot be stopped, or engineers want the pop-up back while editing.

## ADR-221: More of handbuilt-cad's template: inches to 2 places, the parts list on top of the title block, overall sizes as ordinates, SIZE in hole tables, asking how a part is made, the weld table, a sheet size list (2026-12-22, by handbuilt-cad DRAWING-RULES 50, 50a, 52, 58a, 102a, 103; amends ADR-121, ADR-135, ADR-160, ADR-182)
- Context: ADR-218 copied the dimension style and left three handbuilt-cad 0103 rules open. handbuilt-cad leads the template
  (ADR-164). Daniel there: "Decimal places follow the fit, not the machine"; "don't put the bom right under the rev log. both
  tables need room to expand. always try to keep these on opposite ends or sides of every drawing"; "do not mix dim types".
- Decision:
  - An inch part or assembly drawing prints sizes, ordinates and hole callouts to 2 places. A sheet metal part and a weldment
    keep 3. A dimension's own decimals or tolerance still win, so a tight-fit hole gets 3 places from the engineer. Metric is
    unchanged. `sheet2d/units.py` `shown_units` is the one place that decides.
  - An assembly's first drawing puts the BOM on top of the title block as a parts list: header row at the bottom, item 1 just
    above it, later items upward (`anchor: above_title`, `model.bom_up`). It stops 25 mm under the rev log
    (`model.BOM_REV_ROOM`); the rest goes to BOM sheets as before. The views are laid out clear of it
    (`viewsheet.arrange(keep=)`, `parts_list_room`): the trimetric goes left of it or above it, and a later change of scale
    keeps clear too. The bottom-left anchor stays for drawings made before this and for a table the engineer puts there.
  - A new part drawing with a Dimensions sheet gives each overall size once, as the far ordinate line of the front view
    (width, height) and the right view (depth), without parentheses; sheet 1 then leaves that plain overall size out
    (`partdims.overall_given`). A size no far line gives stays on sheet 1. Drawings made before keep their plain sizes and the
    parentheses.
  - A hole table row carries its own SIZE, the hole's full callout (`TAG | X LOC | Y LOC | SIZE`, handbuilt-cad DRAWING-RULES
    52); the column is as wide as its longest callout and the size lines under the table are gone. The flat pattern sheet's
    table keeps its size lines for now (its column has no room; BACKLOG).
  - A part's first drawing asks how the part is made (handbuilt-cad DRAWING-RULES 58a). The drawing is still made at once,
    with the model's best guess as the note; the editor then asks once, the guess first, and Save to vault asks again until
    it is answered. The answer is the Process note, kept with the drawing (`process_confirmed`), and Checks lists it while
    open. Typing the note or pressing its suggestion also answers. Sheet metal parts and weldments have their own
    questions; assemblies are never asked; drawings made before never ask. It uses the editor's existing question window,
    no new one (ADR-072).
  - The editor's Sheet tab has a Sheet size list (the standard ANSI and ISO sizes and the drawing's own): one size for every
    sheet of the drawing (`set_sheet_size`, which existed without a control). Views stay where they are; Checks lists what
    sits off the frame afterwards. Daniel asked how sizes are changed (2026-12-22); a list in an existing section, no new
    button or window.
  - A weldment can carry a weld table (handbuilt-cad DRAWING-RULES 103), off until the engineer ticks Weld table in the
    Weldment section: each weld gets a number, W1, W2 ..., boxed in the tail of its symbol in place of the process; welds
    equal in kind, side, sizes, length, process and marks share a number and a row; columns
    `WELD | TYPE | SIDE | SIZE | LENGTH | QTY | PROCESS`, QTY the places added up, LENGTH `FULL` for a continuous weld. The
    table goes on free paper and can be dragged (`weldment.set_table`, `weld_rows`, `props_of`).
- Alternatives: 3 places everywhere (finer than the tolerance block row the size falls under); the BOM bottom left (under
  handbuilt-cad's rule both tables end up at one end on a busy sheet); ordinates on sheet 1 itself (ADR-160 keeps them on the
  Dimensions sheet, where the views are larger).
- Not copied: 3 places chosen per hole by a `tight_holes` list (here the engineer sets the decimals on that callout). The weld table's
  ANGLE and ROOT GAP columns (no such fields on a weld symbol here yet). SIZE in the flat pattern sheet's hole table.
- Checks (rule 62): an automatic overall size whose extension lines cross or run along drawn lines of its view on the side
  it is on and on the opposite side too is listed, "give this size in another view". Placement already takes the clear side.
- Tests: `tests/test_anchored_dims.py`, `tests/test_auto_layout.py`, `tests/test_dimension_style.py`, `tests/test_part_dimensions.py`,
  `tests/test_parts_list_up.py`, `tests/test_part_guess_and_browse.py`, `tests/test_weldment.py`. Pictures: `renders/2026-12-22-hb-0103/`. Checked in a browser on FH-201, FH-200 and the AOI; not
  yet in Fusion.
- Reopen if: handbuilt-cad changes a value or the layout; it changes there first.

## ADR-222: handbuilt-cad 0104 to 0108 and the next editor items: tolerance block values from ISO tables, no caption under an exploded view, a check for a face with no size, labels that name a wire, a long MATERIAL on two lines, views laid out again after a sheet size change (2026-12-22, by handbuilt-cad DRAWING-RULES 43, 44, 50b, 105, 106; amends ADR-123, ADR-194, ADR-221)
- Status: accepted (handbuilt-cad leads the template, Daniel 2026-12-21; the coordinator passed on 0104 on 2026-12-22).
- Context: handbuilt-cad 0104 dropped the captions under an assembly's standard views and added a check for missing sizes.
  Three BACKLOG items marked Next were still open: labels by shape, long material names, views after a size change.
- Decision:
  - An exploded view prints no `EXPLODED VIEW` line (rule 44); only a name the engineer typed is printed, and a scale that
    differs from the sheet's. Front, top, right and the trimetric already had none.
  - Checks lists a flat face of the part along X, Y or Z whose position no shown ordinate line and no dimension tied to the
    model gives (rule 50b): "a face 5.85 from the low Z side has no size". The faces are read from the model file with the
    holes (`vieweng.holes.step_faces_of`, kept as `properties.model_steps`); faces bounded only by circles are left to the
    hole callout. It only tells, and only on a drawing with a Dimensions sheet; a drawing made before stays silent until
    its model is read again.
  - Checks lists text on a part drawing that names what goes in a feature or another part (rules 105, 106; the word list of
    `dwg.NAMING_WORDS`): notes, a dimension's or hole callout's own text, view names, names given to ordinates. Assemblies
    are not read, nor the title block or rev log.
  - A MATERIAL too long for one line at the standard size breaks at a space onto two lines before it shrinks
    (`dwg.material_value`): the break that leaves the larger text; of equal ones the break before closing brackets, else the
    shortest first line. Brackets still too small to read are left off the sheet as before (ADR-194).
  - After the sheet size changes, the generated views of each sheet are laid out again for the new room
    (`viewsheet.fit_sheet`, `sheet_room`). They keep their scales when they fit; when they do not, the sheet takes the
    largest standard scale at which they do and the trimetric the largest that still has a place. Balloons and model
    dimensions follow their views.
  - Tolerance block (handbuilt-cad 0108, rule 58 as of 2026-12-22; amends ADR-218 and ADR-208): every row is a value
    read from a general-tolerance standard's own table, and the values are locked (the owner in handbuilt-cad: "Every
    tolerance block needs to come from a standard"; the block is the looser, general tolerance, a tighter one goes
    beside its dimension). ISO 2768-m (nothing named, assemblies, machining, router, laser, punch, circuit board):
    mm 2 / 0.3 / 0.20, inch .1 / .01 / .008. ISO 2768-c (waterjet, press brake, MJF, SLS, SLA, machined plastic or wood,
    a metal cut over .13 thick): 4 / 0.8 / 0.50, .2 / .03 / .020. ISO 2768-v (FDM, plasma): 8 / 1.5 / 1.00,
    .3 / .06 / .039. ISO 13920-B (weldments): 6 / 2.0 / 1.00, .2 / .08 / .039. The mm block has three rows, `X` / `X.X` /
    `X.XX`, with the table's values; the inch block prints them converted (`processes.TOL_STD`, `TOL_CLASS`, replacing
    the per-process inch table). A value prints with its row's decimals. The block still names no standard. A drawing
    shows the new values the next time it is opened. `docs/engine/hb-drawing-template.json` records the handbuilt-cad
    template id this copy matches.
  - Three places where this copy differed from handbuilt-cad are brought in line (coordinator, 2026-12-22): the question
    how a part is made covers the sheet until it is answered or closed, so it is asked before the engineer sees the first
    drawing (rule 58a; the drawing behind it is made with the model's guess); the weld table has ANGLE and ROOT GAP
    columns, typed on the weld symbol's own window, printed in the table only, and the first angle or gap turns the table
    on (rule 103); two lines of MATERIAL print 2.2 mm high.
- Alternatives: keep the exploded caption (handbuilt-cad's owner: "the view labeling isn't needed"); refuse a save on a
  missing size or a banned word (a note or a standard may give the size, and a word can be right: Checks only tells);
  scale the views up on a larger sheet (the engineer picks the sheet scale; only a misfit changes it).
- Not copied: handbuilt-cad's `sizes_ok` list and per-project word lists (BACKLOG).
- Tests: `tests/test_exploded_views.py`, `tests/test_part_dimensions.py`, `tests/test_sheet_checks.py`,
  `tests/test_title_template.py`, `tests/test_parts_list_up.py`, `tests/test_process_blocks.py`, `tests/test_weldment.py`. Pictures: `renders/2026-12-22-hb-0104/`. Checked in a
  browser on FH-201 and FH-200; not yet in Fusion.
- Reopen if: handbuilt-cad changes a rule; it changes there first.

## ADR-216: sparkCAD's description drives the Fusion file (2026-12-22, Daniel in words; continues ADR-169, ADR-210)
- Context: Daniel: "every file must have it's properties, filename, and description and PN updateable by the vault so everything can
  sync. there needs to be checks for these." Before this, a description only went from Fusion to sparkCAD, at Save to vault, and a
  part number or description Fusion refused to take (a shared part number, ADR-210) was a note, not a stop.
- Decision:
  - sparkCAD wins. On every SR Drawing click the add-in reads each item's description from sparkCAD in one call. Where a made
    part with a vault number has another description in Fusion, the Rename window (ADR-169) offers sparkCAD's text, marked
    "sparkCAD", and one approval writes the file name, part number and description: the same path as every rename.
  - A linked part is written in its own design; the assembly's check names it and says so.
  - Save to vault waits while a name or description differs from sparkCAD's, and while Fusion shows another number for a part
    than the vault's (the message names the click that takes it out of the shared group). The older text can so never
    overwrite the item.
  - Part numbers already come from the vault only (ADR-072, ADR-207); the file name is always `<number> <description>` (ADR-090).
  - No vault, not signed in or no answer: nothing is compared and the click goes on; Save to vault needs the vault anyway.
- Only a sparkCAD that can edit a description drives: the add-in asks the server once per sign-in (a call that names no
  item). An older sparkCAD took its text from the last save, so there the difference is a note in the editor and Save to
  vault goes on and sends Fusion's text. The sparkCAD side is IAP 0274 (editable Description on the Data Card).
- The file-name rule reads the hub file's own name. Seen in work Fusion 2026-12-22: after a rename the open design kept
  its old name through minutes, a save and a reopen, so the rule failed again and the same rename was asked for again.
- Limit: tried in work Fusion on scratch parts with a stand-in vault (2026-12-22): sparkCAD's text was offered and written to
  number, description and file name. Not yet tried against a sparkCAD with 0274. The material follows by ADR-224; mass is
  worked out by Fusion and is never sent down.
- Tests: `tests/test_vault_sync.py`.
- Reopen if: engineers need to change a description from Fusion, or sparkCAD's item list gets too long for one call.

## ADR-223: An SR Tools update no longer waits half a day for a drawing editor nobody is looking at (2026-12-22, Claude Code at the coordinator's word; amends ADR-159)
- Context: the work PC's copy stood 39 changes behind `main` through two Fusion restarts. Read on that PC: the updater was
  running and had downloaded the new version. It waited, as ADR-159 says, for every Python from the clone to end, and a
  drawing editor opened at 10:48 was still running at 19:11 with no page open: it had changes that were not saved, which it
  keeps for 12 hours. Nothing told anyone. An engineer who leaves an editor window open holds updates up for ever.
- Decision:
  - While a downloaded version waits only for the editor, the updater leaves a note the editor reads. An editor with no page
    open then ends after ten minutes, not 12 hours. Changes that were not saved are first kept in a file beside the drawing
    (`<drawing>.unsaved`); the drawing itself is untouched. The next time that drawing opens, they are back, shown as not saved.
    Kept changes older than the saved drawing are dropped.
  - An editor with its page open is never ended. When an update has waited three days, Fusion says so at start, once a day:
    save, close the editor windows and Fusion, wait a minute, start again.
  - Without a waiting update nothing changes: unsaved work is kept in memory for 12 hours as before.
- Reaching a PC that is stuck now: the fix arrives like any update, the next time Fusion and the editor are all closed (or
  `pull.cmd`). An editor of the old version that still runs keeps blocking until it ends by itself (12 hours after its page
  closed) or its window is closed after saving.
- Rejected: updating the files under a running editor (old program, new page files); ending an editor whose page is open.
- Tests: `tests/test_self_update.py`, `tests/test_editor_ends.py`. Not tried on a PC yet.
- Reopen if: engineers lose track of kept changes, or updates still lag by days.

## ADR-225: One setup file for an engineer's PC instead of 14 typed steps (2026-12-22, Claude Code at the coordinator's word; amends ADR-138, ADR-187)
- Why: the second-PC install was 14 steps, most of them lines typed into a black window. Each one is a place to go wrong
  (a window that does not see Git yet, `vault.json.txt`, the wrong folder picked in Fusion).
- Decision: `SR-Tools-Setup.cmd` at the repo root, handed out together with `vault.json`. Double-clicked, it
  - installs Git with winget when it is missing, downloads SR Tools to `Projects\sr-tools` in the user folder (a clone,
    so it updates itself), or uses the clone it lies in;
  - puts the `vault.json` (or `vault.json.txt`) that lies beside it into the SR Drawing settings folder. It never writes
    or holds a connection itself and never shows the key. A connection already in place is kept unless the engineer
    answers Y (or runs it with `replace`): that is how a PC moves from the test server to the live one;
  - adds the one Fusion link to `SRDrawing` (run on startup) in Fusion's add-in list, the method of
    `skills/fusion-addin-install`, only with Fusion closed, keeping every other entry byte for byte. A link to another
    folder, an old copy in `API\AddIns`, a zip copy and a OneDrive folder are reported, never changed or deleted;
  - sets up SR Drawing's own Python (ADR-092) with Fusion's Python, so the first click does not wait for it;
  - ends with what is done and what is left, in plain words. `check` only looks. A second run only does what is missing.
- What stays by hand: starting Fusion, the one sign-in (ADR-212), and Engineer access from a platform admin. The link by
  hand in Fusion stays in the install guide as the fallback the setup file prints.
- One path: the typed steps are gone from `docs/engine/install.md`. `pull.cmd` stays the by-hand update.
- Rejected: an installer program (needs signing and a build); a junction in `API\AddIns` (loads twice, ADR-138).
- Tests: `tests/test_setup_file.py` runs it in a clean made-up Windows user folder; CI double-clicks it for real on
  Windows. Not tried yet: the Fusion link on a PC with Fusion (no Fusion on the CI machine), the Git install through
  winget, and the Python set-up; the first second-PC install must watch those three.
- Reopen if: Fusion changes its add-in list file, or the setup file needs more than one run on a normal PC.

## ADR-227: No BOM row without a number; one automatic balloon per item; Checks lists a rounded corner no view draws (2026-12-23, Daniel in words; handbuilt-cad DRAWING-RULES 26, 54; amends ADR-134, ADR-182, ADR-218)
- Status: accepted. The first is Daniel's rule of 2026-12-23; the other two were the BACKLOG items marked Next under ADR-218.
- Context: Daniel, 2026-12-23: "Every part must have a part number and must be listed on bom. No exceptions. So a part number
  must never be blank. It must have spark part number, or mfr part number at least." Every placed part already has a BOM row,
  hidden parts and SR Fastener hardware included (ADR-172), and no row can be deleted in the editor. But a row could show
  neither number (a bought part with nothing typed in Fusion, a piece of an imported STEP, a part no Fusion record matches)
  and the drawing still went to the vault. Separately, FH-200 printed item 6 twice (front view and exploded view), and a
  fillet running along no model axis had no callout and no warning.
- Decision:
  - **Blank number, one rule** (`sheet2d.bomlink.numberless(pn, mfr)`): a row has a number when PART NUMBER or MFR P/N is
    filled. A vault number, an SR Fastener or hardware code and a maker's number typed on the drawing (ADR-134) all count;
    what Fusion fills in by itself (a date stamp, SOLID, COMPOUND) does not. It reads the row as the drawing shows it, so it
    agrees with the Fusion-side test (`part_numbers.has_number`, another change), which reads the component record.
  - A row without a number is red on the sheet in the editor, with NO PART NUMBER where the number belongs, and red in the
    BOM tab. Checks lists each one; a click opens its row. The printed sheet is not marked.
  - Save to vault in the editor stops while any row has no number, and says which items. The Save to vault window says so
    when it opens. The fix is the part's number in Fusion (then SR Drawing again), or the maker's number typed in MFR P/N.
  - **Balloons**: once the exploded views have their balloons, sheet 1's assembled 3D view and its front, top and right
    views lose every automatic balloon whose item has a balloon on another view (ADR-218 took them off the 3D view only,
    so an item ADR-182 had put on the front view printed twice). An item no other view shows moves from the 3D view to the
    front, top or right view, the first that shows the part and has room (8 a view, as ADR-182), tied to its part; it
    stays on the 3D view only when none does. A balloon the engineer placed is never moved or removed.
  - **Rounded corners on a slant**: a fillet or bend whose axis runs along no X, Y or Z is drawn as an arc by no front, top
    or right view. The model read counts them by radius (`vieweng.holes.tilted_radii`, kept as `properties.tilted_radii`);
    Checks says "2X R2.5 OUTSIDE runs on a slant, so no view draws its arc" until a radius dimension of that size or any
    note, callout or dimension text naming it (R2.5) is on the drawing. It only tells, on part drawings, like ADR-222's check.
- Alternatives: mark the printed sheet too (a draft PDF would carry editor words; the vault stop already keeps it from
  release); stop the plain Save as well (the engineer must be able to keep work in progress); put leftovers on the assembled
  view first (Daniel: not "unless there's no other place").
- Limits: a drawing made before keeps its balloons. The Fusion-side stop and sparkCAD's check at Submit are separate changes.
  Not tried in Fusion.
- Tests: `tests/test_bom_numbers.py`, `tests/test_first_explode.py`, `tests/test_tapped_and_hidden.py`. Pictures:
  `renders/2026-12-23-bom-numbers/`.
- Reopen if: Daniel wants a blank row to stop the plain Save too, or a customer's number to count separately.

## ADR-228: After a sheet size change, what the layout does not place keeps its corner (2026-12-23; amends ADR-222)
- Status: accepted. A BACKLOG item marked Later under ADR-222; the clear pick, taken without a question.
- Context: ADR-222 lays the generated views out again when the sheet size changes. Notes, the notes list, free tables and
  views the engineer added stayed at their old millimetres, so on a larger sheet a note from the top right corner sat in
  the middle, and on a smaller one it was off the paper. A view projected from the front view stayed behind when the front
  view moved.
- Decision: `viewsheet.carry_free` runs after `fit_sheet` in `set_sheet_size`. Each item the layout does not place keeps
  its distance from the nearest corner of the sheet (by the centre of its box) and is pushed inside the border when it
  fits there: views that are not the laid-out front, top, right and trimetric, free BOM regions, the notes list, weld
  table and key, and notes, balloons, flags, weld symbols and rev marks tied to no view. A view linked to a view that
  moved takes its parent's move. Annotations tied to a view follow it as before (ADR-135).
- Alternatives: scale every position with the sheet (things near a corner drift away from it, the title block and rev log
  do not behave so); leave them and only list them in Checks (ADR-222, what the engineer noticed).
- Limits: items from opposite corners can meet on a smaller sheet, and Checks lists that. An exploded view larger than the
  new sheet keeps its scale and runs over the border (BACKLOG). Not tried in Fusion.
- Tests: `tests/test_parts_list_up.py`. Pictures: `renders/2026-12-23-sheet-size/`.
- Reopen if: Daniel wants added views laid out with the generated ones.

## ADR-229: The flat pattern's hole table carries SIZE when it fits in one piece (2026-12-23; handbuilt-cad DRAWING-RULES 52; amends ADR-221)
- Status: accepted. A BACKLOG item marked Later under ADR-221.
- Context: the part Dimensions sheet's hole table has a SIZE column (ADR-221). The flat pattern sheet's table printed TAG,
  X LOC and Y LOC in two halves side by side and listed the sizes under them by tag range; its column is 115 mm wide, so
  the halves leave no room for SIZE.
- Decision: `flatsheet._holes` prints one table, TAG, X LOC, Y LOC and SIZE (60 mm), when it ends above 80 mm from the
  sheet's bottom, which keeps the grain mark and notes their room. A longer table stays in two halves with the sizes
  listed under them, as before.
- Alternatives: shrink the columns so two halves with SIZE fit (the callout text drops under 1.5 mm); let a long table run
  down the sheet (it meets the notes strip).
- Tests: `tests/test_sheet_metal.py`. Pictures: `renders/2026-12-23-sheet-size/flat-*.png` (the made-up sample part).
- Reopen if: handbuilt-cad's flat sheet gets a wider table column.

## ADR-230: The add-in asks for sparkCAD's own file service first (2026-12-23, Daniel in words: sparkCAD and Spark PDM share no storage)
- Status: accepted. Daniel, 2026-12-23: "Spark PDM doesn't touch anything in spark CAD. They're isolated from each
  other's files. No data crosses over. They must have separate storage." The platform side is IAP DECISIONS OWNSTORAGE.
- Context: the add-in sent and fetched vault files through `/spark_pdm_files`, the file service sparkCAD shared with
  Spark PDM. A server that has been switched serves sparkCAD's files only from its own copy, `/spark_cad_files`, on its
  own share, and the shared copy refuses them. Servers are switched one at a time by a platform admin.
- Decision: `HttpVault._files` asks `<server>/spark_cad_files/healthz` before the first file call. An answer of
  `{"ok": true, "scope": "cad"}` makes `/spark_cad_files` the address for the life of the client; any other answer, or
  none, keeps `/spark_pdm_files` and the question is asked again after 60 seconds, so a server switched while Fusion is
  open is picked up. A `files_path` in vault.json other than the default is used as written, without asking.
- Alternatives: a new default address only (every PC breaks against a server not yet switched); a setting per PC (an
  engineer would have to edit vault.json on the day of the switch).
- Limits: within a minute of a switch one save can be refused; saving again works. Not tried in Fusion or against a
  switched server (none exists yet); the fake vault in the tests stands in.
- Tests: `tests/test_vault_client.py`.
- Reopen if: the platform drops the shared address for sparkCAD on every server; then the fallback can go.

## ADR-215: A "Work in sparkCAD" strip in Fusion shows the vault's card for the part in front (2026-12-22, Daniel, card B9a and in words)
- Context: Daniel: "a slim unobtrusive strip on the right", kept open, that shows the data card, linked documents, state and who has
  the file checked out or edited it last. "No list to scroll." It "must adapt to the file being opened or looked at", with fewer
  clicks, and nobody is ever stopped from opening. SolidWorks PDM's task pane shows the same for the open model's files. ADR-211 to
  ADR-214 are held by open PRs 276 to 279.
- Decision:
  - One panel named sparkCAD, docked on Fusion's right beside the model (`SRDrawing/vault_strip.py`, page `strip_page/strip.html`,
    words in `srdp_lifecycle/strip.py`). It only reads sparkCAD and never stops a command; the save rule stays in the lock (ADR-203).
  - It follows, in this order: the part picked in the model or its tree, the part being edited in place, the open model.
  - Fixed places, never moving: number, rev, description and state; who has it checked out and since when; the data card (type,
    customer, customer part number, department); linked documents of the open change, else of the released rev; who saved last;
    the parts of the open model that someone else has. Lists are cut (6 documents, 4 parts) with "+ n more"; nothing scrolls.
  - No toolbar button (ADR-072): it opens by itself when a vault model comes to the front. Closed by the engineer, it stays closed
    until another vault model comes to the front. It is not opened for a model without a vault number or on a PC without sparkCAD.
  - sparkCAD is asked in the background when the part changes and once a minute while the strip is open, with one read of the
    page's own item list (`scad_bundles`) for the model and its parts. No answer: the last one stays up, marked with its time.
  - A click on a document or on "Open in sparkCAD" opens that part's page in the browser. Not signed in: one Sign in button.
  - Parts inside the open model are found by the vault number their name starts with; Fusion is not asked for each part number
    (each such read asks its cloud).
- Not built: following a file clicked in Fusion's own data panel (Autodesk's API help gives an add-in no event or property for it;
  not tried in Fusion). Start change, check out and check in from the strip (Daniel's words; needs writes to sparkCAD). Approval
  state ("submitted") is not in the list the strip reads.
- Limit: built from Autodesk's API help (Palette, Palettes.add, ActiveSelectionEvent) and tested with stand-ins, not yet in Fusion.
  To try there: docking beside the model (`isDockedInCanvas`, a newer property), that the panel comes back after a workspace switch,
  the pick event's cost on a large assembly, and the read of the whole item list as the vault grows (then a small sparkCAD call
  for "who has what").
- Tests: `tests/test_vault_strip.py`. Pictures with stand-in data: project files `renders/2026-12-22-sparkcad-strip/`.
- Reopen if: the live trial shows the panel in the way, or Daniel wants a button to bring it back.

## ADR-242: No engine release that a server would refuse (2026-12-23, Claude Code; continues ADR-115, ADR-123)
- Found: today the IAP's install refuses v0.2.1, and v0.2.0 too. It compares the engine's explode planner copy with sparkCAD's own
  planner files, and sparkCAD's `cad-model.ts` changed on 2026-12-21 (76 lines of old measuring helpers removed; the
  planner never used them). Our container proof has no sparkCAD files, so it passed.
- sparkCAD's files are the right ones (ADR-123: the copy is never edited here). The copy is rebuilt from IAP 871a774d:
  same planner code, new file sums.
- `tools/release/check_planner.py <IAP checkout>` does the server's comparison before a release and writes
  `release/planner-check.json`. `build_engine.py` builds no release (a VERSION without `-dev`) unless that record is for
  the same version and the same copy, so the tag's workflow stops before anything is published.
- `build.sh` copies the files sparkCAD's 3D scene uses now, and writes the sums the same way on Windows. The 3D explode
  window's own copy is not rebuilt here: it brings the viewer's new look, which needs a look first (BACKLOG).

## ADR-226: No part goes to the vault without a part number (2026-12-23, Daniel in words; continues ADR-064, ADR-195, ADR-202)
- Context: Daniel: "Every part must have a part number and must be listed on bom. No exceptions. So a part number must never be
  blank. It must have spark part number, or mfr part number at least." Before this a Spark-made part with no number stopped
  Save to vault, but a bought or customer part with none (a piece of an imported STEP, a part marked bought) only got a line
  in the editor's checks and the save went through with a blank parts-list row.
- Decision:
  - One test of "has a number", `part_numbers.has_number`: the part's parts-list row has PART NUMBER (a vault number, an SR
    Fastener code, a hardware code read from its name) or MFR P/N (the maker's or customer's number in Fusion's Part Number).
    What Fusion fills in by itself is no number (`is_blank`: the component name, the date stamp, SOLID or COMPOUND, the name
    with " (1)"). The drawing's parts list, Save to vault and sparkCAD's check at Submit use this one meaning; in the
    hand-over record it is a child row whose `part_number` is empty.
  - Save to vault stops while any part has no number: every component at every level, hidden ones too, the design itself
    included. One line names all of them, however many, and says what to do for a part Spark makes and for a bought one.
  - A Spark-made part still gets its number from the vault at the click (ADR-072); SR Fastener hardware stays a parts-list
    row with its own code and no vault item (ADR-202).
  - No "bought part" tick box: a maker's number in Fusion's Part Number is what marks a part bought (ADR-202).
- Limit: stand-in tests only; not yet tried in Fusion.
- Tests: `tests/test_no_blank_numbers.py`.
- Reopen if: a kind of part turns up that honestly has no number of any sort.

## ADR-232: Made or bought is read from the part number alone, and every save lists the parts counted as purchased (2026-12-23, Daniel in words; continues ADR-202, ADR-213, ADR-226)
- Daniel: bought or made "should not be a manual step for anyone to do because that leaves room for lying or mistakes"; "I really
  need this to be automatic and not fungible"; no fabricated part saved inside an assembly.
- Decision:
  - Only the part number decides. A vault number, or none (it then gets one), is a part Spark makes; any other real number
    is the maker's, so the part is purchased; SR Fastener hardware carries its own code (ADR-202). No tick box, now or later.
  - The hidden per-part made / bought / customer mark from the first version (a Fusion attribute `SRDrawingPack/source`) is
    no longer read or written, and `source_override` is gone from the records. No screen set it any more; a mark left in an
    old file is ignored.
  - No "purchased" tag on bought files: Fusion gives an add-in no file property of its own, only attributes inside a file,
    and one on a linked part is saved only with that part's own file open, which would be a step by hand. Made parts already
    carry the stamp nobody types (vault number and file id, ADR-203).
  - Every Save to vault sends `purchased`: name and number of each part counted as purchased only because of its number
    (the list the save window already shows, ADR-202). sparkCAD shows it at Submit and to the approver as "Counted as
    purchased, no vault item" and keeps it in the item's history, so a maker's-style number typed on a part Spark makes is
    seen by a second engineer. An empty list is sent too.
  - What already closes the other ways round: a part living only inside the file stops the save (ADR-213), a blank number
    stops it (ADR-226), and sparkCAD refuses a made part it does not know.
- Limit: a flag for a purchased part that was modelled feature by feature in Fusion waits for a look in Fusion; a flag for a
  purchased file outside the hub's purchased-parts folder is in BACKLOG. Stand-in tests only.
- Tests: `tests/test_purchased_list.py`.
- Reopen if: engineers need to say "customer supplied" for a part; that would be read from data, never ticked.

## ADR-224: A material changed on sparkCAD's Data Card is set in the Fusion part (2026-12-22, Claude Code, built overnight at Daniel's word; continues ADR-201, ADR-216)
- Context: Daniel: "every file must have it's properties, filename, and description and PN updateable by the vault so everything can
  sync." After ADR-216 the number, the file name and the description follow sparkCAD. sparkCAD kept no material at all: Fusion's
  went only onto the drawing and into the parts list. Which Data Card fields go which way now:
  - Vault ID (part number): sparkCAD gives it, Fusion takes it (ADR-072, ADR-207). Description and file name: both ways (ADR-216).
  - Material: both ways, this decision. Part type and shop files: from the drawing at Save to vault, changed in sparkCAD too; Fusion
    has no such property. Old numbers: Fusion to sparkCAD once (ADR-217), edited in sparkCAD; Fusion has no such property.
  - Revision, customer, their part number, notes, source file, who and when: sparkCAD only; nothing in a Fusion file holds them.
  - Mass, volume, size: Fusion works them out from the model and the material. Never typed, never sent down.
- Decision:
  - Save to vault tells sparkCAD a made part's chosen material (hand-over key `material`, an extra key). sparkCAD shows it on the
    Data Card, where the engineer holding the check-out may change it (IAP 0278).
  - Only a material changed on the Data Card after the last save from Fusion comes down. On the next SR Drawing click the window
    of ADR-169 and ADR-201 shows it beside the part ("from sparkCAD; now <Fusion's>"), and one approval sets it on every body of
    the part. Until then Save to vault waits, so the older material cannot overwrite the card.
  - A material changed in Fusion goes up with the next save, as before: sparkCAD's side says which one changed last, so neither
    overwrites the other without an engineer seeing it.
  - Fusion's material drives the mass, so only a name that Fusion's material libraries hold is set. Another name is a note in
    the editor's checks; Save to vault goes on and sends Fusion's material.
  - A linked part is set in its own design; the assembly's check names it. Assemblies and hardware have no material of their own.
  - No vault, no answer, or a sparkCAD without 0278: nothing is compared and nothing changes.
- Limit: stand-in tests only. Not yet tried in Fusion, and IAP 0278 is not merged, so nothing changes for an engineer until it is.
- Tests: `tests/test_vault_material.py`, `tests/test_missing_material.py`.
- Reopen if: engineers want to pick another material in that window, or Fusion's material names differ between PCs.

## ADR-231: After a sheet size change, a lone view too large for the sheet steps its scale down and is centred (2026-12-23; amends ADR-228)
- Status: accepted. The BACKLOG item left by ADR-228.
- Context: an exploded view sits on a sheet of its own, with no front, top and right views for `fit_sheet` to lay out. On
  a smaller sheet it kept its scale: FH-200's exploded view ran over the border and eight balloons with it.
- Decision: in the editor, `set_sheet_size` is followed by `links.fit_lone_views`. On a sheet without the laid-out front,
  top and right views, a free view (not a detail, not linked) larger than the room above the title block takes the
  largest standard scale that fits; a sheet's only view is then centred in that room, others are pushed inside it.
  Its balloons and notes follow it as they do any view move (ADR-135). A view that fits keeps its scale.
- Alternatives: only list it in Checks (ten lines for one cause on FH-200); scale up as well on a larger sheet (the
  generated views do not either, ADR-222).
- Limits: the engine command alone (an agent calling `set_sheet_size` without the editor) does not do this step. Not
  tried in Fusion.
- Tests: `tests/test_parts_list_up.py`. Pictures: `renders/2026-12-23-sheet-size/*-A-sheet2.png`.
- Reopen if: Daniel wants the view to grow on a larger sheet.

## ADR-233: Notes and the company row already follow handbuilt-cad's newest template (2026-12-23, Claude Code; continues ADR-204, ADR-222)
- Context: handbuilt-cad's template c4785668d075 changed two rules. Rule 19: when an agent's note holds edge work (break, deburr, chamfer
  all edges), only that sentence is left off, and the rest of the note stays. Rule 43: a project marked as the owner's personal one
  prints no company logo.
- Decision: no change to a sheet; both results are already so here, and a test holds each one.
  - Notes: SR Drawing writes no edge note by itself, and what an engineer types prints word for word. It never takes a note or a part
    of one off, so there is nothing to trim or list. handbuilt-cad needs the filter because an agent writes its notes.
  - Personal project: put a name in the Customer field. The Spark logo goes off every sheet, and the name or their own picture prints
    (ADR-204). There is no separate "personal" switch and no blank box: a second way to take the logo off would weaken the lock
    Daniel asked for.
- Tests: `tests/test_hb_notes_and_owner.py`.
- Reopen if: an agent starts writing notes on SR Drawing sheets by itself, or Daniel wants a personal mark here.

## ADR-234: Checks says where a missing size goes, a new detail moves balloons out of its way, and a project's own naming words (2026-12-23; continues ADR-222, ADR-188)
- Status: accepted. Three BACKLOG items; handbuilt-cad's rules 50b and 105 are copied, none is new.
- Decision:
  - **Missing size:** the line names the view that shows the face with a solid line (the Dimensions sheet's own views
    first, then the longest line), and a click selects it. When no view does, it asks for a section or a detail.
  - **A size in a note counts:** a distance with DEEP, THICK, THK, DP, HIGH or TALL behind it, in a note or in a
    dimension's or callout's own text, clears the face that lies that far from a face with a size. A distance that fits
    two open faces clears neither.
  - **New detail:** a balloon bubble that the new circle or its letter lands on goes to the nearest free place; its leader
    tip and part stay. Same undo step as the detail. With no free place it stays.
  - **Naming words:** `local.toml` `[drawing]` takes `naming_words_add` and `naming_words_ok`, handbuilt-cad's names. The
    names given to distances on the Dimensions sheet are now read too; a wrong type name skipped them.
- Alternatives: a "given by a note" mark on each line (handbuilt-cad's `sizes_ok`): a new control, and a tick can be wrong
  while the note is missing. Moving the detail's circle: the engineer drew it there.
- Limits: `local.toml` is per PC, and there is no screen for it. Not tried in Fusion.
- Tests: `tests/test_part_dimensions.py`, `tests/test_part_balloons.py`, `tests/test_sheet_checks.py`. Pictures:
  `renders/2026-12-23-missing-size/`.
- Reopen if: engineers write depths in words the check does not know.

## ADR-235: A tapped hole always shows the thread symbol (2026-12-23, Claude Code; continues ADR-114, ADR-172)
- Context: a thread that is only marked in Fusion (cosmetic) is not in the STEP. Its hole had the right callout and no thread symbol. A cut
  thread that runs out through its hole's mouth leaves a short arc there at the major diameter. The engine took that arc for a chamfer's
  rim, so it left the symbol off and drew the arc as a stray line below the hole.
- Decision:
  - Marked threads: the symbol is added when the sheet is drawn (`sheet2d/tapsymbol.py`), from the drawing's own list of tapped holes and the
    bore lines already in the view, in the cut thread's look (ADR-114). End view: a thin 3/4 circle at the major diameter, only where the rim
    shows. Section: a thin line beside each wall over the thread's length, and a thick line across where the thread stops short of the bore.
    Hidden lines visible: the same lines, dashed. Details show it too. A saved drawing gets it without its model.
  - A thread shorter than its bore starts at the hole's mouth. The mouths of blind holes are kept in the drawing (`tapped_open`), read from the
    model with the holes. For a through hole Fusion's list does not say which side the thread starts from, so no symbol is drawn: never guessed.
  - Cut threads: a round edge counts as a rim only when its pieces go half way round or more, and in the end view the run-out's scraps at
    the mouth are dropped.
- Limits: no symbol for a marked thread in a slanted or exploded view, in wireframe side views, or in a drawing saved before this until its
  holes are read again (blind, partly threaded holes only). Tried on made-up solids in the cloud, not on a part cut by Fusion itself.
- Tests: `tests/test_tapsymbol.py`.
- Reopen if: Fusion's thread start is read for through holes, or Daniel wants the symbol in 3D-look views.

## ADR-236: A detail of an exploded view shows its explode lines (2026-12-23, Claude Code; continues ADR-123, ADR-165)
- Context: a detail view on an exploded view drew the parts and left out the thin lines that show where each part goes.
- Decision: the detail draws the part of the exploded view's own explode lines that falls inside its boundary, smart and hand-drawn. They
  are read from the exploded view when the sheet is drawn, so a change of its line mode shows in the detail at once, with no redraw.
- Tests: `tests/test_exploded_views.py`.
- Reopen if: an engineer wants the lines off in a detail and on in its parent.

## ADR-237: A graphics window that does not open is an error, never a wrong view (2026-12-23)
- Status: accepted. Found when one engine test failed only beside other jobs.
- Context: when VTK cannot open its window it writes a log line and hands back an empty depth picture. The engine took
  that as real: a block's solid outline came out dashed, with no message (40 of 180 windows in a stress run, all of
  them the fallback window with no graphics).
- Decision: after each depth picture the engine asks whether the window opened. If not, the view is not drawn and the
  message says so.
- Cause in the cloud: `xvfb` restarts its screen when the last window closes, and the next window can miss it. With
  `-noreset`: 180 of 180 good. `AGENTS.md` has the command.
- Limits: not seen on Windows, where it would take a graphics driver that refuses a window.
- Tests: `tests/test_offscreen_window.py`.

## ADR-238: Checks keeps many missing part numbers on one line and names balloons that touch (2026-12-23; continues ADR-227)
- Status: accepted.
- Context: on the AOI enclosure from a STEP file, about 160 "no part number" lines hid every other problem. One more line
  said a balloon was on another one and printed an internal id; those circles did not touch, only the squares round them.
- Decision: more than 6 BOM rows with no number share one line; a click finds the first. Each row stays red, and Save to
  vault still stops (ADR-227). Two balloons are listed only when their circles overlap, by item number.
- Rejected: a second pass over the balloon layout. It cleared one of the AOI's leaders and none in 60 made-up layouts.
- Tests: `tests/test_bom_numbers.py`, `tests/test_sheet_checks.py`. Not tried in Fusion.

## ADR-239: One arrowhead on every leader, and parts bent from flat bar (2026-12-23, Claude Code; continues ADR-158, ADR-218, ADR-233)
- Context: handbuilt-cad's template 6843275e4e5d. Rule 108: every annotation leader ends in one small filled arrowhead (the owner,
  2026-12-22: "Mostly it's the item number balloons missing it"). Rules 58, 75 to 78, 81, 83, 85: a part bent from flat bar, copper
  C110 included, gets the sheet metal drawing.
- Decision:
  - Leaders: item balloons, note flags, text notes, hole, chamfer and radius callouts, problem flags and weld symbols are all drawn by
    `canvas.leader`, whose tip is a filled arrowhead 3.0 mm long and 1.0 mm wide. The dot for a note on a face is gone. The arrowhead was
    2.0 mm wide here by mistake; dimension lines and the grain arrow follow the corrected size. Not leaders, unchanged: section arrows,
    explode lines, a detail's circle, the hole table's origin.
  - Flat bar: MATERIAL prints thickness x width and metal, then `FLAT BAR` and the bar's own standard. No gauge, stock tolerance or
    sheet-size check. The width is the blank's size along its bend lines. The grain runs along the bar.
  - Copper C110: thickness, inside radius and K come from the model. Another copper grade is asked about, never taken for C110.
  - Bar or sheet: a sawn blank is bar; copper, and any machined blank, shows the choice; a thickness that is no standard sheet size offers
    "It is flat bar". Steel cut from sheet is asked nothing new. A metal with no bar standard on file prints none, and Checks says so.
  - Cut by: sawn or machined are added and take the machined rows. The choices no longer print a tolerance beside each process: those
    were old shop values that the block stopped using with ADR-218. "How is this part made?" also offers sawn and drilled.
- Limits: tried on made-up parts in the cloud, not on a bar from Fusion.
- Tests: `tests/test_leader_arrows.py`, `tests/test_sheet_metal.py`.
- Reopen if: engineers cut parts from bar wider than the blank and want that width printed.

## ADR-240: Checks names a step too small to read, and the detail it needs (2026-12-23; from handbuilt-cad DRAWING-RULES 48)
- Status: accepted. A BACKLOG item (ADR-160). ADR-239 is PR 299's.
- Context: a 1.5 mm lip at 1:2 is two lines 0.75 mm apart. handbuilt-cad's rule gives such a feature a detail. Here the
  engine never adds a detail by itself, and nothing told the engineer that one was needed.
- Decision: on a part drawing, Checks lists two neighbouring flat faces drawn under 1.0 mm apart in every view that can hold
  their sizes, one line per view, with the step sizes and a scale that opens them to 3 mm. A click selects the view. The
  line goes away once a detail, a section or a larger view shows the step. The overview views of sheet 1 do not count
  beside a Dimensions sheet, because the sizes are not there.
- Limits: flat faces along X, Y or Z only; snap features (rule 47), small holes and small radii are not looked at.
- Code: `SRDrawing/sheet2d/smallsteps.py`. Tests: `tests/test_small_steps.py`. Browser only, not tried in Fusion.

## ADR-241: Title block text stays inside its own box (2026-12-23, Claude Code; continues ADR-155, ADR-239)
- Context: handbuilt-cad's template 0a5920504194 (DRAWING-RULES 13a, 43, 98). Our values were already measured with the drawing's own font and
  sat under their labels, but shrinking stopped at 1.5 mm, so a very long value still left its box, and two lines of MATERIAL had no height limit.
- Decision:
  - A value shrinks exactly as much as it needs to keep 1 mm clear of each side; there is no smallest size.
  - Two lines of MATERIAL also fit the box's height, and move clear of the label when the top line is long enough to reach it.
  - The strip on sheet 2 and on: SCALE is 24 mm wide (was 18), taken from the first box, so `AS SHOWN` prints near the standard size.
  - Checks lists a label wider than its box and a value with no room under its label. Only a format someone changed can do this.
- Also handbuilt-cad c6427574d3c5 (rule 86, wording only): a slit too narrow for a bend relief is named as a slit with its width, and a
  hole near the end of a slit or notch says inside corner, not edge. No limit changed.
- Tests: `tests/test_title_template.py` (every sheet size, first and later sheets), `tests/test_sheet_metal.py`.
- Reopen if: a value prints too small to read; the text itself should then be shorter.

## ADR-220: The sparkCAD strip starts a change or checks out, by sparkCAD's own rules (2026-12-22, Daniel in words; continues ADR-215)
- Context: Daniel: fewer clicks, automatic; "a Start change and check out button in the strip". His rules stay: a change is
  started in the vault before a check-out, a save never starts one (ADR-202), an item must be under change to be checked out, and
  only the engineer who has the file may save it.
- Decision:
  - The strip shows one button, only when sparkCAD allows that step for the signed-in person: **Start change** on a released part
    with no open change (it starts the change and checks it out to them), or **Check out** on an open change nobody has.
  - No button for someone who is not a sparkCAD Engineer, on an obsolete part, on a part never released, while files wait for
    approval, or when anyone has it. sparkCAD's own calls are used (`scad_start_change`, `scad_checkout`) and have the last word:
    a refusal is shown in the strip in sparkCAD's words.
  - Start change takes a second click within 5 seconds, so a stray click starts nothing. Check out is one click. No window opens.
  - The change's reason is noted as "Started from Fusion"; the engineer adds more in sparkCAD.
  - After the step the strip asks sparkCAD again and the lock (ADR-203) does too, so the next save goes through without a restart.
- Not built: check in, undo and submit from the strip (they stay on sparkCAD's page, one click away through Open in sparkCAD).
  - Low screens (2026-12-22; work Fusion gave the panel 433 of the 640 asked): nothing is cut off. Below 640 high, or when a part has
    more to show than fits, the sections close up and the documents become small tags (the name on hover). If that is still too tall,
    only the middle scrolls; the part, who has it, the messages and the buttons always stay. It replaces ADR-215's "nothing scrolls".
- Tried in work Fusion on 2026-12-22 by script, against staging: Start change and Check out went through and the lock followed. Not
  tried: hand clicks, and the low-screen layout inside Fusion (checked in a browser at 280 and 240 wide, 640 to 320 high).
- Tests: `tests/test_vault_strip.py`. Pictures: project files `renders/2026-12-22-sparkcad-strip/` 03, 04 (low screens).
- Reopen if: Daniel wants a typed reason before a change starts, or the second click is one too many.

## ADR-243: What a real tapped block and a real bent bar from Fusion changed (2026-12-23, Claude Code; continues ADR-158, ADR-235, ADR-239)
- Context: two unsaved test parts were made in work Fusion with its own tools and read by the add-in's reader: a block with five M6 tapped
  holes, one of them cut, and a copper bar bent once. All holes, the bend and the flat pattern were read. Three things were wrong on the sheets.
- Decision:
  - **Copper asked about as steel:** Fusion's default sheet metal rule is named "Steel (mm)" whatever the part is. When the part's own
    material names another metal, that name no longer counts. A rule somebody chose ("Aluminum (mm)" on a steel part) is still asked about.
  - **Which side a thread starts:** Fusion's Hole feature gives its drilling direction, so the reader puts the start end first and marks it
    (`starts`). A part-length thread in a through hole now gets its symbol, on that side only. This lifts a limit of ADR-235.
  - **Views and the DRAFT line:** the room for views began 2 mm below the top of the DRAFT line, so a view could touch it. It begins above it.
  - **FAR SIDE:** two equal through holes, one tapped 8 mm deep from the top and one from the bottom, shared one note. They are now two
    sizes, and in a view from the other side the note says FAR SIDE after the thread depth.
  - **A thread cut right through:** where it runs out through a face it leaves about a quarter of the bore's rim, so the hole got no note, no
    place and no center mark, and Checks gave the wrong reason. The end view now draws the whole circle at the bore's size with the 3/4 thread
    circle (ISO 6410), in place of the rim's pieces. A slanted 3D view draws the whole rim too (added in the next PR).
  - **Hole note on a narrow flat pattern:** its leader ran down through the row of sizes. The hole's own rim and an edge listed twice counted
    as things in its way; they no longer do, and a leader through a corner counts both edges. It now leaves through the near end.
- Tried on real parts in work Fusion on 2026-12-23: symbols, sides, the copper material and the views were right. FAR SIDE and the whole
  circle came out of that look and are tried on rebuilt copies only.
- Limits: a hole repeated by a pattern or a mirror keeps its thread but not its side, and so does a Thread feature on a plain bore.
- Tests: `tests/test_tapped_and_hidden.py`, `tests/test_tapsymbol.py`, `tests/test_sheet_metal.py`.
- Reopen if: Fusion renames its default rule.

## ADR-244: A hole that opens only at the bottom, back or left gets that view (2026-12-23, Claude Code; continues ADR-160, ADR-221)
- Context: a real block from work Fusion had a hole tapped from below. It was on no sheet; only Checks said so, and a shop with the PDF
  alone would miss it. Daniel, 2026-12-22: sizes go only in views where the feature can clearly be seen.
- Decision: when the front, top or right view of a new part drawing misses a hole that the view from the other side shows, the Dimensions
  sheet gets that view (back, bottom or left), in its projected place, in third and first angle.
  - It carries only the holes its partner cannot show; a through hole keeps its one note where it was.
  - Views carry no names (Daniel, 2026-12-22), so the front view is then always there, with less room round it when it has no size of its own.
  - A callout's shelf no longer lies on an edge of the part.
- Limits: a drawing that already has its Dimensions sheet is not given a new view after a model change; Checks still asks for one. Such a
  view measured from its own lower left corner, which can be another edge than its partner's 0 line: changed in ADR-247.
- Tests: `tests/test_tapsymbol.py`. Pictures: `renders/2026-12-23-fusion-check/bottom-view-before.png`, `bottom-view-after.png`.
- Reopen if: Daniel wants names under these views, or the same 0 edge on both sides.

## ADR-245: Thread symbols know the cut plane, and a thread on a plain bore knows its side (2026-12-23, Claude Code; continues ADR-235, ADR-243)
- Context: a test plate in work Fusion (four M6x1 bores made as plain cuts with a Thread) showed three faults. A section through two 8 mm
  threads drew them over the full 20 mm: a front hole of the same size, in line and out of sight, lent its thread. A section that missed every
  hole still drew the cut thread over the hatching. The two 8 mm threads, from opposite faces, shared one note and had no circle or FAR SIDE.
- Decision:
  - In a section, only a tapped hole the cut plane goes through gets the symbol (each leg of a stepped cut for its own stretch).
  - A cut thread that lies whole in the half taken away is not drawn: nothing stands in front of it, so it looked visible.
  - A part-length thread put on a plain bore starts at the end Fusion measures it from (`ThreadFeature.threadLocation`: high = far end of the
    cylinder's axis). Not used for a thread of a Hole feature: Autodesk's help says it always answers "low" there; the Hole's own direction stays.
- Limits: a thread that starts a distance below its face (an offset), and a patterned or mirrored bore, have no known side: never guessed. An
  assembly drawing made before 2026-12-23 learns which plain holes lie in front of a tapped one at its next Update views.
- Added 2026-12-23: a plain hole of the tap's own bore size, in line in front of it, gets no thread circle. A new assembly drawing reads its
  model's holes for this in a second process while the views are drawn (no longer wait on the AOI, 1186 holes).
- Tests: `tests/test_tapsymbol.py`, `tests/test_tapped_and_hidden.py`, on the same plate (`thread_parts.fusion_test_plate`).
  Pictures: `renders/2026-12-23-fusion-check/plate-sections-*.png`, `plate-notes-*.png`.
- Reopen if: Fusion's high and low ends turn out swapped on a real part.

## ADR-246: Checks says a missing part number once (2026-12-23; completes ADR-238)
- Status: accepted. Found in work Fusion: the shared line showed ("9 BOM items have no part number") and each part still had
  its own "no part number" entry. Those come from the read of Fusion's records, which the STEP-only tests did not have.
- Decision: a part's own entry leaves out its missing number when the BOM line already covers it; its other problems stay.
  A maker's number typed on the drawing only clears the BOM row, and then the part's entry says Fusion still lacks it.
  What stops Save to vault is unchanged.
- Tests: `tests/test_bom_numbers.py`, with records like Fusion's. The fix itself is not yet looked at in Fusion.

## ADR-247: A view from behind measures from its partner's edges (2026-12-23, Claude Code; replaces the last limit of ADR-244, continues ADR-245)
- Context: on the test plate from work Fusion the bottom view gave a hole as 38.0 from the back edge while the top view gave 12.0 from the
  front edge for the one in line with it. A machinist who flips the part can misread that.
- Decision: a bottom, back or left view on the Dimensions sheet has its 0 lines on the same edges of the part as the top, front or right
  view it belongs to, in the ordinates and in hole tables. The view is its partner turned half round, so one axis has its 0 at the top or right.
- Also: in a slanted view a cut thread's last turn left a solid bump and a doubled line outside the hole. Once the thread's symbol draws the
  whole rim there (ADR-244), that leftover goes, as it already did in the end view.
- Limits: an ordinate the engineer renamed or hid on such a view before this change is matched by its old distance, so it may need doing again.
- Tests: `tests/test_tapsymbol.py`. Pictures: `renders/2026-12-23-fusion-check/bottom-view-same-edge-before-after.png`,
  `slanted-thread-run-out-before-after.png`.
- Reopen if: Daniel wants every view measured from its own lower left corner.

## ADR-248: One click adds the detail a small step needs (2026-12-23, Claude Code; continues ADR-240)
- Context: Checks named a step too small to read and the scale a detail needs, but the engineer had to go to the view, pick the Detail
  tool, draw the circle, place it and set the scale.
- Decision: the line has an **Add detail** button. It draws the detail at that scale round the step, with the small steps close beside it, in
  the empty place nearest the middle of the view's sheet, as one undo step. Nothing is added without the click (details stay the
  engineer's choice). Without the model there is no button.
- Limits: as ADR-240. The size itself is not added to the detail. On a full sheet the detail goes where it covers the least, and Checks says so.
- Code: `sheet2d/smallsteps.py` (`detail_for`), `drawing_editor/session.py` (`add_step_detail`). Tests: `tests/test_small_steps.py`.
  Pictures: `renders/2026-12-23-fusion-check/add-detail-*.png`. Browser only, not tried in Fusion.

## ADR-249: Sizes come from the model's own faces, and Add size in Checks (2026-12-23, Claude Code; continues ADR-222, ADR-248)
- Context: on real parts Checks said "a face has no size: dimension it in the top view" although the view shows that face. The view engine draws
  some straight edges aslant or off by up to 0.02 mm, and an edge that was not perfectly straight got no ordinate. Another part had a size
  63.4 beside the true 63.5, from a scrap of line shorter than 0.1 mm.
- Decision:
  - A line on the Dimensions sheet that lies on a flat face of the model (within 0.03 mm at both ends) counts as that face, at the model's
    own position. A line under 0.3 mm long that is on no face gets no size.
  - A face Checks still lists (too close to another size, or one the engineer hid) has an **Add size** button when a view on the Dimensions
    sheet draws it: its ordinate is added, one undo step, kept when the model is read again. No button where no view draws the face.
  - The limit of 12 edge sizes per direction never worked (it grew with the list) and is taken out: every face gets its size (rule 50b).
- Existing drawings: the added sizes show up when the drawing is opened again; names and hidden sizes stay.
- Tests: `tests/test_part_dimensions.py`. Pictures: `renders/2026-12-23-fusion-check/true-face-sizes-*.png`, `add-size-checks.png`.
  Browser only, not tried in Fusion.
- Reopen if: a very busy part prints too many sizes to read.
- Added the same day, from drawing the 85 different parts of FH-200 and AOI one by one (no crash):
  - Faces with no size share one Checks line per side of the part and view, with one button for all of them.
  - The walls of a slot are not listed: its note gives them. A flat face that meets a rounded corner gets its size.
  - The thickness of a sheet metal part is not a step too small to read.
  - A long line may be drawn up to 0.06 mm off its face (a short one 0.03 mm): a straight wall of a plate had no size.
  - Lines in Checks over all 85 parts: 363 before, 238 after, 85 of them the "how is it made" question of a new drawing.

## ADR-250: Publish engine v0.2.2 (2026-12-23, Daniel; answers O9, continues ADR-242)
- Context: a server's install check refused v0.2.1, so it can't draw sheets like the editor yet. A tag makes a public GitHub release, which
  is hard to take back, and each one needs Daniel's yes. The yes for v0.2.1 did not cover v0.2.2.
- Decision: Daniel chose "a) Yes, publish it" on card O9. The annotated tag `v0.2.2` goes on `e310b72`, the release commit in main.
- Limits: on an assembly drawing a small hole with a cut thread (M6 at 1:2.5 or smaller) prints without its solid circle and center
  mark; v0.2.1 is worse there. The fix is in the next version. It still ships the old 3D explode window.
- Rule: every later engine release asks Daniel again, by its version.

## ADR-251: Views from behind get their own sheet when they crowd the first (2026-12-23, Claude Code; continues ADR-244, ADR-247)
- Context: two of the 85 real parts of FH-200 and AOI, both with holes on four or five sides, got a Dimensions sheet at 1:10 and 1:20 with
  views 18 to 23 mm wide. Nobody can read that. The margins for sizes round each view, not the views, used up the sheet.
- Decision:
  - When a part is drawn smaller than full size, its biggest view would be under 60 mm on paper and the scale can at least double without the bottom, back
    and left views, those go on a second sheet, "Dimensions, other side", after the first. A front view with no sizes stands beside them to tell the side.
  - Each of the two sheets has its own scale. A size given on one is not repeated on the other, and hole tag letters carry on.
- Result: AOI-009 1:10 to 1:2.5 and 1:2; AOI-063 1:20 to 1:5 and 1:4. The other 83 parts keep one sheet.
- Existing drawings keep the sheet they have; only a new Dimensions sheet is laid out this way.
- Not chosen: a bigger sheet size by itself (B is what every other part gets), and views under a short hole table (does not help a long one).
- Tests: `tests/test_tapsymbol.py`. Picture: `renders/2026-12-23-fusion-check/other-side-sheet-before-after.png`. Not tried in Fusion.
- Reopen if: a part with holes on all sides still prints too small.

## ADR-252: Room for the 3D view, no false crossing, no counterbore 0.0 deep (2026-12-23, Claude Code; continues ADR-221, ADR-222)
- Context: found by looking at the drawings of the 85 parts of FH-200 and AOI. Two panels had a 3D view 25 mm wide at 1:10 beside flat views at 1:1.
  Three plain boxes were told an overall size "crosses lines of its view on either side". A hole in thin sheet with a cut thread printed a
  counterbore 0.0 deep.
- Decision:
  - Sheet 1 takes the largest scale the flat views fit at, but one or two standard steps less when the 3D view would be under 60 mm and that at
    least doubles its scale (handbuilt-cad rule 45 wants all of them at one scale). New drawings only, and a sheet laid out again for a new size.
  - A size that starts at the edge of the view crosses nothing on its way out.
  - A step in a hole less than 0.05 mm deep is no counterbore.
- Result: AOI-065 and AOI-066 1:1 with 1:10 became 1:1.5 with 1:2.
- Known and left: a hole with a cut thread in sheet as thin as one turn (AOI-008) draws with a gap, as the model's own edge has one.
- Tests: `tests/test_dimension_style.py`, `tests/test_tapsymbol.py`. Picture: `renders/2026-12-23-fusion-check/bigger-3d-view-before-after.png`.
  Not tried in Fusion.
- Reopen if: a flat view gets too small to read for the sake of the 3D view.

## ADR-253: A bore open on one side gets its center (2026-12-23, Claude Code; continues ADR-160, ADR-221)
- Context: the clamp FH-200-004 has an R15 bore open on one side. It is no hole to the hole finder, so the Dimensions sheet gave its radius but
  not where its center is. The two connector holes with flats of AOI-066 had the same gap. One open less than 160 degrees had no radius either.
- Decision: an inside round of R1.5 or more that goes round at least 170 degrees in a view, in one piece or more, gets its center as an ordinate
  in both directions, named CENTER, and its radius note. Where a hole or slot already has that distance, the line keeps its name.
- Not changed: corners, shallow scoops and outside rounds give their radius only.
- Existing drawings: the lines show up when the drawing is opened again.
- Tests: `tests/test_part_dimensions.py`. Picture: `renders/2026-12-23-fusion-check/open-bore-center-before-after.png`. Not tried in Fusion.
- Reopen if: a part with many small notches gets too many CENTER lines; raise the smallest radius.

## ADR-254: Holes that print the same note share it (2026-12-23, Claude Code; continues ADR-160, ADR-172)
- Context: the main shell of the AOI has five M4 holes with cut threads. Each thread measures a few ten-thousandths of a mm different, so each hole
  counted as its own kind and the print said `M4x0.7 - 6H THRU` with no 5X. A shop could read that as one tapped hole.
- Decision: holes in a view belong together when their note reads the same, not when their measured numbers are the same.
- Existing drawings: the count comes right when the drawing is opened again.
- Tests: `tests/test_tapped_and_hidden.py`. Picture: `renders/2026-12-23-fusion-check/thread-count-before-after.png`. Not tried in Fusion.
- Reopen if: two holes that need different treatment read the same in a note.

## ADR-255: A sheet metal limit can be accepted as designed, by name (2026-12-23, Claude Code; follows handbuilt-cad template f26f2d65da02, rules 86 and 99)
- Context: handbuilt-cad changed its template (its PR 188) and this copy follows it without asking (owner, 2026-12-22). Before, a part with one bend
  relief that is right as it is could only print as a marked draft or as modeled with no tolerances.
- Decision:
  - The engineer may accept a hole, flange or bend relief limit, one problem at a time, with initials and a reason. When none is left open the
    drawing is a normal one and may go to the vault. A bad bend angle or a blank that fits no sheet cannot be accepted.
  - Each prints on the flat pattern, numbered after the open ones, under ACCEPTED AS DESIGNED: the limit, the initials and the date. The reason is
    kept in the drawing and not printed. An as-modeled drawing lists none.
  - It covers the problem as measured. When the size or the place changes the problem is open again, and Checks says the acceptance no longer counts.
  - Only the person at the editor accepts: an agent's batch of commands may not hold it.
  - A relief or slit that is too small says how wide it is and how far it runs past the bend zone.
- In the editor: a button beside each problem, in the question box and on the Sheet tab; it uses the box that was there. "Take back" undoes one.
- Checked against handbuilt-cad's own relief code on 600 random shapes: no difference.
- Tests: `tests/test_sheet_metal.py`. Picture: `renders/2026-12-23-accepted-as-designed/`. Not tried in Fusion.
- Reopen if: handbuilt-cad changes what may be accepted.

## ADR-256: A tilted hole does not stretch the overall size (2026-12-23, Claude Code; found on FH-204 in work Fusion)
- Context: the front view of a foot 62.93 wide printed 63.79. The oval of a tilted hole stands upright in that view, and its box was taken as if it
  lay on its side, so it stuck out past the part. The view's box gives the overall size and the zero of every size in it.
- Decision:
  - The box of an oval follows the way the oval is turned.
  - An outer edge moves onto the model's true size when it is short by up to two pixels of the depth picture, not only by the mesh's own error: a box
    91.5 high with a rounded bottom edge printed 91.45.
  - Two line ends drawn on until they meet may pass the model by a few pixels. They are cut back to it: a part 16.0 deep printed 16.06.
- Checked on the 85 parts of the fuel hanger and the AOI: every flat view's width and height match the model within 0.006 mm. Before, six
  parts had a view with an oval past its box, by 0.2 to 2.6 mm.
- A drawing made before this keeps its old sizes until its views are drawn again.
- In since v0.2.0 (2026-12-12), the first version with automatic overall sizes. In v0.2.2 the front view width printed 51.29 for 51.10 on FH-202,
  45.99 for 45.71 on FH-203 and 63.79 for 62.93 on FH-204. The other three parts are screws. The fuel hanger and AOI assembly views were right.
- Tests: `tests/test_analytic_curves.py`, and `tests/test_overall_sizes_match_the_model.py` compares every overall size with the model.
  Picture: `renders/2026-12-23-fusion-check/tilted-hole-width-before-after.png`. Not tried in Fusion.
- Reopen if: a view's overall size and the model differ again.

## ADR-257: A bore that a face cuts far open gets its center too (2026-12-23, Claude Code; changes ADR-253)
- Context: an R15 bore through the side of a block, with its center outside the part and 141 degrees left, printed its radius and no place, and
  Checks said nothing. ADR-253 asked for 170 degrees.
- Decision: an inside round of R1.5 or more that goes round 88 to 170 degrees gets its center when both its ends stop at a corner on a straight
  edge. A rounded corner runs smoothly into its two walls, which give its place, so it gets none. From 170 degrees on nothing changes.
- The center may lie past the part: its line then stands beyond END.
- Checked on the 85 parts of the fuel hanger and the AOI: two get new CENTER lines, both on rounds cut open like this.
- Existing drawings: the lines show up when the drawing is opened again.
- Tests: `tests/test_part_dimensions.py`. Picture: `renders/2026-12-23-fusion-check/cut-open-bore-center.png`. Not tried in Fusion.
- Reopen if: shallow scoops under 88 degrees need a place as well.

## ADR-258: Title block text has one size and changes only when it is too long (2026-12-23, Claude Code; follows handbuilt-cad template 8f641a52149f, rules 43 and 98; changes ADR-241)
- Context: the owner asked for one text size and font on every drawing. Our DESCRIPTION shrank from 38 letters on, also when it fit, and a long
  one stayed on one line at a small size.
- Decision:
  - One standard size per box on every format: 3.2 mm, DESCRIPTION 4.6, SOURCE 2.2. A value that fits its box always prints at that size.
  - A value too long for its box is broken at a space into two lines or shrunk on one line, whichever prints larger. Of equal breaks the one before
    a bracket wins, then the one with the shorter longest line. Lines the engineer broke stay as they are. Boxes never move or resize.
  - A value keeps 0.5 mm clear of each side of its box, not 1 mm.
  - The strip on sheet 2 and later: SCALE 27 mm, UNITS 18, PART / DWG NO. 45, so AS SHOWN and inches print at the standard size.
- Kept: MATERIAL leaves off its brackets when two lines would still be too small to read (ADR-194).
- handbuilt-cad template 4400b5550496 (sheet 1 SIZE prints just `B`, rule 43) came the same day: ours already printed it so; a test keeps it.
- The format editor's preview and the approval stamp map use the same rule, so all three agree.
- Existing drawings: the new text shows up when the drawing is opened again. A saved format keeps its own box widths.
- Tests: `tests/test_title_template.py`. Picture: `renders/2026-12-23-title-block-text/before-after.png`. Tried in work Fusion 2026-12-23.
- Reopen if: handbuilt-cad changes the text sizes or the boxes again.

## ADR-259: The editor opens in Chrome only, and one drawing has one window (2026-12-23, Daniel; changes ADR-076, ADR-170 and ADR-173)
- Status: the editor itself has its own window since ADR-276. Chrome stays for sparkCAD links and when that window can't be used.
- Context: Daniel: "Never use Edge. Use chrome. That's what everyone else uses too." The app window tried Edge first and a tab went to the
  default browser. A click on SR Drawing for a drawing that was open opened it once more; the older page stayed behind.
- Decision:
  - The editor, its waiting page and every sparkCAD link SR Drawing opens go to Google Chrome. A tab joins the Chrome window that is open.
  - A second click brings the open window forward, restored when it is minimized, and it reads the drawing anew. Unsaved work and undo stay.
  - When that can't be done (the drawing is a tab behind another one, or Windows refuses) a new page opens and the older one closes itself.
    The drawing lives in the editor's server, so nothing is lost with the page.
  - A PC without Chrome opens the default browser, and the editor says to install Chrome (Claude Code's pick: the engineer can still work).
- How the window is found: the open page shows a one-time mark in its title for three seconds, and Windows' window list is searched for it.
- Our tests never open a browser window or move one: `tests/conftest.py` puts stand-ins there.
- Rejected: refusing to open without Chrome; closing the older page every time (it loses the zoom and the place on the sheet).
- Tests: `tests/test_editor_window_ap242.py`, `tests/test_existing_drawing.py`, `tests/test_window_forward.py` (GitHub's Windows run). The page
  side was tried in a real Chromium, as a tab and as an app window, and all of it in work Fusion on 2026-12-23. Not tried: joining an engineer's own Chrome window.
- Reopen if: an engineer wants the same drawing open twice.

## ADR-260: The file's own description and material win, and the F3D always goes with the STEP (2026-12-23, Daniel on marked-up pictures; changes ADR-110, ADR-216, ADR-224)
- Status: accepted.
- Context: Daniel, on sparkCAD's side panel: "all data card values must be saved when checked out to write to file"; "most data card
  values must be overwritten by file properties, regardless of what was input manually before. this requires engineers to keep the
  actual models and files data correct"; "if material is in the model, it must overwrite manual entry"; "the F3d should be required".
  ADR-216 and ADR-224 let sparkCAD's text win and stopped Save to vault until the file followed it.
- Decision, one rule per field (agreed with the sparkCAD side, IAP step 0293):
  - Description, material: a change typed on the Data Card while checked out is marked there. The next SR Drawing click offers it
    and one approval writes it into the Fusion file. Save to vault never waits for it: the save sends the file's description and
    material, they replace the card's and clear the mark. sparkCAD's history keeps the old and the new value.
  - A blank in the file wipes nothing. A made part still needs a file name, a description and a chosen material (ADR-090, ADR-201).
  - Part number: from the vault only. Customer, their number and rev, notes, part type: Data Card only, no such Fusion property.
  - Only marked changes come down, read in one call. A sparkCAD without step 0293 does not mark descriptions: there every
    description that differs is offered, as before, and it does not stop the save either.
- F3D: Save to vault stops when Fusion did not write the F3D of a design with no linked parts; the click is repeated. With linked parts
  a failed archive is only noted, because Fusion may refuse such an archive (ADR-110, its limit) and sparkCAD asks for it at Submit.
  A drawing opened from the vault carries no new model; the item's F3D stays.
- Tests: `tests/test_vault_sync.py`, `tests/test_vault_material.py`, `tests/test_lifecycle_flow.py`. Not tried in Fusion.
- Reopen if: engineers lose card text they meant to keep, or a linked assembly's F3D turns out to be written every time (then require it).

## ADR-261: One shop file of a kind per item (2026-12-23, Daniel on a marked-up picture; changes ADR-166)
- Status: accepted.
- Context: Daniel: "a single vault listing must have one and ONLY one: model, drawing, BOM, or anything else." sparkCAD refuses a save
  that carries two files of one kind (IAP step 0294). ADR-166 let an engineer add any number of shop files.
- Decision: in Save to vault each kind holds one file: cut file (DXF, DWG), CNC
  program, print G-code, print file, laser file, table, picture, and one per ending of anything else, the same kinds as sparkCAD's. A second one takes
  the first one's place while picking and a line says so. A drawing or model
  file (PDF, STEP, STL, F3D and the like) is not taken as a shop file: the save already
  sends the drawing and the model, so a PDF setup sheet would be a second drawing. The save checks the same before it writes anything.
- Limit: a part milled in two setups with one program each needs one combined program file.
- Tests: `tests/test_lifecycle_package.py`, `tests/test_part_type_and_own_python.py`.
- Reopen if: Daniel wants several programs for one part.

## ADR-262: The program that wrote a STEP file is not a maker's number (2026-12-23, Claude Code, found in work Fusion)
- Status: accepted.
- Context: a STEP file written by Open CASCADE opens in Fusion with the part number "Open CASCADE STEP translator 8.0 1" and the
  description "Open CASCADE Model". SR Drawing read that number as a maker's, so the part counted as bought (ADR-232): no Spark
  number, no name to approve. Daniel's rule is a Spark number or a real maker's number (ADR-226).
- Decision: that number counts as blank and that description as empty, like SOLID and Fusion's date stamp (ADR-174). The part is made
  here, takes a Spark number and is offered a name.
- Tests: `tests/test_no_blank_numbers.py`, `tests/test_bom_numbers.py`.
- Reopen if: another program's STEP files bring a stand-in number of their own.

## ADR-263: Checks looks at drafting practice, callouts stand beside the part, stainless by default (2026-12-23, Claude Code; follows handbuilt-cad template aeb2727eedfa, rules 19, 47 to 50, 53 to 55, 62 to 64, 72, 104, 107 and 109; continues ADR-206, ADR-222, ADR-240)
- Context: handbuilt-cad changed its template (its PR 198) and this copy follows it without asking (owner, 2026-12-22).
- What was so already: INSIDE and OUTSIDE radii of one size are two callouts (ADR-160), a step too small to read (ADR-240), words that name a mating
  part (ADR-222), the note that the 3D model defines the rest, ordinates named beside their feature and given once.
- Decision:
  - **Checks, part drawings only**, one line each, a click goes to it: text on a view of the part; a longer size inside a shorter one; one size given
    twice (a reference size in parentheses may repeat); two sizes whose ends print under 1 mm apart with no detail; plain length sizes on a sheet of
    ordinates; a slot whose center ordinates were hidden; an extension line along the edge it measures, or a side of the view where it crosses more
    or runs 5 mm further than on the other; a note's leader that ends off the part or on another size than its text says; text under 1 mm from an
    angle's text; a snap feature with no detail or section, a size over the bumps; sizes left to the model with no note. It never stops a save.
  - **Our own callouts keep to it:** hole, slot and radius callouts on the Dimensions sheet stand beside the views where there is room. Before, they
    could sit in an open face of the part.
  - **A length between two edges** starts at the ends nearest the dimension, also after it is dragged to the other side. It started where the edge
    was clicked, so its extension lines ran along the edges.
  - **A slot end that a model cuts into two faces** is still one end: the slot gets its SLOT callout, not `3X R5.0 INSIDE`.
  - **Stainless by default:** Checks lists the SR Fastener screws, nuts and washers in another finish. SR Fastener offers stainless first already. A
    maker's part and a PEM part keep their own. Nothing is refused: the engineer picks another finish when the job asks for it.
  - **Edge wording:** no change. SR Drawing writes none on a part, assembly or weldment, and an engineer's own words stay (ADR-233).
- Not copied: a switch that accepts one line as it is (ADR-234 turned the same down: a tick can be wrong while the drawing is); the test that a FLOOR
  note ends on a floor (the drawing file keeps a view's lines, not the depth of its faces).
- Existing drawings keep the look they were issued with until their next issue (handbuilt-cad DRAWING-RULES 7a). Slot and radius callouts are placed
  each time a drawing is drawn, so without this an approved drawing would have moved them just by being opened. Now a drawing saved before this keeps
  the old placement (and a cut slot end its old callout) when it is opened, saved, exported or gets its approval date. It takes the new placement when
  the engineer changes the drawing, starts a New rev or updates the views, in the same undo step. The file cannot tell offline whether sparkCAD approved it
  (it learns that at the next New rev), so this holds for every older drawing, approved or not. Checks may list the old text on the part; it stops nothing.
- Tests: `tests/test_drafting_practice.py`. Six made-up parts were drawn: before, three had callout text on the part; after, none, and no drafting line on
  any. The same six, saved by the version before this and opened in both, print the same picture pixel for pixel. Picture:
  `renders/2026-12-23-drafting-practice/callouts-before-after.png`. Not tried on FH-200, AOI or in Fusion.
- [2026-12-25, follows handbuilt-cad 75761c6f6eae, taken in by ADR-284: Checks looks at assemblies and weldments too, for ADR-267's two lines only: text over text, and a line through a
  text. Not listed there: a view drawn twice, which is the engineer's choice. SR Drawing makes no install steps, so its new rule 31a has nothing to check here.]
- Reopen if: a line is wrong often enough that engineers stop reading Checks.

## ADR-264: A drawing made by an older version says so and offers Update views (2026-12-23, Claude Code; follows ADR-197 and ADR-256)
- Context: ADR-256 fixed overall sizes that came out too large on parts with tilted holes. A drawing keeps its own lines, so one made before the
  fix kept the wrong size, and nothing said it: Update views showed up only when the model had changed.
- Decision:
  - Every view in a drawing file carries a number for the rules that drew it. A file from before this has none and counts as older.
  - The editor's yellow bar then says "Drawn by an older version: an overall size can be wrong" with Update views, and Checks opens by itself.
    Without the model at hand Checks says to click SR Drawing in Fusion first.
  - Update views draws the views again and keeps notes and sizes on their edges, as for a changed model. Undo brings the old lines back.
  - The number goes up only when views come out with other sizes or lines, not with every release.
- Shown on every older drawing, not only on parts with tilted holes: the drawing file does not say which holes are tilted.
- Rejected: updating without asking (it changes a sheet someone may have approved).
- Tests: `tests/test_old_views.py`. Picture: `renders/2026-12-23-older-drawings/update-views-before-after.png`. Not tried in Fusion.
- Reopen if: engineers see the bar on drawings where it never matters.

## ADR-265: Round edges at a slant are smooth, closed and at their true size (2026-12-23, Claude Code; follows ADR-083 and ADR-194)
- Context: on the fuel hanger's screws the rear head rim showed corners and stopped short of the head's side lines. Measuring it turned up more: a
  circle turned less than 23 degrees was drawn as a circle of the mean size, and one seen nearly edge-on (from 85.5 degrees) as a flat line. On a
  20 mm round that was up to 0.7 mm off.
- Decision:
  - A turned circle is drawn as its true oval from 2 degrees on, down to a line only when it is truly edge-on.
  - A partly seen oval gets a point every 2 degrees, not every 5.
  - Where a round body turns away from the viewer, its own side no longer hides the rim. A hole's far rim stays hidden there, since its plate really
    is in front.
- Checked on the 85 parts of the fuel hanger and the AOI: overall sizes the same within 0.01 mm. A made-up round at 13 tilts: rims within 0.08 mm of
  the model, the worst where a thin sliver of the rear rim shows.
- Existing drawings: they get it with Update views (ADR-264).
- Tests: `tests/test_round_rims.py`. Picture: `renders/2026-12-23-older-drawings/screw-head-before-after.png`. Not tried in Fusion.
- Reopen if: a drawing needs a slightly turned hole called out as a circle.

## ADR-266: Press-in parts and slanted bend lines on sheet metal (2026-12-23, Claude Code; follows handbuilt-cad template d3399987f003, rules 81, 83, 86a, 86b and 99; continues ADR-158, ADR-255)
- Context: handbuilt-cad changed its template (its PR 197) and this copy follows it without asking (owner, 2026-12-22). ADR-263 took its PR 198.
- Decision:
  - Press-in parts (PEM clinch nuts, studs, standoffs): on the Sheet tab, each hole size that a part on file is made for gets a list, with only the
    parts this sheet is thick enough for. The holes then print the maker's size, tolerance and a tag (`4X ⌀5.41 +0.08/-0.00 THRU, H1`) on every
    sheet, and the flat pattern sheet gets the CLINCH HARDWARE table. None is picked by itself.
  - Every number is SR Fastener's, with the PEM data sheet page it came from; the catalog script writes SR Drawing's own copy. The drawing keeps
    the numbers it was made with. No number is typed in.
  - The hole, the sheet's thickness and the distance to the edge are held to the maker's limits. A miss is a model problem that cannot be accepted
    by name: the limit is not ours. Stainless sheet gets a line to check its hardness, which the drawing cannot measure.
  - A slanted bend line is placed by both of its ends. Before, the engineer was told to do it by hand. An older drawing keeps the look it was
    issued with until a sheet metal answer or the model changes.
- The unfolded blank of rule 86a followed the same day: ADR-268.
- Limits: metric PEM parts only; one part number per hole size; made-up sheet metal only, not tried in Fusion.
- Tests: `tests/test_press_in_parts.py`. Picture: `renders/2026-12-23-press-in-parts/`.
- Reopen if: a sheet needs two part numbers in holes of one size, or inch press-in parts are wanted.

## ADR-267: Checks lists text over text and lines through a text (2026-12-23, Claude Code; follows handbuilt-cad template feccabf6836b, rules 13a, 19 and 109; continues ADR-263)
- Context: handbuilt-cad's PR 199. Two things printed on top of each other can only be read by guessing.
- Decision:
  - The Checks tab of a part drawing lists text printed over other text, and text with more than 1 mm of a line through it (a leader, an extension
    line, the part). It looks at the finished sheet as it prints, so it covers what SR Drawing places and what the engineer placed. One line per item.
  - Left out, as in handbuilt-cad: one-letter marks, text round an angle (rule 72) and text with its own white ground. Text on the part is rule 49's line.
  - On the flat pattern sheet a note's leader keeps off the title and off the notes placed before it. Older drawings keep the look they were issued with.
  - Rule 19 (a short flat of a faceted curve is no chamfer) was already so here: a chamfer note is only made where the engineer clicks one, and only
    for a line between two edges that are square to each other. A test now holds it.
- Tests: `tests/test_drafting_practice.py`, `tests/test_unfold.py`. 12 real parts of the fuel hanger and the AOI: no line in Checks, none wrong. The
  check takes about 0.1 s on the biggest one.
- Reopen if: Checks lists a text that reads well.

## ADR-268: The blank is worked out from the bent model when Fusion has no flat pattern, and compared with it when there is one (2026-12-23, Claude Code; follows handbuilt-cad rules 81, 83, 86 and 86a; changes ADR-158, ADR-266)
- Context: ADR-266 kept Fusion as the only way to a blank. The owner (2026-12-23): "The latest and only drawing template should be here, which pulls
  only from HB until everything goes live", so handbuilt-cad's rule 86a counts here too. The code is the old SR Drawing project's port, tried again here.
- Decision:
  - No flat pattern in the design: SR Drawing lays the bent model flat itself (outline, holes, bend lines, angles, directions, each bend's own inside
    radius) and prints the flat pattern sheet. It says why and asks for Fusion's when it cannot be sure: a sharp corner where a bend should be, an
    emboss, a tube, a cut not square through a bend. It never guesses.
  - A flat pattern in Fusion is always the one drawn. The bent model is laid flat too, and each difference in size, cutouts or bends is a warning.
  - No DXF comes from this: the cut file is still only Fusion's own export.
  - A bend table with more than one radius prints each bend's own when it is known. A flange is measured where its bend line has metal, so a notch
    across the bend is no short flange.
- Limits: tried on made-up bent parts with known sizes, not on a real one or in Fusion.
- Tests: `tests/test_unfold.py`. Picture: `renders/2026-12-23-unfolded-blank/`.
- Reopen if: the two blanks differ on a part whose flat pattern in Fusion is right.

## ADR-269: A sheet's printed thickness always holds the model; Checks shows the sheet metal checks (2026-12-24, Claude Code; changes ADR-158, ADR-227, ADR-268)
- Context: the first look in work Fusion at ADR-263 to 268, on a new bent part of 1.5 mm aluminum. The title block said `1.60 ±0.09` (1.51 to 1.69), so the
  part was outside its own drawing, and nothing was asked. Checks asked for the radius of a slanted bend the bend table already gives. A press-in hole too
  close to the edge was on the Sheet tab and on the drawing, but not in Checks.
- Decision:
  - A model's thickness is a standard size only when that size's own tolerance holds it. Before, .0005 in was added for rounding (handbuilt-cad's number), just
    enough to take 1.5 mm for .063. Now the engineer is asked, as rule 74 says: change the model, or keep 1.50 as a nonstandard thickness. All other
    sizes match as before. handbuilt-cad took the same rule the same day (template 623401b2a381), so nothing differs; the question names the two nearest sizes, as there.
  - A bend's inside radius, and the outside one that follows from the thickness, are not listed as missing: the flat pattern sheet gives them.
  - The Checks tab lists everything the sheet metal checks say. They only reached the drawing file's own check before, so an engineer never saw that Fusion's
    flat pattern and the bent model differ (ADR-268), or that 6061 cracks on tight bends. What stops a save is unchanged.
  - A changed model is laid flat again each time its drawing is opened. A moved hole changes no thickness, material or radius, so the flat pattern sheet
    kept the hole at its old place while the Dimensions sheet had the new one, and Checks said nothing (second look, no flat pattern in Fusion). A model
    that lies flat differently is asked about new problems again. An unchanged model changes nothing in the drawing.
- Existing drawings: a sheet that was taken for .063 at 1.5 mm asks for its thickness when it is next opened.
- Tests: `tests/test_sheet_metal.py`, `tests/test_unfold.py`. The first look itself: overall sizes, press-in callouts, both blanks (170.50 x 83.77), slot, tilted hole and text over text passed.
- Reopen if: engineers are asked about sheet they buy as a standard size (then add the metric sizes, with their source).

## ADR-270: A press-in part keeps its face when the flat pattern sheet turns over (2026-12-24, Claude Code; changes ADR-266, ADR-268)
- Context: second look in work Fusion. A clinch nut was picked as NEAR on the blank worked out from the bent model. Then a flat pattern was made in Fusion. The
  same sheet now showed the part from its other face (outline mirrored, bends DOWN), and the table still said NEAR = toward the viewer. A shop would have pressed
  the nuts into the wrong face, and Checks said nothing.
- Decision:
  - With a press-in part picked, the drawing remembers the flat pattern the side was said on. When another one comes, the two are laid over each other: seen from the
    other face the outline is mirrored and every bend goes the other way, and NEAR and FAR swap. Turned round on the paper changes nothing.
  - The part changed in the same step: each flat pattern is laid over its own bent model, whose upper face is the fixed point.
  - Neither works (no bent model that lies flat, and a changed part): the side is asked again. The table prints `?`, and the drawing does not go to the vault
    until it is answered on the Sheet tab. It is never guessed.
  - The sheet still shows Fusion's flat pattern the way Fusion does.
  - A flat pattern deleted in Fusion counts as none at once. Fusion answers with an internal error until the design is opened again, and the whole sheet metal
    read was dropped without a word: the sheet kept an old cut shape. A sheet metal read that fails, or a model that is no longer one sheet metal body, is now a
    line in Checks and stops the save to the vault.
- Rejected: always drawing the flat pattern from one face (it would turn over drawings already issued).
- Also: Checks writes a part number as it is, not in lower case, and does not ask for a bend's radius while the thickness question is open.
- Tests: `tests/test_press_in_parts.py`, `tests/test_sheet_metal.py`. Seen in work Fusion: the side turned over right, back again, and held through a moved hole.
- Reopen if: engineers are asked again for a side when nothing about the part changed.

## ADR-271: The flat pattern sheet says which side it shows, and a click works while Fusion shows the flat pattern (2026-12-24, Claude Code; follows handbuilt-cad rule 80; changes ADR-158, ADR-270)
- Context: fourth look in work Fusion. Fusion's flat pattern was drawn mirrored against the top view and only DOWN and FAR hinted at it. The note sent the shop to
  SHEET 1 for the formed sizes, which are on the Dimensions sheet. A click while Fusion showed the flat pattern wrote no STEP, so Save to vault would not work.
- Decision:
  - The title reads `BLANK ... (SAME SIDE AS TOP VIEW)` or `(OPPOSITE SIDE TO TOP VIEW)`, as handbuilt-cad's rule 80 asks. Nothing when it cannot be told.
  - The note says FORMED DIMENSIONS ON THE OTHER SHEETS GOVERN. Drawings made before keep their words and title until the model changes.
  - The click takes the design from the document, not from what Fusion shows at that moment.
- Known, in Fusion itself: after a flat pattern is deleted, Create Flat Pattern says one already exists. Close and open the design to make a new one.
- Tests: `tests/test_unfold.py`.
- Reopen if: the top view is not the model's own top.

## ADR-272: The side a press-in part goes in is asked, never guessed (2026-12-24, Claude Code; changes ADR-266, extends ADR-270)
- Context: last look in work Fusion. A newly picked nut always started on the near face. The same part starts inside with the blank from the bent model
  and outside with Fusion's own flat pattern, and nothing asked anyone to check. A nut on the wrong face is a scrapped part.
- Decision: a newly picked part starts at Not answered. The table shows ? and Save to vault stops until the engineer picks Near face or Far face. A side already
  picked is kept.
- Tests: `tests/test_press_in_parts.py`.
- Reopen if: Fusion gives the side of a modeled press-in part.

## ADR-273: The flat pattern sheet as in handbuilt-cad 2213469b104b (2026-12-24, Claude Code; follows its PR 212, rules 50a, 80, 81 and 83; changes ADR-271, extends ADR-268)
- Context: the looks in work Fusion showed six things a shop could misread on a part with a slanted flange. handbuilt-cad fixed them in the template, and this copy follows.
- Decision:
  - 0,0 stays at the blank's bottom-left corner, so no location is negative. With no metal there it reads `0,0 (OFF PART)`, two thin lines run to it, and a note gives
    a corner on the metal to zero on.
  - Every bend location carries its bend's name; a slanted one LEFT and RIGHT, the same in both directions. Its angle is a reference line under the bend table.
  - Metric sheet metal prints 2 places on every size, on every sheet, so two sides of one slot get one tolerance. Other metric drawings stay as they are: the owner
    is asked about those in handbuilt-cad's own project.
  - Note 1 names the sheets that carry the formed sizes, and the title the sheet with the top view. When the side cannot be told, Checks says so.
  - The title moves up with the longer locations, and the blank down, so that both stay inside the frame.
  - A drawing issued before keeps its look until a sheet metal answer or the model changes.
- Tests: `tests/test_unfold.py`, with handbuilt-cad's own part and numbers. Picture: `renders/2026-12-24-flat-pattern-words/`.
- Reopen if: the owner decides on the decimals of other metric drawings.

## ADR-274: A flat pattern side nobody can tell is never printed as known (2026-12-24, Claude Code; follows handbuilt-cad template 8fd1bf9a4fb3, its PR 213, rules 80, 83, 86a and 86b; changes ADR-273)
- Context: ADR-273 left the side off the title when nobody can tell it (a bent model that cannot be laid flat, or one that does not match Fusion's flat pattern).
  The bend table still said UP = TOWARD VIEWER and the press-in table NEAR or FAR. Both are read from that side, so a guess there can scrap parts.
- Decision:
  - While the side is not known, DIRECTION and SIDE print `-`, each with a line that sends the shop to the formed views or tells it to ask, and a note says the side is
    not confirmed. A single bend with no direction prints `-` too. The words are handbuilt-cad's.
  - The editor asks which side it is, in the sheet metal questions it already has, and only then. Same, opposite, or neither: print it as not confirmed. Save to vault
    waits for that answer. Stating the side brings everything back.
  - A changed model is asked about again: the part may have turned over.
- Rejected: only a line in Checks (nothing in the editor could then bring the directions back).
- Tests: `tests/test_unfold.py`. Picture: `renders/2026-12-24-side-not-confirmed/`.
- Reopen if: engineers are asked for a side the drawing could have told by itself.

## ADR-275: Fixes from the sixth look in work Fusion, and the old press-in form is dropped (2026-12-24, Claude Code; extends ADR-273; changes ADR-179; closes question A4)
- Context: a size added with Smart dimension on a metric sheet metal drawing printed 75.0 and R3.0 beside the drawing's own 75.00. A save that was refused, because the
  press-in side was not answered, still put rev A, REV and DRAWN BY on the drawing.
- Decision:
  - A size added by hand prints 2 places there too, on screen and in the PDF.
  - Rev A starts only when nothing about the sheet, the model or its sizes stops the save.
  - The owner answered A4 (2026-12-24): the old form for typing a press-in part's sizes, kept only on a parked branch, is deleted (a; gone from GitHub the same day). Sizes that are missing get added to
    the PEM list when needed, with their source.
- Tests: `tests/test_unfold.py`, `tests/test_sheet_metal.py`.
- Reopen if: a shop needs press-in parts of another maker often.

## ADR-276: The editor has its own window, with no browser (2026-12-24, Daniel, B1a; supersedes the window part of ADR-076, changes ADR-259)
- Context: Daniel: "Is there a way to make sr drawing it's own app instead of a chrome app? I'd rather it not rely on any specific browser directly. Can more than one
  drawing be open at a time in editor?" A trial ran on the work PC on 2026-12-23; he picked "Own window, our own engine".
- Decision:
  - Every drawing opens in a window of the program "SR Drawing", with its own name and icon. The engine is Electron's published build, pinned by version and sha256.
  - One program, one window for each drawing, any number at once. A click on a drawing that is open brings its window forward and it reads the drawing anew; unsaved
    work and undo stay. A new window takes the size and place of the last one.
  - The engine is set up once per Windows user (159 MB download, 358 MB on disk), no admin rights: by the setup file, and in the background at every start of Fusion when it is
    missing or its pin moved. A click that finds none waits up to two minutes for it. The version before it is removed.
  - When it can't be set up or Windows refuses to start it, the drawing opens in the browser this once, the editor says why, and the next click tries again (Claude Code's pick: the
    engineer can still work).
  - Closing a drawing with changes not saved asks first. PDFs open in a window of the same program. sparkCAD still opens in Chrome, where the engineer is signed in.
  - "Open as" and the settings menu that held only it are gone.
- The program shows only pages of this PC's own editor, gives them no rights on the PC, and runs its few lines from the SR Tools folder, so an SR Tools update changes it without a download.
- Rejected: WebView2, almost nothing to download but Edge's engine ("Never use Edge"); Qt WebEngine, about 256 MB and an older Chromium; Tauri, WebView2 on Windows; keeping Chrome.
- What it costs: we bring in the engine's security updates, about every 8 weeks (BACKLOG). The program is not signed.
- Tests: `tests/test_own_window.py` (its last one opens the real window in GitHub's Windows run), `tests/test_existing_drawing.py`.
  In work Fusion on 2026-12-24, with the screen locked: set-up at start (4 s), the waiting page above Fusion, Save to vault on staging, a changed model in the same window, a
  second design in its own window, PDF and print all passed.
- Reopen if: Smart App Control or a virus scanner blocks the program on an engineer's PC.

## ADR-277: A corner the line tracing cut off by a pixel is drawn sharp (2026-12-24, Claude Code; extends ADR-122)
- Context: in work Fusion a 125.00 edge dimensioned by hand printed 124.99. The tracing had joined two edges with a 0.017 mm slanted piece, so the long edge began
  0.014 mm late. Every bent part tried here had such corners.
- Decision: a piece no longer than 1.5 depth pixels, between two straight pieces at least ten times as long, is replaced by the corner where those two meet. A true chamfer
  that small cannot be told from the tracing at that scale, and is seen in a detail view, whose pixels are finer.
- Rejected: rounding the printed size (the drawing would still hold the wrong points).
- Tests: `tests/test_line_tidy.py`.
- Reopen if: a real edge break disappears from a view.

## ADR-278: The blank from Fusion's flat pattern keeps the most metal (2026-12-24, Claude Code; extends ADR-158; as ADR-268 does for the bent model)
- Context: a part with a 0.5 mm chamfer on both faces of one edge printed its blank 0.50 mm short. The outline was read from the top face, which lies inside the chamfer. A
  countersink on that face made its hole too large to cut, and a pocket looked like a cutout.
- Decision: when the flat body's volume is not its top face times the thickness, the outline and cutouts are read from sections through the sheet: the largest outline, each
  hole at its smallest, and only cutouts that go right through. When no one depth shows the whole outline, the read stops and says why; a blank is never guessed.
  An ordinary part is read as before.
- Tests: `tests/test_sheet_metal.py`, on stand-ins for Fusion; the real read is checked in work Fusion before release.
- Reopen if: a shop wants the chamfered face's outline instead.

## ADR-279: Inch weldments print two decimals (2026-12-24, Claude Code; the owner's pick in handbuilt-cad's project, its rules 50a and 88, template 3b0a8a47d6aa, PR 216; changes ADR-221)
- Context: an inch weldment printed 6.000, which takes a tolerance row half as wide as the metric drawing of the same part.
- Decision: every size, cut length, weld length and gap between welds on an inch weldment prints 2 places. A weld size and a root gap keep 3 (z.125: no fillet gauge has .13).
  A stock size keeps 3 too (.083 wall): it names what to buy. Metric weldments stay at 1.
- Tests: `tests/test_weldment.py`, `tests/test_part_dimensions.py`.
- Reopen if: a weld shop asks for tighter sizes.

## ADR-280: Counterbores and countersinks name the face they are cut from, and none is left out (2026-12-24, Claude Code; follows handbuilt-cad template 9fea71cd5519, its rule 21b, PR 217; changes ADR-121)
- Context: work Fusion showed a 90 degree countersink printed as 9 degrees and a 100 degree one as 1: a rounded number lost its zeros. By the code, wider ones were left off
  with no warning, and so was every countersink on the far face. The narrower of two counterbores on one face said FAR SIDE, and a view from behind named the faces
  the wrong way round. A wrong size or face can scrap a part.
- Decision:
  - Near is the face the callout's own view looks at, also in a view from behind. Its steps print first, narrow to wide, then the other face's, each ending in FAR SIDE.
    Both faces print, equal sizes too. Every depth is measured from the outside face.
  - A cone of 60 to 120 degrees that opens on an outside face is a countersink. Drill points are not called out.
  - Whatever else is found in a hole (a taper, an undercut, a wider bore inside, a cone with no bore, a broken edge) is a line in Checks. An engineer's note on edges
    covers the broken edges.
  - A hole's record keeps its steps with the end each is cut from; sizes no longer pass through printed text. A callout saved before keeps its words until the views are
    updated, and such a drawing offers Update views (ADR-264).
- Tests: `tests/test_hole_steps.py`, with handbuilt-cad's own cases.
- Reopen if: a cone that is no countersink gets a callout, or Checks lists steps nobody needs.

## ADR-281: Metric drawings print one decimal, two for tight holes (2026-12-24, Claude Code; the owner's pick in handbuilt-cad's project, its rule 50a, template e94285de6306, PR 215; changes ADR-158, ADR-221, ADR-273)
- Context: with zeros dropped, two sides of one slot read 17.0 and 31.39. The first took the X.X tolerance row and the second the X.XX row, only because one is a round number.
- Decision:
  - A metric part, assembly or weldment drawing prints 1 place on every size, zeros kept: 17.0 and 31.4. Metric sheet metal stays at 2.
  - A tight hole prints 2 in mm and 3 in inches: its size, and its place in the ordinates and hole tables. A hole is tight when its callout has a tolerance of its own.
  - A size with a tolerance of its own gets at least the decimals that tolerance needs (31.39 ±0.05). A dimension's own decimals still win.
  - Weld sizes and root gaps print as the engineer typed them. Inch weldments: ADR-279.
  - It counts for every drawing the next time it is drawn, as ADR-221 did for inches. What is in the vault does not change.
- Rejected: a separate list of tight holes to keep (the tolerance on the callout already says it).
- Tests: `tests/test_part_dimensions.py`, `tests/test_dimension_text.py`, `tests/test_dimension_fits.py`.
- Reopen if: a tight hole needs its decimals without a tolerance on its callout.

## ADR-282: Sheet metal prints 2 decimals in inches and 1 in mm (2026-12-24, Claude Code; the owner's pick in handbuilt-cad's project, its rules 50a and 81, template e43f2790d8b6, PR 218; changes ADR-221, ADR-273, ADR-281)
- Context: sheet metal still printed 3 places in inches and 2 in mm, so a laser cut and bent part took a tighter tolerance row than it needs.
- Decision:
  - Formed views and flat pattern print 2 places in inches and 1 in mm. The rows of the block do not change; the sizes now take the `.XX` and `X.X` rows.
  - A hole whose callout has a tolerance of its own prints one more, size and location, on the flat pattern too.
  - The bend radius, allowance and deduction keep one more place, in the table and the note: a shop works out the blank from them. So do stock thickness questions
    and model problems, which are compared with a limit. K stays at 2, a press-in part's hole keeps its maker's size.
  - Two flat pattern locations that print alike are one line.
  - Every printed size is rounded once, from the model's own value with noise under 0.00001 mm cleaned off, and a half goes up: 6.775 prints 6.78 and 12.25 prints 12.3
    (handbuilt-cad's own choice, template a090e62fb127, PR 220). An exact half went up or down by chance, and a hole's depth was rounded to 0.1 mm before it turned to inches.
  - A drawing last issued before ADR-273 keeps its look until it is changed. Every other one prints this the next time it is drawn.
- Tests: `tests/test_unfold.py`, `tests/test_part_dimensions.py`, `tests/test_sheet_metal.py`.
- Reopen if: a formed size needs more places without a tolerance of its own.

## ADR-283: Views move off a cut list that is taller than the BOM (2026-12-24, Claude Code; found in work Fusion; adds to ADR-161, ADR-221)
- Context: marking an assembly as welded puts the cut list where the BOM was. Its stock text can take two lines, so the table grows, and the right view ran into it on screen and in the PDF.
- Decision: when a generated view then touches the table, that sheet is laid out again, as after a new sheet size: at the same scale when it fits, else the next smaller one that does.
  A sheet whose views stay clear keeps its layout.
- The trimetric always keeps 12 mm to the side view: sharing out a sheet's free width could take that room away, down to nothing beside a tall table.
- Tests: `tests/test_parts_list_up.py`.
- Reopen if: a view the engineer placed by hand moves without touching the table.

## ADR-284: The workstation and CAD tools keep themselves up to date here (2026-12-24, Daniel, A6a)
- Context: both plugins got an on/off switch per repo, off until the owner chooses. Asked once for this repo, the owner picked "On for both".
- Decision: `auto_update` is `on` for workstation-core (`repo-profile.json`) and for handbuilt-cad (`.handbuilt-cad.json`).
  Their files in this repo, including our copy of the drawing template, are brought up to date without a question, always by pull request with every check passed.
- Covers this repo's own files only. A PC's setup has its own switch in both plugins, off by default and asked once per PC; this answer is not a yes for it, and nothing was changed on a PC.
  (Corrected 2026-12-24: the question had mixed the two, and both plugins now keep them apart, handbuilt-cad PR 221 and workstation PR 276.)
- Rejected: off for one or both (the owner's pick).
- Reopen if: the owner says "turn automatic updates off", for either one.

## ADR-285: A slanted hole gets a callout in the view that shows its rim as an oval (2026-12-24, Claude Code; found on a real strut whose four countersinks were not on its drawing; changes ADR-172, adds to ADR-160, ADR-280)
- [Callouts on the rim replaced by ADR-305: a view square to the face. How such a hole is read from the model stays.]
- Context: a hole along no X, Y or Z axis was only counted. No flat view looks straight into it, so its size, depth, thread, counterbore and countersink printed nowhere.
- Decision:
  - It is read like any other hole. On the Dimensions sheet its callout points at the oval its rim is drawn as, in the view that shows the most holes of that size, then the
    squarest one. A step on the other face says FAR SIDE. A view needed only for that is put on the sheet.
  - Only a rim that is drawn whole in visible lines counts. Holes no view shows that way stay in Checks, with how many.
  - A step or a blind hole cut into a face that is not square to it gets no number: its depth and width differ round the rim. Checks asks for a note. A plain through hole there gets its callout.
  - A tapped one takes its thread from Fusion as the others do. A click on the oval with the dimension tool makes the same callout.
  - Where the hole sits and its angle stay with the 3D model, which the sheet says.
  - On a sheet metal part with a flat pattern, a plain hole square through a slanted flange is sized there, where it is round, and not again on its oval (handbuilt-cad rules 21c, 81).
  - A thread cut in the model that starts more than one and a half turns below the face, or below the counterbore or countersink there, is listed in Checks, on straight and slanted holes: its
    callout reads as if it starts at the face. A real saddle's threads ran from 3 to 9 mm deep.
  - Older drawings offer Update views.
- Rejected: an extra view square to each slanted face (a big step for the layout, and the oval says which hole is meant). handbuilt-cad has no rule for slanted holes; told to its project.
- Tests: `tests/test_slanted_holes.py`, `tests/test_hole_steps.py`, `tests/test_tapped_and_hidden.py`.
- Reopen if: handbuilt-cad picks another way, or a shop asks for the angle in the callout.

## ADR-288: THRU only on a hole that goes through (2026-12-24, Claude Code; follows handbuilt-cad template 7cfe00f7a162, rule 21a; changes ADR-121, ADR-135)
- Context: two blind holes drilled toward each other printed as one THRU hole (unequal ones as THRU with a counterbore), and so did a hole with a floor thinner than about a third of
  its radius, one whose drill point ends that close to the far face, and one with a ball end. A shop would drill through the part.
- Decision:
  - Holes on one line are one hole only when air lies between them (a clevis, a slot, a cross bore). Solid metal between them parts them. Two threads on one line part the same way.
  - A hole is open at an end when an exact line inside its smallest bore, off its middle, meets no metal from half way down it to a little past that end. A ball end is a floor too.
    A tapped hole with a floor past its thread is blind.
  - That line starts in the hole's air. A core in the middle (the rings on the ends of a real capacitor) moves it out to the wall; with metal all through, the face is buried in the
    solid (found in a bought electronics model) and is no hole.
  - Metal thinner than 0.001 mm (also handbuilt-cad 9ab77a31891e) is a slip of the model, not a floor: across a real flange's tapped hole two faces lie 0.00015 mm apart.
  - Each of two facing holes is called out in the view from its own side; the other one counts as not shown there, so the view from behind comes onto the sheet, or Checks lists it.
  - A thread goes to the hole it lies along, not to another one on the same line (a clearance hole in the next part of a model printed the thread).
  - Drawings made before this offer Update views (ADR-264).
- Rejected: testing points every 0.1 mm past the end (a thinner floor slips through).
- Tests: `tests/test_facing_holes.py`.
- Reopen if: handbuilt-cad changes rule 21a, or a real part has a cone narrower than a drill point at the bottom of a hole.

## ADR-289: Nothing on the title block goes to the vault; the sign-off boxes hold initials only (2026-12-24, Daniel; follows handbuilt-cad 6edc688066f7, rules 13a, 43, 57; changes ADR-190, ADR-209)
- Context: asked whether any rule here fights with handbuilt-cad's, two did. There, anything on the title block, tolerance block, rev log or border fails the build; here Checks
  only listed it. And APPROVED BY printed the approval date after the initials. Daniel: "They're supposed to be only initials in the approved by and drawn by boxes. Then there is
  supposed to be one date box on the right of approved by."
- Decision:
  - Save to vault stops and names each item that prints on one of the three blocks or over the border. Checks lists the same lines, and the save window shows them when it opens.
    Opening, editing, Save and a draft PDF stay allowed.
  - It goes by the printed lines and letters, leaders included, not by the frame round an item: an empty corner of a view over a block is no hit. The band of the draft number does
    not count, because the vault's PDF has none.
  - DRAWN BY and APPROVED BY print initials only, whatever format the sheet has. The row's one date is the DATE box. The date sparkCAD stamps in the rev log at approval stays.
  - A line in Checks about a hole with no callout says that no view looks straight into it. Daniel: "There's no such thing as slanted holes. Typically all holes are perpendicular
    to the surface they are drilled into." ADR-285's callouts on such holes stay until handbuilt-cad's final rules 21c and 81 are copied.
  - A hole's air is also looked for at 0.999 of its radius, so a very thin groove round a core keeps its callout (handbuilt-cad PR 234; adds to ADR-288).
- sparkCAD's own stamp must print the initials alone too: a change in its repo, told to the coordinator.
- Rejected: stopping on the frames Checks uses (a view's empty corner would block a good save).
- Tests: `tests/test_sheet_checks.py`, `tests/test_title_block_signoff.py`, `tests/test_facing_holes.py`.
- Reopen if: a good drawing is stopped.

## ADR-290: Update views leaves no second callout and no lost centre mark (2026-12-24, Claude Code; found in work Fusion; adds to ADR-160, ADR-285, ADR-288)
- Context: a blind hole called out from below was made to go through. After Update views its callout stayed there with the new words, beside the one on top for the same holes. And the
  centre mark of a hole a view does not look straight into was reported as lost although the model had not changed.
- Decision:
  - The callout from behind goes when the front view calls out the same hole, as on a new drawing. One with the engineer's own text or tolerance stays, and so does the only one
    there is. Made blind again, the hole gets its callout from below back.
  - A centre mark finds its hole again however the view draws the rim.
- Tests: `tests/test_facing_holes.py`, `tests/test_slanted_holes.py`.
- Reopen if: a callout an engineer wants disappears.

## ADR-291: Bought parts are read as they come: a file named by its maker's number, stand-ins, and parts of many pieces (2026-12-24, Claude Code; found on a machine of about 90 linked files with many off-the-shelf parts; continues ADR-174, ADR-226, ADR-232)
- Context: Daniel asked for a test with a large real machine, "The RTR also includes lots of OTs parts". Its bought parts showed five ways the number was read wrong.
- Decision:
  - A Part Number that only repeats the file's name stays blank (ADR-174, ADR-226), except when it can only be a catalogue number: capitals and digits with no space, three digits or more (five when
    it holds what could be a word), not a size, a date or an old number of ours. A motor filed as its maker's number was counted as made and would have been given a Spark number.
    The engineer and the approver still see every such part in the purchased list (ADR-232). A short one ("BK12") stays blank, and the stop says why.
  - Fusion's own version (" v3") on the name does not hide that the number only repeats it.
  - A stand-in (TBD, "PRT-TBD (vault)", N/A, none, ?) is no number. It went onto the parts list as the maker's number.
  - An old number of ours in a file name ("FH-201 Flange") is not read out of the first half of a longer one ("SDR-120-24" gave SDR-120).
  - Digits or letters that are part of the maker's number are never called a revision in the file name: a six-digit catalogue number stopped Save to vault as a date.
  - A bought part made of several components is one part: linked in as its own file, a maker's number on the whole, no other linked file inside and no number typed on anything inside. It is one
    record, one parts-list row counted once per placement, and one balloon on whichever piece shows. A motor's STEP came in as 13 pieces: 13 rows and a stop for 13 missing numbers. An assembly with a
    number typed on a part inside keeps listing its parts, so nothing Spark makes can hide in it.
- Limits: stand-in tests only; not yet tried in Fusion. A maker's number shaped like an old number of ours ("LRS-350", with that name) still counts as ours. A bought part whose Part Number is
  Fusion's date stamp still looks like a new part Spark makes: only its maker's number can say otherwise. The pieces of such a part still move apart in an exploded view (BACKLOG).
- Tests: `tests/test_bought_parts.py`.
- Reopen if: an engineer finds a part Spark makes in the purchased list because of its name.

## ADR-292: A big assembly's first sheet stays readable, and a part goes by its number (2026-12-24, Claude Code; found drawing assemblies of 1,007, 432 and 47 solids; continues ADR-205, ADR-221, ADR-252)
- Context: all three were drawn without a stop, in 33 to 131 seconds. The first sheet of the largest was not usable: the 3D view stood on the parts list and the revision table.
- Decision:
  - When a long parts list leaves the 3D view no place at any scale, the flat views take the next smaller scale at which it has one.
  - 1:100 and 1:200 are standard scales too. A row of machines 12 m long was refused before.
  - A balloon stays inside the sheet's border, not just on the paper. With no clear place near its view it takes the nearest clear place on the sheet.
  - A "+" inside a part's name ("Motor + Gearbox") is part of the name. The name was cut there, so the parts list showed the last half, and such a part at the top level was missing from the save.
  - A name that starts with a number of ours keeps it when it also says a hardware word ("CC-804 Clamp cross-bolt block"). A standard's number (DIN, ISO, MS, NAS and the like) is not ours.
  - A ball nut is not asked to come from SR Fastener.
  - The number decides what is one part (Daniel 2026-12-24: "you cannot just look at names because every fastener has the same name you have
    to look at just part numbers mainly"): one part number, or one maker's number, is one BOM row; two numbers are two rows. What Fusion calls the
    component counts only for a part with neither. Before, two screws with one description and two lengths became one row with one of the numbers.
  - Parts are counted by Fusion's id for each. Where several BOM rows share a description, the drawing keeps where their parts sit, and a
    balloon or a click finds the row by place. When the place does not tell, there is no balloon and Checks lists the item: never the wrong part.
  - A parts list that goes on on BOM sheets anyway is cut shorter on the first sheet (never under 50 mm) when that makes the smallest view at least
    1.5 times larger; its other rows go to the BOM sheets. The 1,007-solid machine went from 1:50 to 1:30. A list that fits on the first sheet stays whole.
  - An overall size goes on the side where its text stays inside the border, and a balloon keeps clear of the other views' balloons.
  - A note in square brackets at the end of a hardware description ("[desk]") is not part of the number: one screw stood on two rows.
  - A part whose Fusion file was deleted (34 screws in a real enclosure) stops SR Drawing before anything is read, with each such part, how many and in which
    assembly. Fusion refuses the list of all placements of such a design, and a BOM without them would be wrong. SR Export still writes the model files, but
    no BOM, and says so. The test: walk `occurrences` level by level; a placement whose `component` raises is one (`lost_parts.py`, a copy in each add-in).
  - Checks in the editor says when a balloon's line runs over the BOM table, another balloon or another balloon's line, and
    follows a drag (2026-12-25; it was only in the layout check of the generated drawing). On the
    1,007-solid machine two lines did and nothing said so. It never stops the save.
  - A component that holds parts is an assembly, whatever its name says (2026-12-25): "... ONE SCREW" was taken for a screw as a whole, got no number and the
    save stopped. The word spacer alone no longer makes a part bought: shops make those. A maker's number still does.
- Limits: a machine with 40 balloons or more on the first sheet is still crowded; the exploded sheets carry the detail (ADR-205). SR Fastener does not check for deleted parts yet (BACKLOG).
- Rejected: the size views on the first BOM sheet (handbuilt-cad rule 13c, off by default there): the shorter list gives most of the room and keeps the views together.
- Tests: `tests/test_assembly_balloons.py`, `tests/test_big_assemblies.py`, `tests/test_same_description.py`, `tests/test_lost_parts.py`, `tests/addins/srexport/test_sidecar.py`.
- Reopen if: engineers want the whole parts list on sheets of its own for a long list.

## ADR-298: Rebuild in the editor brings the drawing up to date with the open model (2026-12-24, Daniel; amends ADR-072 step 8, ADR-135's Update views, ADR-173, ADR-176, ADR-264)
- Context: after a change in Fusion the engineer had to click SR Drawing there again, with the drawing already open, then Update views. Daniel: "why would someone click Sr drawing
  if they already have the drawing open", "Would need a rebuild or regenerate button", "This gives us a way to both edit a model and it's drawing at the same time".
- Decision:
  - One button at the top of the editor, **Rebuild** (Ctrl+B). It replaces Update views. The SR Drawing button in Fusion stays as it is.
  - It asks the SR Tools add-in in the open Fusion to read the design as it stands, saved or not, with the same steps as a click. Properties, BOM and views follow in one undo step.
    Places, scales, notes, balloons, typed tolerances and typed maker's numbers stay.
  - A model that grew (seen in work Fusion 2026-12-25: two parts added, the views lay on each other, no balloon on the new parts): only where a view now lies on another view, on a
    table or over the border are the sheet's own views laid out again, smaller only when they no longer fit. An exploded view that outgrew its sheet gets the scale and place a new
    one gets. An overall size that a longer BOM covers goes to the other side. Every new BOM item gets one balloon, on the exploded view when there is one. What the engineer moved stays: a front, top or right view moved by
    hand keeps all three where they are (Checks says what lies on what), a 3D view keeps its middle, a balloon its distance from its part. A deleted balloon does not come back.
  - A balloon that was put back on its part after the model changed goes along when its view is dragged (it stayed behind).
  - Only the drawing's own design is read, known by its Fusion file, else by its open document, else by its part number in sparkCAD. A Save As copy is another design. Not open, not in
    front, a command open, or no Fusion: the editor says what to do. What the last read still had to bring in is done anyway.
  - "The drawing is always generated from the model never the other way around" (Daniel): Rebuild sends the add-in only which design it is about. The add-in writes part numbers, descriptions and
    materials into the model only as a click does, from sparkCAD or from what the engineer answers in Fusion. "Not now" in the names window is not asked again by Rebuild in that Fusion session until
    a name, number, description or material changed. A No to "parts live only inside this file" or "a solid beside other parts" holds for that design all session: every new part would bring the
    question back. A click on SR Drawing asks again, and Checks and Save to vault still say it.
  - A save in Fusion, or a newer read, makes the editor say "The model changed"; it never rebuilds by itself.
  - Save to vault stops, not warns, when the design changed since the read, when it was changed during the read, when an undo went back before the last Rebuild, when nobody can say which model the
    views came from, while a Rebuild runs, and while Fusion is open but busy. With Fusion closed, or the design closed and not known to have changed, the drawing and the model of its read go as the pair they are.
- How the change is seen: Fusion gives every component a revision id that is new after each change; all of them and what is hidden make one stamp, kept with the read. No export is needed. Another description leaves that id as it was (seen in work Fusion 2026-12-25), so every part number and description go into the stamp too.
  They are its second half, as SR Drawing read or wrote them, and are not watched during the read: Fusion loads them all again some time after the file got its new name, and the first save of every new
  assembly said "The model changed" (2026-12-25). A number Fusion filled in itself counts as none. A big assembly's are looked at in slices of a few seconds, so Save to vault never finds Fusion busy with it.
  Save to vault says whether the model changed or only a part number or a description.
  - A question in Fusion stops SR Tools too, so no answer comes. The editor then says to look in Fusion and goes on waiting; it says that
    Fusion is not open only when nobody listens (2026-12-25). One question then waits for the answer, for as long as the box is open. Asking anew every few
    seconds filled the line, Windows refused the next one, and the editor gave up after 40 seconds (seen in work Fusion 2026-12-25).
- Rejected: rebuilding by itself after a save (the drawing would change under the engineer's hands); reading the saved file from the hub (unsaved changes would be missing, and it is slow); a
  second reader for the editor (two paths for one result).
- Limits: a hole that moved farther than a quarter of its view loses its callout and is listed in Checks (ADR-135, kept). A change made and saved in a later Fusion session is not known while that design stays closed.
- Found in work Fusion (2026-12-24, 22 changes to one assembly): Undo took two presses, because the exploded views' new plan comes a moment later as an edit of its own. It now belongs to the last step
  to undo, and a plan that brings nothing makes no step. "The model changed" stayed on after some reads: SR Drawing's first read of a new part or
  sub-assembly gives it and the design a new mark (logged in work Fusion, always inside the first step), and that counted as the engineer's change. Fusion runs a step in one go, so only a change
  between two steps is the engineer's. One exception: after the names window Fusion gives the design its new file name a second later, between two steps (every new assembly opened with "The model
  changed", 2026-12-25). While SR Drawing waits for that name, the design's own mark may change; a part's mark may not.
- After a save that stopped because the model changed, Rebuild never says "Nothing changed in the model": when no view, BOM row or property differs it says that nothing this drawing shows changed.
- Tests: `tests/test_rebuild.py`, `tests/test_rebuild_fusion.py`, `tests/test_grown.py`.
- Reopen if: engineers want it to rebuild after each save, or the stamp misses a change in real use.

## ADR-293: The BOM's CSV holds text in every column but ITEM and QTY (2026-12-24, Daniel; adds to ADR-134, ADR-202)
- Context: Daniel: the CSV "has to also open in Google sheets and anything else", since most people at Spark Robotic have no Microsoft Office. It opens anywhere, but spreadsheet programs
  guess at cells: in LibreOffice a maker's number 0402 opened as 402 and 12E5 as 1200000, so someone could order the wrong part.
- Decision (Daniel): "everything needs to be just formatted as text except for the quantity and the item number", and every cell the same way, since a program makes the BOM. So PART NUMBER,
  DESCRIPTION, MFR P/N and MATERIAL / FINISH are always written as `="0402"`, which the programs show as the text 0402. ITEM and QTY are plain numbers (ITEM not in a
  layered list, below). A blank cell stays blank; over 255 letters stays plain, since Excel takes no longer quoted text. SR BOM's CSV does the same.
- sparkCAD's BOM table has to show such a cell without the marks; that change goes with its "BOM might be out of date" batch and must be on the server before a release that has this.
- Rejected: marking only the cells that look like numbers (Daniel: all the same); an Excel file instead (fewer programs open it).
- SR BOM's layered list numbers its items 1.1 to 1.10, and as a number 1.10 opens as 1.1. Daniel: all of the decimals must show. So in a layered list the whole ITEM column is text too.
- Tests: `tests/test_csv_opens_everywhere.py`; a file of tricky values opened in LibreOffice 24.2 came back as typed. Daniel opened a sample in the Google Sheets phone app: part
  numbers right, but the hidden UTF-8 mark at the start of the file printed as three odd letters before ITEM. The mark is gone from both files (it only helped Excel with letters like Ø).
- Reopen if: a program shows the marks.

## ADR-295: A size prints as it was modeled, with the decimals typed in Fusion (2026-12-24, Daniel in words; changes ADR-034, ADR-135, ADR-146, ADR-158, ADR-172, ADR-190, ADR-221, ADR-273, ADR-281, ADR-282)
- Context, the owner's words: "Everything should come from the model if it's not in the model don't draw it don't annotate it don't guess." Tolerances are on the title block; only the engineer gives a
  feature its own. The engineer types the decimals in Fusion, so the drawing has to show those.
- Decision:
  - Fusion keeps no tolerance on a sketch or hole dimension, only the text typed. The text's decimals are read with the model ("2.150 mm" has three), by SR Export's code. They are also in its `<name>.bom.json`
    as `typed_sizes`, with the fingerprint of the STEP they belong to. The decimals pick the row of the tolerance block.
  - A number with more than 6 decimals is one Fusion filled in itself (a 10 mm depth in an inch design reads "0.3937007874 in"), not a typed one: it prints as the next line says. Seen in work Fusion on 2026-12-24.
  - No typed number (a STEP file, a formula, a sum): the model's exact number, up to 3 places in mm and 4 in inches; a 64th prints 4 places, a half going up (9/32 is .2813). A size exact in the other unit keeps
    its row of the block (5.41 mm is .213, 3/16 in is 4.76).
  - Neither: 1 place in mm, 2 in inches. [Until ADR-331 these were also the fewest: a plain 10 printed 10.0 mm. Now it prints 10.]
  - More decimals than the block has rows: printed as typed, with no tolerance, and Checks says so. One size typed two ways: next item.
  - Two features of one size typed with different decimals each print their own. Fusion says where each typed size belongs: the axis of a circle, bore or counterbore, and the two ends
    of a distance. Hole callouts, depths, tables, ordinates, slots and dimensions match on that, and such holes do not share a callout. A size typed on one feature never counts for another: in work Fusion on
    2026-12-24 an extrude typed "10.00 mm" lent its decimals to every 10 mm hole depth, thread depth and countersink. A distance no typed one matches prints its exact number, as a flat pattern's does.
  - A pattern's or mirror's copies are found by Fusion's own faces for each copy, so they keep the decimals of the hole they repeat, also beside an untyped hole of that size. A slot's width counts
    as typed when the diameter of its round end was. A cut typed downward is a negative number in Fusion ("-( 10.00 mm )"); its size has no sign.
  - The move Fusion gives with a copy can't be trusted (work Fusion, 2026-12-25): a circular pattern mixes them up and leaves one out, and a
    mirror gives none. The faces of each element are right. The element that holds the typed hole is the source, and the same hole
    of every other element is its copy. Several holes repeated together are told apart by their radii, else by a move of the pattern (or the
    mirror plane) that puts all of them in place. A copy that still can't be tied to its hole gets a line in Checks when holes of that size
    were typed in different ways.
  - What the engineer typed on a bend's angle, radius, allowance or deduction goes along with the bend when the part changes and has as many bends as before. When a bend came or went and its place moved, nothing is guessed: Checks and the status line say it.
  - Left, because Fusion does not say which feature it is: a fillet, a chamfer and a bend radius. They take the decimals of the others of their kind and size, only when each
    of those was typed; if they were typed two ways, the fewer decimals print and Checks says so. A sheet's thickness from its rule has no place either and prints its exact number.
  - Angles (handbuilt-cad rule 50a): the model's exact angle up to 2 decimals (22.5, 22.25), else the nearest whole degree. A bend radius with no exact number: 3 places in inches, 2 in mm.
  - Gone: the extra decimal on a hole with its own tolerance, on its locations and on a bend's radius; the one tolerance for all holes; the tap drill from Fusion's thread table (its 5.0 is not the 5.035 modeled); the
    standard thread guessed from a cut helix. A bore deeper than its thread prints its own diameter and depth.
  - A bend's allowance and deduction are worked out here, not modeled: they keep one more place.
- Rejected: reading tolerances from Fusion's Model-Based Definition notes (BACKLOG).
- Seen in work Fusion on 2026-12-24, a made-up plate: end zeros stay ("2.150 mm", "100.00 mm", "5.0 mm") in an inch design with General Precision 3, so neither changes the text. All 17 typed sizes came with the
  right hole or distance. The sizes were set through the API; one typed by hand in the dimension box is still to be looked at.
- Tests: `tests/test_typed_sizes.py`, `tests/test_part_dimensions.py`, `tests/test_dimension_text.py`, `tests/addins/srexport/test_sidecar.py`.
- Reopen if: Fusion's typed text turns out to follow a setting of the person who opens the file.

## ADR-296: File name, part number and description are three separate properties; a blank Description stops Save to vault (2026-12-24, Daniel; adds to ADR-090, ADR-226)
- Context: Daniel: "The file name, the part number, the description, all separate properties"; "We shouldn't allow parts to have no description so those things should get flagged so that the file name is fixed in the hub", "Or the property gets fixed". A description that was only in the file name filled the parts list, so nobody saw that Fusion's Description was blank.
- Decision:
  - Every part, made or bought, whose Description property is blank stops Save to vault, like a blank part number. One line names them all by the file to open. A description in the file name does not fill the property.
  - A made part in the open design is fixed in the Rename window: the description comes from its file name, the engineer approves it.
  - SR Fastener hardware brings its own description. Hardware named by type, size and material (ADR-201) passes too: its name is the description.
  - A bought part with its own file gets a warning in Checks when the file name lacks the maker's number or says nothing about what it is: one line, five names and a count. It never stops a save and nothing is renamed. Signs a file name cannot hold ("/") do not count.
  - The file-name rules go by the linked file's own name in the hub (57 files read in 0.01 s on a real machine), not by the name the assembly still shows after a rename.
  - Words: "name" is only a file name; otherwise part number or description.
  - The title block's description is the Description property too (seen in work Fusion 2026-12-25: it came from the file name, so a changed property never reached the drawing while sparkCAD's card took it). Only while the property is blank does the file name show there.
- On that machine 6 of 57 linked files had a blank Description.
- Rejected: filling the property from the file name without asking (a wrong file name would become the description).
- Tests: `tests/test_descriptions.py`, `tests/test_rebuild.py`.
- Reopen if: a real assembly cannot be saved because of parts Spark cannot edit.

## ADR-297: The part number tells the BOM's parts apart, not the name (2026-12-24, Daniel; adds to ADR-134)
- Context: when a model changes, the drawing's rows were matched by name first. Another part that took over a name also took over the maker's number an engineer had typed for the old one.
- Decision (Daniel): "that different part that shares the name should have a different part number anyway", and "you cannot just look at names because every fastener has the same name you have to look at
  just part numbers mainly". So the number is compared first: the same number is the same row, also after a rename; another number is another part: the old row goes with its typed number and balloon,
  the new one is added, and both are in the list to check. A bought part's number is its maker's number in Fusion. A number typed on the drawing is never compared. The name counts only where a part has no number.
- Still the same part: a row that had no number (blank, a Fusion time stamp, TBD), one whose number Fusion lost, and an old number of ours that the vault replaces with its own.
- Dropped by Daniel as no issue: a renamed part with no number, and a part taken out and put back.
- Daniel, the same day: a model's file name, part number and description are "all separate properties". Text on screen says part number and description; "name" only for a file name. "We shouldn't allow parts to have
  no description so those things should get flagged so that the file name is fixed in the hub": DESCRIPTION takes only the Description property and a blank one shows as missing. Not built yet: BACKLOG, with the one BOM maker.
- Tests: `tests/test_same_name_other_part.py`; `tests/test_bom_locked.py` had one motor change its maker's number and keep the typed one, which was this fault.
- Reopen if: engineers often correct a part's number in Fusion and miss its balloon.

## ADR-299: A picked screw gives its thread's size, and the washer goes in first (2026-12-24, Claude Code; on Daniel's word of 2026-12-24; adds to ADR-312)
- Context: a placed screw hides its hole, so a washer or nut added later is picked on the screw's head, and its size came from the head's width. Daniel: "that should be something that's noted
  on the tool so that people can put parts down in the correct order".
- Decision:
  - Before anything is picked the dialog says: washer under the head before the screw, or both together with Stack nuts/washers; a nut on the far side can go on afterwards.
  - An SR Fastener screw picked instead of a hole places nothing. A washer or nut takes its size from that screw's thread, and the dialog says what to do next.
  - A picked SR washer or nut gives its own thread size, not its width, and the next part goes on top of it as before.
  - Placed screws are never moved.
- Rejected for now: putting the nut on the far side of the picked screw by itself. It would need the screw's own hole found again, and picking the far end of the hole works.
- Tests: `tests/addins/srfastener/test_dialog_holes.py`; live: `dev/srfastener/fusion_hole_smoke.py`.
- Reopen if: engineers miss placing the nut from a picked screw.

## ADR-300: A press-in part takes the closest PEM size (2026-12-24, Claude Code; on Daniel's word of 2026-12-24; adds to ADR-312)
- Context: a size was picked only when the hole was inside the maker's tolerance, so a hole 0.1 mm off got none. Daniel: the tool "is just using the closest correct dimension", and the hole's size is
  the engineer's.
- Decision:
  - The size whose PEM hole is closest to the picked hole is set. Warnings says how far off the hole is when it is outside the maker's tolerance. Nothing is blocked.
  - Two sizes equally close (M2.5 and M3 clinch nuts share one hole; before, M2.5 was picked without a word), or a hole more than 10% from every size: none is picked, and the Hole line says why.
- Tests: `tests/addins/srfastener/test_press.py`, `test_dialog_holes.py`.
- Reopen if: Daniel wants one of two sizes that share a hole picked by itself.

## ADR-312: SR Fastener reads the whole hole, wherever it is picked (2026-12-24, Claude Code; on Daniel's word of 2026-12-24; adds to ADR-138)
- Context: only the picked edge was read. The outer edge of a countersink or counterbore gave a size from the head recess. The inner edge of a countersink or chamfer could put the screw in
  upside down and miss the thread. Daniel: "the SR fastener tool just has to work regardless of where you pick on the hole".
- Decision:
  - Any edge, wall or counterbore floor of a hole gives the same size and the same seat. The walls on the picked spot's axis are followed through the part: bores, countersinks, chamfers,
    fillets, floors and the flanks of a modeled thread. Among faces, only those of holes light up under the mouse.
  - Size: the thread, else the narrowest diameter. A cone that widens less than 1.5 times is a chamfer, not a countersink. A pattern or mirror copy takes the thread of the tapped bore of
    exactly its size (as ADR-172). A part of the hole over 4 times wider than the bore is a pocket the hole starts in.
  - Head side: the picked end of a through hole; the open end of a blind one; on the bore's wall the end with the recess, else the nearer end. Flip direction turns the part round in
    place, as before.
  - Seat: a flat head in the countersink; other heads, nuts and washers on the counterbore's floor when they fit, else on the face; a set screw at the start of the thread. The joint
    holds the round edge the part sits on.
  - Far side: the far nuts and washers go behind the last part the hole goes through, not between two plates (seen in work Fusion on 2026-12-24). A part counts when it lies against the one
    before with a round hole on the same axis. A blind last part gives the "no far side" note. A counterbore on that side takes the nut on its floor when it fits.
  - Three or more different diameters with no thread, or two threads: no size is picked and the dialog says why.
  - A size the engineer chose is never changed by a pick, until Match size to first hole is ticked again.
  - A head that does not suit the hole gets a line under Warnings and is placed anyway. Head type and length stay the engineer's.
  - Stacks land as before: `tests/addins/srfastener/test_stacks_unchanged.py` was recorded with the old code.
- Rejected: telling the engineer to pick only the inside edge (Daniel: the inside is often the thread, and people pick various edges).
- Tests: `tests/addins/srfastener/test_hole_pick.py`, `test_dialog_holes.py`; live: `dev/srfastener/fusion_hole_smoke.py`.
- Reopen if: a real hole is read wrong, or Fusion makes a modeled thread's faces another way.

## ADR-313: Sheet metal and weldment lines say only what the model or the engineer says (2026-12-24; follows handbuilt-cad's template rules 75, 76, 78, 79, 83, 85, 89, 91, 94, 96, 103 of that day; changes ADR-158, ADR-161, ADR-239)
- Context: the rule of ADR-301. MATERIAL named a standard, a finish and a stock tolerance the model never gave; a radius Fusion did not give came from a table; every weldment named a weld process and a quality.
- Decision:
  - MATERIAL prints the model's own words with the gauge and the stock thickness. A standard only when the words, or the engineer's pick, name the grade. A stock tolerance only when every table of that metal agrees:
    plain Steel prints its gauge and the model's own thickness with no tolerance, and Checks says why; 2xxx and 7xxx aluminum print none. No finish, temper, type or coating weight is added.
  - An inside radius nobody read prints INSIDE RADIUS NOT READ FROM THE MODEL in the note, NOT READ in the bend table, and a dash for the allowance and deduction. The radius of the design's sheet metal rule is not a bend's radius, so it no longer stands in.
  - K is the one of the design's sheet metal rule in Fusion and prints alone. With none, the usual one of the metal prints as ASSUMED, NOT FROM THE MODEL; copper has no usual one, so a dash prints.
  - The grain arrow is drawn only when the engineer picks a direction (Sheet tab, Sheet metal). Before, the program picked one from the bends.
  - The weld process and weld quality are two boxes on the Sheet tab, empty at first; each prints only when filled. The weld symbol key names no process, and the weld table prints a dash.
  - Gone: SHOP MAY USE ITS OWN BEND DEDUCTION, EACH ITEM HAS ITS OWN PIECE DRAWING, and the note about parts bolted on after welding.
- Rejected: keeping the old values as suggestions; asking a new question for each. The engineer can type over any note and size.
- Tests: `tests/test_sheet_metal.py`, `tests/test_weldment.py`.
- Reopen if: handbuilt-cad changes these rules.

## ADR-314: A part can be made in several steps, each saved on its own (2026-12-24, Daniel in words; changes ADR-166, ADR-221)
- Context, the owner's words: "The how is this part made selector doesn't allow for parts that are more than one type." And: separate tolerances would mean separate drawings, but "I would only fall back to this
  if there's no way to fit both tolerance blocks into one."
- Decision:
  - The question has tick boxes and a box for any other step. They print in the order ticked, in one PROCESS note. **Pick steps…** beside the note opens it again.
  - Each step is saved on its own with the note, so a second tolerance column can be added later. Typed words are read into steps; words that name no process stay with the step before ("MJF, PA12").
  - The tolerance block stays as it is: one set of rows, the looser value on each row. A cut from plate over .13 in thick keeps its looser rows when a second step such as milling is ticked (2026-12-25: the
    thickness was dropped, so a 10 mm plate cut and milled printed 0.3 where the cut alone prints 0.8). A cut tube still counts as no plate.
  - The question can open before the model's shape is read. The suggestion gets its star once it is, unless the engineer has already ticked or typed something (2026-12-25).
  - A sheet metal part, whose cut and bends are answered elsewhere, can now add a step such as milling. It is not asked.
- Rejected for now: a column per process and a drawing per process. handbuilt-cad decides both first (the template changes there first).
- Tests: `tests/test_part_guess_and_browse.py`, `tests/test_cut_only_block.py`, `tests/test_process_blocks.py`.
- Reopen if: handbuilt-cad's layout for two sets of tolerances is in.

## ADR-315: A part drawing says nothing about what goes into a hole (2026-12-24, Daniel in words; replaces ADR-266's press-in parts and ADR-270; changes ADR-272, ADR-274)
- Context, the owner's words: "in a part a hole is just a hole and you don't know what's going into it. A part doesn't have other fasteners. At the same time a hole can accept a bolt a screw a pin or a pem.
  That's not up for you to decide the only thing that you can do is to mention the features properly as they are model".
- Decision:
  - Gone from part drawings: the press-in part list on the Sheet tab, its tag and the maker's hole tolerance in the callouts, the CLINCH HARDWARE table and note, and the checks against the maker's limits.
    A part picked in an older drawing no longer prints.
  - Stays: the hole as modeled (diameter, THRU or depth, counterbore, countersink, slot, thread from Fusion), what the engineer types on it, and the sheet metal limits for a hole near an edge or a bend.
  - Fastener and press-in part numbers stay where the parts are: SR Fastener, and an assembly's parts list, BOM and balloons.
  - A slanted bend line placed by both ends (ADR-266) stays.
- Rejected: keeping the list as something the engineer may pick. The part is not in the model.
- Tests: `tests/test_hole_use.py`.
- Reopen if: the owner asks for it.

## ADR-301: SR Drawing shows what is in the model and assumes nothing (2026-12-24, Daniel in words; changes ADR-166, ADR-221; the wording rule is his of the same day)
- Context, the owner's words: "Everything should come from the model if it's not in the model don't draw it don't annotate it don't guess." and "Always keep an eye out for these assumptions." On words:
  "let's not call it name we should refer to it as description. The only time name should be mentioned [...] is when talking about a file name".
- Decision:
  - The standing rule: SR Drawing shows what is in the model. It never assumes a tolerance, a size, a hole's use or anything else the engineer decides. What isn't in the model isn't drawn, or the engineer types it.
  - The process stays a suggestion in the picker, marked as one (E8a), but nothing prints until the engineer presses Use these. Until then the tolerance block has no rows: it prints
    TOLERANCES: NOT SET, PROCESS NOT PICKED, on a PDF too. Checks says so, and Save to vault stops. The general rows would be a tolerance nobody chose.
    This is about a part. An assembly is made by no one process, so it keeps handbuilt-cad's general block (DRAWING-RULES 58, ADR-208). A process written in the part's description counts as chosen: the engineer wrote it.
  - SR Export's hole callout for a tapped hole gives the size the hole is modeled at, not the thread table's drill. The table's drill stays in the data file under its own field, with its source.
  - Words on screen: a part has a part number and a description; "name" only for a file name. Code names and saved data keep theirs.
- Rejected: dropping the suggestion (the owner chose it, E8a); treating a process in the file name or the material as chosen.
- Tests: `tests/test_part_guess_and_browse.py`, `tests/addins/srexport/test_sidecar.py`.
- Reopen if: the owner asks for it. handbuilt-cad's own rules of the same day are copied by ADR-313.

## ADR-302: Sizes go only where the feature is parallel to the screen, and drawing practice is looked up first (2026-12-24, Daniel; follows handbuilt-cad e80420183fc2, rules 49 and 110; changes ADR-135, adds to ADR-206, ADR-263)
- Context: Daniel: "Dimensions are only ever placed on normal to screen views. Never 3D or angled views." Smart dimension still put a length along a model axis, a diameter or a hole callout on an
  isometric, trimetric or exploded view.
- Decision:
  - No size, hole callout or hole table goes on a view that looks along no model axis, or on a detail of one, by the program or by hand. The editor says which kind of view to use. A section
    is no such view, whichever way it is cut: it looks straight at its own cut.
  - An older drawing keeps such a size, with a line in Checks. Its text can still be moved.
  - handbuilt-cad also refuses notes, note leaders and note flags there on a part or weldment. The program puts none there. One the engineer puts there by hand stays, with a line in Checks:
    handbuilt-cad has nobody placing notes by hand. Balloons on assembly 3D views stay.
  - Checks lists an angle whose sides run into its view, because the view then shows another angle than the model has. It asks the model's own edges and faces; a face seen on its edge shows
    its own slope and is fine.
  - How a drawing shows, sizes or notes something is looked up online before it is built, with the links in the PR.
- Read for this: https://web.mae.ufl.edu/designlab/Lab%20Assignments/EML2322L%20Dimensioning%20Rules.pdf (rule 6: a size goes where the feature shows its true shape).
- Not yet: an automatic callout on a rim that no view looks straight into (ADR-285) goes with the auxiliary view (rule 21c), the next pieces from the same handbuilt-cad change.
- Tests: `tests/test_no_sizes_on_3d_views.py`.
- Reopen if: handbuilt-cad's rule 49 says something else about notes an engineer places by hand.

## ADR-303: Open from vault opens the drawing, the Fusion model, or both; view only unless it is checked out first (2026-12-24, Daniel; changes ADR-112, ADR-202; adds to ADR-219, ADR-220, ADR-298)
- Context: Open from vault refused every item that was not checked out to the engineer, so nobody could just look, and it opened the drawing only. Daniel: "Open from Vault should
  allow you to open the fusion model, the drawing, or both. However unless the file is under change and then checked out it should not allow you to save any changes to that Vault
  item it should just be open as a read-only item. If you do make any changes while viewing the model or drawing it should just block it from being saved to the vault. Engineers
  should have to start change and then check out before opening from the vault in order to actually save any changes to it".
- Decision (the how is ours):
  - The same window asks what to open: drawing, Fusion model, or both. No new button. SR Drawing clicked with no model open, or on one that is view only, opens that window.
    So does an empty design never saved (2026-12-25): Fusion shows one whenever no model is open. One with a sketch, a mesh or a placed part in it still says there is nothing to draw yet.
  - When Fusion shows a box of its own while the model opens, the window says to look there and goes on waiting, as Rebuild does (ADR-298). The model opens once the box is answered.
  - Change open and checked out to the engineer: the saved work opens to be changed, as before. Anything else opens view only: the released rev, or the saved work not released yet
    when both exist and the engineer picks it. A yellow bar says which rev, who has it, and what to do.
  - View only means changes stay on screen. The drawing: Save to vault and Rebuild are refused, Save as keeps a copy. The mark is part of the drawing, so its copies are refused too.
    The model: every save over the file is stopped, the prompt on closing too; Save As makes a file of the engineer's own. The status bar and the strip say it.
  - The files brought down only to look at go when the editor closes.
  - A released rev opened to look at does not print DRAFT, NOT RELEASED, on screen or in Export PDF, and shows sparkCAD's rev and approval date (2026-12-25, seen in work Fusion). The mark is back with the first change and on every
    copy (changes ADR-139 for this case). Saved work that is not released keeps the mark.
  - A check-out made afterwards does not lift it: it is opened from the vault again. A model opened from Fusion's own panel keeps ADR-219 (check out, then save).
  - The model is the engineers' own Fusion file, at the version the vault's copy was read from. Each save now notes that version. An item saved before opens at the newest version,
    and the window says so. It also says when Fusion's newest version is newer than the vault's.
  - An older version of a vault model is never saved over the newer one, whoever has it checked out, and a drawing read from an older version does not go to the vault.
  - The vault hands the files and the record over in a call that checks nothing out (IAP step 0297). A sparkCAD without it: refused as before.
  - Read-only users still get nothing in the editor (ADR-132).
- Rejected: opening the vault's own F3D (one of an assembly with linked parts cannot be opened again); lifting view only when the item is checked out later (what is on screen may be
  an older rev); closing the engineer's other windows of the same file.
- Tests: `tests/test_view_only.py`.
- Reopen if: engineers need to compare two revs side by side, or Fusion will not open an older version by script.

## ADR-304: A bent part's holes are on the flat pattern sheet only, and every bent size is on the formed views (2026-12-24, Daniel; follows handbuilt-cad e80420183fc2, rules 80 and 81; replaces the held ADR-287, changes ADR-158, ADR-160, ADR-285)
- Context: Daniel's rule: a bent part's holes and features are sized on the flat pattern only. A bent part had its holes sized twice, on the Dimensions sheet and on the flat pattern sheet, and the far end of an angled
  flange had no size at all.
- Decision:
  - Holes are cut before bending, so the FLAT PATTERN sheet sizes and places them. The callout there has all the hole needs: thread, counterbore, countersink (`FAR SIDE` from the side shown) and
    the engineer's own tolerance and words. A tapped hole gives the size to cut first. Slots, cutouts and corner radii of the blank are there too.
  - The formed views show the holes with no callout and no place. They give what bending makes: how far each flange reaches, where it stands, and the bend radius. The view that looks along the bend
    comes first. Which sizes an angled flange needs: ADR-320.
  - Smart dimension refuses a callout or diameter on such a hole in a formed view. A length by hand to one stays, with a line in Checks. Checks also lists a bent size nothing gives.
  - Each hole is found on the blank by its place. When that is not possible (Fusion's flat pattern is of another shape, or looks alike from both sides) and it matters, the flat callout says
    `SEE SHEET 1`, the formed view keeps its callout, and Checks says why.
  - A bent part with no flat pattern sheet keeps its callouts on the formed views, and gets them back if a new model cannot be laid flat. A part with no bend has no second set of sizes.
  - An older drawing changes when its model is laid flat again (Update views). The engineer's own tolerance and words move to the flat callout.
  - Note 1 on both sheets says where the holes are sized.
- Read for this: https://fiveflute.com/guide/mastering-drawings-top-tips-for-creating-better-sheet-metal-part-drawings gives a flat pattern for reference only, with the formed part fully sized. The owner's rule wins.
- Rejected: holes on both sheets (two places to change, and two that can differ).
- Tests: `tests/test_formed_views.py`, `tests/test_flat_hole_callouts.py`, `tests/test_unfold.py`.
- Reopen if: a hole has to be drilled after bending, so its place must be held on the formed part.

## ADR-305: A hole in an angled face is sized in a view square to that face (2026-12-24, Daniel; follows handbuilt-cad rules 21c, 49; replaces the callouts of ADR-285 and the held ADR-286)
- Context: Daniel: "Dimensions are only ever placed on normal to screen views. Never 3D or angled views"; "There's no such thing as slanted holes": a hole goes square into its face, and it is the face that is
  angled. ADR-285 put the callout on the rim as a standard view shows it, at an angle.
- Decision, on the Dimensions sheets, by itself:
  - Each angled face with holes gets an auxiliary view, `VIEW A`: projected square off that face in the standard view that shows it edge-on, lined up with it, turned with it and at its scale. Only the face is
    drawn. It has the callouts and the hole places, read along the face from its bottom-left corner. Letters skip the ones sections and details have, and I, O, Q.
  - The standard view gets the viewing arrow A close to the face, the angle of the face, and the place of the end of the face. These replace nothing the engineer placed.
  - No room lined up: the view moves on the sheet. No room at all: a sheet of its own with a copy of the standard view. A hole too small to read at that scale: a bigger scale, printed under `VIEW A`.
  - More than three directions with the same callout (holes all round a ring) share one view, and its callout counts them all.
  - A hole that is not square to its face, or goes into a round one, gets a view straight into the hole: its size, no place, and no depth, counterbore or countersink, whose numbers differ round the rim. Checks lists those.
  - Update views moves each view to its face where it is now, counts again and draws the new angle. A view whose holes are gone goes; one the engineer deletes stays deleted, and Checks lists its holes.
  - The dimension tool refuses the size of a round edge that a view shows at an angle and says where to give it. Checks lists one from an older drawing.
  - A bent part with a flat pattern gets none: its holes are on the flat pattern (ADR-304).
- An angle's text stands clear of its arc; a drawing keeps its older angles as they were.
- A hole that no view can show gets a section along it: ADR-309.
- Read for this: handbuilt-cad's `drawing/auxview.py` and its tests; written again for this engine (ADR-009).
- Tests: `tests/test_angled_faces.py`, `tests/test_tapped_and_hidden.py`.
- Reopen if: handbuilt-cad changes rule 21c.

## ADR-306: DATE in the title block is the approval date, and nothing goes out blank (2026-12-24, Daniel; replaces the drawn date of ADR-121, ADR-209 and ADR-289; adds to ADR-126)
- Context: DATE printed the day the drawing was made, so sparkCAD had no place for the approval date. A drawing whose REV was filled but whose rev log was empty could be released with no Rev A row.
- Decision (Daniel): "We can't have any blank title block cells for initials or dates. The person that approves it there's initials have to appear in that block and that's the date that gets stamped. There
  is no date for drawn by we don't need it. Also the revlog should already have that date anyway every time a new revision or an initial is done."
  - DATE prints the approval date only. The vault's PDF goes out with REV, APPROVED BY and DATE blank, and sparkCAD stamps them at approval. New rev blanks the last approval. An older file's drawn date is
    kept in the file and never printed.
  - The stamp map also gives the DATE box, and the DRAWN BY box so sparkCAD can see that it is filled. An older map has neither; sparkCAD asks for a new save then.
  - Save to vault always starts the Rev A row when the rev log has none, signs DRAWN BY with who saves when it is blank, and stops when it does not know the initials.
  - Save to vault first asks sparkCAD for approvals, so a drawing-only release (A.01) keeps Rev A's own date in its row.
  - So does everything else that shows or goes by the open rev: opening a drawing, a click on SR Drawing, a sign-in, Rebuild and New rev. A released rev never says "(draft)" nor has a Remove button
    (seen in work Fusion 2026-12-25: Checks advised to remove a rev that was just released). The approval is no step to undo and nothing to save.
- Rejected: a second box for the drawn date (Daniel: not needed).
- Order: sparkCAD must stamp DATE before drawings from this version are approved for real; its change goes in the vault's own repo.
- Tests: `tests/test_new_rev_after_approval.py`, `tests/test_first_rev.py`, `tests/test_title_block_signoff.py`, `tests/test_stamp_map.py`, `tests/test_drawing_job.py`.
- Reopen if: an approved PDF shows an empty box.

## ADR-307: A maker's number typed on the drawing goes in the hand-over record too (2026-12-24, Claude Code; adds to ADR-134, ADR-232)
- Context: an engineer may type a maker's number over Fusion's in the BOM. The drawing and the BOM file had the typed one, the record had Fusion's, so sparkCAD's purchased list could show the approver another
  number than the BOM.
- Decision: the bought child and the purchased list carry the typed number, with Fusion's beside it, so Reset to linked puts it back, also on a drawing opened from the vault. The BOM file stays what
  sparkCAD's BOM table reads. A Spark part number is refused in MFR P/N, since sparkCAD would take the bought part for that vault part.
- A part with no number in Fusion still stops the save (ADR-226).
- Tests: `tests/test_typed_maker_number.py`.
- Reopen if: the list and the BOM show different numbers.

## ADR-308: Slots and cut-outs of a sheet metal part are called out and placed on the flat pattern as one thing each (2026-12-24, handbuilt-cad rule 81a, its PR 238; adds to ADR-304, changes ADR-158)
- Context: on the flat pattern sheet a slot was placed by the middles of both round ends beside its overall length, which says its length twice. A rectangle had four edge locations and no callout.
- Decision:
  - (A rectangle is now its four sides and one radius: ADR-324.) Slot: `2X SLOT 6.0 X 20.0 OVERALL THRU`. Rectangle: `CUTOUT 12.0 WIDE X 30.0 HIGH THRU`, wide across the sheet, with `R2.0 CORNERS` for four equal rounded corners. Both are placed by their
    centre, with a centre mark there. A turned one gets a second line with its angle to horizontal.
  - Any other shape: ordinates to its corners (a rounded one as if sharp) and arc centres, and one radius callout for each size, counted over the sheet. No word says what a cut-out is for.
  - A side that is no arc and no straight line cannot be sized: `CUTOUT THRU, CURVED SIDE PER 3D MODEL`, how far it reaches, and a line in Checks.
  - A leader ends on the edge of the slot or cut-out. Note 1 says that cut-outs are sized here and how they are placed.
  - A tolerance or words the engineer typed on a slot of a formed view move to the flat pattern.
  - A bent part gets no Dimensions sheet for its bend radii alone: its notes and bend table give them.
- An older drawing keeps its look until its next change.
- Read for this: handbuilt-cad's own sources in its PR 238; its code was read and written again for this engine (ADR-009).
- Tests: `tests/test_flat_cutouts.py`, `tests/test_formed_views.py`.
- Reopen if: a shop asks for a slot by its centre-to-centre length.

## ADR-309: Each hole is called out once, where its open end shows; a section for one that no view can show (2026-12-24, Daniel; follows handbuilt-cad rule 21d; adds to ADR-244, 280, 288)
- Context: Daniel: "You never put more than one leader on a hole. And you never call out a hole that isn't visible in the view". The bottom, back and left views were there (ADR-244). Two equal blind holes drilled
  toward each other still got two callouts and a view from behind, and a hole inside a closed box got none.
- Decision:
  - Two equal blind holes on one line get one callout that ends in `BOTH SIDES`, on a line of its own when the callout has more than one. The count is the holes seen in that view. The other hole gets no callout and
    no view from behind of its own. When the model makes them differ, each has its own again; when it makes them equal, the callout from behind goes, unless the engineer changed it.
  - The same counterbore or countersink on both faces of a through hole is said once with `BOTH SIDES`. A step on the far face only keeps `FAR SIDE`.
  - Fault found: counterbores of one diameter on both faces were read as a single one as deep as the part. Each is read by itself now.
  - A size typed or dimensioned on a hole that has its callout in that view is a second leader: Checks lists it.
  - A hole that no view from the six sides, and no view square to its face, shows whole gets a sheet with a section along it: the view that is cut, the section lined up with it, and the callout at the hole's wall. Equal
    holes that face the same way share one, with their count. The section is an ordinary one, so it can be moved and dimensioned.
  - Update views cuts where the hole is now and prints its new size. The section goes when the hole is gone or can be seen. One the engineer deletes stays deleted, and Checks lists its holes.
  - The section gives the size, not the place. Checks asks for the place until a dimension stands on that section.
  - A hole along no front, right or top plane gets no section; Checks lists it, as before.
- Thread words (handbuilt-cad rule 21a): nothing changes here. A thread and its class, such as `6H`, print only as the model's own thread has them; SR Drawing adds no class.
- Read for this: handbuilt-cad's `drawing/auxview.py`, `drawing/part.py` and `tests/test_hole_visible.py`; written again for this engine (ADR-009).
- Tests: `tests/test_facing_holes.py`, `tests/test_cut_along_holes.py`, `tests/test_hole_steps.py`.
- Reopen if: handbuilt-cad changes rule 21d, or a shop asks for the place of such a hole by itself.

## ADR-310: One of our numbers on two parts stops Save to vault (2026-12-24, Claude Code; found by the BOM test of the Rebuild button; continues ADR-210, ADR-292)
- Context: Fusion copies the Part Number along with Save As. A cover made from a bracket kept PRT-0002, and because one number is one BOM row (ADR-292), the BOM
  said "BRACKET, SIDE, 3" and the cover was gone. Nobody was told.
- Decision:
  - One number stays one row. When one of our numbers is on two Fusion files, Save to vault stops and Checks says the same: the number, how many parts, the
    description of each and what to do (open the copy and click SR Drawing there: it gets its own number, ADR-203).
  - The same bought part or screw may sit in two files with one maker's number, and that is fine. Checks has a line only when their descriptions differ; it never stops.
  - Two components from one file are one part (an older version of it deeper in the tree, two configurations).
  - A part is Fusion's component id plus the file it comes from, in SR Drawing and in SR Export. A Save As copy keeps every
    component id of the file it came from, so the id alone made two files one part: on a real machine three uprights showed one
    id, and two of them were missing from the drawing's list. What lives in the design's own file keeps the plain id, so a first
    save changes nothing. Asking Fusion for the file takes about 0.01 s for 57 linked parts.
- Limits: a part that lives inside the design has no file, so it counts as its own part; Save to vault stops for such parts anyway (ADR-213).
- Tests: `tests/test_one_number_two_parts.py`, `tests/test_same_id_two_files.py`.
- Reopen if: a good assembly is stopped.

## ADR-311: A shop file is made from the model in the same save; nothing sliced or nested goes to the vault (2026-12-24, Daniel; replaces the shop file parts of ADR-056, ADR-060, ADR-086, ADR-087, ADR-116, ADR-166, ADR-261; follows ADR-127, ADR-151)
- Context: engineers attached cut and print files by hand, any kind, also after the save, so nothing proved a file was of this model. Daniel: "A shop file is generated from the model
  at the same time. It has to be. We won't save sliced files or nested files in the vault because those can change every run. We can't control files that change per batch".
- Decision:
  - Fusion writes the part's shop file in the same read as the STEP and the F3D: the DXF of a sheet metal flat pattern, the DXF of a plate cut square through, or the unsliced 3MF of a
    printed part. Our engine still writes no DXF (ADR-127).
  - The process note picks which one, once the engineer has filled it in or accepted the suggestion. Save to vault shows "Made with this save" or "Not needed"; the engineer can always change it. "Coming later" and "Add file" are gone.
  - A part that is bent, cut or printed never goes without its file silently: the window says so in red, and so it does when the process note is empty.
  - A needed file that is missing stops the save with the reason and what to do, and Checks names it before that. A file changed after Fusion wrote it, or one from another model than the STEP, stops it too.
  - Rebuild says when a shop file is new or gone, also when the shape stayed the same (seen in work Fusion 2026-12-25).
  - A plate with a countersink, a pocket or an engraving has no single outline. The engineer draws a sketch named "Cut file" in the model and Fusion writes that one. It goes before
    every other source, also a flat pattern. A sketch that lost its link to the model is refused.
  - A plate's outline is always the side seen from the top, the front or the right. DXF and 3MF are in the design's own units, and say so.
  - Making the files leaves the design as it was: sketches, timeline and saved state. A plate needs a sketch for it, and Fusion's DXF export of a flat pattern also marks a just saved design as
    changed. So the add-in runs its own one command (ADR-072) by itself for them, as it does for the sign-in; that run says it failed, and Fusion drops all it did. No second command, no
    window and no message; the engineer's own click works as before.
    Tried in work Fusion 2026-12-25 on a flat part (`dev/shop_mark_trial.py`) and on a bent one: a transaction taken back and a cancelled preview leave the mark; the failed command doesn't, with the
    very same DXF. It waits while the engineer is in another command, 20 s at most; then the save stops with the reason and a Rebuild makes the files.
  - G-code, sliced 3MF, nests, laser jobs and NC programs stay at the machine (ADR-151).
  - The vault keeps a shop file as long as the shape stays the same, but goes by the exact STEP file for the rev letter: a part swapped for another number of the same shape changes what is
    built, not what is cut. SR Drawing sends the released STEP again when shape and names are the same (ADR-191), so a drawing-only change keeps its letter.
  - An apostrophe in a comment of a STEP file no longer hides the geometry behind it from the fingerprint. sparkCAD reads it the same way.
  - The hand-over record keeps its words (`attached`, `none`), so today's sparkCAD reads it.
- Rejected: attaching by hand with a check (a DXF does not say which model it came from); guessing an outline for a plate with a pocket (it would leave something out); a window to
  pick a sketch (a name does it without a new button, ADR-072); keeping the sketch and then running Undo (it could take back the
  engineer's own step); a hidden command of its own (ADR-072 allows one); a throwaway design (a second window that shows for a moment).
- Tests: `tests/test_shop_files.py`, `tests/test_same_model_keeps_letter.py`.
- Reopen if: a machine needs another file Fusion can write from the model.

## ADR-322: An SR tool never writes to a record that another file uses (2026-12-24, Claude Code; found linking copies of large assemblies; continues ADR-210, ADR-310)
- Context: Fusion's cloud keeps a component's part number and description in a record. A file made with Save As, or copied in the hub, uses the
  record of the file it came from until it has a part number of its own. Tried on made-up files in work Fusion: a description written on the copy
  changed the first file too, at once, with that file closed and no new version of it. A number that another file already has does the same:
  Fusion takes it with no error and ties the two files together. Real case: four different RTR V2 parts typed "PRT-TBD (vault)" and so share one long mixed description.
- Decision:
  - Before SR Drawing or SR BOM writes a part number, description or material, it asks Fusion's cloud whose record the component uses.
  - A component that shares its record takes its new number first, through Autodesk's own call for that. This gives it a record of its own, and only then is the rest written.
  - Right after a component got a record of its own, Fusion still writes to the old one. So the rest is written in a later step of the job, at least 3 s on. SR BOM's message names each part and cell that is left, why, and that it has to be typed again in a minute; a number that was written is not named.
  - A new number that another file in the hub has is not written on a file with a record of its own either. It is no clash when a part of the same file has that number already, or when the part had it before it was split off. The text names the file that has it.
  - A number just taken from the vault that a file in the hub has already is passed over, and the next one is taken (60 at most in one click). The live vault starts at 0001 while 76 test numbers are still in the hub.
  - The same placeholder ("PRT-TBD") on two or more files is named in the drawing checks: it is a number to Fusion, so their parts-list rows can show one part's description for all of them.
  - A file in Fusion's trash keeps its number, and Fusion drops a write of it without an error. The text says that the file may be in the trash.
  - With no new number to give, a number that is in use, or no answer from the cloud, nothing is written. The text names the file that would have changed too.
  - A number that another file has is not kept in the design's own note either (ADR-210), or two files would both call it theirs. When only the cloud's answer is missing, the note keeps the number as before.
  - The part that has one of our numbers can still be changed after someone copied it: the number is its own, and the copy gets another one. The same goes for a part that was split off an assembly, once the file notes the number as its own.
  - In a copy, a part that got a number there (typed in SR BOM, for example) keeps it: the part notes the file and the number. Every other
    number in a copy still counts as the first model's. A part whose number is new is read again before the rest is written (both seen live 2026-12-25).
  - A press of SR Drawing that is answered Not now, or made without a sign-in, writes a number that stands in the part's name. That write has the same check.
  - SR Fastener writes only to a part that it has just made, and SR Export writes nothing to a design, so they have no check.
- Limits: a design that was never saved has no record, so a number typed in SR BOM there is not checked. A number or description that an engineer changes by hand in Fusion is not seen. The stop for one number on two parts (ADR-310) catches a copy that kept its number.
- Rejected: Fusion's own "Remove from shared part number" by script, which can act on the first file instead of the copy.
- Tests: `tests/test_own_record.py`.
- Reopen if: Autodesk gives every copied file a record of its own.

## ADR-325: A part number this vault never gave out counts as none (2026-12-24, Claude Code; the coordinator's pick; continues ADR-207, ADR-210, ADR-322)
- Context: test designs keep the numbers of the test vault, in Fusion, in the design's own note and in the file name. The live vault
  starts its own count and would refuse to save them, and SR Drawing took any number that looks like ours as a real one.
- Decision:
  - At an SR Drawing click the vault is asked which of the design's numbers it ever gave out, saved or not (IAP step 0312). A number it never gave out
    counts as none: a part in this file gets a new one, and its Fusion number, the design's note and the file name follow. The drawing checks say so.
  - Only a clear answer counts. With no connection, no sign-in, an odd answer or a vault without the call, no number is taken or
    written and the drawing checks say why. A real part must never get a second number.
  - A linked part is not renumbered here: it is named, and Save to vault stops until it is numbered in its own design.
  - A part that goes by such a number and also carries a real one (its Fusion number and its file name differ) stops the numbering:
    the engineer says which is right.
  - A number asked for the design itself is reserved for its Fusion file; one for a part inside the file is not, as that part gets a file of its own later.
  - Every save sends the id of the file the drawing was made from. A linked part is numbered and saved from its own file, so its id is that file's
    and never the assembly's, also while the assembly is open beside it.
  - "This file takes its place" is noted with the file it was said about, and that file goes along with the save. That Yes is good for
    one save. As long as the vault has another file than the open one, every SR Drawing click asks again: after a roll back it is an older file.
  - The first save of a design can still be on its way to Fusion's cloud: SR Drawing waits up to 45 s for its id, and Save to vault stops without it.
- Needs vault step 0312: on a vault without it every click on a numbered design takes no number. The test server has it since 2026-12-25; the live one gets it before the add-in is used there.
- Rejected: taking every number that was not saved yet as free, because a colleague may have just been given it.
- Tests: `tests/test_number_from_another_vault.py`, `tests/test_vault_lock.py`.
- Reopen if: a second live vault is set up.

## ADR-316: A part with a solid of its own that also holds parts stops Save to vault (2026-12-24, Daniel in words; continues ADR-213, ADR-214)
- Context: Daniel, on the welded frame of a real machine: "Parts of each tube leg and member need own part files". A leg there had a
  solid of its own and a second leg inside it. That is neither a part nor an assembly: a list of parts loses its own solid, a
  list of the top level loses the one inside.
- Decision:
  - Save to vault stops on it and names the part and what it holds: the design itself, a part inside its file, and a part in a
    linked file (which is put right in that file).
  - At an SR Drawing click one Yes/No question names such parts in this file. Yes puts the solid in a new component beside the
    parts, at the same place (`BRepBody.createComponent`); then the design is read again from the start, so the new part gets
    its description, number and file the way every part does (ADR-169, ADR-214). No changes nothing.
  - Several solids in one part stay together as one part (ADR-172): what they are is the engineer's call. An Assembly design refuses to take a solid into an empty component, so
    the design is set to Hybrid while they move and back to Assembly after it. When Fusion refuses even so, the empty component goes again and the engineer is told.
- Not counted: surface bodies, SR Fastener hardware, the pieces of a bought part, a component with nothing in it.
- Tried in work Fusion 2026-12-25: the solid keeps its place and becomes a file, with and without history; how its inside part goes with history is in ADR-214. Several solids with and without history: by a script, the click itself not yet.
- Tests: `tests/test_own_solid_and_parts.py`.
- Reopen if: a good assembly is stopped.

## ADR-317: One place decides what a BOM row is, and SR BOM reads by it (2026-12-24, Daniel in words; changes ADR-138 for SR BOM; adds to ADR-088, ADR-292, ADR-310)
- Context: Daniel: "There's no reason for Sr drawing to make its own if srbom was already working." On a real machine the two lists
  differed: SR BOM joined files made with Save As, lost a leg that held another leg, and showed Fusion's date numbers. On its welded
  frame: "Inspect the body of each of those legs so you can tell if they're identical if they're identical that means it's the same part".
- Decision:
  - `SRDrawing/srdp_lifecycle/bom_list.py` makes the rows from the model. SR BOM loads it, and SR Drawing's reader, from the SRDrawing
    folder beside it: no second copy of the rules. SR BOM keeps its button, its window, its three levels and its default.
  - A part is its id plus its file (ADR-310). One number is one row; a part without a number is never joined with another. A bought part
    of many pieces is one row. A solid beside parts counts too. Only a component with nothing in it and no number is left out.
  - A maker's number shows in a new MFR P/N column, as on the drawing. Fusion's own date number shows as NO PART NUMBER, an empty
    Description property as NO DESCRIPTION: the file name never fills it. A screw named by type and size keeps that name (ADR-201).
  - Checks lines, never a change by itself: one number on parts that differ, a solid beside parts, and equal solids of one material under
    different numbers. Equal means turned or moved. A mirror copy is another part. Up to 0.2 mm off still gets the line, and the line
    says how far (that frame's legs: every slot lines up, two inside roundings are 0.12 mm apart).
  - A part whose Fusion file was deleted stops SR BOM with the names (ADR-292). SR BOM writes only the cells that were changed.
  - With the SRDrawing folder missing or damaged SR BOM shows one plain message and makes no list: never half of one.
- A drawing's list goes by files too (Daniel 2026-12-24, question A7: "One row for every sub-assembly"; "The frame is a single element. Welded frame should be it's own subassembly"):
  - A sub-assembly that is its own file is one row and one balloon; its parts, bought ones bolted on inside it included, are on its own drawing. A sub-assembly that lives only inside the
    file still lists its parts (Save to vault asks to make it a file, ADR-213). `bom_list.one_row` decides, `generate_sheet.component_rows` applies it with the places its balloons need.
  - Its material is blank, unless it has a solid of its own or holds just one part. A part that sits loose and in a sub-assembly is two rows' business: a balloon or a click finds the row by place (ADR-292).
  - The first exploded view keeps such a sub-assembly in one piece. In a weldment's cut list it has a stock size only when it holds one cut piece.
  - In one piece means its own screws too, also when it is the only sub-assembly in the machine or sits inside another one's view (sparkCAD's groups need two side by side). The page is
    told which solids belong to each placed one (`explode_panel.whole`, from the STEP's assembly tree) and `drawing.ts` gives them all the steps of the largest. "Exploded, every part" is
    offered beside it. sparkCAD's own files in the planner copy stay as they are. The view an older drawing got by itself keeps every part apart until its list is changed, and
    goes to one piece in that same step, unless the engineer changed its steps. Clicked before the page has planned again (2 seconds on a small machine), the view follows when the
    plan comes, still in that step. A view that does not fit the list is put right each time the model is planned, so also by the next Rebuild (found in work Fusion 2026-12-25).
  - A drawing from before keeps listing every part, also when its model changes. After a Rebuild a window shows the new list, the rows that go and maker's numbers typed on them; nothing
    changes before "Use the new list", which is one step to undo. A balloon on a part inside a sub-assembly becomes the sub-assembly's; a part that also sits loose gets one on its own piece.
- Rejected: a copy of the rule files in SRBom (eight files that must stay equal); SR Drawing loading SRBom (the engine release has no SRBom).
- Not tried in Fusion yet: SR BOM's window with this reader, and the time the solid comparison takes on a big machine.
- Tests: `tests/test_bom_list.py`, `tests/test_sub_assembly_rows.py`, `tests/addins/srbom/test_reads_with_sr_drawing.py`.
- Reopen if: two lists of one design differ again.

## ADR-318: A changed material, BOM part number or quantity takes a new rev letter, and sparkCAD says which (2026-12-24, Daniel's rule in ADR-153; changes ADR-191)
- Context: ADR-153 lists what is never a clerical rev: "bom part number, qty, material, or finish changes". SR Drawing looked only at the shape (ADR-191), so New rev was refused for another material on the
  same shape, and the change went out as a decimal. After a roll back from B to A, New rev offered B again, while sparkCAD wants C.
- Decision:
  - sparkCAD decides, in one read-only question (`scad_addin_next_rev`), so the two sides cannot drift apart. SR Drawing sends the record a save would send now and takes the answer: the letter this change is, and what changed.
  - It asks when New rev is opened, after a Rebuild, when the Save to vault window opens and in the save itself. New rev gives sparkCAD's letter, also when that skips one.
  - Checks says "The material changed since Rev A, so this is Rev B; click New rev". A save without the letter stops (ADR-319).
    A letter that is not needed, or not the one sparkCAD wants, stops the save and says to remove it.
  - The record says more: every child has `mfr` (a maker's number typed beside the part's own number), and a made part always has `material`, blank when nobody chose one.
- A sparkCAD that does not know the question, or does not answer, changes nothing: ADR-191 as it was.
- The finish of a made part is a note on the drawing, not a box and not in the vault's record (Daniel 2026-12-24, answer to N8: "Finish as a note in the drawing"). A changed finish note takes a letter (ADR-319).
- Rejected: a Finish box in the title block or a finish field in the record (Daniel, N8).
- Tests: `tests/test_rev_letter_rule.py`, `tests/test_same_model_keeps_letter.py`.
- Reopen if: engineers get a letter for a change they call clerical.

## ADR-319: The model and its drawing never have different rev letters, and nothing from the model can be changed on the drawing (2026-12-24, Daniel; extends ADR-153, ADR-298, ADR-318; changes ADR-137, ADR-158, ADR-161, ADR-191, ADR-313)
- Context: Daniel: "It needs to be impossible for a drawing and model Rev to differ (except for clerical Rev, decimal). Therefore, it needs to be impossible to make any change to a design physically in form, fit, or function by
  editing the drawing. The drawing may not control any physical attributes of the model. Everything that comes from the model must be driven only by the model. And a drawing must be updated any time a model is revised, no
  exceptions, unless the model is not changed physically in any way." Twelve ways round it were found, for example typed limits that kept the old size after the part grew, and a changed thread that went out as A.01.
- Decision:
  - **From the model only.** Limits are kept as a distance from the model's size. No size, thread or depth in the words round a size. Material is set in Fusion only, sheet metal too: ADR-313's list to pick it from is gone. The weld process and quality stay typed (ADR-313). A reworded note of ours gives no other
    number. What an older file has typed over the model goes. The commands behind the page and the chat take no facts about the model.
  - **The drawing file.** It is sealed: when something other than SR Drawing changed it, Checks says so until a Rebuild has written everything from the model again. Another part's drawing file is not taken, and a drawing whose title block has another number, description or material than the model is not saved to the vault. Rebuild names each of the three that changed.
  - **What stays typed** is the engineer's: a tolerance, a fit, a note, the finish, the process, a weld symbol. After release, changing one takes the next full letter on the model and the drawing. A decimal is for layout and spelling only.
  - **SR Drawing finds the change itself.** It compares the drawing with the released one from sparkCAD, with the threads, the flat pattern and the "Cut file" sketch Fusion reads (the STEP file has none of them). The save record says why (`letter_reason`). Where only words
    changed, the engineer is asked what they mean, for exactly these words; "only spelling" keeps the letter, and the approver gets the old and the new words. No released drawing to compare with counts as physical.
  - **A save without the needed letter stops**, and so does one with a letter nothing asks for.
  - Every PDF says in its document info which STEP file it was made from, so no older PDF passes for the drawing of a newer model.
  - Outside threads are read from Fusion and go in the record. No view shows them, so Checks asks for a note until the drawing gives the thread.
- The list of every way tried, with its test: `docs/engine/one-rev-test-list.md`. sparkCAD refuses the same things by itself, whoever sends them.
- Rejected: a warning instead of a stop (Daniel: "impossible"); asking the engineer to pick the reason (a compare can't forget); the question "Did the finish change?" (it missed a changed tolerance).
- Limits: what words mean, only the engineer knows; the approver is the second pair of eyes. Any color or name changed in the model counts as physical, since it can't be told apart safely.
- Tests: `tests/test_model_rule.py`, `tests/test_drawing_diff.py`, `tests/test_rev_letter_rule.py`, `tests/test_same_model_keeps_letter.py`, `tests/test_one_rev_list.py`.
- Reopen if: engineers get a letter for something that is only layout, or find a way that is not on the list.
## ADR-320: An angled flange gets the sizes that fix its length and place, and none twice (2026-12-24, handbuilt-cad 6b5f17554d2a, rule 80, its PR 242; changes ADR-304)
- Context: ADR-304 gave the end of every angled flange its place along both axes. On a plain bracket the overall sizes and the bend angle already give one of them, so the drawing said a size twice.
  An angled web between two bends had no size at all when nothing else fixed it.
- Decision:
  - Each size is one equation in what is open: where each angled flat stands, and how far each free end reaches. A size is added only while something is open.
  - The free end of a flange comes first, since it is a real corner. A flat that bends on at both ends is placed by the outside of a bend, or by the sharp corner its outside faces would make. Thin lines
    run on to that corner and the size is named `CORNER`. A bend past 135 degrees has no such corner on the drawing.
  - A size that has to be multiplied by more than 10 to give the length does not fix it, such as the height of a flange 4 degrees off level.
  - Checks lists a size that is missing and can add it. A size the engineer typed or dimensioned by hand counts as given.
- The sharp corner and the limit of 10 are Claude's picks in handbuilt-cad, not Daniel's.
- The equations are read from the model once, with the flat pattern. A bend on a line that is along no X, Y or Z is checked for its height only.
- Read for this: handbuilt-cad's `drawing/angled.py` and its tests, written again for this engine (ADR-009).
  https://www.javelin-tech.com/blog/?p=57275 sizes a bend under 90 degrees to the sharp corner and one over 90 to the outside of its arc.
  https://www.thefabricator.com/thefabricator/article/bending/press-brake-bending-basics-proper-measurement-of-formed-parts calls the corner of an acute bend hard to measure exactly.
- Tests: `tests/test_angled_flats.py` (30 strips bent at random: every length fixed, no size too many; the six examples of handbuilt-cad with the same numbers).
- Reopen if: a shop measures an angled web another way.

## ADR-323: Two extension lines may cross; an overall size over another dimension line is listed (2026-12-24, handbuilt-cad 3c03243dd410, rule 62, its PR 243; adds to ADR-218, ADR-221, ADR-252)
- Context: handbuilt-cad stopped warning when only two extension lines cross. SR Drawing never warned about that, since it counted the lines of the view alone. For the same reason it did not list an
  overall size whose extension line runs over another dimension's line.
- Decision:
  - No warning when two extension lines cross.
  - Checks lists an overall size whose extension lines cross lines of its view or another dimension's line, on both sides of the view. For the other side it looks from that side's own edges.
  - The side of an overall size: the fewest drawn lines crossed, then the fewest extension lines crossed, then the shortest run beside the part. A tie stays below or left.
- Sizes that are placed stay where they are; only a new drawing picks its sides this way.
- Read for this: https://web.mae.ufl.edu/designlab/Lab%20Assignments/EML2322L%20Dimensioning%20Rules.pdf ("Extension lines may cross each other") and
  https://www.mcgill.ca/engineeringdesign/node/639 (they should not cross dimension lines), both as cited by handbuilt-cad.
- Tests: `tests/test_dimension_style.py`.
- Reopen if: Checks lists a crossing nobody minds.

## ADR-324: Every location line runs to its feature; a rectangle cut-out is its four sides and one radius (2026-12-24, handbuilt-cad de57dc1c2150, rules 62a, 81a, 84, 98, its PR 244; changes ADR-158, ADR-160, ADR-308)
- Context: location lines started at the edge of the view, so nobody could see which feature they were for. A rectangle cut-out had a note with its width and height. Daniel (in handbuilt-cad's decisions): "Why do
  all of these dimension lines go nowhere how am I supposed to tell what they are dimensioning? And why is the cutout using a regular note when it should show dimension lines for all four sides and one radius
  dimension for the corners".
- Decision:
  - A location line starts at the centre mark of its hole, or 1 mm off the edge it gives, and runs out to its number. Features at one place share one line from the farthest one. On the part views, the flat
    pattern and a view square to an angled face.
  - A line stops 0.8 mm on either side of other words. Words first look for a place clear of the lines.
  - On the flat pattern a number goes above or to the right when its line there runs over much less of the part.
  - A rectangle cut-out: its four sides from 0,0 and one radius callout for its corners. This replaces ADR-308's `CUTOUT W WIDE X H HIGH` and its centre. A slot keeps its one callout and its centre.
  - A notch or relief is given once, by its sides from 0,0 (rule 84). Each sheet's SCALE box is for its own views (rule 98). Both were so already; tests now hold them.
- Every size still comes from the model (ADR-318, ADR-319); a line only shows where it belongs.
- An older drawing keeps its lines until its next issue (`lines_to_features`, `cuts`).
- Not copied:
  - handbuilt-cad bends a leader back over its own feature. Ours are straight, so the words move or the line stops at them.
  - Its warning for a dated rev log row nobody approved (rule 57, e1df248dab78). Here a row's date is no input: New Rev writes a draft date, the vault's PDF leaves it blank, and only the approval fills it
    (ADR-148, ADR-306). The warning would show on every open rev and ask for nothing.
- Read for this: https://web.mae.ufl.edu/designlab/Lab%20Assignments/EML2322L%20Dimensioning%20Rules.pdf, https://www.mcgill.ca/engineeringdesign/node/639 and
  https://www.javelin-tech.com/blog/2017/11/solidworks-extension-lines/, as cited by handbuilt-cad.
- Tests: `tests/test_ordinate_lines.py`, `tests/test_flat_cutouts.py`, `tests/test_unfold.py`.
- Reopen if: the lines over a crowded part make it harder to read, or a rev log date can be typed by hand.

## ADR-326: The engineer can add zeros to any one size, and only zeros (2026-12-24, Daniel in words; handbuilt-cad 5cf09db34bc2, rules 50a point 4 and 50c, its PR 246; changes ADR-135, ADR-146, ADR-295)
- Context, the owner's words: "An engineer can choose any dimension to add additional decimals to in the drawing to give it a tighter tolerance based on the block tolerance", and "you can't add numbers
  that aren't there so they could only add zeros".
- Decision:
  - Any size takes zeros in the editor, in Decimals beside its tolerance: a placed dimension, an overall size, a location, a hole callout's numbers, a table cell, a slot, a radius, a chamfer, an angle. 20.0 prints
    20.00 and falls in the next row of the tolerance block; the part does not change. A callout with more than one number: the engineer picks which.
  - The number is always the model's. Fewer decimals than the model has are refused, with the model's size in the message. A size with no exact number shows its own next decimal, never a false zero:
    143.04698 prints 143.0, then 143.05, then 143.047. At most 5 decimals, as fine as a length is kept.
  - An angle's zeros change no tolerance. A thread's name, a bend's allowance and its deduction take none.
  - The engineer's own tolerance and words still print. More decimals than the block has rows: no tolerance from the block, and Checks says so, as before.
  - Kept as `decimals`, or `places` {part: decimals}, beside the tolerance of that size (`ownsize.py`). They stay when the model changes. A program or an agent adds them only when the engineer asks.
  - A place on a flat pattern that depends on a bend is worked out from the K factor, not modeled: it prints 1 place in mm, 2 in inches, even when the math lands on a round number (`bendplaces.py`). Flat patterns
    from Fusion too (coordinator, 2026-12-24). A size with no bend between its two ends keeps the model's number.
  - After release a zero more or less is a tighter or looser tolerance, so it needs a new full letter (ADR-318, ADR-319).
- Changed with it, because a drawing could round the model's number: a dimension once set to fewer decimals prints the model's own again; an overall size nobody typed prints 2.125, not 2.13, and 143.0, not
  143.05; a depth in an inch drawing prints .1875, not .19.
- An older flat pattern keeps its numbers until its next issue (`bend_places`).
- Not yet: the lengths in a weldment's cut list, which take no tolerance here either (BACKLOG).
- Answered by ADR-331: a plain 10 prints 10. Waits for the owner in handbuilt-cad: whether a size with more decimals than the block has rows keeps no tolerance (`draftcheck._decimals`).
- Read for this: https://www.thefabricator.com/thefabricator/article/cadcamsoftware/drafting-a-default-tolerancing-standard-for-cad-drawings, as cited by handbuilt-cad.
- Tests: `tests/test_added_zeros.py`, `tests/test_bend_places.py`.
- Reopen if: either of those two is answered.

## ADR-327: A bend's inside radius prints once, in the note (2026-12-25, coordinator; handbuilt-cad rule 78; changes ADR-304)
- Context: a look in work Fusion at a bent part: the formed view had `2X R2.0 INSIDE` and `2X R4.0 OUTSIDE` beside a note that gives the inside radius already. The outside one is only the inside one plus the
  thickness, so the same size was there three times.
- Decision: the bend note gives the inside radius when every bend has the same one, and the formed views then have no radius callout for a bend. Bends with different radii each have their own `R INSIDE`
  callout, beside the bend table. The outside radius never prints.
- A radius the engineer typed a tolerance, words or zeros on keeps its callout, so nothing typed is lost.
- An older drawing keeps its callouts until its dimensions are made again.
- Tests: `tests/test_bend_radius_once.py`.
- Reopen if: handbuilt-cad changes rule 78.

## ADR-328: A view square to an angled face stays whole and readable after a change (2026-12-25, coordinator; handbuilt-cad rules 13a, 21c, 49; adds to ADR-305)
- Context, a look in work Fusion at VIEW A after the model changed:
  - Two countersinks were moved until they cut the top edge of the face. The view fell apart: pieces of outline, a callout pointing at nothing, and Checks said the countersink differs round its rim.
  - The face went from 35 to 25 degrees. The view turned with it, and the callout `2X ⌀6.6 THRU` landed on `HOLE 45.0`. Checks said nothing.
  - The words VIEW A stood right above the end view and read as that view's name.
- Decision:
  - A countersink or counterbore that cuts the edge of its face is still read as one, by its round edge square to the hole. The face's outline runs on as it was before the cut, its corner too, and the view shows
    the mouth whole where it reaches past that edge. Every size is still the model's.
  - When the view follows its changed face, a callout that now lies on a text, a line or the face goes to the nearest clear place. The others stay where the engineer or the program put them.
  - Checks judges turned words too: `HOLE 45.0` beside a turned view counts like any other text (rule 13a). Before, only level and upright words were looked at.
  - A new view keeps 12 mm free under its name, unless the sheet has no room for that.
  - Found in the next look (2026-12-25, after release 2):
    - A hole whose middle is on the edge of its face, or just past it, still goes into that face. At 30 degrees rounding put it outside: a new drawing had a scrap of the outline, no hole places, no angle and nothing in Checks.
    - An edge drawn up to 0.03 mm off level counts as level. At 30 and at 33 degrees the angle had nothing to be measured from and was left off, on a new drawing too.
    - After a change the name of the view goes below its hole places again.
    - Checks says when the angle of such a face, or the places of its holes, are nowhere on the drawing.
- A view already on a drawing does not move for the free paper; its callouts are looked at when its face or its holes change.
- Tests: `tests/test_angled_face_changes.py`.
- Reopen if: a hole that reaches past its face should be drawn cut off at the edge.

## ADR-329: On the flat pattern, leaders keep off bend lines and each bend has its own radius (2026-12-25, coordinator; handbuilt-cad rules 78, 81, 83; adds to ADR-304, ADR-327)
- Context, a look in work Fusion at bent parts: hole leaders crossed bend line B2, and a slot's leader ran through `BLANK 222.8 X 100.0`. A part with two bend radii had both in the note, and its bend table said
  `SEE MODEL` with no allowances, because Fusion gives the part's radii but not which bend has which.
- Decision:
  - A leader over a bend line or over words counts four times as bad as one over an edge of the blank. The words may stand outside the blank, and up to three holes of one size are tried for the leader.
  - Which bend has which radius is read from the bent model, unfolded by our own engine, when its blank is the same as Fusion's. The bend table then gives each bend's `INSIDE R`, allowance and deduction, and the
    note says `INSIDE RADII PER BEND TABLE.` The `R INSIDE` callouts on the formed views stay (rule 78).
  - When the two blanks differ, nobody can tell, so the table keeps `SEE MODEL` and Checks says so. Nothing is assumed (ADR-301).
- An older drawing keeps its leaders until its next issue (`cut_words`).
- Tests: `tests/test_flat_leaders.py`, `tests/test_bend_radius_once.py`.
- Reopen if: a crowded blank leaves no place clear of its bend lines often.

## ADR-330: A saved drawing keeps its words when SR Tools is updated (2026-12-25, go-live thread; a condition for go-live)
- Context: a bent part saved with release 1 printed another material line and other notes in the next version, just by opening it. What a sheet prints was made again at every opening, also for a released
  drawing somebody only looks at. An update must never change a drawing by itself.
- Decision:
  - The drawing file also holds what it printed when it was saved: the material, the tolerance block, the automatic notes, every size, hole callout and view caption, the tables, a weldment's cut list and
    welds, and what a flat pattern or a view's automatic sizes draw.
  - At opening, each is put beside what this version makes of the same data. Where they differ the saved words print. They go once this version makes something else than it did at opening, so once the
    engineer changes that very thing. Nothing else on the sheet changes with it.
  - Rebuild and Update views take the new words everywhere, as one step to undo. Rebuild says so when the model did not change.
  - A table, a flat pattern's marks and one view's automatic sizes are each kept as one: a change in it takes the new words for all of it.
  - The same version also prints the same again. The file rounds its numbers, and .113 could come back as .112.
- Not kept: the sheet's frame and the title block's layout and labels, because the approval date and initials are stamped where this version's title block has them. The model lines were kept already.
- A drawing saved before this has no words to go back to and opens as it did.
- Rejected: a version number in the file with old code kept for each version; storing the finished sheet, which the engineer could not edit.
- Tests: `tests/test_saved_words.py`, `tests/test_rebuild.py`.
- Reopen if: a change in the title block's layout must not reach a released drawing that is opened to look at.

## ADR-331: A size prints with the decimals the model shows, and no zero is added (2026-12-25, coordinator, from the owner's words in handbuilt-cad's project; its rules 50a and 50c, template 5e15b5ad1dd0, PR 251; changes ADR-158, ADR-281, ADR-282, ADR-295, ADR-326)
- Context, the owner's words there: "the number of decimals used on that feature in the model determines which row from the default tolerance block applies to it", and "Your job isn't to guess or assume". Until now
  the drawing filled a plain 10 up to 10.0 mm or 10.00 in, and so picked a tolerance row nobody had asked for.
- Decision:
  - A plain 10 prints 10, and half an inch .5. The first of these that applies gives the decimals: the ones the engineer typed in Fusion, end zeros too; the model's exact number with no zero added, up to 3 places
    in mm and 4 in inches. The engineer can add zeros in the editor, and only zeros (ADR-326).
  - No exact number (from an angle, a formula or a bend): 1 place in mm, 2 in inches, as before. So do the places on a flat pattern that depend on a bend. A bend's allowance and deduction keep one more. A size
    that is exact only in the other unit keeps its row of the block and never prints fewer than those places: 5 mm is .20 in.
  - A size whose decimals have no row in the tolerance block, such as a whole number on an inch sheet, prints as it is and has no tolerance from the block. Checks lists it.
  - Checks also lists the sizes nobody typed, in one line, so the engineer can add zeros where a size needs a closer row.
- A drawing saved before this keeps its printed words until Rebuild, Update views or a change of that size (ADR-330). Checks judges such a size by what it prints.
- With it: two bend places at one spot, one exact and one not, are still one line (1 and 1.00 are the same number); and a new view keeps off the line `THE 3D MODEL DEFINES EVERY SIZE NOT SHOWN.`
- Not here: the decimals Fusion shows on screen (its General Precision) are a setting of the person, not of the file, so SR Drawing never reads them.
- A size finer than the last row (.1875) prints as it is and gets no tolerance from the block; the engineer types one on it when needed (the owner's answer in handbuilt-cad, 2026-12-25). The block's starting rows: ADR-333.
- Tests: `tests/test_plain_sizes.py`, `tests/test_typed_sizes.py`, `tests/test_added_zeros.py`, `tests/test_part_dimensions.py`.
- Reopen if: Fusion's API gives the decimals shown on one dimension.

## ADR-332: The SCALE box prints the scale of its sheet, never words (2026-12-25, coordinator, from the owner's words in handbuilt-cad's project; its rule 44a, PR 250; adds to ADR-201, ADR-205, ADR-209)
- Context, the owner's words there on "scale as shown": "It should not be permitted", and "It must show the scale used by that sheet. Any views that differ from the sheet scale setting must have the view scale
  on the view label". Here the editor only offered ratios already. But a sheet with no scale printed a dash, the engine took words such as AS SHOWN, and exploded views were each as large as fitted, so the box of
  such a sheet showed the first sheet's scale, which no view on it had.
- Decision:
  - Every sheet's SCALE box prints a ratio: the sheet's own scale; else its first view's when every view on it has its own; else sheet 1's; else 1:1. Words, NTS and the like are refused when set.
  - Any view at another scale prints `SCALE n:n` under it. No view says that it is not to scale.
  - Two exploded views on one sheet stay as large as each fits (ADR-205): the box prints the first one's scale, and the other prints its own. Kept difference: handbuilt-cad gives the install steps on one sheet one
    scale (its own pick). Those show one machine step by step. Here two views on a sheet are two different subassemblies; tried at one scale, the smaller one shrank to a third and its balloons ran together.
  - A sheet with one view only: that view's scale is the sheet's, for an exploded view and a flat pattern too. Before, only for a front, top or side view (ADR-209).
  - A sheet with tables only follows sheet 1's scale, also when that changes later (handbuilt-cad's pick).
  - Checks says which view got another scale with the last Rebuild, from what to what, until the engineer gives it another scale or closes the editor.
- A drawing saved before this keeps what its box printed until Rebuild, Update views or a change of that scale (ADR-330). The box of a sheet with two exploded views then goes from sheet 1's scale to the first view's.
- Tests: `tests/test_sheet_scale.py`, `tests/test_first_explode.py`, `tests/test_view_labels_tolerances.py`.
- Reopen if: engineers want one scale for all exploded views of a sheet, or SR Drawing gets install step sheets.

## ADR-333: The tolerance block starts with CAD program numbers on machined metal and assemblies (2026-12-25, coordinator, from the owner's answer in handbuilt-cad's project; its rules 43, 58 and 77, template 2ad4a1c7a2c1, PR 252; changes ADR-222)
- Context: the owner there: "Research what block tolerance settings fusion allows, and Solidworks and other CAD software to get a good sample size. That's what our tolerance block defaults should start with by default",
  and on where they go: "CAD numbers, metal and general". handbuilt-cad read the programs' help pages: Onshape ships .XX ±.01, .XXX ±.005 and ±1°; Creo's ANSI default is ±1 in the last place; SOLIDWORKS ships its rows
  blank and Fusion has no such table.
- Decision:
  - Milled, turned and sawn metal, assemblies and parts with no process named: `.X ±.1`, `.XX ±.01`, `.XXX ±.005`, angles ±1°; in mm `X ±2`, `X.X ±0.3`, `X.XX ±0.13`. Only the finest row changed (it was ±.008 and ±0.20).
    These numbers are shop practice, not a standard's.
  - Every other process keeps its looser rows from its standard (ADR-222). A note naming several takes the loosest of each row, so a part both laser cut and machined keeps `.XXX ±.008`. Machined plastic and wood keep theirs.
  - The rows the engineer typed on a drawing stay as typed.
- A drawing saved before this keeps its printed block until Rebuild or Update views (ADR-330).
- Tests: `tests/test_process_blocks.py`, `tests/test_details_tables_tiers.py`, `tests/test_cut_only_block.py`.
- Reopen if: handbuilt-cad changes a value; it changes there first.

## ADR-336: Nothing is drawn over a table (2026-12-25, coordinator; handbuilt-cad's rule 13a, template fdb725f308ed, PR 253; adds to ADR-289, ADR-292)
- Context: another project's sheet had views over the last row of a BOM, and handbuilt-cad's check said nothing. Tried here with a view over the parts list: Checks named it only when a line went through
  the table's words, and said nothing when it went through an empty cell.
- Decision:
  - A BOM, cut list, hole, bend or weld table is solid, empty cells too. A view, line, word or arrowhead of another item on it is named in Checks and stops Save to vault, as on the title block (ADR-289).
    It goes by the printed lines and letters, so the empty corner of a view over a table is no hit, nor is a line along the table's edge (0.3 mm).
  - A balloon's line over the BOM table was a line in Checks only (ADR-292). It is named by this check now, once.
- Nothing SR Drawing places by itself was on a table in any drawing of the tests, so no placement changed.
- Tests: `tests/test_sheet_checks.py`.
- Reopen if: a good drawing is stopped.
