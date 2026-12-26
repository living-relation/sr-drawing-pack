# Decisions

Append only. A change is a new entry that names the one it supersedes.
Entry format: ID, Status, Context, Decision, Rejected, Supersedes, Reopen if.

<!-- short list: written by tools/decisions/decisions.py, never by hand -->
## Short list

One line per decision whose full text is in [DECISIONS-ARCHIVE.md](DECISIONS-ARCHIVE.md). Every line binds; where it names a
later decision, the later one wins. Before you change what a line says, read that entry there (search for `## ADR-<number>:`).
The decisions below this list are in full because no test holds them yet, or because they are new.

### Rules that code and a test hold

- ADR-006: A part gets full making sizes, an assembly gets overall sizes only, and the engineer can add any size by hand.
- ADR-011: Revs are A, B, C ... skipping I, L, O and Q; a clerical rev adds .01, .02; a draft has no rev; the app never gives one
  out. Changed in part by ADR-152.
- ADR-026: A view at the sheet scale and a default view carry no label; details and sections keep their letter, and their scale
  when it differs.
- ADR-027: The title block tolerance counts unless the engineer types one on the dimension or hole. Changed in part by ADR-038.
- ADR-035: The sheet scale is the largest standard scale that fits; sections keep their `SECTION A-A` label.
- ADR-037: The editor is its own window opened from Fusion; a new sheet scale keeps the views in place; deleting a parent view
  frees its children. Changed in part by ADR-209.
- ADR-058: Part numbers come from the vault counter and are written into Fusion first; nobody types a number on a drawing. Changed
  in part by ADR-064.
- ADR-059: A drawing is saved as its own editable file (`.srdrawing`); the PDF is an export of it.
- ADR-064: Only made items get a vault number; bought and customer parts are BOM rows with their own number. Changed in part by
  ADR-202, ADR-232.
- ADR-071: SR buttons only on the SR Tools tab, each with its own icon.
- ADR-072: One SR Drawing button; every step automatic; Save to vault in the editor. Changed in part by ADR-083, ADR-207, ADR-298.
- ADR-074: Each view has its own display mode and quality, as in SOLIDWORKS; hidden lines removed is the default. Changed in part
  by ADR-078, ADR-164.
- ADR-075: A drawing with no part number saves as `DRAFT-<title>` and is renamed once numbered; sheet 2 and later show a SCALE
  box.
- ADR-076: The hand-over holds Fusion's AP214 STEP and an AP242 copy made from it. Changed in part by ADR-163, ADR-259, ADR-276.
- ADR-077: The drawing's view quality is the default of every new view; a view's own quality wins. Changed in part by ADR-092,
  ADR-127, ADR-209.
- ADR-082: Initials come from the user's IAP login; the vault stamps them at release.
- ADR-083: SR Drawing draws exact lines from the STEP; the mesh view path is deleted.
- ADR-084: Every option a view offers before it is placed can still be changed on the placed view. Changed in part by ADR-164.
- ADR-088: BOM columns are ITEM, QTY, PART NUMBER, DESCRIPTION, MFR P/N, MATERIAL / FINISH; only a bought part gets a MFR P/N.
  Changed in part by ADR-134, ADR-201.
- ADR-089: BOM continues on added sheets; balloons only on parts that show. Changed in part by ADR-121.
- ADR-090: Fusion file names carry the part number and description, never a revision.
- ADR-092: The engineer picks the part type in Save to vault; SR Drawing sets up its own Python for each Windows user. Changed in
  part by ADR-109, ADR-166.
- ADR-095: Round edges print round: circles, arcs and ellipses stay within 0.005 mm of the true curve on paper.
- ADR-096: Drawings come from solid bodies; mesh-made bodies draw as outlines, modeled threads as the symbol.
- ADR-097: Title block signs DRAWN and APPROVED BY, carries the company logo, and uses the company's saved formats. Changed in
  part by ADR-204, ADR-209.
- ADR-098: New Rev starts the rev log row and the rev marker tool; a note flag points at something on its own sheet; a note
  belongs to a sheet. Changed in part by ADR-099, ADR-100.
- ADR-099: Plain text callouts, with or without a leader; every leader snaps to any edge or vertex. Changed in part by ADR-100,
  ADR-141, ADR-180.
- ADR-100: Every leader is linked to the thing it points at and follows it; rev markers have no leader. Changed in part by
  ADR-154.
- ADR-107: Save to vault talks to sparkCAD through one new call that takes the hand-over record as is. Changed in part by ADR-112,
  ADR-202, ADR-213.
- ADR-108: The IAP planner is the one explode planner; explodes are saved as orthogonal step lists in an explode file. Changed in
  part by ADR-123, ADR-136.
- ADR-109: Save to vault's Part type list is sparkCAD's own list, and the pick is set on the item. Changed in part by ADR-166.
- ADR-110: SR Drawing writes Fusion's F3D archive with the STEP and sends it with every Save to vault. Changed in part by ADR-260.
- ADR-111: Explode lines are simplified by default, big assemblies explode in groups, and the auto explode keeps installed order.
- ADR-112: "Open from vault" in the drawing editor checks a sparkCAD drawing out back into the desktop editor. Changed in part by
  ADR-202, ADR-303.
- ADR-114: Small parts are simplified by size; threads draw as the ISO 6410 / ASME Y14.6 symbol, real threads per detail view;
  detail and section views stay linked. Changed in part by ADR-117, ADR-165.
- ADR-115: The engine release follows IAP's "Engine release contract": version file, version check, pinned release, one hardware
  name rule.
- ADR-116: Arcs turn the way their chain goes. Changed in part by ADR-311.
- ADR-117: Section views are cut from the model and hatched; a hidden feature gets a section, not a detail.
- ADR-118: Long outline chains are judged in numpy and thinned where they are made.
- ADR-119: No stray lines: true fits, smooth-body outlines, a cleanup pass, S-bend sampling; views reuse one build and run in
  parallel. Changed in part by ADR-122, ADR-124, ADR-125.
- ADR-120: Model views panel: every standard view and the design's Named Views, drawn in the background, dragged onto the sheet.
  Changed in part by ADR-163.
- ADR-121: The first draft is laid out the handbuilt-cad way: overall sizes, hole callouts, center marks, balloons on their part's
  line with no crossing leaders. Changed in part by ADR-160, ADR-167, ADR-218, ADR-221, ADR-280, ADR-288, ADR-306.
- ADR-122: Line tidy before drawing: one line per edge, ends that meet, loops that close.
- ADR-123: Exploded views on the sheet from sparkCAD's planner, with smart and hand-drawn explode lines. Changed in part by
  ADR-222, ADR-236.
