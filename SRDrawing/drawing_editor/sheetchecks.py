"""What does not fit on the drawing, in the engineer's words, for the Checks tab (ADR-190): views on top of each other,
and anything on the title block, tolerance block, revision table, BOM table or border. Nothing here moves
an item; what prints on a block or the border stops Save to vault (ADR-289). The boxes are the agent helper's (agent._boxes), so both say the same."""
import math
import re

from sheet2d.layoutcheck import _touches, bom_rect, layout_bom
from sheet2d.model import FRAME_MARGIN, DrawingDocument, _sheet_wh, item_of, note_number

SLACK = 1.5          # mm: frames this close to each other share only empty paper
BLOCKS = {'the rev log': 'the revision table'}


def _touching(doc, sheet):
    """[(balloon, balloon)] whose circles overlap on the sheet: a dragged one, or no room (ADR-238)."""
    from sheet2d.canvas import balloon_radius
    found = [(el, float(el['x']), float(el['y']), balloon_radius(item_of(doc, el.get('bom_key')) or ''))
             for el in sheet.get('elements') or [] if el.get('type') == 'balloon']
    return [(a, b) for i, (a, x, y, r) in enumerate(found) for b, x2, y2, r2 in found[:i]
            if math.hypot(x - x2, y - y2) < r + r2 - SLACK]


def _leaders(doc, sheet, tables):
    """[(balloon, what its line runs over)] on one sheet (ADR-292): the BOM table, another balloon, another balloon's line.
    Read from where the balloons are now, so it follows a drag. Two balloons that touch are `_touching`'s."""
    from sheet2d.callouts import _through, crosses
    from sheet2d.canvas import balloon_radius
    from sheet2d.layoutcheck import _crosses
    found = [(el, (float(el['x']), float(el['y']), float(el['ax']), float(el['ay'])),
              balloon_radius(item_of(doc, el.get('bom_key')) or ''))
             for el in sheet.get('elements') or [] if el.get('type') == 'balloon']
    out = [(el, 'the BOM table') for el, p, _r in found if any(_crosses(p[:2], p[2:], t) for t in tables)]
    for i, (el, p, r) in enumerate(found):
        for j, (other, q, r2) in enumerate(found):
            if i == j or math.hypot(p[0] - q[0], p[1] - q[1]) < r + r2:
                continue
            if _through(p, q, r2):
                out.append((el, _name(doc, sheet, other).lower()))
            elif j < i and not _through(q, p, r) and crosses(p[:2], p[2:], q[:2], q[2:]):
                out.append((el, 'the line of %s' % _name(doc, sheet, other).lower()))
    return out


def _short(text, n=28):
    text = ' '.join(str(text).split())
    return text if len(text) <= n else text[:n - 1].rstrip() + '\u2026'


def _name(doc, sheet, el):
    kind = el.get('type')
    if kind == 'view':
        return el.get('label') or 'A view'
    if kind == 'dim':
        from sheet2d.render import dimension_text
        return 'Dimension %s' % _short(dimension_text(doc, sheet, el))
    if kind == 'hole':
        from sheet2d.render import hole_lines
        return 'Hole callout %s' % _short(hole_lines(doc, el)[0])
    if kind == 'balloon':
        return 'Balloon %s' % (item_of(doc, el.get('bom_key')) or '')
    if kind == 'text_note':
        from sheet2d.richtext import plain_text
        return 'Note %s' % _short(plain_text(el.get('paras')))
    if kind == 'note_flag':
        return 'Flag %s' % (note_number(doc, el.get('note_key')) or '')
    return {'rev_mark': 'Rev marker %s' % (el.get('rev') or ''), 'weld': 'Weld symbol', 'weld_key': 'The weld key', 'weld_table': 'The weld table',
            'notes': 'The notes list'}.get(kind)


