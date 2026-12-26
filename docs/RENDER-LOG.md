# Render log (SR Drawing engine tests)

Every render run gets one entry: date, model, engine path, every setting, code version, machine, time, result, defects.
Newest first. Images live in the SparkCAD project files, `renders/<run folder>/`. -- Claude Code, 2026-12-02

## 2026-12-26 · ADR-341 · letters of a text get no sizes
- Folder: `2026-12-26-letters/`: `dimensions-sheet.png` (before and after, a made-up plate with PRO 42 engraved, a pocket and four holes).
- Result: 13 sizes on the strokes of the letters are gone, and the Checks line about their decimals; the pocket and the holes keep theirs. Cloud, not tried in Fusion.

## 2026-12-25 · ADR-329 · leaders and bend radii on the flat pattern sheet
- Folder: `2026-12-25-flat-leaders-radii/`: `flat-pattern-sheet.png` (before and after, a made-up bent part with bends of R2.0 and R5.0).
- Result: no leader over a bend line, words or another leader on seven made-up parts (6 crossed a bend line before); the bend table gives R2.0 and R5.0 with their allowances. Found in work Fusion on 2026-12-25, fixed in the cloud, second look in Fusion to come.

## 2026-12-25 · ADR-328 · a view square to an angled face after a change
- Folder: `2026-12-25-angled-face-changes/`: `countersinks-at-the-edge.png` and `face-turned.png` (before and after, a made-up block with a face at 35 degrees, two countersunk holes and a blind one).
- Result: with the countersinks through the edge the view stays whole with both callouts and all places; at 25 degrees the callout stands clear of HOLE 45.0. Found in work Fusion on 2026-12-25, fixed in the cloud, second look in Fusion to come.

## 2026-12-25 · ADR-327 · a bend's radius once, in the note
- Folder: `2026-12-25-bend-radius-once/`: `dimensions-sheet.png` (before and after, a made-up bent plate with one flange at 45 degrees and one at 90).
- Result: `2X R2.0 INSIDE` and `2X R3.5 OUTSIDE` are gone from the Dimensions sheet; the bend note gives R2.0 INSIDE. Cloud, not tried in Fusion.

## 2026-12-24 · ADR-308 · slots and cut-outs of a bent part on the flat pattern
- Folder: `2026-12-24-cutouts-on-flat/`: `cuts-before-after.png` (a made-up bent part with two slots, a rectangle and an L-shaped cut-out; the flat pattern sheet).
- Result: a slot was placed by both round ends and a rectangle by four edges with no callout; now each has one callout and one place. The extra sheet that gave only bend radii is gone. Cloud, not tried in Fusion.

## 2026-12-25 · ADR-314 · a thick plate that is cut and milled
- Folder: `2026-12-25-two-steps/`: `before-after.png` (a made-up 100 x 60 x 10 steel plate, laser cut and milled), `suggestion-star.png` (the question once the shape is read).
- Result: the block prints ±4, ±0.8, ±0.50 as for the laser cut alone (it was ±2, ±0.3, ±0.20). The star comes about a second after the shape is read and never over the engineer's own tick. Cloud, not tried in Fusion.

## 2026-12-24 · ADR-313 · sheet metal and weld lines from the model
- Folder: `2026-12-24-model-words/`: `sheet-metal.png` (the SM-101 sample as Stainless Steel) and `weldment.png` (the notes of a made-up frame), before and after; `editor.png` (the new boxes).
- Result: MATERIAL says STAINLESS STEEL with no grade or finish, no grain arrow, no weld process or quality until typed. Drawn in the cloud, not tried in Fusion.

## 2026-12-24 · ADR-301 · a process prints once it is picked
- Folder: `2026-12-24-process-once-picked/`: `before-after.png` (a made-up plate whose file name says FDM), `picker.png` (the question with the suggestion marked).
- Result: no PROCESS note, and TOLERANCES: NOT SET in the block, until Use these is pressed. Drawn in the cloud and in a test browser, not tried in Fusion.

## 2026-12-25 · ADR-317 · a sub-assembly stays whole in the exploded view
- Folder: `2026-12-25-sub-assembly-in-one-piece/`: `before-after.png` (a made-up machine: a linked frame of two plates and a screw, a cover with its screw, a block; the real editor page and planner).
- Result: the frame's plate and screw stay in it with no dotted line; the cover, its screw and the block still move off. "Exploded, every part" is offered beside it. Cloud, not tried in Fusion.

## 2026-12-24 · ADR-326 · zeros added to one size at a time
- Folder: `2026-12-24-added-zeros/`: `editor-before-after.png` (the editor with a made-up plate: a slot width, a boss, an edge and one place in the hole table with 2 decimals asked for).
- Result: 6.0 prints 6.00 and so on, each on that size only. Asking for 0 is refused with the model's size named, and a bend's allowance offers no Decimals. Cloud, in a browser; not tried in Fusion.