- ADR-124: Views reuse finished work and run faster with the same math.
- ADR-125: Doubtful line bits are checked again on the true faces; contact lines and fillet curves are kept. Changed in part by
  ADR-165.
- ADR-126: The engine says where the vault stamps REV, APPROVED BY and its date. Changed in part by ADR-306.
- ADR-127: The engine writes no DXF; the shop DXF is Fusion's own export. Changed in part by ADR-151, ADR-311.
- ADR-128: Only sparkCAD Engineers use the drawing editor; sign in once, kept in memory for 12 hours. Changed in part by ADR-130,
  ADR-132, ADR-212.
- ADR-129: The 3D explode window edits an exploded view's steps in the drawing editor. Changed in part by ADR-136.
- ADR-131: Hide/show and named explode states live in the editor first; every part in every view links to its BOM row. Changed in
  part by ADR-188, ADR-340.
- ADR-132: Read-only users get nothing in the drawing editor; they view and download drawings in sparkCAD.
- ADR-134: Every BOM cell is locked to the part files except MFR P/N; a model change refreshes the BOM. Changed in part by
  ADR-227.
- ADR-135: Dimensions and notes are tied to the model; smart dimension tool; units from the model; views updated in place on a
  model change. Changed in part by ADR-137, ADR-167, ADR-172, ADR-221, ADR-288, ADR-295, ADR-298, ADR-302, ADR-326.
- ADR-136: Save to vault sends the drawing's named explode states with their 3D copy; sparkCAD's viewer plays them. Changed in
  part by ADR-147.
- ADR-137: Smart dimension picks like SOLIDWORKS: one pick shows only a feature's own dimension, two picks a distance or angle, a
  live preview, Esc undoes a pick. Changed in part by ADR-319.
- ADR-138: One SR Tools package: SR Export, SR BOM and SR Fastener join this repo; one install switches on all four. Changed in
  part by ADR-225, ADR-317.
- ADR-139: The vault's PDF carries no "DRAFT n, NOT RELEASED" mark.
- ADR-140: The editor draws section views like SOLIDWORKS: cut line tool with live preview, stepped cuts, each cut line's own
  look.
- ADR-141: Rich-text notes with symbols and a model-tied leader, drawn the same on screen and in the PDF.
- ADR-142: The 3D explode window's "Use this angle" and a move-and-rotate handle on parts. Changed in part by ADR-147.
- ADR-143: Title block defaults: units follow the model; DESCRIPTION; one value size; no surface-finish line. Changed in part by
  ADR-150, ADR-155, ADR-218.
- ADR-144: Agent helpers in the drawing editor, and a small MCP server over them.
- ADR-145: Bolt circle centerline, right-click menus on the sheet, and screen-size pick dots.
- ADR-146: A dimension's own tolerance in the editor, including ISO 286 fits. Changed in part by ADR-190, ADR-295, ADR-326.
- ADR-147: Parts never turn in an exploded view.
- ADR-148: Rev markers are never missing, stay on the sheet, follow what they mark; the rev-log date is the approval date. Changed
  in part by ADR-153, ADR-306.
- ADR-149: Title block top row is the company: a logo picture or plain text; no PROJECT box. Changed in part by ADR-204.
- ADR-150: Block tolerance is one industry standard: ISO 2768-1 on metric drawings, the common inch rows on inch drawings. Changed
  in part by ADR-155, ADR-168, ADR-218, ADR-222.
- ADR-153: Rev type decides the rev tools: clerical revs get no row and no markers; the marker tool works only during a letter
  rev; drawing and model letters must match. Changed in part by ADR-318.
- ADR-154: Every annotation type has its own shape; note flags are a flag pentagon.
- ADR-155: Sheets 2 and on carry one thin strip; metric drawings print the ISO 2768 rows. Changed in part by ADR-218, ADR-258.
- ADR-156: SR Export writes a BOM file only for assemblies.
- ADR-158: Sheet metal drawings follow the handbuilt-cad template. Changed in part by ADR-218, ADR-266, ADR-268, ADR-269, ADR-271,
  ADR-273, ADR-281, ADR-282, ADR-295, ADR-304, ADR-308, ADR-313, ADR-319, ADR-324, ADR-331.
- ADR-159: SR Tools updates itself when Fusion closes, the same on every PC. Changed in part by ADR-223.
- ADR-160: Part drawings get a Dimensions sheet with named ordinates. Changed in part by ADR-221, ADR-285, ADR-295, ADR-304,
  ADR-324.
- ADR-161: Weldment drawings follow the handbuilt-cad template. Changed in part by ADR-218, ADR-222, ADR-279, ADR-313, ADR-319.
- ADR-162: Save to vault guesses the part type, browses for files, and shows its answer in the window. Changed in part by ADR-166.
- ADR-163: The editor screen stays put, with icons instead of paragraphs.
- ADR-164: One drawing template with handbuilt-cad: tangent edges always dashed, a plain Shaded mode, rev letters skip Q.
- ADR-165: Detail views are drawn again from the model at their own scale.
- ADR-166: One universal Part; the process is a drawing note. Changed in part by ADR-208, ADR-261, ADR-301, ADR-311, ADR-314.
- ADR-167: Centre marks are a small cross inside the circle.
- ADR-168: Inch drawings of 3D-printed parts print ISO 2768-c in inches. Changed in part by ADR-208, ADR-218.
- ADR-169: SR Drawing renames the Fusion design, the engineer approves. Changed in part by ADR-174, ADR-207, ADR-216.
- ADR-170: Save to vault opens sparkCAD on the item. Changed in part by ADR-202, ADR-259.
- ADR-172: Tapped holes take their thread from Fusion; hidden parts stay in the BOM; tilted holes are flagged. Changed in part by
  ADR-285, ADR-295.
- ADR-173: Clicking SR Drawing opens the drawing a design already has. Changed in part by ADR-259, ADR-298, ADR-338.
- ADR-174: Imported parts count once, every made part gets a vault number, Fusion stays awake. Changed in part by ADR-291.
- ADR-175: Hole reading and detail views may get faster, but no line may change.
- ADR-176: Slow views are drawn in the background; the editor has a Detail view tool. Changed in part by ADR-298.
- ADR-177: Views are arranged as in SOLIDWORKS: snap, line up, pick several, move to another sheet.
- ADR-178: New rev asks sparkCAD whether the last rev was approved.
- ADR-179: The first save starts the rev log and signs it with the sparkCAD user's initials. Changed in part by ADR-275, ADR-306.
- ADR-180: Numbered notes belong to a sheet; a flag and its note are on the same one.
- ADR-181: A tangent edge on the outline is drawn as outline.
- ADR-182: The first views share out the free width; every part gets a balloon where it shows. Changed in part by ADR-218,
  ADR-221, ADR-227.
