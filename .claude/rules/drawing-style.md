---
paths: ["research/**", "docs/RESEARCH.md"]
description: House drawing style for every sheet this repo makes or tests (template, views, labels, dimensions, holes, render modes). Read before making or changing any drawing.
---
# Drawing style (how every sheet is made)

Source: Daniel's instruction of 2026-11-22 (follow the style note), reconciled with DECISIONS. Where this file and
`docs/DECISIONS.md` disagree, DECISIONS wins (its short list counts too; full text: `docs/DECISIONS-ARCHIVE.md`). The engine's own rule list is handbuilt-cad `drawing/DRAWING-RULES.md`.
Before building or answering how a drawing shows, sizes or notes something, look the practice up online (Machinery's Handbook,
the Fusion, SOLIDWORKS and Inventor help, engineering sites, free parts of standards) and put the links in the PR or the
answer. Name a standard only for text you read. Where a source differs, these rules win: say so in one line (DRAWING-RULES 110, ADR-302).

## Sheet and template
- Size B, 11x17 in landscape (431.8 x 279.4 mm). Double border, 8 x 4 zone grid (8..1 across, D..A down).
- Title block bottom right: the company row (logo or name, no PROJECT box: ADR-149), DESCRIPTION, PART / DWG NO., REV, MATERIAL (`SEE BOM` on an assembly),
  SCALE (the sheet scale), UNITS (the model's, ADR-143), SIZE `B (11x17)`, SHEET `n OF N`, DATE (yyyy-mm-dd, the approval date), DRAWN, SOURCE (the STEP
  name), projection symbol (third angle unless the drawing is first angle). Every field filled on a released sheet. REV equals the newest rev-log row (ADR-011).
- DRAWN and BY are a person's initials from the drawing-initials setting, never an agent or tool name. DRAWN
  is filled when the drawing is made; REV, APPROVED BY and DATE stay blank until the vault stamps them at approval, and no
  drawn date prints anywhere (ADR-306);
  every other field is filled (ADR-121). MATERIAL says `SEE BOM` only when the drawing has a BOM.
- Sheet 1: REVISIONS table top right (Rev | Description | By | Date dd/mm/yy, newest 6 rows, Rev A = `Initial`).
  Sheet 2 and on: one thin strip (ADR-155: company, number, REV, SIZE, SCALE, UNITS, SHEET, "see sheet 1" for the
  tolerances and notes), no rev table, no tolerance block. Add a sheet only when it carries content.
- Rev-log rows come only from New Rev in the editor (letter, date, initials filled automatically; description free
  text). Rev markers: triangle with the rev letter, placed with the rev-marker tool New Rev turns on. Never fill the
  rev log from the vault's history (ADR-098).
- No missing rev markers (ADR-148): every rev after A has at least one, old ones stay, each follows what it marks and
  touches no line, text, block or border; Save to vault refuses a drawing with one missing. The row's date is a draft
  until sparkCAD's approval date replaces it; New rev asks sparkCAD for it (ADR-178).
- Every annotation type has its own shape (ADR-154): item balloon = circle, rev marker = triangle, note flag = flag
  pentagon (SOLIDWORKS "Flag Pentagon" note border), its point toward the leader. No two types share a shape.
- Rev type sets the tools (ADR-153): a clerical rev (C.01) is a drawing-only change (no fit, form, function, BOM
  part number, quantity, material or finish change): no rev-log row and no rev markers. A letter rev (New Rev) adds
  the row and opens the rev-marker tool, which the engineer turns on and off as often as needed until sparkCAD
  approves it. sparkCAD refuses Submit when the drawing's and the model's rev letters differ. sparkCAD says which letter a
  change is (ADR-318), and SR Drawing compares the drawing with the released one: a tolerance, thread, process, weld, finish or note meaning takes the letter too (ADR-319). A made part's finish is a note on the drawing, never a box or a field.
  Never let the drawing change or type anything that comes from the model; a new way found goes on `docs/engine/one-rev-test-list.md` with its test. New rev is refused while nothing that takes a letter changed, and a started rev has a Remove button until it is approved (ADR-191).
- Tolerance block bottom centre-left. Notes block bottom left, numbered, upper case.
- Note flags: a numbered flag whose leader tip sits on a thing in a view; its number is a note on the same sheet
  (ADR-098).
- No edge-break, torque or threadlocker note unless Daniel asks for one (edge breaks: DRAWING-RULES 19).
  A note the engineer typed prints word for word (ADR-233).
- DejaVu Sans fonts embedded as subsets. Text 3.0 mm; view and section labels 3.5 mm bold.

