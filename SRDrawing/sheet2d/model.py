"""Serializable drawing document. JSON in, JSON out. No Fusion types."""
import copy
import re

from .canvas import (
    BOM_COLS,
    BOM_COLS_COMPACT,
    BOM_HEADS,
    PW,
    PH,
    BOM_TEXT_MM,
    bom_header_height,
    bom_row_cells,
    bom_row_height,
    revlog_rect,
    tol_lines,
    tol_max_lines,
)
from .processes import kind as process_kind
from .revs import (
    REVLOG_MAX_ROWS,
    RevEntry,
    check_letter_matches,
    drawn_by,
    initials_problems,
    table_rows,
)

BUILTIN_SIZES = {
    'B': {
        'width': PW,
        'height': PH,
        'label': 'B (11x17)',
        'zones': [8, 4],
    },
}

# Drawing-wide view settings kept with the title fields (see sheet2d.viewsheet).
VIEW_OPTIONS = ('min_line_mm', 'small_feature_mm', 'small_part_pct', 'view_preset', 'new_view_style', 'new_view_scale',
                'projection', 'units_from')
# Save to vault's part type, kept with the drawing (ADR-166; values in srdp_lifecycle.package). shop_files: an older drawing's answer, not read any more (ADR-335).
DRAWING_OPTIONS = ('part_type', 'shop_files', 'from_model', 'not_drawn', 'view_only', 'model_views', 'bom_removed', 'explode_states',   # explode_states: X4a, ADR-131
                   'bom_by_file',                                        # the BOM has one row per sub-assembly file, ADR-317
                   'sheet_metal',                                        # the model's facts and the answers, ADR-158
                   'weldment',                                           # an assembly marked as welded, ADR-161
                   'tapped',                                             # the model's tapped holes, from Fusion, ADR-172
                   'letters',                                            # the boxes of the faces a text made, ADR-341
                   'studs',                                              # a part's threads on the outside of a shaft, ADR-319
                   'cut_sketch',                                         # the lines of the engineer's own "Cut file" sketch, ADR-319
                   'design',                                             # the Fusion file the drawing belongs to, ADR-319
                   'typed_sizes',                                        # sizes typed in Fusion, with their decimals, ADR-295
                   'tapped_open',                                        # where the blind ones open, ADR-235
                   'tapped_behind',                                      # their ends hidden by a hole in line, ADR-245
                   'tilted_holes',                                       # holes along no model axis, ADR-172
                   'hole_unread',                                        # steps found in holes that no callout gives, ADR-280
                   'cut_told',                                           # and those that got a section along the hole, ADR-309
                   'aux_told',                                           # directions and callouts that got an auxiliary view, ADR-305
                   'tilted_radii',                                       # rounded corners along no model axis, ADR-227
                   'model_steps',                                        # flat faces along X, Y, Z, ADR-222
                   'unseen_holes',                                       # holes no standard view shows, ADR-160
                   'customer', 'spark_logo',                             # who owns the design, and the logo it carries, ADR-204
                   'process_confirmed',                                  # False until the engineer says how the part is made, ADR-221
                   'callouts_beside',                                    # callouts stand beside the views; absent: as last issued, ADR-263
                   'words_mean',                                         # what the engineer said a changed text means, ADR-319
                   'lines_to_features',                                  # the ordinates' lines run to their features; absent: as last issued, ADR-324
                   'first_explode')                                      # the first exploded view is still to come, ADR-201
TITLE_FIELDS = (
    'company', 'project', 'title', 'pn', 'rev', 'material', 'scale', 'units', 'drawn', 'approved',
    'approved_date', 'source', 'tol',
)

_EMPTY_PROPS = {
    'company': '',
    'project': '',
    'title': '',
    'pn': '',
    'rev': '',
    'material': 'SEE BOM',
    'scale': '',
    'units': '',        # set from the model (ADR-135); never assumed
    'drawn': '',
    'approved': '',
    'approved_date': '',
    'source': '',
    'tol': None,
    'tol_tiers': None,
    'tol_angle': None,
}