## 2026-12-24 · ADR-324 · location lines that run to their features
- Folder: `2026-12-24-lines-to-features/`: `panel-before-after.png` (a made-up panel's flat pattern with cut-outs, a slot and a notch), `plate-before-after.png` (a made-up plate with holes).
- Result: each line starts at its hole's centre mark or just off its edge. The cut-outs show four sides and one radius. No line runs through words. Cloud, not tried in Fusion.

## 2026-12-24 · ADR-320 · an angled flange fully sized, no size twice
- Folder: `2026-12-24-angled-flange-sizes/`: `z-part.png` (before and after of a made-up Z with a web at 60 degrees).
- Result: the web is placed by one size to the sharp corner of its first bend, with thin lines run on to it. A plain bracket prints no size more than its overall sizes and angle. Cloud, not tried in Fusion.

## 2026-12-24 · ADR-309 · each hole called out once, and a section for one no view can show
- Folder: `2026-12-24-holes-called-out-once/`: `both-sides.png` (before and after of a made-up block with equal blind holes from both faces and equal countersinks), `inside-a-box.png` (a box with holes in
  its inside walls; before, Checks said that 3 holes were not dimensioned).
- Result: one callout with `BOTH SIDES` and no sheet for the bottom; sections A-A and B-B with `2X ⌀4.0 ↧ 7.0` and `⌀6.0 ↧ 6.0`. Cloud, not tried in Fusion.

## 2026-12-24 · ADR-305 · a view square to each angled face with holes
- Folder: `2026-12-24-angled-faces/`: before and after of a made-up machined block (`block-dimensions.png`), a bent part with its flat pattern (`bent-dimensions.png`, `bent-flat-pattern.png`)
  and a plain plate (`plate-dimensions.png`); `strut.png` (holes from both sides, one view) and `face-turned-two-ways.png`.
- Result: the block's three holes are called out and placed in VIEW A, lined up with the front view, which gives the 35 degrees and the ends of the face. The bent part gets no such view and the plate
  prints as before. Cloud, not tried in Fusion.

## 2026-12-24 · ADR-304 · a bent part's holes on the flat pattern sheet only
- Folder: `2026-12-24-bent-holes-on-flat/`: `dimensions-sheet.png`, `flat-pattern-sheet.png` (before and after, a made-up bent plate with one flange at 45 degrees and one at 90).
- Result: the Dimensions sheet gives the two flanges and the bend radii, the flat pattern sheet all seven holes. Cloud, not tried in Fusion.

## 2026-12-24 · ADR-295 · typed decimals stay with their own feature
- Folder: `2026-12-25-own-feature-decimals/`: `before-after.png` (a made-up 100 x 60 x 20 plate in inches, three 5 mm holes nobody typed, 12.00 and 5.00 mm typed elsewhere).
- Result: the holes print .20 and .47 (they were .197 and .472); the 20.00 mm typed on the plate's extrude still prints .787. Cloud, not tried in Fusion.

## 2026-12-24 · ADR-315 · nothing about what goes into a hole
- Folder: `2026-12-24-hole-use/`: `before-after.png` (the SM-101 sample with 5.41 holes and an M4 clinch nut picked).
- Result: the CLINCH HARDWARE table, H1 and the maker's tolerance are gone; the hole prints as modeled. Drawn in the cloud, not tried in Fusion.

## 2026-12-24 · ADR-314 · several steps for one part
- Folder: `2026-12-24-several-processes/`: `pick-steps.png` (tick boxes), `sheet-metal-extra-step.png` (a made-up tray that is also milled).
- Result: the note prints both steps, the block takes the looser values. Browser here (cloud), not tried in Fusion.

## 2026-12-24 · ADR-295 · the decimals typed in Fusion
- Folder: `2026-12-24-typed-decimals/`: `before-after.png` (a made-up 100 x 60 plate, typed decimals given by hand).
- `tolerance-box-dimensions.png`: a tolerance and words typed on a slot, a hole table size, a location and a boss, in the editor.
- Result: 2.150 prints as typed (it was 2.2), 30.25 and 12.50 too, a tapped hole prints its thread only. Checks lists 2.150: no tolerance row. Cloud, not tried in Fusion.
- `as-typed-in-fusion.png`: a made-up plate drawn from the 17 sizes work Fusion gave for it (two through holes of one size typed 5.00 and 5.0). Each prints as typed. Drawn in the cloud.

## 2026-12-24 · ADR-273 · the flat pattern sheet's words
- Folder: `2026-12-24-flat-pattern-words/`: `same-side.png`, `opposite-side.png` (the made-up tray of ADR-268, and the same blank seen from its other face).
- Result: 0,0 off the part is said with a corner to zero on, bend locations are named, every size has 2 places. Cloud, not tried in Fusion.

## 2026-12-23 · ADR-268 · the blank worked out from the bent model
- Folder: `2026-12-23-unfolded-blank/`: `flat-from-model.png` (a made-up tray: a flange down, a notched one up, a slanted one at 60 degrees).
- Result: outline, three holes, three bend lines and the bend table are right against sizes worked out by hand; the too short relief is flagged. Cloud,
  not tried in Fusion.

## 2026-12-23 · ADR-266 · press-in parts and a slanted bend line
- Folder: `2026-12-23-press-in-parts/`: `before-after.png`, `editor.png` (the SM-101 sample with 5.41 holes and a made-up slanted bend).
- Result: the M4 clinch nut's holes carry the maker's tolerance and H1, the table lists it, both ends of the slanted bend line are placed. Browser
  here (cloud), not tried in Fusion.

## 2026-12-23 · ADR-263 · callouts beside the part
- Folder: `2026-12-23-drafting-practice/`: `callouts-before-after.png` (a made-up 150 x 90 plate with a pocket and five holes).
- Result: three callouts stood on the part, now all four stand beside the view. Drawn here (cloud), not tried on FH-200, AOI or in Fusion.

## 2026-12-23 · ADR-264, 265 · older drawings and round edges
- Folder: `2026-12-23-older-drawings/`: `update-views-before-after.png` (a made-up plate saved as an older version did, before and after Update
  views), `screw-head-before-after.png` (FH-200-007, right view, Exact Lines).
- Result: the bar offers Update views and goes away after it; the head's rims are smooth and closed. Drawn here (cloud), not tried in Fusion.

## 2026-12-23 · ADR-258 · title block text
- Folder: `2026-12-23-title-block-text/`: `before-after.png` (a made-up drawing with a long name, sheet 1 block and sheet 2 strip).
- Result: the long name prints on two lines at a larger size; AS SHOWN prints at the standard size. Drawn here (cloud), not tried in Fusion.

## 2026-12-23 · ADR-257 · the center of a bore cut far open
- Folder: `2026-12-23-fusion-check/`: `cut-open-bore-center.png` (a 90 x 50 x 20 block, R15 centered at 95, 25).
- Result: CENTER 95.0 and 25.0 are printed; before, only the radius. Drawn here (cloud), not tried in Fusion.

## 2026-12-23 · ADR-256 · a tilted hole and the overall size
- Folder: `2026-12-23-fusion-check/`: `tilted-hole-width-before-after.png` (FH-200-004, the clamp of the fuel hanger).
- Result: the front view says 62.93, as the top view and the model do; it said 63.74. Drawn here (cloud), not tried in Fusion.

## 2026-12-23 · ADR-255 · sheet metal limits accepted as designed
- Folder: `2026-12-23-accepted-as-designed/`: `accept-box.png`, `accepted-before-after.png` (the SM-101 sample with no bend reliefs).
- Result: two missing reliefs accepted by name; the draft mark is gone and both print with initials and date. Browser here (cloud), not tried in Fusion.

## 2026-12-23 · ADR-254 · how many tapped holes
- Folder: `2026-12-23-fusion-check/`: `thread-count-before-after.png` (AOI-009, the main shell of the AOI).
- Result: five M4 holes say 5X, four on the side say 4X; both said nothing before. Drawn here (cloud), not tried in Fusion.

## 2026-12-23 · ADR-253 · the center of an open bore
- Folder: `2026-12-23-fusion-check/`: `open-bore-center-before-after.png` (FH-200-004, the clamp of the fuel hanger).
- Result: the R15 bore is located at 34.79 and 29.0. Drawn here (cloud), not tried in Fusion.

## 2026-12-23 · ADR-252 · room for the 3D view
- Folder: `2026-12-23-fusion-check/`: `bigger-3d-view-before-after.png` (AOI-065 and AOI-066, the two end panels of the AOI enclosure).
- Result: flat views 1:1 to 1:1.5, 3D view 1:10 to 1:2. Drawn here (cloud), not tried in Fusion.

## 2026-12-23 · ADR-251 · views from behind on their own sheet
- Folder: `2026-12-23-fusion-check/`: `other-side-sheet-before-after.png` (AOI-063, a 353 x 330 x 91 mm enclosure from the AOI STEP file).
- Result: one sheet at 1:20 became two at 1:5 and 1:4; AOI-009 went from 1:10 to 1:2.5 and 1:2. Drawn here (cloud), not tried in Fusion.

## 2026-12-23 · ADR-249 · sizes from the model's own faces
- Folder: `2026-12-23-fusion-check/`: `true-face-sizes-before.png`, `true-face-sizes-after.png` (MOUNT, inches), `add-size-checks.png`.
- Result: the rib's lower face now has its .92; the front view no longer repeats 2.50 and 3.00. ALIGN and ENC-SAMPLE each got the one size a
  view shows; PRT-0047 needs one view less. Browser and bench here (cloud), not tried in Fusion.

## 2026-12-23 · ADR-248 · Add detail in Checks
- Folder: `2026-12-23-fusion-check/`: `add-detail-1-checks.png`, `add-detail-2-after-click.png` (made-up 900 x 180 x 120 block, 1.5 mm lip, 1:3).
- Result: one click draws Detail A at 2:1 in an empty place and the line goes away. Browser here (cloud), not tried in Fusion.

## 2026-12-23 · ADR-245 · a plain hole in front of a tapped one, in an assembly
- Folder: `2026-12-23-fusion-check/`: `plain-hole-in-front-before-after.png` (made-up stack of two plates, M10, top view of a new drawing).
- Result: no thread circle on the cover's plain hole; the thread seen through a clearance hole stays. Drawn here (cloud), exact lines.
- AOI (1186 holes), new drawing, empty cache: 181 s with the hole reading, 185 s without. Not yet looked at in Fusion.

## 2026-12-23 · ADR-247 · bottom view from the same edge, clean slanted thread
- Folder: `2026-12-23-fusion-check/`: `bottom-view-same-edge-before-after.png` (block 80 x 40 x 20, holes 12 mm from the front),
  `slanted-thread-run-out-before-after.png` (M6x1 cut right through, with the run-out arc Fusion leaves). Drawn here (cloud), exact lines.
- Result: 12.0 in both views (was 12.0 and 28.0); two clean ovals. Not yet looked at in Fusion.
- The small tapped hole below was printed again from the real trial drawing at 1:4 on the work PC: circle and center mark are there.

## 2026-12-23 · a small tapped hole keeps its circle on paper
- Folder: `2026-12-23-fusion-check/`: `small-tapped-hole-before-after.png` (test plate in an assembly, sheet at 1:3, 3D view at 1:2.5).
- Fault seen on the trial assembly from work Fusion at 1:4. Its saved view had the whole circle; the print step that keeps only the
  outline of features under 3 mm took the thin thread arc as the outline and dropped the bore, and the center mark with it.
- Result: the bore and its center mark print at every scale tried (1:1 to 1:4). Drawn here (cloud), not yet looked at in Fusion.

## 2026-12-23 · ADR-245 · the thread test plate from work Fusion
- Folder: `2026-12-23-fusion-check/`: `plate-sections-before.png`, `plate-sections-after.png` (A-A through the 8 mm threads, B-B misses every
  hole), `plate-notes-before.png`, `plate-notes-after.png`. Same plate built here (cloud, exact lines), the thread sides given as Fusion
  should give them. Not yet looked at in Fusion with this fix.

## 2026-12-23 · ADR-124 · AOI · a new view of a big assembly draws faster
- No picture: every line of the four views is identical before and after (front 1,227, top 840, right 340, trimetric 1,215 lines).
- Cloud box (4 CPU, software graphics), saved build, one view at a time: front 17.2 to 13.8 s, top 34.5 to 20.4 s, right 19.4 to
  14.2 s, trimetric 21.4 to 20.7 s. FH-200 and FH-201: the changed steps give the same answers. Not timed on a PC.

## 2026-12-23 · ADR-244 · a view for holes that open at the bottom
- Folder: `2026-12-23-fusion-check/`: `bottom-view-before.png`, `bottom-view-after.png`
- Input: the tapped block rebuilt from Fusion's data; MOUNT, PRT-0047 and FH-201 drawn again as a check.
- Result: the block gets a bottom view with the hole's note and place, Checks is empty. The other three keep the same views.

## 2026-12-23 · ADR-243 · flat pattern hole note and slanted thread rim
- Folder: `2026-12-23-fusion-check/`: `flat-leader-before.png`, `flat-leader-after.png`, `slanted-rim-after.png`
- Input: the bent copper bar and the block tapped right through, rebuilt in the cloud from Fusion's data.
- Result: the hole note leaves the bar through its near end, clear of the sizes below; the 3D view shows the hole's whole rim.

## 2026-12-23 · ADR-243 · tapped block and bent copper bar as read from work Fusion
- Folder: `2026-12-23-fusion-check/`
- Input: what the add-in's reader wrote in work Fusion for two unsaved test parts; the solids rebuilt in the cloud to the same sizes, the cut
  thread as a plain bore.
- Result: symbols on all four holes seen from above, the 8 mm one included; `3.00 x 15.00 COPPER C110, FLAT BAR` with no question; blank 104.79
  as Fusion's flat pattern; both views clear of the DRAFT line.
- The real files were then drawn in the work PC's copy of this code: the same result. `far-side-note-after.png`: the hole tapped from the
  bottom has its own note with FAR SIDE; before, it shared `2X M6x1 - 6H` with the one tapped from the top.
- `cut-through-thread-before.png`, `cut-through-thread-after.png`: a thread cut right through a block (rebuilt; the same 100° of rim as
  Fusion's). Before: a piece of the rim and no Dimensions sheet. After: the whole circle, its note and its place.

## Test matrix (Dan, 2026-12-02)
Every engine change is tested on all three, from the Sparkle Bots hub:

| Slot | Model | Sheets | Status |
|---|---|---|---|
| Part | FH-201 flange (one solid cut from the FH-200 STEP) | 1 | run Dec 6 (x2) |
| Small assembly | FH-200 Fuel Hanger Billet Assembly rev A | 1 | run Dec 1, Dec 2 (x2), Dec 14 |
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
  `shaded`, `shaded_plain`. Tangents: always dashed since ADR-164; `visible`, `hidden`, `dashed` in older entries.
- Views on every sheet: front, top, right, trimetric. Sheet B (11x17). Scale 1:3 unless noted.

---

## 2026-12-23 · ADR-239, ADR-241 · leader arrowheads, flat bar, title strip
- Folder: `2026-12-23-leaders-flat-bar/`
- Input: FH-200; the SM-101 sample without its bend reliefs; a made-up copper bus bar 3 x 15 x 120 mm. Cloud, before = the code before ADR-239.
- Result: balloons and problem flags end in the small arrowhead; the bus bar prints its size and bar standard, and its flat pattern reads
  120.0 at the round end's real edge. `AS SHOWN` prints near the standard size in the strip's wider SCALE box.

## 2026-12-23 · made-up tapped plate and tapped block · thread symbol (ADR-235)
- Folder: `2026-12-23-tapped-symbol/` (before and after). Cloud, XQ exact, `visible` and `hidden_dashed`, third angle, size B, 2:1 and 3:1.
- Plate with four M6 bores marked as Fusion lists them: through; blind from the top, thread 10 of 15; blind from below; through with an 8 mm
  thread of unknown side. Top view: symbol on the first two only. Section: on the first three, thick end line at 10 mm. Details match.
- Block with a cut thread that runs out at the mouth: stray arc gone, 3/4 circle drawn.
- FH-201, FH-200, AOI, four views each, line by line against the code before: only the AOI front differs. 5 lines became 3: run-out
  scraps of a cut thread behind a vent slot are gone.
- Not run: a part cut or marked in Fusion itself.
- Same folder, `exploded-detail-before-after.png`: a three-box assembly exploded, with a detail of it. The detail now shows the explode line (ADR-236).

## 2026-12-23: steps too small to read (ADR-240), AOI balloons (ADR-238)
- 2026-12-23, ADR-240 and 238, Claude Code in the cloud (browser only). LIP-101 (made-up 300 x 180 x 40 base with a 1.5 mm
  lip), exact lines, mm, Dimensions sheet at 1:2: Checks names the step; a 4:1 detail clears the line. WEDGE-101 and FH-201:
  no such line, as expected. AOI (10 sheets, 176 items): no two balloons touch. Pictures: `renders/2026-12-23-small-steps/`.

## 2026-12-23 · FH-201, FH-200, AOI · missing size names its view, a new detail moves a balloon (ADR-234)
- Folder: `2026-12-23-missing-size/`
- Input: FH-201 (part) and FH-200 (9 items) STEP files in the editor, Chromium; the AOI enclosure by script, front view with
  five balloons. A detail circle was drawn through a balloon on purpose. Machine: cloud container. Before: this branch at ADR-231.
- Result: FH-201's two open faces: one is sent to the front view on sheet 2 and a click selects it, the other says no view shows
  it with a solid line. FH-200: balloon 3 moves clear of circle A, its leader still on the same part. AOI: two balloons
  of five move clear in 1.8 s.
- Not tried in Fusion.
- Pictures: `FH-201-checks-before.png`, `FH-201-checks-after.png`, `FH-200-detail-before.png`, `FH-200-detail-after.png`

## 2026-12-23 · FH-201, FH-200, AOI, sheet metal sample · sheet size change, flat pattern SIZE column (ADR-228, ADR-229)
- Folder: `2026-12-23-sheet-size/`
- Input: FH-201, FH-200 and the AOI enclosure STEP files, each with two notes added near the top corners, then size B to
  C to A in the editor. The flat pattern is the made-up sample part of the tests with 14 holes. Machine: cloud
  container, editor in Chromium. Before: the shared branch at ADR-223. After: this change.
- Result: on size C the two notes sit at the same distance from their top corners (before: they stayed at their old
  spot, now mid-sheet); on size A they are inside the border (before: over it). The flat pattern's hole table has a SIZE
  column and no size lines under it.
- ADR-231, same day: on size A, FH-200's exploded view steps from 1:2.5 to 1:4 and sits in the middle of its sheet with
  its balloons (before: over the border, ten Checks lines). Pictures `before2-fh200-A-sheet2.png`, `after2-fh200-A-sheet2.png`.
- Defects left: FH-201's notes list meets the tolerance block on size A, as before.
- Not tried in Fusion.
- Pictures: `before-*.png`, `after-*.png`, `flat-before.png`, `flat-after.png`

## 2026-12-23 · FH-201, FH-200, AOI, a wedge · no BOM row without a number, balloons, slanted corners (ADR-227)
- Folder: `2026-12-23-bom-numbers/`
- Input: FH-201 (part), FH-200 (9 items), the AOI enclosure (176 items, 10 sheets) STEP files, and a made-up wedge
  (80 x 40 x 48 mm, two R2.5 corners along its slanted face). Machine: cloud container, editor in Chromium. Before: the
  shared branch at ADR-223. After: this change. One FH-200 row (the O-ring) had its number blanked for the test.
- Result: FH-200's O-ring row is red with `NO PART NUMBER` on the sheet and in the BOM tab, Checks lists it, and Save
  to vault names it and stops. The PDF prints the row without the red. FH-200's front view no longer repeats balloon 6,
  which its exploded view already has. The wedge's Checks lists `2X R2.5 OUTSIDE runs on a slant`. FH-201 draws the
  same as before, no Checks lines. AOI: a STEP alone carries no numbers, so 165 of its rows are red and Checks has a
  line for each; rows whose name starts with a maker's number stay plain.
- Not tried in Fusion. With Fusion's records the numbers fill in; the AOI count above is the STEP-only case.
- Pictures: `before-*.png`, `after-*.png`, `after-fh200-blank.pdf`

## 2026-12-22 · scratch part and frame · release check of the integration branch in work Fusion
- Folder: `2026-12-23-hb-0105/`
- Input: a scratch printed mount (one body, inches) and a scratch frame (6 different pieces, 14 solids, inches), built
  and saved in the hub's Personal folder by script. Machine: work PC, Fusion, the whole integration branch (with
  ADR-221 to ADR-223) run in place of the released add-in, test server. The click was started by script (the add-in's
  own start step); the names window was answered by its buttons; the editor was read through its own page calls.
- Result, part: sign-in, part number taken, names window, editor up in 30 s; two sheets (views, Dimensions); block
  tolerance .2 / .03 / .020 (MJF); Checks says how it is made is not confirmed; saved; a second click and a click
  after a model change reopen the same drawing.
- Result, frame: the names window waits for a material per piece, so `Not now` made a draft: three views with overall
  sizes, six balloons, the parts list on the title block, block tolerance .1 / .01 / .008. Save to vault lists what
  stops it (pieces inside the file, file names, no material). **Found:** no exploded view sheet came. Cause: the DATE
  box is filled after the wish for the first exploded view is set, and that command dropped the wish (since ADR-209).
  Fixed here: the wish is a kept drawing option.
- Not tried: Save to vault, the weldment switch, a material picked in the names window.
- Pictures: `fusion-release-check-assembly.jpg`

## 2026-12-23 · FH-201 · handbuilt-cad 0108 tolerance block (ADR-222)
- Folder: `2026-12-23-hb-0105/`
- Input: FH-201 (part, CNC MILLED) STEP file, once in mm and once in inches. Machine: cloud container, PDF from the
  editor. Before: the shared branch with the first half of ADR-222. After: this change. FH-200 and the AOI were not
  drawn again: an assembly prints the same general block as this part.
- Result: the mm block has three rows from ISO 2768-m (X ±2, X.X ±0.3, X.XX ±0.20) where it had two (X.X ±0.25,
  X.XX ±0.13). The inch block is those converted: .XXX goes from ±.005 to ±.008. The values of the other processes are
  checked by the tests against handbuilt-cad's table, not drawn here. The weld table's ANGLE and ROOT GAP columns and
  the process question before the drawing were tried in a browser, no picture kept.
- Not tried in Fusion.
- Pictures: `FH-201-tolerance-block-before-after.png`

## 2026-12-22 · FH-201, FH-200 · handbuilt-cad 0104 and the next editor items (ADR-222)
- Folder: `2026-12-22-hb-0104/`
- Input: FH-201 (part, mm, CNC MILLED, a long material name), FH-200 (9 items, mm) STEP files. Machine: cloud container,
  editor in Chromium, PDF from the editor. Before: the shared branch with ADR-221. After: this change. The AOI was not
  drawn again: nothing here changes its sheets but the missing caption.
- Result: FH-200's exploded sheet has no `EXPLODED VIEW` line, only `SCALE 1:2.5`. Size B to C: the views are laid out
  again in the larger room at 1:3. Size A: the sheet steps to 1:10 and every view is inside the border (before: the
  trimetric ran over the border and the rev table). FH-201's Checks tab lists two faces with no size (5.85 and 7.8 from the
  low Z side: two inside steps the views show only as hidden lines) and its two tilted holes; these part warnings were not
  shown in the editor before. Its material prints on two lines at 2.0 mm.
