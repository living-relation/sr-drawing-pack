"""Weldment drawings (ADR-161; handbuilt-cad DRAWING-RULES 87-97): an assembly the engineer marks as welded.

    tolerance block   the one simple block with the weldment values (92, ADR-218; annotate.block_text)
    cut list          the BOM table prints ITEM, QTY, DESCRIPTION, MATERIAL / STOCK, LENGTH and both cut angles (93);
                      MATERIAL says SEE CUT LIST; the BOM data itself does not change
    weld symbols      ISO 2553:2019 system B: below the reference line = arrow side, above = other side (87-90)
    key and notes     (89, 91, 94)

Ported from handbuilt-cad `drawing/sheetmetal.py` at 9eaa315 (credit: handbuilt-cad, read-only, ADR-009). Plain Python;
`vieweng.cutlist` reads stock, lengths and angles from the model: the cut list is never typed (ADR-134).
"""
import math
import re

from .canvas import leader
from .features import num
from .font import text_width_mm
from .annotate import units_key
from .units import degrees_text, shown_units

KEY = 'weldment'
IN = 25.4
MATERIALS = {
    'steel': ('Steel', '135', 'ISO 5817-C'),
    'stainless': ('Stainless steel', '141', 'ISO 5817-C'),
    'aluminum': ('Aluminum', '141', 'ISO 10042-C'),
}
PROCESSES = {'135': 'MAG', '141': 'TIG'}
KINDS = {'fillet': 'Fillet', 'square': 'Square butt', 'V': 'V butt', 'bevel': 'Bevel butt'}
SIDES = {'arrow': 'Arrow side', 'other': 'Other side', 'both': 'Both sides'}
LETTERS = ('z', 'a', 's')
HEADS = ('ITEM', 'QTY', 'DESCRIPTION', 'MATERIAL / STOCK', 'LENGTH', 'ANGLE 1', 'ANGLE 2')
COLS = (10, 9, 50, 60, 21, 16, 16)              # as wide as the BOM it stands in for
COLS_COMPACT = (9, 8, 39, 40, 16, 14, 14)
H, SYM = 2.3, 3.4                                # text and symbol height (sheet mm)
TEXT_AT = 2.3                                    # a size sits this far off the reference line (mm)
REF_LEN = 28.0
KEY_W, KEY_H = 122.0, 42.0


def data_of(props):
    d = (props or {}).get(KEY)
    return d if isinstance(d, dict) else None


def _material(d):
    return MATERIALS.get(d.get('material') or 'steel', MATERIALS['steel'])


def row_material(row):
    """A piece's material. Welded pieces are often the same material as the whole design, which Fusion cannot tell from
    a material nobody chose, so the BOM leaves it blank; the cut list prints it and `warnings` asks for a look."""
    return str(row.get('mat') or row.get('mat_default') or '').strip()


def guess_material(rows):
    """The weld material the BOM's materials mean, or 'steel'."""
    text = ' '.join(row_material(r) for r in rows or []).lower()
    if 'stainless' in text or '304' in text or '316' in text:
        return 'stainless'
    return 'aluminum' if 'alum' in text or '6061' in text or '5052' in text else 'steel'


# ---------------------------------------------------------------- what the engineer sets
def mark(doc, on, cuts=None):
    """Mark the assembly as welded, or not. cuts: {component name: {'length', 'angles'}} from the model."""
    if not on:
        ours = (doc.properties.pop(KEY, None) or {}).get('sheets') or []
        from .model import notes_with_auto
        drop = ('weld', 'weld_key', 'weld_table') + (() if notes_with_auto(doc) else ('notes',))
        for sheet in doc.sheets:
            sheet['elements'] = [e for e in sheet.get('elements') or [] if e.get('type') not in drop]
        doc.sheets[:] = [s for s in doc.sheets if s.get('id') not in ours
                         or any(e.get('type') != 'bom' for e in s.get('elements') or [])]
        return
    if not doc.bom:
        raise ValueError('a weldment is an assembly: this drawing has no BOM')
    d = dict(data_of(doc.properties) or {'material': guess_material(doc.bom), 'notes': {}})
    if cuts is not None:
        d['cuts'] = cuts
    doc.properties[KEY] = d


