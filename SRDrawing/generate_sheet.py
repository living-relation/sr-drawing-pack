"""Build the sheet from a Fusion read folder, then open the editor.

This runs outside Fusion. It does not import Fusion and it does not sleep.
The views are exact lines from the STEP the flow exported (XQ engine, ADR-052, J4), drawn the way the
SR Drawing setting asks (Exact Lines or Quick Look). With no STEP the four view frames are empty.
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import waitpage  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.meshparts import component_name, path_steps  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.render import export_pdf  # noqa: E402

_VIEWS = (
    ('v_front', 'FRONT', 24.0, 150.0, 100.0, 60.0),
    ('v_top', 'TOP', 24.0, 220.0, 100.0, 40.0),
    ('v_right', 'RIGHT', 140.0, 150.0, 60.0, 60.0),
    ('v_trimetric', 'TRIMETRIC', 220.0, 160.0, 120.0, 80.0),
)


def editor_script():
    """The drawing editor inside this add-in folder (drawing_editor/server.py). None if it is not there."""
    path = os.path.join(os.path.realpath(_HERE), 'drawing_editor', 'server.py')
    return path if os.path.isfile(path) else None


def component_rows(occurrences, records=(), by_file=True):
    """One record per part or sub-assembly that sits in the design. qty is how many times that part is placed, hidden ones and all: hiding a part in
    Fusion never changes the BOM (SPEC, ADR-172), and a part of several bodies counts once, unless they
    are equal screws or the like (fusion_read.pieces).

    The part number stays blank here; with_part_numbers fills it from the
    flow's component records. The description is the component name.
    A placement with no description is skipped. Two components can carry one description (every screw of a kind does), so
    they are counted by Fusion's own id for each, 'comp'; which of them are one part is decided by the number
    (sheet2d.callouts, ADR-292). A read from before that has the description only. A bought part made of several components is one row, counted once for each time
    the whole is placed; 'names' says which components it is (ADR-291). So is a sub-assembly that is its own file, with 'sub'
    and in 'inside' the parts in it (ADR-317). by_file=False: every part of it a row instead, as drawings from before list them.
    """
    from srdp_lifecycle.bom_list import one_row
    counts = {}
    order = []
    units, whole = {}, set()
    for r in records or ():
        if one_row(r) and (by_file or r.get('holds')):
            units[r.get('id')] = units[r.get('fusion_name') or r.get('name')] = r.get('holds')
    parts = occurrences.get('parts')        # every placed part; a read from before ADR-172 has the visible bodies only
    if parts is not None:
        parts = parts + [p for p in occurrences.get('placements') or [] if not p.get('occ')][:1]    # bodies in the design itself
    bodies = {b.get('key'): b for b in occurrences.get('bodies') or []}
    for item in occurrences.get('placements') or [] if parts is None else parts:
        path = path_steps(item.get('occ'))
        ids, boxes = item.get('ids') or [], item.get('boxes') or []
        at = next((i for i, step in enumerate(path) if (ids[i] if i < len(ids) else component_name(step)) in units), None)
        inner, again = None, False
        if at is not None:
            inner = {'names': [component_name(step) for step in path[at + 1:]], 'part': (ids or path)[-1]}
            again = tuple(path[:at + 1]) in whole
            whole.add(tuple(path[:at + 1]))
            item, ids = {'occ': path[at]}, ids[:at + 1]
        body = bodies.get(item.get('key')) or {}
        name = (component_name(item.get('occ') or '') or body.get('name') or '').strip()
        if not name:
            continue
        comp = ids[-1] if ids else body.get('comp') if not item.get('occ') else None
        key = comp or name
        if key not in counts:
            order.append(key)
            counts[key] = {'component_name': name, 'description': name, 'part_number': '', 'qty': 0}
            if comp:
                counts[key]['comp'] = comp
            if inner:
                holds = units.get(comp, units.get(name))
                counts[key]['names'] = [name] + list(holds or [])
                if holds is None:
                    counts[key].update(sub=True, inside=[])
        if inner:
            names, inside = counts[key]['names'], counts[key].get('inside')
            names += [n for n in dict.fromkeys(inner['names']) if n and n not in names]
            if inside is not None and inner['part'] not in inside:
                inside.append(inner['part'])
        if not again:
            counts[key]['qty'] += item.get('pieces') or 1
        if boxes and boxes[-1]:
            counts[key].setdefault('boxes', []).append(boxes[-1])
    return [counts[key] for key in order]


def tipped(rows, tips):
    """The rows with the leader tip found for each: on the component that shows most, where a row has several."""
    seen = [(row, set(_seen_as(row))) for row in rows]
    found = [(row, next((tip for n, tip in tips.items() if n in names), None)) for row, names in seen]
    return [dict(row, at=at) if at else row for row, at in found]


def _seen_as(row):
    """What a view calls the row's part: its description, and that with its BOM row where several parts share it."""
    from sheet2d.callouts import identity
    from sheet2d.partpick import told_apart
    names = row.get('names') or [row.get('component_name')]
    return [n for n in names if n] + [told_apart(n, identity(row)) for n in names if n]