## Views
- Display mode per view, switched in the editor, like SOLIDWORKS (ADR-074): **hidden lines removed** (the default:
  visible edges only), **hidden lines visible** (hidden edges added, dashed), **wireframe** (every edge, solid) and
  **shaded with edges** (a shaded picture under the visible edges) and **shaded** (the picture and no lines). Every
  mode projects the edges as they would look in real life: a hidden edge under a visible line is not drawn twice.
  A hidden feature that needs dimensions still gets a section or detail.
- Lines are smooth and continuous and never look like a mesh, whatever the model is (ADR-039). A mesh body is drawn
  from its creases and silhouettes, never from its triangles.
- A change that makes views come out with other sizes or lines raises `VIEW_RULES` in `SRDrawing/sheet2d/viewsheet.py`
  in the same PR, so drawings made before it ask for Rebuild (ADR-264, ADR-298).
- Quality per view (ADR-052, ADR-074): **high** (Exact Lines: exact B-rep edges, visibility from the GPU depth
  buffer, true arcs) or **draft** (Quick Look: a coarser depth picture, no arc fitting, for previews while editing).
  Released files use high quality. Any mode over 2 minutes from STEP to views on any model fails (ADR-051).
- Tangent edges are always drawn, thin and dashed, in every view and mode but shaded, which prints no lines
  (ADR-164, from handbuilt-cad). Hidden lines never turn on by themselves, only by the view's mode. Every option a
  view offers before it is placed stays editable on the placed view (ADR-084).
- Centre marks on every visible hole and on arcs of 150 deg or more.
- Third-angle projection by default: top above front, right to the right, aligned. First angle is a per-drawing
  option (ADR-062, B9a): top below front, right view to the left; the title block names it and draws its symbol.
- One sheet scale, set by the template: the largest standard scale that fits with room for dimensions (ADR-035). The SCALE box of every sheet prints the ratio that sheet is drawn at, never words;
  on a sheet whose views all have a scale of their own it is the first view's, and the others print theirs (ADR-332).
- Labels (ADR-026): default views (front, top, right, left, back, bottom, trimetric, isometric) get no label and no
  scale. A view at another scale, or one the user labels, gets a subtitle. Detail views: letter and scale
  (`DETAIL B  SCALE 3:1`). Section views: cutting line with arrows and letters, label `SECTION A-A`, plus scale if
  different (ADR-035).
- Sections are capped (solid, hatched cut faces); in assemblies parts are hatched in different directions and
  fasteners are not cut.
- A detail view is made only when it carries a dimension, callout or fit.

## Dimensions and holes
- Each key dimension once, in the view where the feature is true size; repeats as `4X` / `(xN)`. No unit suffix.
- Sizes, hole callouts and hole tables only where the feature is parallel to the screen: never on a 3D view (isometric, trimetric, most
  exploded views) or a detail of one, by hand either. The program puts no note or note flag on a 3D view of a part or weldment; one the
  engineer puts there stays, with a line in Checks. Checks lists an angle whose sides run into its view (DRAWING-RULES 49, ADR-302).
- First draft (ADR-121, handbuilt-cad `part.make_part`): a part drawing gets overall width and height on the front
  view and depth on the right view (real sizes), no BOM and no balloon; an assembly gets only overall reference sizes. A dimension whose side is taken moves to the other.
- Dimension style (ADR-218): the value level, in the middle of its line, the line broken 1 mm each side of it; extension lines
  start 1 mm from the measured edge and end 1 mm past the arrow; an overall size takes the side where they cross
  the fewest lines. Two extension lines may cross; one over the part or a dimension line on both sides is listed in Checks (ADR-323).
- One automatic balloon per item once the exploded views have theirs: sheet 1's assembled 3D view and its front, top
  and right views lose the balloons an exploded view has; an item no other view shows goes on the front, top or right
  view, and on the assembled 3D view only when none of them shows it (ADR-218, ADR-227).
- Assemblies: overall sizes as reference dimensions in parentheses (ADR-006). Hole positions and every other
  making size go on the made part's own drawing (ADR-086).
- Block tolerance (ADR-218, handbuilt-cad DRAWING-RULES 58): one simple block on every drawing: `.X`, `.XX`, `.XXX` rows (metric
  `X`, `X.X`, `X.XX`), each value with its row's decimals, angles ±1°, the ASME line. Machined metal, assemblies and a part with no process named start with the numbers CAD programs
  ship (`.XXX` ±.005, `X.XX` ±0.13, ADR-333); every other value is read from the ISO 2768 or ISO 13920 table of the way the part is made. All are locked (`sheet2d/processes.py`, ADR-222); the block names no standard and has no rows by feature. Anything tighter goes on that dimension's own
  tolerance. Any size shows more decimals when the engineer asks, never fewer than the model's (ADR-326, replaces ADR-038 here).