def _no_balloon(doc):
    """One line for the BOM items no balloon on any sheet points at (ADR-201)."""
    has = {el.get('bom_key') for sheet in doc.sheets for el in sheet.get('elements') or [] if el.get('type') == 'balloon'}
    left = [str(item_of(doc, row.get('key'))) for row in doc.bom if row.get('shown', True) and row.get('key') not in has]
    if not has or not left:
        return []
    return [{'text': 'No balloon for BOM item%s %s' % ('' if len(left) == 1 else 's', _some(left)),
             'sheet': doc.sheets[0].get('id'), 'id': '', 'kind': ''}]


NUMBER_LINES = 6       # more BOM rows with no number than this share one line, so the other problems stay in sight


def no_number(doc):
    """One line for each BOM row that shows no Spark part number and no maker's number (Daniel 2026-12-23, ADR-227), one for
    all of them when they are many (ADR-238); a click finds the row, or the first. Save to vault waits for them
    (`vault_stops`)."""
    from sheet2d.bomlink import rows_without_number
    rows = rows_without_number(doc)
    if len(rows) > NUMBER_LINES:
        return [{'text': "%d BOM items have no part number (%s); they are red in the BOM tab. Give each its number in Fusion, or "
                         "type the maker's number in MFR P/N" % (len(rows), _some([str(r.get('item')) for r in rows])),
                 'sheet': doc.sheets[0].get('id'), 'id': '', 'kind': '', 'bom_key': rows[0].get('key')}]
    return [{'text': "BOM item %s (%s) has no part number; give it its number in Fusion, or type the maker's number in MFR P/N"
                     % (row.get('item'), _short(row.get('desc') or row.get('name') or 'no description', 40)),
             'sheet': doc.sheets[0].get('id'), 'id': '', 'kind': '', 'bom_key': row.get('key')}
            for row in rows]


def listed_parts(doc, records):
    """The ids of the Fusion parts whose BOM row `no_number` names, so that Checks says it once (ADR-246). A part whose
    row got its number on the drawing only is not among them: Fusion still lacks it."""
    from sheet2d.bomlink import rows_without_number
    from srdp_lifecycle.part_numbers import bom_cells, with_name_fields
    rows = {(row.get('desc') or '').strip() for row in rows_without_number(doc)}
    return {rec.get('id') for rec in with_name_fields(records) if bom_cells(rec)['desc'] in rows}


def on_blocks(doc, rendered=None):
    """[(sheet, element or None, line)]: what prints on the title block, tolerance block, revision table or border, in
    the engineer's words (ADR-289)."""
    from sheet2d.layoutcheck import printed_on_blocks
    out = []
    for sheet, el, words, names in printed_on_blocks(doc, rendered):
        name = _name(doc, sheet, el) if el else ''
        if not name:
            name = 'The BOM table' if el and el['type'] == 'bom' else '"%s"' % _short(words) if words else 'A line'
        where = ' (sheet %d)' % (doc.sheets.index(sheet) + 1) if len(doc.sheets) > 1 else ''
        out += [(sheet, el, '%s %s %s%s' % (name, 'runs over' if n == 'the border' else 'is on', BLOCKS.get(n, n), where)) for n in names]
    return out


def overlap_stops(found):
    """The line that stops Save to vault for what `on_blocks` found, or none (handbuilt-cad DRAWING-RULES 13a, ADR-289)."""
    return ['%s. Move %s clear' % (_some([line for _s, _e, line in found]), 'it' if len({id(el) for _s, el, _l in found}) == 1 else 'them')] if found else []


def vault_stops(doc):
    """What on the drawing stops Save to vault, one line each: words or limits that say something else than the model
    (ADR-319), a part whose process nobody picked, so its tolerance block is empty (ADR-301), and a BOM row with no part
    number (ADR-227)."""
    from sheet2d.bomlink import rows_without_number
    from sheet2d.model import PROCESS_OPEN, process_open
    from sheet2d.modelrule import problems
    out = problems(doc) + ([PROCESS_OPEN.rstrip('.')] if process_open(doc.properties) else [])
    rows = rows_without_number(doc)
    if not rows:
        return out
    items = [str(row.get('item')) for row in rows]
    return out + ["BOM item%s %s: no part number. Every part needs a Spark part number or a maker's number: set it in Fusion "
            'and click Rebuild, or type the maker\'s number in MFR P/N on the drawing'
            % ('' if len(items) == 1 else 's', _some(items))]