- ADR-183: The automatic overall sizes follow a changed model.
- ADR-185: The editor: pick from the vault, short prompts, one look.
- ADR-186: Views of a big model are drawn only as many at once as the free memory holds.
- ADR-187: One install guide, and a new PC says at once what is missing. Changed in part by ADR-225.
- ADR-188: Balloons on section and detail views; leaders stay off other views.
- ADR-189: Detail views read a big part's edges in one pass.
- ADR-190: One selection, own text on dimensions, and checks that see the sheet. Changed in part by ADR-289, ADR-295.
- ADR-191: A drawing-only change keeps its rev letter, and every refusal says what to do. Changed in part by ADR-318, ADR-319.
- ADR-192: A double-clicked view goes where there is room.
- ADR-193: A round side keeps its whole outline on every graphics card.
- ADR-194: The edge around a round boss has no breaks, long material names stay readable, a welded name is pointed out. Changed in
  part by ADR-222.
- ADR-195: The window opens at once, and one line fixes every file name.
- ADR-196: A screw behind a part never hides its outline, and a lost part number comes back from the name.
- ADR-197: Fusion asks to save after SR Drawing writes a number.
- ADR-198: An outline of a near part is never pulled back to a far one.
- ADR-199: Tools end cleanly, and Undo shows what it changed.
- ADR-200: Save to vault sends a print of the model's geometry.
- ADR-201: A complete first assembly sheet: exploded view, hardware rows, materials. Changed in part by ADR-205, ADR-218.
- ADR-202: Save to vault needs the part checked out first. Changed in part by ADR-303.
- ADR-203: SR Tools guards a vault model that is not checked out; Save As always works; what is stopped is in ADR-219. Changed in
  part by ADR-219, ADR-337.
- ADR-204: The Spark logo is locked on Spark's own drawings.
- ADR-205: A big assembly gets as many exploded views as it takes for a balloon on every item. Changed in part by ADR-332.
- ADR-206: A dimension goes where its feature can clearly be seen. Changed in part by ADR-302.
- ADR-207: A design keeps the part numbers it was given, saved or not.
- ADR-208: A tolerance block for every process. Changed in part by ADR-218.
- ADR-209: A parent view drives its children; each sheet has its own scale; the title block has a DATE box. Changed in part by
  ADR-289, ADR-306, ADR-332.
- ADR-210: A part number Fusion shares between files never changes a vault part's own number.
- ADR-212: The PC remembers the sparkCAD sign-in, so the password is typed once.
- ADR-213: Save to vault takes only a file built the vault's way; the preferences are put back silently.
- ADR-214: One question turns the parts inside a file into linked files of their own.
- ADR-215: A "Work in sparkCAD" strip in Fusion shows the vault's card for the part in front. Changed in part by ADR-338.
- ADR-216: sparkCAD's description drives the Fusion file. Changed in part by ADR-260.
- ADR-217: A part's old number goes to sparkCAD when it takes its vault number.
- ADR-218: handbuilt-cad's new drawing style: value in a broken dimension line, the projection box under the tolerances, one
  simple tolerance block, no balloons on the assembled view. Changed in part by ADR-227.
- ADR-219: Fusion stops only the save over a vault model that is not checked out. Changed in part by ADR-337.
- ADR-220: The sparkCAD strip starts a change or checks out, by sparkCAD's own rules.
- ADR-221: More of handbuilt-cad's template: inches to 2 places, the parts list on top of the title block, overall sizes as
  ordinates, SIZE in hole tables, asking how a part is made, the weld table, a sheet size list. Changed in part by ADR-222,
  ADR-229, ADR-279, ADR-281, ADR-282, ADR-295, ADR-301, ADR-314.
- ADR-222: handbuilt-cad 0104 to 0108 and the next editor items: tolerance block values from ISO tables, no caption under an
  exploded view, a check for a face with no size, labels that name a wire, a long MATERIAL on two lines, views laid out again
  after a sheet size change. Changed in part by ADR-228, ADR-333.
- ADR-223: An SR Tools update no longer waits half a day for a drawing editor nobody is looking at.
- ADR-224: A material changed on sparkCAD's Data Card is set in the Fusion part. Changed in part by ADR-260.
- ADR-225: One setup file for an engineer's PC instead of 14 typed steps.
- ADR-226: No part goes to the vault without a part number.
- ADR-227: No BOM row without a number; one automatic balloon per item; Checks lists a rounded corner no view draws. Changed in
  part by ADR-269.
- ADR-228: After a sheet size change, what the layout does not place keeps its corner. Changed in part by ADR-231.
- ADR-229: The flat pattern's hole table carries SIZE when it fits in one piece.
- ADR-230: The add-in asks for sparkCAD's own file service first.
- ADR-231: After a sheet size change, a lone view too large for the sheet steps its scale down and is centred.
- ADR-232: Made or bought is read from the part number alone, and every save lists the parts counted as purchased.
- ADR-233: Notes and the company row follow handbuilt-cad's template.
- ADR-234: Checks says where a missing size goes, a new detail moves balloons out of its way, and a project's own naming words.
- ADR-235: A tapped hole always shows the thread symbol.
- ADR-236: A detail of an exploded view shows its explode lines.
- ADR-237: A graphics window that does not open is an error, never a wrong view.
- ADR-238: Checks keeps many missing part numbers on one line and names balloons that touch.
- ADR-239: Every leader has the same arrowhead; parts bent from flat bar are drawn as sheet metal. Changed in part by ADR-313.
- ADR-240: Checks names a step too small to read, and the detail it needs.
- ADR-241: Title block text stays inside its own box. Changed in part by ADR-258.
- ADR-242: No engine release that a server would refuse.
- ADR-243: Real tapped and bent parts: Fusion's default sheet metal rule name does not name the metal, a thread shows on the side
  it starts, a cut-open hole draws its whole circle.