- Open: on size A the parts list leaves little room and balloons crowd. Free tables and notes do not move with a size
  change. Not tried in Fusion.

## 2026-12-22 · FH-201, FH-200, AOI · more of handbuilt-cad's template (ADR-221)
- Folder: `2026-12-22-hb-0103/`
- Input: FH-201 (part, inches, CNC MILLED), FH-200 (9 items, mm), AOI (176 items, inches) STEP files; a sample welded frame
  for the weld table. Machine: cloud container, editor in Chromium, PDF from the editor. Before: the shared branch with
  ADR-218. After: this change.
- Result: FH-200's BOM sits on top of the title block, item 1 at the bottom, and the views keep clear of it (the trimetric
  moved left of it). AOI sheet 1 carries 37 of 176 rows, up to 25 mm under the rev log, the rest on BOM sheets; its views
  went from 1:3 to 1:4 to make the room. FH-201 prints inches to 2 places; sheet 1 has no plain overall sizes, the far
  ordinate lines of the Dimensions sheet give them (END 4.72, TOP 1.49); its hole table has a SIZE on every row. The editor
  asks how FH-201 is made when it opens, the model's guess first. The Sheet tab changes the sheet size (B to C shown).
- Open: after a size change the views stay where they were. AOI Checks still lists two balloons touching on an exploded sheet
  (BACKLOG, ADR-205). Not tried in Fusion.

## 2026-12-22 · FH-201, FH-200, AOI · handbuilt-cad's new drawing style (ADR-218)
- Folder: `2026-12-22-hb-style/`
- Input: FH-201 (part, inches, CNC MILLED), FH-200 (9 items, mm), AOI (176 items, inches) STEP files. Machine: cloud container,
  editor in Chromium, PDF from the editor. Before: main at 801e19f. After: this change.
- Result: values sit level in the middle of their broken dimension lines on all three; extension lines start 1 mm from the
  measured edge; the 3RD ANGLE box closes the tolerance block and SOURCE runs the title block's full width; the tolerance block
  is the simple one (FH-200 mm: X.X ±0.25, X.XX ±0.13); FH-200 and AOI sheet 1 carry no balloon on the assembled view, the
  exploded sheets carry them all (FH-200: 9 of 9; AOI: 10 sheets as before). FH-200's height moved to the right of the front
  view, where its extension lines run less beside the view.
- Found and fixed: a balloon landed on a dimension, because an overall size's room took in its whole extension lines.
- Open: AOI Checks still lists two balloons touching on an exploded sheet (BACKLOG, ADR-205). Not tried in Fusion.

## 2026-12-22 · FH-201, FH-200, AOI · a parent view drives its children, a scale per sheet (ADR-209)
- Machine: cloud, real page (Playwright Chromium). Images: `renders/2026-12-22-parent-views/` (before, after, a child, a sheet scale, AOI, title row).
- Steps: front view one scale step down, then hidden lines visible; select the top view, Break link; the sheet one more step down.
- Result on all three: top and right took both changes, the title block agreed each time, the freed top view got its own controls
  back, and the sheet change moved every view one step (FH-200 1:4 to 1:5, its 3D view 1:2 to 1:2.5).

## 2026-12-22 · FH-201, FH-200 · a tolerance block for every process (ADR-208)
- Machine: cloud. Images: `renders/2026-12-22-process-blocks/`: the ten blocks in inches, and FH-201 as machined, FDM and harness.
- FH-200 (an assembly) keeps the general block whatever its note says. AOI not drawn: an assembly's block did not change.

## 2026-12-22 · FH-200, AOI · exploded sheets until every item has a balloon (ADR-205)
- Engine: XQ, exact, visible, tangents dashed. Machine: cloud (software depth picture).
- Images: `renders/2026-12-22-aoi-exploded-sheets/`.
- AOI (1087 solids, 176 BOM items): 10 sheets, was 4. The whole, five subassemblies (the largest in three stretches), and one last
  half-and-half sheet for 9 items nothing else could show. Result: 176 of 176 BOM items ballooned, 10 sheets,
  280 s in the cloud (before: 4 sheets, 138 s, most items without a balloon).
- FH-200 (9 items): one exploded view, as before.

## 2026-12-22 · FH-201, FH-200, AOI · Spark logo locked (ADR-204)
- Engine: XQ, exact, visible, tangents dashed. Machine: cloud (software depth picture), with the logo as a PC gets it at sign-in.
- Images: `renders/2026-12-22-spark-logo/`: sheet 1 and the later strip before and after, the editor's Title block panel.
- Result: the logo fills the COMPANY row on sheet 1 and the strip on every later sheet of all three; without a copy of it the row reads
  SPARK ROBOTIC. With a customer typed, that name takes the row; emptied, the Spark logo is back.
- Views, tables and balloons: unchanged.

