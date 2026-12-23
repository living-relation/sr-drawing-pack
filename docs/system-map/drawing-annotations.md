# Drawing annotations: what we have, what is planned

Every example below is either a **real render** from our engine (made 2026-12-07 from a small test assembly I modeled, never a company file) or a **mockup** tagged in orange as not built yet. Rules come from ADR-098, ADR-099 and ADR-100 (merged 2026-12-07).

*Image: Full test sheet from our engine*

## At a glance

| Annotation | Variations | How it behaves | Engine today | Click tool in editor |
| --- | --- | --- | --- | --- |
| Item balloon | 1 or 2+ digits, QTY "4X", stacked, 8 layout styles | Number = BOM item of the part the leader tip is on. Drag to another part = new number. BOM renumber = balloons update. | ✅ BOM item from the part on any view (ADR-131); QTY, stacked, styles, drag-relink: planned | ✅ place on a part, move |
| Note flag | Numbered flag pentagon + leader | Tip points at a thing in a view. Keeps its first note wherever it is dragged. Note list renumbers = flag follows. | ✅ (notes per sheet: planned) | ❌ engine only |
| Notes block | Numbered list | Delete a note = the rest renumber | ✅ (one list per drawing today) | ❌ |
| Text callout | No leader, or leader to an edge/vertex | Free text; leader tip stays on its edge/vertex when views move | 🟧 planned (ADR-099) | ❌ |
| Rev marker | Triangle + rev letter, NO leader | Placed by hand after New Rev, as many as needed | 🟧 planned (ADR-098/100) | ❌ |
| New Rev + rev log | Rev, description, by, date | New Rev fills letter, date, IAP initials; description free to edit any time; never from vault history | Row: ✅ · New Rev button: 🟧 | ❌ |
| Linear dimension | General, ±, deviation, limits, basic, reference | Tolerance from the block unless set | ✅ | ✅ smart dimension (ADR-135, ADR-137) |
| Other dimensions | Diameter, radius, angle, chain, baseline, ordinate | Arcs and holes default to Ø / R | ✅ diameter, radius, chamfer, angle · chain, baseline, ordinate: planned | ✅ smart dimension |
| Hole callout | Count, Ø, THRU, tapped + tap drill | Read from the model's holes in the first draft (ADR-121) | ✅ | ✅ smart dimension |
| Smart hole callout | Cbore, csink, depth, inch/metric, pitch | Read from the model's hole feature | ✅ ISO hole notes with cbore, csink and depth symbols (ADR-135) · thread callouts from Fusion threads: planned | ✅ smart dimension |
| Centre marks / lines | Cross + extended lines | Auto on round holes | ✅ in the first draft (ADR-121) | ❌ |
| BOM, title block, tolerance block | MFR P/N editable; split/merge BOM | BOM locked to the part files and refreshed on a model change (ADR-134); title block from the IAP login | ✅ | ✅ BOM move/split/merge |
| GD&T frames, datums, surface finish, weld symbols | n/a | Backlog, after the core editor tools (R4a) | ⬜ | ❌ |

Status checked Dec 14, 2026 against sr-drawing-pack main. New Rev, rev markers, notes per sheet, text callouts and leader snapping (ADR-098 to ADR-100) are still not built.

**Snapping (ADR-099):** every leader tip snaps to any edge or vertex and stays attached when the view moves or redraws. Not built yet: today a tip is a fixed point on the sheet.

## Item balloons (real renders)

*Image: Balloons on the trimetric*

**Drag to another part.** The number comes from whatever the tip is on. *Shown by relinking in the engine; the drag-to-relink step itself is planned (ADR-100).*

*Image: Balloon drag: 2 becomes 1*

**BOM renumbered.** Balloons follow on their own. *Built.*

*Image: BOM renumber: balloons follow*

## Note flags and notes (real renders)

*Image: Note flag and notes*

**Drag the flag's tip.** The flag keeps its note. *Built.*

*Image: Flag drag: still note 2*

**Delete a note.** The list renumbers and the flag follows its own note. *Built.* (Notes become per sheet later, ADR-098.)

*Image: Note delete: flag 2 becomes 1*

## Dimensions (real renders)

*Image: Linear: general, plus/minus, deviation*

*Image: Linear: basic, reference, limits*

## Hole callouts (real render)

*Image: Hole callouts*

## Tables and blocks (real renders)

*Image: Rev table*

*Image: BOM table*

*Image: Notes, tolerance and title blocks*

## Planned, not built (mockups)

*Image: Text callout mockup*

*Image: New Rev and rev markers mockup*

*Image: Balloon variations mockup*

*Image: More dimension types mockup*

*Image: Smart hole callouts mockup*

**Note:** every annotation type has its own shape (Daniel, 2026-12-19). Item balloons are circles and rev markers are triangles. Note flags are a flag pentagon that points at its leader (ADR-154, 2026-12-20).

Renders, PDF and scripts: project files `renders/2026-12-07-annotations/`.