def follow_material(doc):
    """The weld material is what the pieces are made of in the model, never typed (ADR-319)."""
    d = data_of(doc.properties)
    if d is not None and doc.bom and d.get('material') != guess_material(doc.bom):
        doc.properties[KEY] = dict(d, material=guess_material(doc.bom))


def _need(doc):
    d = data_of(doc.properties)
    if d is None:
        raise ValueError('mark the assembly as a weldment first')
    return d


SHAPES = {'tube': 'TUBE', 'square_tube': 'SQ TUBE', 'round_tube': 'ROUND TUBE', 'bar': 'BAR', 'round_bar': 'ROUND BAR',
          'section': 'SECTION', 'plate': 'PL'}


def stock_text(cut, units):
    """The stock a piece is cut from, as the model shows it: 'SQ TUBE 1.000 x 1.000 x .083 WALL', 'PL .250'."""
    if not cut or cut.get('shape') not in SHAPES:
        return ''
    dims = [num(v, units) for v in cut.get('dims') or []]
    if cut['shape'].startswith('round') and dims:
        dims[0] = '⌀' + dims[0]
    return '%s %s%s' % (SHAPES[cut['shape']], ' x '.join(dims), ' WALL' if cut['shape'].endswith('tube') else '')


def cut_row(props, row):
    """{'stock', 'length' (mm or None), 'a1', 'a2' (degrees or None)} of one BOM row: all from the model (ADR-134)."""
    cuts = (data_of(props) or {}).get('cuts') or {}
    found = [cuts[n] for n in list(row.get('names') or []) + [row.get('name')] if n in cuts]
    cut = found[0] if found and (len(found) == 1 or not row.get('sub')) else {}     # a sub-assembly of several pieces has no one stock
    angles = cut.get('angles') or (None, None)
    units = shown_units(props)          # a stock size is a name, not a size to hold: .083 wall, never .08 (ADR-279)
    parts = [stock_text(cut, units if units_key(units) == 'mm' else 'in'), row_material(row)]
    return {'stock': ', '.join(t for t in parts if t), 'length': cut.get('length'), 'a1': angles[0], 'a2': angles[1]}


def _deg(v):
    return '-' if v is None else degrees_text(v) + '°'


def table(props):
    """(heads, widths, compact widths, cells of a row) of the cut list, or None for a drawing that is no weldment."""
    if data_of(props) is None:
        return None
    units = shown_units(props)

    def cells(row):
        from .canvas import bom_row_cells
        item, qty, _pn, desc, _mfr, _mat = bom_row_cells(row)
        c = cut_row(props, row)
        return [item, qty, desc, c['stock'], num(c['length'], units) if c['length'] else '-', _deg(c['a1']), _deg(c['a2'])]
    return HEADS, COLS, COLS_COMPACT, cells


# ---------------------------------------------------------------- tolerance block, material, notes
def _generated(props):
    _label, process, quality = _material(data_of(props))
    return [
        ('system', 'WELD SYMBOLS PER ISO 2553:2019, SYSTEM B: SYMBOL BELOW THE REFERENCE LINE = ARROW SIDE, ABOVE = OTHER '
                   'SIDE.'),
        ('sizes', 'FILLET SIZES z ARE LEG LENGTH%s. PROCESS NUMBERS PER ISO 4063 (%s = %s). WELD QUALITY %s.' % (
            '' if units_key(props.get('units') or 'mm') == 'in' else ', a THROAT', process, PROCESSES[process], quality)),
        ('tol', 'GENERAL TOLERANCES FOR THE WELDED ASSEMBLY: SEE TOLERANCE BLOCK. EACH ITEM HAS ITS OWN PIECE DRAWING.'),
        ('cut', 'CUT LIST: LENGTH = LONG POINT TO LONG POINT. ANGLE = CUT ANGLE FROM SQUARE (0° = SQUARE).'),
        ('bolted', 'PARTS BOLTED ON AFTER WELDING ARE SHOWN ON THE PARENT ASSEMBLY DRAWING, NOT HERE.'),
    ]