def _entry_dict(e, drafts=()):
    e = e if isinstance(e, RevEntry) else RevEntry(e['rev'], e.get('desc', ''), e.get('by', ''), e.get('date', ''))
    out = {'rev': e.rev, 'desc': e.desc, 'by': e.by, 'date': e.date}
    if e.rev in drafts:
        out['draft'] = True        # the date is New Rev's; sparkCAD's approval date replaces it (ADR-148)
    return out


def _as_entry(e):
    if isinstance(e, RevEntry):
        return e
    return RevEntry(str(e.get('rev') or ''), str(e.get('desc') or ''), str(e.get('by') or ''), str(e.get('date') or ''))


class DrawingDocument(object):
    def __init__(self):
        self.version = 1
        self.seq = 0
        self.draft = None
        self.properties = dict(_EMPTY_PROPS)
        self.revlog = []
        self.bom = []
        self.notes = []
        self.sheets = []
        self.sizes = {}
        self.suggestions = []
        self.formats = {}
        self.words = {}           # what the drawing was saved with, where this version would print something else (savedwords)
        self.said = None          # while the printed words are listed: {key: words}
        self.rev_drafts = set()   # letters whose rev-log date is New Rev's draft date until sparkCAD approves (ADR-148)

    def to_dict(self):
        return dict({
            'version': 1,
            'seq': self.seq,
            'draft': self.draft,
            'properties': dict(self.properties),
            'revlog': [_entry_dict(e, self.rev_drafts) for e in self.revlog],
            'bom': [dict(r) for r in self.bom],
            'notes': [dict(n) for n in self.notes],
            'sheets': copy.deepcopy(self.sheets),
            'sizes': copy.deepcopy(self.sizes),
            'suggestions': copy.deepcopy(self.suggestions),
            'formats': copy.deepcopy(self.formats),
        }, **({'words': dict(self.words)} if self.words else {}))

    @classmethod
    def from_dict(cls, data):
        if data is None:
            return cls()
        if not isinstance(data, dict):
            raise ValueError('document must be a dict or null')
        data = copy.deepcopy(data)
        version = data.get('version', 1)
        if version != 1:
            raise ValueError('unsupported drawing version %r' % version)
        doc = cls()
        doc.seq = int(data.get('seq') or 0)
        draft = data.get('draft')
        doc.draft = None if draft in (None, '') else int(draft)
        props = data.get('properties') or {}
        for key in tuple(_EMPTY_PROPS) + VIEW_OPTIONS + DRAWING_OPTIONS:
            if key in props:
                doc.properties[key] = props[key]
        doc.revlog = [_as_entry(e) for e in (data.get('revlog') or [])]
        doc.rev_drafts = {str(e.get('rev')) for e in (data.get('revlog') or []) if isinstance(e, dict) and e.get('draft')}
        doc.bom = list(data.get('bom') or [])
        doc.notes = list(data.get('notes') or [])
        doc.sheets = list(data.get('sheets') or [])
        doc.sizes = dict(data.get('sizes') or {})
        doc.suggestions = list(data.get('suggestions') or [])
        doc.formats = dict(data.get('formats') or {})
        doc.words = dict(data.get('words') or {})
        for sug in doc.suggestions:
            _observe(doc, sug.get('id'))
        for sheet in doc.sheets:
            _observe(doc, sheet.get('id'))
            for el in sheet.get('elements') or []:
                _observe(doc, el.get('id'))
        for row in doc.bom:
            _observe(doc, row.get('key'))
        for note in doc.notes:
            _observe(doc, note.get('key'))
        if doc.properties.get('sheet_metal'):
            from .flatsheet import ensure_geometry
            ensure_geometry(doc)        # the flat view's lines come from the drawing itself (ADR-158)
        return doc


def _observe(doc, id_):
    if not id_:
        return
    tail = ''
    for ch in str(id_)[::-1]:
        if ch.isdigit():
            tail = ch + tail
        else:
            break
    if tail:
        doc.seq = max(doc.seq, int(tail))


def alloc_id(doc, prefix):
    doc.seq += 1
    return '%s%d' % (prefix, doc.seq)


def size_of(doc, name):
    if name in doc.sizes:
        return doc.sizes[name]
    if name in BUILTIN_SIZES:
        return BUILTIN_SIZES[name]
    from .formats import standard_size
    found = standard_size(name)
    if found:
        return found
    raise ValueError('unknown sheet size %r' % name)