- ADR-244: A hole that opens only at the bottom, back or left gets that view. Changed in part by ADR-247.
- ADR-245: Thread symbols know the cut plane, and a thread on a plain bore knows its side. Changed in part by ADR-247.
- ADR-246: Checks says a missing part number once.
- ADR-247: A view from behind measures from its partner's edges.
- ADR-248: One click adds the detail a small step needs.
- ADR-249: Sizes come from the model's own faces, and Add size in Checks.
- ADR-251: Views from behind get their own sheet when they crowd the first.
- ADR-252: Room for the 3D view, no false crossing, no counterbore 0.0 deep.
- ADR-253: A bore open on one side gets its center. Changed in part by ADR-257.
- ADR-254: Holes that print the same note share it.
- ADR-255: A sheet metal limit can be accepted as designed, by name.
- ADR-256: A tilted hole does not stretch the overall size.
- ADR-257: A bore that a face cuts far open gets its center too.
- ADR-258: Title block text has one size and changes only when it is too long.
- ADR-259: One drawing has one window. Changed in part by ADR-276.
- ADR-260: The file's own description and material win, and the F3D always goes with the STEP.
- ADR-261: One shop file of a kind per item. Changed in part by ADR-311.
- ADR-262: The program that wrote a STEP file is not a maker's number.
- ADR-263: Checks looks at drafting practice, callouts stand beside the part, stainless by default. Changed in part by ADR-302,
  ADR-340.
- ADR-264: A drawing made by an older version says so and offers Update views. Changed in part by ADR-298.
- ADR-265: Round edges at a slant are smooth, closed and at their true size.
- ADR-266: A slanted bend line on sheet metal is placed by both of its ends. Changed in part by ADR-268, ADR-270, ADR-272,
  ADR-315.
- ADR-267: Checks lists text over text and lines through a text.
- ADR-268: The blank is worked out from the bent model when Fusion has no flat pattern, and compared with it when there is one.
  Changed in part by ADR-269, ADR-270, ADR-273.
- ADR-269: A sheet's printed thickness always holds the model; Checks shows the sheet metal checks.
- ADR-270: A flat pattern deleted in Fusion counts as none; a sheet metal read that fails is a line in Checks and stops Save to
  vault. Changed in part by ADR-271, ADR-272, ADR-315.
- ADR-271: The flat pattern sheet says which side it shows, and a click works while Fusion shows the flat pattern. Changed in part
  by ADR-273.
- ADR-273: The flat pattern sheet: 0,0 stays at the bottom-left corner of the blank, every bend location carries its bend name,
  note 1 names the sheets with the formed sizes. Changed in part by ADR-274, ADR-281, ADR-282, ADR-295.
- ADR-274: A flat pattern side nobody can tell is never printed as known. Changed in part by ADR-315.
- ADR-275: Rev A starts only when nothing stops the save; the old form for typing press-in sizes is gone.
- ADR-276: The editor has its own window, with no browser.
- ADR-277: A corner the line tracing cut off by a pixel is drawn sharp.
- ADR-278: The blank from Fusion's flat pattern keeps the most metal.
- ADR-279: Inch weldments print two decimals, weld sizes and stock sizes three.
- ADR-280: Counterbores and countersinks name the face they are cut from, and none is left out. Changed in part by ADR-285.
- ADR-281: Metric drawings print every size with its zeros, one decimal at least; a size with its own tolerance gets the decimals
  that needs. Changed in part by ADR-282, ADR-295, ADR-331.
- ADR-282: Sheet metal prints 2 decimals in inches and 1 in mm, rounded once from the model's own value, a half going up. Changed
  in part by ADR-295, ADR-331.
- ADR-283: Views move off a cut list that is taller than the BOM.
- ADR-285: A hole in an angled face is read like any other and never left out; what no view can size is a line in Checks. Changed
  in part by ADR-302, ADR-304, ADR-305.
- ADR-288: THRU only on a hole that goes through.
- ADR-289: Nothing on the title block goes to the vault; the sign-off boxes hold initials only. Changed in part by ADR-306,
  ADR-336.
- ADR-290: Update views leaves no second callout and no lost centre mark.
- ADR-291: Bought parts are read as they come: a file named by its maker's number, stand-ins, and parts of many pieces.
- ADR-292: A big assembly's first sheet stays readable, and a part goes by its number. Changed in part by ADR-336.
- ADR-293: The BOM's CSV holds text in every column but ITEM and QTY.
- ADR-295: A size prints as it was modeled, with the decimals typed in Fusion. Changed in part by ADR-326, ADR-331.
- ADR-296: File name, part number and description are three separate properties; a blank Description stops Save to vault.
- ADR-297: The part number tells a drawing's BOM rows apart; the name counts only where a part has no number. Changed in part by
  ADR-296.
- ADR-298: Rebuild (Ctrl+B) in the editor brings the drawing up to date with the open model, and never by itself; Save to vault
  stops when the model changed since it was read.
- ADR-299: A picked screw gives its thread's size, and the washer goes in first.
- ADR-300: A press-in part takes the closest PEM size; a hole outside the maker's tolerance gets a warning, never a stop.
- ADR-302: Sizes go only where the feature is parallel to the screen, and drawing practice is looked up first.
- ADR-303: Open from vault opens the drawing, the Fusion model, or both; view only unless it is checked out first. Changed in part
  by ADR-334, ADR-338.
- ADR-304: A bent part's holes are on the flat pattern sheet only, and every bent size is on the formed views. Changed in part by
  ADR-320, ADR-327.
- ADR-305: A hole in an angled face is sized in a view square to that face.
- ADR-306: DATE in the title block is the approval date, and nothing goes out blank.
- ADR-307: A maker's number typed on the drawing goes in the hand-over record too.
- ADR-308: On the flat pattern a slot is one callout placed by its centre; another shape is sized by its corners and arc centres;
  no word says what a cut-out is for. Changed in part by ADR-324.
- ADR-309: Each hole is called out once, where its open end shows; a section for one that no view can show.
- ADR-310: One of our numbers on two parts stops Save to vault.
- ADR-311: A shop file is made from the model in the same save; nothing sliced or nested goes to the vault. Changed in part by
  ADR-334, ADR-335.
- ADR-312: SR Fastener reads the whole hole, wherever it is picked.
- ADR-313: Sheet metal and weldment lines say only what the model or the engineer says. Changed in part by ADR-319.
- ADR-314: A part can be made in several steps, each saved on its own; the tolerance block stays one set of rows with the looser
  value on each. Changed in part by ADR-335.
- ADR-315: A part drawing says nothing about what goes into a hole.
- ADR-316: A part with a solid of its own that also holds parts stops Save to vault.
- ADR-317: One place decides what a BOM row is, and SR BOM reads by it; a sub-assembly that is its own file is one row and one
  balloon.