def blank_views(doc):
    """[(sheet, view, line)]: views that print "Out of date" in place of their lines (ADR-114). They stop Save to vault."""
    from sheet2d.render import out_of_date
    many = len(doc.sheets) > 1
    return [(sheet, el, '%s%s prints "Out of date", not the model' % (_name(doc, sheet, el), ' (sheet %d)' % (n + 1) if many else ''))
            for n, sheet in enumerate(doc.sheets) for el in sheet.get('elements') or []
            if el.get('type') == 'view' and out_of_date(doc, el)]


def _typed_fasteners(doc):
    """One line for the screws, nuts and washers whose number is not SR Fastener's (ADR-201)."""
    from srdp_lifecycle.hardware import typed_fastener
    bad = [str(item_of(doc, row.get('key'))) for row in doc.bom
           if row.get('shown', True) and typed_fastener(row.get('pn'), row.get('desc'), row.get('mfr'))]
    if not bad:
        return []
    return [{'text': 'BOM item%s %s: insert with SR Fastener' % ('' if len(bad) == 1 else 's', _some(bad)),
             'sheet': doc.sheets[0].get('id'), 'id': '', 'kind': ''}]


def _not_stainless(doc):
    """One line for the SR Fastener screws, nuts and washers in another finish than stainless (ADR-263)."""
    from srdp_lifecycle.hardware import other_finish
    found = [(row, other_finish(row.get('pn'), row.get('desc'), row.get('mfr'))) for row in doc.bom if row.get('shown', True)]
    bad = ['%s (%s)' % (item_of(doc, row.get('key')), finish) for row, finish in found if finish]
    if not bad:
        return []
    first = next(row for row, finish in found if finish)
    return [{'text': 'BOM item%s %s: not stainless. Stainless is the default for fasteners; keep another finish only when the job asks for it'
                     % ('' if len(bad) == 1 else 's', _some(bad)),
             'sheet': doc.sheets[0].get('id'), 'id': '', 'kind': '', 'bom_key': first.get('key')}]


def drafting(doc, skip=(), slopes=None):
    """Drafting practice (`sheet2d.draftcheck`), one line each: sizes on a 3D view on every drawing, the rest on a part's. A check that
    breaks says so, so no line always means looked at and fine. slopes: the model's, once they are read."""
    from sheet2d.draftcheck import angles_not_true, on_3d_views, problems
    from sheet2d.formedpart import repeats

    def name(sheet, el):
        return _name(doc, sheet, el) or ('The BOM table' if el.get('type') == 'bom' else 'A label')
    try:
        found = on_3d_views(doc, name) + repeats(doc, name) + angles_not_true(doc, name, slopes) + problems(doc, name, skip)
    except Exception as exc:        # a line that says so, never an editor that does not open
        return [{'text': 'The drafting check did not run on this drawing (%s); report it' % (exc or type(exc).__name__),
                 'sheet': doc.sheets[0].get('id'), 'id': None, 'kind': 'view'}]
    many = len(doc.sheets) > 1
    return [{'text': text[:1].upper() + text[1:] + (' (sheet %d)' % (doc.sheets.index(sheet) + 1) if many and sheet else ''),
             'sheet': (sheet or doc.sheets[0]).get('id'), 'id': el['id'] if el else None, 'kind': el['type'] if el else 'view'}
            for text, sheet, el in found]


def _some(items):
    return ', '.join(items[:8]) + (' and %d more' % (len(items) - 8) if len(items) > 8 else '')