def sheet_by_id(doc, sheet_id):
    for i, sheet in enumerate(doc.sheets):
        if sheet.get('id') == sheet_id:
            return i, sheet
    raise ValueError('no sheet %r' % sheet_id)


def find_element(doc, element_id):
    if not element_id:
        return None, None
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('id') == element_id:
                return sheet, el
    return None, None


def item_of(doc, bom_key):
    for row in doc.bom:
        if row.get('key') == bom_key:
            return row.get('item')
    return None


def home_sheet(doc):
    """The id of the sheet the general notes print on: every note with no sheet of its own is one (ADR-180)."""
    own = {n.get('sheet') for n in doc.notes}
    for sheet in doc.sheets:
        if _has_notes(sheet) and sheet.get('id') not in own:
            return sheet.get('id')
    return doc.sheets[0].get('id') if doc.sheets else None


def sheet_notes(doc, sheet_id):
    """The typed notes of one sheet, in the order they are numbered. A flag and its note are on the same sheet (ADR-098).
    A notes block on a sheet with no notes of its own prints the general ones, as drawings made before ADR-180 do."""
    ids, home = {s.get('id') for s in doc.sheets}, home_sheet(doc)
    own = [n for n in doc.notes if n.get('sheet') == sheet_id]
    if own and sheet_id != home:
        return own
    if sheet_id != home and not any(s.get('id') == sheet_id and _has_notes(s) for s in doc.sheets):
        return []
    return [n for n in doc.notes if n.get('sheet') in (None, home) or n.get('sheet') not in ids]


def note_number(doc, note_key):
    note = next((n for n in doc.notes if n.get('key') == note_key), None)
    if note is None:
        return None
    ids = {s.get('id') for s in doc.sheets}
    where = note.get('sheet') if note.get('sheet') in ids else home_sheet(doc)
    return next((i for i, n in enumerate(sheet_notes(doc, where), 1) if n is note), None)


PROCESS_PREFIX = 'PROCESS: '
# The model axes across and up each straight-on view (w wide, d deep, h high).
_VIEW_AXES = {'front': 'wh', 'back': 'wh', 'left': 'dh', 'right': 'dh', 'top': 'wd', 'bottom': 'wd'}


_PROCESS = re.compile(r'\s*PROCESS(ES)?\b', re.I)


def process_note(doc):
    """The numbered note that says how the part is made ("PROCESS: MJF, PA12", ADR-166), or None. Found by its first
    word."""
    return next((n for n in doc.notes if _PROCESS.match(n.get('text') or '')), None)


def process_text(doc):
    """(words, own): the process note's text, else a note the engineer typed on a sheet that starts with PROCESS (own is
    then True: it is edited where it stands), else ''."""
    note = process_note(doc)
    if note:
        return note['text'], False
    from .richtext import plain_text
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'text_note':
                text = plain_text(el.get('paras') or [])
                if _PROCESS.match(text):
                    return text, True
    return '', False


def process_steps(doc):
    """Every step the part is made in, one text each (ADR-314): as ticked, else read from the note's words."""
    from .processes import split
    note = process_note(doc)
    return list((note or {}).get('processes') or split(process_text(doc)[0]))


def props_with_process(doc):
    """The title fields plus the process note's words and the part's thinnest size: the tolerance block follows them
    (ADR-166, ADR-168). An assembly mixes part types, so it gets the general block whatever its note says, unless it is a
    harness or a circuit board (ADR-208)."""
    text = process_text(doc)[0]
    if len(doc.bom) > 1 or any(float(row.get('qty') or 1) > 1 or row.get('sub') for row in doc.bom):      # one row placed once is a part
        return dict(doc.properties, process=text if process_kind(text) in ('harness', 'pcb') else 'ASSEMBLY')
    return dict(doc.properties, process=text, thin_mm=thinnest_mm(doc)) if text else doc.properties