## 2026-12-22 · FH-201, FH-200, AOI · complete first assembly sheet (ADR-201)
- Engine: XQ, exact, visible, tangents dashed. Machine: cloud (software depth picture), the editor in a browser, PDF export.
- Images: `renders/2026-12-22-assembly-sheet/`.
- FH-200: sheet 1 has balloons 1 to 9 and hardware rows with number, description and material; sheet 2 the exploded view at 1:2.5 with
  all 9, the O-ring clear of the rest. FH-201 is one part: one sheet, no exploded view.
- AOI (176 BOM items): with a balloon on every item the sheet could not be read, so over 40 items subassemblies stay whole and 40 get
  a balloon; Checks lists how many have none. Click to complete drawing 86 s.
- Material column of the made parts: empty here, a STEP from disk has no Fusion materials.

## 2026-12-22 · FH-200, PRT-0047 mount, AOI · first-time engineer walk (ADR-192, ADR-193, ADR-195)
- Engine: XQ, exact, visible, tangents dashed. Machines: work PC in Fusion (hardware graphics card), cloud (software depth picture).
- Images: `renders/2026-12-22-first-time-engineer/`.
- Work Fusion, click to sheet: mount 11 s, fuel hanger 21 s, AOI (788 pieces) 169 s, its model views 56 s more.
- Found and fixed: a double-clicked view landed on other views; the mount's LEFT view lost 5 mm of its boss side and the AOI's
  RIGHT view a piece of its handle's lower edge; time stamps as maker numbers in the AOI's parts list.
- The mount was the hardware card (ADR-193). The handle was not: a screw behind it, inside the box, took the edge away (ADR-196).
- After ADR-196, front, right, left and top of FH-201, the mount and FH-200: the same lines as before. AOI on the work PC: RIGHT
  view gains 46 mm of lines, the handle's lower edge runs whole (114 to 217 mm, before 114 to 115 and 152 to 217).
- ADR-198: the handle's top edge missed 11 mm (two handles behind each other). Work PC after: whole, with both ends closed; RIGHT gains
  35 mm of lines, FRONT 12 mm. FH-201, the mount and FH-200, 5 views each: total line length the same within 1 mm.
- ADR-199, FH-200 in the cloud browser: section, dragged detail, undo and redo across sheets, exploded view, 3D explode, PDF (3 pages).
  No drawing lines changed; only how the tools and Undo behave.

## 2026-12-22 · FH-200, AOI · balloons on sections and details, detail speed (ADR-188, ADR-189)
- Work PC, engine XQ, exact, visible (one detail of each set also hidden dashed), fresh caches. Old code `68ba6ea`, new `4ee696e`.
- Lines: 8 full views and 24 details, old against new: 32 of 32 the same.
- Detail times, old to new (s): FH-200 1.4 to 10.5, now 1.4 to 8.2 (first trimetric one 9.6 to 5.9); AOI front 17.0 to 11.5,
  23.3 to 19.8, 23.2 to 20.9; AOI right 5.6 to 5.3, 5.8 to 4.7, 8.3 to 7.2; AOI trimetric 6.9 to 6.3, 26.3 to 21.9.
- Balloons by click named the right part on every try: FH-200 section (4 parts shown) and detail, AOI section (195) and detail.
- AOI trimetric: the leaders of 146 and 159 no longer run over the right view. FH-200 and FH-201 sheets: no leader warnings, as before.
- Left: the biggest AOI details still take about 20 s, spread over meshing, edges and tidying; no single slow step remains.

## 2026-12-22 · FH-201, FH-200, AOI · the editor used as a first-time engineer (ADR-190)
- Run folder: `renders/2026-12-22-first-time-engineer/` (before-after pairs). Cloud container (4 cores, 15 GB, software GPU). Engine
  XQ, exact, visible, sheet B. Real editor in Chromium; nothing saved.
- Fixed: a view and an old dimension selected together; no own text or tolerance on a hole callout; a detail's title over the title
  block; Checks blind to views on top of each other; a tool's prompt wiped when a view landed.
- Fresh drawings of all three models show no sheet check. Reading the page with the new checks: AOI 0.27 s, FH-200 0.07 s.

## 2026-12-22 · AOI, FH-200, FH-201 · memory while views are drawn (ADR-186), a section, the flange's side holes
- Cloud container (4 cores, 15 GB, software GPU). Engine XQ, visible, sheet B. No pictures kept.
- Memory for one view: AOI 3.4 to 3.9 GB (back, bottom, left), FH-200 back 1.9 GB.
- AOI previews: before, the page was ended by the system at 12.8 GB; after, all eight in 60 s, 10.1 GB at the most.
- AOI vertical section: 137 s in the background, BOM rows could be clicked meanwhile.
- FH-201 front: the two side holes show in bits (seen on PRT-0036). Not an engine fault: in the STEP both M6 holes stop 0.00008 mm
  short of the block's back face, one closed, one open in a D shape. The model needs a through hole.

## 2026-12-22 · FH-200, FH-201, AOI, ASY-0007 · design review of the editor screens (ADR-185)
- Run folder: `renders/2026-12-22-design-review/`. Engine XQ, exact, visible, sheet B. Cloud container (software GPU); ASY-0007
  on the work PC with the read of the Rev B run and sparkCAD staging's own item list (17 items, 0.2 s). Nothing was saved.
- Editor on the AOI (177 parts): opens in 0.4 s once drawn, picks a view in 0.5 s, moves one in 0.6 s, undo 0.3 s.
- Fixed: notes printed over the BOM on the full AOI sheet; BOM rows ran past the panel; the note box covered the panel; the
  COMPANY box was blank on a PC whose company file had no name.
- Defects left: on a full sheet a long notes block may cover part of a view until it is dragged.

## 2026-12-22 · FH-200, FH-201, AOI · first sheet layout, outlines, balloons, arranging, notes
- Folder: `2026-12-22-arrange/` (before-after pairs: top old, bottom new)
- Input: the three STEP test models. Machine: cloud, no GPU. Code: ADR-177, 179 to 182. Settings: defaults, Exact.
- Result: views share out the free width on FH-200 and FH-201; the flange's edge-on outline is heavy all the way (was thin
  and dashed at both ends); FH-200's hidden screw has its balloon on the front view; no leader crosses the SCALE text.
- AOI: 20 of 177 items show in the trimetric and have balloons; the rest are inside, for section and exploded views.
- Defects: on the AOI one leader still passes through a neighbour's balloon (item 159 through 166): no free place nearby.
- Editor walk-through in the browser on FH-200: snap, line up, pick several, move to sheet 2, notes, flags, leader drag; no
  page errors.

## 2026-12-22: views drawn in the background, Detail tool
- Folder: `2026-12-22-background-views/`. Real editor in Chromium on the cloud box (4 CPU, 15 GB), exact lines. FH-200 and the AOI enclosure.
- Result: FH-200 detail: page answers in 0.09 s, lines land after 3.6 s. AOI section: answers in 0.1 s, lands after 149 s; a note
  and a view move made meanwhile took under 0.1 s and stayed. No page errors.
- Not run: AOI exploded view in the browser together with the explode window (the cloud box ran out of memory once).

## 2026-12-22: hole reading and detail views, old code against new (ADR-175)
- Work PC, engine Python 3.13, every line compared. No sheet looks different, so there are no images.
- Hole reading (s, old to new, same answers): FH-201 9.0 to 0.03; FH-200 9.3 to 0.07; AOI holes 34.9 to 6.6, threads 9.5 to 2.3.
- FH-200 details at 4:1 (s, first / from the saved build): front 12.1 to 6.2 / 6.7 to 1.5; right 9.6 to 5.6 / 4.9 to 1.5;
  trimetric 11.1 to 7.3 / 6.2 to 2.9.
- AOI details at 4:1 gain less (s, first): front 18.4 to 18.9 (no gain), 26.4 to 20.8, 28.4 to 22.4; right 6.2 to 5.2. What is left is
  preparing the largest part (about 10 s) and its lines (up to 13 s).
- Lines: AOI, 16 of 16 view and detail sets identical. FH-200, 14 of 16 identical; in the other two, 4 lines differ by at most
  0.000002 mm (rounding, or the same line stored end to start).
- The PC was busy with other programs, so times vary by a second or two.

## 2026-12-22: cut-only tolerance block on a sample plate
- Folder: `2026-12-22-cut-only-block/`. A made-up 6 x 4 x .25 plate, note PROCESS: PLASMA CUT, drawn by the real draft steps in the cloud.
- Result: the block prints CUT FEATURES (PLASMA) ±.030 and no bend rows (ADR-168). Found: the .250 text sits on its own line (BACKLOG, Later).

## 2026-12-21 · a live welded frame and two live 3D printed parts from Fusion Desktop (ADR-160, 161, 168)
- Folder: `2026-12-21-weldment-printed-live/`. Work PC, unsaved scratch designs, read by the SR Drawing button's own steps without the
  vault: a 6-item tube frame (inch), a printed sensor mount (inch, MJF PA12), a printed cable clip (mm, FFF PLA). Exact lines, visible.
- Result: all cut lengths, cut angles and tube sizes match the design; both parts print the ISO 2768-c block for their unit.
- Fixed: clip height 15.86 instead of 16.0 and its ordinates; round parts a hair small (302.59 for 302.6); a countersink callout from
  a chamfer outside the boss; 3/16 weld printed .187; steel pieces of a steel design had no material in the cut list.
- Open: a balloon leader crosses the SCALE text (BACKLOG). The welds shown are examples placed by hand.

## 2026-12-22 · scratch design live in Fusion, FH-201, FH-200, AOI · tapped holes and hidden parts (ADR-172)
- Folder: `2026-12-22-tapped-and-hidden/` (before and after of the scratch plate and assembly). Work PC, Fusion 2707.1.38,
  design closed unsaved; the three test STEPs drawn on the work PC with SR Drawing's own Python, base code against this code.
  XQ exact, third angle, size B.
- Scratch: 8 of 8 tapped holes print thread and tap drill (`4X M6x1 - 6H ↧ 10.0 / ⌀5.0 ↧ 12.0`; before, `⌀5.04`); BOM 6 rows
  instead of 3, balloons only on shown parts.
- FH-201, FH-200, AOI: 2, 1 and 3 sheets, every element the same as before. FH-201 now warns of 2 tilted holes (its two M6
  holes at 25 degrees, seen in the STEP). AOI: 32 tapped holes no longer read as counterbored. No live Fusion read in this part.
- Times on the work PC, first sheet from a new STEP: FH-201 11 s, FH-200 18 s, AOI 63 s plus 26 s to read the STEP.

## 2026-12-21 · two live sheet metal parts from Fusion Desktop · flat pattern read (ADR-158)
- Folder: `2026-12-21-sheet-metal-live/`. Work PC, Fusion 2707.1.38, unsaved scratch designs made with Fusion's own flange tools: a bracket
  with a 90 degree up and a 45 degree down flange, holes, a slot and rounded corners (inch), and a one-flange plate
  flattened from its bottom face (mm). Read by the add-in's own code at 22cd241, drawn there with SR Drawing's own Python.