def _apart(a, b):
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def _on_hidden(place, a):
    """True when an anchor's feature shows in this view only as a hidden (dashed) line. A visible line in the same place,
    or a point on no line at all, is fine."""
    from sheet2d.anchors import ROUND_KINDS, _dir_deg, _round_distance, _seg_distance, snap_index
    idx = snap_index(place['geom'])
    tol, u, v, kind = idx.size * 1e-4 + 1e-6, float(a['u']), float(a['v']), a.get('kind')
    if kind == 'center' or kind in ROUND_KINDS:
        near = [r for r in idx.rounds if math.hypot(r['c'][0] - u, r['c'][1] - v) <= tol
                and (kind == 'center' or abs(r['r'] - float(a.get('r') or 0.0)) <= tol)]
    else:
        near = [e for e in idx.edges if _seg_distance(e['a'], e['b'], u, v)[0] <= tol]
        if kind == 'edge' and a.get('a'):
            way = _dir_deg(a['b'][0] - a['a'][0], a['b'][1] - a['a'][1])
            near = [e for e in near if _apart(way, _dir_deg(e['b'][0] - e['a'][0], e['b'][1] - e['a'][1])) < 1.0]
        elif kind == 'vertex':
            near += [r for r in idx.rounds if (_round_distance(r, u, v) or 0.0) <= tol and r['kind'] == 'arc']
    return bool(near) and all(n['style'] == 'hid' for n in near)


def hidden_dims(doc):
    """[(sheet, element)]: dimensions and hole callouts on something the view shows only as a hidden line. Daniel
    2026-12-22: a dimension goes where its feature can clearly be seen (ADR-206)."""
    from sheet2d.anchors import view_place
    out = []
    for sheet in doc.sheets:
        views = {el.get('id'): el for el in sheet.get('elements') or [] if el.get('type') == 'view'}
        for el in sheet.get('elements') or []:
            if el.get('type') not in ('dim', 'hole') or el.get('view') not in views:
                continue
            place = view_place(doc, sheet, views[el['view']])
            if place is not None and any(_on_hidden(place, a) for a in (el.get('anchors') or {}).values() if not a.get('lost')):
                out.append((sheet, el))
    return out


# words that name what passes through or sits in a feature, or another part (handbuilt-cad `dwg.NAMING_WORDS`,
# DRAWING-RULES 105, 106): a part drawing names a feature by its own shape
NAMING_WORDS = ('COIL', 'WIRE', 'WIRES', 'LUG', 'LUGS', 'CABLE', 'CABLES', 'STRAP', 'STRAPS', 'RELAY', 'RELAYS', 'FUSE',
                'FUSES', 'BLADE', 'BLADES', 'GND', 'GROUND', 'POS', 'NEG', 'BUSBAR', 'BUS BAR', 'HARNESS', 'TERMINAL',
                'TERMINALS', 'CONTACT FACE', 'CONTACT FACES', 'MATING PART', 'MATING PARTS', 'BY FITTING')


def naming_list(local=None):
    """NAMING_WORDS with the words this PC's local.toml adds and without the ones it allows, under handbuilt-cad's own names:
    [drawing] naming_words_add and naming_words_ok, each a list (ADR-234)."""
    from sheet2d.settings import read_local
    own = (read_local() if local is None else local).get('drawing') or {}
    add, ok = ([' '.join(str(w).upper().split()) for w in own.get('naming_words_' + k) or []] for k in ('add', 'ok'))
    return [w for w in dict.fromkeys(NAMING_WORDS + tuple(add)) if w and w not in ok]


def naming_words(text, words=NAMING_WORDS):
    """The `words` in a text, whole words, each once, as written in the list."""
    if not words:
        return []
    out = []
    find = r'(?<![A-Za-z0-9])(%s)(?![A-Za-z0-9])' % '|'.join(re.escape(w) for w in sorted(words, key=len, reverse=True))
    for hit in re.findall(find, ' '.join(str(text or '').split()), re.I):
        if hit.upper() not in out:
            out.append(hit.upper())
    return out