def note_rows(props):
    """[{'key', 'text', 'generated', 'stale'}]: our notes with the engineer's wording, then the ones they added (rule
    100, as for sheet metal)."""
    d = data_of(props)
    if d is None:
        return []
    typed, out = d.get('notes') or {}, []
    for key, text in _generated(props):
        edit = typed.get(key)
        out.append({'key': key, 'text': edit['text'] if edit else text, 'generated': text,
                    'stale': bool(edit) and edit.get('from') != text})
    return out + [{'key': k, 'text': v['text'], 'generated': None, 'stale': False} for k, v in typed.items()
                  if k.startswith('added')]


def notes(props):
    return [r['text'] for r in note_rows(props) if r['text']]


def set_note(doc, key, text):
    """As `sheetmetal.set_note`: '' drops a note, None brings our own words back, key None adds one."""
    d = _need(doc)
    mine = {k: dict(v) for k, v in (d.get('notes') or {}).items()}
    own = dict(_generated(doc.properties))
    text = None if text is None else ' '.join(str(text).split())
    if key is None:
        if not text:
            raise ValueError('type the note first')
        used = [int(k[5:]) for k in mine if k.startswith('added')]
        mine['added%d' % (max(used or [0]) + 1)] = {'text': text}
    elif key in own:
        if text is None or text == own[key]:
            mine.pop(key, None)
        else:
            mine[key] = {'text': text, 'from': own[key]}
    elif key in mine:
        if text:
            mine[key] = {'text': text}
        else:
            mine.pop(key)
    else:
        raise ValueError('no note %r' % key)
    doc.properties[KEY] = dict(d, notes=mine)


# ---------------------------------------------------------------- where the key and the notes go
NOTES_W = (128.0, 180.0)
NARROW_W = (96.0, 72.0, 52.0)     # on a crowded sheet
GAP = 3.0
HANG = 5.0              # a note's wrapped lines hang this far right of its number


def _notes_height(doc, width, sheet=None):
    from .canvas import Sheet, draw_notes
    from .model import notes_with_auto
    return -draw_notes(Sheet(), 0.0, 0.0, notes_with_auto(doc, sheet), width=width) + 1.0


def _taken(doc, index, sheet, leaders=True):
    from .layoutcheck import caption_box, element_box, keepouts
    from .model import _sheet_wh, notes_with_auto
    from .richtext import note_box
    width, height = _sheet_wh(doc, sheet)
    out = [rect for _name, rect in keepouts(doc, sheet, index, width, height)]
    for el in sheet.get('elements') or []:
        kind = el.get('type')
        if kind == 'notes' and notes_with_auto(doc, sheet):
            w = float(el.get('width') or 136) + HANG
            out.append((float(el['x']), float(el['y']) - _notes_height(doc, w - HANG, sheet), float(el['x']) + w, float(el['y'])))
        elif kind == 'text_note':
            out.append(note_box(el))
        elif kind == 'balloon' and el.get('ax') is not None:
            b = element_box(doc, el)
            if leaders:
                out.append((min(b[0], el['ax']), min(b[1], el['ay']), max(b[2], el['ax']), max(b[3], el['ay'])))
        out += [b for b in (element_box(doc, el), caption_box(doc, sheet, el) if kind == 'view' else None) if b]
    return out + _bom_boxes(doc, sheet), width, height


def _tables(doc, index, sheet):
    from .layoutcheck import keepouts
    from .model import _sheet_wh
    width, height = _sheet_wh(doc, sheet)
    return [rect for _name, rect in keepouts(doc, sheet, index, width, height)] + _bom_boxes(doc, sheet), width, height


def _bom_boxes(doc, sheet):
    from .model import layout_bom
    out = []
    for seg in layout_bom(doc)['segments']:
        if seg.get('sheet') == sheet.get('id') and seg.get('rows'):
            w = sum(COLS_COMPACT if seg.get('anchor') == 'bottom_left' else COLS)
            out.append((seg['x1'] - w, seg['bottom'], seg['x1'], seg['ytop']))
    return out