- Result: blank area matches Fusion's to 1 part in 10 million (14077.2706 against 14077.2697 mm2; 11816.3212 against
  11816.3208). Bend directions, angles, radius and K right in both; seen from below, UP becomes DOWN as it must.
- Found and fixed: the first read failed outright (a point asked for one rounding step past an edge's end), and every
  bend was listed twice (Fusion draws the bend line on both faces).
- Seen: a corner where two of Fusion's default-rule flanges meet fails handbuilt-cad's relief check (rule 86), so it asks.
- Not run: a part with no flat pattern, and one of Daniel's own parts.

## 2026-12-21 · sample bracket · inch tolerance block for 3D-printed parts (ADR-168)
- Folder: `2026-12-21-printed-inch-block/`. Sample bracket (OCP), part type MJF print, inch, XQ exact, third angle, size B, cloud Linux.
- Result: the class c rows print in inches, each on its own line inside the box. The bracket was placed by hand, so the
  trimetric caption touches its view; that is the test's placement, not the block. No real printed part drawn yet.

## 2026-12-21 · FH-201, FH-200, AOI · small centre marks (ADR-167)
- Folder: `2026-12-21-center-marks/`. The three test STEPs (FH-201 with a 2:1 detail view), XQ exact, third angle, size B, cloud Linux.
  Before is the integration branch at PR 205; both sides use the same view lines.
- Result: every cross stays inside its hole, slot end or detail view hole. Nothing else on the sheets changed.
- Found while looking: a hole that nearly fills a detail view had no cross at all (its circle was cut into line pieces). Fixed.

## 2026-12-21 · FH-201, FH-200, AOI, sample bracket · one template with handbuilt-cad (ADR-164)
- Folder: `2026-12-21-view-modes/`. Code 768c910. The bracket (cloud) in all five view modes; the three set models drawn
  on the home PC from STEP and saved views, no Fusion.
- Result: tangent edges dashed in every view, Shaded has no lines, sheets and BOM as before (FH-200 2 sheets, 13.1 s;
  AOI 3 sheets, 45.9 s; no layout warnings). Found and fixed: tangent edges lying on each other read as a solid line.

## 2026-12-21 · FH-201, FH-200, AOI · editor screen and Model views pictures (ADR-163)
- Folder: `2026-12-21-editor-polish/`. The three test STEPs (FH-201 = the flange solid cut from FH-200), a stand-in enclosure and
  the sample drawing. XQ exact, tangents visible, third angle, size B, mm. Editor pages in Chromium at 1900 x 990, cloud Linux.
- Compared: each Model views picture against its placed view, before and after; every tool clicked, with the place of
  every button read before and after.
- Result: no button moved and no page errors. The pictures now show the tangent lines and the full detail of AOI, as placed. FH-200 and
  FH-201 the same. AOI ran without the explode planner (cloud memory limit), so its exploded views were not checked.
- Left: where a tangent edge lies on a rounded box's outline, the sheet draws that outline thin (BACKLOG).

## 2026-12-21 · sample frame WM-201 · weldment (ADR-161)
- Folder: `2026-12-21-weldment/`. Model: a stand-in frame like handbuilt-cad's WM-201 (base plate, two uprights and a
  rail of mitred square tube, two gussets) built with OCP. XQ exact, third angle, size B, inch and mm, cloud Linux under xvfb.
- Result: lengths, cut angles and stock read right for every piece; no layout warnings. The first run read a triangular
  gusset as a mitred bar and weld sizes sat on the reference line; both fixed. No real weldment has been drawn yet.

## 2026-12-21 · FH-201, nine solids of FH-200 and AOI, FH-200, AOI · Dimensions sheet (ADR-160)
- Folder: `2026-12-21-part-dimensions/`. Parts: FH-201 flange and nine solids cut from the two assembly STEPs (drawn in
  their assembly position), a sample plate; both assemblies in full. XQ exact, third angle, size B, mm (AOI inch), home PC
  without Fusion; the sample plate on cloud Linux under xvfb.
- Result: all ten parts built in 1 to 18 s; assemblies unchanged (2 and 3 sheets, no layout warnings). The first run showed
  a size line past the border, tables off the sheet, slot ends listed as holes, piled-up tags, edge breaks as
  dimensions and long leaders; all fixed and redrawn.
- Left: a part drawn in a tilted position has no hole callouts (BACKLOG); its drawing check does not say so yet.

## 2026-12-21 · sheet metal bracket SM-101 · flat pattern sheet (ADR-158)
- Folder: `2026-12-21-sheet-metal/`. Model: handbuilt-cad's sample bracket built again with OCP (folded STEP) plus the
  same part's flat pattern facts; the Fusion read itself is not in this run. XQ exact, third angle, size B, inch and mm,
  cloud Linux under xvfb.
- Result: sheet 1 and the FLAT PATTERN sheet with no layout warnings in both units; without its bend reliefs the part
  prints as a marked draft with both missing reliefs numbered. Editor questions clicked through in Chromium.

## 2026-12-21 · stand-in part, small and large assembly · later-sheet strip, ISO 2768 rows (ADR-155)
- Folder: `2026-12-21-hb-template/` (before / after). Models: the OCP stand-ins of 2026-12-17 (a sheet-template change;
  the hub models were not run). XQ quick, third angle, size B, cloud Linux under xvfb.
- Result: sheet 2's strip is in place; the 76-row BOM's left column holds 54 rows instead of 46; all ISO rows fit the box unwrapped;
  no layout warnings. A view placed low on sheet 2 touched the old tolerance block and is clear now.

## 2026-12-20 · sample sheet · note flag shape (ADR-154)
- Input: `sheet2d.sample.build_sample()` exported with `drawing_editor.exports.export_pdf`, cloud container, 300 dpi.
- Before/after: project files `renders/2026-12-20-note-flag-shape/01-sample-before-after.png`.
- Result: the note flag moved from a triangle (the same as rev marker B) to a flag pentagon that points at its
  leader. Balloons, rev markers and every view line are unchanged. FH-200 and AOI first drafts have no note flags
  (BACKLOG 2026-12-12, ADR-121), so there is nothing to compare on them. Tests: full suite.

## 2026-12-17 · stand-in part, small and large assembly · ISO 2768 block tolerance (ADR-150)
- Folder: `2026-12-17-tolerance-block/` (00 the tolerance box of all five drawings before/after; 01-03 full sheet 1
  before/after for the small assembly, the machined part and the large assembly; `models.py.txt`, `render.py.txt`).
- Input: three stand-in STEP models made with OCP in the cloud (no company files): a bracket with three holes, a
  4-part small assembly (plate, bracket, two pins), a 36-part large assembly (2 sheets). The PCs were offline, so the
  hub models were not used.
- Machine: cloud container (Linux, 4 cores). Before = `feat/claude/drawing-pack` 62ae1a1; after = this branch.
- Result: metric part, assembly and large assembly print `GENERAL TOLERANCES ISO 2768-m`; the part with Part type
  `print_mjf` prints `ISO 2768-c`; the inch part is unchanged. Views, BOM and title block otherwise identical.

## 2026-12-15 · FH-200, AOI, sample · rev markers and New Rev (ADR-148)
- Folder: `2026-12-15-rev-markers/` (before/after sheet 1 of each, the editor with New Rev and markers, the check script).
- Input: the FH-200 and AOI drawing files made 2026-12-11 (`DRAFT-FH200.srdrawing`, `DRAFT-AOI.srdrawing`, real XQ
  view lines; sha256 checked after the copy), the engine's sample drawing. No STEP needed: markers do not change lines.
- Machine: cloud container (Linux, 4 cores), branch `claude/project-thread-nye0oa`.
- Steps per drawing: New Rev A (approved), New Rev B, then a rev-B marker on a balloon, on the trimetric view's centre
  and on BOM row 1.
- Times: 0.05 to 0.11 s per marker (free-spot search over every drawn line and text).
- Result: every marker clear of every line, text, block and the border (checked with the same grid); markers sit by
  their balloon, in clear space in the view, and at the top-left corner of the BOM next to row 1. Editor: New Rev form,
  row shows "(draft)" date, Rev marker clicks placed markers, Save to vault refused while a rev had none.
- Not run: the FH-201 part slot (no part drawing file on hand); the display modes are unchanged by this work.
- Open: none for markers. Seen, not from this work: AOI balloon 130 touches the rev log (an existing layout warning).

## 2026-12-14 · FH-200, AOI · dimension tolerance box and ISO fits (ADR-146)
- Folder: `2026-12-14-small-wins/` (`fh200-fit.png`, `aoi-fit.png`, script `fit.py.txt`). Cloud, 4 CPU, xvfb.
- Steps: smart dimension on the top view's biggest hole, `set_dimension_tol` fit_tol H7 +0.025/0; smart dimension on
  the longest top edge, `set_dimension_tol` fit h9; `agent_render`.
- Results: FH-200 (mm) `⌀19.45 H7 (+0.025/0)`, `73.65 h9`; AOI (inches) `⌀.224 H7 (+.025/0)`, `13.898 h9`. Fixed in
  this run: inch drawings kept the leading zero inside the fit's brackets.

## 2026-12-14 · flange test part, FH-200, AOI · bolt circle, right-click menus, screen-size dots (ADR-145)
- Folder: `2026-12-14-small-wins/` (`bc-0..4` FH-200 editor screens, Chrome via Playwright, `sw.js.txt`;
  `aoi-bolt-circle.png` from `bc_aoi.py.txt`). Cloud container, 4 CPU, `xvfb-run -a`.
- Part: `tests/test_bolt_circle.py` flange (six 8 mm holes on 70 mm): circle 70.000, follows a 12 mm view move, undo
  clears it. FH-200 exact, top view at 200 %: 9 holes of 6.6 picked in the editor, Enter placed a 97.188 circle with
  a radial line through each hole; pick dots and outlines kept their screen size; right-click on the right view and
  on blank sheet showed their menus. AOI quick: four 5.7 corner holes, 431.04 circle, placed in under 0.01 s.
- No defects found.

## 2026-12-14 · FH-200, AOI · agent helpers and MCP server (ADR-144)
- Folder: `2026-12-14-agent-helpers/` (`<model>-1-before`, `-2-after`, `-3-undone` PNGs made by `agent_render`;
  script `run.py.txt`). Input STEPs as in the entry below.