- ADR-318: A changed material, BOM part number or quantity takes a new rev letter, and sparkCAD says which.
- ADR-319: The model and its drawing never have different rev letters (a decimal is for layout and spelling only), and nothing
  that comes from the model can be changed on the drawing; a save that breaks this stops, never only warns.
- ADR-320: An angled flange gets the sizes that fix its length and place, and none twice.
- ADR-321: This file is the short list plus the entries in full below; a new entry goes at the end in full, and `python
  tools/decisions/decisions.py move` writes the list again.
- ADR-322: An SR tool never writes to a record that another file uses. Changed in part by ADR-337.
- ADR-323: Two extension lines may cross; an overall size over another dimension line is listed.
- ADR-324: Every location line runs to its feature; a rectangle cut-out is its four sides and one radius.
- ADR-325: A part number this vault never gave out counts as none; every vault needs step 0312 before the add-in is used with it.
  Changed in part by ADR-337.
- ADR-326: The engineer can add zeros to any one size, and only zeros. Changed in part by ADR-331.
- ADR-327: A bend's inside radius prints once, in the note.
- ADR-328: A view square to an angled face stays whole and readable after a change. Changed in part by ADR-340.
- ADR-329: On the flat pattern, leaders keep off bend lines and each bend has its own radius.

### Replaced or finished: kept as history

- ADR-001: Architecture. Replaced by ADR-024.
- ADR-002: BOM source. Replaced by ADR-029, ADR-134.
- ADR-004: Export formats. Replaced by ADR-018, ADR-127.
- ADR-005: Name. Replaced by ADR-070, ADR-157.
- ADR-008: Source files. Replaced by ADR-028, ADR-041.
- ADR-014: Release package and data card. Replaced by ADR-022, ADR-032.
- ADR-015: Users and profile. Replaced by ADR-082, ADR-128, ADR-212.
- ADR-016: Decide the editing surface by spikes. Finished.
- ADR-025: Visible edges only. Replaced by ADR-074.
- ADR-030: View quality, fast by default. Replaced by ADR-040, ADR-052.
- ADR-031: Real test design. Replaced by ADR-080.
- ADR-033: Hidden lines never drawn, no per-view switch. Replaced by ADR-074.
- ADR-040: Render modes per view. Replaced by ADR-048, ADR-052, ADR-074.
- ADR-041: ADR-028 supersedes ADR-008. Finished.
- ADR-045: Render mode chosen from results, per model. Replaced by ADR-048, ADR-052.
- ADR-046: More render-test models. Finished.
- ADR-047: Test models from the OneDrive models folder only, for now. Finished.
- ADR-048: Two render modes, named by what they give. Replaced by ADR-052.
- ADR-049: Every method must make working views before the pick. Finished.
- ADR-050: PDM shell STEP skipped for now. Finished.
- ADR-062: Build order. Finished.
- ADR-063: The vault plan lives in the EasyPDM fork. Replaced by ADR-079.
- ADR-066: 3D model viewer for vault items. Replaced by ADR-105.
- ADR-067: Viewer selects, explodes and drags parts. Replaced by ADR-105.
- ADR-068: Lifecycle approved; parallel streams; one coordinator. Finished.
- ADR-073: Numbers taken before a refusal are listed, not hidden. Replaced by ADR-207.
- ADR-078: Tangent edges hidden by default. Replaced by ADR-084.
- ADR-081: Revision marks are placed automatically and stay editable. Replaced by ADR-098.
- ADR-091: How the assembly-plan finder works (ADR-085 step 2). Replaced by ADR-108, ADR-123.
- ADR-101: One explode planner for drawings and the 3D viewer, picked by a side-by-side test. Finished.
- ADR-105: Retire viewer/ and vieweng/glb.py once sparkCAD's 3D viewer covers every use. Finished.
- ADR-130: Read-only users can export the drawing PDF to download or print it. Replaced by ADR-132.
- ADR-152: Rev letters skip I, L and O, matching the vault and the doc control SOP. Replaced by ADR-164.
- ADR-184: Save to vault on an assembly also saves the made parts inside its file. Replaced by ADR-213.
- ADR-272: The side a press-in part goes in is asked, never guessed. Replaced by ADR-315.

### In full below, but changed in part by a later one

ADR-003 by ADR-036; ADR-012 by ADR-020; ADR-018 by ADR-127; ADR-019 by ADR-058; ADR-020 by ADR-065; ADR-021 by ADR-028; ADR-022 by
ADR-032; ADR-024 by ADR-037, ADR-072; ADR-028 by ADR-029; ADR-029 by ADR-156; ADR-032 by ADR-043, ADR-056; ADR-034 by ADR-086,
ADR-295; ADR-039 by ADR-040; ADR-042 by ADR-046, ADR-047; ADR-054 by ADR-133; ADR-056 by ADR-109, ADR-311; ADR-060 by ADR-311;
ADR-065 by ADR-070; ADR-085 by ADR-108; ADR-086 by ADR-311; ADR-087 by ADR-311; ADR-094 by ADR-103; ADR-103 by ADR-115; ADR-151 by
ADR-311; ADR-211 by ADR-213.

<!-- end of the short list -->

## ADR-003: Thumbnails (2026-11-19)
- Status: Accepted
- Context: BOMs and lists show a picture per row.
- Decision: Shaded isometric view. Clicking a thumbnail in a list or BOM expands it.
- Rejected: line-art thumbnails.
- Supersedes: none
- Reopen if: where "click to expand" happens (Q4) rules this out.

## ADR-007: Output style (2026-11-19)
- Status: Accepted
- Context: Existing drawings set the house style.
- Decision: Match the existing handbuilt-cad drawings in the models folder.
- Rejected: Fusion's default templates.
- Supersedes: none
- Reopen if: Spark Robotic adopts a different template.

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

## ADR-032: Data card and output formats (2026-11-23, Daniel's answers of 2026-11-20)
- Status: Accepted. DXF is open.
- Context: Daniel's 2026-11-20 answers were not recorded (workstation-core coordinator-kit: record every answer in its home the same turn).
- Decision: The data card is not the app's job: the PDM makes and keeps it, pulls most data from the imported files, and the user fills in the rest; its history is the PDM's too. File control and locking are the PDM's. The app's lane is the STEP and the drawing, ready for a PDM, with a hand-off modelled on Fusion Manage and SOLIDWORKS PDM. Output: PDF for sure, no DWG. DXF is undecided; Daniel expects it for CNC laser and router cutting.
- Rejected: the app writing the data card (ADR-014, ADR-022).
- Supersedes: the data-card parts of ADR-014 and ADR-022; the "PDF and DXF" export of ADR-018 becomes "PDF; DXF open".
- Reopen if: the PDM needs the app to write a card.