def _own_words(doc, sheet, el):
    """The text the engineer typed on an item of a part drawing: a note, a dimension's or hole callout's own text, a
    view's label, the names given to distances on the Dimensions sheet."""
    kind = el.get('type')
    if kind == 'text_note':
        from sheet2d.richtext import plain_text
        return plain_text(el.get('paras'))
    if kind in ('dim', 'hole'):
        from sheet2d.annotate import TEXT_FIELDS
        return ' '.join(str(el.get(k) or '') for k in TEXT_FIELDS)
    if kind == 'view':
        return el.get('label') or ''
    from sheet2d.annotate import TEXT_FIELDS
    typed = [str(o.get(k) or '') for o in el.get('own') or [] for k in TEXT_FIELDS]        # on a size the drawing writes (ADR-295)
    return ' '.join([str(e.get('name') or '') for e in el.get('edits') or []] + typed)


def naming_checks(doc):
    """[(sheet or None, item or None, line)] for a part drawing: text that names a wire, a mating part or a use where
    the feature's own shape belongs (handbuilt-cad DRAWING-RULES 105, 106). The title block and the rev log are not read."""
    if doc.bom:
        return []
    tail = ': name a feature by its shape (SLOT, NOTCH, TAB), not by what goes in it'
    out, listed = [], naming_list()
    for note in doc.notes:
        words = naming_words(note.get('text'), listed)
        if words:
            out.append((None, None, 'Note "%s" says %s%s' % (_short(note.get('text')), ', '.join(words), tail)))
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            words = naming_words(_own_words(doc, sheet, el), listed)
            if words:
                out.append((sheet, el, '%s says %s%s' % (_name(doc, sheet, el) or 'A label', ', '.join(words), tail)))
    return out