def _free(taken, width, height, w, h, top):
    """The top left corner of a free w x h spot, leftmost and lowest (or highest) first, or None."""
    from .model import FRAME_MARGIN
    m = FRAME_MARGIN + GAP
    rows = [m + 4.0 * i for i in range(max(0, int((height - 2 * m - h) / 4.0)) + 1)] if h <= height - 2 * m else []
    for y in ([height - m - h - (y - m) for y in rows] if top else rows):
        x = m
        while x + w <= width - m:
            hit = next((r for r in taken if x < r[2] + GAP and r[0] < x + w + GAP and y < r[3] + GAP and r[1] < y + h + GAP),
                       None)
            if hit is None:
                return x, y + h
            x = max(hit[2] + GAP + 0.01, x + 1.0)
    return None


def notes_spot(doc, sheet):
    """{x, y, width} of a free place for this sheet's notes block: one with room to grow first, then one the notes
    just fit, then one a balloon's leader may cross. On a full sheet they go over the views, never over a table."""
    index = next(i for i, s in enumerate(doc.sheets) if s is sheet)
    for leaders, room, widths in ((True, 25.0, NOTES_W), (True, 0.0, NOTES_W + NARROW_W), (False, 0.0, NOTES_W + NARROW_W)):
        taken, width, height = _taken(doc, index, sheet, leaders)
        for w in widths:
            spot = _free(taken, width, height, w + HANG, max(room, _notes_height(doc, w, sheet)), False)
            if spot:
                return {'x': round(spot[0], 3), 'y': round(spot[1], 3), 'width': float(w)}
    w = NOTES_W[0]
    taken, width, height = _tables(doc, index, sheet)
    spot = _free(taken, width, height, w + HANG, _notes_height(doc, w, sheet), False)
    return {'x': round(spot[0], 3), 'y': round(spot[1], 3), 'width': w} if spot else {'x': 14.0, 'y': 62.0, 'width': w}


def place_extras(doc, add_sheet):
    """The weld symbol key and the notes on free paper, on a sheet of their own when no sheet has the room (91, 94).
    add_sheet() makes a sheet and returns its id. What is already placed stays where the engineer put it."""
    have = {e.get('type') for s in doc.sheets for e in s.get('elements') or []}

    def put(kind, sizes):
        for index, sheet in enumerate(doc.sheets):
            taken, width, height = _taken(doc, index, sheet)
            for w, h in sizes:
                spot = _free(taken, width, height, w + HANG, h, sheet.get('id') in (_need(doc).get('sheets') or []))
                if spot:
                    el = {'id': kind, 'type': kind, 'x': round(spot[0], 3), 'y': round(spot[1], 3)}
                    if kind == 'notes':
                        el['width'] = w
                    sheet['elements'].append(el)
                    return True
        return False
    for kind, sizes in (('notes', [(w, _notes_height(doc, w)) for w in NOTES_W]), ('weld_key', [(KEY_W, KEY_H)])):
        if kind not in have and not put(kind, sizes):
            sid = add_sheet()
            doc.properties[KEY] = dict(_need(doc), sheets=list(_need(doc).get('sheets') or []) + [sid])
            put(kind, sizes)


# ---------------------------------------------------------------- weld symbols
def _positive(v, what):
    v = float(v)
    if not math.isfinite(v) or v <= 0:
        raise ValueError('%s must be over 0' % what)
    return v


def clean_symbol(args, props):
    """The checked fields of a weld symbol from command args (sizes in the drawing's units, kept in mm)."""
    inch = units_key(props.get('units') or 'mm') == 'in'
    k = IN if inch else 1.0
    out = {}
    if 'kind' in args:
        if args['kind'] not in KINDS:
            raise ValueError('weld kind is one of: %s' % ', '.join(KINDS))
        out['kind'] = args['kind']
    if 'side' in args:
        if args['side'] not in SIDES:
            raise ValueError('weld side is one of: %s' % ', '.join(SIDES))
        out['side'] = args['side']
    if 'letter' in args:
        if args['letter'] not in LETTERS:
            raise ValueError('a weld size starts with its letter: z leg, a throat, s penetration (ISO 2553)')
        out['letter'] = args['letter']
    if inch and out.get('letter') == 'a':
        raise ValueError('inch drawings give fillet sizes as leg length z (handbuilt-cad rule 88)')
    for f, what in (('size', 'the weld size'), ('other_size', 'the other side size'), ('length', 'the weld length'),
                    ('gap', 'the gap between welds')):
        if f in args:
            out[f] = None if args[f] in (None, '') else _positive(args[f], what) * k
    if 'root_gap' in args:                      # groove welds: in the weld table only (handbuilt-cad DRAWING-RULES 103)
        out['root_gap'] = None if args['root_gap'] in (None, '') else _positive(args['root_gap'], 'the root gap') * k
    if 'angle' in args:
        out['angle'] = None if args['angle'] in (None, '') else _positive(args['angle'], 'the groove angle')
        if out['angle'] and out['angle'] >= 180:
            raise ValueError('the groove angle is under 180 degrees')
    for f in ('count', 'places'):
        if f in args:
            out[f] = None if args[f] in (None, '') else int(_positive(args[f], f))
    for f in ('all_around', 'field', 'flat'):
        if f in args:
            out[f] = bool(args[f])
    if 'process' in args:
        p = ''.join(c for c in str(args['process'] or '') if c.isdigit())[:3]
        out['process'] = p or None
    return out