## ADR-034: Sub-assemblies, hole positions, tapped holes (2026-11-23)
- Status: Accepted
- Context: Questions H15, H16, H17. handbuilt-cad skill cad-drawing and DRAWING-RULES 21a and 40; Daniel's 2026-11-22 drawing instruction.
- Decision: A finished sub-assembly is one installation item (one balloon) in its parent package; its own parts are ballooned on the step that builds it, or in its own package. Hole positions and other fabrication-critical sizes go in dimensioned assembly sections and details, never on separate part sheets. Tapped holes are called out with thread and tap drill; through holes (plain or tapped) are THRU with no depth; blind holes show the real thread depth and the drill depth when it is deeper.
- Rejected: ballooning every child on sheet 1; separate part sheets for hole positions; thread-only callouts.
- Supersedes: none
- Reopen if: a hole table is wanted as well as the sections and details.

## ADR-036: Thumbnails may live outside the drawing (2026-11-23, Daniel's answer of 2026-11-22)
- Status: Accepted. Thumbnail source is open (H25).
- Context: Daniel: thumbnails can live in a separate external BOM file; they are not required on the drawing sheet.
- Decision: BOM thumbnails go in an external BOM file; the drawing's own BOM (ADR-029) does not need them. F3D tested at 45 of 45 parts, about 0.5 s each, on the reference assembly.
- Rejected: thumbnails required on the drawing sheet.
- Supersedes: the "on the drawing" reading of ADR-003.
- Reopen if: Daniel wants thumbnails on the sheet.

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

## ADR-065: One repo; sr-drawing-pdf joined here; Claude owns the engine (2026-11-27, Daniel, E1a)
- Status: Accepted
- Context: Rules lived in sr-drawing-pack and code in sr-drawing-pdf, and the split kept drifting. Daniel handed both repos to Claude.
- Decision: sr-drawing-pdf is merged into this repo with its full git history (main at 780ea75): `SRDrawing/`, `tests/`, `tools/`, `dev/`, `pull.cmd` at the root; its docs under `docs/engine/`; its agent rules folded into AGENTS.md and `.claude/rules/drawing-engine.md`. sr-drawing-pdf is archived, read-only. Claude owns engine and editor work (was Grok). The work-PC Fusion add-in junction is re-pointed at this repo's `SRDrawing/` folder (later renamed from `SRDrawingPDF/`, ADR-070).
- Rejected: moving these docs into sr-drawing-pdf (E1b); keeping two repos (E1c).
- Supersedes: the "who owns what" split in ADR-020 (sr-drawing-pdf as evidence-only spike).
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

## ADR-106: Every repo in the SparkCAD system becomes Spark-Robotic owned at release (2026-12-08, Daniel)
- Status: Accepted (rule). Not done: transfers wait for the release gate.
- Context: Daniel, 2026-12-08: "each will have to be spark robotic owned repos when it's time."
- Decision: at the release gate every repo this system ships from is owned by the Spark-Robotic GitHub organization:
  this repo (ADR-104), the IAP (already there) and the EasyPDM fork if any part of it is still kept (V-022 plans to
  archive it). Checked on the release checklist with the API key swap (ADR-094).
- Rejected: leaving any shipping repo under a personal account.
- Supersedes: none; widens ADR-104 to every repo.
- Reopen if: a repo is only a public upstream the system reads from and never ships.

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

## ADR-250: Publish engine v0.2.2 (2026-12-23, Daniel; answers O9, continues ADR-242)
- Context: a server's install check refused v0.2.1, so it can't draw sheets like the editor yet. A tag makes a public GitHub release, which
  is hard to take back, and each one needs Daniel's yes. The yes for v0.2.1 did not cover v0.2.2.
- Decision: Daniel chose "a) Yes, publish it" on card O9. The annotated tag `v0.2.2` goes on `e310b72`, the release commit in main.
- Limits: on an assembly drawing a small hole with a cut thread (M6 at 1:2.5 or smaller) prints without its solid circle and center
  mark; v0.2.1 is worse there. The fix is in the next version. It still ships the old 3D explode window.
- Rule: every later engine release asks Daniel again, by its version.

## ADR-284: The workstation and CAD tools keep themselves up to date here (2026-12-24, Daniel, A6a)
- Context: both plugins got an on/off switch per repo, off until the owner chooses. Asked once for this repo, the owner picked "On for both".
- Decision: `auto_update` is `on` for workstation-core (`repo-profile.json`) and for handbuilt-cad (`.handbuilt-cad.json`).
  Their files in this repo, including our copy of the drawing template, are brought up to date without a question, always by pull request with every check passed.
- Covers this repo's own files only. A PC's setup has its own switch in both plugins, off by default and asked once per PC; this answer is not a yes for it, and nothing was changed on a PC.
  (Corrected 2026-12-24: the question had mixed the two, and both plugins now keep them apart, handbuilt-cad PR 221 and workstation PR 276.)