- A size prints the decimals the engineer typed in Fusion, else those of the model's exact number with no zero added (10, .5), else 1 in mm and 2 in inches, sheet metal too (ADR-295, ADR-331). Two features of
  one size typed two ways each print their own. An angle prints up to 2 decimals when that is exact, else the nearest whole degree; a bend radius that is not exact 3 places in inches, 2 in mm. SR Drawing adds
  no decimals and no tolerance of its own; the engineer can add zeros to any one size, never take one away or change a digit, and an agent only when
  asked (ADR-326). Only a bend's allowance and deduction, worked out here, get one more. On an inch weldment a weld size, a root gap and a stock size keep 3.
- An assembly's BOM sits on top of the title block as a parts list (header on top, item 1 under it, `BOM CONTINUED ON SHEET n` under
  the last row, ADR-346) and stops 25 mm under the rev log; the views keep clear of it (ADR-221).
- An exploded view has no `EXPLODED VIEW` caption; only a name the engineer typed prints. A long MATERIAL breaks onto two
  lines before it shrinks. Checks lists a flat face with no size and part-drawing text that names a wire or mating part (ADR-222).
- One dimensioning method per drawing: a part's overall sizes are the far ordinate lines of its Dimensions sheet, not plain
  dimensions on sheet 1 (ADR-221).
- Part drawing's Dimensions sheet (ADR-160): named ordinates from each view's lower left 0,0, one callout per hole size,
  a hole table for 6 or more of a size, slots, OUTSIDE and INSIDE radii (always two callouts). Each distance once; nothing typed, only named.
- A hole in an angled face is sized and placed in an auxiliary view square to that face, `VIEW A` (`sheet2d/auxview.py`, DRAWING-RULES 21c, ADR-305),
  never on a rim a view shows at an angle. It stays whole and its callouts clear when the model changes; 12 mm stay free under its name (ADR-328).
- One leader per hole, and only where its open end shows (DRAWING-RULES 21d, ADR-309). Equal holes or steps on both faces: one callout, `BOTH SIDES`. No view can show it: a section along it
  (`sheet2d/cutview.py`), else Checks lists it.
- Callout text SR Drawing places stands beside the views, not on the part; a length between two edges starts at their ends nearest
  the dimension (ADR-263, DRAWING-RULES 49, 62). A drawing saved before a placement change keeps its look until its next issue
  (DRAWING-RULES 7a): anything placed at draw time needs a mark in the drawing, like `callouts_beside`.
- Every location line runs to its feature: from its centre mark, or 1 mm off its edge, and stops at other words (`sheet2d/ordlines.py`, DRAWING-RULES 62a, ADR-324).
- Drafting practice (ADR-263, DRAWING-RULES 109; `sheet2d/draftcheck.py`): Checks lists text on the part, a longer size inside a
  shorter one, a size given twice, a size on the far side or across the part, plain sizes beside ordinates, a slot with no place,
  a leader that ends on nothing or on another size, text on an angle's text, a snap feature with no detail. It only tells. On an assembly it lists only text over text and a line through a text.
- A whole number prints whole: `50`, not `50.0`, unless the engineer typed or added the zero (ADR-331, replaces that line of ADR-158).
- Sheet metal part (ADR-158): gauge MATERIAL line, the simple tolerance block with its cut and the press brake (ADR-218), and a FLAT PATTERN sheet with ordinates,
  bend table and numbered problems. Its holes, slots and cutouts are sized and placed on that sheet only; the formed views give every size bending makes
  (`sheet2d/formedpart.py`, DRAWING-RULES 80, 81, ADR-304), an angled flange only what the overall sizes and its angle leave open (ADR-320). A bend radius prints once, in the note (ADR-327); bends that differ have theirs in the bend table, and leaders keep off bend lines (ADR-329). A slot is one callout and its centre, a rectangle its four sides and one radius,
  never its use (DRAWING-RULES 81a, ADR-308, ADR-324). Material, thickness and cut process are asked, never assumed; a failing model is
  a marked draft or an as-modeled print, never a vault drawing.
- Sheet metal and weld lines (ADR-313): MATERIAL is the model's own words with the gauge; a standard only for a named grade, a stock tolerance only when every table of the metal agrees. An unread radius prints
  NOT READ, a K the model did not give prints as ASSUMED. Grain arrow, weld process and weld quality print only when the engineer gives them.
- Title block and strip text stays inside its own box, 0.5 mm clear each side, never over its label; it wraps or shrinks only when too long (ADR-241, ADR-258).
- Flat bar (ADR-239): MATERIAL is thickness x width and metal, then `FLAT BAR` and the bar's own standard, never its sheet one;
  no gauge or stock tolerance. Copper takes its radius and K from the model.