def thinnest_mm(doc):
    """The model's thinnest size (mm) from its straight-on views, which start from its true edges; None until two of
    them look along different axes."""
    from .viewsheet import view_geometry
    sizes = {}
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            geom = view_geometry(el.get('geom')) if el.get('type') == 'view' else None
            axes = _VIEW_AXES.get(geom.get('name')) if geom and el.get('kind', 'standard') == 'standard' else None
            if axes:
                u0, u1, v0, v1 = geom['extent']
                sizes.update(zip(axes, (u1 - u0, v1 - v0)))
    return min(sizes.values()) if len(sizes) == 3 else None


def sheet_scale(doc, sheet):
    """The scale every view on this sheet uses unless it sets its own, and the SCALE box prints (ADR-332): always a ratio. The sheet's;
    else its first view's when every view there has a scale of its own; else the drawing's, which is sheet 1's; else 1:1. Words an
    older file has there are no scale."""
    from .annotate import scale_value
    from .family import driver_of
    from .viewsheet import scale_label
    first = doc.sheets[0] if doc.sheets else {}
    free = [el.get('scale') for el in sheet.get('elements') or [] if el.get('type') == 'view' and el.get('kind') != 'detail' and driver_of(el) is None]
    said = [sheet.get('scale'), free[0] if free and all(map(scale_value, free)) else None, doc.properties.get('scale'), first.get('scale')]
    if sheet is first:
        said[1:3] = said[2:0:-1]
    return next((scale_label(scale_value(t)) for t in said if scale_value(t)), '1:1')


def resolved_view(doc, sheet, el):
    """A view with its scale filled in. A detail view's scale comes from its scale_mode."""
    if el.get('kind') != 'detail' or not el.get('detail'):
        return el
    from .detail import resolve_scale
    out = dict(el)
    parent_scale = None
    if el.get('parent'):
        psheet, parent = find_element(doc, el['parent'])
        if parent is not None:
            parent_scale = parent.get('scale') or sheet_scale(doc, psheet)
    out['scale'] = resolve_scale(el['detail'], parent_scale, sheet_scale(doc, sheet))
    return out


def projection_of(doc):
    """'third' (the default) or 'first'. One projection for the whole drawing."""
    return 'first' if doc.properties.get('projection') == 'first' else 'third'


def notes_with_auto(doc, sheet=None):
    """What the notes block of `sheet` prints (default the sheet with the general notes): its typed notes, then, with the
    general notes, the automatic ones. Those go last so they never renumber a typed note or a flag.
    """
    home = home_sheet(doc)
    where = sheet.get('id') if sheet else home
    if where != home and any(n.get('sheet') == where for n in doc.notes):
        return sheet_notes(doc, where)
    notes = sheet_notes(doc, home) if doc.sheets else list(doc.notes)
    from .savedwords import keep
    from .sheetmetal import part_notes
    for i, line in enumerate(keep(doc, 'metal notes', list(part_notes(doc.properties)))):
        notes.append({'key': '_sheet_metal%d' % i, 'text': line})
    from .weldment import notes as weldment_notes
    for i, line in enumerate(keep(doc, 'weld notes', list(weldment_notes(doc.properties)))):
        notes.append({'key': '_weldment%d' % i, 'text': line})
    return notes


def _has_notes(sheet):
    return any(el.get('type') == 'notes' for el in sheet.get('elements') or [])


def resolved_title(doc, sheet, sheet_no, n_sheets):
    """Title-block fields for one sheet. Linked to the document, plus sheet n of m."""
    from .settings import title_info
    info = title_info(dict(doc.properties))
    from .sheetmetal import material_text, stamp, state
    metal = state(doc.properties)
    from .savedwords import keep
    material = keep(doc, 'material', material_text(doc.properties))
    if material:                            # gauge, thickness and spec, from the model and the answers (ADR-158)
        info['material'] = material
    if doc.properties.get('weldment'):
        info['material'] = 'SEE CUT LIST'
    if not info.get('material'):
        # SEE BOM only points somewhere when there is a BOM; a part drawing leaves it blank.
        info['material'] = 'SEE BOM' if doc.bom else ''
    info['scale'] = keep(doc, 'scale:%s' % sheet.get('id'), sheet_scale(doc, sheet))
    if not info.get('drawn'):
        info['drawn'] = drawn_by(doc.revlog) or ''
    spec = size_of(doc, sheet.get('size') or 'B')
    info['size_label'] = spec.get('label') or sheet.get('size') or 'B'
    info['size'] = sheet.get('size') or 'B'
    if not info.get('tol'):
        from .annotate import block_text
        info['tol'] = keep(doc, 'tolerances', block_text(props_with_process(doc)))
    info['draft'] = doc.draft
    info['stamp'] = keep(doc, 'stamp', stamp(doc.properties))
    info['no_tolerances'] = bool(metal and metal['mode'] == 'override')
    info['projection'] = projection_of(doc)
    info['revlog'] = table_rows(doc.revlog, REVLOG_MAX_ROWS) if sheet_no == 1 else None
    if sheet_no > 1 and notes_with_auto(doc):
        first = doc.sheets[0]
        info['notes_on_sheet1'] = _has_notes(first) and (not _has_notes(sheet) or any(n.get('sheet') == sheet.get('id')
                                                                                      for n in doc.notes))
    info['sheet_no'] = sheet_no
    info['n_sheets'] = n_sheets
    return info