- Rejected: off for one or both (the owner's pick).
- Reopen if: the owner says "turn automatic updates off", for either one.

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

## ADR-334: The owner's rules for the vault that the add-in has to fit (2026-12-26, Daniel in words, 2026-12-22 to 2026-12-25; changes ADR-303, ADR-311)
- Context: these rules shape what SR Tools may offer. Most of the work is in the vault (the platform repo); they stand here so nobody builds or asks against them. Until now they were only in the project's notes and chat.
- Decision:
  - **Spark PDM is the model for sparkCAD.** "The visibility is the same the approval visibility is the same obsoletting and rollbacks are the same prior revisions are the same", and "If anything in sparkcad works differently than that it's
    wrong". When something about them is unclear, look at how Spark PDM does it; don't ask.
  - **Who sees which version** (2026-12-25). Anyone with access can always open a file; nobody is kept out. Which version they get goes by their rights:
    - Not under change: there is one version, the approved one, for everybody.
    - Under change, read only access: the last approved version, and no sign that it is under change or checked out.
    - Under change, write access (every engineer): the last checked-in version and no other, so they can work together before approval and approve what they see. They also see that it is under change and who has it checked out.
    - Checked out: only the person who has it sees their edits since the check-out; these are on their PC until they check in. Quick check-in puts them in the vault and keeps the check-out.
    - Nothing is "waiting" before it is submitted.
  - **sparkCAD is the viewer, SR Tools the editor.** "Sr tools shouldn't allow any avenues for viewing files outside of what the vault already allows." sparkCAD decides which version opens; SR Tools offers no choice of its own.
  - **No change without the check-out.** The file, the data card, a tag, anything about the item: only the person who has it checked out can change it. Opened without it, or opened and not edited, nothing is offered for the vault.
  - **Submit.** Only the person who submitted can cancel the request; every other approver approves or rejects.
  - **Delete before the first approval.** A new listing or file can be deleted by the person who created it or a dev admin, checked in or out. After one approval never again: then it is only marked obsolete.
  - **Old revs are out of reach.** "old revs shouldn't be reached by anybody unless it gets roll back". Open from vault never offers one.
  - **Every file of a part has the same rev.** When the model changes, all of its files are made again; a part whose files have different revs can't be approved.
  - **A part's list of required files is fixed**, and nothing is approved while one is missing. A part that is to be made another way (printed, then machined) is a new part with a new number, not a new rev. So "it needed a DXF and now it doesn't"
    never happens; build nothing for it.
  - **No 3MF is made from the model:** one 3MF holds all parts of a batch and changes with every batch, so it can't be controlled.
  - **A copy that still has a vault part number can't be saved to the vault** ("simply because it's the same part number"), unless that person has the item checked out: then it is a normal save. A new part made from an old one has a
    changed model, a new number and a new description. An unchanged model never gets a second number.
  - **Every Save to vault shows the number and description to confirm.** Model, drawing and every required file carry the same number and description, or nothing is saved.
  - **A file keeps its type.** What the vault hands out is the file that went in, in its own type. A converted copy is only for looking at in the vault. A file name holds the number, the description and maybe the rev, no other words.
  - **"everything requires a model and a drawing at the very least".** The only exception is a customer's drawing added with Add new design in sparkCAD.
  - **Every part starts at Rev A.** A new part with an old drawing at Rev C never happens, so there is no setting for a first rev.
  - **A bought part** needs its own model in the Fusion hub, not in the vault. An SR Fastener needs neither: it is a parts-list row.
  - **Words:** "There's no such thing as slanted holes": it is the face that is angled (ADR-305). Older entries still say slanted; new text and screens don't.
- How SR Tools does it: shop files ADR-335, copies and the confirmation ADR-337, the version Open from vault opens ADR-338.
- Shop files: where ADR-056, ADR-060, ADR-086, ADR-087, ADR-116, ADR-127 or ADR-151 names sliced, nested, G-code or NC files as something the vault takes, ADR-311 counts.
- Rejected: leaving them in the notes (the repo is where rules live).
- Reopen if: the owner changes one of them.

## ADR-335: How a part is made sets its shop files for good; there is no 3MF and no "Not needed" (2026-12-25, Daniel; changes ADR-311, ADR-314)
- Context: Daniel's rules on fixed file lists, one rev for every file and no 3MF are in ADR-334, in Daniel's words. This is how SR Tools does it.
- Decision:
  - How the part is made sets the list, and the engineer already picks that before the first save (ADR-301). A bent part and one cut from plate, also when it is machined after that, needs its DXF. Every other part is made
    from the STEP. The choice "Made with this save" or "Not needed" is gone, so nothing new is asked.
  - A needed DXF that Fusion can't make stops the save with the reason and what to do, and nothing goes around it. An older drawing on which nobody said how the part is made stops too.
  - No 3MF is made or sent. SR Export still writes one for the slicer; it never goes to the vault.
  - The vault keeps the list once a part is released, and refuses a save that changes it, either way: another way of making it is another part number. One place holds that rule, so SR Drawing only shows the vault's words.
  - Submit and approval need the DXF of the same model as that rev. A drawing-only change keeps the DXF, listed at the new rev, because the model is the same.
  - A milled plate whose cut file the shop wants names the cut as a step ("WATERJET CUT, CNC MILLED").
  - The hand-over record keeps its words: `attached` (a DXF belongs to this part) and `none` (made from the STEP). SR Tools releases from before this one may still send `print_3mf`; the vault takes it and doesn't keep it.
- Rejected: a check of the released files in SR Drawing too (two places that can differ).
- Tests: `tests/test_shop_files.py`, `tests/test_lifecycle_package.py`.
- Reopen if: a machine needs another file that Fusion writes from the model, or Daniel adds a file type to a way of making.

## ADR-340: What the look after release 2 found: holes on the edge of an angled face, a placed balloon after a Rebuild, text over text on assemblies (2026-12-25, coordinator and go-live look; changes ADR-131, ADR-263, ADR-328)
- Context: three made-up parts in work Fusion. With the holes right on the top edge of a 30 degree face, VIEW A had a scrap of its outline, no hole places, no angle, and Checks was empty. From 35 to 33 degrees the
  angle went and none came. From 35 to 25 degrees `HOLE 38.00` ran into the words VIEW A.
- Decision, the view square to an angled face (ADR-328):
  - A hole whose middle is on the edge of its face, or just past it, still goes into that face. Rounding had put it outside.
  - An edge drawn up to 0.03 mm off level counts as level. At 30 and at 33 degrees the angle had nothing to be measured from, on a new drawing too.
  - After a change the name of the view goes below its hole places again.
  - Checks says when the angle of such a face, or the places of its holes, are nowhere on the drawing.
- Decision, a balloon the engineer placed (ADR-131): it keeps its distance from its arrow after a Rebuild also when the exploded view's own middle moved with the parts (it ended up 12 mm off in the test). Checks no
  longer asks to pick a balloon again that is on its part.
- Decision, Checks (ADR-263; handbuilt-cad 75761c6f6eae): assemblies and weldments are looked at too, for ADR-267's two lines only: text over text, and a line through a text. A view drawn twice is not listed there:
  that is the engineer's choice. SR Drawing makes no install steps, so handbuilt-cad's rule 31a has nothing to check here.
- Tests: `tests/test_angled_face_changes.py`, `tests/test_balloons_follow_parts.py`, `tests/test_drafting_practice.py`.
- Reopen if: a good drawing gets one of these lines in Checks.

## ADR-337: A part number that is in the vault makes a drawing only for whoever has it checked out; a copy is a new part (2026-12-25, Daniel in words; changes ADR-203, ADR-219, ADR-322, ADR-325)
- Context: Daniel: "Copies can only "take the originals place" if the user saving it has it checked out." and "Opened without a checkout should not allow any saving back to
  the Vault unless you have edited the file changed the part number and the description." SR Drawing drew an item nobody had checked out (the save was refused at the end), gave a
  copy a new number without a word, and asked the holder whether a copy takes the item's place. On where the two are typed: they "should always be contained in Fusion properties and that
  should be the preferred way to do it", and "The pop-up should appear regardless. So you can confirm what's there and edit if needed."
- Decision:
  - **Not checked out to you:** a click on SR Drawing in the item's own file, or Rebuild, makes no drawing. It says that the part number is already in the vault and why it is not yours to change, and
    opens it in sparkCAD on a yes. When sparkCAD does not answer, the click makes a draft and writes nothing, as before.
  - **Checked out to you:** every file of it goes on, also a copy. Nothing is asked: that file is the item's from then on, for as long as you have it checked out. The question of ADR-203 and ADR-325 and the two fields
    its answer sent are gone. Your copy is a new part when you type another part number in its Fusion properties first; the status bar says so.
  - **Somebody else's copy** becomes a new part in one window, always: it names what the file was copied from and shows the number and description from Fusion's properties. A number typed there is taken
    when the vault gave it out and no other item or file has it; else the vault's next one is shown. The first part's description is refused. "Not now" makes no drawing.
  - What is approved goes into the same Fusion properties and is read back. A number or description that did not stay stops Save to vault and is named.
- The window comes at the SR Drawing click, not at Save to vault: number and description are printed on the drawing and name its file.
- Seen in work Fusion 2026-12-25: a copy made in Fusion's web panel shares its number record with the first file until it has a number of its own, so a description typed in the copy before that shows in the first
  file too (sparkCAD keeps the right one). Number first, then description; the window does it in that order. And a copy that was read while it still opened showed no number, which was kept for the
  session: it got a new number unasked. An empty number is read again now, and the copy's own note counts.
- Later: an unchanged copy with a new number is a duplicate and is stopped by the model's shape (ADR-342, not built in this step).
- Tests: `tests/test_copy_becomes_new_part.py`, `tests/test_vault_lock.py`, `tests/test_rebuild_fusion.py`.
- Reopen if: a file moved or restored in Fusion counts as a copy (tried 2026-12-25: a moved file keeps its id, number and drawing).

## ADR-338: sparkCAD says which version an engineer sees; SR Tools only opens it (2026-12-25, Daniel; changes ADR-173, ADR-215, ADR-303)
- Context: ADR-334 has the owner's words: everyone sees one version, sparkCAD says which, SR Tools is only the editor. ADR-303 opened the released rev first and offered "Saved work, not released" as a choice. This is how SR
  Tools does it.
- Decision:
  - SR Tools has no rule about versions. **From vault** names the part number only, and opens the one version sparkCAD answers: the last checked-in one while the item is under change, else the released rev. The choice is
    gone. Drawing and model always come from the same version. The yellow bar says which it is and who has it checked out.
  - The person who has it checked out gets their own newest save, to change (ADR-202), and only that.
  - The From vault list, the click on SR Drawing (ADR-173) and the strip in Fusion (ADR-215) read the version sparkCAD's list names for this person (`shown`). A sparkCAD that does not name one yet: the open change
    when it has files, else the released rev.
  - Opened without a check-out, no save to the vault is offered: a view-only drawing has no Save to vault button, and for a part that is not checked out the Save to vault window says so and has no Save. Save as keeps a
    copy on the PC.
  - The approved model and drawing are fetched while the rev letter is worked out (ADR-191, ADR-319). That is a compare, not a view: the files are thrown away right after, and an approved model that is not the
    engineer's own is not kept. What was opened view only goes when the editor closes, as before; what a crash left goes when an
    editor starts next.
  - The unused way to fetch an item's newest model by number is deleted.
- A click on SR Drawing makes no drawing of a vault part that is not checked out (ADR-337).
- What a Read-only user may see is sparkCAD's: the editor and the strip are for sparkCAD Engineers (ADR-132, ADR-212).
- Goes out after sparkCAD's side of it (IAP step 0321). With an older sparkCAD, From vault opens the released rev when there is one.
- Rejected: keeping the released rev as a second choice (Daniel: no other versions). SR Tools picking the version from the list (two places with one rule).
- Tests: `tests/test_view_only.py`, `tests/test_vault_client.py`, `tests/test_same_model_keeps_letter.py`.
- Reopen if: Daniel wants engineers to open the approved rev beside the change.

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

## ADR-332: The SCALE box prints the scale of its sheet, never words (2026-12-25, coordinator, from the owner's words in handbuilt-cad's project; its rule 44a, PR 250; adds to ADR-201; changes ADR-205, ADR-209)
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

## ADR-336: Nothing is drawn over a table (2026-12-25, coordinator; handbuilt-cad's rule 13a, template fdb725f308ed, PR 253; changes ADR-289, ADR-292)
- Context: another project's sheet had views over the last row of a BOM, and handbuilt-cad's check said nothing. Tried here with a view over the parts list: Checks named it only when a line went through
  the table's words, and said nothing when it went through an empty cell.
- Decision:
  - A BOM, cut list, hole, bend or weld table is solid, empty cells too. A view, line, word or arrowhead of another item on it is named in Checks and stops Save to vault, as on the title block (ADR-289).
    It goes by the printed lines and letters, so the empty corner of a view over a table is no hit, nor is a line along the table's edge (0.3 mm).
  - A balloon's line over the BOM table was a line in Checks only (ADR-292). It is named by this check now, once.
- Nothing SR Drawing places by itself was on a table in any drawing of the tests, so no placement changed.
- Tests: `tests/test_sheet_checks.py`.
- Reopen if: a good drawing is stopped.

## ADR-341: Letters of a text get no sizes (2026-12-25, look 19 in work Fusion; adds to ADR-160, ADR-301)
- Context: on a plate with engraved text the Dimensions sheet sized the strokes of the letters (EDGE 41.746 and the like), and Checks asked for the ones it had not sized.
- Decision:
  - SR Drawing asks Fusion which faces a sketch text made, by an extrude or an emboss. The drawing keeps their places. Nothing is told from the shape, so a groove that looks like a letter keeps its sizes.
  - Those faces give no edge, corner, round or depth on the Dimensions sheet, in any view, and Checks does not ask for them. The letters are drawn as before.
  - A hole drilled inside a letter is still a hole. An engineer can still size a letter by hand.
- Not covered: text repeated by a pattern or a mirror (Fusion gives those faces to the repeat), text turned into plain lines before the cut, letters cut through a sheet on its flat pattern, and a STEP file with no Fusion model.
- An older drawing takes this with its next Rebuild.
- Rejected: telling letters by their small size or many edges (a guess, ADR-301).
- Tests: `tests/test_letters.py`.
- Reopen if: a text on a part needs its position given on the drawing.