def sheet_checks(ses, printed=()):
    """[{text, sheet, id, kind}]: one line per problem; id and kind name the item a click selects. printed: `on_blocks` of the
    drawing; each is listed, once."""
    from .agent import _boxes
    doc = DrawingDocument.from_dict(ses.doc)
    blank = [] if ses.views.busy() else blank_views(doc)       # while views are being drawn that is no news
    out = [{'text': line, 'sheet': sheet.get('id'), 'id': el['id'], 'kind': 'view', 'rebuild': True} for sheet, el, line in blank]
    out += no_number(doc) + _no_balloon(doc) + _typed_fasteners(doc) + _not_stainless(doc)
    from sheet2d.partdims import SHEET, face_checks
    from sheet2d.smallsteps import step_checks
    for text, sheet, view, size in face_checks(doc):    # one click adds the size where the sheet can hold it (ADR-248)
        out.append({'text': text[:1].upper() + text[1:], 'sheet': sheet['id'] if sheet else SHEET,
                    'id': view['id'] if view else None, 'kind': 'view', 'size': size})
    for text, sheet, view in step_checks(doc):      # with the model, one click adds the detail (ADR-248)
        out.append({'text': text[:1].upper() + text[1:], 'sheet': sheet['id'], 'id': view['id'], 'kind': 'view',
                    'detail': ses.step is not None})
    from sheet2d.ownsize import lost
    for sheet, el, typed in lost(doc):
        out.append({'text': '%s was typed on a size the model no longer has, so it does not print: type it again where it belongs' % typed,
                    'sheet': sheet['id'], 'id': el.get('id'), 'kind': el['type']})
    if ses.rescaled:            # until the engineer gives the view another scale (ADR-332)
        from .links import shown_scales
        now = shown_scales(ses.doc)
        out += [{'text': '%s went from scale %s to %s with the last Rebuild, to fit its sheet: look at its sizes and notes' % (_name(doc, sheet, el), *ses.rescaled[el['id']]),
                 'sheet': sheet['id'], 'id': el['id'], 'kind': 'view'}
                for sheet in doc.sheets for el in sheet.get('elements') or [] if el.get('type') == 'view' and el['id'] in ses.rescaled
                and now[el['id']] == ses.rescaled[el['id']][1]]
    hidden = {el['id'] for _s, el in hidden_dims(doc)}
    from sheet2d.autodims import crossing_overalls
    crossing = {el['id'] for _s, el in crossing_overalls(doc)}
    out += drafting(doc, crossing, (ses.model_features() or {}).get('slopes'))
    naming = naming_checks(doc)
    block = next(((sh, el) for sh in doc.sheets for el in sh.get('elements') or [] if el.get('type') == 'notes'), None)
    out += [{'text': line, 'sheet': (block[0] if block else doc.sheets[0]).get('id'), 'id': block[1]['id'] if block else None,
             'kind': 'notes'} for sh, _el, line in naming if sh is None]
    parts = layout_bom(doc)['segments']
    for index, sheet in enumerate(doc.sheets):
        by_id = {el.get('id'): el for el in sheet.get('elements') or []}
        wide, high = _sheet_wh(doc, sheet)
        room = (FRAME_MARGIN, FRAME_MARGIN, wide - FRAME_MARGIN, high - FRAME_MARGIN)
        zones, items = [], {}
        for x0, y0, x1, y1, what in _boxes(ses, sheet_id=sheet.get('id')):
            # '<type> <id>' or 'caption of view <id>'; an id made from a part's name has spaces in it
            ident = what.split('caption of view ', 1)[1] if what.startswith('caption of view ') else what.split(' ', 1)[-1]
            if ident in by_id:
                items.setdefault(ident, []).append((x0, y0, x1, y1))
            else:
                zones.append((BLOCKS.get(what, what), (x0, y0, x1, y1)))
        where = ' (sheet %d)' % (index + 1) if len(doc.sheets) > 1 else ''

        def add(el, text):
            out.append({'text': text + where, 'sheet': sheet.get('id'), 'id': el['id'], 'kind': el['type']})
        for el in by_id.values():
            if el.get('id') in hidden:
                add(el, '%s is on a hidden line: use a view that shows it' % _name(doc, sheet, el))
            for sh, item, line in naming:
                if item is el:
                    add(el, line)
            if el.get('id') in crossing:        # handbuilt-cad DRAWING-RULES 62 (ADR-221, ADR-323)
                add(el, '%s crosses lines of its view or another dimension line on either side: give this size in another view' % _name(doc, sheet, el))
        for a, b in _touching(doc, sheet):
            add(a, '%s touches %s' % (_name(doc, sheet, a), _name(doc, sheet, b).lower()))
        for el, what in _leaders(doc, sheet, [bom_rect(seg) for seg in parts if seg.get('sheet') == sheet.get('id') and seg.get('rows')]):
            add(el, 'The line of %s runs over %s' % (_name(doc, sheet, el).lower(), what))
        views = []
        for ident, boxes in items.items():
            el = by_id[ident]
            name = _name(doc, sheet, el)
            if not name:
                continue
            hit = [z for z, rect in zones if any(_touches(b, rect) for b in boxes)]
            if any(b[0] < room[0] - 0.05 or b[1] < room[1] - 0.05 or b[2] > room[2] + 0.05 or b[3] > room[3] + 0.05 for b in boxes):
                add(el, '%s runs over the border' % name)
            for z in hit:
                add(el, '%s is on %s' % (name, z))
            if el['type'] == 'view':
                b = boxes[0]
                for other, name2, c in views:
                    if min(b[2], c[2]) - max(b[0], c[0]) > SLACK and min(b[3], c[3]) - max(b[1], c[1]) > SLACK:
                        add(el, '%s is on top of %s' % (name, name2))
                views.append((el, name, b))
    said = {(line['text'], line['id']) for line in out}
    for sheet, el, text in printed:     # what stops Save to vault is always listed, also a leader no frame shows
        ident = el['id'] if el else None
        if (text, ident) not in said:
            out.append({'text': text, 'sheet': sheet.get('id'), 'id': ident, 'kind': el['type'] if el else 'view'})
    return out