BOM_ANCHORS = ('bottom_left', 'above_title', 'free')
FRAME_MARGIN = 10.0
TITLE_W = 178.0
TITLE_H = 52.0


def bom_anchor(el):
    """A region's anchor. Old regions with x1/ytop and no anchor are free."""
    return el.get('anchor') or 'free'


def _sheet_wh(doc, sheet):
    spec = size_of(doc, sheet.get('size') or 'B')
    return float(spec['width']), float(spec['height'])


def title_height(doc, sheet):
    """Height of the title block on this sheet: the full block on sheet 1, the thin strip after it (ADR-155)."""
    if not doc.sheets or doc.sheets[0] is sheet:
        return TITLE_H
    from .formats import template_for
    template = template_for(doc, sheet.get('size') or 'B', continuation=True)
    tops = [float(b['y']) + float(b['h']) for b in template.get('boxes') or [] if b.get('field') != 'tol']
    return (max(tops) - FRAME_MARGIN) if tops else 0.0


BOM_REV_ROOM = 25.0      # a parts list on the title block stops this far under the rev log, so both tables can grow (ADR-221)


def _rev_floor(doc, sheet):
    """The highest y a table on the title block may reach on this sheet: under the rev log on sheet 1, the border elsewhere."""
    _w, height = _sheet_wh(doc, sheet)
    if doc.sheets and doc.sheets[0] is sheet:
        from .canvas import revlog_rect
        rect = revlog_rect(table_rows(doc.revlog, REVLOG_MAX_ROWS), y1=height - FRAME_MARGIN)
        return rect[1] - BOM_REV_ROOM
    return height - FRAME_MARGIN


def _capacity(doc, sheet, el):
    """Height a region may use: its max_height, else the room its anchor leaves."""
    max_h = float(el.get('max_height') or 0)
    if max_h > 0:
        return max_h
    anchor = bom_anchor(el)
    _w, height = _sheet_wh(doc, sheet)
    if anchor == 'bottom_left':
        return height - 2 * FRAME_MARGIN
    if anchor == 'above_title':
        return _rev_floor(doc, sheet) - FRAME_MARGIN - title_height(doc, sheet) - (7.0 if doc.draft else 0.0)
    return 0.0


def _place(doc, sheet, el, colw, used):
    """Right edge x1 and top y of a region holding `used` mm of table."""
    anchor = bom_anchor(el)
    width, _h = _sheet_wh(doc, sheet)
    if anchor == 'bottom_left':
        return FRAME_MARGIN + sum(colw), FRAME_MARGIN + used
    if anchor == 'above_title':
        base = FRAME_MARGIN + title_height(doc, sheet) + (7.0 if doc.draft else 0.0)
        return width - FRAME_MARGIN, base + used
    return float(el.get('x1') or 0), float(el.get('ytop') or 0)


def bom_regions(doc):
    regions = []
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'bom':
                regions.append((sheet, el))
    return regions