def texts(el, props):
    """(arrow side size, other side size, length, tail) as printed. A weld size keeps three places in inches (z.125: no gauge
    has .13); its length and gap print as the drawing's sizes (ADR-279)."""
    units = props.get('units') or 'mm'
    letter = el.get('letter') or ('z' if (el.get('kind') or 'fillet') == 'fillet' else 's')     # s: butt weld depth

    def size(v):
        return letter + num(v, units) if v else ''
    a = size(el.get('size'))
    b = size(el.get('other_size') or el.get('size'))
    long = shown_units(props)
    length = num(el['length'], long) if el.get('length') else ''
    if length and el.get('count'):
        length = '%d x %s' % (el['count'], length)
        if el.get('gap'):
            length += ' (%s)' % num(el['gap'], long)
    tail = el.get('process') or _material(data_of(props) or {})[1]
    if (el.get('places') or 0) > 1:
        tail += ' %d PL' % el['places']
    number = (props.get(NUMBERS) or {}).get(el.get('id'))
    return a, b, length, number or tail


def _frame(el, props):
    """(direction, symbol centre x, reference line end x, texts) of a symbol whose line starts at (x, y)."""
    a, b, length, tail = texts(el, props)
    x = float(el['x'])
    direction = 1 if float(el.get('ax') if el.get('ax') is not None else x - 1) <= x else -1
    left = 2.6 + max(text_width_mm(a, H), text_width_mm(b, H)) + SYM / 2 + 1.0
    right = SYM / 2 + 4 + (text_width_mm(length, H) + 1.4 if length else 0)
    before, after = (left, right) if direction > 0 else (right, left)       # size left, length right, always
    total = max(REF_LEN, before + after)
    xm = x + direction * max(before, min(total / 2, total - after))
    return direction, xm, x + direction * total, (a, b, length, tail)


def box(el, props):
    """(x0, y0, x1, y1) of the symbol without its leader."""
    direction, _xm, xe, (_a, _b, _l, tail) = _frame(el, props)
    x, y = float(el['x']), float(el['y'])
    far = xe + direction * (3.2 + text_width_mm(tail, 2.2))
    return (min(x, far) - 1.4, y - SYM - 1.6, max(x, far) + 1.4, y + (5.4 if el.get('field') else SYM + 1.6))


