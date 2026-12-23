# Drawing views: handbuilt-cad vs ours

Dec 14, 2026. Moved here from its own page on Dec 15, 2026.

Dan's workflow is the plan, but the first draft is not yet "nearly finished". Our view lines now match handbuilt-cad's at 80x the speed; what is missing is handbuilt-cad's automatic layout, balloons and dimensions, which we can port.

Last updated Dec 14, 2026: the pick below was taken. XQ stays for every view, and handbuilt-cad's first-draft layout was ported on Dec 12 (sr-drawing-pack ADR-121, PR 117). The test results further down are the Dec 11 measurements, kept as they were.

- **The workflow:** automation drafts, the engineer polishes, then Save to vault from the editor. That is sr-drawing-pack ADR-024 (2026-11-22) and ADR-085. Save to vault works (tested end to end on staging, 2026-12-08).
- **What falls short today:** no automatic dims or hole callouts, balloon leaders that cross, few click tools in the editor (dims, notes and flags are typed commands), and install-step sheets wait on the explode window (ADR-108 Phase 2).
- **Why handbuilt-cad looked flawless:** exact math, simple build123d models, and an AI that hand-wrote a spec for every drawing and re-ran it until it looked right.
- **Windows or WSL:** same speed (FH-200: 744 s Windows, 696 s WSL). The graphics card does not help the exact method.
- **Pick:** keep our lines (XQ); port handbuilt-cad's automatic layout, balloon, dimension and hole-callout steps into the first draft.

## Why handbuilt-cad views look better

handbuilt-cad works out hidden lines with exact math on the true surfaces. Ours (XQ) decides what is hidden from a pixel picture and traces round outlines on a triangle mesh. That one difference causes most of the defects Dan marks.

- **handbuilt-cad (exact hidden-line removal, OCCT):** every edge is checked against the real curved faces. Lines stop exactly where something covers them, and round outlines come out as true curves. It then throws away seam lines and facet lines, and any stray line that leaves the part's box.
- **Ours (XQ):** uses the true edges too, but asks a depth picture (pixels) whether each point is in front. Round outlines are traced across mesh triangles, then arcs are fitted back. The pixels and the mesh are where gaps, broken outlines, missing short edges, bent arcs and extra lines come from.
- **Its models are easier.** handbuilt-cad mostly drew models Claude built in build123d: few faces, no modeled threads, no vendor parts or PCBs. Sparkle Bots Fusion exports have modeled threads, bought hardware and up to 1,087 solids (AOI).
- **Its drawings were not automatic.** Every package had a hand-written spec: which views, scale, dims, holes, sections, explode moves, step text and notes. The agent then looked at each sheet picture and re-ran until it was right. So "near perfect" means the engine plus an AI writing a careful spec for each drawing.
- **Exact is not flawless on Fusion files either.** The test part (FH-201 flange) came out clean except for 3 stray lines shooting off the top left (picture in the test section).

## Test results: same views, same PC

handbuilt-cad's exact method took 744 s for the 4 views of FH-200; ours took 9 s, and the pictures look almost the same. WSL and native Windows run the exact method at the same speed (within 7%). The PC's graphics card does not help the exact method: it uses one processor core.

| Model | Exact, Windows (s) | Exact, WSL (s) | Ours XQ, Windows (s) | Picture check |
| --- | --- | --- | --- | --- |
| Part: FH-201 flange (1 solid, 156 faces) | 162 | 157 | 5 | Exact: clean, but 3 stray lines off the part. Ours: no stray lines, but the outer rim outline breaks into short pieces |
| Small assembly: FH-200 (12 solids, 1,806 faces) | 744 | 696 | 9 | Near identical. Exact adds 1 stray line by the base |
| Large assembly: AOI (1,087 solids) | 1 view not done after 900 s (stopped) | skipped (same speed as Windows) | 68 | Ours: clean, complete, readable |

- Times are the 4 views (front, top, right, trimetric) plus reading the STEP. Exact per view on FH-200: front 136 s, top 281 s, right 81 s, trimetric 245 s. On the part, 99.5% of the time is OCCT's own hidden-line step (40 s front, 70 s trimetric); handbuilt-cad's filters take 0.2 s. It works out about 1,000 hidden edges per view and throws them away.
- Same code and versions on both sides: handbuilt-cad `1221fa9`, sr-drawing-pack main `9cceafb`, OCP 8.0.1.1, Python 3.13. Tangent edges shown (ADR-084). One job at a time.
- Machine: DansPC, Ryzen 5 7600X, 64 GB, RTX 3060. Other programs were also running, so treat times as plus or minus 10%.
- Pictures: project files `renders/2026-12-11-hlr-compare/` (`compare-part-trimetric.png`, `compare-fh200-trimetric.png`, `xq-win-aoi-trimetric.png`).

## How finished is each first draft

With no hand-written spec, handbuilt-cad's first draft is tidier and adds dimensions; ours is 70x faster, has better BOM data, but its balloon leaders cross and it adds no dimensions. The view lines are not the gap any more: layout and annotation are.

