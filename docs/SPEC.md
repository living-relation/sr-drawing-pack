# SPEC

Owner: Daniel. Agents read this file; they change it only after his yes.
Folded in from the old `PLAN.md` and `REQUIREMENTS.md` on 2026-11-20 with his yes. Why each choice was
made is in [DECISIONS.md](DECISIONS.md) (full texts: [DECISIONS-ARCHIVE.md](DECISIONS-ARCHIVE.md), one entry at a time). Test evidence is in [RESEARCH.md](RESEARCH.md).

## Milestones and done criteria

| ID | Milestone | Done when |
|---|---|---|
| M0 | Repo set up | Router role table, DECISIONS, rules, SPEC, STATE, BACKLOG and archives exist in the repo (live state at the repo root, workstation #114; Daniel's yes 2026-11-23, H41). LICENSE committed. A fresh agent in this repo can reach Fusion and knows which skills to load. session-start reports the repo state in 3 lines with no drift. |
| M1 | Editing surface chosen | Done: ADR-024. |
| M2 | First iteration (after M1) | Every item in the M2 list below works on the test assembly. |
| M3 | Later (outline only) | TBD. See the M3 list below. |

### M1: done

The editor is our own (ADR-024), in its own window (ADR-037, ADR-276). Views are exact lines drawn from the STEP Fusion writes (ADR-028, ADR-083).

### M2 list

- Test assembly with sub-assemblies, built with sr-cadlib.
- BOM extraction from Fusion: full tree, indented and parts-only, quantities checked against the model.
- Thumbnails (ADR-003).
- Sheet 1 and continuation templates.
- Generation from an open design and from an .f3d on disk.
- Review step: open every generated drawing, or a pick list in batch mode.

### M3 list

- Auto annotation set: item numbers, hole table, callouts, feature dims, weld marks, center lines and marks.
- Export: PDF. No DXF is made here (ADR-127, Daniel 2026-12-12; supersedes ADR-018's DXF box and ADR-077): the
  machines run on the DXF Fusion exports itself, and a second DXF path could break a cut.
- Port to the Spark Robotic team account on the work PC.

## Requirements (captured from Daniel, 2026-11-19)

### Workflow (Daniel, 2026-11-22, added to SPEC 2026-11-23)

- One click makes most of the drawing: default views placed, automatic dimensions, automatic annotation. Style, sheets, sheet size and views are
  set in the editor (ADR-072).
- The engineer has full control over everything already on the sheet, and adds sheets and detail views as needed
  (Detail tool, ADR-176). A slow view is drawn in the background; the editor never stands still for it (ADR-176).
- The editor has built-in agent help or automation for when the engineer wants help while editing.
- Why: ADR-024. The editor is a separate window opened from Fusion (ADR-037).

### Review rule

- No generated drawing is assumed correct unseen.
- Every generated drawing opens for review: annotate, edit, add views, add or remove sheets.
- Batch mode opens all of them, or offers a pick list of which to open after generating.

### Generation

- Auto insert and auto annotate options at generation time, and in the app per sheet or per view.
- Auto-placeable at generation or per sheet: item numbers, hole table, hole and thread callouts,
  feature dimensions, weld marks, hole center lines, hole center marks.
- Text callouts: plain text placed anywhere, with or without leaders (ADR-099).
- Every leader tip snaps to any edge or vertex in the drawing and stays attached to it (ADR-099).
- Balloon number follows the part its leader is snapped to; a note flag keeps its first note; rev markers have no
  leader (ADR-100).
- Add balloons (ADR-131): click a part in any standard, exploded, section or detail view; the balloon takes that part's BOM item and
  its leader tip stays on the part when the view moves, rescales or re-explodes. Drag the tip onto another part and the
  number follows (ADR-180). In a section only what the cut shows can be picked (ADR-188).
  In an exploded view the whole balloon goes along with its part when the parts stand elsewhere after a Rebuild (ADR-343).
- No line of an automatic balloon runs over another balloon or its line: one that finds no clean place takes one where a single automatic neighbor is in the way, and that one moves on, at a Rebuild too.
  A balloon the engineer placed never does. Checks lists what is left (ADR-292, ADR-345).
- Arranging (ADR-177): views snap and line up, several can be picked at once, and a view moves to another sheet with what is
  tied to it.
- Numbered notes belong to a sheet, and a flag's note is on the flag's sheet (ADR-098, ADR-180).
- The first save to the vault writes rev A and the engineer's initials by itself (ADR-179).

### Views

- Pre-populated views can be dragged and dropped onto sheets.
- A view that lies on the BOM table drags off with the mouse, from a BOM row too; a click there still picks the row (ADR-336).
- Any view can generate projected views. A projected view is a child of the view it came from.
- Children move with the parent. The parent can be dragged anywhere.
- A left or right child, dragged directly, moves only left-right. A top or bottom child only up-down.
- A child shows its parent's scale, display mode and quality, always; sections do too. A sheet's scale is set per sheet and
  moves every view on it by the same number of steps (Daniel 2026-12-22, ADR-209). The SCALE box always prints it as a ratio, and a view at another scale says so (ADR-332).
- The link can be broken by the user. A freed child moves freely, has its own scale and display and can make its own projected views.
- Where views come from (saved model orientations, side panel, never rotating the model in the drawing): ADR-021.
- Model views panel (ADR-120, editor action): the eight standard views (front, top, right, left, back, bottom,
  isometric, trimetric, from the model's origin axes) and the design's own Fusion Named Views, drawn from the STEP by
  our engine in the background when the editor opens with the model; drag one onto any sheet (double-click: sheet
  middle). Any view that looks along one direction makes projected views on all four sides; isometric, trimetric,
  detail and section views make none. A picture shows the same visible and tangent lines as the placed view (ADR-163).
- Editor screen (ADR-163): fixed top bar, tool ribbon, side tabs and bottom bar. Tools go grey, they never move or
  disappear. Icons with short names, help in tooltips. No link lines on the sheet.

### Sheets

- Add or remove sheets.
- Sheet 1 template: full title block and revision table. Only one sheet may use it.
- Continuation template (sheet 2+): one thin strip with company, drawing number, revision, size, scale, units, sheet x
  of x, and a pointer to sheet 1 for the tolerances and notes. No revision table. (Scale: ADR-075; strip: ADR-155.)
- All sheets share one sheet size and change size together.

### Part dimensions (ADR-160)

- A part drawing gets a Dimensions sheet after sheet 1: the views that need it, larger, with named ordinates, hole
  callouts, hole tables, slots, bosses and corner radii, all from the model. Letters of a text get no sizes (ADR-341).
- In the editor a dimension there can be renamed or hidden. A hole that opens only at the bottom, back or left brings that view
  onto the sheet (ADR-244), or onto a second one when the first gets too small to read (ADR-251); a hole no view shows is flagged.
- A hole in an angled face is sized and placed in an auxiliary view square to that face (`VIEW A`, with its arrow and the face's angle in the view it is projected from), never on a view that shows it at an angle (ADR-305).
  A countersink that cuts the edge of that face keeps its callout and the view stays whole. After a change a callout that would lie on another size goes to a clear place; Checks names any text over a turned size (ADR-328).
- A hole prints THRU only when it is open at both ends. Two blind holes drilled toward each other are two holes, each called out from its own side, and a floor of any thickness makes a hole blind (ADR-288).
- Each hole is called out once, in a view that shows its open end. Two equal blind holes on one line, and equal steps on both faces, are said once with `BOTH SIDES`. A hole that no view can show gets a section along it, on a sheet of its own, with its callout. Checks lists a second leader on a hole (ADR-309).
- Save to vault also stops while a view prints "Out of date" in place of its lines; Checks names it with a Rebuild button (ADR-114).
- Save to vault stops while anything prints on the title block, tolerance block, rev log, border, or on a table that is not its own (BOM, hole, cut, bend or weld table, empty cells too, ADR-336), and names it; opening, editing and a draft print stay allowed. DRAWN BY and APPROVED BY print initials only (ADR-289).
- DATE is the approval date. It and APPROVED BY stay blank until sparkCAD stamps them at approval; there is no drawn date. Save to vault never sends a drawing with no DRAWN BY or no Rev A row, and New rev blanks the last approval (ADR-306).

### Weldments (ADR-161)

- The engineer ticks Welded assembly. The BOM table becomes a cut list (stock, length, two cut angles) read from the
  model, the tolerance box holds the weldment values (ADR-218), and the weld notes and weld symbol key are added.
- Weld process and weld quality are typed on the Sheet tab; empty ones print nowhere (ADR-313).
- Weld symbols (ISO 2553 system B) are placed with a tool like Note: arrow on the joint, then the symbol, then its fields.

### Sheet metal parts (ADR-158)

- One sheet metal body in the design: MATERIAL prints the gauge line, the tolerance box holds the sheet metal rows, and
  a FLAT PATTERN sheet is added (ordinates, bend lines, callouts or hole table, bend table; a grain arrow only when the engineer sets a direction).
- Holes, slots and cutouts are sized and placed on the FLAT PATTERN sheet only, with thread, counterbore, countersink and the engineer's own tolerance. The formed views give
  every size bending makes: how far each flange reaches and where it stands. An angled flange gets what fixes its length and place, none twice (ADR-320). A slot is one callout and its centre; a
  rectangle its four sides and one radius; another shape its corners, arc centres and radii (ADR-308, ADR-324). Every location line runs to its feature (ADR-324). A bent part that cannot be laid flat keeps its hole callouts on the formed views (ADR-304).
- The editor asks what the model leaves open: material, thickness, cut process, and bar or sheet when it can be either (ADR-239).
  A standard size is taken only when its printed tolerance holds the model's thickness; Checks lists every sheet metal check (ADR-269).
- A model that fails the checks (reliefs, hole distances, flange, stock size) is flagged: fix it, print a marked
  draft, or draw it as modeled with no tolerances. A hole, flange or relief limit can also be accepted as designed, one
  at a time, with initials and a reason (ADR-255). Only a part with no open problem goes to the vault.
  A part drawing says nothing about what goes into a hole: size as modeled, THRU or depth, and what the engineer types (ADR-315).
- No flat pattern in Fusion: the blank is worked out from the bent model, or the drawing says why it cannot be. With one, the two are compared (ADR-268).
  The sheet names each bend location, says when 0,0 is off the metal and which side it shows, and prints sizes as other drawings do, the bend allowance and deduction one place finer (ADR-273, ADR-295).
  A bend's inside radius prints once, in the note; bends with different radii each have an `R INSIDE` callout on the formed views, and the outside radius never prints (ADR-327).
  Then the bend table gives each bend's own inside radius and allowance, read from the bent model. Hole leaders on the flat pattern keep off bend lines and words (ADR-329).
  MATERIAL prints the model's own words; a radius nobody read prints NOT READ and a K the model did not give is marked assumed (ADR-313).
  Every size prints with the decimals typed in Fusion, else the model's exact number with no zero added, else 1 place in mm and 2 in inches (ADR-295, ADR-331). A place on a flat pattern that depends
  on a bend always prints those normal places. The engineer can add zeros to any one size for a tighter row of the tolerance block; the number stays the model's (ADR-326).
  When nobody can tell the side, the editor asks; until it is stated, bend directions print a dash (ADR-274).

### BOM

- Populated accurately from Fusion, showing all sub-assemblies and parts.
- One row and one balloon for every sub-assembly that is its own file; its parts, bought ones bolted on inside it included, are on its own
  drawing. An older drawing keeps listing every part until the engineer takes the new list in the window after a Rebuild (ADR-317).
  In an exploded view it moves in one piece, its own screws included; "Exploded, every part" takes it apart (ADR-317).
- Columns ITEM, QTY, PART NUMBER, DESCRIPTION, MFR P/N, MATERIAL / FINISH; filled by the N4 rule (ADR-088). Hardware named by type, size and material
  fills its number, description and material from that name (ADR-201). SR BOM's list has the same columns and rules, shows a missing number or
  description in words, and names equal solids under different numbers (ADR-317).
- Every cell is locked to the part files except MFR P/N, which an engineer may type (blue * in the editor,
  right-click Reset to linked). A BOM error is fixed in the model, never on the drawing (ADR-134).
- Reopened beside a changed model, the locked cells refresh, typed MFR P/N stay with their part, balloons keep their rows, and
  added, changed and removed rows are flagged for the engineer to check (ADR-134). The part number tells parts apart, not the name: another number is a new row (ADR-297).
- The list reads down on every sheet: header row on top, item 1 under it, and the next sheet carries on in order. `BOM CONTINUED ON SHEET 2` prints under the last row. A drawing saved
  before that keeps its order until Rebuild (ADR-346).
- Two modes: indented top-level BOM with thumbnails, or parts-only BOM with thumbnails.
- The BOM can be placed on any sheet. On the first generation it stops below the views and continues on added
  sheets until every row is shown (ADR-089).
- Copies can be placed on any sheet and stay linked to the parent BOM.
- Child BOMs are read-only, except rows may be removed, based on the parts visible on the sheet
  where the child was first placed.
- Quantities always match the model. Part visibility never changes the parts listed or their
  quantities in the parent BOM: a part hidden in Fusion stays in it (ADR-172).

### Revision table

- Fully functioning revision table. Model and drawing revision must match.
- New Rev (editor action, ADR-098) adds a row: rev letter, date and initials fill automatically; the description
  cell is free text, editable any number of times. It also turns on the rev-marker tool (triangle with the rev
  letter, as many as needed). The rev log is never filled from the vault's history (comments only).
- No missing rev markers (ADR-148): every rev after A has at least one marker on the drawing; old markers stay; Save to
  vault refuses a drawing with a missing one. Markers follow the balloon, BOM row, note or view they mark and sit
  clear of every line and text. The row's date is a draft until sparkCAD stamps the approval date; New rev
  asks sparkCAD for that date and writes it into the drawing (ADR-178).
- The drawing never has another rev letter than its model, and nothing from the model can be changed on the drawing (ADR-319). A changed shape, material, BOM part number or quantity (sparkCAD
  says so, ADR-318), thread, flat pattern, tolerance, process, weld, finish or note meaning takes the next letter on both; the save stops without it. Layout and spelling go out as the next
  decimal (A.01). Changed words are asked about. A started rev can be removed until it is approved (ADR-191). Every way tried: [one-rev-test-list.md](engine/one-rev-test-list.md).
- Rev format and rules: ADR-011 in [DECISIONS.md](DECISIONS.md).

### Project rules that apply (Custom CAD Designs)

- Drawings are generated from the model, never the other way round.
- Every assembly and every part Spark makes gets a model and a drawing (ADR-086, ADR-334).
- Part models are STEP, usable in Fusion.

## Design lifecycle, steps 1-9 (approved 2026-11-30, ADR-068)

What the user does (on screen) and what runs behind it, from model to new rev. Vault side: the IAP sparkCAD
vault (ADR-079, ADR-102; the add-in's calls: ADR-107). Gaps are marked **GAP**.

Each step is labelled (ADR-072, AGENTS.md "Buttons and workflow"). A step is **not** a button unless its label says
so, and the add-in has one button only:
- **[the one button]**: the SR Drawing toolbar button; one click runs every internal step in order.
- **[internal, not a button]**: runs automatically inside that click, in a fixed order; never its own command.
- **[editor action]**: a control inside the drawing editor, used when the engineer decides.
- **[outside the add-in]**: done in Fusion modelling or in the vault, not by this add-in.
- **[needs Daniel's OK]**: would need a new user-facing command; not built until Daniel approves it by name.

| Step | On screen | Behind it | Source |
|---|---|---|---|
| 1. Design | **[outside the add-in]** User models in Fusion; the model lives in the Fusion hub as a living or prototype file | nothing | ADR-064 |
| 1a. Required Fusion preferences | **[internal, not a button]** At Fusion start, every SR Drawing click and every model that comes to the front, SR Tools puts back the preferences sparkCAD needs (new designs are never Hybrid by default, no automatic save on close, Associative edit in place) without a message; nothing else in the engineer's preferences is touched | Each one is read back from Fusion; one that did not hold stops Save to vault and is named there with where to set it | ADR-211, ADR-213 |
| 1d. A solid beside parts (before 1c) | **[internal, one Yes/No question]** At an SR Drawing click on a design with a part that has a solid of its own and also holds other parts (the design itself counts too): one question names them; Yes puts the solid in a component of its own at the same place, and the names, numbers and step 1c go on from there; No changes nothing | SR Fastener hardware in a plate and bought parts are fine; never on a model not checked out or never saved; until it is put right Save to vault stops and names the part, also one in a linked file, which is fixed in that file | ADR-316 |
| 1c. Parts inside become linked files | **[internal, one Yes/No question]** At an SR Drawing click on a design that holds parts or sub-assemblies only inside its file (SR Fastener hardware excepted): one question names them; Yes saves each as its own Fusion file in the design's folder and links it in at the same place, deepest first; an imported part and the components that only hold it become one file; the finished split is saved in Fusion once; No changes nothing | Never on a model not checked out or never saved; the first failure stops it and is listed; Save to vault stays refused while any is left (ADR-213) | ADR-214 |
| 1b. Vault state in Fusion | **[internal, not a button]** Anyone opens and edits any model. When a vault model comes to the front, Fusion's status bar says PROTECTED and why, or checked out by you. A save over a model that is not checked out to the engineer is stopped, with the reason and the ways on: Save As, check out in sparkCAD, keep working | sparkCAD answers who has the item (`checkout_state`); asked again when a save starts. Fusion saves an assembly together with the parts changed inside it, so each of those files needs the engineer's check-out; their own parts inside someone else's assembly are offered to be saved on their own. No answer: the last one of this session counts, else protected. An SR Drawing click in an item that is not checked out to the engineer makes no drawing and says why (ADR-337) | ADR-202, ADR-203, ADR-219, ADR-337 |
| 1c. sparkCAD strip in Fusion | **[internal, not a button]** A slim panel on Fusion's right opens by itself for a vault model and shows state, who has it checked out, data card, linked documents, last save and the parts others have | It follows the picked part, the part edited in place, else the open model. Reads sparkCAD once a minute; never stops a command; nothing scrolls. One button, only when sparkCAD's rules allow it: Start change (two clicks) or Check out | ADR-215, ADR-220 |
| 2. Get part numbers | **[internal, not a button]** Automatic inside SR Drawing (ADR-072): no button, no list to click | Vault counter hands out PRT / SUB / ASY / CBL / WIR-#### and records who took them; add-in writes them into each Fusion component. Bought and customer parts keep their maker / customer number. Vault unreachable: no number, drawing stays DRAFT. One vault call per kind; if a later kind is refused, nothing is written and the next click uses the numbers already taken for earlier kinds (ADR-207). The numbers are noted per Fusion file, so a design closed without saving gets the same ones again; a design never saved gets none (ADR-207). Nothing is written into a vault model the engineer has not checked out; a copy, and the parts inside its file, get new numbers after one window that shows number and description from Fusion's properties (ADR-203, ADR-219, ADR-337); for the engineer who has the first item checked out it is that item. A number Fusion shares between files is ignored: the design's own note of its vault number counts (ADR-210). An old number in a part's name (`FH-201`) is told to sparkCAD as that part's old number, so a search for it still finds the part (ADR-217) | ADR-058, ADR-064, ADR-073, ADR-203, ADR-207, ADR-210, ADR-217, ADR-337, vault V1 |
| 3. Make drawing | **[the one button]** + **[internal, not a button]** One click on SR Drawing (ADR-072): drawing checks (missing number, description, material; file name `<part number> <description>` with no rev, ADR-090, read from the hub for a linked part; a blank Description stops Save to vault, a bought part's file name without its number or description is a warning, ADR-296; a name that breaks this opens a window with the new name, vault number and suggested description, for the engineer to approve, ADR-169; a made part with no material is asked for it there and Save to vault waits for it, ADR-201; a description or material changed on sparkCAD's Data Card is offered in the same window and written into Fusion on approval, ADR-216, ADR-224; Save to vault never waits for it and the file's own values then replace the card's, ADR-260; the F3D always goes with the STEP, ADR-260; Save to vault stops while any part at any level has neither a Spark part number nor its maker's, and one line names them all, ADR-226; made or bought is read from the part number alone, never ticked, and each save sends sparkCAD the parts counted as purchased for the approver to see, ADR-232; an imported part counts once and an old number is replaced, ADR-174) run automatically and show in the editor; style, sheets, size, views, scales and outputs are set in the editor | After the component list the add-in writes a hidden STEP + sr-export `bom.json` + Fusion's own F3D archive of the design (P10a, ADR-110, sent with every Save to vault); the views are exact lines (XQ) drawn from that STEP, which Save to vault also uses (ADR-083); STEP sha256 = fingerprint; engine draws views (under 2 min), indented BOM, title block from Fusion fields | ADR-028, 029, 051, 052, 056, 062, 083, 110 |
| 4. Review and edit | **[editor action]** Every generated drawing opens in its own SR Drawing window, with no browser (ADR-276); user edits, annotates, adds sheets and views. Only sparkCAD Engineers edit: the editor asks for the sparkCAD sign-in once (the PC remembers it for Fusion and the editor, ADR-212), anyone else (Read-only or no access) gets nothing from the drawing, only a link to sparkCAD (ADR-128, ADR-132) | Editor works on the drawing file, not the PDF. The server decides the level, each time the editor opens; the PC remembers an Engineer's sign-in, so the password is typed once, until Sign out (ADR-212) | ADR-024, 037, 128, 132, 212, review rule |
| 5. Save | **[editor action]** Save | Drawing file written: sheets, views (direction, scale, position), annotations, BOM placement, fingerprint, 2D view lines; PDF exported from it | ADR-059 |
| 6. Save to vault | **[editor action]** Button inside the drawing editor, pressed by the engineer when the drawing is ready (ADR-072): first the Fusion file, part number, description and revision to confirm or edit (ADR-339), then: every part is one Part, how it is made is the PROCESS note on the drawing (suggested from the model, printed once the engineer picks it, ADR-301, edited freely). A bent part and one cut from plate always send Fusion's own DXF, written with the STEP; every other part is made from the STEP, and that list never changes for a part number (ADR-335). Nobody attaches one, and print, sliced, nested and machine files never go to the vault (ADR-311) | Package to sparkCAD (ADR-107): the vault takes the hand-over JSON as is (children, fingerprints, file roles), checks the number, that every file was made from the STEP fingerprint, and that the item is new or checked out to the engineer (a save never starts a change or checks out, ADR-202), and asks only for files it does not already hold; the add-in sends them and the item stays checked out; sparkCAD then opens in the browser on that item (ADR-170); check-in, submit and approval stay in sparkCAD. Refused when the Fusion file is not built the vault's way: a part, sub-assembly or fastener that lives only inside the file (SR Fastener hardware excepted; a multi-body part is one file), a Hybrid design that holds components, a file with configurations, or a required Fusion preference not in place; the window names what to fix (ADR-213). Refused too when any file says another part number or description than Fusion's properties; the file is named (ADR-339), and when a new part number has the same model as an item sparkCAD has already; that item is named (ADR-342) | ADR-060, 102, 105, 107, 109, 170, 200, 213, 311, 335, 339, 342 |
| 7. Approve and release | **[outside the add-in]** Approver (not the author) approves in the vault | Release check for assemblies (every custom child complete, fingerprints match); rev letter per ADR-011; PDF stamped with number, rev, date | ADR-011, 061, vault V5, V8, V-010, V-011 |
| 8. Model changes | **[in the editor]** User changes the Fusion model, saved or not, and clicks **Rebuild** in the open drawing (ADR-298). Clicking SR Drawing in Fusion opens the drawing a design already has, with the new model beside it | Rebuild asks the add-in for a fresh read of the design in front, never of another one; properties, BOM and views follow in one undo step, views regenerate in place (laid out again only where one now lies on another or on a table), a new BOM item gets its balloon; annotations re-attach by geometry (kept, moved, lost), lost ones flagged and blocking Save to vault. The drawing found is this PC's, or sparkCAD's when this PC has none or only an unchanged older one; an editor that has it open takes the new model and keeps unsaved work (ADR-173). Nothing goes from the drawing into the model. A save in Fusion only makes the editor say "The model changed"; Save to vault asks Fusion and stops when the model changed since. On upload the vault marks the old drawing and maker files stale and flags parents "review needed"; approval gives a new rev letter, a drawing-only change a decimal (C to C.01) | ADR-011, 061, 135, 173, 298, vault V4 |
| 9. Open from the vault | **[editor action]** **From vault** beside Open in the editor (Daniel's T4a): pick the item from sparkCAD's list, by number or description (ADR-185; the editor's sign-in, ADR-128), then its drawing, its Fusion model, or both (ADR-303). SR Drawing clicked with no model open, on an empty new design, or on a view-only one, opens this window | **Checked out to the engineer in sparkCAD first (ADR-202): to change.** One sparkCAD call answers its files and hand-over record; the editor downloads the `.srdrawing` and its STEP, checks their SHA-256, and opens the drawing (views redraw from that STEP without Fusion). Fusion opens the newest version of the model's own file. Save to vault (step 6) reuses the record, sends only changed files and leaves the item checked out. Model changes still go through step 8. **Anything else: view only (ADR-303).** The one version sparkCAD gives this engineer (the last checked-in one while the item is under change, else the released rev; sparkCAD decides, ADR-338), from a call that checks nothing out; the model at the version that copy was read from. It says which rev it is and who has it; changes stay on screen: Save to vault is not there, Rebuild and any save over the Fusion file are refused, also after a later check-out, until it is opened from the vault again. Save as keeps a copy. A part saved from inside an assembly's file before ADR-213 has no drawing yet: opening it to change makes its first one | ADR-059, ADR-103, ADR-112, ADR-185, ADR-202, ADR-213, ADR-303, ADR-338 |

- Drawing file: one JSON file, `<part number>.srdrawing`; a draft with no number is `DRAFT-<title>.srdrawing` (ADR-059, ADR-075).
- Exploded views on sheets (ADR-108 Phase 3, ADR-123): sparkCAD's planner runs in the editor on the engine's own
  copy of the model; the view is drawn from the model with the parts moved, smart explode lines Simple / All / Off,
  hand-drawn lines kept over a redraw. The planner ships with the editor as a built copy that names the sparkCAD files
  it holds (W4a); the IAP deploy refuses a release whose copy differs. The engineer edits a placed exploded view in
  the 3D explode window (ADR-129): axis-locked drag adds a step, step list, undo, per-part line picks; hand edits stay
  over a model change. Parts can be hidden there, and a set of steps, hidden parts and line choices saved as a named
  explode state in the drawing; views made from a state redraw when it changes (ADR-131). Save to vault sends the
  states with the 3D copy they were made on; sparkCAD's viewer lists them in its explode picker (ADR-136). **GAP**
  engineer-made groups.

## Interfaces

- Input: the open Fusion design; the add-in writes its STEP, its data file and its F3D (ADR-028, ADR-110).
- Output: the PDF opens without Fusion. DXF is Fusion's own export, not made here (ADR-127). See ADR-013.
- PDM: the app hands files over; the PDM owns numbers, state, approval and revs, and calls the app to re-export with the rev filled in. See ADR-012, ADR-019, ADR-020, ADR-022.
- BOM fields: `part_number`, `description`, `material`, as sr-bom writes them.

## Tolerances and values

- The tolerance block's values come from cited tables, one set for each way a part is made (`SRDrawing/sheet2d/processes.py`, ADR-208, ADR-218, ADR-222).