- Machine: cloud container, 4 CPU, `xvfb-run -a`. Code: branch `claude/project-thread-0m9lv0` at PR 4 of the f1a list.
- Steps, all through the MCP server against a running editor: `drawing_render`, `drawing_query` summary, free_space,
  front and top geometry, holes; `drawing_apply` dry run, then the same batch for real (a rich note in the biggest free
  space, a smart dimension on the longest front edge, a hole callout on the top view's biggest circle); `drawing_check`;
  `drawing_render`; one Undo.
- Times (s): FH-200 exact: render 0.5, query 0.01-0.03, holes 9.9 (first read of the model), batch 0.01, check 0.01.
  AOI quick (sheet built in 53.6): render 0.8, geometry 0.05 (2,828 edges, 179 rounds), holes 60.1 (first read, 200
  holes), batch 0.02, check 0.15.
- Results: both batches placed as one undo step (one Undo took the note and dimensions back); dry run left the
  drawing and its next ids unchanged; check clean. FH-200: 120 dimension and a 19.45 THRU hole callout with its
  far-side counterbore. AOI: 433 mm edge shown as 17.047 (the drawing is in inches): geometry sizes are model mm, now
  labelled `model_units` in the answer.

## 2026-12-14 · FH-200, AOI · section view tool (ADR-140) and rich-text notes (ADR-141)
- Folder: `2026-12-14-section-tool/` (10/11 FH-200 before/after, 20/21 AOI before/after; script `render_check.py.txt`);
  editor screens in `2026-12-14-rich-notes/`.
- Input STEPs: `research/_local/out/render-tests/fuelhanger/` and `aoi/` (git-ignored), copied to the cloud, sha256 checked.
- Machine: cloud container, 4 CPU, `xvfb-run -a`. Code: branch `claude/project-thread-0m9lv0` at PR #158.
- Steps through the editor session (same commands as the buttons): base sheet, `add_section_view` straight cut across
  the top view, `add_section_view` stepped cut (two legs) on the front view + `set_section` arrow 5 mm, thick chain,
  `place_text_note` with bold, underline, italic, bullets and symbols, leader snapped to a model edge, `export_pdf`.
- Times (s): FH-200 exact: straight section 5.6, stepped 9.2. AOI quick base 78.6; straight section 34.6 (15.6
  warm), stepped 55.8 (31.2 warm).
- Results: both models: sections A and B cut and hatched, stepped cut has no line at the step, note leader tied to the
  model (FH-200 hole centre, AOI corner), PDF 1 page, no missing glyphs. AOI on one size B sheet needs the right and
  trimetric views removed to fit both sections (layout, not a defect).
- Fixed in this run: `place_text_note` from a script needed `sheet`; the editor session now fills in its current sheet.

## 2026-12-13 · FH-201, FH-200, AOI, RTR V2 · smart dimension picks like SOLIDWORKS (ADR-137)
- Folder: `2026-12-13-smartdim-two-picks/` (one side-by-side picture per model: a row per case, columns after pick 1 /
  after pick 2 live preview / placed; editor logs as JSON; scripts as `.txt`).
- Input: the test STEPs (FH-201 = the flange solid cut from FH-200), `build_step_sheet` Exact Lines, model holes read
  (`vieweng.features3d`). The real editor server and page (library session, no sign-in) in Chromium via Playwright,
  1700x1100 at 2x; real mouse moves and clicks. View: the flat view with the most holes (RTR V2 top view set to 1:16 so
  its holes are big enough to click). Machine: cloud container, 4 cores, branch claude/project-thread-4m6z0g.
- Cases: a plain edge alone (status asks for a second pick, no preview; Esc undoes it), a hole alone (its callout
  previews on the pointer, a click places it), hole to hole, hole from a corner, hole from a wall, two lines (angle).
- Results (placed): FH-201 9X-type callout ⌀19.45 THRU / ⌴ ⌀30 ↧ 0.4 FAR SIDE, 71.06 centre to centre, 46.31 from a
  corner, 43.41 square to a wall, 90° angle. FH-200 same callout, 71.06, 62.84, 16.61. AOI (inches) ⌀1.094, 7.756,
  9.705 from a corner, .787 from a wall. RTR V2 28X ⌀5 THRU, 1250, 1258.43. No page errors; Esc with nothing picked
  stops the tool on every model.
- Found and fixed in the run: on AOI the corner sat on the view's frame edge and a click a hair outside the frame
  picked nothing; a pick now also looks just outside the frame (`smartdim._pick`).
- Not shown: an odd angle (none of the four flat views had two straight edges meeting at other than 90°: the tests
  cover 63.4° / 116.6°), arc conditions (tests: 22 near sides, 38 far sides).

## 2026-12-12 · FH-200, AOI · balloons on parts + hide/show and named explode states (ADR-131)
- Run folder: `renders/2026-12-12-balloons-states/`. Engine: editor in Chromium with no screen (SwiftShader) on the cloud
  box (4 CPU, 16 GB), branch claude/project-thread-vtliso. Drawings: one B sheet with a BOM made from the STEP's
  part names (FH-200 9 rows, 12 solids, 1:1 and 1:2; AOI 166 rows, 1,087 solids, 1:8).
- `fh200-balloons.png`, `aoi-balloons.png`: "Add balloons", parts clicked in a trimetric model view and an exploded
  view. FH-200 10 balloons, AOI 12; every number matched the part's BOM row. Click: FH-200 about 0.1 s; AOI 0.3 to
  0.5 s after a 10.6 s first read of the exploded view.
- `fh200-x3d-hidden.png`, `aoi-x3d-hidden.png`: 3D explode window with one part hidden (FH-203 saddle / AOI Lid).
- `fh200-states.png`, `aoi-states.png`: state saved from the window, a second view placed from the state, the state
  edited (o-ring / Main Shell hidden too): both views redrawn (FH-200 17 s, AOI 160 s with `SRDP_VIEW_WORKERS=2`).
- Defects: a bubble can sit inside an o-ring's hole; on thin parts a click near an edge can pick the neighbour. AOI
  with 3 view workers ran the box out of memory (peak 14.4 GB; the browser was killed), BACKLOG 2026-12-12.

## 2026-12-12 · FH-201, FH-200, AOI, RTR V2 · dimensions tied to the model, smart dimension, units, model change (ADR-135)
- Folder: `2026-12-12-dims-anchors/` (sheets, before/after, editor screenshots; scripts as `.txt`).
- Input: the test STEPs (FH-201 = the flange solid cut from FH-200). Sheets: `build_step_sheet`, Exact Lines.
  Dimensions: `smart_dimension` (a long edge, a diameter, a centre distance) on the view with the most circles,
  then `set_view_scale` on that view. Model change: FH-201 edited with OCP (a 5.79 hole filled, one 6.6 hole moved
  4 mm, one 6.6 hole filled), then `update_views`. Editor: the real server and page (library session, no sign-in),
  Chromium via Playwright, 1600x1000. Machine: cloud container, 4 cores.
- Build times (s): FH-201 11 (holes read 11), FH-200 25, RTR V2 107, AOI 102 to 150.
- Two scales, values unchanged and dimensions on their edges: FH-201 1:1 -> 2:1 (43.69, ⌀5.79, 9X ⌀6.6 THRU / ⌴ ⌀12
  ↧ 2.8 FAR SIDE); FH-200 sheet -> 1:2 (73.65, ⌀14.68, 21.84); RTR V2 -> 1:16 (2656.93, ⌀12.98, 31.31); AOI -> 1:4
  (13.898, ⌀.224, 2.418). The AOI STEP is written in inches (CONVERSION_BASED_UNIT 'inch'), so its drawing is in
  inches; RTR V2 is cm, drawn in mm.
- Model change (FH-201): filled hole's diameter = lost (orange in the editor, Drawing checks, Save to vault
  refused); moved hole's diameter and the centre distance followed (25.30 -> 29.28); 9X callout became 7X.
- Editor: hover names the target (hole callout); hole callouts, a centre distance, alternate inch unit
  (25.30 [.996]) placed; the top view at 1:2 kept every value; the banner's Update views drew 4 views again.
- Found and fixed in the run: the hole reader in a thread crashed the test run (now a spawned process); a single
  near-vertical edge was measured across (0.09 on RTR V2), now along itself; a click on a long edge picked a short
  piece lying on it, now the longest of equally near edges.
- Open: the add-in still makes a new drawing on a changed design (BACKLOG); text spots chosen by the scripts
  overlap some lines (an engineer drags them).

## 2026-12-12 · FH-200, RTR V2, AOI · BOM locked to the part files, MFR P/N edit + reset, model-change refresh (ADR-134)
- Folder: `2026-12-12-bom-lock/` (36 screenshots, scripts `make_read.py`, `build.py`, `shots.py` as `.txt`).
- Input: the three test STEPs; occurrences.json from each STEP's solid names and test part-number records (made parts
  PRT-0101.., two bought parts with a test maker number), as SR Drawing hands over. Variant b = the model after a
  change: one description, one material, one part removed, one more copy of a bought part with a revised maker
  number, one new part. Drawings: `generate_sheet.generate` (Exact Lines). Editor: the real server and page with a
  stub Engineer sign-in, driven by Playwright (Chromium, 1700x1000 @2x). Machine: cloud container, 4 cores.
- Build times (s): FH-200 29, RTR V2 87 (2 sheets), AOI 114 (3 sheets, 166 rows).
- Results, all three: every cell shows "locked" in the BOM item panel; the editor has no command that changes a locked
  cell (`edit_bom_row` is not an editor command; the engine refuses locked fields). MFR P/N typed: blue * on the sheet
  and in the list; right-click menu Edit MFR P/N / Reset to linked; reset brings the part's value back. Reopened beside
  variant b: 3 changed rows tinted orange (fields named), 1 new row green at the end, 1 removed row listed with its
  balloon removed, item gaps closed, typed MFR P/N kept while the part's value changed; Mark checked clears a flag.
- Open: views are not redrawn from the new model on reopen (SPEC step 8 views, BACKLOG 2026-12-12).

## 2026-12-12 · FH-201, FH-200, AOI, RTR V2 · first-draft auto layout from handbuilt-cad (ADR-121)
- Folder: `2026-12-12-auto-layout/` (before/after side by side per model, after PDFs, run scripts).
- Machine: cloud container, 4 CPU, `xvfb-run -a`, cadquery-ocp 8.0.1.1 + vtk. Initials DG from the setting.
- Code: before `1ded19a` (feat/claude/drawing-pack); after this branch.
- Times (s, whole button step, cold cache): FH-201 13.3 -> 19.3 (hole finder reads the STEP again, about 5 s);
  FH-200 19.8 -> 14.7; AOI 126.5 -> 84.7.
- RTR V2 (STEP from the work PC, gz sha256 6b77c04a...): 126.3 -> 91.7 s cold.
- Balloons on sheet 1 (placed / overlaps / crowded / crossings): FH-200 8/0/1/9 -> 8/0/0/0; AOI 18/0/1/36 -> 20/0/0/0;
  RTR V2 52/0/23/376 -> 53/0/9/0 (the 9: tips under 2.4 mm apart on the small carriage parts at 1:20).
  Layout warnings (DRAWING-RULES 13a): 0 on all three.
- Results: FH-201 is a part drawing (no BOM or balloon), overall dims 120 / 37.8 / 120, four hole callouts, centre
  marks; FH-200 and AOI get reference overall dims in parentheses; BOM names COMPOUND and `=>[0:1:1:7]` gone; DRAWN
  filled, REV and APPROVED BY blank.
- Defects left: FH-200 item 6 hidden in the trimetric (no balloon); FH-201 off-axis side holes get no callout;
  CBORE / CSK printed as words; RTR V2 still has 9 crowded tip pairs on the carriage.