def draw_symbol(sh, el, props):
    """One weld symbol: leader, reference line, ISO 2553 marks, sizes, length and the tail with the process."""
    x, y = float(el['x']), float(el['y'])
    direction, xm, xe, (a, b, length, tail) = _frame(el, props)
    if el.get('ax') is not None:
        ax, ay = float(el['ax']), float(el['ay'])
        if math.hypot(ax - x, ay - y) > 0.5:
            leader(sh, [(ax, ay), (x, y)])
    sh.line((x, y), (xe, y), 'vis')
    kind = el.get('kind') or 'fillet'
    for sg in {'arrow': (-1,), 'other': (1,)}.get(el.get('side') or 'arrow', (-1, 1)):
        top = y + sg * SYM
        if kind == 'fillet':            # the upright leg is always on the left
            sh.pl([(xm - SYM / 2, y), (xm - SYM / 2, top), (xm + SYM / 2, y)], 'vis')
        elif kind == 'square':
            for dx in (-0.8, 0.8):
                sh.line((xm + dx, y), (xm + dx, top), 'vis')
        elif kind == 'V':
            sh.pl([(xm - SYM * 0.55, top), (xm, y), (xm + SYM * 0.55, top)], 'vis')
        else:
            sh.pl([(xm - SYM / 2, top), (xm - SYM / 2, y), (xm + SYM / 2, top)], 'vis')
        if el.get('flat'):
            sh.line((xm - SYM * 0.7, top + sg), (xm + SYM * 0.7, top + sg), 'vis')
        size = a if sg < 0 else b
        if size:
            sh.txt(xm - SYM / 2 - 1.0, y + sg * TEXT_AT, size, h=H, ha='right')
        if length:
            sh.txt(xm + SYM / 2 + 1.4, y + sg * TEXT_AT, length, h=H, ha='left')
    if el.get('all_around'):
        sh.circle((x, y), 1.4, 'vis')
    if el.get('field'):
        sh.line((x, y), (x, y + 5.0), 'vis')
        sh.tri([(x, y + 5.0), (x + direction * 3.2, y + 4.0), (x, y + 3.0)])
    if tail:
        for s in (2.2, -2.2):
            sh.line((xe, y), (xe + direction * 2.2, y + s), 'vis')
        sh.txt(xe + direction * 3.2, y, tail, h=2.2, ha='left' if direction > 0 else 'right')
        if (props.get(NUMBERS) or {}).get(el.get('id')):        # the weld's number, boxed, stands for the process
            x0, x1 = sorted((xe + direction * 2.6, xe + direction * (3.8 + text_width_mm(tail, 2.2))))
            sh.pl([(x0, y - 1.9), (x1, y - 1.9), (x1, y + 1.9), (x0, y + 1.9)], 'thin', closed=True)


# ---------------------------------------------------------------- the weld table (ADR-221, handbuilt-cad DRAWING-RULES 103)
NUMBERS = 'weld_numbers'        # in the properties `props_of` hands out: {weld symbol id: 'W1'}
WELD_HEADS = ('WELD', 'TYPE', 'SIDE', 'SIZE', 'LENGTH', 'QTY', 'PROCESS', 'ANGLE', 'ROOT GAP')
WELD_COLS = (12, 34, 22, 24, 28, 10, 16, 13, 17)
WELD_ROW_H = 4.6                # `flatsheet.ROW_H`


def table_on(props):
    return bool((data_of(props) or {}).get('weld_table'))


def _same_weld(el):
    """What makes two welds one row: kind, side, sizes, length, process, contour, groove angle, root gap, all-around and
    field marks."""
    def r(v):
        return round(float(v), 3) if v else None
    return (el.get('kind') or 'fillet', el.get('side') or 'arrow', el.get('letter'), r(el.get('size')),
            r(el.get('other_size')), r(el.get('length')), el.get('count'), r(el.get('gap')), el.get('process'),
            bool(el.get('all_around')), bool(el.get('field')), bool(el.get('flat')), r(el.get('angle')), r(el.get('root_gap')))


def _welds(doc):
    return [el for sheet in doc.sheets for el in sheet.get('elements') or [] if el.get('type') == 'weld']


def weld_numbers(doc):
    """{weld symbol id: 'W1'}: numbered in sheet order, identical welds share a number. {} without the weld table."""
    if not table_on(doc.properties):
        return {}
    seen, out = {}, {}
    for el in _welds(doc):
        out[el.get('id')] = seen.setdefault(_same_weld(el), 'W%d' % (len(seen) + 1))
    return out


def props_of(doc):
    """The drawing's properties as the weld symbols read them: with each symbol's number when the weld table is on."""
    numbers = weld_numbers(doc)
    return dict(doc.properties, **{NUMBERS: numbers}) if numbers else doc.properties