| First draft (no hand-written spec) | Run time | What it puts on the sheet | What the engineer still fixes |
| --- | --- | --- | --- |
| handbuilt-cad, FH-200 assembly | 666 s | Front, top, right at 1:4, trimetric, BOM, rev log, title block, 3 overall dims, 6 balloons with clean leaders | 3 parts not ballooned (its own check flags them), part numbers and materials blank, 1 stray line |
| Ours, FH-200 assembly | 9 s | Same 4 views, BOM with part numbers split from file names, Spark title block, all 9 items ballooned | Balloon leaders cross each other and the part, balloon 5 sits on the scale label, no dims, BOM row 9 reads "COMPOUND" |
| handbuilt-cad, FH-201 part | 128 s | 3 views, trimetric, overall dims, ordinate dims to every hole, grouped hole callouts with counterbores, radii | Ordinate numbers pile up and overlap top left; it rotated the part 24.5 degrees to square it up |
| Ours, FH-201 part | not tested | Today's engine places views, BOM, balloons; dims and hole callouts are hand-placed only | Every dimension and hole callout |
| Ours, AOI (1,087 solids) | 74 s, 3 sheets | All views, BOM over 3 sheets | Trimetric crowded with large balloons and crossing leaders; raw STEP names (real Fusion names would shorten the BOM) |
| handbuilt-cad, AOI | not finishable | One exact view did not finish in 15 min | n/a |

Pictures: `compare-fh200-sheet1.png`, `handbuilt-auto-fh201-part-sheet1.png`, `ours-aoi-sheet1.png` in the same folder. Test note: the handbuilt-cad FH-200 title reads "FUEL" because of a quoting slip in my test script, not the engine.

## What we can reuse directly

The sheet template, rev log and BOM are already in sr-drawing-pack: it started as a port of handbuilt-cad (its ADR-001 and ADR-007). The real gap is the view lines and the per-drawing "spec" work the AI used to do.

| Piece | In sr-drawing-pack today? | Reuse from handbuilt-cad |
| --- | --- | --- |
| Sheet frame, zones, title block, tolerance block | Yes, ported and extended (Spark logo, DRAWN and APPROVED BY, saved formats, ADR-097) | Nothing left to take |
| Rev log table and rev letters | Yes, ported (`sheet2d/revs.py`); New Rev and rev markers are decided (ADR-098) but not built yet | Nothing left to take |
| BOM table, overflow to BOM sheets | Yes, ported, plus the MFR P/N column (ADR-088, ADR-089) | Nothing left to take |
| Exact view call (hidden lines, seam and stray-line filters) | No. Our old exact mode lacked the seam filter and stray-line box | **Yes, directly** was the Dec 11 idea; not used, since XQ stays for every view |
| Balloon placement, layout overlap check, sheet anchors | Yes since Dec 12: balloons on their part's line with no crossing leaders (ADR-121) | Done (ADR-121) |
| Install-step sheets | Replaced by the explode file plan (ADR-108) | No |
| Its rules: never hidden lines, tangents dropped in front/top/side, assembly drawings only | Overruled by Dan (ADR-084 tangents shown, ADR-086 every made part gets a drawing) | No |
| Spec file the AI wrote per drawing | No | Its format is a ready list of "what a finished drawing needs": use it as the checklist for the automatic first draft and for chat edits (ADR-094) |

## Recommendation

Keep XQ for all view lines and spend the effort on the automatic first draft. A slower exact method buys no visible gain on FH-200 and cannot finish AOI, while handbuilt-cad's layout and annotation steps take seconds and are what make its sheets look finished.

1. **Keep XQ** for every view, including release. Exact took 744 s on FH-200 for the same picture and could not finish one AOI view in 15 min.
2. **Port handbuilt-cad's automatic draft steps** into the SR Drawing first draft: balloon leaders that never cross (with its overlap and crossing counts), overall dims, grouped hole callouts, and the layout-overlap check. Fix its ordinate pile-up while porting.
3. **Fix the XQ outline breaks** on the FH-201 flange's outer rim.
4. **Judge each draft by a finish checklist** on the part, FH-200 and AOI, next to its time: every item ballooned, zero crossing leaders, zero overlaps, overall dims and hole callouts present.
5. **Later:** the drawing AI (ADR-094) takes over the judgment handbuilt-cad's agent did by hand: explode steps, notes, sections.

### Status on Dec 14

- [x] Keep XQ for every view: decided and in use; views also lost their stray lines and got faster (ADR-119, ADR-122, ADR-124, ADR-125).
- [x] Port handbuilt-cad's first-draft steps: overall dims, hole callouts, centre marks, balloons with no crossing leaders, DRAWN filled (ADR-121, PR 117). Smart dimension and ISO hole notes were added on top (ADR-135, ADR-137).
- [ ] Fix the XQ outline breaks on the FH-201 rim: the line tidy (ADR-122) joins line ends and closes loops, but no re-check of FH-201 is recorded.
- [ ] Judge each draft by a finish checklist on the part, FH-200 and AOI: not run as a set.
- [ ] Drawing AI for explode steps, notes and sections (ADR-094): not built; still behind the API-key release gate.

The sr-drawing-pack agent's asks are in the ready-to-paste file `sr-drawing-pack-handoff/2026-12-11-handbuilt-vs-xq.md` in project files.