def with_part_numbers(rows, out_dir):
    """Fill each row's part number, description, MFR P/N and material / finish from the SR Drawing flow's component
    records (taken from Fusion after the automatic numbering), matched by Fusion's id for the component (by its name in
    a read without ids, and then only when one component has it), by the N4 rule (part_numbers.bom_cells). A name like "FH-201_Flange_revA" gives the number and description where Fusion's
    fields are blank (part_numbers.with_name_fields), with or without that file."""
    from srdp_lifecycle.bom_list import material_with
    from srdp_lifecycle.flow import load_work
    from srdp_lifecycle.hardware import read_name
    from srdp_lifecycle.part_numbers import bom_cells, with_name_fields
    work = load_work(out_dir) or {}
    records = with_name_fields(work.get('records') or [])
    by_id, by_name = {r.get('id'): r for r in records if r.get('id')}, {}
    for r in records:
        by_name.setdefault((r.get('fusion_name') or r.get('name') or '').strip(), []).append(r)
    out = []
    for row in rows:
        name = row.get('component_name') or row['description']
        same = by_name.get(name) or []
        rec = by_id.get(row.get('comp')) or (same[-1] if len(same) == 1 or same and not row.get('comp') else None)
        if rec is None and not work.get('records'):
            # No Fusion records (a STEP alone): the name still gives the number and description.
            rec = with_name_fields([{'name': name, 'part_number': '', 'description': ''}])[0]
            if not rec.get('number_from_name') and not read_name(name):
                rec = None
        if rec:
            cells = bom_cells(rec)
            row = dict(row, part_number=cells['pn'], description=cells['desc'] or row['description'],
                       mfr_pn=cells['mfr'], material=cells['mat'])
            if row.get('sub'):
                inner = {i: bom_cells(by_id[i])['mat'] if i in by_id else '' for i in row.get('inside') or []}
                row['material'] = material_with(rec, cells['mat'], inner)
            elif rec.get('material_soft') and not cells['mat']:
                row['mat_default'] = (rec.get('material') or '').strip()     # a weldment's cut list may use it (ADR-161)
        out.append(row)
    return out


def model_bom_rows(out_dir, occurrences=None, by_file=True):
    """The model's BOM component rows for the read folder: one per part or sub-assembly file in the design, filled by the N4 rule. The one
    source of BOM cells, for a new drawing and for refreshing an opened one (ADR-134). [] without a read."""
    if occurrences is None:
        path = os.path.join(out_dir, 'occurrences.json')
        if not os.path.isfile(path):
            return []
        with open(path, encoding='utf-8') as handle:
            occurrences = json.load(handle)
    from srdp_lifecycle.flow import load_work
    return with_part_numbers(component_rows(occurrences, (load_work(out_dir) or {}).get('records'), by_file), out_dir)


def description_of(name, number=''):
    """The title-block description from the design name. When the part number box carries a number, the number the
    name starts with ("FH-200 Filament Holder Assembly") is left out of the description: a number appears only in
    the part number box (Daniel 2026-12-15). Without a part number the name stays whole."""
    from srdp_lifecycle.part_numbers import parse_name
    name = (name or '').strip() or 'DRAWING'
    parsed = parse_name(name) if number else None
    if parsed and parsed['desc']:
        return parsed['desc']
    return name


def model_description(out_dir, document):
    """The title-block description: the design's own Description property, the one the hand-over record and the BOM give (ADR-296).
    A blank one stops Save to vault; until then the file name shows. document: the design's name in Fusion."""
    from srdp_lifecycle.flow import load_work
    from srdp_lifecycle.part_numbers import WRITER_TEXT_RE
    root = (((load_work(out_dir) or {}).get('records') or [{}])[0]) or {}
    typed = '' if root.get('description_from_name') else ' '.join((root.get('description') or '').split())
    return typed if typed and not WRITER_TEXT_RE.match(typed) else description_of(document, drawing_number(out_dir))