def weld_rows(doc):
    """The weld table's rows, one per number: WELD, TYPE, SIDE, SIZE, LENGTH (FULL for a continuous weld), QTY (the
    places added up), PROCESS."""
    numbers, plain = weld_numbers(doc), doc.properties
    rows, at = [], {}
    for el in _welds(doc):
        n = numbers.get(el.get('id'))
        if n in at:
            rows[at[n]][5] += max(1, int(el.get('places') or 1))
            continue
        a, b, length, _tail = texts(el, plain)
        side = el.get('side') or 'arrow'
        size = a if side == 'arrow' else b if side == 'other' else a if a == b else '%s / %s' % (a, b)
        kind = KINDS[el.get('kind') or 'fillet'].upper()
        marks = [w for w, on in (('FLAT', el.get('flat')), ('ALL AROUND', el.get('all_around')), ('FIELD', el.get('field')))
                 if on]
        at[n] = len(rows)
        rows.append([n, ', '.join([kind] + marks), SIDES[side].upper(), size or '-', length or 'FULL',
                     max(1, int(el.get('places') or 1)), el.get('process') or _material(data_of(plain) or {})[1],
                     _deg(el['angle']) if el.get('angle') else '-',
                     num(el['root_gap'], plain.get('units') or 'mm') if el.get('root_gap') else '-'])
    return [[str(c) for c in row] for row in rows]


def table_size(doc):
    """(width, height) of the weld table as it prints now; it grows down from its top left corner."""
    return float(sum(WELD_COLS)), WELD_ROW_H * (2 + max(1, len(weld_rows(doc))))


def draw_weld_table(sh, el, doc):
    from .flatsheet import draw_table
    rows = weld_rows(doc) or [['-', 'NO WELD SYMBOL YET', '', '', '', '', '', '', '']]
    draw_table(sh, float(el['x']), float(el['y']), WELD_COLS, list(WELD_HEADS), rows, title='WELD TABLE')


def set_table(doc, on, add_sheet):
    """Turn the weld table on or off. On: it goes on free paper (a sheet of its own when no sheet has room) and every
    symbol's tail shows its number. Off: the table goes and the tails show the process again."""
    doc.properties[KEY] = dict(_need(doc), weld_table=bool(on))
    have = any(e.get('type') == 'weld_table' for s in doc.sheets for e in s.get('elements') or [])
    if not on:
        for sheet in doc.sheets:
            sheet['elements'] = [e for e in sheet.get('elements') or [] if e.get('type') != 'weld_table']
        return
    if have:
        return
    w, h = table_size(doc)
    h = max(h, WELD_ROW_H * 8)          # room for the welds still to come

    def put():
        for index, sheet in enumerate(doc.sheets):
            taken, width, height = _taken(doc, index, sheet)
            spot = _free(taken, width, height, w, h, True)
            if spot:
                sheet['elements'].append({'id': 'weld_table', 'type': 'weld_table', 'x': round(spot[0], 3), 'y': round(spot[1], 3)})
                return True
        return False
    if not put():
        sid = add_sheet()
        doc.properties[KEY] = dict(_need(doc), sheets=list(_need(doc).get('sheets') or []) + [sid])
        put()


def draw_key(sh, el, props):
    """The weld symbol key (rule 94): arrow side, other side, intermittent. (x, y) is its top left corner."""
    x, y = float(el['x']), float(el['y'])
    inch = units_key(props.get('units') or 'mm') == 'in'
    size, run, gap = (0.125 * IN, IN, 2 * IN) if inch else (3.0, 25.0, 50.0)
    sh.txt(x, y - 1.5, 'WELD SYMBOL KEY (ISO 2553 SYSTEM B)', h=H, ha='left', bold=True)
    base = {'kind': 'fillet', 'letter': 'z', 'size': size}
    for dx, dy, extra, text in (
            (8.0, 12.0, {'side': 'arrow'}, 'ARROW SIDE'), (70.0, 12.0, {'side': 'other'}, 'OTHER SIDE'),
            (8.0, 29.0, {'side': 'arrow', 'count': 3, 'length': run, 'gap': gap}, 'INTERMITTENT: n x l (e), e = GAP')):
        px, py = x + dx, y - dy
        draw_symbol(sh, dict(base, x=px, y=py, ax=px - 7.0, ay=py - 5.5, **extra), props)
        sh.txt(px + 4.0, py - 8.0, text, h=2.0, ha='left')


# ---------------------------------------------------------------- checks and the editor's panel
WELD_NAME = re.compile(r'\bweld(?:ment|ed)\b|\bweld$', re.I)