## 2026-12-12 · FH-200, RTR V2, AOI · 3D explode window (ADR-129)
- Folder: `2026-12-12-explode-window/` (per model: 1 sheet before, 2 window, 3 dragging, 4 after drag, 5 sheet after).
- Input: FH-200 STEP (1:2), RTR V2 servo STEP (1:10), AOI enclosure STEP (1:10). Code: sr-drawing-pack
  claude/project-thread-vtliso c08a79f. Machine: cloud, 4 CPU, software GL (swiftshader), Chromium via Playwright.
- Steps: place the first exploded card, open "Edit explode in 3D…", click a part near the centre, drag up, Done.
- Times: window open FH-200 5.0 s (12 parts), AOI 4.8 s (1087 parts); drag frame FH-200 100 ms, AOI 484 ms
  (software GL; a PC GPU should be far faster); Done redraw FH-200 7.9 s, RTR 98 s, AOI 70 s.
- Result: block pick (RTR: 29-part frame block lifted 1137 mm), step added per drag, lines follow, sheet redrawn.
- Open: redraw of a big model takes 1 to 2 min (runs in the request; BACKLOG background place); RTR at 1:10 overruns
  the B sheet (test scale, not a defect).

## 2026-12-12 · FH-201, FH-200, AOI, RTR V2, logo jig plate · line tidy (ADR-122), before/after
- Folder: `renders/2026-12-12-line-tidy/` (`<model>-<mode>-compare.png` whole sheets, `z-*.png` zooms, `z-logojig-dxf.png`).
- Machine: cloud container, 4 CPU, `xvfb-run -a`. XQ exact; modes visible, hidden_dashed, shaded (RTR V2 visible only;
  wireframe is not tidied). Before = PR #115 head `7419ef5`; after = `claude/project-thread-pqipb9`.
- Loose ends (4 views): FH-201 350 → 17, FH-200 1,205 → 21, AOI 2,272 → 108, RTR V2 4,022 → 27.
- Lines per sheet: FH-201 548 → 290, FH-200 1,687 → 1,080, AOI 6,839 → 3,875, RTR V2 15,809 → 5,502.
- Logo jig views DXF (plate 352 x 373 x 6.35 mm, hub model, exported read-only): loose ends 58 → 0.
- Times (s, sheet): FH-201 11.0 → 9.3, FH-200 14.2 → 10.9, AOI 71.0 → 38.1 (first run cold), RTR V2 45.3 → 34.5.
- Seen: FH-200 trimetric groove lines no longer broken; FH-201 top doubled tangent loop gone. Left: FH-200 top o-ring
  outer rim still shows short gaps where it pinches against the next line (real visibility, not loose ends); hidden
  lines are not tidied yet (BACKLOG).