def source_file_name(name):
    """The SOURCE line: the model's full file name as Fusion has it, with the .f3d extension, without Fusion's own
    " v12" version suffix (not part of the file name) (Daniel 2026-12-15). Blank when the design has no name."""
    from srdp_lifecycle.part_numbers import VERSION_RE
    base = VERSION_RE.sub('', (name or '').strip())
    return base + '.f3d' if base else ''


def _holes_beside(step):
    """Read the model's holes in a second process while the views are drawn; call the answer for them (None: not read)."""
    from concurrent.futures import ThreadPoolExecutor

    from drawing_editor.session import _features_elsewhere
    pool = ThreadPoolExecutor(1)
    job = pool.submit(_features_elsewhere, step)
    pool.shutdown(wait=False)

    def holes():
        try:
            return job.result()
        except Exception:  # noqa: BLE001 - the thread symbols then go by Fusion's list alone
            return None
    return holes


def build_drawing(out_dir, wait=None):
    """A drawing dict from the read folder. Does not need Fusion."""
    with open(os.path.join(out_dir, 'occurrences.json'), encoding='utf-8') as handle:
        occurrences = json.load(handle)
    number = drawing_number(out_dir)
    title = model_description(out_dir, occurrences.get('document'))
    source = source_file_name(occurrences.get('file') or occurrences.get('document'))
    step = view_step(out_dir)
    rows = model_bom_rows(out_dir, occurrences)
    from srdp_lifecycle.flow import load_work
    part = is_part_drawing(rows, (load_work(out_dir) or {}).get('records'))
    doc, list_height = None, None
    tapped = (occurrences.get('tapped') or {}).get('holes')
    holes = _holes_beside(step) if step and tapped and not part else None      # a part's Dimensions sheet reads its own
    if step:
        try:
            from sheet2d.viewsheet import build_step_sheet, list_goes_on, parts_list_room
            # an assembly's parts list sits on top of the title block: the views are laid out clear of it (ADR-221)
            keep = None if part else parts_list_room(rows)
            # one that goes on on BOM sheets anyway gives up rows here when that makes the views much larger (ADR-292)
            doc, report = build_step_sheet(step, title.upper(), source=source or None, mode=view_mode(out_dir),
                                           units=occurrences.get('length_units'), keep=keep,
                                           keep_less=bool(keep) and list_goes_on(rows))
            if keep and report['keep'] != keep:
                list_height = report['keep'][3] - report['keep'][1]
        except ImportError as e:
            # This Python has no OCP or VTK: SR Drawing's own Python is not set up (ADR-092). Empty view frames,
            # and the reason under Drawing checks.
            note_problem(out_dir, no_engine_note(e))
            step = None
    if doc is None:
        doc = execute(doc, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
        doc = execute(doc, 'set_title', {'field': 'title', 'value': title.upper()})['document']
        # no STEP: the unit is still the design's own (ADR-135); a missing one is flagged, never assumed
        doc = execute(doc, 'set_drawing_units', {'units': occurrences.get('length_units'), 'source': 'fusion'})['document']
        doc = execute(doc, 'set_title', {'field': 'source', 'value': source})['document']
        for vid, label, x, y, w, h in _VIEWS:
            doc = execute(doc, 'place_view', {
                'id': vid, 'sheet': 's1', 'x': x, 'y': y, 'w': w, 'h': h, 'label': label,
            })['document']
    # The design's custom views (Fusion Named Views, directions only) travel with the drawing for the editor's
    # Model views panel (ADR-120).
    from sheet2d.palette import custom_from_cameras
    custom = custom_from_cameras(occurrences.get('named_views'))
    if custom:
        doc.setdefault('properties', {})['model_views'] = custom
    if tapped:
        doc.setdefault('properties', {})['tapped'] = tapped     # ADR-172
        if holes:
            from sheet2d.tapsymbol import mark_open
            mark_open(doc['properties'], holes())       # which end a thread starts from, and what stands in front (ADR-245)
    studs = (occurrences.get('tapped') or {}).get('studs')
    if part and studs is not None:
        doc.setdefault('properties', {})['studs'] = studs       # none read is not the same as none there (ADR-319)
    if part and occurrences.get('letters'):
        doc.setdefault('properties', {})['letters'] = occurrences['letters']     # ADR-341
    if part and occurrences.get('typed_sizes'):
        from sheet2d.units import typed_rows
        doc.setdefault('properties', {})['typed_sizes'] = typed_rows(occurrences['typed_sizes'])     # ADR-295
    # The whole top row is the company: logo picture or plain text, no project box (Daniel 2026-12-15).
    if number:
        doc = execute(doc, 'set_title', {'field': 'pn', 'value': number})['document']
    if part:
        # A part drawing has no BOM and no balloon (handbuilt-cad `part.make_part`, ADR-086); its material goes in
        # the title block instead of SEE BOM.
        material = (rows[0].get('material') or '').strip() if rows else ''
        doc = execute(doc, 'set_title', {'field': 'material', 'value': material})['document']
        if not occurrences.get('sheet_metal'):
            # How the part is made is a note the engineer edits (ADR-166); a sheet metal part has its own notes. It
            # goes on before the dimensions, so they keep clear of it.
            from srdp_lifecycle import processnote
            said = processnote.chosen(((load_work(out_dir) or {}).get('records') or [None])[0])
            if said:
                doc = execute(doc, 'set_process', {'text': said, 'confirm': True})['document']
            else:
                # nothing prints and no process tolerance is used until the engineer says: the editor asks (ADR-221, ADR-301)
                doc.setdefault('properties', {})['process_confirmed'] = False
    elif rows:
        doc = execute(doc, 'bom_from_components', {
            'sheet': 's1', 'components': rows, 'replace': True, 'anchor': 'above_title', 'continue_sheets': True,
            'max_height': list_height,
        })['document']
        doc.setdefault('properties', {})['bom_by_file'] = True      # ADR-317
    if wait:
        wait.say(waitpage.BALLOONS)
    if step:
        # dimensions before balloons: a dimension has two places, a balloon many, so balloons move round them. A part's
        # Dimensions sheet comes first: an overall size its ordinates give is not repeated on sheet 1 (ADR-221).
        if part:
            if occurrences.get('sheet_metal'):      # its flat pattern sheet gives the holes, so it is there first (ADR-304)
                doc = place_sheet_metal(doc, occurrences['sheet_metal'], step)
            doc = place_part_dimensions(doc, step)
        doc = place_overall_dims(doc, part)
    if rows and not part:
        tips = balloon_tips(doc, step) if step else {}
        if tips:
            rows = tipped(rows, tips)
        doc = execute(doc, 'auto_balloons', {
            'sheet': 's1', 'components': rows, 'layout': 'square', 'skip_untargeted': bool(tips),
        })['document']
        if tips:
            doc = balloon_the_hidden(doc, step, rows, tips)
        if step:
            from drawing_editor.first_explode import WANTED
            doc.setdefault('properties', {})[WANTED] = True      # the editor adds it (ADR-201)
    doc = follow_titles(doc, model_titles(out_dir), design_id(out_dir))
    doc = sign_drawn(doc)
    if part and occurrences.get('sheet_metal') and not step:
        doc = place_sheet_metal(doc, occurrences['sheet_metal'])
    if occurrences.get('tapped_error'):
        note_problem(out_dir, 'The threads of tapped holes could not be read from Fusion (%s): check every hole callout.'
                     % occurrences['tapped_error'])
    if part and occurrences.get('letters_error'):
        note_problem(out_dir, 'Engraved text could not be read from Fusion, so its letters may have sizes on the Dimensions sheet: %s'
                     % occurrences['letters_error'])
    if part and occurrences.get('typed_error'):
        note_problem(out_dir, 'The decimals typed in Fusion could not be read (%s): check the decimals of every size.'
                     % occurrences['typed_error'])
    lost = (occurrences.get('tapped') or {}).get('missed')
    if part and lost:
        note_problem(out_dir, '%d tapped hole feature%s in Fusion could not be found on the part: check the hole callouts.'
                     % (lost, '' if lost == 1 else 's'))
    if occurrences.get('sheet_metal_error'):
        note_problem(out_dir, 'The sheet metal rule or flat pattern could not be read from Fusion (%s): the drawing has '
                              'no flat pattern sheet.' % occurrences['sheet_metal_error'])
    return doc


def place_sheet_metal(doc, facts, step=None):
    """A sheet metal part's facts: its tolerance block, MATERIAL and notes on sheet 1 and the FLAT PATTERN sheet
    (ADR-158); step: the bent model, for a blank Fusion has no flat pattern of (ADR-268). The questions the model leaves open are asked in the editor."""
    if not any(e.get('type') == 'notes' for sh in doc['sheets'] for e in sh.get('elements') or []):
        doc = execute(doc, 'place_notes', {'sheet': doc['sheets'][0]['id'], 'x': 14.0, 'y': 62.0, 'width': 128.0})['document']
    try:
        return execute(doc, 'sheet_metal', {'facts': facts, 'step': step})['document']
    except ImportError:     # no OCP to unfold with: Fusion's flat pattern only
        return execute(doc, 'sheet_metal', {'facts': facts})['document']


def is_part_drawing(rows, records=None):
    """True for a part drawing (full dimensions and hole callouts, no BOM or balloon); else an assembly (ADR-006,
    ADR-086, ADR-121). The flow's root record decides when there is one: a root component with no child components is
    a part. Without records (a plain STEP): no rows, or one row placed once."""
    root = (records or [None])[0]
    if isinstance(root, dict) and 'has_children' in root:
        return not root['has_children']
    if not rows:
        return True
    return len(rows) == 1 and float(rows[0].get('qty') or 1) <= 1


def sign_drawn(doc, initials=None):
    """DRAWN BY is filled when the drawing is made: the engineer's initials (Daniel 2026-12-12: the whole title block is
    filled at save except REV, APPROVED BY and DATE, which the vault stamps at approval; ADR-121, ADR-306). The initials
    come from the engineer's drawing-initials setting (ADR-082's offline fallback until the add-in reads them from the
    IAP login); none set leaves DRAWN BY blank, and Save to vault asks for them."""
    from sheet2d.settings import bad_initials, read_initials
    who = (initials if initials is not None else read_initials()).strip().upper()
    if not who or bad_initials(who):
        return doc
    return execute(doc, 'set_title', {'field': 'drawn', 'value': who})['document']


def _occupied(drawing, sheet):
    """(rectangles already taken on the first sheet: title block, tolerance block, rev log, BOM and every element;
    bounds inside the border)."""
    from sheet2d.canvas import BOM_COLS, BOM_COLS_COMPACT
    from sheet2d.layoutcheck import caption_box, element_box, keepouts
    from sheet2d.model import FRAME_MARGIN, _sheet_wh, layout_bom
    width, height = _sheet_wh(drawing, sheet)
    occupied = [rect for _name, rect in keepouts(drawing, sheet, 0, width, height)]
    occupied += [b for b in (element_box(drawing, el) for el in sheet.get('elements') or []) if b]
    occupied += [b for b in (caption_box(drawing, sheet, el) for el in sheet.get('elements') or []
                             if el.get('type') == 'view') if b]
    for seg in layout_bom(drawing)['segments']:
        if seg.get('sheet') == sheet.get('id') and seg.get('rows'):
            w = sum(BOM_COLS_COMPACT if seg.get('anchor') == 'bottom_left' else BOM_COLS)
            occupied.append((seg['x1'] - w, seg['bottom'], seg['x1'], seg['ytop']))
    m = FRAME_MARGIN + 1.0
    return occupied, (m, m, width - m, height - m)


def place_overall_dims(doc, part, again=()):
    """Overall dimensions on the first sheet: a part's in full, an assembly's as reference sizes in parentheses
    (ADR-121, `sheet2d.autodims.overall_dims`), each on a side that is clear of everything already there.
    again: ids of those that are there and only take the side that is clear now; what they say stays. A size has two sides and a
    balloon many places, so the program's own balloons give way."""
    from sheet2d.autodims import overall_dims
    from sheet2d.layoutcheck import element_box
    from sheet2d.model import DrawingDocument
    drawing = DrawingDocument.from_dict(doc)
    sheet = drawing.sheets[0]
    occupied, bounds = _occupied(drawing, sheet)
    # the two dimensioned views themselves do not block their own dimensions
    own = [element_box(drawing, el) for el in sheet.get('elements') or [] if el.get('id') in ('v_front', 'v_right') + tuple(again)
           or again and el.get('type') == 'balloon' and el.get('auto') and not el.get('by_hand')]
    blocked = [r for r in occupied if r not in own]
    from sheet2d.partdims import overall_given
    given = overall_given(drawing) if part else set()
    for args in overall_dims(drawing, sheet, reference=not part, blocked=blocked, bounds=bounds):
        if args.get('id') in given:
            continue        # the Dimensions sheet's far ordinate line is this size: one method per drawing (ADR-221)
        if again:
            if args['id'] not in again:
                continue
            args = {k: args[k] for k in ('id', 'x1', 'y1', 'x2', 'y2', 'orient', 'offset', 'view', 'exact')}
        doc = execute(doc, 'place_dimension', dict(args, sheet='s1'))['document']
    return doc


def place_part_dimensions(doc, step):
    """The DIMENSIONS sheet of a part: named ordinates, hole callouts and tables, slots and radii (ADR-160)."""
    try:
        return execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']
    except ImportError:     # no hole finder without OCP: the drawing keeps its views and overall dimensions
        return doc


HIDDEN_BALLOONS = 8      # the most balloons one straight-on view takes for parts the trimetric hides


def balloon_the_hidden(doc, step, rows, tips):
    """A part that no pixel of the trimetric shows gets its balloon on the front, right or top view, the first that shows
    it (ADR-182). What none of them shows is left to a section or exploded view, and so is an assembly that hides more
    parts than these views have room for (a closed cabinet)."""
    from sheet2d.callouts import identity
    left, has = {}, set()
    for r in tipped(rows, tips):            # components of one part number are one item: one balloon
        if r.get('at'):
            has.add(identity(r))
        elif r.get('component_name'):
            left.setdefault(identity(r), []).append(r)
    left = [r for key, own in left.items() if key not in has for r in own]
    if len(left) > 2 * HIDDEN_BALLOONS:
        return doc
    for view_id in ('v_front', 'v_right', 'v_top'):
        if not left:
            break
        found = balloon_tips(doc, step, view_id, {n for r in left for n in _seen_as(r)})
        mine = {}
        for r in tipped(left, found):
            if r.get('at'):
                mine.setdefault(identity(r), r)
        mine = list(mine.values())[:HIDDEN_BALLOONS]
        if not mine:
            continue
        doc = execute(doc, 'auto_balloons', {'sheet': 's1', 'view': view_id, 'components': mine, 'layout': 'square',
                                             'skip_untargeted': True})['document']
        done = {identity(r) for r in mine}
        left = [r for r in left if identity(r) not in done]
    return doc


def balloon_tips(doc, step, view_id='v_trimetric', only=None):
    """{component name: {'x', 'y', 'solid'}} for the parts that show in a view of the first sheet (partpick.leader_tips).
    {} when the view or the part picture is missing."""
    from sheet2d.model import DrawingDocument
    from sheet2d.partpick import leader_tips, tell_apart
    from sheet2d.viewsheet import view_geometry
    from vieweng.owners import visible_parts
    drawing = DrawingDocument.from_dict(doc)
    sheet = drawing.sheets[0] if drawing.sheets else None
    el = next((e for e in (sheet or {}).get('elements') or [] if e.get('id') == view_id), None)
    geom = view_geometry(el.get('geom')) if el else None
    if geom is None:
        return {}
    try:
        parts = tell_apart(step, drawing, visible_parts(step, view_id[2:]))
    except Exception:  # noqa: BLE001 - no picture means the balloons are laid out as before
        return {}
    return leader_tips(drawing, el, geom, parts, only)


def no_engine_note(error):
    """The Drawing checks line when the views could not be drawn for want of OCP or VTK."""
    import runtime_python
    return ('The views are empty: this Python has no %s. %s Then click SR Drawing again.'
            % (getattr(error, 'name', None) or 'OCP or VTK', runtime_python.status_message(runtime_python.home())))


def note_problem(out_dir, text):
    """Add one line to the flow record's sheet problems, shown under Drawing checks in the editor."""
    from srdp_lifecycle.flow import load_work, write_work
    work = load_work(out_dir)
    if work is None:
        return
    work.pop('folder', None)
    work['sheet_problems'] = list(work.get('sheet_problems') or []) + [text]
    write_work(out_dir, work)


def view_step(out_dir):
    """The STEP the flow exported for this drawing (step 5), or None. The views are drawn from it.
    A file that is not a whole STEP (no DATA section) counts as none: the STEP reader can crash on one."""
    from srdp_lifecycle.flow import load_work
    step = (load_work(out_dir) or {}).get('step')
    return step if step and is_step_file(step) else None


def is_step_file(path):
    """True for a STEP file with a DATA section and an end mark: the parts a cut-short export lacks."""
    try:
        with open(path, 'rb') as handle:
            head = handle.read(65536)
            handle.seek(max(0, os.path.getsize(path) - 4096))
            tail = handle.read()
    except OSError:
        return False
    return head.lstrip().startswith(b'ISO-10303-21') and b'DATA;' in head and b'END-ISO-10303-21' in tail


def view_mode(out_dir):
    """'quick' when the SR Drawing setting is Quick Look, else 'exact' (Exact Lines, the default)."""
    from srdp_lifecycle.flow import load_work
    mode = ((load_work(out_dir) or {}).get('render_mode') or '').strip().lower()
    return 'quick' if mode == 'quick look' else 'exact'


def drawing_number(out_dir):
    """The design's own vault number (the root component's, after the automatic numbering), or '' when it has
    none: the drawing is then a DRAFT (ADR-058, ADR-075). A number Fusion made up is not a vault number."""
    from srdp_lifecycle.flow import load_work
    from srdp_lifecycle.part_numbers import is_vault_number
    work = load_work(out_dir)
    records = (work or {}).get('records') or []
    number = (records[0].get('part_number') or '').strip() if records else ''
    return number if is_vault_number(number) else ''


def model_titles(out_dir):
    """The title fields the model gives: {'pn', 'title', 'source', 'material' (a part drawing's)}."""
    with open(os.path.join(out_dir, 'occurrences.json'), encoding='utf-8') as handle:
        occurrences = json.load(handle)
    from srdp_lifecycle.flow import load_work
    number = drawing_number(out_dir)
    out = {'pn': number, 'title': model_description(out_dir, occurrences.get('document')).upper(),
           'source': source_file_name(occurrences.get('file') or occurrences.get('document'))}
    rows = model_bom_rows(out_dir, occurrences)
    if is_part_drawing(rows, (load_work(out_dir) or {}).get('records')):
        out['material'] = (rows[0].get('material') or '').strip() if rows else ''
    return out


def follow_titles(doc, titles, design='', units=None):
    """The title fields, the units and the Fusion file a drawing belongs to always say what the model says (ADR-173, ADR-319).
    Returns the drawing (the same one when nothing changed)."""
    out = doc
    for field, value in titles.items():
        if value != ((out.get('properties') or {}).get(field) or '') and (value or field == 'material'):
            out = execute(out, 'set_title', {'field': field, 'value': value})['document']
    if units:
        said = execute(out, 'set_drawing_units', {'units': units, 'source': 'fusion'})['document']
        if any(said['properties'].get(k) != out['properties'].get(k) for k in ('units', 'units_from')):
            out = said
    if design and (out.get('properties') or {}).get('design') != design:
        out = dict(out, properties=dict(out['properties'], design=design))
    return out


def design_id(out_dir):
    path = os.path.join(out_dir, 'occurrences.json')
    if not os.path.isfile(path):
        return ''
    with open(path, encoding='utf-8') as handle:
        return json.load(handle).get('design_id') or ''


def write_outputs(out_dir, doc):
    """(drawing file path, pdf path). The drawing is saved as its editable file, <part number>.srdrawing or
    DRAFT-<title>.srdrawing (ADR-059, ADR-075), with the fingerprint of the STEP the flow kept for the vault."""
    from sheet2d.drawingfile import file_name, write_drawing_file
    from srdp_lifecycle.flow import load_work
    props = doc.get('properties') or {}
    from srdp_lifecycle import existing
    from srdp_lifecycle.vault_client import sha256_file
    homes = existing.folders(props.get('pn'), design_id(out_dir))
    home = homes[0] if homes else out_dir       # ADR-173: a design's drawing has a lasting place of its own
    os.makedirs(home, exist_ok=True)
    path = os.path.join(home, file_name(props.get('pn'), props.get('title') or 'DRAWING'))
    step = ((load_work(out_dir) or {}).get('step')) or None
    write_drawing_file(path, doc, step_path=step if step and os.path.isfile(step) else None)
    existing.remember(props.get('pn'), design_id(out_dir), path=path, vault_sha256=None, editor=None,
                      made_sha256=sha256_file(path))
    _belongs(out_dir, path)
    pdf_path = os.path.join(out_dir, 'sheet.pdf')
    export_pdf(DrawingDocument.from_dict(doc), pdf_path)
    return path, pdf_path


def _belongs(out_dir, path):
    """Note in the read's record which drawing it is for, so the editor takes the read as that drawing's own."""
    from srdp_lifecycle.flow import load_work, write_work
    work = load_work(out_dir)
    if work is not None:
        work.pop('folder', None)
        write_work(out_dir, dict(work, drawing=path))


def launch_editor(drawing_path, popen=None, read_folder=None, wait_url=None):
    """Open the drawing editor window on this drawing file. read_folder (the Fusion read) names the STEP the
    views come from, for new views and display changes. wait_url: the window that waits for it (ADR-195). Returns the process, or None."""
    script = editor_script()
    if script is None:
        return None
    from sheet_job import find_python, popen_quiet
    argv = [find_python(), script, '--drawing', drawing_path, '--open']
    if read_folder:
        argv += ['--fusion', read_folder]
    if wait_url:
        argv += ['--wait-page', wait_url]
    return popen_quiet(argv, popen)


def start_step_copy(out_dir, popen=None):
    """Start writing the AP242 copy of the vault STEP in another process (ADR-076), so it is ready by Save to
    vault (which makes it itself if not). Returns the process, or None when the flow kept no STEP or no Python
    with OCP is set up yet (Save to vault then says so, ADR-092)."""
    from srdp_lifecycle.flow import load_work
    step = (load_work(out_dir) or {}).get('step')
    if not step or not os.path.isfile(step):
        return None
    from sheet_job import own_python, popen_quiet
    python = own_python()
    if not python:
        return None
    script = os.path.join(_HERE, 'srdp_lifecycle', 'stepcopy.py')
    return popen_quiet([python, script, step], popen)


def signed_in_client():
    """The vault client with the sign-in this PC remembers (ADR-212), or None when nobody is signed in."""
    from sr_fusion_common import settings
    from srdp_lifecycle import vault_client
    client = vault_client.from_settings(settings.load(vault_client.SETTINGS_NAME, vault_client.DEFAULTS),
                                        settings.settings_dir())
    return client if isinstance(client, vault_client.HttpVault) and client.resume() else None


def open_existing(out_dir, popen=None, client=None):
    """SPEC step 8 (ADR-173): the design already has a drawing, so open that one with this Fusion read beside it. An
    editor that has it open takes the read itself, unsaved work and all. None when there is no drawing yet."""
    from srdp_lifecycle import existing
    number, design = drawing_number(out_dir), design_id(out_dir)
    link, _gone = existing.local(number, design)
    path, url = (link or {}).get('path'), None
    if path:                                    # first: a newer copy must not land under an open editor's unsaved work
        _belongs(out_dir, path)
        url = existing.hand_over(link, path, out_dir)
    if not url:
        found = existing.choose(number, design, client)
        for text in found['notes']:
            note_problem(out_dir, text)
        path = found['path']
        if not path:
            return None
        _belongs(out_dir, path)
    if url:
        existing.show(link, url)
    editor = None if url else launch_editor(path, popen, read_folder=out_dir)
    start_step_copy(out_dir, popen)
    return {'drawing': path, 'pdf': None, 'editor': editor, 'existing': True, 'project': ''}


def waiting_titles(out_dir):
    """(part number, description) for the page that shows the drawing being made."""
    with open(os.path.join(out_dir, 'occurrences.json'), encoding='utf-8') as handle:
        name = json.load(handle).get('document')
    number = drawing_number(out_dir)
    return number, model_description(out_dir, name).upper()


def generate(out_dir, open_editor=False, popen=None, wait=None):
    """Open the design's drawing when it has one, else make it: write the drawing file and sheet.pdf, open the editor
    when asked, and start the AP242 copy. Do not wait. wait: the page that shows a new drawing being made (ADR-195)."""
    if open_editor:
        from srdp_lifecycle.vault_client import VaultError
        client = signed_in_client()
        try:
            opened = open_existing(out_dir, popen, client)
        except VaultError as e:
            note_problem(out_dir, str(e))       # shown in the editor; the new drawing is not the one in sparkCAD
            opened = None
        if opened:
            return opened
        if wait:
            wait.start(*(waiting_titles(out_dir) if client else ('', '')))    # no names without a sign-in (ADR-128)
    doc = build_drawing(out_dir, wait)
    path, pdf_path = write_outputs(out_dir, doc)
    if wait:
        wait.say(waitpage.OPENING)
    editor = launch_editor(path, popen, read_folder=out_dir, wait_url=wait and wait.url) if open_editor else None
    if open_editor:
        start_step_copy(out_dir, popen)
    return {'drawing': path, 'pdf': pdf_path, 'editor': editor, 'project': doc['properties'].get('project') or ''}


def main(argv):
    if len(argv) != 2:
        print('usage: python generate_sheet.py READ_FOLDER')
        return 2
    wait = waitpage.WaitPage()
    try:
        generate(argv[1], open_editor=True, wait=wait)
    except Exception as e:
        wait.fail('The drawing could not be made. Click SR Drawing in Fusion again.\n%s' % (e or type(e).__name__))
        raise
    wait.finish()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