def suggestion(doc):
    """Why this assembly looks welded ('the description says "WELDED"'), or '' (ADR-194). Only a name that says it: a
    weld nut or a welding cart is no weldment. Nothing turns on by itself."""
    if not doc.bom or data_of(doc.properties) is not None:
        return ''
    for field, label in (('title', 'description'), ('source', 'model file name')):
        text = str(doc.properties.get(field) or '')
        if field == 'source':
            text = re.sub(r'\.\w{1,8}$', '', text)
        found = WELD_NAME.search(text.replace('_', ' ').strip())
        if found:
            return 'the %s says "%s"' % (label, found.group(0))
    return ''


def warnings(doc):
    """Drawing checks of a weldment: no weld symbol yet, symbols without a size, pieces with no stock. For an assembly
    not marked as one, only that its name says it is welded."""
    d = data_of(doc.properties)
    if d is None:
        why = suggestion(doc)
        return ['%s: turn on Welded assembly in the Sheet tab if it is welded' % why] if why else []
    out = []
    welds = [e for s in doc.sheets for e in s.get('elements') or [] if e.get('type') == 'weld']
    if not welds:
        out.append('this weldment has no weld symbol yet')
    bare = sum(1 for e in welds if (e.get('kind') or 'fillet') == 'fillet' and not e.get('size'))
    if bare:
        out.append('%d fillet weld symbol%s no size' % (bare, ' has' if bare == 1 else 's have'))
    def which(rows):
        return 'item %s' % ', '.join(str(r.get('item')) for r in rows) if len(rows) <= 6 else '%d items' % len(rows)
    none = [r for r in doc.bom if not row_material(r)]
    if none:
        out.append('no material in the cut list for %s: set it in Fusion' % which(none))
    same = [r for r in doc.bom if row_material(r) and not str(r.get('mat') or '').strip()]
    if same:
        out.append('the cut list prints %s for %s, the same as the whole design in Fusion: check it is right'
                   % (' / '.join(sorted({row_material(r) for r in same})), which(same)))
    return out


def summary(doc):
    """The editor's Weldment panel, or {'on': False, 'suggested': why it looks welded}; None for a part."""
    if not doc.bom:
        return None
    d = data_of(doc.properties)
    if d is None:
        return {'on': False, 'suggested': suggestion(doc)}
    inch = units_key(doc.properties.get('units') or 'mm') == 'in'

    def shown(v):
        return None if v is None else round(v / IN, 3) if inch else round(v, 2)
    rows = []
    for r in doc.bom:
        c = cut_row(doc.properties, r)
        rows.append({'key': r.get('key'), 'item': r.get('item'), 'desc': r.get('desc') or '', 'stock': c['stock'],
                     'length': shown(c['length']), 'a1': c['a1'], 'a2': c['a2']})
    return {'on': True, 'material': d.get('material') or 'steel', 'material_name': _material(d)[0],
            'rows': rows, 'notes': note_rows(doc.properties), 'units': 'in' if inch else 'mm',
            'weld_table': bool(d.get('weld_table')),
            'process': _material(d)[1], 'kinds': [list(i) for i in KINDS.items()], 'sides': [list(i) for i in SIDES.items()],
            'letters': ['z', 's'] if inch else list(LETTERS)}


def symbols(doc, sheet):
    """The weld symbols of a sheet as the editor picks and edits them."""
    inch = units_key(doc.properties.get('units') or 'mm') == 'in'
    out, numbers = [], weld_numbers(doc)
    for el in sheet.get('elements') or []:
        if el.get('type') == 'weld':
            row = {k: el.get(k) for k in ('id', 'kind', 'side', 'letter', 'count', 'places', 'all_around', 'field', 'flat',
                                          'process', 'x', 'y')}
            row['angle'] = el.get('angle')
            for k in ('size', 'other_size', 'length', 'gap', 'root_gap'):
                row[k] = None if not el.get(k) else round(el[k] / IN, 4) if inch else round(el[k], 3)
            row['box'] = [round(v, 3) for v in box(el, props_of(doc))]
            row['number'] = numbers.get(el.get('id'))
            row['lost'] = bool(((el.get('anchors') or {}).get('a') or {}).get('lost'))
            out.append(row)
    return out