## 2026-12-12 · FH-201, FH-200, AOI, RTR V2 · view speed: reuse and same-math speed-ups (ADR-124)
- Folder: `2026-12-12-view-speed/` (each model: front/top/right/trimetric in hidden lines removed, hidden lines
  visible and wireframe, drawn from the engine's lines).
- Input: same four STEPs as the stray-lines entry below (sha256 FH-200 e4b4c5d1, AOI 8c4f6e4b, RTR V2 gz 6b77c04a;
  FH-201 cut from FH-200). Machine: cloud container, 4 cores, software GL under xvfb, one model at a time, fresh cache.
- Code: before = `claude/project-thread-vlq8hm` 7419ef5 (PR #115); after = `claude/project-thread-xhy5y5` (ADR-124).
- Run per model in one process (like the editor): 4 views exact cold; the 4 views in hidden lines visible, wireframe,
  shaded; one view added (front, hidden lines visible) with the build in memory, after memory is cleared, and drawn
  fresh (reuse off).
- Same lines: every line of every run compared as text: FH-201 5,562, FH-200 21,521, RTR V2 373,232, AOI 891,628, all
  identical. Line renders before and after are pixel-identical.
- Times (s, before to after): AOI 4 views 59.9 to 34.7, hidden visible 89.9 to 40.1, wireframe 60.5 to 32.4, shaded
  59.5 to 35.8, new view 26.8 to 18.3, view drawn before 26.8 to 0.2 (0.5 from disk); cold whole run 156.2 to 126.3
  (43 s of it the STEP read). RTR V2 4 views 37.7 to 35.6, hidden visible 49.0 to 41.1, new view 30.5 to 26.8, view
  drawn before 30.5 to 0.03. FH-200 4 views 12.1 to 11.9, view drawn before 3.3 to 0.01. FH-201 10.2 to 10.0, 1.9 to
  0.00. Draft quality one new front view: AOI 12.1 (exact 13.3), RTR V2 11.5 (exact 23.0).
- Open: a brand-new exact view on a big assembly is not yet "live" (BACKLOG 2026-12-12); re-time on Daniel's PC.
- Tests: 644 passed, 2 skipped (full suite, `tests/test_xq_view_reuse.py` new); `tools/check.py` PASS.

## 2026-12-12 · FH-200, AOI, RTR V2 · Exploded views on the sheet (ADR-123)
- Folder: `renders/2026-12-12-exploded-views/`: `<model>-modes-grid.png` (the "Exploded" view in hidden lines removed,
  hidden lines visible, wireframe, shaded with edges; Simple lines), `fh200-lines-*.png` (Exploded and Exploded every
  part with Simple, All and Off lines), `aoi-views-*.png` (every part; Jetson AI controller; FluidNC 6Pack driver,
  All lines), `rtr-views-*.png` (every part; Z assembly; gantry; X carriage, All lines), the PDFs, `run.log`,
  `editor-fh200-*.png` (the editor in Chromium: cards, placed view, All lines, one hand line) and `ui-check.js.txt`.
- Method: `dev/exploded_demo.py <step> <plan.json> <out.pdf>`; plans from sparkCAD's planner (IAP dev 850c31b, built
  with `tools/explode_bundle/build.sh`) run with Node on the engine's copy (`dev/explode_plan.cjs`). XQ exact,
  trimetric, tangents visible, small parts 2 %. Machine: cloud container, 4 CPU, `xvfb-run -a`. Code:
  `claude/project-thread-vtliso`.
- Times: copy FH-200 1.6 s, RTR V2 91 s, AOI 103 s (first open only, cached); plan FH-200 1.5 s (12 parts), RTR V2
  20 s (131), AOI 85 s (1,089); views: FH-200 4 modes 20 s, AOI one view 66 s cold (122 s before the repeated-solid
  build was used for moved solids) and about 25 s with its build cached, AOI 3 group views 130 s, RTR V2 4 modes 79 s.
- Result: every part moves along model axes; smart lines run from each part's home to where it lands, in thin chain
  lines; subassemblies move as blocks in "Exploded"; group views show only their parts.
- Defects / leftovers: smart lines are drawn over parts (no break where a part hides them); FH-200 wireframe shows
  the clamp with broken arcs (check against the assembled wireframe view); RTR V2 "Exploded" only moves the motors
  out (the frame and gantry stay, as in the sparkCAD viewer); demo fit picks small scales (AOI 1:10).

## 2026-12-12 · FH-201, FH-200, AOI · Model views panel (ADR-120)
- Folder: `renders/2026-12-12-model-views/`: `<model>-panel.png` (the panel, all 8 standard views + one custom view),
  `<model>-editor-placed-and-projected.png` (whole editor), `<model>-sheet2.png` (sheet 2 only).
- Steps (real mouse, Playwright Chromium): open the editor with the model, wait for the panel, + Sheet, sheet scale
  (FH-201 1:2, FH-200 1:6, AOI 1:8), drag FRONT onto sheet 2, Make a projected view left, right, above, below, drag
  ISOMETRIC and the custom view "FRONT-LEFT 3/4" (a Named View camera from -X -Y, up Z). Scripts: `prep.py.txt`,
  `shoot2.js.txt` in the folder.
- Machine: cloud container, 4 CPU, `xvfb-run -a`. Code: `claude/project-thread-2f978c`. XQ exact, hidden lines removed,
  tangents visible.
- Background panel (5 views drawn, 4 reused from sheet 1): FH-201 11 s, FH-200 16 s, AOI 82 s with ADR-119 merged
  (98 s before; a cold build each time, since the first sheet was made on the older build tag; it never
  blocks the editor). After that, every drop and every projected view took 0.05 to 0.2 s (lines from the panel).
- Result: all views on the right sides and turned to line up with the front (left mirrors right, back mirrors front,
  bottom under the front with its front edge up). No errors.

## 2026-12-12 · FH-201, FH-200, AOI, RTR V2 · exact re-check of doubtful line bits (ADR-125)
- Folder: `2026-12-12-exact-recheck/` (before | after per view per model, removed bits in red; zooms of the FH-200
  rims and pin ends; zooms of the removed bits on AOI and RTR V2; FH-201 sharp 4:1 detail vs today's enlarged one).
- Input: same four STEPs as the ADR-119 run. Machine: cloud container, 4 cores, software GL under xvfb.
- Code: before = `claude/project-thread-vlq8hm` 7419ef5 (ADR-119, merged); after = `claude/project-thread-j6fhtd`.
- Settings: XQ exact, visible, tangents visible, front/top/right/trimetric, views in parallel (default).
- Reference (FH-201, FH-200): OCCT HLRBRep, stray = our line over 3 px from any exact line for over 4 px; missing =
  exact line over 3 px from ours.
- Strays before to after: FH-200 trimetric 3 to 1, every other view 0 to 0; FH-201 trimetric 1 to 1 (the 1 left on
  both is FH-201's fillet tangent arc, visible by three checks; the reference drops it). Missing runs: identical
  before and after on all 8 views (no real line lost).
- AOI and RTR V2 (no reference, too slow): removed bits AOI 7, RTR V2 33, 2 to 21 px each; every one checked with the
  solid classifier along the ray: all behind material.
- Views time (s) before to after: FH-201 8.5 to 11.4, FH-200 10.5 to 15.9, AOI 39.7 to 46.1, RTR V2 38.1 to 43.6.
- Detail prototype (`dev/detail_sharp.py`, FH-201 trimetric, circle r 3 mm at 4:1): 3.2 s, 0.005 mm pixels instead of
  0.023 mm; curves smooth, no breaks.
- Tests: `tests/test_xq_exact_recheck.py` 9 passed.

## 2026-12-12 · FH-201, FH-200, AOI, RTR V2 · stray lines removed, faster views (ADR-119)
- Folder: `2026-12-12-stray-lines/` (before | after side by sides per view, zooms, display modes per model).
- Input: FH-201 (largest solid of FH-200), FH-200, AOI enclosure, PRO RTR V2 Servo (STEPs from the hub test exports;
  RTR V2 from the work PC's viewer bake). Machine: cloud container, 4 cores, software GL under xvfb.
- Code: before = `feat/claude/drawing-pack` 6ee7bd7; after = `claude/project-thread-vlq8hm` (ADR-119).
- Settings: XQ exact, visible (hidden lines removed), tangents visible, front/top/right/trimetric; display modes
  (shaded, hidden dashed, wireframe) on front + trimetric.
- Reference: OCCT HLRBRep exact hidden lines, re-sampled with the fixed S-bend sampler. Stray = our line more than
  3 px from any exact line for over 4 px.
- Stray runs before to after: FH-201 front 1 to 0, top 230 to 0, right 0 to 0, trimetric 31 to 1; FH-200 front 3 to
  0, top 130 to 0, right 5 to 0, trimetric 24 to 3. AOI and RTR V2 (exact reference too slow): none found on zooms.
- Views time (s) before to after: FH-201 11.9 to 8.8, FH-200 14.5 to 10.5, AOI 61.1 to 40.2, RTR V2 46.7 to 32.5
  (3 views at once). AOI whole run 151.9 to 83.0 (after had the STEP read cached: 37.5 s of the gap). One added AOI
  view on a saved build: 61.5 to 15.4.
- Fixed: FH-201 groove drawn as plain circles with loops (now follows the wave); straight shortcuts across S-bends;
  bent arcs past outlines; FH-200 o-ring rib lines; doubled hole rims and edges; end-on tangent stubs. Kept: RTR V2
  counterbore double rings (a first cleanup version merged them; fixed before the PR).
- Open defects: FH-201 trimetric one 0.6 mm arc behind a 0.17 mm fillet; FH-200 trimetric two screw-head rim
  crescents (0.1 mm below the plate face). BACKLOG 2026-12-12.
- Tests: 635 passed, 2 skipped (full suite, `tests/test_xq_stray_lines.py` new).

## 2026-12-11 · RTR V2, AOI, FH-200 · re-time before the v0.1.0 release (ADR-118, ADR-115)
- Code: main `5881253` (PR 109 merged). Machine: work PC RESEARCH-SPARK-ENGR, one job at a time, fresh cache folder per
  model (run 1 cold, run 2 cached), `research/render-tests/thread_proof.py --pcts 2` on the same three STEPs as the
  2026-12-10 runs. Fusion not used, no lock.
- Whole sheet `generate` (s, cold / cached): FH-200 13.9 / 5.6; RTR V2 70.7 / 30.9; AOI 93.9 / 36.7. All under the
  120 s limit. Lines per sheet: FH-200 4,149; RTR V2 20,810; AOI 9,504 (same totals as the 2026-12-10 runs).

## 2026-12-10 · RTR V2, AOI, FH-200 · speed-up of the outline lines (ADR-118)
- Machines: work PC RESEARCH-SPARK-ENGR (Ryzen 7 5700X, 8c/16t) for the "before" numbers; cloud container for the
  old-vs-new equality check. Final "after" numbers on the work PC: see the next entry (run after this PR merges).
- Before, work PC (s, 4 views, cold / cached): FH-200 20.4 / 6.5; AOI 107.4 to 122.2 / 28.1 to 36.1; RTR V2 142.6 to
  151.2 / 51.2 to 57.7. Profile: silhouette arc fitting 51 %, edge lines 22 %, bridge_gaps 11 %. Cause is the code
  (about 100 chains of 100k to 1.2 M points each, run through plain-Python circle/arc fits), not the machine.
- After (cloud, 4 views, same box): RTR V2 252 s to 90 s (front 74 to 28); AOI 117 to 115; FH-200 30 to 38 (noise).
- Result is the same: per-view line lists identical (sha1 of rounded lines) on all 12 views.
- Work PC after (s, whole sheet, cold / cached; fresh cache; one job at a time): commit c745f03.
  FH-200 14.0 / 5.7; AOI 112.5 / 37.0; RTR V2 75.9 / 38.1 (a second cached run gave 31.3). All under 120 s.
  Steps: arc fit (5f410a9): RTR V2 131.4 cold; face-normal cache + copy keys (04afb2b): RTR V2 93.5, AOI 126.4;
  mesh/faces/threads in the worker pool (c745f03): RTR V2 75.9, AOI 112.5.
  Cold stage dict (engine only): RTR V2 read 19.0, mesh 10.2, edges 15.9, views 30.0, total 68.7; AOI read 26.3,
  mesh 36.7, edges 24.5, views 35.3, total 96.5 (mesh and edges overlap in the pool, so they do not add up).
  Lines per sheet: RTR V2 20,810, AOI 9,504 (same totals as before the change).
- Tests: `tests/test_fast_chains.py` plus the full suite.

## 2026-12-10 · Dan's review fixes, section views, RTR V2 cutoff (ADR-114, ADR-117)
- Folder: `renders/2026-12-10-review-fixes/` (project files). Script: `research/render-tests/thread_proof.py`.
  Machine: cloud container, 4 CPU, `xvfb-run -a`. Code: PR 106 branch.
- Dan's marks on the 2026-12-09 proof, fixed: (1) the screw tip and the shank under the head lost their lines (the
  thread filter dropped their end circles): round edges square to a thread stay, the tip gets its outline across
  the major diameter, slanted views draw both ends; (2) the proof's front view mixed hidden lines into a
  hidden-lines-removed sheet: every view is now hidden lines removed; (3) the tapped hole was a detail of hidden
  lines: it is now SECTION A-A, cut on the top view (ADR-117); (4) the AOI top view's stray circle (r 32 mm over the
  round connector): two edges on one round edge joined end to end and folded back, and the arc fit drew them the
  long way round; such a chain now stays a polyline. Gone in `AOI_cutoff_2p0pct_fixed.png`.
- Thread proof: section cut 1.8 s (real threads on 1.8 s), sheet render 0.002 s off / 0.003 s on, parent redraw
  0.5 s. 1 off = Section A-A hatched to the minor diameter with the symbol, Detail B symbol; 2 on = the cut teeth and
  Detail B's real thread; 3 parent changed = Detail B blank "Out of date"; 4 redrawn; 5 forced failure on both
  parents = Detail B and Section A-A blank with the warning.
- RTR V2 (PRO RTR V2 Standard - Servo - Yaskawa + NP015S, exported read-only from the SparkleBots hub, Spark / RTR v2,
  v15, 141 occurrences): cutoff 1 % 20925 lines, 2 % 20844, 4 % 20164; ball screws and rails draw normally at
  all three. Views alone, cached: 80 s (front 46 s, top 11, right 10, trimetric 13). Whole sheet build 193 s here,
  run alone; the cold runs at 1/2/4 % shared the CPU with other jobs (199 to 229 s). Over the 120 s limit: profile
  shows silhouette and arc fitting (fit_arc, bridge_gaps) as the big costs. Re-time on Dan's PC; speed-up is the
  next item.
- AOI 2 % with the fixes: 176 s cold, sharing the CPU with the RTR run (not a clean timing).

## 2026-12-09 · FH-200, AOI · small-part cutoff 1 / 2 / 4 % (ADR-114)
- Folder: `renders/2026-12-09-cutoff/` (project files). Script: `research/render-tests/thread_proof.py <out> --step
  <model> --pcts ...`. Input STEPs: the Dec 2 files from the DansPC clone's `research/_local/out/render-tests/`.
- Machine: cloud container, 4 CPU, `xvfb-run -a`, cold cache per cutoff. Code: PR 106 branch.
- FH-200 (longest side 306 mm): smallest parts are the M4 / M6 screws at 5.0 to 6.1 % (then saddle 15 %). So 0, 1, 2
  and 4 % draw the same (4156 lines) and 7 % turns the screws to outlines (4153). At 1:3 the screws already print as
  outlines through the paper rule (`small_feature_mm` 3 mm), so the sheets look alike. 21 s a sheet.
- AOI (longest side 433 mm): 1 % 9835 lines, 2 % 9507, 4 % 9206 (more small parts drawn as outlines; connectors and
  ball-joint handles keep their outline). Same-machine timing, old code (main 25f80b2) vs this branch, 4 views:
  cold 127 s vs 152 s (read, mesh and edges were 7 s slower from a test run sharing the CPU; views 42 s vs 51 s);
  cached 44 s vs 53 s. First cut was 108 s of views: the thread filter scanned every point for every thread; fixed by
  sorting the points once (front view 38 s -> 11 s). The rest is outline work for the extra small parts (792 at 2 %)
  and the thread filter, about +2 s a view.
- Open: an arc of r 32 mm sits over the round connector at the top of the AOI top view; it is in the old code too
  (not from this change). RTR V2 not run: its model is on the work PC. On Dan's PC the AOI cold run was 108.6 s on
  Dec 6, so +9 s of views puts it near the 120 s limit: re-time there.

## 2026-12-09 · Built-in M6 screw + tapped block · thread symbol, real threads, linked detail views (ADR-114)
- Folder: `renders/2026-12-09-threads/` (project files). Script: `research/render-tests/thread_proof.py <out>`.
- Input: M6x1 screw (head + modeled helical thread) and a 30 mm block with a blind M6x1 tapped hole, made by
  `tests/thread_parts.py` (no vendor files). Front view hidden lines visible, others hidden lines removed, 2:1,
  small_part_pct 0. Detail B (screw) and C (tapped hole) at 4:1.
- Machine: cloud container, 4 CPU, `xvfb-run -a`, cadquery-ocp + vtk from pip, cold cache. Code: branch
  `claude/project-thread-muusyd` (this PR).
- Times (s): whole sheet 3.4; views front 0.42, top 0.42, right 0.69, trimetric 0.64; thread symbol per view 0.008,
  0.009, 0.008, 0.014; sheet render with real threads off 0.0017, on 0.0020; parent redraw after a display change
  0.41. Real threads add no noticeable time.
- Results: 1 off = symbol (thick major, thin minor, end line); 2 on = detail B real thread (60 deg V, crest and root
  lines at 1.0 mm pitch), detail C unchanged (tapped hole is hidden: dashed symbol; real threads there need a
  section, T9); 3 parent display changed, not redrawn = both details blank with "Out of date: parent view changed";
  4 redrawn = details follow; 5 forced failure = blank + warning. Trimetric: screw outline clean, no tooth dots.
- Open: cutoff 1/2/4 % on FH-200, AOI and RTR V2 (needs the models on Dan's PC); detail of a real tapped hole and
  screw from those models.

## 2026-12-10 · Logo jig plate (SparkleBots hub, Ammortal) · arc direction, before/after (ADR-116)
- Why: IAP Soft Goods pilot, wrong-way arcs (9 of 62).
- Model: "logo jig" v2 (Ammortal / Jigs and Tooling; the visible 6.35 mm plate, the PRT-0022 part), STEP exported
  read-only through Fusion Compute; hub untouched. Working copy kept outside the repo.
- Engine: XQ exact, visible, tangents visible, auto scale 1:2.5; views-only DXF (ADR-077) and PDF. Cloud container.
- Code: `4aabe91` (before) vs this branch (after).
- Folder: `2026-12-10-arc-fix/` (DXF TOP before / after, PDF top view before / after).
- Results: before, 62 ARCs in the TOP DXF, 9 of them off the true outline (near-full circles on the wrong side; the
  true outline was taken from a mid-thickness section of the solid, a throwaway script); the PDF top view shows the
  same stray rings. After: 36 ARCs, 0 off the outline, no stray rings in the PDF. The other 26 chains became
  polylines: 9 were the wrong-way near-full circles, 17 are short chains that run out and back and are not one arc.
  Loose ends are unchanged (259 of 266, as IAP found; the closed-outline fix was dropped, IAP rev 2).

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