def layout_bom(doc):
    """Split BOM rows across placed regions (table pieces), in sheet order then element order.

    A later region is a continuation table with its own header. A region made
    by split_table carries start_key: it starts at that row, and the region
    before it stops there. Rows that do not fit are listed in overflow (not drawn).
    Every table reads down, header row on top, and says under its last row which sheet the list goes on (ADR-346,
    handbuilt-cad DRAWING-RULES 102a). A drawing saved before that keeps its order until a Rebuild (`savedwords.ORDER`).
    """
    from .canvas import BOM_NOTE_ROOM
    from .savedwords import ORDER, keep
    regions = bom_regions(doc)
    segments = []
    idx = 0
    rows = doc.bom
    index_of = {r.get('key'): i for i, r in enumerate(rows)}
    starts = [index_of.get(el.get('start_key')) if el.get('start_key') else None for _s, el in regions]
    first = regions[0][1] if regions else None
    skipped = []
    from .weldment import table as cut_table
    cut = cut_table(doc.properties)       # a weldment's BOM prints as its cut list (ADR-161)
    down = not regions or keep(doc, ORDER, 'down') == 'down'
    for n, (sheet, el) in enumerate(regions):
        start = starts[n]
        if start is not None and start > idx:
            skipped.extend(r.get('key') for r in rows[idx:start])
            idx = start
        stop = len(rows)
        bounded = False
        for later in starts[n + 1:]:
            if later is not None and later > idx:
                stop = later
                bounded = True
                break
        continued = any(seg['rows'] for seg in segments)
        h = _bom_text_h(el, first, continued)
        colw = _bom_colw(el, first, continued, cut)
        cap = _capacity(doc, sheet, el)
        taken, heights, goes_on = [], [], None
        used = 0.0
        if cap > 0:
            used = bom_header_height(h, continued)
            while idx < stop:
                hh, _wrapped = bom_row_height(cut[3](rows[idx]) if cut else bom_row_cells(rows[idx]), colw, h)
                if taken and used + hh > cap + 1e-6:
                    break
                taken.append(rows[idx].get('key'))
                heights.append(hh)
                used += hh
                idx += 1
            after = next((s for s, e in regions[n + 1:] if _capacity(doc, s, e) > 0), sheet)
            if down and taken and idx < len(rows) and after is not sheet:
                while not bounded and len(taken) > 1 and used + BOM_NOTE_ROOM > cap:
                    taken.pop()
                    used -= heights.pop()
                    idx -= 1
                if used + BOM_NOTE_ROOM <= cap + 1e-6:
                    goes_on = next(i for i, s in enumerate(doc.sheets, 1) if s is after)
                    used += BOM_NOTE_ROOM
            if not taken:
                used = 0.0
            if bounded and idx < stop:
                skipped.extend(r.get('key') for r in rows[idx:stop])
                idx = stop
        x1, top = _place(doc, sheet, el, colw, used)
        segments.append({
            'id': el.get('id'),
            'sheet': sheet.get('id'),
            'continued': continued,
            'anchor': bom_anchor(el),
            'up': not down and bom_anchor(el) == 'above_title',
            'goes_on': goes_on,
            'rows': taken,
            'x1': round(x1, 4),
            'ytop': round(top, 4),
            'bottom': round(top - used, 4),
        })
    overflow = skipped + [r.get('key') for r in rows[idx:]]
    return {'segments': segments, 'overflow': overflow}


def _bom_text_h(el, first, continued):
    """Continuation tables use the first table's text size unless one is set."""
    if el.get('text_h') is not None:
        return float(el['text_h'])
    if continued and first is not None and first.get('text_h') is not None:
        return float(first['text_h'])
    return BOM_TEXT_MM


def _bom_colw(el, first, continued, cut=None):
    if cut:
        return tuple(float(c) for c in (cut[2] if bom_anchor(el) == 'bottom_left' else cut[1]))
    colw = el.get('colw')
    if colw and len(colw) != len(BOM_HEADS):
        colw = None
    if not colw and continued and first is not None and first.get('colw') \
            and len(first.get('colw')) == len(BOM_HEADS):
        colw = first.get('colw')
    if not colw and bom_anchor(el) == 'bottom_left':
        # Narrow enough to sit left of the block tolerance box on size B.
        colw = BOM_COLS_COMPACT
    return tuple(float(c) for c in (colw or BOM_COLS))