- Weldment (ADR-161, ticked by the engineer): the BOM prints as a cut list with stock, length and cut angles read from the
  model, never typed; the simple tolerance block with the weldment values (ADR-218); ISO 2553 system B weld symbols with a size letter (`z`, `a` on mm
  drawings, `s`), on a weldment drawing only; weld notes and symbol key.
- A tapped hole shows the thread symbol, cut or only marked in Fusion; a thread whose start side is unknown gets none (ADR-235).
- Hole callouts in ISO syntax: through holes `THRU`, no depth; tapped holes the thread as Fusion names it; blind holes the real
  thread depth, and the bore's own diameter and depth when it is deeper. Never invent a depth (ADR-034, DRAWING-RULES 21a). A thread
  comes from Fusion's own features, never from a bore's size, and no tap drill is printed (ADR-172, ADR-295). Never
  call a hole slanted, tilted or oval on a drawing, in the editor or in a reply: a hole is called out in the view that looks straight at it (Daniel 2026-12-24, ADR-289).
- The model drives the drawing: change the model or spec and regenerate; never hand-edit a PDF or DXF.

## Balloons and BOM
- The drawing carries its own BOM; every row links to its part in every view (ADR-029). Balloon number = BOM item.
- Every part has a BOM row with a Spark part number or at least a maker's number (Daniel 2026-12-23, ADR-227;
  `sheet2d.bomlink.numberless`). A row with neither is red in the editor, listed in Checks, and stops Save to vault.
- Stainless is the default for every screw, nut and washer; Checks lists another finish (ADR-263, DRAWING-RULES 104).
- A finished sub-assembly is one item and one balloon in its parent (ADR-034).
- Every annotation leader ends in the one filled arrowhead, 3.0 x 1.0 mm, never a dot or a bare end; draw it with
  `canvas.leader` (ADR-239, handbuilt-cad DRAWING-RULES 108).
- Leaders end on a visible line of their own part, never cross linework where avoidable, never overlap.
- Every leader (balloon, note flag, hole callout, text callout) snaps to an edge or vertex and stays attached to it.
  Plain text callouts may have a leader or none (ADR-099).
- Item balloon number = BOM item of the part its leader is snapped to (changes when dragged to another part). Note
  flags keep their first note wherever they are snapped. Rev markers have no leader (ADR-100).
- Thumbnails may live in an external BOM file (ADR-036), made with F3D (ADR-039).
- BOM columns: ITEM, QTY, PART NUMBER, DESCRIPTION, MFR P/N, MATERIAL / FINISH (ADR-088). MFR P/N only for bought
  parts (their Fusion part number); SR Fastener parts show the add-in's universal number and finish. Every cell but
  MFR P/N is locked to the part files (ADR-134). Each column is at least as wide as its bold header.
- Fusion names are `<part number> <description>` (description generic to specific, `BRACKET, MOUNTING, MOTOR`),
  never with a rev, version, copy word or date; blank Fusion fields are filled from the name; a bad name blocks Save
  to vault (ADR-090). SR Drawing works out the new name and the engineer approves it (ADR-169). An old number such as
  `FH-201` gets a vault number, and a part of an imported STEP counts once (ADR-174).
- SR Drawing shows what is in the model. It never assumes a tolerance, a size, a hole's use or anything else the engineer
  decides. What isn't in the model isn't drawn, or the engineer types it (ADR-301).
- Words on screen, in messages and in replies: a part has a part number and a description; "name" only for a file name (ADR-301).
- A process is only suggested, and prints nothing, until the engineer picks it or the description says it (ADR-301).
- Every part is one Part; how it is made is a PROCESS note (ADR-166): the engineer ticks every step or types it, each step is saved on its own (ADR-314).
- The sheet-1 BOM stops 25 mm under the rev log (ADR-221); rows that do not fit continue on added sheets, every row once (ADR-089).
- Balloons go only on parts that show in the view (12 px or more in the ID picture), leader tip on the part's own
  drawn outline, tips 4 mm apart, balloons in the order of their tips so no two leaders cross, clear of captions,
  dimensions and every sheet item (ADR-089, ADR-121, DRAWING-RULES 24 and 27); a balloon is big enough for its number.
- STEP type names (COMPOUND, SOLID, OCC's `=>[0:1:1:7]`) never name a BOM row; the parent's name is used (ADR-121).

## Self-check before showing a sheet
Open every PNG at print scale: hidden lines only in views set to hidden lines visible; no mesh look; centre marks on holes; sections and details lettered;
labels per the rules above; title block filled and REV matching the rev log; rev table and BOM present; BOM,
balloons and quantities agree (count, do not eye); nothing overlaps or leaves the sheet; callouts per the rules
above; no edge-break, torque or threadlocker notes. The engine's `<pdf>.checks.json` says `ok: true`.
