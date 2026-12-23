# sr-drawing-pack merge report

Dec 14, 2026. Moved here from its own page on Dec 15, 2026.

## Bottom line

Keep sr-drawing-pack and keep building on it: it is the only drawing engine we have, and it is good. Do not copy its code into the IAP repo. Instead, split the work by where each piece has to run.

- **The Fusion add-in stays its own repo.** It must run inside Fusion on each engineer PC, in Python. The IAP is a web app (TypeScript) on a server. Putting the add-in in the IAP would make every engineer PC clone the whole private IAP repo.
- **The drawing engine stays one copy, in sr-drawing-pack, and also runs on the IAP server.** The server installs a pinned release of it, the same way it already installs the view-copy worker. That gives sparkCAD its "server drawing job" (ADR-094) with no second engine.
- **The drawing editor stays a desktop app.** It already opens in its own window and uses the PC's processor and graphics card; check-out and check-in link it to the vault, and the server runs the same engine only for jobs nobody sits at. Decided as **S3**.
- **sr-drawing-pack's own 3D viewer and GLB maker are retired.** sparkCAD's viewer already does more.
- **Five places do one job twice or disagree** (explode planner, GLB maker, 3D viewer, server drawing plan, EasyPDM's role). Each needs one winner (section "Duplicates and conflicts").
- **The biggest gap on Dec 8 was Save to vault going nowhere. It was closed the same day: the add-in now calls one sparkCAD endpoint (IAP PR 211, sr-drawing-pack PR 97)**.

Why keep it: it is tested and fast. 481 automated tests run on every PR. It made the whole FH-200 package in 13.5 to 20 s, where Fusion's own drawing took 89 to 105 s just to open. The large AOI assembly (1,087 solids) takes 25 s with a warm cache on the work PC.

## Where it stands (Dec 14)

Last updated Dec 14, 2026 from live GitHub pull requests. Every recommendation in this report is done except the fingerprint test and the repo transfer; the sections below it are the Dec 8 analysis, kept as written.

- [x] Add-in stays its own repo. SR Export, SR BOM and SR Fastener also joined it as one SR Tools package with one install; their old repos are archived (ADR-138, PRs 147 and 149).
- [x] One engine, pinned on the server: v0.1.0 then v0.2.0 installed on staging (IAP PRs 226 and 232). No server job calls it yet.
- [x] Editor stays a desktop app, linked to the vault by Save to vault and Open from vault (ADR-107, ADR-112; staging passed Dec 8 and Dec 9).
- [x] Old 3D viewer and GLB maker retired after sparkCAD's viewer got multi-select, explode selected, Move and Hide hardware (PR 98, IAP PR 212).
- [x] All five duplicates settled: the IAP planner is the one explode planner (ADR-108); one GLB maker; one viewer; the server runs SR Drawing's engine (IAP backlog corrected, IAP PR 210); EasyPDM is a parts bin (ADR-102, V-022).
- [x] Part numbers come from the vault counter; the add-in sends part type and F3D with every save (ADR-109, ADR-110).
- [x] Release mark: the vault stamps REV, APPROVED BY and date into the title block (V4a, ADR-126, IAP PR 230) instead of a server re-export; FH-200 walk-through passed on staging Dec 14.
- [x] DXF: the engine writes no DXF; the shop DXF is Fusion's own export (ADR-127). sparkCAD shows real DXFs (IAP PR 221).
- [x] Exploded views on the sheet and the 3D explode window are built (ADR-123, ADR-129). Install-step sheets still wait on saving explode edits to sparkCAD.
- [x] Crossing balloon leaders fixed in the first-draft layout (ADR-121); stray lines removed (ADR-119).
- [ ] Fingerprint check: export one unchanged model twice and compare hashes. Not run yet.
- [ ] New Rev, rev markers, per-sheet notes and snapping leaders (ADR-098 to ADR-100): not built.
- [ ] Move the repo to the Spark-Robotic organization (S5): waits for the release gate.

## Where each piece runs

*The Dec 8 "where each piece runs" diagram is replaced by the up-to-date system diagram on the Overview tab.*

The add-in is the only piece that must sit on the engineer's PC. Everything after Save to vault runs on the IAP server and is seen in the browser, so the engine is installed there once instead of on every PC.

## What sr-drawing-pack holds today

About 27,000 lines of Python and web code, 481 tests, and 100 recorded decisions (ADRs). Main at 977e07d, last code change 2026-12-07.

| Part | Where in the repo | What it does | State |
| --- | --- | --- | --- |
| SR Drawing button (Fusion add-in) | `SRDrawing/SRDrawing.py`, `drawing_job.py`, `fusion_read.py`, `lifecycle_fusion.py` | One button: part numbers, drawing checks, hidden STEP + BOM export, then starts the sheet build and opens the editor (ADR-072) | Works on the work PC; dialogs not clicked live yet |
| Exact-line engine (XQ) | `SRDrawing/vieweng/xq.py` (2,300 lines) | Real STEP edges; a depth picture decides what is hidden. Per-view display style, tangent style, quality | Tested on FH-200, AOI, RTR V2; golden test |
| Sheet engine | `SRDrawing/sheet2d/` (23 files) | Sheets, title block, BOM, balloons, notes, flags, dims, hole callouts, rev table, PDF and DXF writers, fonts | About 60 fixed edit commands (`commands.py`) |
| Install-order finder | `SRDrawing/vieweng/asmplan.py` | Finds the order parts go together, for exploded install sheets (ADR-085, ADR-091) | Built; sheets from it not wired yet (STATE next step) |
| Drawing editor | `SRDrawing/drawing_editor/` | Local web page + small Python server: sheets, drag views, projected views, scales, BOM tables, undo, Save, PDF/DXF export, Save to vault | Works; few click tools (balloon move, BOM move/split/merge); dims, notes, flags are engine commands only |
| Drawing file | `sheet2d/drawingfile.py`, `.srdrawing` | One editable file with views, 2D lines, links and the STEP fingerprint (ADR-059) | Works |
| Vault hooks | `SRDrawing/srdp_lifecycle/` | Part-number rules, checks, package + hand-over record, `vault_client.py` | Client points at EasyPDM paths that no longer exist |
| Own Python setup | `SRDrawing/runtime_python.py` | Sets up a private Python with OCP and VTK per Windows user on first click (ADR-092) | Works; first click takes a few minutes |
| 3D viewer + GLB maker | `viewer/index.html`, `vieweng/glb.py` | Stand-alone three.js viewer (ADR-066, ADR-067) | Superseded in practice by sparkCAD's viewer |
| Tests and checks | `tests/` (59 files), `tools/check.py`, CI on Ubuntu + Windows | Engine, editor, lifecycle, golden lines, secrets and path scan | Green on main |
| Records | `docs/` SPEC, DECISIONS, RESEARCH, RENDER-LOG; `archives/`, `research/` | Rules, evidence, test scripts | Kept |

**Speed (from RESEARCH and the project render log).** FH-200 (12 solids): whole package 13.5 s warm, about 20 s cold. AOI (1,087 solids, 88 MB STEP): 25 s warm and 96 s cold on the work PC GPU. On a cloud box with no GPU: AOI 45 to 60 s warm, 117 s cold. The GPU only speeds the view step by about 20%, so a server with no graphics card can run it inside the 120 s limit (ADR-051).

**Known defects still open.** Hose clamp band prints as a black patch (Fusion's PDF does too, ADR-095). The FH-200 O-ring draws every seam. Some balloon leaders cross. New Rev, rev markers, per-sheet notes and leaders that snap to any edge are decided (ADR-098 to ADR-100) but not built.

## Recommendation for each component

Two parts are retired, three jobs move to the IAP (the editor, the Save to vault endpoint, the part-number counter), and the rest stay in sr-drawing-pack. Effort is a rough guess in agent work: S about 1 day, M 2 to 5 days, L 1 to 3 weeks.

| Component | Pick | Why | Cost or risk | Effort |
| --- | --- | --- | --- | --- |
| Fusion add-in (button, Fusion reads, numbers written into Fusion, STEP + BOM export) | Keep separate | Must run inside Fusion, in Python, on each PC. Loads straight from a clone. | Two repos stay in step only through the hand-over record | none |
| sr-export BOM code (found in a sibling clone) | Port into the add-in (pinned copy) | One install per PC; no hunt for a second clone | sr-export fixes must be copied over | S |
| Exact-line engine + sheet engine | Keep in sr-drawing-pack; install a pinned release on the IAP server | One engine, its 481 tests and CI stay; a TypeScript rewrite is not possible (it needs OpenCASCADE + VTK) | Server needs VTK + software graphics (OSMesa); `infra/server-setup` is maintainer-owned | M |
| Install-order finder (`asmplan.py`) | One planner for drawings and viewer, picked by test (decided, ADR-101): **S4** | sparkCAD's viewer has its own planner; Dan's explode rules (12-07) apply to both | Two planners give two different explodes | M |
| Drawing editor | Hybrid: desktop app on the PC, same engine on the server for unattended jobs: **S3** | Fast on each PC, works offline, no new page to build; the server still does release re-export and Claude chat edits | Each PC keeps its Python setup and cache; PC and server must run the same engine version | M |
| Drawing file (`.srdrawing`) | Keep; vault stores it as `drawing_source` | Reopens without the model; check-out sends it to the editor (V7) | none | S |
| Save to vault (`vault_client.py`) | Port: one new IAP endpoint that takes the hand-over record as is | Connects the add-in to sparkCAD; today the call goes nowhere | Needs an add-in sign-in method (old P4) | M |
| Part-number rules, checks, package | Keep in the add-in; the counter itself is built in the IAP (V1) | Rules are tested; one counter (J2a) | IAP counter not built yet | M |
| Own Python setup per PC | Keep: the desktop editor needs it (S3a); retire only under S3b | Already automatic, no admin rights, pinned and hash-checked (ADR-092) | none | S |
| 3D viewer (`viewer/index.html`) | Retire; supersede ADR-066 and ADR-067 | sparkCAD's viewer has explode, section, measure, tree and light copies | Its multi-select drag-move (ADR-067) is not in sparkCAD; add it there if still wanted | S |
| GLB maker (`vieweng/glb.py`) | Retire; drop the `glb` role from the hand-over | The server's view-copy worker already makes every GLB | none | S |
| STEP fingerprint | Keep as is; add one test | Both sides already use SHA-256 of the STEP bytes | Untested: an unchanged model re-exported from Fusion may hash differently (header time stamp), which would flag drawings stale for no reason | S |
| PDF release mark | Keep both, for different files | Engine drawings: the server re-exports with rev, DRAWN and APPROVED BY filled (Q5a). Hand-made PDFs (Soft Goods, Ammortal): sparkCAD's red stamp | Two ways only if both are used on the same file; rule needed | M |
| DXF and machine files | Keep export in the engine; binding is the vault's (V3) | Views-only 1:1 DXF for cut parts already works | sparkCAD's DXF view is still a placeholder | none here |
| BOM | Engine writes a parts list CSV; vault stores it as `parts_list` | sparkCAD's BOM tab already reads CSV | none | S |
| Tests and CI | Keep in sr-drawing-pack | IAP CI runs only typecheck, lint, test and build in pnpm: no Python tests at all, not even the view worker's | Engine on the server is tested only in this repo | none |
| Rules, ADRs, research, archives | Keep; one pointer line in IAP DECISIONS per new ADR | Already the pattern (N1a, ADR-079 to 087) | none | none |
| Repo home | Own repo; transfer to the Spark-Robotic org: **S5** | Company engine on a personal public repo; logo must stay out | A private org repo is not reachable from cloud threads today | S |

## Duplicates and conflicts

Five places do the same job twice or say opposite things. Per the repo rule (AGENTS.md "Buttons and workflow"), none should be built on until one winner is picked.

1. **Two explode planners.** `asmplan.py` (Python, depth maps, for drawing install sheets) and sparkCAD's `explode-plan.ts` (TypeScript, ray casts, 1,063 lines, for the 3D viewer). Dan's 12-07 explode rules apply to both. Decided 2026-12-08, ADR-101: **S4**.
2. **Two GLB makers.** `vieweng/glb.py` here and `infra/server-setup/scad_view_convert.py` in the IAP. The IAP one is live on staging. Pick taken: retire ours (clear winner, it is the one in use).
3. **Two 3D viewers.** `viewer/index.html` here and sparkCAD's viewer3d. sparkCAD's is the one users reach (H2a, PR #193). Pick taken: retire ours.
4. **Two plans for the server drawing job.** IAP `docs/spark_cad_design/BACKLOG.md` (2026-12-06) says the server job runs "the handbuilt-cad drawing code". ADR-083 and N6 say SR Drawing's engine is the one engine and handbuilt-cad's ideas are ported into it. Pick taken: the server runs SR Drawing's engine; the IAP backlog line needs correcting.
5. **EasyPDM's role is recorded two ways.** EasyPDM V-021 (2026-12-04) says the fork is "not reference only" and that no vault code assuming an answer should be built until the old P1 is answered. Since then the IAP built the workflow, approvals and part types (migrations 0204 to 0207) on staging, and project notes still say "reference only". Decided 2026-12-08, ADR-102 and V-022: **S6**.

Also stale: IAP `docs/spark_cad_design/STATE.md` still names the deleted `Dan_SparkCAD-Module` branch, and sr-drawing-pack `STATE.md` was last updated 2026-12-02.

## Proposed order of work

Connect first, then move the engine, then the editor: each step is useful on its own, and nothing working today is switched off until its replacement passes the test set (FH-200, AOI, RTR V2).

1. **Records.** Dan answers S3 to S6. Record them as ADRs here and as pointer lines in IAP DECISIONS. Retire `viewer/` and `vieweng/glb.py` in one PR and supersede ADR-066 and ADR-067. Correct the IAP backlog line about handbuilt-cad.
2. **Fingerprint check.** Export the same unchanged model from Fusion twice and compare the hashes. If they differ, hash the STEP without its header before stale flags (V4) are built.
3. **Connected.** One IAP endpoint for the add-in: reserve part numbers (V1 counter) and upload a package (hand-over record as is). Add-in sign-in. Re-point `vault_client.py`. Done when Save to vault lands the test set on staging and a wrong number or fingerprint stores nothing.
4. **Engine on the server.** Install a pinned sr-drawing-pack release on staging beside the view-copy worker (OCP, VTK, OSMesa). Build sheets from stored STEPs. Time the test set there.
5. **Editor linked to the vault** (S3a). Check-out opens the `.srdrawing` in the desktop editor; check-in stores the new version; the server runs Claude chat edits and the release re-export. With S3b instead: one engine session per drawing on the server and a sparkCAD editor page. Build New Rev, rev markers, per-sheet notes and snapping leaders (ADR-098 to ADR-100) once, in the editor.
6. **Install sheets.** The current next step (exploded install sheets from the plan), using the S4 winner.
7. **Release.** At approval the server re-exports the PDF with rev and initials filled. Under S3b only, delete the PC editor path (one path rule). Transfer the repo (S5) at the same gate as the API key swap (ADR-094).

## Old merge-plan questions (RESEARCH.md, 2026-12-04)

Four of the nine are settled by later decisions or by what was built, P3 is what this report answers, and four are still open. Their IDs (P1 to P9) clash with this project's own P1 to P9, so they are never reused.

| Old ID | Question | Status now | Source |
| --- | --- | --- | --- |
| P1 | Merge route for the vault | Decided: the IAP vault is the one vault (S6a, ADR-102, V-022) | Re-asked as S6 |
| P2 | What to do with the EasyPDM fork | Decided: EasyPDM is a parts bin; archive the fork when done (S6a) | Part of S6 |
| P3 | Does this repo move into the IAP | Answered by this report | Re-asked as S3 + S5 |
| P4 | How the add-in signs in to the IAP | Built: sparkCAD email and password in the add-in (ADR-107); editor sign-in for Engineers only (ADR-128) | Ask when step 3 starts |
| P5 | May an Engineer approve their own work | Answered: no; the approver must be someone else (IAP PR 194) | Check before step 3 |
| P6 | What is approved: the rev or each file | Built as each file (bundle, per-file approval) | IAP `apps/spark_cad/AGENTS.md` |
| P7 | Typed revs on staging | Built: SparkPDM rev rule (I, L, O skipped) | IAP `state/revision.ts` |
| P8 | Customer part numbers | Answered: our PRT number + customer number as a searchable alias | Project P8a (12-03) |
| P9 | Which 3D viewer | Answered: sparkCAD's own viewer | H2a, IAP PR #193 |

## Dan's answers

All four were answered on 2026-12-08, each with the recommended choice. Everything else in this report is a clear-winner pick already taken, with its reason beside it.

- **S3 decided, a (2026-12-08):** hybrid. The editor stays a desktop app on each PC, linked to the vault by check-out and check-in; the IAP server runs the same engine release only for jobs nobody sits at (release re-export with initials, Claude chat edits, redraws). Recorded as sr-drawing-pack ADR-103.
- **S4 decided, a (2026-12-08):** both explode planners are tested side by side on FH-200, AOI and RTR V2; the winner becomes the only planner, on the server. Recorded as sr-drawing-pack ADR-101.
- **S5 decided, a (2026-12-08):** sr-drawing-pack stays its own repo and moves from living-relation to the Spark-Robotic GitHub organization as private, at the release gate. Recorded as sr-drawing-pack ADR-104.
- **S6 decided, a (2026-12-08):** the IAP vault stays the one vault; EasyPDM's tests and code are reused where they help, with no second service. Recorded as sr-drawing-pack ADR-102 and EasyPDM V-022.

### Desktop app or web: what makes it fast

- **Making views is processor work.** Reading the STEP, meshing and tracing edges take most of the 25 s to 2 min. The graphics card only draws the hidden-line pictures: on the AOI it made the view step about 20% faster. A fast processor matters most, wherever it is.
- **Editing is light.** Dragging a view or a balloon redraws flat 2D lines, which any browser window does at once; a graphics card makes no difference there.
- **The editor already is a desktop app.** It opens in its own window with no address bar (ADR-076), runs the engine on the PC and works without the network.
- **PC strengths:** no network wait, each engineer gets their own processor and graphics card (no queue when several generate at once), works offline. **PC costs:** the automatic Python setup (a few minutes, once) and a cache of up to about 470 MB per PC; every PC must run the same engine version as the server (the add-in checks before Save to vault).
- **Server strengths:** one install; Claude chat edits and the release re-export must run there anyway (ADR-094). **Server costs:** its processor is shared and its speed was not checked; it needs a new sparkCAD editor page (effort L).
- Hence the new S3a: keep the desktop app for editing, and use the server only for jobs with no one at a PC.

## What was checked

Read-only on 2026-12-08; nothing was changed in either repo. A git fetch of the IAP's dev branch on the work PC stalled and was stopped, so the IAP was read at the clone's last-fetched dev.

| Source | Version | What was read |
| --- | --- | --- |
| sr-drawing-pack | main 977e07d (2026-12-07) | AGENTS.md, rules, STATE, BACKLOG, SPEC, DECISIONS (ADR-065 to ADR-100), RESEARCH (merge plan, speed tables), RENDER-LOG, code layout and line counts, editor server and page, XQ, asmplan, glb, vault client, hand-over schema, CI |
| IAP internal-apps-platform | origin/dev 69dc619 (2026-12-07, PR #209), work PC clone | `apps/spark_cad` file list and AGENTS.md, fingerprint, stamp, file kinds, drawing and BOM viewers, explode planner, `docs/spark_cad_design` PLAN, STATE, BACKLOG, DECISIONS lines naming sr-drawing-pack, `infra/server-setup` view-copy worker and README, CI workflow, migrations 0191 to 0207 list |
| EasyPDM fork | main 655a514 | DECISIONS V-021 |
| Project render log | project files `renders/RENDER-LOG.md` | Timings on GPU and on a no-GPU cloud box; open defects |

Not checked: the IAP server's CPU and memory, migration 0204's self-approval rule (old P5), and whether a STEP re-export of an unchanged model keeps its hash.