def _overlap(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _bom_warnings(doc, warnings):
    counts = {}
    for row in doc.bom:
        counts.setdefault(row.get('item'), []).append(row.get('key'))
    for item, keys in counts.items():
        if len(keys) > 1:
            warnings.append('duplicate BOM item number %s (%s)' % (item, ', '.join(str(k) for k in keys)))
    rows = table_rows(doc.revlog, REVLOG_MAX_ROWS)
    first = None
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'bom' and first is None:
                first = el
    from .weldment import table as cut_table
    layout = layout_bom(doc)
    seg_by_id = {seg['id']: seg for seg in layout['segments']}
    for index, sheet in enumerate(doc.sheets):
        width, height = _sheet_wh(doc, sheet)
        margin = FRAME_MARGIN
        title = (width - margin - TITLE_W - 92.0, margin, width - margin, margin + title_height(doc, sheet))
        rev = revlog_rect(rows, x1=width - margin, y1=height - margin) if index == 0 else None
        for el in sheet.get('elements') or []:
            if el.get('type') != 'bom':
                continue
            seg = seg_by_id.get(el.get('id'))
            if bom_anchor(el) == 'free' and float(el.get('max_height') or 0) <= 0:
                warnings.append('BOM region %s has no height' % el.get('id'))
                continue
            if not seg or not seg['rows']:
                continue
            colw = _bom_colw(el, first, seg['continued'], cut_table(doc.properties))
            box = (seg['x1'] - sum(colw), seg['bottom'], seg['x1'], seg['ytop'])
            if box[0] < -0.01 or box[1] < -0.01 or box[2] > width + 0.01 or box[3] > height + 0.01:
                warnings.append('BOM region %s runs off the sheet' % el.get('id'))
            if _overlap(box, title):
                warnings.append('BOM region %s overlaps the title block' % el.get('id'))
            if rev is not None and _overlap(box, rev):
                warnings.append('BOM region %s overlaps the rev table' % el.get('id'))


def process_open(properties):
    """True while a part's first drawing still waits for the engineer to say how the part is made (ADR-221,
    handbuilt-cad DRAWING-RULES 58a). Only a drawing made with the question carries the mark; older ones never ask. A
    weldment and a sheet metal part have their own process, so they never wait. While it waits the tolerance block has no
    rows and Save to vault stops (ADR-301)."""
    from .weldment import data_of
    props = properties or {}
    return props.get('process_confirmed') is False and not props.get('sheet_metal') and data_of(props) is None


PROCESS_OPEN = 'How the part is made is not picked, so the tolerance block is empty and Save to vault stops. Pick it on the Sheet tab, or type it.'


def document_warnings(doc):
    warnings = []
    if process_open(doc.properties):
        warnings.append(PROCESS_OPEN)
    rows = table_rows(doc.revlog, REVLOG_MAX_ROWS)
    try:
        check_letter_matches(doc.properties.get('rev') or '', rows)
    except ValueError as exc:
        warnings.append(str(exc))
    warnings.extend(initials_problems(doc.revlog))
    sizes = sorted({sheet.get('size') or 'B' for sheet in doc.sheets})
    if len(sizes) > 1:
        warnings.append('all sheets share one sheet size; this drawing has %s (use set_sheet_size)'
                        % ', '.join(sizes))
    layout = layout_bom(doc)
    if layout['overflow']:
        warnings.append('BOM rows do not fit: %s' % ', '.join(str(k) for k in layout['overflow']))
    _bom_warnings(doc, warnings)
    from .annotate import block_text
    n_tol = len(tol_lines(doc.properties.get('tol') or block_text(props_with_process(doc))))
    if n_tol > tol_max_lines():
        warnings.append('tolerance text needs %d lines; the block fits %d' % (n_tol, tol_max_lines()))
    from .annotate import tol_units_mismatch
    if tol_units_mismatch(doc.properties):   # ADR-150: never print a tolerance in other units than the sheet's
        warnings.append(tol_mismatch_text(doc.properties))
    keys = {r.get('key') for r in doc.bom}
    note_keys = {n.get('key') for n in doc.notes}
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'balloon' and el.get('bom_key') not in keys:
                warnings.append('balloon %s has no BOM row' % el.get('id'))
            if el.get('type') == 'note_flag' and el.get('note_key') not in note_keys:
                warnings.append('note flag %s has no note' % el.get('id'))
            elif el.get('type') == 'note_flag' and not any(n.get('key') == el['note_key']
                                                           for n in sheet_notes(doc, sheet.get('id'))):
                warnings.append('note flag %s: its note is on another sheet' % el.get('id'))   # ADR-098
    from .anchors import anchor_warnings
    warnings.extend(anchor_warnings(doc))
    from .sheetmetal import warnings as sheet_metal_warnings
    warnings.extend(sheet_metal_warnings(doc.properties, doc))
    from .weldment import warnings as weldment_warnings
    warnings.extend(weldment_warnings(doc))
    from .partdims import warnings as part_dim_warnings
    warnings.extend(part_dim_warnings(doc))
    if doc.properties.get('units_from') == 'unknown' or not doc.properties.get('units'):
        warnings.append('the model\'s length unit could not be read; the UNITS box is %s: check it'
                        % (doc.properties.get('units') or 'blank'))
    _annotation_warnings(doc, warnings)
    _faceted_warnings(doc, warnings)
    from .revmarks import problems as rev_mark_problems
    warnings.extend(rev_mark_problems(doc))      # ADR-148: no missing rev markers
    from .layoutcheck import balloon_warnings, layout_warnings
    warnings.extend(layout_warnings(doc))
    warnings.extend(balloon_warnings(doc))
    return warnings


def tol_mismatch_text(props):
    from .annotate import tol_units_mismatch
    from .annotate import units_key
    return ('the custom tolerance text names %s but the drawing is in %s; fix the tolerance text or the units'
            % ('/'.join(sorted(tol_units_mismatch(props))),
               'inches' if units_key(props.get('units')) == 'in' else 'mm'))


def _faceted_warnings(doc, warnings):
    """A body made from a mesh (many flat facets) is drawn as its outline only; drawings need solid bodies."""
    from .viewsheet import view_geometry
    seen = set()
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            geom = view_geometry(el.get('geom')) if el.get('type') == 'view' and el.get('geom') else None
            for body in (geom or {}).get('faceted') or []:
                if body not in seen:
                    seen.add(body)
                    warnings.append('%s is made of flat facets (a mesh, not a solid): drawn as its outline only. '
                                    'Use a solid body for a full drawing.' % body)


def _annotation_warnings(doc, warnings):
    from .annotate import is_default_name, same_scale, scale_value
    letters = {}
    for sheet in doc.sheets:
        sc = sheet_scale(doc, sheet)
        for el in sheet.get('elements') or []:
            kind = el.get('type')
            if kind == 'view':
                vk = el.get('kind') or 'standard'
                if vk in ('detail', 'section'):
                    if not el.get('letter'):
                        warnings.append('%s view %s has no letter' % (vk, el.get('id')))
                    else:
                        letters.setdefault(str(el['letter']).upper(), []).append(el.get('id'))
                if el.get('scale') not in (None, '') and scale_value(el.get('scale')) is None:
                    warnings.append('view %s scale %r is not a ratio like 1:2' % (el.get('id'), el.get('scale')))
                if vk == 'standard' and el.get('show_label') and is_default_name(el.get('label')) \
                        and same_scale(el.get('scale'), sc):
                    warnings.append('view %s is a default view at the sheet scale; it normally has no label'
                                    % el.get('id'))
                if vk == 'detail' and el.get('detail'):
                    _ps, parent = find_element(doc, el.get('parent'))
                    if parent is None or parent.get('type') != 'view':
                        warnings.append('detail view %s has no parent view' % el.get('id'))
            elif kind == 'dim' and el.get('tol'):
                from .render import dimension_text
                tol = el['tol']
                bare = dimension_text(doc, sheet, dict(el, tol=None, role=None))
                if tol.get('kind') in ('pm', 'dev') and dimension_text(doc, sheet, el) == bare:
                    warnings.append('dimension %s tolerance matches the block tolerance and does not print'
                                    % el.get('id'))
    for letter, ids in letters.items():
        if len(ids) > 1:
            warnings.append('view letter %s is used more than once (%s)' % (letter, ', '.join(ids)))
    if doc.properties.get('tol') and doc.properties.get('tol_tiers'):
        warnings.append('the custom tol text replaces the tolerance tiers in the title block')
